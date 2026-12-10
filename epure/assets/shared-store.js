/* Adaptateur des éditions historiques. La base serveur est la référence. */
(() => {
  const script = document.currentScript;
  const endpoint = script.dataset.endpoint;
  const initial = JSON.parse(document.getElementById("solution-state").textContent);
  let revision = initial.revision;
  let cache = initial.contenu === null ? null : JSON.stringify(initial.contenu);
  let pending = Promise.resolve();
  let failed = false;
  let waiting = 0;
  let timer;
  function message(text) {
    let banner = document.getElementById("suite-storage-message");
    if (!banner) {
      banner = document.createElement("p");
      banner.id = "suite-storage-message";
      banner.setAttribute("role","alert");
      Object.assign(banner.style,{position:"fixed",right:"12px",bottom:"12px",zIndex:9999,
        maxWidth:"440px",background:"#7a292d",color:"white",padding:"12px",borderRadius:"9px"});
      document.body.append(banner);
    }
    banner.textContent = text;
    banner.hidden = !text;
  }
  async function save(value) {
    if (failed) return;
    if (value === lastSaved) return;
    const response = await fetch(endpoint,{method:"POST",
      headers:{"Content-Type":"application/json"},
      body:JSON.stringify({revision,contenu:JSON.parse(value)})});
    const result = await response.json();
    if (!response.ok) throw new Error(result.error);
    revision = result.revision;
    lastSaved = value;
  }
  let lastSaved = cache;
  function flush() {
    clearTimeout(timer);
    if (failed || cache === lastSaved || !cache) return;
    const value = cache;
    waiting += 1;
    pending = pending.then(()=>save(value)).catch(error=>{
      failed = true;
      message(error.message || "Enregistrement impossible. Exportez une copie avant de fermer.");
    }).finally(()=>{ waiting -= 1; });
  }
  window.SolutionShared = {
    get: () => cache,
    set: value => {
      if (value === cache) return;
      cache = value;
      clearTimeout(timer);
      timer = setTimeout(flush,250);
    },
  };
  document.addEventListener("visibilitychange",()=>{ if (document.hidden) flush(); });
  window.addEventListener("beforeunload",event=>{
    if (waiting || cache !== lastSaved) {
      flush();
      event.preventDefault();
      event.returnValue = "";
    }
  });
})();
