
/* Visionneuse locale. Les URL sont dérivées uniquement des identifiants de pièces connus. */
const scopes={
  gedon:(p)=>"api/gedon/original?"+new URLSearchParams({id:p.id}),
  indy:(p)=>"api/compta/travail/justificatif-indy?"+new URLSearchParams({reference:p.reference}),
  gestion:(p)=>"api/compta/travail/justificatif-gestion?"+new URLSearchParams({source:p.source})
};
const GED_ID=/^[a-f\d]{64}$/;
function interpretable(p) {
  return p?.mime==="application/pdf" || ["image/jpeg","image/png"].includes(p?.mime);
}
function textPreview(p) {
  return p?.type==="gedon" && (/^text\/(plain|csv)(;|$)/.test(p.mime) ||
    /^application\/vnd\.openxmlformats-officedocument\.(wordprocessingml\.document|spreadsheetml\.sheet|presentationml\.presentation)$/.test(p.mime));
}
const previewable=p=>interpretable(p)||textPreview(p);
export function piecesEcriture(e={}) {
  const list=[];
  for(const p of e.pieces_gedon||[]) {
    if(typeof p?.id==="string" && GED_ID.test(p.id))
      list.push({type:"gedon",id:p.id,nom:p.nom||"Justificatif GED&ON",mime:p.mime||""});
  }
  if(e.piece_gestion && typeof e.piece_gestion.source==="string" && e.piece_gestion.source)
    list.push({type:"gestion",source:e.piece_gestion.source,nom:e.piece_gestion.nom||"Facture Gestion Plus",mime:"application/pdf",etat:e.piece_gestion.etat,message:e.piece_gestion.message||""});
  if(e.justificatif && typeof e.reference==="string" && e.reference)
    list.push({type:"indy",reference:e.reference,nom:"PDF Indy",mime:"application/pdf"});
  return list;
}
function scope(p) {
  if(!p||typeof p.nom!=="string") return "";
  if(p.type==="gedon" && typeof p.id==="string" && GED_ID.test(p.id)) return scopes.gedon(p);
  if(p.type==="indy" && typeof p.reference==="string" && p.reference) return scopes.indy(p);
  if(p.type==="gestion" && typeof p.source==="string" && p.source && ["conserve","reconstitue"].includes(p.etat)) return scopes.gestion(p);
  return "";
}
export function renduPieces(esc,pieces) {
  const preview=pieces.filter(p=>scope(p));
  const missing=pieces.filter(p=>p.type==="gestion"&&p.etat==="indisponible");
  return (preview.length?'<cp-piece-apercu data-pieces="'+esc(JSON.stringify(preview))+'"></cp-piece-apercu>':"")+
    missing.map(p=>'<p class="gestion-notes">'+esc(p.message||"Facture source indisponible.")+'</p>').join("");
}
function node(tag,text="",props={}) {
  const el=document.createElement(tag);
  if(text) el.textContent=text;
  Object.assign(el,props);
  return el;
}
function button(label,fn) {
  const btn=node("button",label,{type:"button"});
  btn.onclick=fn;
  return btn;
}
let module;
async function moteurPdf() {
  module ||= import("/epure/assets/pdfjs/pdf.min.mjs").then(pdf=>{
    pdf.GlobalWorkerOptions.workerSrc="/epure/assets/pdfjs/pdf.worker.min.mjs";
    return pdf;
  });
  return module;
}
const MAX_PDF=20*1024*1024;

