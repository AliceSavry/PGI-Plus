const CACHE_PREFIX = "pgi-plus-risk-plus-web-";
const CACHE = CACHE_PREFIX + "2.0.6";
const INDEX = new URL("index.html", self.registration.scope).href;
const ASSETS = new Set([
  INDEX, "styles.css", "data.js", "core.js", "ui.js", "app.js", "pwa-updates.js",
  "manifest.webmanifest", "icons/icon-192.png", "icons/icon-512.png",
].map((path) => new URL(path, self.registration.scope).href));

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll([...ASSETS])));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys().then((keys) => Promise.all(
    keys.filter((key) => key.startsWith(CACHE_PREFIX) && key !== CACHE)
      .map((key) => caches.delete(key))
  )).then(() => self.clients.claim()));
});

self.addEventListener("message", (event) => {
  if (event.data === "PGI_UPDATE_ID" && event.ports[0]) event.ports[0].postMessage(CACHE);
  if (event.data === "APPLY_UPDATE") event.waitUntil(self.skipWaiting());
});

self.addEventListener("fetch", (event) => {
  const {request} = event;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  const isEntry = request.mode === "navigate" &&
    (url.href === INDEX || url.href === self.registration.scope);
  if (!isEntry && !ASSETS.has(url.href)) return;
  event.respondWith(caches.open(CACHE).then(async (cache) =>
    await cache.match(isEntry ? INDEX : request) || fetch(request)
  ));
});
