function watchForAppUpdate(registration, product) {
  let banner;
  let checking = false;
  let lastCheck = 0;
  const interval = 30 * 60 * 1000;

  function offerUpdate() {
    if (!registration.waiting || !navigator.serviceWorker.controller || banner) return;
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
      const worker = registration.waiting;
      if (!worker) {
        location.reload();
        return;
      }
      apply.disabled = true;
      navigator.serviceWorker.addEventListener("controllerchange", () => location.reload(), { once: true });
      worker.postMessage("APPLY_UPDATE");
    });
    banner.append(text, apply);
    document.body.append(banner);
  }

  registration.addEventListener("updatefound", () => {
    const installing = registration.installing;
    installing?.addEventListener("statechange", offerUpdate);
  });

  async function check(manual = false) {
    offerUpdate();
    if (registration.waiting) return;
    if (!navigator.onLine) {
      if (manual) window.alert("Connectez-vous pour vérifier la mise à jour.");
      return;
    }
    if (checking || (!manual && Date.now() - lastCheck < interval)) return;
    lastCheck = Date.now();
    checking = true;
    try {
      await registration.update();
      if (manual && !registration.waiting && !registration.installing) {
        window.alert(`${product} est à jour.`);
      }
    } catch {
      if (manual) window.alert("La vérification est indisponible. Réessayez plus tard.");
    }
    finally { checking = false; }
    offerUpdate();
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