class ApercuPiece extends HTMLElement {
  connectedCallback() {
    this.pieces=[];
    try { this.pieces=JSON.parse(this.dataset.pieces||"[]").filter(p=>scope(p)); } catch {}
    if(!this.pieces.length) return;
    this.classList.add("piece-apercu");
    this.board=node("div","",{className:"piece-apercu-visuel"});
    this.board.setAttribute("aria-label","Aperçu du document");
    this.status=node("p","",{className:"caption piece-apercu-statut"});
    this.status.setAttribute("role","status");
    this.nav=node("div","",{className:"row-actions piece-apercu-pages",hidden:true});
    this.prev=button("Page précédente",()=>this.renderPdf(this.indexPage-1));
    this.next=button("Page suivante",()=>this.renderPdf(this.indexPage+1));
    this.pageLabel=node("output");
    this.pageLabel.setAttribute("aria-live","polite");
    this.nav.append(this.prev,this.pageLabel,this.next);
    const top=node("div","",{className:"piece-apercu-entete"});
    if(!this.hasAttribute("data-flottant")) top.append(node("h3","Justificatifs"));
    if(this.pieces.length>1) {
      const field=node("label","Pièce à visualiser",{className:"gestion-field"});
      this.select=node("select");
      this.select.setAttribute("aria-label","Pièce à visualiser");
      this.pieces.forEach((p,i)=>this.select.append(node("option",p.nom,{value:String(i)})));
      field.append(this.select);
      top.append(field);
      this.select.onchange=()=>this.open(Number(this.select.value));
    }
    const actions=node("div","",{className:"row-actions"});
    if(!this.hasAttribute("data-flottant")) {
      this.large=button("Agrandir l’aperçu",()=>this.float());
      actions.append(this.large);
    }
    this.links=node("div","",{className:"piece-apercu-originaux"});
    this.links.setAttribute("aria-label","Accéder aux justificatifs");
    for(const piece of this.pieces) {
      const originalLabel=interpretable(piece)?"Ouvrir ":"Télécharger ";
      this.links.append(node("a",originalLabel+piece.nom,{className:"button",href:scope(piece),target:"_blank",rel:"noopener noreferrer"}));
    }
    this.info=node("p","",{className:"caption piece-apercu-info"});
    this.replaceChildren(top,actions,this.info,this.status,this.nav,this.board,this.links);
    const priority=this.pieces.findIndex(previewable);
    const initial=this.dataset.start===undefined?Math.max(priority,0):Number(this.dataset.start);
    this.open(this.pieces[initial]?initial:0,Number(this.dataset.page||1));
    this.observer=new ResizeObserver(()=>{
      if(!this.pdf || !this.widthAt || Math.abs(this.board.clientWidth-this.widthAt)<18) return;
      clearTimeout(this.timer);
      this.timer=setTimeout(()=>{if(this.pdf) this.renderPdf(this.indexPage||1);},120);
    });
    this.observer.observe(this.board);
  }
  disconnectedCallback() {
    this.observer?.disconnect();
    this.clearPreview();
  }
  clearPreview() {
    this.request?.abort();
    this.draw?.cancel();
    this.load?.destroy().catch(()=>{});
    this.pdf=null;
    this.load=null;
    this.draw=null;
    this.run=(this.run||0)+1;
    this.renders=(this.renders||0)+1;
    this.widthAt=0;
    clearTimeout(this.timer);
  }
  open(index,page=1) {
    this.clearPreview();
    this.index=index;
    if(this.select) this.select.value=String(index);
    const piece=this.pieces[index];
    if(!piece) return;
    const run=this.run,url=scope(piece);
    this.nav.hidden=true;
    this.board.replaceChildren();
    if(this.large) this.large.hidden=!previewable(piece);
    this.status.textContent="";
    this.info.textContent=piece.message||"";
    if(textPreview(piece)){
      this.board.hidden=false;
      this.status.textContent="Chargement de l’aperçu…";
      this.loadText(piece,run);
      return;
    }
    if(!interpretable(piece)) {
      this.board.hidden=true;
      this.status.textContent="Aperçu non disponible pour ce format. Téléchargez l’original pour le consulter.";
      return;
    }
    this.board.hidden=false;
    if(piece.mime!=="application/pdf") {
      this.status.textContent=piece.nom;
      const img=node("img","",{alt:piece.nom,decoding:"async"});
      img.onerror=()=>{if(this.run===run) this.error("Impossible d’afficher cette image.");};
      this.board.append(img);
      img.src=url;
      return;
    }
    this.status.textContent="Chargement du PDF…";
    this.pdfLoad(url,piece.nom,run,page);
  }
  async loadText(piece,run) {
    this.request=new AbortController();
    try {
      const url="api/gedon/apercu?"+new URLSearchParams({id:piece.id});
      const r=await fetch(url,{signal:this.request.signal,credentials:"same-origin",cache:"no-store"});
      if(!r.ok) throw Error("Aperçu indisponible.");
      const text=await r.json();
      if(text.mode!=="texte"||typeof text.texte!=="string") throw Error("Aperçu indisponible.");
      if(this.run!==run) return;
      this.status.textContent=piece.nom;
      this.info.textContent=text.tronque?"Extrait du document (aperçu partiel).":"Aperçu texte du document.";
      this.board.replaceChildren(node("pre",text.texte||"Aucun texte lisible.",{className:"piece-apercu-texte"}));
    } catch (error) {
      if(this.run===run&&error.name!=="AbortError") this.error("Aperçu indisponible. Téléchargez l’original.");
    }
  }
  async pdfLoad(url,nom,run,page) {
    this.request=new AbortController();
    try {
      const response=await fetch(url,{signal:this.request.signal,credentials:"same-origin",cache:"no-store"});
      if(!response.ok) throw Error("Le PDF est indisponible.");
      if(Number(response.headers.get("content-length"))>MAX_PDF) throw Error("Ce PDF est trop volumineux pour l’aperçu.");
      const bytes=new Uint8Array(await response.arrayBuffer());
      if(bytes.length>MAX_PDF) throw Error("Ce PDF est trop volumineux pour l’aperçu.");
      if(String.fromCharCode(...bytes.slice(0,5))!=="%PDF-") throw Error("L’original reçu n’est pas un PDF.");
      if(this.run!==run) return;
      const api=await moteurPdf();
      if(this.run!==run) return;
      this.load=api.getDocument({
        data:bytes, isEvalSupported:false, enableXfa:false, useWasm:false,
        standardFontDataUrl:"/epure/assets/pdfjs/standard_fonts/",
        cMapUrl:"/epure/assets/pdfjs/cmaps/",cMapPacked:true
      });
      const pdf=await this.load.promise;
      if(this.run!==run) return;
      this.pdf=pdf;
      this.status.textContent=nom;
      this.nav.hidden=pdf.numPages<=1;
      await this.renderPdf(page);
    } catch (error) {
      if(this.run===run && error.name!=="AbortError") this.error("Aperçu PDF indisponible. Essayez d’ouvrir l’original.");
    }
  }
  async renderPdf(n) {
    if(!this.pdf) return;
    const run=this.run, draw=++this.renders;
    this.draw?.cancel();
    const pageIndex=Math.max(1,Math.min(n,this.pdf.numPages));
    this.indexPage=pageIndex;
    try {
      const page=await this.pdf.getPage(pageIndex);
      if(this.run!==run || this.renders!==draw) return;
      this.widthAt=this.board.clientWidth;
      const vp=page.getViewport({scale:1});
      const width=Math.min(this.hasAttribute("data-flottant")?1050:850,Math.max(164,this.widthAt-24));
      const dpr=Math.min(window.devicePixelRatio||1,2);
      const screen=page.getViewport({scale:Math.min(width/vp.width,2500/vp.height)});
      const raster=page.getViewport({scale:screen.scale*dpr});
      const canvas=node("canvas");
      canvas.width=Math.ceil(raster.width);
      canvas.height=Math.ceil(raster.height);
      canvas.style.width=screen.width+"px";
      canvas.style.height=screen.height+"px";
      canvas.setAttribute("role","img");
      canvas.setAttribute("aria-label","Aperçu PDF, page "+pageIndex+" sur "+this.pdf.numPages);
      const task=this.draw=page.render({canvas,viewport:raster});
      await task.promise;
      if(this.run!==run || this.renders!==draw) return;
      this.board.replaceChildren(canvas);
      this.board.scrollTop=0;
      this.pageLabel.value=pageIndex+" / "+this.pdf.numPages;
      this.prev.disabled=pageIndex===1;
      this.next.disabled=pageIndex===this.pdf.numPages;
    } catch(error) {
      if(this.run===run && this.renders===draw && error.name!=="RenderingCancelledException") this.error("Cette page ne peut pas être affichée. Ouvrez l’original.");
    }
  }
  error(message) {
    this.board.hidden=true;
    this.board.replaceChildren();
    this.nav.hidden=true;
    this.status.textContent=message;
  }
  float() {
    if(!previewable(this.pieces[this.index])) return;
    const dialog=node("dialog","",{className:"piece-apercu-flottant"});
    dialog.setAttribute("aria-label","Aperçu agrandi du justificatif");
    const header=node("div","",{className:"dialog-head"});
    const back=button("Fermer l’aperçu agrandi",()=>dialog.close());
    header.append(node("h2","Justificatif en grand"),back);
    const viewer=node("cp-piece-apercu");
    viewer.dataset.pieces=JSON.stringify(this.pieces);
    viewer.dataset.start=String(this.index);
    viewer.dataset.page=String(this.indexPage||1);
    viewer.setAttribute("data-flottant","");
    dialog.append(header,viewer);
    document.body.append(dialog);
    dialog.addEventListener("close",()=>{dialog.remove();if(this.large?.isConnected) this.large.focus({preventScroll:true});},{once:true});
    dialog.addEventListener("cancel",ev=>ev.stopPropagation());
    dialog.showModal();
    back.focus();
  }
}
if(!customElements.get("cp-piece-apercu")) customElements.define("cp-piece-apercu",ApercuPiece);
