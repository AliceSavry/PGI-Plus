/* The build inserts the version and the list of application resources. */
const PREFIX = "pgi-plus-gestion-plus-tablette-";
const CACHE = PREFIX + "1.1.9";
const SCOPE = self.registration.scope;
const FILES = new Set(["app.js", "application.zip", "files.js", "gestion-plus-icon.png", "index.html", "manifest.webmanifest", "pwa-updates.js", "runtime/LICENSE", "runtime/libopenssl-1.1.1w.zip", "runtime/pyodide-lock.json", "runtime/pyodide.asm.js", "runtime/pyodide.asm.wasm", "runtime/pyodide.js", "runtime/python_stdlib.zip", "runtime/ssl-1.0.0-cp313-cp313-pyemscripten_2025_0_wasm32.whl", "start.js", "style.css"].map((file) => new URL(file, SCOPE).href));
const INDEX = new URL("index.html", SCOPE).href;
const API_URL = new URL("api/", SCOPE).href;
const RUNTIME = new URL("runtime/", SCOPE).href;
const networkFetch = self.fetch.bind(self);

importScripts("./runtime/pyodide.js", "./runtime/pyodide.asm.js");

self.fetch = async (input, options) => {
  const url = new URL(input instanceof Request ? input.url : input, SCOPE).href;
  if (url.startsWith(RUNTIME)) return resource(url);
  return networkFetch(input, options);
};

let runtime;
let queue = Promise.resolve();

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll([...FILES])));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys().then((keys) => Promise.all(keys
    .filter((key) => key.startsWith(PREFIX) && key !== CACHE)
    .map((key) => caches.delete(key)))).then(() => self.clients.claim()));
});

self.addEventListener("message", (event) => {
  if (event.data === "APPLY_UPDATE") event.waitUntil(self.skipWaiting());
});

async function resource(url) {
  const cache = await caches.open(CACHE);
  return await cache.match(url) || networkFetch(url);
}

function syncData(py, load) {
  return new Promise((resolve, reject) => {
    py.FS.syncfs(load, (error) => error ? reject(error) : resolve());
  });
}

async function openRuntime() {
  const py = await loadPyodide({ indexURL: RUNTIME });
  await py.loadPackage("ssl");
  const archive = await (await resource(new URL("application.zip", SCOPE).href)).arrayBuffer();
  py.unpackArchive(archive, "zip", { extractDir: "/gestion-plus-code" });
  py.FS.mkdir("/gestion-plus-local");
  py.FS.mount(py.FS.filesystems.IDBFS, {}, "/gestion-plus-local");
  await syncData(py, true);
  py.runPython("import sys; sys.path.insert(0, '/gestion-plus-code'); from bridge import handle");
  await syncData(py, false);
  return { py, handle: py.globals.get("handle") };
}

async function respond(request, clientId) {
  const writing = !["GET", "HEAD"].includes(request.method);
  if (writing) {
    const client = clientId && await self.clients.get(clientId);
    if (!client || !client.url.startsWith(SCOPE)) return new Response(null, { status: 403 });
  }
  try {
    runtime ??= openRuntime().catch((error) => { runtime = undefined; throw error; });
    const { py, handle } = await runtime;
    const url = new URL(request.url);
    const path = "/api/" + request.url.slice(API_URL.length).split("?", 1)[0] + url.search;
    const input = new Uint8Array(await request.arrayBuffer());
    const payload = JSON.parse(handle(path, request.method, request.headers.get("Content-Type") || "", input));
    if (writing && payload.status < 400) {
      try {
        await syncData(py, false);
      } catch (error) {
        runtime = undefined;
        throw error;
      }
    }
    const body = request.method === "HEAD" || [204, 304].includes(payload.status)
      ? null : Uint8Array.from(atob(payload.body), (char) => char.charCodeAt(0));
    return new Response(body, { status: payload.status, headers: payload.headers });
  } catch (error) {
    console.error("Gestion Plus tablette", error);
    return Response.json({ ok: false, error: "La base locale est momentanément indisponible." }, { status: 503 });
  }
}

self.addEventListener("fetch", (event) => {
  const {request} = event;
  if (request.url.startsWith(API_URL)) {
    const result = queue.then(() => respond(request, event.clientId));
    queue = result.catch(() => undefined);
    event.respondWith(result);
    return;
  }
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  const isEntry = request.mode === "navigate" &&
    (url.pathname === new URL(SCOPE).pathname || url.pathname === new URL(INDEX).pathname) &&
    url.origin === self.location.origin;
  if (isEntry || FILES.has(url.href)) event.respondWith(resource(isEntry ? INDEX : url.href));
});
