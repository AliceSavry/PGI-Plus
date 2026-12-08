import init, { start, send_command, open_file } from "./projet_plus.js";

const android = window.ProjetPlusAndroid;
const file = document.querySelector("#file");
const status = document.querySelector("#status");
const showStatus = (message) => { status.textContent = message; status.hidden = !message; };
const chooseFile = (pdf) => {
  file.accept = pdf ? ".pdf,application/pdf" : ".projetplus.json,.json,.ppplus,.txt,.md,.pdf";
  file.value = "";
  file.click();
};
const checkUpdate = () => {
  if (android) android.postMessage(JSON.stringify({ action: "check-update" }));
  else window.dispatchEvent(new Event("pgi-check-update"));
};
const download = (name, text) => {
  if (android) {
    android.postMessage(JSON.stringify({ name, text }));
    return;
  }
  const url = URL.createObjectURL(new Blob([text], { type: "application/octet-stream" }));
  const anchor = Object.assign(document.createElement("a"), { href: url, download: name });
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
};
window.ProjetPlusPlatform = { checkUpdate, chooseFile, download };

async function boot() {
  if (!android && "serviceWorker" in navigator) {
    document.querySelector("#update").disabled = true;
    try {
      const registration = await navigator.serviceWorker.register("./sw.js");
      window.watchForAppUpdate(registration, "Projet Plus");
      document.querySelector("#update").disabled = false;
    } catch (error) {
      console.warn("L’accès hors connexion est indisponible.", error);
    }
  }
  await init();
  await start(document.querySelector("#app"));
  showStatus("");
  document.querySelector("#views").addEventListener("change", (event) => send_command(event.target.value));
  for (const id of ["new", "backup"]) {
    const button = document.querySelector("#"+id);
    button.disabled = false;
    button.addEventListener("click", () => send_command(id));
  }
  const open = document.querySelector("#open");
  open.disabled = false;
  open.addEventListener("click", () => chooseFile(false));
  document.querySelector("#update").addEventListener("click", checkUpdate);
  file.addEventListener("change", async () => {
    const selected = file.files[0];
    if (!selected) return;
    if (selected.size > 64 * 1024 * 1024) {
      showStatus("Ce fichier dépasse la limite de 64 Mo.");
      return;
    }
    try {
      open_file(selected.name, new Uint8Array(await selected.arrayBuffer()));
      showStatus("");
    } catch (error) { showStatus("Impossible de lire ce fichier. " + error); }
  });
  document.addEventListener("visibilitychange", () => { if (document.hidden) send_command("save"); });
}
boot().catch(error => showStatus("Projet Plus ne peut pas démarrer. " + error));
