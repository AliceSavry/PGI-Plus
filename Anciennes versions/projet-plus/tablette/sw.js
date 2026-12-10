const PREFIX = 'pgi-plus-projet-plus-tablette-';
const CACHE = PREFIX + "1.1.5";
const scope = self.registration.scope;
const FILES = new Set(["404.html","404/index.html","__next.!KGFwcCk/__PAGE__.txt","__next._full.txt","__next._tree.txt","_next/static/VpoYV1Kz28s8puFZgbCq7/_buildManifest.js","_next/static/VpoYV1Kz28s8puFZgbCq7/_clientMiddlewareManifest.js","_next/static/VpoYV1Kz28s8puFZgbCq7/_ssgManifest.js","_next/static/chunks/03-p0f8f3dnr9.js","_next/static/chunks/0bb9p3ejiujv0.js","_next/static/chunks/0cz1d0mv5g_q7.js","_next/static/chunks/10ob52bn4l3b9.js","_next/static/chunks/1c058jxq-sfiz.css","_next/static/chunks/1d13hop_16g5y.js","_next/static/chunks/20bq7c5x9mfha.js","_next/static/chunks/26ntsrjo0-39y.css","_next/static/chunks/28t6bwj-3sia_.css","_next/static/chunks/2wfwljme70bpk.js","_next/static/chunks/turbopack-2a9tsnoodwok5.js","_not-found/__next._full.txt","_not-found/__next._not-found/__PAGE__.txt","_not-found/__next._tree.txt","_not-found/index.html","_not-found/index.txt","espace/__next.!KGFwcCk/espace/__PAGE__.txt","espace/__next._full.txt","espace/__next._tree.txt","espace/index.html","espace/index.txt","icon-192.png","icon-512.png","index.html","index.txt","manifest.webmanifest","pwa-updates.js"].map(path => new URL(path, scope).href));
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
