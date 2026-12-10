import init, { start, cancel_picker, import_document, build_backup, parse_backup } from "./gedon_plus.js";

const android = window.GedonPlusAndroid;
const status = document.querySelector("#status");
const fileInput = document.querySelector("#file");
const versions = typeof BroadcastChannel === "function" ? new BroadcastChannel("gedon-plus-bibliotheque") : null;
const pending = new Map();
let database;
let writer = Promise.resolve();
let mode = "document";
let active = true;
let hasWebLock = false;

function showStatus(message) {
  status.textContent = message;
  status.hidden = !message;
}

function openDatabase() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open("gedon-plus", 1);
    request.onupgradeneeded = () => request.result.createObjectStore("bibliotheque");
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

function readDisk() {
  return new Promise((resolve, reject) => {
    const transaction = database.transaction("bibliotheque");
    const cursor = transaction.objectStore("bibliotheque").openCursor();
    const result = [];
    cursor.onsuccess = () => {
      const entry = cursor.result;
      if (!entry) return;
      result.push([entry.key, entry.value]);
      entry.continue();
    };
    transaction.oncomplete = () => resolve(result);
    transaction.onabort = () => reject(transaction.error);
  });
}

function writeDisk(entries, restore = false) {
  return new Promise((resolve, reject) => {
    const transaction = database.transaction("bibliotheque", "readwrite");
    const collection = transaction.objectStore("bibliotheque");
    if (restore) collection.clear();
    for (const [name, bytes] of entries) {
      if (bytes === null) collection.delete(name);
      else collection.put(bytes, name);
    }
    transaction.oncomplete = resolve;
    transaction.onabort = () => reject(transaction.error);
  });
}

function save_changes(entries) {
  if (!active) return;
  for (const [name, content] of entries) pending.set(name, content);
  writer = writer.then(async () => {
    if (!active || !pending.size) return;
    const changes = [...pending.entries()];
    await writeDisk(changes);
    for (const [name, content] of changes) if (pending.get(name) === content) pending.delete(name);
    if (!hasWebLock) versions?.postMessage("changed");
  }).catch(error => {
    console.error(error);
    showStatus("L’enregistrement automatique a échoué. Enregistrez une copie avant de fermer GED&ON Plus.");
  });
}

function save_download(name, bytes) {
  if (android) {
    let body = "";
    for (let i = 0; i < bytes.length; i += 16384) body += String.fromCharCode(...bytes.subarray(i, i + 16384));
    android.postMessage(JSON.stringify({name, base64: btoa(body)}));
    return;
  }
  const url = URL.createObjectURL(new Blob([bytes], {type: name.endsWith(".zip") ? "application/zip" : "application/octet-stream"}));
  const anchor = Object.assign(document.createElement("a"), {href: url, download: name});
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}

function choose(next) {
  mode = next;
  fileInput.accept = next === "backup" ? ".zip,application/zip" : ".pdf,.png,.jpg,.jpeg,.txt,.csv,.docx,.xlsx,.pptx";
  fileInput.value = "";
  fileInput.click();
}

window.GedonPlatform = {save_changes, save_download, open_picker: () => choose("document")};

async function handleFile() {
  const file = fileInput.files[0];
  if (!file) return cancel_picker();
  const limit = mode === "backup" ? 64 : 32;
  if (file.size > limit * 1024 * 1024) {
    cancel_picker();
    return showStatus(`Ce fichier dépasse la limite de ${limit} Mo.`);
  }
  try {
    const bytes = new Uint8Array(await file.arrayBuffer());
    if (mode === "document") {
      import_document(file.name, bytes);
      showStatus("");
      return;
    }
    const entries = parse_backup(bytes);
    if (!confirm("Ouvrir cette sauvegarde et remplacer la bibliothèque de ce navigateur ? Vous pouvez d’abord en enregistrer une copie.")) return;
    await writer;
    active = false;
    try { await writeDisk(entries, true); }
    catch (error) { active = true; throw error; }
    versions?.postMessage("changed");
    location.reload();
  } catch (error) {
    showStatus("Impossible d’ouvrir ce fichier. " + (error.message || error));
  }
}

async function openWorkspace() {
  database = await openDatabase();
  const stored = await readDisk();
  await init();
  await start(document.querySelector("#app"), stored);
  showStatus("");
  for (const id of ["import", "restore", "backup"]) document.querySelector("#" + id).disabled = false;
  document.querySelector("#import").onclick = () => { cancel_picker(); choose("document"); };
  document.querySelector("#restore").onclick = () => { cancel_picker(); choose("backup"); };
  document.querySelector("#backup").onclick = () => {
    try {
      const day = new Date().toISOString().slice(0, 10);
      save_download(`GEDON-Plus-${day}.zip`, build_backup());
    } catch (error) { showStatus("Impossible de créer la copie. " + (error.message || error)); }
  };
  fileInput.onchange = handleFile;
  fileInput.addEventListener("cancel", cancel_picker);
  if (versions && !hasWebLock) versions.onmessage = () => {
    active = false;
    document.querySelector("#workspace").inert = true;
    for (const id of ["import", "restore", "backup"]) document.querySelector("#" + id).disabled = true;
    showStatus("La bibliothèque a changé dans un autre onglet. Actualisez cette fenêtre avant de poursuivre.");
  };
}

async function boot() {
  if (!android && "serviceWorker" in navigator) {
    try { window.watchForAppUpdate(await navigator.serviceWorker.register("./sw.js"), "GED&ON Plus"); }
    catch (error) { console.warn("L’accès hors connexion est indisponible.", error); }
  }
  document.querySelector("#update").onclick = () => {
    if (android) android.postMessage(JSON.stringify({action: "check-update"}));
    else window.dispatchEvent(new Event("pgi-check-update"));
  };
  if (!navigator.locks) return openWorkspace();
  await navigator.locks.request("gedon-plus-bibliotheque", {ifAvailable: true}, async lock => {
    if (!lock) return showStatus("GED&ON Plus est déjà ouvert dans un autre onglet.");
    hasWebLock = true;
    await openWorkspace();
    await new Promise(resolve => window.addEventListener("pagehide", resolve, {once: true}));
  });
}

boot().catch(error => showStatus("GED&ON Plus ne peut pas démarrer. " + (error.message || error)));
