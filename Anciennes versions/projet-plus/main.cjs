const { app, BrowserWindow, Menu, dialog, ipcMain, net, protocol, session, shell } = require('electron');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { createUpdateCheck } = require('./updates.cjs');

const checkForUpdates = createUpdateCheck({ app, dialog, net, shell });
const updateInterval = 12 * 60 * 60 * 1000;

const scheme = 'projet-plus';
const host = 'espace';
const workspace = `${scheme}://${host}/espace/`;
const site = app.isPackaged ? path.join(process.resourcesPath, 'workspace') : path.join(__dirname, 'workspace', 'out');
const icon = app.isPackaged ? path.join(site, 'icon.png') : path.join(__dirname, 'build', 'icon.png');
const policies = [
  "default-src 'self'",
  "script-src 'self' 'unsafe-inline'",
  "connect-src 'self' https:",
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "font-src 'self' data:",
  "worker-src 'self' blob:",
  "object-src 'none'",
  "base-uri 'none'",
  "frame-ancestors 'none'",
].join('; ');

protocol.registerSchemesAsPrivileged([{
  scheme,
  privileges: { standard: true, secure: true, supportFetchAPI: true, corsEnabled: true },
}]);

function isLocal(url) {
  if (!URL.canParse(url)) return false;
  const parsed = new URL(url);
  return parsed.protocol === `${scheme}:` && parsed.host === host && !parsed.username && !parsed.password;
}

function allowPermission(permission, url) {
  return isLocal(url) && ['clipboard-sanitized-write', 'clipboard-read', 'fullscreen'].includes(permission);
}

async function serveWorkspace(request) {
  const url = new URL(request.url);
  if (!isLocal(url) || !['GET', 'HEAD'].includes(request.method)) return new Response(null, { status: 403 });
  try {
    const pathname = decodeURIComponent(url.pathname);
    const filename = path.resolve(site, `.${pathname.endsWith('/') ? `${pathname}index.html` : pathname}`);
    if (!filename.startsWith(site + path.sep)) return new Response(null, { status: 403 });
    const response = await net.fetch(pathToFileURL(filename).href);
    const headers = new Headers(response.headers);
    headers.set('Content-Security-Policy', policies);
    headers.set('X-Content-Type-Options', 'nosniff');
    if (filename.endsWith('.txt')) headers.set('Content-Type', 'text/x-component; charset=utf-8');
    return new Response(request.method === 'HEAD' ? null : response.body, { status: response.status, headers });
  } catch {
    return new Response(null, { status: 404 });
  }
}

const windowOptions = {
  width: 1360,
  height: 900,
  minWidth: 700,
  minHeight: 450,
  title: 'Projet Plus',
  icon,
  backgroundColor: '#ffffff',
  webPreferences: {
    contextIsolation: true,
    sandbox: true,
    nodeIntegration: false,
    preload: path.join(__dirname, 'preload.cjs'),
  },
};

app.on('web-contents-created', (_event, contents) => {
  contents.on('will-navigate', (event, url) => {
    if (isLocal(url)) return;
    event.preventDefault();
    if (new URL(url).protocol === 'https:') void shell.openExternal(url).catch(() => {});
  });
  contents.setWindowOpenHandler(({ url }) => {
    if (isLocal(url)) return { action: 'allow', overrideBrowserWindowOptions: windowOptions };
    if (new URL(url).protocol === 'https:') void shell.openExternal(url).catch(() => {});
    return { action: 'deny' };
  });
});

async function openWorkspace() {
  const window = new BrowserWindow(windowOptions);
  await window.loadURL(workspace);
  setTimeout(() => {
    void checkForUpdates(window).catch(console.error);
  }, 1500).unref();
}

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on('second-instance', () => {
    const window = BrowserWindow.getAllWindows()[0];
    if (!window) return;
    if (window.isMinimized()) window.restore();
    window.focus();
  });
  app.whenReady().then(async () => {
    protocol.handle(scheme, serveWorkspace);
    ipcMain.handle('projet-plus:check-updates', (event) => {
      const frame = event.senderFrame;
      if (!frame || frame !== event.sender.mainFrame || frame.url.split('#', 1)[0] !== workspace) return;
      return checkForUpdates(BrowserWindow.fromWebContents(event.sender), true);
    });
    session.defaultSession.setPermissionRequestHandler((_contents, permission, callback, details) => {
      callback(details.isMainFrame && allowPermission(permission, details.requestingUrl));
    });
    session.defaultSession.setPermissionCheckHandler((_contents, permission, origin, details) => {
      return details.isMainFrame && allowPermission(permission, details.requestingUrl ?? origin);
    });
    session.defaultSession.on('will-download', (_event, download) => {
      download.setSaveDialogOptions({ title: 'Enregistrer le fichier', buttonLabel: 'Enregistrer' });
    });
    Menu.setApplicationMenu(process.platform === 'darwin' ? Menu.buildFromTemplate([
      { label: 'Projet Plus', submenu: [
        { role: 'about', label: 'À propos de Projet Plus' },
        { type: 'separator' },
        { role: 'quit', label: 'Quitter Projet Plus' },
      ] },
      { label: 'Édition', submenu: [
        { role: 'cut', label: 'Couper' }, { role: 'copy', label: 'Copier' },
        { role: 'paste', label: 'Coller' }, { role: 'selectAll', label: 'Tout sélectionner' },
      ] },
      { label: 'Fenêtre', submenu: [
        { role: 'minimize', label: 'Réduire' }, { role: 'close', label: 'Fermer' },
      ] },
    ]) : null);
    await openWorkspace();
    setInterval(() => {
      const window = BrowserWindow.getFocusedWindow() ?? BrowserWindow.getAllWindows()[0];
      void checkForUpdates(window).catch(console.error);
    }, updateInterval).unref();
    app.on('activate', () => {
      if (BrowserWindow.getAllWindows().length === 0) void openWorkspace().catch(showStartupError);
    });
  }).catch(showStartupError);
  app.on('window-all-closed', () => {
    if (process.platform !== 'darwin') app.quit();
  });
}

function showStartupError(error) {
  console.error(error);
  dialog.showErrorBox('Projet Plus', 'Impossible d’ouvrir l’espace de travail. Réinstallez Projet Plus.');
  app.quit();
}
