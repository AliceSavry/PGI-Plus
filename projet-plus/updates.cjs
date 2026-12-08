const fs = require('node:fs/promises');
const path = require('node:path');
const RELEASES_URL = 'https://api.github.com/repos/AliceSavry/PGI-Plus/releases?per_page=30';
const DOWNLOADS_URL = 'https://alicesavry.github.io/PGI-Plus/#projet-plus';
const INSTALLERS = [
  'ProjetPlus-Windows-Setup.exe',
  'ProjetPlus-macOS.dmg',
  'ProjetPlus-Chromebook-Autonome.deb',
];

function parseVersion(value) {
  const match = /^(\d{1,6})\.(\d{1,6})\.(\d{1,6})$/.exec(value);
  return match?.slice(1).map(Number);
}

function isNewer(candidate, previous) {
  const change = candidate.findIndex((number, index) => number !== previous[index]);
  return change !== -1 && candidate[change] > previous[change];
}

function latestProjectVersion(releases, installedVersion) {
  const installed = parseVersion(installedVersion);
  if (!Array.isArray(releases) || !installed) throw new Error('Versions indisponibles');
  let latest = installed;
  for (const release of releases) {
    const tag = release?.tag_name;
    if (release?.draft !== false || typeof tag !== 'string' || !tag.startsWith('projet-plus-v')) continue;
    const version = parseVersion(tag.slice('projet-plus-v'.length));
    if (!version || !isNewer(version, latest) || !Array.isArray(release.assets)) continue;
    const uploaded = new Set(release.assets
      .filter((asset) => asset?.state === 'uploaded' && asset.size > 0)
      .map((asset) => asset.name));
    if (INSTALLERS.every((name) => uploaded.has(name))) latest = version;
  }
  return latest === installed ? null : latest.join('.');
}

function createUpdateCheck({ app, dialog, net, shell }) {
  let inProgress = null;
  let showResult = false;
  let lastOffered = null;

  async function check(window) {
    const installed = app.getVersion();
    let available;
    try {
      const response = await net.fetch(RELEASES_URL, {
        cache: 'no-store',
        credentials: 'omit',
        redirect: 'error',
        headers: { Accept: 'application/vnd.github+json' },
        signal: AbortSignal.timeout(6000),
      });
      if (!response.ok) throw new Error('GitHub indisponible');
      available = latestProjectVersion(await response.json(), installed);
    } catch {
      if (showResult && !window.isDestroyed()) {
        await dialog.showMessageBox(window, {
          type: 'info',
          title: 'Mises à jour de Projet Plus',
          message: 'La vérification est momentanément indisponible.',
          detail: 'Vérifiez votre connexion Internet et réessayez.',
        });
      }
      return;
    }

    if (window.isDestroyed()) return;
    if (!available) {
      if (showResult) {
        await dialog.showMessageBox(window, {
          type: 'info',
          title: 'Mises à jour de Projet Plus',
          message: `Projet Plus ${installed} est à jour.`,
        });
      }
      return;
    }

    const receipt = app.getPath?.('userData');
    const shown = receipt && path.join(receipt, 'derniere-version-signalee.txt');
    if (!lastOffered && shown) {
      try { lastOffered = (await fs.readFile(shown, 'utf8')).trim(); }
      catch { /* No previous notification marker. */ }
    }
    const previous = parseVersion(lastOffered);
    const newerThanShown = !previous || isNewer(parseVersion(available), previous);
    if (!newerThanShown && !showResult) return;
    if (newerThanShown) {
      lastOffered = available;
      if (shown) {
        try {
          await fs.mkdir(receipt, { recursive: true });
          await fs.writeFile(shown, available, 'ascii');
        } catch { /* The same open process still remembers the alert. */ }
      }
    }
    const { response } = await dialog.showMessageBox(window, {
      type: 'info',
      title: 'Mise à jour de Projet Plus',
      message: `Projet Plus ${available} est disponible.`,
      detail: `Vous utilisez la version ${installed}. Téléchargez le nouvel installateur sur la page officielle.`,
      buttons: ['Ouvrir les téléchargements', 'Plus tard'],
      defaultId: 0,
      cancelId: 1,
      noLink: true,
    });
    if (response === 0) await shell.openExternal(DOWNLOADS_URL);
  }

  return function checkForUpdates(window, manual = false) {
    if (!window || window.isDestroyed()) return Promise.resolve();
    showResult ||= manual;
    if (!inProgress) {
      inProgress = check(window).finally(() => {
        inProgress = null;
        showResult = false;
      });
    }
    return inProgress;
  };
}

module.exports = { createUpdateCheck, latestProjectVersion };
