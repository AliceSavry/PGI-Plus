/* Projet Plus — service worker minimal, nécessaire à l'installation sur le bureau.
   Aucun cache : les données locales vivent dans le stockage du navigateur. */
self.addEventListener("install", () => {
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener("fetch", () => {
  /* réseau direct : l'application reste toujours à jour */
});
