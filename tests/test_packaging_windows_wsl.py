"""Install only a synthetic, versioned package under a temporary HOME."""
import hashlib
import importlib.util
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
import zipfile


HERE = Path(__file__).resolve().parents[1] / 'packaging' / 'solution-plus-v2'
SPEC = importlib.util.spec_from_file_location('desktop_packager', HERE / 'construire-installateurs.py')
PACKAGER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PACKAGER)


class WindowsWslPackaging(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.home = self.root / 'élève test'
        self.home.mkdir()
        self.bin = self.root / 'test-bin'
        self.bin.mkdir()
        self.env = {**os.environ, 'HOME': str(self.home), 'XDG_DATA_HOME': str(self.home / 'donnees')}
        self.env.update(PATH=str(self.bin) + os.pathsep + os.environ['PATH'])
        self.mock_uname('5.15.167.4-microsoft-standard-WSL2')
        payload = self.root / 'payload'
        payload.mkdir()
        (payload / 'lancement.py').write_text('print("version test")')
        out = self.root / 'out'
        out.mkdir()
        archive = PACKAGER.build_linux(payload, out)
        PACKAGER.build_windows(archive, out)
        self.win = self.root / 'extraction ZIP'
        self.win.mkdir()
        with zipfile.ZipFile(out / 'Solution-Plus-V2-Windows-WSL2.zip') as z:
            self.assertIsNone(z.testzip())
            z.extractall(self.win)
        self.archive = self.win / archive.name
        wrapper = (self.win / 'Installer-Solution-Plus-V2.cmd').read_bytes()
        self.assertIn(b'--distribution Ubuntu', wrapper)
        self.assertNotIn(b'\n', wrapper.replace(b'\r\n', b''))
        match = re.search(rb'Installer-wsl[.]sh ([a-f0-9]{64})\r\n', wrapper)
        self.assertIsNotNone(match)
        self.digest = match.group(1).decode('ascii')
        self.assertEqual(self.digest, hashlib.sha256(self.archive.read_bytes()).hexdigest())

    def mock_uname(self, release):
        exe = self.bin / 'uname'
        exe.write_text(f"#!/bin/sh\nprintf '%s\\n' '{release}'\n")
        exe.chmod(0o755)

    def invoke(self, script, *args):
        return subprocess.run(['sh', script, *args], cwd=self.win, env=self.env,
                              text=True, capture_output=True, timeout=15)

    def test_upgrade_activates_version_and_preserves_existing_data(self):
        data = Path(self.env['XDG_DATA_HOME'])
        old = data / 'solution-plus-installs/solution-plus-v2.0.1/application-v2'
        old.mkdir(parents=True)
        old_file = old / 'lancement.py'
        old_file.write_text('print("ancienne version")')
        user_data = data / 'solution-plus-v2'
        user_data.mkdir()
        sentinel = user_data / 'test-dossier'
        sentinel.write_bytes(b'donnees synthetiques intactes')
        old_launch = self.home / '.local/bin/solution-plus-v2'
        old_launch.parent.mkdir(parents=True)
        old_launch.write_text("#!/bin/sh\n# Solution Plus V2 : lanceur géré\nexit 9\n")
        old_launch.chmod(0o755)
        for _ in range(2):
            r = self.invoke('Installer-wsl.sh', self.digest)
            self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(old_file.read_text(), 'print("ancienne version")')
        self.assertEqual(sentinel.read_bytes(), b'donnees synthetiques intactes')
        self.assertIn('/solution-plus-v' + PACKAGER.VERSION + '/application-v2', old_launch.read_text())
        result = self.invoke('Ouvrir-wsl.sh', 'serveur')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), 'version test')
        # Refuse to treat a modified installed tree as the pristine release.
        active = data / f'solution-plus-installs/solution-plus-v{PACKAGER.VERSION}/application-v2/lancement.py'
        active.write_text('print("fichier modifié")')
        before = old_launch.read_bytes()
        result = self.invoke('Installer-wsl.sh', self.digest)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(old_launch.read_bytes(), before)

    def test_refuses_modified_payload_before_activation(self):
        with self.archive.open('ab') as stream:
            stream.write(b'corruption after packaging')
        r = self.invoke('Installer-wsl.sh', self.digest)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('endommagée ou modifiée', r.stderr)
        self.assertFalse((self.home / '.local/bin/solution-plus-v2').exists())

    def test_diagnoses_wsl1_and_missing_runtime(self):
        self.mock_uname('4.4.0-19041-Microsoft')
        self.assertIn('WSL2', self.invoke('Installer-wsl.sh', self.digest).stderr)
        self.assertIn('Installer-Solution-Plus-V2.cmd', self.invoke('Ouvrir-wsl.sh', 'verifier').stderr)
        self.assertFalse((self.home / '.local/bin/solution-plus-v2').exists())


if __name__ == '__main__':
    unittest.main()
