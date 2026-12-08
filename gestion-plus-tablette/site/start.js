const banner = document.querySelector("#tablet-start");

async function start() {
  if (!("serviceWorker" in navigator)) throw new Error("Votre navigateur ne prend pas en charge les applications hors connexion.");
  const registration = await navigator.serviceWorker.register("./sw.js");
  watchForAppUpdate(registration, "Gestion Plus");
  await navigator.serviceWorker.ready;
  if (!navigator.serviceWorker.controller) {
    await new Promise((resolve) => navigator.serviceWorker.addEventListener("controllerchange", resolve, { once: true }));
  }
  const result = await fetch("./api/health");
  if (!result.ok || !(await result.json()).ok) throw new Error("Le moteur de Gestion Plus n’a pas démarré.");
  const script = document.createElement("script");
  script.src = "./app.js";
  script.onload = () => banner.remove();
  script.onerror = () => { banner.textContent = "Le chargement de l’interface a échoué. Actualisez cette page."; };
  document.body.appendChild(script);
}

start().catch((error) => { banner.textContent = error.message; });
