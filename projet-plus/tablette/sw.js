const PREFIX = 'pgi-plus-projet-plus-tablette-';
const CACHE = PREFIX + "1.1.4-copies";
const scope = self.registration.scope;
const FILES = new Set(["404.html","404/index.html","__next.!KGFwcCk/__PAGE__.txt","__next._full.txt","__next._tree.txt","_next/static/_mbeUASIAMNAnKZysc2Pc/_buildManifest.js","_next/static/_mbeUASIAMNAnKZysc2Pc/_clientMiddlewareManifest.js","_next/static/_mbeUASIAMNAnKZysc2Pc/_ssgManifest.js","_next/static/chunks/0cz1d0mv5g_q7.js","_next/static/chunks/0oonmcp90iv65.js","_next/static/chunks/0u17im_f8h58h.js","_next/static/chunks/1-dxiazg6wrts.js","_next/static/chunks/10ob52bn4l3b9.js","_next/static/chunks/12l082u8583cb.css","_next/static/chunks/1c058jxq-sfiz.css","_next/static/chunks/28t6bwj-3sia_.css","_next/static/chunks/3hlum9gkqttfb.js","_next/static/chunks/3p-iygwibt01c.js","_next/static/chunks/turbopack-2a9tsnoodwok5.js","_not-found/__next._full.txt","_not-found/__next._not-found/__PAGE__.txt","_not-found/__next._tree.txt","_not-found/index.html","_not-found/index.txt","espace/__next.!KGFwcCk/espace/__PAGE__.txt","espace/__next._full.txt","espace/__next._tree.txt","espace/index.html","espace/index.txt","icon-192.png","icon-512.png","index.html","index.txt","manifest.webmanifest"].map(path => new URL(path, scope).href));
const INDEX = new URL('espace/index.html', scope).href;
self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll([...FILES])));
});
self.addEventListener('activate', event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys
    .filter(key => key.startsWith(PREFIX) && key !== CACHE)
    .map(key => caches.delete(key)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', event => {
  const {request} = event;
  if (request.method !== 'GET' || !request.url.startsWith(scope)) return;
  const key = request.mode === 'navigate' ? INDEX : request.url;
  if (!FILES.has(key)) return;
  event.respondWith(caches.open(CACHE).then(async cache => await cache.match(key) || fetch(request)));
});
