import io
import posixpath
import shutil
import tarfile
from pathlib import PurePosixPath

from prepare import APP, BUILD, OUTPUT, PACKAGING, VERSION, archive, check_application, version_file


APP_PATH = "./usr/lib/compta-plus"
LAUNCHER = "./usr/bin/gestion-plus"
DESKTOP = "./usr/share/applications/fr.comptaplus.desktop"
ARCHITECTURES = ("x86_64", "aarch64")


def add_entry(tar, name, data=None, mode=0o644):
    entry = tarfile.TarInfo(name)
    entry.uname = entry.gname = "root"
    if data is None:
        entry.type = tarfile.DIRTYPE
        entry.mode = 0o755
    else:
        entry.size = len(data)
        entry.mode = mode
    tar.addfile(entry, io.BytesIO(data) if data is not None else None)


def add_runtime(payload, arch):
    prefix = f"{APP_PATH}/runtime/{arch}"
    add_entry(payload, prefix)
    with tarfile.open(BUILD / f"python-linux-{arch}-stripped.tar.gz", "r:gz") as runtime:
        for src in runtime:
            parts = PurePosixPath(src.name).parts
            if not parts or parts[0] != "python" or ".." in parts:
                raise ValueError(f"Unexpected package path: {src.name}")
            if len(parts) < 2 or parts[1] in ("include", "share"):
                continue
            if len(parts) > 2 and parts[1] == "bin" and parts[2] not in ("python", "python3", "python3.12"):
                continue
            if (parts[1:4] == ("lib", "python3.12", "test")
                or set(parts) & {"__pycache__", "ensurepip", "pkgconfig", "site-packages"}
                or parts[-1].endswith(".a") or parts[-1].startswith("_crypt.")):
                continue
            name = prefix + "/" + "/".join(parts[1:])
            dst = tarfile.TarInfo(name)
            dst.uname = dst.gname = "root"
            dst.mode = 0o755 if src.isdir() or src.mode & 0o100 else 0o644
            dst.type = src.type
            if src.issym():
                target = PurePosixPath(src.linkname)
                resolved = posixpath.normpath(posixpath.join(posixpath.dirname(name), src.linkname))
                if target.is_absolute() or not resolved.startswith(prefix.removeprefix("./") + "/"):
                    raise ValueError(f"Unexpected runtime link: {src.name} to {target}")
                dst.linkname = src.linkname
            elif not (src.isfile() or src.isdir()):
                raise ValueError(f"Unsupported runtime entry: {src.name}")
            dst.size = src.size if src.isfile() else 0
            if src.isfile():
                with runtime.extractfile(src) as stream:
                    payload.addfile(dst, stream)
            else:
                payload.addfile(dst)


def write_deb(target, control, payload):
    with target.open("wb") as deb:
        deb.write(b"!<arch>\n")
        for name, stream, length in (
            ("debian-binary", io.BytesIO(b"2.0\n"), 4),
            ("control.tar.gz", io.BytesIO(control), len(control)),
            ("data.tar.gz", payload, payload.seek(0, io.SEEK_END)),
        ):
            stream.seek(0)
            deb.write(f"{name + '/':<16}{0:<12}{0:<6}{0:<6}{'100644':<8}{length:<10}`\n".encode())
            shutil.copyfileobj(stream, deb)
            if length % 2:
                deb.write(b"\n")


def main():
    check_application()
    desktop = ("[Desktop Entry]\nType=Application\nName=Gestion Plus\n"
               "Comment=Gestion commerciale\nExec=/usr/bin/gestion-plus\n"
               "Icon=fr.gestionplus\nTerminal=false\nCategories=Office;Finance;\n")
    control = (
        f"Package: compta-plus\nVersion: {VERSION}\nSection: office\nPriority: optional\n"
        "Architecture: all\nMaintainer: Gestion Plus <local@gestionplus.invalid>\n"
        "Depends: libc6 (>= 2.17), libgcc-s1\n"
        "Description: Application de gestion commerciale Gestion Plus\n"
        " Gestion des clients, devis, factures et stocks dans un dossier local.\n"
        " Python et Tcl/Tk sont inclus pour Chromebook 64 bits avec Linux.\n"
    ).encode("utf-8")
    control_archive = archive([("./control", control, 0o644)])
    target = OUTPUT / "GestionPlus-Chromebook-Autonome.deb"
    temp = BUILD / "compta-plus-chromebook.deb.tmp"
    with (BUILD / "compta-plus-chromebook-data.tar.gz").open("w+b") as stream:
        with tarfile.open(fileobj=stream, mode="w:gz", format=tarfile.PAX_FORMAT, compresslevel=6) as payload:
            for path in ("./usr", "./usr/bin", "./usr/lib", "./usr/share", "./usr/share/applications",
                         "./usr/share/pixmaps", APP_PATH, APP_PATH + "/runtime"):
                add_entry(payload, path)
            add_entry(payload, LAUNCHER, (PACKAGING / "compta-plus-chromebook.sh").read_bytes(), 0o755)
            add_entry(payload, DESKTOP, desktop.encode("utf-8"))
            add_entry(payload, "./usr/share/pixmaps/fr.gestionplus.png",
                      (APP / "web/gestion-plus-icon.png").read_bytes())
            add_entry(payload, APP_PATH + "/release-version.txt", version_file())
            for path in sorted(APP.rglob("*")):
                add_entry(payload, APP_PATH + "/" + path.relative_to(APP).as_posix(),
                          path.read_bytes() if path.is_file() else None)
            for arch in ARCHITECTURES:
                add_runtime(payload, arch)
        write_deb(temp, control_archive, stream)
    temp.replace(target)
    print(f"{target.name}: {target.stat().st_size} octets")


if __name__ == "__main__":
    main()
