import {extensionsProjets} from "./projets.js";
import {extensionsRisk} from "./risk.js";
import {GEDNative} from "./assets/gedon-native.js";
import {extensionsCompta} from "./compta.js";
import {gestionMetier} from "./gestion.js";
import {parametresDossier} from "./parametres.js";
import {banqueCompta} from "./banque.js";
import {planification} from "./planif.js";
import {outils} from "./outils.js";
import {activerTableaux} from "./tableaux.js";
import {applications, widgets, rubriques, rubriquesTitres} from "./registre.js";

const $ = selector => document.querySelector(selector);
const scope = location.pathname.match(/^\/d\/([a-f0-9]{32})\/?$/)?.[1];
const base = scope ? `/d/${scope}/` : "/";
const colors = ["dark","accent","panel","base","nav","light"];
const currency = new Intl.NumberFormat("fr-FR", {style:"currency",currency:"EUR"});
const date = value => /^\d{4}-\d{2}-\d{2}$/.test(value) ? value.split("-").reverse().join("/") : "";
const euro = n => currency.format(n / 100);
const esc = value => String(value ?? "").replace(/[&<>"']/g, c =>
  ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
const normaliser = value => String(value).normalize("NFD").replace(/\p{Diacritic}/gu,"").toLowerCase();
const urlFor = (id, view = "") => `${base}#${id}${view ? "/"+view : ""}`;

let dossiers = [], espace, period, active, view, app, layout, selected, editing = false;
let introTimer, introFocus, toastTimer;
let requestVersion = 0, formDirty = false, saving = false;
const main = $("#contenu");
const content = document.createElement("section");
let donnees = {};
main.append(content);

function local(key, fallback) {
  try { return JSON.parse(localStorage.getItem("epure:"+key)) ?? fallback; }
  catch { return fallback; }
}
function remember(key, value) {
  try { localStorage.setItem("epure:"+key, JSON.stringify(value)); }
  catch { notify("Les préférences du navigateur n’ont pas pu être enregistrées."); }
}
function notify(text) {
  clearTimeout(toastTimer);
  $("#statut").textContent = text;
  toastTimer = setTimeout(() => $("#statut").textContent = "", 6000);
}
async function request(path, data, method="POST") {
  const response = await fetch(path, data === undefined ? undefined : {
    method, headers:{"Content-Type":"application/json"}, body:JSON.stringify(data)
  });
  const result = await response.json();
  if (!response.ok || result.ok === false) throw new Error(result.error || result.message || "Opération indisponible.");
  return result;
}
const call = (path, data) => request(base+"api/"+path, data);
const action = (label, name, key = "", className = "") =>
  `<button class="${className}" data-action="${name}" data-key="${esc(key)}">${label}</button>`;
const link = (label, href, className = "") => `<a class="button ${className}" href="${esc(href)}">${label}</a>`;
const itemList = (items, render, empty) => items.length ? items.map(render).join("") : `<p class="empty">${empty}</p>`;
const metrics = items => items.map(([name,value]) =>
  `<div class="indicateur"><span>${esc(name)}</span><strong>${esc(value)}</strong></div>`).join("");

const icon = name => `<svg class="glyph" aria-hidden="true"><use href="#${name}"></use></svg>`;
const moduleIcon = a => `<span class="module-mark" style="--module:${a.colors[0]};--tint:${a.colors[2]}">${icon(a.id)}</span>`;

function nav() {
  $("#pastilles").innerHTML = applications.slice(0,8).map(a => {
    const label = a.name + (a.status === "planned" ? " · En préparation" : "");
    return `<a class="button pastille ${a.status}" style="--orb:${a.colors[0]};--tint:${a.colors[2]}" href="${urlFor(a.id)}"
      aria-label="${esc(label)}" title="${esc(label)}" ${active === a.id && scope ? 'aria-current="page"' : ""}>${icon(a.id)}</a>`;
  }).join("") + action(icon("plus"),"apps","","pastille more");
  const more = $("#pastilles").lastElementChild;
  more.setAttribute("aria-label", "Toutes les applications");
  more.title = "Toutes les applications";
  $("#window-actions").hidden = !scope;
  $("#navigation").hidden = !scope;
  if (!scope) return;
  const extras=(rubriques[active]||[]).filter(r=>rubriquesActives().includes(r.id));
  const navLink=([key,label,mark])=>`<a href="${urlFor(active,key)}" ${(key===view||key&&view.startsWith(key+"-")) ? 'aria-current="page"' : ""}>${icon(mark)}${label}</a>`;
  const personnalisation=rubriques[active] ? navLink(["rubriques","Personnaliser "+rubriquesTitres[active],"settings"]) : "";
  $("#navigation").innerHTML = `<a class="workspace-switch" href="/" title="Changer de dossier">${icon("folder")}<span><small>Dossier ouvert</small><strong>${esc(espace.entreprise)}${espace.enseignement?" · Enseignement":""}</strong></span>${icon("switch")}</a>
    <div class="rail-section"><span class="rail-label">${esc(app.name)}</span><nav aria-label="Rubriques">
      ${app.navigation.map(navLink).join("")}
      ${extras.length?`<span class="rail-label gestion-rail-extras">Mon espace</span>${extras.map(r=>navLink([r.id,r.label,r.icon])).join("")}`:""}
      ${personnalisation}
      ${navLink(["parametres","Paramètres du dossier","settings"])}</nav></div>
    <div class="rail-bottom">${action(icon("settings")+"Préférences","preferences")}</div>`;
}
function rubriquesActives() {
  const values=local(`${active}:rubriques:${scope}`,[]);
  return Array.isArray(values)?values:[];
}
function basculerRubrique(id) {
  const enabled=rubriquesActives();
  remember(`${active}:rubriques:${scope}`,enabled.includes(id)?enabled.filter(key=>key!==id):[...enabled,id]);
}
function catalogueRubriques() {
  return title("Personnaliser "+rubriquesTitres[active],"Choisissez les rubriques à afficher pour ce dossier")+
    `<div class="gestion-modules">${rubriques[active].map(r=>{
      const on=rubriquesActives().includes(r.id);
      return `<article class="card gestion-module"><div class="gestion-module-icon">${icon(r.icon)}</div>
        <div><h2>${esc(r.label)}</h2><p class="caption">${esc(r.detail)}</p></div><div class="row-actions">
        <button type="button" class="${on?"":"primary"}" data-action="rubrique-module" data-key="${r.id}" aria-pressed="${on}">${on?"Retirer de mon espace":"Ajouter à mon espace"}</button>
        ${on?link("Ouvrir",urlFor(active,r.id)):""}</div></article>`;
    }).join("")}</div>`;
}
function theme() {
  app.colors.forEach((value,i) => document.documentElement.style.setProperty("--"+colors[i],value));
}
function title(name, subtitle = "", buttons = "") {
  return `<div class="page-head"><div class="page-heading">${scope ? moduleIcon(app) : ""}<div><h1>${esc(name)}</h1>${subtitle ? `<p class="sub">${esc(subtitle)}</p>` : ""}</div></div><div class="row-actions">${buttons}</div></div>`;
}
function home() {
  const preferred = location.hash ? active : null;
  const href = d => `/d/${d.id}/${preferred ? "#"+preferred : ""}`;
  return `<div class="accueil"><div class="hero"><div class="hero-copy"><h1>Choisir un dossier</h1>
    <p>Ouvrez le dossier d’une entreprise pour retrouver ses projets, ses pièces de gestion et sa comptabilité.</p>
    ${action(icon("plus")+"Nouveau dossier","dossier")}</div>
    <div class="hero-art" aria-hidden="true"><img src="/epure/assets/monogramme-clair.svg" alt=""></div></div>
    <div class="launcher-body"><section><div class="section-head"><h2>Vos dossiers <span class="count">${dossiers.length}</span></h2>${action(icon("settings")+"Préférences","preferences")}</div>
    <div class="folder-grid">${itemList(dossiers, d => `<a class="folder" href="${href(d)}"><span class="folder-icon">${icon("folder")}</span><span class="folder-name"><strong>${esc(d.nom)}</strong><small>Exercice ${esc(d.exercice)}${d.enseignement?" · Enseignement":""}</small></span>${icon("arrow")}</a>`, "Créez un dossier de travail pour commencer.")}</div></section>
    <section class="launcher-apps"><h2>Module à ouvrir</h2><div class="app-list">${applications.filter(a=>a.status==="available" || a.id===preferred).map(a=>`<a href="#${a.id}" ${preferred===a.id?'aria-current="true"':""}>${moduleIcon(a)}<span>${esc(a.name)}${a.status==="planned"?" · En préparation":""}</span>${preferred===a.id?' <small>Sélectionnée</small>':""}</a>`).join("")}</div></section></div></div>`;
}
function preferenceKey() { return `bento:${scope}:${active}`; }
function readLayout() {
  const saved = local(preferenceKey(), {});
  const rows = saved?.version === 1 && Array.isArray(saved.cards) ? saved.cards : [];
  const available = new Map(widgets.map(w => [w.id,w]));
  const valid = [];
  for (const row of rows) {
    if (!row || !available.has(row.id)) continue;
    const def = available.get(row.id);
    available.delete(row.id);
    valid.push({...def, span:[4,6,8,12].includes(row.span) ? row.span : def.span,
      height:["compact","standard","etendue"].includes(row.height) ? row.height : def.height,
      hidden:row.hidden === true});
  }
  return [...valid,...available.values()];
}
function updateLayout(render = true) {
  remember(preferenceKey(),{version:1,cards:layout});
  if (render) show();
}
function placeWidget(id, to) {
  const pos=layout.findIndex(w=>w.id===id);
  if(pos<0 || !Number.isInteger(to) || to<0 || to>=layout.length || pos===to) return false;
  layout.splice(to,0,layout.splice(pos,1)[0]);
  updateLayout();
  notify(layout[to].title+" déplacé. Position "+(to+1)+" sur "+layout.length+".");
  return true;
}
function focusMoveWidget(id) {
  [...content.querySelectorAll("[data-move-widget]")].find(el=>el.dataset.moveWidget===id)?.focus({preventScroll:true});
}
function beginWidgetMove(ev,handle) {
  if(!editing||ev.button!==0||!ev.isPrimary) return;
  const grid=handle.closest(".bento[data-widget-grid]"), card=handle.closest("[data-widget-id]");
  if(!grid||!card) return;
  const id=card.dataset.widgetId, pid=ev.pointerId;
  const origin=[ev.clientX,ev.clientY];
  let at=null, started=false, marker=null, frame=0, stop=false, last;
  const clear=()=>{
    if(marker)delete marker.dataset.widgetDrop;
    marker=null;at=null;
  };
  const hint=(x,y)=>{
    if(!grid.isConnected||!editing) {clear();return;}
    const r=grid.getBoundingClientRect();
    if(x<r.left-10||x>r.right+10||y<r.top-10||y>r.bottom+10) {clear();return;}
    const cards=[...grid.querySelectorAll(":scope > [data-widget-id]")];
    const hit=document.elementFromPoint(x,y)?.closest("[data-widget-id]");
    let target=grid.contains(hit)?hit:null;
    if(!target) {
      // Dans l’espace entre les cartes, utiliser l’emplacement le plus proche.
      let min=Infinity;
      for(const row of cards) {
        const b=row.getBoundingClientRect();
        const dist=Math.hypot(Math.max(b.left-x,x-b.right,0),Math.max(b.top-y,y-b.bottom,0));
        if(dist<min){min=dist;target=row;}
      }
    }
    if(!target||target===card){clear();return;}
    const b=target.getBoundingClientRect();
    const side=b.width<r.width*.88;
    const edge=Math.min(24,b.height*.17);
    const vertical=!side || y<=b.top+edge || y>=b.bottom-edge;
    const after=vertical ? y>(b.top+b.bottom)/2 : x>(b.left+b.right)/2;
    const from=cards.indexOf(card), dest=cards.indexOf(target);
    const i=dest+(after?1:0)-(from<dest+(after?1:0)?1:0);
    if(i===from){clear();return;}
    if(marker&&marker!==target)delete marker.dataset.widgetDrop;
    if(from<0||dest<0){clear();return;}
    marker=target;
    marker.dataset.widgetDrop=vertical?(after?"bottom":"top"):(after?"right":"left");
    at=i;
  };
  const tick=()=>{
    frame=0;
    if(stop||!started||!last||!grid.isConnected)return;
    const [x,y]=last, r=grid.getBoundingClientRect();
    if(x<r.left-30||x>r.right+30)return;
    const anchor=Math.min(75,window.innerHeight/5);
    const step=y<anchor?-Math.ceil((anchor-y)/6):y>window.innerHeight-anchor?Math.ceil((y-(window.innerHeight-anchor))/6):0;
    if(step) {
      const was=window.scrollY;
      window.scrollBy(0,Math.max(-18,Math.min(18,step)));
      if(was!==window.scrollY)hint(x,y);
      frame=requestAnimationFrame(tick);
    }
  };
  const move=e=>{
    if(e.pointerId!==pid)return;
    const [x,y]=[e.clientX,e.clientY];
    if(!started&&Math.hypot(x-origin[0],y-origin[1])<7)return;
    if(!started) {
      started=true;
      card.classList.add("widget-en-deplacement");
      grid.classList.add("bento-en-deplacement");
    }
    e.preventDefault();
    last=[x,y];hint(x,y);
    if(!frame)frame=requestAnimationFrame(tick);
  };
  const clean=()=>{
    if(stop)return;
    stop=true;
    if(frame)cancelAnimationFrame(frame);
    handle.removeEventListener("pointermove",move);
    handle.removeEventListener("pointerup",end);
    handle.removeEventListener("pointercancel",cancel);
    handle.removeEventListener("lostpointercapture",cancel);
    document.removeEventListener("keydown",key);
    card.classList.remove("widget-en-deplacement");
    grid.classList.remove("bento-en-deplacement");
    clear();
    if(handle.hasPointerCapture(pid))handle.releasePointerCapture(pid);
  };
  const cancel=e=>{if(e.pointerId===pid)clean();};
  const key=e=>{if(e.key==="Escape"&&started){e.preventDefault();clean();}};
  const end=e=>{
    if(e.pointerId!==pid||stop)return;
    if(started)hint(e.clientX,e.clientY);
    const to=at;
    clean();
    if(started&&to!==null&&placeWidget(id,to))focusMoveWidget(id);
  };
  handle.setPointerCapture(pid);
  handle.addEventListener("pointermove",move);
  handle.addEventListener("pointerup",end);
  handle.addEventListener("pointercancel",cancel);
  handle.addEventListener("lostpointercapture",cancel);
  document.addEventListener("keydown",key);
}
function chiffresCompta(books, drafts, propositions, periode) {
  const within = e => periode.debut <= e.date && e.date <= periode.fin;
  // Les copies/imports indépendants ne sont pas un deuxième journal du dossier.
  const book = books.find(b => b.tenue_solution === true);
  const validated = (book?.ecritures||[]).filter(e=>e.statut==="validee" && within(e));
  let charges=0, produits=0;
  for (const e of validated) for (const l of e.lignes) {
    if (l.compte.startsWith("6")) charges+=l.debit-l.credit;
    if (l.compte.startsWith("7")) produits+=l.credit-l.debit;
  }
  return {tenue:!!book, valid:validated.length, drafts:drafts.ecritures.filter(within).length,
    propositions:propositions.filter(e=>within(e)&&e.statut_compta==="proposition").length,
    charges, produits,
    recent:validated.slice(-4).reverse().map(e=>({id:e.id, livre:book.id, numero:e.numero,
      reference:e.reference||e.libelle||e.numero, date:e.date, journal:e.journal}))};
}

async function chargerAccueilCompta(periode) {
  const query = new URLSearchParams({debut:periode.debut,fin:periode.fin});
  const [books,drafts,proposal] = await Promise.all([
    call("journaux"),call("compta/travail/espace"),call("ecritures?"+query)
  ]);
  return chiffresCompta(books,drafts,proposal,periode);
}

let accueilComptaEnCours = false;
async function actualiserAccueilCompta(manuel=false) {
  if (!scope || active!=="compta" || view || !period || content.inert || saving ||
      (!manuel && (editing || document.hidden || document.querySelector("dialog[open]"))) ||
      accueilComptaEnCours) return;
  const version=requestVersion;
  accueilComptaEnCours=true;
  try {
    const next=await chargerAccueilCompta(period);
    if (requestVersion!==version || active!=="compta" || view) return;
    if (JSON.stringify(next)!==JSON.stringify(donnees.accueilCompta)) {
      donnees.accueilCompta=next;
      // Sur la vue d’ensemble uniquement, conserver le focus de l’utilisateur.
      const current=document.activeElement;
      const href=current?.getAttribute("href");
      const actionId=current?.dataset.action;
      const key=current?.dataset.key;
      show();
      if (href || actionId) [...content.querySelectorAll("a[href],button[data-action]")]
        .find(el=>href ? el.getAttribute("href")===href : el.dataset.action===actionId && el.dataset.key===key)?.focus({preventScroll:true});
    }
    if (manuel) notify("Vue d’ensemble actualisée.");
  } catch(e) {
    if (manuel && requestVersion===version) notify(e.message);
  } finally { accueilComptaEnCours=false; }
}

function strategy() {
  const report = espace.analytique.projets;
  const stats = espace.indicateurs;
  const byApp = {
    gestion:[euro(Math.round(stats.ca*100)),"Chiffre d’affaires net HT · "+stats.year],
    compta:[donnees.accueilCompta?.valid??"—","Écritures validées sur la période"],
    projet:[`${report.reduce((sum,p)=>sum+(p.terminees||0),0)} / ${report.reduce((sum,p)=>sum+(p.taches||0),0)}`,
      "Tâches terminées dans les projets du dossier"],
    planif:[espace.creneaux.length,"Créneaux et journées de formation enregistrés"],
    risk:[espace.risk?.fiches,"Fiches de risque · "+espace.risk?.nom],
    gedon:[donnees.documents?.length??"—","Documents conservés dans le coffre"],
  };
  const [value, label] = byApp[active];
  const monthly = active === "gestion" ? salesChart(stats.monthly,stats.year) : "";
  const done = report.reduce((sum,p)=>sum+(p.terminees||0),0);
  const tasks = report.reduce((sum,p)=>sum+(p.taches||0),0);
  const progress = active === "projet" && tasks ? `<progress aria-label="Avancement des tâches" value="${done}" max="${tasks}"></progress>` : "";
  return `<div class="strategic-data"><div><p class="value">${esc(value)}</p><small>${esc(label)}</small>${progress}</div>${monthly}</div>`;
}

function salesChart(values, year) {
  if (!Array.isArray(values) || values.length !== 12) return "";
  const low=Math.min(0,...values), high=Math.max(0,...values), range=high-low || 1;
  const y=v=>46-(v-low)/range*39;
  const months=["Jan","Fév","Mar","Avr","Mai","Juin","Juil","Août","Sep","Oct","Nov","Déc"];
  const marks=values.map((v,i)=>`<g><title>${months[i]} · ${euro(Math.round(v*100))}</title>
    <rect x="${4+i*16}" y="${Math.min(y(v),y(0))-0.5}" width="9" height="${Math.max(1,Math.abs(y(v)-y(0)))}" rx="1.5"/></g>`).join("");
  return `<figure class="trend"><figcaption>CA mensuel HT · ${esc(year)}</figcaption><svg viewBox="0 0 195 52" role="img" aria-label="Chiffre d’affaires mensuel" ><desc>${values.map((v,i)=>months[i]+" "+euro(Math.round(v*100))).join(", ")}</desc><path d="M1 7h192 M1 26h192 M1 46h192"/>${marks}</svg><div><span>Jan.</span><span>Déc.</span></div></figure>`;
}
function workspaceCards() {
  const projects = espace.analytique.projets;
  const stats = espace.indicateurs;
  const total = field => euro(projects.reduce((sum,p) => sum+p[field],0));
  const recent = active === "projet" ? projects.slice(-4).reverse().map(p => [p.nom,euro(p.marge)]) :
    active === "planif" ? espace.creneaux.slice(-4).reverse().map(s => [s.nom,date(s.date)]) :
    active === "compta" ? [] :
    active === "risk" ? (donnees.risk.contenu.dossiers.find(d=>d.id===donnees.risk.contenu.active)?.state?.risks||[]).filter(r=>r?.title).slice(-4).reverse().map(r=>[r.title,r.owner||"—"]) :
    active === "gestion" ? espace.pieces.slice(0,4).map(p => [`${p.nom} · ${p.tiers}`,euro(p.ttc)]) : [];
  const ged=active==="gedon";
  const docs=ged?[...(donnees.documents||[])].sort((a,b)=>(b.depose_le||"").localeCompare(a.depose_le||"")):[];
  const inbox=ged?donnees.inbox:null;
  const recues=inbox?.pieces||[];
  const todo=recues.filter(p=>p.etat==="recu").length;
  const attente=recues.filter(p=>p.etat==="attente_ecriture").length;
  const rejetees=recues.filter(p=>p.etat==="rejete").length;
  const widgetContent = {
    strategie:strategy(),
    indicateurs: ged?metrics([["À traiter",inbox?todo+attente:"—"],
      ["Documents référencés",donnees.solutionRefs?.references?.length??"—"]]) : active === "compta" ? metrics([
      ["Charges comptabilisées",donnees.accueilCompta?.tenue?euro(donnees.accueilCompta.charges):"—"],
      ["Produits comptabilisés",donnees.accueilCompta?.tenue?euro(donnees.accueilCompta.produits):"—"]]) :
      active === "gestion" ? metrics([["Encours clients",euro(Math.round(stats.unpaid*100))],["Échu",euro(Math.round(stats.late*100))]]) :
      active === "risk" ? metrics([["Actions renseignées",espace.risk.actions],["Fiches avec un responsable",espace.risk.avecResponsable]]) :
      active === "planif" ? metrics([["Transférés en facture",espace.creneaux.filter(s=>s.facture).length],["Rendez-vous non facturables",espace.creneaux.filter(s=>s.type==="interne").length]]) :
      metrics([["Charges HT",total("charges")],["Produits HT",total("produits")]]),
    recent:ged?(docs.length?docs.slice(0,4).map(p=>`<a class="recent-line" href="${urlFor("gedon","document-"+p.id)}">${icon("ledger")}<span><strong>${esc(p.classement?.titre||p.nom)}</strong><small>${esc(p.classement?.categorie||"Document GED&ON")}</small></span><b>${esc(date((p.depose_le||"").slice(0,10)))}</b>${icon("arrow")}</a>`).join(""):
      `<div class="inline-empty">${icon("clock")} Aucun document conservé dans ce dossier.</div>`):active==="gestion" && espace.pieces.length ? espace.pieces.slice(0,4).map(p=>`<a class="recent-line" href="${urlFor("gestion","piece-"+encodeURIComponent(p.id))}">${icon("ledger")}<span><strong>${esc(p.nom)}</strong><small>${esc(p.tiers)}</small></span><b>${euro(p.ttc)}</b>${icon("arrow")}</a>`).join("") : (active==="compta" && donnees.accueilCompta?.recent.length) ? donnees.accueilCompta.recent.map(e=>
        `<a class="recent-line" href="${urlFor("compta","journaux-piece-"+encodeURIComponent(JSON.stringify([e.livre,e.id])))}">${icon("ledger")}<span><strong>${esc(e.reference)}</strong><small>${esc(e.numero)} · ${date(e.date)}</small></span><b>${esc(e.journal)}</b>${icon("arrow")}</a>`).join("")
        : recent.length ? metrics(recent) : `<div class="inline-empty">${icon("clock")} ${active==="compta"?"Aucune écriture validée sur cette période.":"Aucune donnée récente dans cette vue."}</div>`,
    contexte:ged?metrics([["Dossier",espace.entreprise],["Coffre","Stockage local"],
      ["Boîte de réception",inbox?.configuration?.address||(inbox?.configuree?"Connectée":"Non configurée")]]) :
      active === "risk" ? metrics([["Diagnostic",espace.risk.nom]]) :
      metrics([["Dossier",espace.entreprise],["Période",`${date(espace.analytique.debut)} – ${date(espace.analytique.fin)}`]]),
    priorites:ged?metrics([["À classer",inbox?todo:"—"],["En attente de validation",inbox?attente:"—"],["Dans les rejetés",inbox?rejetees:"—"]]) :
      active === "gestion" ? metrics([["Devis ouverts",stats.quotes],["Commandes à traiter",stats.orders]]) :
      active === "planif" ? metrics([["Créneaux facturables sans pièce",espace.creneaux.filter(s=>s.facturable && !s.facture && !s.devis).length]]) :
      active === "compta" ? metrics([["Au brouillard",donnees.accueilCompta?.drafts??"—"],["Propositions de Gestion à reprendre",donnees.accueilCompta?.propositions??"—"]])+`<div class="row-actions">${link("Ouvrir le brouillard",urlFor(active,"saisie-compta"))}</div>` :
      active === "projet" ? link("Suivre les projets",urlFor(active,"projets")) : link("Consulter le registre",urlFor(active,"atelier")),
    acces: ged?`<div class="row-actions">${action("Déposer un document","ged-deposer")}
       ${link("Ouvrir la bibliothèque",urlFor(active,"bibliotheque"))}
       ${link("Traiter les pièces reçues",urlFor(active,"factures-mail"))}
       ${link("Créer dans un atelier",urlFor(active,"ateliers"))}
       ${link("Régler le coffre",urlFor(active,"rangement"))}</div>`:`<div class="row-actions" style="margin-top:10px">${link("Analytique",urlFor(active,"analytique"))}
      ${active === "projet" ? action("Nouveau projet","projet") :
        active === "planif" ? action("Nouveau créneau","planif-new") : active==="compta" ?
          link("Journaux enregistrés",urlFor(active,"journaux")) :
          link(({gestion:"Pièces commerciales",risk:"Registre des risques"})[active],urlFor(active,"atelier"))}</div>`,
  };
  return title(app.name,"Vue d’ensemble · "+espace.entreprise,(active==="compta"?action("Actualiser","actualiser-accueil-compta"):ged?(action("Actualiser","ged-actualiser")+action("Réorganiser l’existant…","ged-reorganiser")):"")+(rubriques[active]?link("Rubriques",urlFor(active,"rubriques")):"")+action(icon("settings")+(editing?"Terminer":"Personnaliser"),"personnaliser") +
    (editing ? action("Réinitialiser","reset") : "")) +
    (editing ? '<p class="caption bento-consigne" id="bento-consigne">Glissez un bloc par sa poignée. Au clavier, utilisez les flèches sur la poignée ou les boutons de déplacement. L’ordre est mémorisé pour cette vue dans ce navigateur.</p>' : "")+
    `<div class="bento${editing?" bento-en-edition":""}" data-widget-grid>${layout.map((w,index) => {
      if (w.hidden && !editing) return "";
      const tools = `<div class="card-tools">
        <label>Taille <select data-pref="span" data-key="${w.id}">${[4,6,8,12].map(n=>`<option ${n===w.span?"selected":""}>${n}</option>`).join("")}</select></label>
        <label>Hauteur <select data-pref="height" data-key="${w.id}">${["compact","standard","etendue"].map(s=>`<option value="${s}" ${w.height===s?"selected":""}>${s==="etendue"?"Étendue":s}</option>`).join("")}</select></label>
        <button data-action="up" data-key="${w.id}" ${index===0?"disabled":""} aria-label="Déplacer ${w.title} avant">←</button>
        <button data-action="down" data-key="${w.id}" ${index===layout.length-1?"disabled":""} aria-label="Déplacer ${w.title} après">→</button>
        ${action(w.hidden?"Afficher":"Masquer","masquer",w.id)}
        <button class="resize" data-resize="${w.id}" aria-label="Redimensionner ${w.title} par glissement">↔</button></div>`;
      return `<article class="card ${w.id==="strategie"?"strategy":""}" style="--span:${w.span}" data-height="${w.height}" data-widget-id="${w.id}"><div class="widget-head">${icon(({strategie:"analytic",indicateurs:"gestion",recent:"clock",contexte:"panel",priorites:"flag",acces:"external"})[w.id])}<h2>${w.title}${w.hidden?" · masqué":""}</h2>
        ${editing?`<button type="button" class="bento-poignee" data-move-widget="${w.id}" title="Glisser pour déplacer" aria-label="Poignée de déplacement : ${esc(w.title)}" aria-describedby="bento-consigne"><span aria-hidden="true">⠿</span></button>`:""}</div>
        ${w.hidden ? "" : widgetContent[w.id]}${editing ? tools : ""}</article>`;
    }).join("")}</div>`;
}
function table(headers, rows, empty) {
  if (!rows.length) return `<div class="list-empty">${icon("stack")}<p>${esc(empty)}</p></div>`;
  return `<div class="scroll"><table><thead><tr>${headers.map(h=>`<th scope="col">${h}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
}
function periodForm() {
  return `<form id="periode" class="row-actions"><label>Du<input required name="debut" type="date" value="${esc(period.debut)}"></label>
    <label>Au<input required name="fin" type="date" value="${esc(period.fin)}"></label><button>Actualiser</button></form>`;
}
function analytique() {
  const projects = period.projets;
  const project = projects.find(p=>p.id===selected);
  const rows = projects.map(p => `<tr><td>${action(esc(p.nom),"detail",p.id)}</td><td class="money">${euro(p.charges)}</td>
    <td class="money">${euro(p.produits)}</td><td class="money"><strong>${euro(p.marge)}</strong></td></tr>`);
  const details = project ? `<div class="card-head"><h2>${esc(project.nom)}</h2>${action("Fermer","detail")}</div>
    <p class="caption">Pièces validées · montants hors taxes</p>${table(["Pièce","Nature","HT"],project.lignes.map(row=>
      `<tr><td>${pieceLink(row.id, row.piece)}<br><small>${esc(row.nom)}</small></td>
      <td>${row.nature}</td><td class="money">${euro(row.montant)}</td></tr>`),"Aucun mouvement sur cette période.")}` : "";
  return title("Analytique des projets","Charges, produits et résultat par projet",
    action("Rattacher une pièce","affecter",selected||"","primary")) + `<div class="stack">${periodForm()}
    <div class="work-columns"><div>${table(["Projet","Charges HT","Produits HT","Résultat"],rows,"Aucun projet. Créez-le dans Projet Plus.")}</div>
    <aside class="card details" ${project?"":"hidden"}>${details}</aside></div>
    <p class="caption">Pièces validées dans Gestion Plus. Les avoirs diminuent les montants. Acomptes et règlements sont suivis dans les écritures proposées.</p></div>`;
}
function pieceLink(id,label) {
  return link(esc(label),urlFor("gestion","piece-"+encodeURIComponent(id)));
}
function projet() {
  const items = espace.analytique.projets;
  return title("Projets et tranches","Créez un projet ou reprenez une sauvegarde Projet Plus.",
    action("Importer un projet","importer") + action("Nouveau projet","projet","","primary")) +
    `<div class="stack">${itemList(items,p=>`<article class="card stack"><div class="card-head"><h2>${esc(p.nom)}</h2>
    <div class="row-actions">${action("Ouvrir le projet","editeur",p.id)}${action("Facturer une tranche","tranche",p.id)}
    ${action("Voir l’analytique","vers-analytique",p.id)}</div></div>
    ${itemList(Object.values(p.tranches), r=>`<div>${pieceLink(r.id,r.nom)} <span class="muted">${euro(r.ttc)} TTC à la création</span></div>`,"Aucune tranche facturée.")}</article>`,"Aucun projet dans ce dossier.")}</div>`;
}
function show() {
  nav();
  const extensions={projet:()=>projetExtra.render(donnees,espace),risk:()=>riskExtra.render(view,donnees),
    compta:()=>comptaExtra.render(view,donnees)};
  // Les paramètres transverses n’ont pas le même modèle de données qu’un écran métier.
  const screen=!scope || view==="parametres" ? null : active==="gestion" ? commerce.render(view,donnees) :
    extensions[active]?.() ?? metiers.render(active,view,donnees,espace,selected);
  if (!scope) content.innerHTML = home();
  else if (view==="parametres") content.innerHTML=parametres.render(donnees);
  else if (active==="compta" && view==="banque") content.innerHTML=banque.render(donnees);
  else if (active==="gedon") content.innerHTML=view?gedonNative.render(view,donnees):workspaceCards();
  else if (app.status === "planned") content.innerHTML = title(app.name,"En préparation") +
    `<article class="planned-panel">${moduleIcon(app)}<h2>${esc(app.domain)}</h2><p>Ce module sera accessible depuis ce dossier dès sa mise en service.</p>${action("Toutes les applications","apps")}</article>`;
  else if (view==="rubriques" && rubriques[active]) content.innerHTML=catalogueRubriques();
  else if (screen !== null) content.innerHTML=screen;
  else if (view === "analytique") content.innerHTML = analytique();
  else if (view === "projets") content.innerHTML = projet();
  else if (active==="planif" && ["agenda","intervenants"].includes(view)) content.innerHTML = agenda.render(view);
  else content.innerHTML = workspaceCards();
  if(scope && active==="projet" && view!=="parametres") {
    const tabs=projetExtra.tabs(view,donnees);
    if(tabs) content.querySelector(".page-head").insertAdjacentHTML("afterend",tabs);
  }
  if(active==="gedon"&&view&&view!=="parametres") gedonNative.monter(view,content,donnees);
  activerTableaux(content,active+"/"+view,selected);
}
async function chargerModule() {
  if(active==="gedon"&&view!=="parametres") return gedonNative.load(view);
  if(view==="parametres") return parametres.load();
  if(active==="compta"&&view==="banque") return banque.load();
  if(active==="gestion") return commerce.load(view);
  if(active==="projet"&&projetExtra.projectRoute(view)) return projetExtra.load(view);
  if(active==="risk") return riskExtra.load(view) || metiers.load(active,view);
  if(active==="compta") return {...await metiers.load(active,view),...await comptaExtra.load(view)};
  return metiers.load(active,view);
}
async function navigate(retainPeriod=false) {
  const version = ++requestVersion;
  content.inert=true;
  try {
    const [id, requestedView=""] = location.hash.slice(1).split("/");
    const ancienBrouillard = id==="compta" && ["ecritures","atelier","brouillard"].includes(requestedView);
    const pieceMail=id==="compta"?/^saisie-compta-gedon-([0-9a-f]{64})$/.exec(requestedView)?.[1]:"";
    const pieceManuelle=id==="compta"?/^saisie-compta-justificatif-([0-9a-f]{64})$/.exec(requestedView)?.[1]:"";
    const reception=id==="compta"?/^saisie-compta-reception-(?:(ocr)-)?([0-9a-f]{64})$/.exec(requestedView):null;
    const nextView = ancienBrouillard||pieceMail||pieceManuelle||reception ? "saisie-compta" : requestedView;
    if(pieceMail||pieceManuelle||reception) history.replaceState(null,"",urlFor("compta",nextView));
    if (ancienBrouillard) history.replaceState(null,"",urlFor("compta",nextView));
    app = applications.find(a=>a.id===id) || applications.find(a=>a.id===local(`app:${scope}`,"gestion")) || applications.find(a=>a.id==="gestion");
    const changed = active !== app.id;
    const accountingPeriod=retainPeriod&&!changed&&view===nextView&&view==="analytique"?period:null;
    active = app.id;
    if (scope && app.status==="available") remember(`app:${scope}`,active);
    view = nextView;
    theme();
    if (scope) {
      if (changed) { editing = false; layout = readLayout(); }
      const [data,detail,planning] = await Promise.all([
        call("espace"),chargerModule(),active==="planif"&&view!=="parametres"?agenda.load(view):null
      ]);
      if (version !== requestVersion) return;
      if (planning) agenda.update(planning);
      donnees = detail;
      espace = data;
      if (detail.risk) espace.risk=metiers.riskSummary(detail.risk);
      period = accountingPeriod||espace.analytique;
      if (active==="compta" && !view) {
        const summary=await chargerAccueilCompta(period);
        if (version !== requestVersion) return;
        donnees.accueilCompta=summary;
      }
    }
    show();
    if(pieceMail) await act("cp-gedon-facture",pieceMail);
    if(pieceManuelle) await act("cp-gedon-saisie-manuelle",pieceManuelle);
    if(reception) await act(reception[1]?"cp-gedon-reception-ocr":"cp-gedon-reception",reception[2]);
  } finally { if (requestVersion===version) content.inert=false; }
}

const field = (name,label,type="text",extra="") =>
  `<div><label for="form-${name}">${label}</label><input required id="form-${name}" name="${name}" type="${type}" ${extra}></div>`;
const sel = (name,label,rows,selected="") => `<div><label for="form-${name}">${label}</label><select id="form-${name}" name="${name}" required>
  <option value="">Sélectionner</option>${rows.map(([key,value])=>
    `<option value="${esc(key)}" ${key===selected?"selected":""}>${esc(value)}</option>`).join("")}</select></div>`;
const named = rows => rows.map(p=>[p.id,p.nom]);
const extra = () => sel("client","Client",named(espace.clients)) + sel("article","Prestation",named(espace.services)) +
  field("montant","Montant HT (€)","number",'step="0.01" min="0.01"');
function form(name, fields, submit, verb="Enregistrer") {
  const dialog = $("#formulaire"), el = $("#action-form"), btn = el.querySelector('button[type="submit"]');
  const titre = $("#titre-form"), champs = $("#champs");
  titre.textContent = name;
  champs.innerHTML = fields;
  $("#actions-form-module").replaceChildren();
  const classement = !!champs.querySelector(".gedon-form-grille");
  if (classement) titre.tabIndex = -1;
  else titre.removeAttribute("tabindex");
  $("#erreur").textContent = "";
  btn.textContent = verb;
  btn.hidden = false;
  btn.disabled = false;
  el.onsubmit = async ev => {
    ev.preventDefault();
    btn.disabled = true;
    saving=true;
    $("#erreur").textContent = "";
    try {
      await submit(Object.fromEntries(new FormData(el)));
      formDirty=false;
      dialog.close();
    } catch (e) {
      $("#erreur").textContent = e.message;
    } finally { btn.disabled = false; saving=false; }
  };
  formDirty=false;
  dialog.showModal();
  if (classement) {
    // Ouvrir en haut, sans agrandir le clavier tactile ou masquer le titre.
    champs.scrollTop = 0;
    titre.focus({preventScroll:true});
  } else champs.querySelector("input,select")?.focus();
}
function abandonForm() {
  if (saving) return false;
  return !formDirty || window.confirm("Quitter cette saisie et abandonner les modifications ?");
}
function parcoursFormulaire(ids, key, label, open, direction="") {
  const index=ids.indexOf(key);
  if(index<0) return;
  const slot=$("#actions-form-module");
  const nav=document.createElement("nav");
  nav.className="gestion-parcours parcours-formulaire";
  nav.setAttribute("aria-label","Navigation entre les fiches");
  const compteur=document.createElement("span");
  compteur.setAttribute("aria-live","polite");
  compteur.textContent=label+" "+(index+1)+" sur "+ids.length;
  const control=(step,caption,which)=>{
    const button=document.createElement("button");
    button.type="button";
    button.className="button";
    button.textContent=caption;
    button.dataset.ficheDirection=which;
    const target=ids[index+step];
    button.disabled=target===undefined;
    button.onclick=()=>{
      if(!abandonForm()) return;
      Promise.resolve(open(target,which)).catch(e=>notify(e.message));
    };
    return button;
  };
  nav.append(control(-1,"Précédent","prev"),compteur,control(1,"Suivant","next"));
  slot.replaceChildren(nav);
  if(direction) (nav.querySelector('[data-fiche-direction="'+direction+'"]:not([disabled])')||
      nav.querySelector("button:not([disabled])"))?.focus({preventScroll:true});
}
$("#action-form").addEventListener("input",()=>{formDirty=true;});
$("#formulaire").addEventListener("cancel",e=>{if (!abandonForm()) e.preventDefault();});
$("#formulaire").addEventListener("close",()=>{formDirty=false;});
window.addEventListener("beforeunload",e=>{
  if ($("#formulaire").open && (formDirty || saving)) { e.preventDefault(); e.returnValue=""; }
});
function newId() {
  return [...crypto.getRandomValues(new Uint8Array(16))].map(n=>n.toString(16).padStart(2,"0")).join("");
}
async function refresh(message) {
  await navigate(true);
  if (message) notify(message);
}
function commandPalette(onlyApps = false) {
  const palette = $("#palette");
  if (!palette.open) palette.showModal();
  $("#recherche").value = "";
  function render() {
    const a = normaliser($("#recherche").value).trim();
    const commands = applications.map(app=>[app.name,app.status==="planned"?"En préparation":"Application",()=>location.href=urlFor(app.id)]);
    if (!onlyApps) {
      for (const d of dossiers) commands.push([d.nom,"Dossier",()=>location.href=`/d/${d.id}/`]);
      commands.push(["Rejouer l’animation","Préférences",()=>playIntro(true)]);
      if (scope && app.status==="available") {
        for (const el of document.querySelectorAll("#navigation nav a")) commands.push([el.textContent.trim(),"Rubrique",()=>location.href=el.href]);
        commands.push(["Personnaliser l’espace","Préférences",()=>{ location.hash=active; editing=true; show(); }]);
        commands.push(["Analytique des projets","Module",()=>location.hash=active+"/analytique"]);
        if (a.length>=2) {
          for (const p of espace.pieces) commands.push([`${p.nom} · ${p.tiers}`,"Pièce",()=>location.hash="gestion/piece-"+encodeURIComponent(p.id)]);
          for (const p of espace.clients) commands.push([p.nom,"Client",()=>location.hash="gestion/tiers-"+encodeURIComponent(p.id)]);
        }
      }
    }
    const found = commands.filter(([name,group])=>normaliser(name+" "+group).includes(a)).slice(0,20);
    const results = $("#resultats");
    results.replaceChildren(...found.map(([label,group,run])=>{
      const btn = document.createElement("button");
      btn.innerHTML = `<span>${esc(label)}</span><small>${esc(group)}</small>`;
      btn.onclick = () => { palette.close(); run(); };
      return btn;
    }));
    if (!found.length) results.textContent = "Aucun résultat.";
  }
  $("#recherche").oninput = render;
  $("#recherche").focus();
  render();
}
function playIntro(force=false) {
  if (!force && (local("no-intro",false) || sessionStorage.getItem("epure:intro") ||
      matchMedia("(prefers-reduced-motion: reduce)").matches)) return;
  introFocus = document.activeElement;
  $("#intro").hidden = false;
  document.querySelectorAll("body > :not(#intro)").forEach(el=>{el.inert=true;});
  $("#passer-intro").focus();
  sessionStorage.setItem("epure:intro","1");
  introTimer = setTimeout(closeIntro,1850);
}
function closeIntro() {
  clearTimeout(introTimer);
  $("#intro").hidden = true;
  document.querySelectorAll("body > :not(#intro)").forEach(el=>{el.inert=false;});
  introFocus?.focus();
}

async function act(name,key,origin=null) {
  if (name==="actualiser-accueil-compta") return actualiserAccueilCompta(true);
  if (name==="rubrique-module" && rubriques[active]?.some(r=>r.id===key)) {
    basculerRubrique(key);
    show();
    content.querySelector(`[data-action="rubrique-module"][data-key="${key}"]`)?.focus();
    return;
  }
  if (name.startsWith("pd-") && view==="parametres") return parametres.act(name,key,donnees);
  if (name.startsWith("bq-") && active==="compta" && view==="banque") return banque.act(name,key,donnees);
  if (name.startsWith("px-") && active==="projet") return projetExtra.act(name,key,donnees);
  if (name.startsWith("rx-") && active==="risk") return riskExtra.act(name,key,donnees);
  if (name.startsWith("ged-")&&active==="gedon") return gedonNative.act(name,key,donnees);
  if (name.startsWith("cp-") && active==="compta") return comptaExtra.act(name,key,donnees,view,origin);
  if (name.startsWith("gp-") && active==="gestion") return commerce.act(name,key,donnees,espace,view);
  if (name.startsWith("planif-")) return agenda.act(name,key);
  if (await metiers.act(name,key,donnees,espace,view)) return;
  if (name==="apps") return commandPalette(true);
  if (name==="preferences") return form("Préférences",`<label class="check"><input name="sans" type="checkbox" ${local("no-intro",false)?"checked":""}>Passer l’introduction au démarrage</label>`,
    async d=>remember("no-intro",d.sans==="on"));
  if (name==="dossier") return form("Nouveau dossier",field("nom","Nom de l’entreprise")+
    '<label class="check"><input type="checkbox" name="enseignement">Créer un dossier d’enseignement (données fictives uniquement)</label>'+
    '<p class="caption">En mode Enseignement, les contrôles de conformité sont allégés et les pièces PDF portent le filigrane « ÉDUCATION ».</p>',async data=>{
    const d = await request("/api/dossiers",{nom:data.nom,enseignement:data.enseignement==="on"});
    location.href = `/d/${d.id}/#${active}`;
  },"Créer le dossier");
  if (name==="personnaliser") { editing=!editing; show(); return; }
  if (name==="reset") { layout=widgets.map(w=>({...w})); updateLayout(); return; }
  if (["up","down","masquer"].includes(name)) {
    const index = layout.findIndex(w=>w.id===key);
    if (name==="masquer") layout[index].hidden=!layout[index].hidden;
    else {
      const destination=index+(name==="up"?-1:1);
      if (destination>=0&&destination<layout.length) layout.splice(destination,0,layout.splice(index,1)[0]);
    }
    updateLayout();
    content.querySelector(`[data-action="${name}"][data-key="${key}"]:not(:disabled)`)?.focus();
    return;
  }
  if (name==="detail" || name==="journal-detail") {
    const previous=selected;
    selected=key;
    show();
    const target=key ? content.querySelector(".details button") : [...content.querySelectorAll(`[data-action="${name}"]`)].find(btn=>btn.dataset.key===previous);
    target?.focus();
    return;
  }
  if (name==="vers-analytique") { selected=key; location.hash=active+"/analytique"; return; }
  if (name==="projet" || name==="importer") {
    const id = newId();
    const importer = name==="importer";
    return form(importer?"Importer un projet":"Nouveau projet",
      importer ? field("copie","Sauvegarde Projet Plus","file",'accept=".json,application/json"') : field("nom","Nom du projet","text",'maxlength="180"'),
      async data=>{
        let snapshot;
        if (importer) {
          snapshot = JSON.parse(await data.copie.text());
          if (!snapshot?.projectName || !Array.isArray(snapshot.tasks) || !Array.isArray(snapshot.pages)) throw new Error("Sauvegarde Projet Plus invalide.");
          data = {nom:snapshot.projectName};
        }
        await call("projets",{...data,id,workspace:snapshot});
        if (view!=="projets") location.hash="projet/projets";
        else await refresh("Projet disponible dans Gestion et Compta.");
      });
  }
  if (name==="editeur") {
    location.hash="projet/projet-"+key;
    return;
  }
  if (name==="tranche") {
    const id = newId();
    return form("Facturer une tranche",field("libelle","Libellé de la tranche","text",'maxlength="180"')+extra(),async data=>{
      await call("tranches",{...data,projet:key,id});
      await refresh("Facture créée en brouillon dans Gestion Plus.");
    },"Créer le brouillon");
  }
  if (name==="affecter") return form("Rattacher une pièce",
    sel("projet","Projet",named(espace.analytique.projets),key) +
    sel("piece","Pièce de gestion",espace.pieces.filter(p=>!p.validee).map(p=>[p.id,`${p.nom} · ${p.tiers} · ${date(p.date)}`])),async data=>{
      await call("affectations",data);
      await refresh("Pièce rattachée. Ses montants seront repris après validation.");
    },"Rattacher");

}

document.addEventListener("click", ev=>{
  if(scope && active==="gestion") commerce.suivre(ev);
  const close=ev.target.closest("[data-close]");
  if (close) { if (close.dataset.close!=="formulaire" || abandonForm()) document.getElementById(close.dataset.close).close(); return; }
  const b=ev.target.closest("[data-action]");
  if (!b) return;
  Promise.resolve(act(b.dataset.action,b.dataset.key,b)).catch(e=>notify(e.message));
});
content.addEventListener("change", ev=>{
  const extensions={projet:()=>projetExtra.change(ev.target,donnees),risk:()=>riskExtra.change(ev.target,donnees,show),
    compta:()=>comptaExtra.change(ev.target,view)};
  Promise.resolve(extensions[active]?.()).catch(e=>notify(e.message));
  if (active==="planif") agenda.change(ev.target);
  if (active==="gestion") commerce.change(ev.target);
  const field=ev.target.closest("[data-pref]");
  if (!field) return;
  const row=layout.find(w=>w.id===field.dataset.key);
  row[field.dataset.pref]=field.dataset.pref==="span"?Number(field.value):field.value;
  updateLayout();
  content.querySelector(`[data-pref="${field.dataset.pref}"][data-key="${row.id}"]`)?.focus();
});
content.addEventListener("keydown",ev=>{
  const handle=ev.target.closest("[data-move-widget]");
  if(!editing||!handle||!["ArrowLeft","ArrowRight","ArrowUp","ArrowDown"].includes(ev.key)) return;
  ev.preventDefault();
  const id=handle.dataset.moveWidget;
  const index=layout.findIndex(w=>w.id===id);
  if(placeWidget(id,index+(["ArrowLeft","ArrowUp"].includes(ev.key)?-1:1)))focusMoveWidget(id);
});
content.addEventListener("pointerdown",ev=>{
  const move=ev.target.closest("[data-move-widget]");
  if(move) return beginWidgetMove(ev,move);
  if (active==="planif") agenda.pointer(ev);
  const handle=ev.target.closest("[data-resize]");
  if (!handle) return;
  handle.setPointerCapture(ev.pointerId);
  handle.onpointerup = end => {
    const row=layout.find(w=>w.id===handle.dataset.resize);
    const step=content.clientWidth / 12;
    const target=row.span+Math.round((end.clientX-ev.clientX)/step);
    row.span=[4,6,8,12].reduce((best,n)=>Math.abs(n-target)<Math.abs(best-target)?n:best);
    updateLayout();
  };
});
content.addEventListener("submit",async ev=>{
  if (ev.target.id!=="periode") return;
  ev.preventDefault();
  try {
    const query=new URLSearchParams(new FormData(ev.target));
    const data=await call("analytique?"+query);
    period=data;
    show();
  } catch(e) { notify(e.message); }
});
$("#ouvrir-commandes").onclick = ()=>commandPalette();
$("#passer-intro").onclick = closeIntro;
$("#float").onclick = ()=>{
  const float=window.open(location.href,"_blank","popup,width=1240,height=850,noopener");
  if (float) float.focus();
};
$("#fullscreen").onclick = async ()=>{
  try {
    if (document.fullscreenElement) await document.exitFullscreen();
    else await document.documentElement.requestFullscreen();
  } catch { notify("Le plein écran est indisponible dans ce navigateur."); }
};
document.addEventListener("keydown",ev=>{
  if (ev.key==="Escape" && !$("#intro").hidden) { closeIntro(); return; }
  if ((ev.ctrlKey||ev.metaKey) && ev.key.toLowerCase()==="k") { ev.preventDefault(); commandPalette(); }
  if (!$("#palette").open) return;
  const rows=[...$("#resultats").querySelectorAll("button")];
  const index=rows.indexOf(document.activeElement);
  if (ev.key==="Enter" && index===-1) { ev.preventDefault(); rows[0]?.click(); }
  if (ev.key==="ArrowDown") { ev.preventDefault(); rows[Math.min(index+1,rows.length-1)]?.focus(); }
  if (ev.key==="ArrowUp") { ev.preventDefault(); (index>0?rows[index-1]:$("#recherche")).focus(); }
});
window.addEventListener("focus",()=>actualiserAccueilCompta());
document.addEventListener("visibilitychange",()=>{ if (!document.hidden) actualiserAccueilCompta(); });
if (scope) window.setInterval(()=>actualiserAccueilCompta(),30000);
let lastRoute=location.href;
window.addEventListener("hashchange",async()=>{
  if ($("#formulaire").open) {
    if (!saving && !abandonForm()) { history.replaceState(null,"",lastRoute); return; }
    $("#formulaire").close();
  }
  lastRoute=location.href;
  try {
    await navigate();
    if(active==="gestion") commerce.focusNavigation(content);
  }
  catch(e) { content.innerHTML=title("Vue indisponible",e.message,link("Retour au dossier",urlFor(active))); }
});
async function start() {
  if (!/Mac|iPhone|iPad/.test(navigator.platform)) $("kbd").textContent="Ctrl K";
  dossiers=await request("/api/dossiers");
  await navigate();
  playIntro();
}
const gestion=(path,body,method)=>request(base+"gestion/api/"+path,body,method);
const commerce=gestionMetier({esc,euro,date,title,action,link,table,metrics,icon,call,gestion,urlFor,form,refresh,notify,show,
  go:view=>location.hash="gestion/"+view,enabled:rubriquesActives});
const parametres=parametresDossier({esc,date,title,action,link,table,metrics,form,call,refresh,urlFor});
const banque=banqueCompta({esc,euro,date,title,action,link,table,metrics,form,call,refresh,show,urlFor});
const metiers=outils({esc,euro,date,title,action,table,field,sel,form,call,refresh,newId});
const agenda=planification({esc,date,euro,action,link,table,title,metrics,icon,call,
  gestion,form,refresh,show,newId,urlFor,notify});
const projetExtra=extensionsProjets({esc,euro,date,title,action,link,table,form,call,refresh,newId,urlFor,icon});
const riskExtra=extensionsRisk({esc,title,action,link,table,form,call,refresh});
const gedonNative=GEDNative({scope,esc,form,notify,refresh,call,action,icon,link,title,urlFor,date});
const comptaExtra=extensionsCompta({esc,euro,date,title,action,link,table,metrics,form,call,refresh,newId,show,notify,parcoursFormulaire,enabled:id=>rubriquesActives().includes(id)});
start().catch(e=>{content.innerHTML=title("Dossier indisponible",e.message,link("Retour aux dossiers","/"));});
