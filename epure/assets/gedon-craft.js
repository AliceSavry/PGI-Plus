// Real ArtCraft release bundles; the applications and licensing files are vendor byte-for-byte.
// Official same-document protocol: canvas[data-host="page"] receives / dispatches CustomEvent.
const pack={
  wordcraft:["WordCraft","0.21.0","wordcraft_canvas","wordcraft-web-b872e7deba1bf0a8","wordcraft_loading","docx","application/vnd.openxmlformats-officedocument.wordprocessingml.document"],
  gridcraft:["GridCraft","0.20.0","gridcraft_canvas","gridcraft-web-1e8d4f6cb124dea7","gridcraft_loading","xlsx","application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"],
  deckcraft:["DeckCraft","0.20.0","deckcraft_canvas","deckcraft-web-27935687ad1ad1bb","deckcraft_loading","pptx","application/vnd.openxmlformats-officedocument.presentationml.presentation"],
  pdfcraft:["PdfCraft","0.23.2","pdfcraft","pdfcraft-web-4f567adfec4b02d7","","pdf","application/pdf"]
};
const allowed={
  docx:pack.wordcraft[6],xlsx:pack.gridcraft[6],pptx:pack.deckcraft[6],pdf:pack.pdfcraft[6],
  png:"image/png",jpg:"image/jpeg",jpeg:"image/jpeg",txt:"text/plain",csv:"text/csv"
};
const ext=name=>String(name||"").split(".").at(-1).toLowerCase();
const MAX=10*1024*1024;
const TYPE="application/wasm";
const el=(tag,attrs={},...children)=>{
  const o=document.createElement(tag);
  for(const [k,v] of Object.entries(attrs))o.setAttribute(k,v);
  o.append(...children);return o;
};
const button=(txt,fn,cls="ghost")=>{
  const b=el("button",{type:"button",class:cls},txt);b.onclick=fn;return b;
};
let current;
export function monterCraft(target,{documents,ouvrir,classer}) {
  for(const [id,p] of Object.entries(pack)){
    const card=el("div",{class:"row-actions"});
    card.append(button("Ouvrir "+p[0],()=>lancer(id,{documents,ouvrir,classer}),"primary"));
    target.append(card);
  }
}
function lancer(id,{documents,ouvrir,classer}){
  if(current?.open)return;
  const [nom,version,canvasId,stem,loader,extension,mime]=pack[id];
  const canvas=el("canvas",{id:canvasId,"data-host":"page","aria-label":nom,style:"width:100%;height:100%;display:block;"});
  const status=el("p",{role:"status",class:"caption"},"Chargement de "+nom+"…");
  const help=el("p",{class:"caption"},"Enregistre dans l’éditeur, puis valide le classement dans GED&ON. L’original du coffre ne sera pas remplacé."+(id==="deckcraft"?" Pour classer une nouvelle présentation, choisis PPTX dans Enregistrer sous.":""));
  const workspace=el("div",{style:"min-height:320px;height:min(63vh,760px);position:relative;background:#e6e6e6;border-radius:10px;overflow:hidden;"},canvas);
  if(loader)workspace.append(el("small",{id:loader,style:"position:absolute;inset:1rem;pointer-events:none;"},nom+" : chargement…"));
  const heading=el("h2",{id:"titre-craft-gedon"},nom+" · "+version);
  const recent=el("select",{"aria-label":"Pièce du coffre à ouvrir"});
  recent.append(el("option",{value:""},"Choisir une pièce du coffre…"));
  for(const d of documents.filter(d=>!d.remplace_par&&ext(d.nom)===extension)){
    recent.append(el("option",{value:d.id},d.classement.titre||d.nom));
  }
  recent.disabled=true;
  const choose=el("input",{type:"file",accept:"."+extension,"aria-label":"Ouvrir un fichier depuis cet ordinateur"});
  choose.disabled=true;
  const dia=el("dialog",{"aria-labelledby":"titre-craft-gedon",style:"width:min(97vw,1500px);max-width:97vw;max-height:97vh;box-sizing:border-box;"});
  document.body.append(dia);
  const dir=new URL("craft/"+id+"-"+version+"/",import.meta.url);
  if(id==="pdfcraft") {
    const opt=el("meta",{name:"pdfcraft-ocr-worker",content:new URL("pdfcraft-ocr-worker-d9a7ea5f70977e3a_loader.js",dir).href});
    document.head.append(opt);
    // The pinned PdfCraft build resolves these two non-document resources
    // relative to the host page. Keep them on the local vendor path rather
    // than requesting them under the selected GED dossier route.
    const realFetch=window.fetch.bind(window);
    window.fetch=(resource,options)=>{
      if(typeof resource==="string"&&/^models\/(text-detection|text-recognition)\.onnx$/.test(resource))
        return realFetch(new URL(resource,dir),options);
      return realFetch(resource,options);
    };
  }
  current=dia;
  let dirty=false, candidate=null,busy=false,ready=false,from=null, changing=false;
  const warning=e=>{if(dirty||candidate||busy){e.preventDefault();e.returnValue="";}};
  window.addEventListener("beforeunload",warning);
  const close=()=> {
    if(busy)return;
    if((dirty||candidate)&&!confirm("Quitter cet atelier sans classer le document ? Les changements non classés seront perdus."))return;
    window.removeEventListener("beforeunload",warning);
    dia.close();
    // The upstream WASM runner cannot be disposed/rebound from JS. Restart the same GED screen
    // on explicit exit, after document persistence or a deliberate discard, not on changes.
    location.reload();
  };
  dia.addEventListener("cancel",e=>{e.preventDefault();close();});
  const enregistrer=button("Classer dans GED&ON",async()=>{
    if(!candidate||busy)return;
    busy=true; enregistrer.disabled=true;
    const draft=candidate;
    try{
      await classer(draft.file,from,()=>{
        if(candidate===draft){candidate=null;dirty=false;}
        status.textContent="Fichier enregistré dans le coffre local.";
        window.removeEventListener("beforeunload",warning);
        dia.close();
        // Dismiss pending runtime after native classification dialog is closed and route assigned.
        setTimeout(()=>location.reload(),25);
      });
      const classement=document.getElementById("formulaire");
      if(classement?.open)classement.addEventListener("close",()=>{busy=false;enregistrer.disabled=!candidate;},{once:true});
      else {busy=false;enregistrer.disabled=!candidate;}
    }catch(error){status.textContent="Classement impossible : "+error.message;busy=false;enregistrer.disabled=false;}
  },"primary");
  enregistrer.disabled=true;
  const quit=button("Quitter l’atelier",close);
  dia.append(el("div",{class:"stack"},heading,help,el("div",{class:"row-actions"},recent,choose,enregistrer,quit),status,workspace));
  dia.showModal();
  const openNew=async(name,getBytes,doc)=>{
    if(!ready||changing)return;
    if((dirty||candidate)&&!confirm("Ouvrir un autre fichier sans classer le travail en cours ?"))return;
    changing=true;
    try {
      const bytes=await getBytes();
      if(bytes.byteLength>MAX||!bytes.byteLength)throw Error("La taille doit être comprise entre 1 octet et 10 Mo.");
      candidate=null;enregistrer.disabled=true;dirty=false;from=doc;
      canvas.dispatchEvent(new CustomEvent(id+":open",{detail:{name,bytes}}));
      status.textContent="Fichier ouvert pour travail. L’original du coffre ne sera pas écrasé.";
    }catch(error){status.textContent="Ouverture impossible : "+error.message;}
    finally{changing=false;}
  };
  recent.addEventListener("change",()=>{
    const d=documents.find(d=>d.id===recent.value);
    recent.value="";
    if(d)openNew(d.nom,()=>ouvrir(d),d);
  });
  choose.addEventListener("change",()=>{
    const file=choose.files?.[0];choose.value="";
    if(file&&ext(file.name)===extension)openNew(file.name,()=>file.arrayBuffer(),null);
  });
  canvas.addEventListener(id+":ready",e=>{
    if(e.detail?.appVersion!==version){status.textContent="Version "+nom+" différente de celle vérifiée."; return;}
    ready=true;recent.disabled=false;choose.disabled=false;
    status.textContent=nom+" prêt. Ouvre une pièce ou commence un document.";
  });
  canvas.addEventListener(id+":failed",e=>{status.textContent="Éditeur indisponible : "+String(e.detail?.error||"moteur graphique non disponible");});
  canvas.addEventListener(id+":dirty",e=>{
    dirty=e.detail?.dirty===true;
    if(dirty&&candidate&&!busy){
      candidate=null;enregistrer.disabled=true;
      status.textContent="Le document a changé depuis le dernier enregistrement. Enregistre de nouveau avant de le classer.";
    }
  });
  canvas.addEventListener(id+":save",e=>{
    if(!ready||busy)return;
    const bytes=e.detail?.bytes;
    const name=String(e.detail?.name||"").split(/[\\/]/).at(-1)?.trim();
    const type=allowed[ext(name)];
    if(!name||name.length>200||!type||!(bytes instanceof ArrayBuffer||bytes instanceof Uint8Array)||!bytes.byteLength||bytes.byteLength>MAX){
      candidate=null;enregistrer.disabled=true;
      status.textContent="Enregistrement refusé : choisis un format GED&ON (DOCX, XLSX, PPTX, PDF…) et un fichier de 10 Mo maximum.";dirty=true;return;
    }
    candidate={file:new File([bytes],name,{type})};enregistrer.disabled=false;
    status.textContent="Fichier préparé. Clique sur « Classer dans GED&ON » pour l’enregistrer sur le disque.";
  });
  const wasm=new URL(stem+"_bg.wasm",dir);
  import(new URL(stem+".js",dir).href).then(async m=>{
    const response=await fetch(wasm);
    if(!response.ok||!response.headers.get("content-type")?.startsWith(TYPE))throw Error("WebAssembly local absent ou type de fichier incorrect.");
    await m.default({module_or_path:response});
  }).catch(e=>{status.textContent="Chargement impossible : "+e.message;});
}
