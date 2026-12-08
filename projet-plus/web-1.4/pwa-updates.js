function watchForAppUpdate(registration, product) {
  let banner;
  let checking = false;
  let manualRequested = false;
  let lastCheck = 0;
  let promptInProgress = false;
  const interval = 30 * 60 * 1000;
  const storageKey = "pgi-update-shown:" + registration.scope;
  const shown = new WeakSet();

  async function fingerprint(worker) {
    const channel = new MessageChannel();
    const revision = await new Promise(resolve => {
      const finish = (value) => { clearTimeout(timer); channel.port1.close(); resolve(value); };
      const timer = setTimeout(() => finish(null), 300);
      channel.port1.onmessage = (event) => finish(typeof event.data === "string" ? event.data : null);
      try { worker.postMessage("PGI_UPDATE_ID", [channel.port2]); }
      catch { finish(null); }
    });
    if (revision) return revision;
    try {
      const script = await fetch(worker.scriptURL, { cache: "no-store" });
      if (!script.ok) return null;
      const hash = await crypto.subtle.digest("SHA-256", await script.arrayBuffer());
      return [...new Uint8Array(hash)].map(byte => byte.toString(16).padStart(2, "0")).join("");
    } catch { return null; }
  }

  async function offerUpdate(manual = false) {
    const worker = registration.waiting;
    if (!worker || !navigator.serviceWorker.controller || banner) return;
    manualRequested ||= manual;
    if (promptInProgress) return;
    promptInProgress = true;
    try {
      const revision = await fingerprint(worker);
      const requested = manualRequested;
      manualRequested = false;
      if (registration.waiting !== worker) return;
      let seen = shown.has(worker);
      if (revision) {
        try {
          seen ||= localStorage.getItem(storageKey) === revision;
          if (!seen) localStorage.setItem(storageKey, revision);
        } catch { /* The same open tab can still remember the alert. */ }
      }
      if (seen && !requested) return;
      shown.add(worker);
      banner = document.createElement("aside");
      banner.setAttribute("role", "status");
      banner.style.cssText = "position:fixed;right:1rem;bottom:1rem;z-index:10000;max-width:min(24rem,calc(100vw - 2rem));padding:1rem;background:#14263d;color:white;border:1px solid #879bb7;border-radius:12px;box-shadow:0 6px 24px #14263d55;font:inherit";
      const text = document.createElement("p");
      text.style.margin = "0 0 .65rem";
      text.textContent = `Une nouvelle version de ${product} est disponible.`;
      const apply = document.createElement("button");
      apply.type = "button";
      apply.textContent = "Actualiser";
      apply.style.cssText = "padding:.45rem .7rem;border:1px solid #bccbe1;border-radius:6px;cursor:pointer;background:white;color:#14263d;font:inherit";
      apply.addEventListener("click", () => {
        if (!registration.waiting) { location.reload(); return; }
        apply.disabled = true;
        navigator.serviceWorker.addEventListener("controllerchange", () => location.reload(), { once: true });
        registration.waiting.postMessage("APPLY_UPDATE");
      });
      const later = document.createElement("button");
      later.type = "button";
      later.textContent = "Plus tard";
      later.style.cssText = "margin-left:.5rem;padding:.45rem .7rem;border:1px solid #bccbe1;border-radius:6px;cursor:pointer;background:transparent;color:inherit;font:inherit";
      later.addEventListener("click", () => { banner.remove(); banner = null; });
      banner.append(text, apply, later);
      document.body.append(banner);
    } finally { promptInProgress = false; }
  }

  registration.addEventListener("updatefound", () => {
    registration.installing?.addEventListener("statechange", () => { void offerUpdate(manualRequested); });
  });

  async function check(manual = false) {
    if (registration.waiting) await offerUpdate(manual);
    if (!navigator.onLine) {
      if (manual && !registration.waiting) window.alert("Connectez-vous pour vérifier la mise à jour.");
      return;
    }
    if (checking) { manualRequested ||= manual; return; }
    if (!manual && Date.now() - lastCheck < interval) return;
    lastCheck = Date.now();
    checking = true;
    try {
      await registration.update();
      const requested = manual || manualRequested;
      if (registration.waiting) await offerUpdate(requested);
      else if (!registration.installing && requested && !banner) {
        manualRequested = false;
        window.alert(`${product} est à jour.`);
      } else {
        manualRequested ||= requested;
      }
    } catch {
      if (manual || manualRequested) window.alert("La vérification est indisponible. Réessayez plus tard.");
      manualRequested = false;
    } finally { checking = false; }
  }

  document.addEventListener("click", (event) => {
    if (event.target.closest?.("[data-check-update]")) void check(true);
  });
  addEventListener("pgi-check-update", () => void check(true));
  setInterval(() => void check(), interval);
  addEventListener("online", () => { lastCheck = 0; void check(); });
  document.addEventListener("visibilitychange", () => { if (!document.hidden) void check(); });
  void check();
}
