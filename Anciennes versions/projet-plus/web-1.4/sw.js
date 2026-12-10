const prefix = "pgi-projet-plus-1-4-";
const cacheName = prefix + "e97c3e46b2e7dd481e3e";
const entry = new URL("index.html", self.registration.scope).href;
const assets = new Set(["app.css", "app.js", "icon-192.png", "icon-512.png", "index.html", "manifest.webmanifest", "projet_plus.js", "projet_plus_bg.wasm", "pwa-updates.js"].map(path => new URL(path, self.registration.scope).href));

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(cacheName).then(cache => cache.addAll([...assets])));
});
self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys
    .filter(key => key.startsWith(prefix) && key !== cacheName).map(key => caches.delete(key))))
    .then(() => self.clients.claim()));
});
self.addEventListener("message", (event) => {
  if (event.data === "PGI_UPDATE_ID" && event.ports[0]) event.ports[0].postMessage(cacheName);
  if (event.data === "APPLY_UPDATE") event.waitUntil(self.skipWaiting());
});
self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET") return;
  const url = event.request.url;
  const navigate = event.request.mode === "navigate" &&
    new URL(url).pathname === new URL(self.registration.scope).pathname;
  if (!navigate && !assets.has(url)) return;
  event.respondWith(caches.open(cacheName).then(async cache =>
    await cache.match(navigate ? entry : url) || fetch(event.request)));
});
