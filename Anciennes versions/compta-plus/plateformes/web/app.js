import init, { start, import_file, request_save, snapshot } from "./compta_plus.js";

const android = window.ComptaPlusAndroid;
const status = document.querySelector("#status");
const fileInput = document.querySelector("#file");
const sizeLimit = 64 * 1024 * 1024;
let database;
let pendingWrite = Promise.resolve();
let chooseMode = "import";
let active = true;
const sync = typeof BroadcastChannel === "function" ? new BroadcastChannel("compta-plus-version-1-stockage") : null;

function showStatus(message) {
  status.textContent = message;
  status.hidden = !message;
}

function openDatabase() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open("compta-plus-dossiers", 1);
    request.onupgradeneeded = () => request.result.createObjectStore("local");
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

function readDisk() {
  return new Promise((resolve, reject) => {
    const request = database.transaction("local").objectStore("local").get("dossiers");
    request.onsuccess = () => resolve(request.result || []);
    request.onerror = () => reject(request.error);
  });
}

function writeDisk(entries) {
  return new Promise((resolve, reject) => {
    const transaction = database.transaction("local", "readwrite");
    transaction.objectStore("local").put(entries, "dossiers");
    transaction.oncomplete = resolve;
    transaction.onabort = () => reject(transaction.error);
  });
}

function save(entries) {
  if (!active) return;
  pendingWrite = pendingWrite.then(async () => {
    if (!active) return;
    await writeDisk(entries);
    sync?.postMessage("changed");
  }).catch((error) => {
    console.error(error);
    showStatus("L’enregistrement automatique a échoué. Enregistrez une copie avant de fermer Compta Plus.");
  });
}

function encode(bytes) {
  let content = "";
  for (let offset = 0; offset < bytes.length; offset += 16384) {
    content += String.fromCharCode(...bytes.subarray(offset, offset + 16384));
  }
  return btoa(content);
}

function download(name, data, mime = "application/octet-stream") {
  if (android) {
    android.postMessage(JSON.stringify({name, base64: encode(data)}));
    return;
  }
  const url = URL.createObjectURL(new Blob([data], {type: mime}));
  const anchor = Object.assign(document.createElement("a"), {href: url, download: name});
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}

function external(url) {
  if (!url.startsWith("https://")) return;
  if (android) android.postMessage(JSON.stringify({action: "open-link", url}));
  else window.open(url, "_blank", "noopener,noreferrer");
}

window.ComptaPlusPlatform = {save, download, external};

function safeBackup(text) {
  const backup = JSON.parse(text);
  if (backup.format !== "compta-plus/1" || !Array.isArray(backup.dossiers)) throw new Error("Format inconnu.");
  const paths = new Set();
  return backup.dossiers.map(([name, base64]) => {
    if (typeof name !== "string" || typeof base64 !== "string" || paths.has(name) ||
        !name.startsWith("/compta/") || name.includes("\\") || name.includes(":") ||
        name.slice(8).split("/").some(part => !part || part === "." || part === "..")) {
      throw new Error("La sauvegarde contient un chemin invalide.");
    }
    paths.add(name);
    return [name, Uint8Array.from(atob(base64), char => char.charCodeAt(0))];
  });
}

async function handleFile() {
  const file = fileInput.files[0];
  if (!file) return;
  if (file.size > sizeLimit) return showStatus("Ce fichier dépasse la limite de 64 Mo.");
  try {
    if (chooseMode === "import") {
      import_file(file.name, new Uint8Array(await file.arrayBuffer()));
      showStatus("Document disponible dans le dossier Imports du sélecteur Compta Plus.");
    } else {
      const entries = safeBackup(await file.text());
      if (!confirm("Ouvrir cette sauvegarde et remplacer les dossiers actuels de ce navigateur ? Vous pouvez d’abord en enregistrer une copie.")) return;
      request_save();
      await pendingWrite;
      active = false;
      try { await writeDisk(entries); }
      catch (error) { active = true; throw error; }
      sync?.postMessage("changed");
      location.reload();
    }
  } catch (error) {
    showStatus("Impossible d’ouvrir ce fichier. " + error.message);
  }
}

async function boot() {
  if (!android && "serviceWorker" in navigator) {
    try {
      const registration = await navigator.serviceWorker.register("./sw.js");
      window.watchForAppUpdate(registration, "Compta Plus");
    } catch (error) { console.warn("L’accès hors connexion est indisponible.", error); }
  }
  database = await openDatabase();
  const initial = await readDisk();
  await init();
  await start(document.querySelector("#app"), initial);
  showStatus("");

  function choose(mode) {
    chooseMode = mode;
    fileInput.accept = mode === "restore" ? ".json,application/json" : ".csv,.txt,.pdf,.png,.jpg,.jpeg,.gpdossier,.ofx,.qif,.xml";
    fileInput.value = "";
    fileInput.click();
  }

  for (const id of ["import", "restore", "backup"]) document.querySelector("#" + id).disabled = false;
  document.querySelector("#import").onclick = () => choose("import");
  document.querySelector("#restore").onclick = () => choose("restore");
  document.querySelector("#backup").onclick = () => {
    request_save();
    // The exported snapshot is generated by the active app, including newly imported documents.
    const content = {format: "compta-plus/1", dossiers: snapshot().map(([path, data]) => [path, encode(data)])};
    const now = new Date().toISOString().slice(0, 10);
    download(`ComptaPlus-${now}.json`, new TextEncoder().encode(JSON.stringify(content)), "application/json");
  };
  document.querySelector("#update").onclick = () => {
    if (android) android.postMessage(JSON.stringify({action: "check-update"}));
    else window.dispatchEvent(new Event("pgi-check-update"));
  };
  fileInput.onchange = handleFile;
  document.addEventListener("visibilitychange", () => { if (document.hidden) request_save(); });
  if (sync) sync.onmessage = () => {
    active = false;
    showStatus("Les dossiers ont changé dans un autre onglet. Actualisez cette fenêtre avant de poursuivre.");
    document.querySelector("#workspace").inert = true;
    document.querySelector("#import").disabled = true;
    document.querySelector("#restore").disabled = true;
    document.querySelector("#backup").disabled = true;
  };
}

boot().catch(error => showStatus("Compta Plus ne peut pas démarrer. " + error));
