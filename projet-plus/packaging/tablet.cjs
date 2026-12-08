const fs = require('node:fs/promises');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const version = require('../package.json').version;

const workspace = path.resolve(__dirname, '../workspace');
const base = '/PGI-Plus/projet-plus/tablette';

async function build() {
  const next = path.join(workspace, 'node_modules/next/dist/bin/next');
  const result = spawnSync(process.execPath, [next, 'build'], {
    cwd: workspace,
    env: { ...process.env, NEXT_PUBLIC_PROJET_PLUS_BASE: base, NEXT_PUBLIC_PROJET_PLUS_VERSION: version },
    stdio: 'inherit',
  });
  if (result.status !== 0) throw result.error || new Error('Compilation tablette impossible');

  const output = path.join(workspace, 'out');
  const manifest = {
    id: './',
    name: 'Projet Plus',
    short_name: 'Projet Plus',
    lang: 'fr',
    start_url: './espace/',
    scope: './',
    display: 'standalone',
    background_color: '#f6f1fa',
    theme_color: '#14263d',
    icons: [192, 512].map((size) => ({
      src: `icon-${size}.png`, sizes: `${size}x${size}`, type: 'image/png',
    })),
  };
  await fs.writeFile(path.join(output, 'manifest.webmanifest'), JSON.stringify(manifest, null, 2));
  await fs.copyFile(path.resolve(workspace, '../../risk-plus/web/pwa-updates.js'), path.join(output, 'pwa-updates.js'));
  const entries = await fs.readdir(output, { recursive: true, withFileTypes: true });
  const files = entries.filter((entry) => entry.isFile() && entry.name !== 'sw.js')
    .map((entry) => path.relative(output, path.join(entry.parentPath, entry.name)).replaceAll(path.sep, '/'));
  const source = `
const PREFIX = 'pgi-plus-projet-plus-tablette-';
const CACHE = PREFIX + ${JSON.stringify(version)};
const scope = self.registration.scope;
const FILES = new Set(${JSON.stringify(files.sort())}.map(path => new URL(path, scope).href));
const INDEX = new URL('espace/index.html', scope).href;
self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll([...FILES])));
});
self.addEventListener('activate', event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys
    .filter(key => key.startsWith(PREFIX) && key !== CACHE)
    .map(key => caches.delete(key)))).then(() => self.clients.claim()));
});
self.addEventListener('message', event => {
  if (event.data === "PGI_UPDATE_ID" && event.ports[0]) event.ports[0].postMessage(CACHE);
  if (event.data === 'APPLY_UPDATE') event.waitUntil(self.skipWaiting());
});
self.addEventListener('fetch', event => {
  const {request} = event;
  if (request.method !== 'GET' || !request.url.startsWith(scope)) return;
  const key = request.mode === 'navigate' ? INDEX : request.url;
  if (!FILES.has(key)) return;
  event.respondWith(caches.open(CACHE).then(async cache => await cache.match(key) || fetch(request)));
});
`;
  await fs.writeFile(path.join(output, 'sw.js'), source.trimStart());
}

build().catch((error) => { console.error(error); process.exitCode = 1; });
