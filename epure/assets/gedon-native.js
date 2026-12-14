import {piecesEcriture,renduPieces} from "./compta-pieces.js";
import {monterCraft} from "./gedon-craft.js";
import {monterEditeursGedon} from "./gedon-editeurs.js";
import {lireHistorique,obtenirVersion} from "./gedon-recuperation.js";

const NATURES={auto:"À qualifier",facture:"Facture fournisseur",declaration:"Déclaration",autre:"Autre document"};
const ACCEPT=".pdf,.docx,.xlsx,.pptx,.jpg,.jpeg,.png,.txt,.csv";
const API=(name,id)=>"gedon/"+name+(id?"?"+new URLSearchParams({id}):"");
const original=(id,download=false)=>"api/gedon/original?"+new URLSearchParams(download?{id,telecharger:"1"}:{id});
const labels={titre:"Titre",client:"Tiers (client, fournisseur ou organisme)",dossier:"Numéro de dossier",categorie:"Type de document",
  contrat:"Référence contrat",reference:"Référence produit ou pièce",date_document:"Date du document"};
const labelsLiens={client_concerne:"Client concerné",axe_analytique:"Axe analytique",section_analytique:"Section / projet analytique"};
const CHAMPS_SUGGERES=["client","dossier","categorie","contrat","reference"];
const rapproche=value=>fold(value).replace(/[\s\p{Pd}\p{Pc}'’]+/gu," ").trim().replace(/ +/g," ");

function distanceProche(a,b) {
  // Distance d’édition incluant l’interversion de deux caractères.
  let previous=Array.from({length:b.length+1},(_,i)=>i), before=[];
  for(let i=1;i<=a.length;i++) {
    const row=[i];
    for(let j=1;j<=b.length;j++) {
      row[j]=Math.min(previous[j]+1,row[j-1]+1,previous[j-1]+(a[i-1]===b[j-1]?0:1));
      if(i>1&&j>1&&a[i-1]===b[j-2]&&a[i-2]===b[j-1]) row[j]=Math.min(row[j],before[j-2]+1);
    }
    before=previous; previous=row;
  }
  return previous[b.length];
}
function valeursProches(value,catalogue) {
  if(!value||catalogue.includes(value)) return [];
  const query=rapproche(value);
  if(!query) return [];
  const max=query.length>=11?2:query.length>=5?1:0;
  return catalogue.map(candidate=>{
    const normalized=rapproche(candidate);
    if(query===normalized) return {candidate,distance:0};
    const length=Math.min(query.length,normalized.length);
    // Les numéros reconnus ne sont rapprochés que pour une différence de
    // présentation. DOS-2026 et DOS-2027 peuvent être deux vrais dossiers.
    if(!max||length<5||Math.abs(query.length-normalized.length)>max||
        [...query.matchAll(/\d+/g)].map(n=>n[0]).join("|")!==[...normalized.matchAll(/\d+/g)].map(n=>n[0]).join("|"))
      return null;
    const dist=distanceProche(query,normalized);
    return dist<=max?{candidate,distance:dist}:null;
  }).filter(Boolean).sort((a,b)=>a.distance-b.distance||a.candidate.localeCompare(b.candidate,"fr"))
    .slice(0,5).map(a=>a.candidate);
}

const fold=value=>String(value??"").normalize("NFD").replace(/\p{Diacritic}/gu,"").toLowerCase();
const byLabel=(data,field)=>[...new Set(data.map(p=>p.classement[field]).filter(Boolean))]
  .sort((a,b)=>a.localeCompare(b,"fr"));
const keywords=rows=>[...new Set(rows.flatMap(p=>p.classement.mots_cles))].sort((a,b)=>a.localeCompare(b,"fr"));
const size=n=> n>=1024*1024?(n/(1024*1024)).toFixed(1).replace(".",",")+" Mo":Math.max(1,Math.ceil(n/1024))+" Ko";

export function GEDNative(ui) {
  const {scope, esc, form, notify, refresh, call, action, link, title, urlFor, date,icon}=ui;
  const href=view=>urlFor("gedon",view);
  const classementAvecPiece=(p,fields,modeClassement=true)=>{
    const preview=renduPieces(esc,piecesEcriture({pieces_gedon:[p]}));
    const court=window.matchMedia("(max-width:760px), (max-height:500px)").matches;
    return modeClassement?'<div class="cp-form-piece gedon-classement-piece"><div class="gedon-classement-champs">'+fields+'</div>'+
      (preview?'<details class="gedon-classement-apercu"'+(court?'':' open')+'><summary>Aperçu du document</summary>'+preview+'</details>':"")+'</div>':
      '<div class="cp-form-piece"><div>'+fields+'</div>'+preview+'</div>';
  };

  const pieceHref=id=>href("document-"+id);
  const refHref=id=>href("reference-"+id);
  const refOriginal=(id,download=false)=>"api/gedon/reference-original?"+new URLSearchParams(download?{id,telecharger:"1"}:{id});
  const safeOpen=target=>/^(#(gestion|projet|compta|planif|risk)\/[a-zA-Z0-9._%/-]+|api\/[a-zA-Z0-9._%/-]+(?:\?[^\"<>#]*)?)$/.test(target||"")?target:"";
  const refPiece=r=>({id:r.id,reference_suite:r,nom:r.nom,mime:r.mime,nature:"autre",chemin:[],
    version:r.sha256||r.id,depose_le:r.date||"",
    classement:{titre:r.nom,client:r.client||"",categorie:r.categorie||r.module,reference:r.reference||"",mots_cles:[]}});
  const defaultFilters={};
  let pieces=[],prefs,history={documents:[],message:""};
  async function load(view) {
    const data={};
    if(view==="factures-mail"){
      const inbox=await call(API("mail-arrivees"));
      data.inbox=inbox;data.documents=inbox.pieces;
    }
    else if(view==="recuperation") data.historique=await lireHistorique(scope);
    else if(view==="rangement") data.rangement=await call(API("parametres"));
    else {
      const tasks=[call(API("pieces")),call(API("parametres"))];
      const id=view.startsWith("document-")?view.slice(9):"";
      const rid=view.startsWith("reference-")?view.slice(10):"";
      const [all, settings, piece, suite, ref,inbox]=await Promise.all([
        ...tasks,id?call(API("fiche",id)):null,
        view!=="ateliers"?call(API("references")).catch(()=>null):null,
        rid?call(API("reference",rid)):null,
        (!view||view==="bibliotheque")?call(API("mail-arrivees")).catch(()=>null):null
      ]);
      data.documents=all; data.rangement=settings; data.document=piece;
      data.solutionRefs=suite;data.solutionReference=ref;data.inbox=inbox;
    }
    return data;
  }
  const docTitle=p=>p.classement.titre||p.nom;
  function choices(label,name,items,value="",empty="Tous") {
    return '<label class="gestion-field">'+esc(label)+'<select name="'+name+'" aria-label="'+esc(label)+'"><option value="">'+esc(empty)+
      '</option>'+items.map(([k,v])=>'<option value="'+esc(k)+'" '+(k===value?"selected":"")+'>'+esc(v)+'</option>').join("")+'</select></label>';
  }
  function text(label,name,value="",type="text",opts="") {
    return '<label class="gestion-field">'+esc(label)+'<input type="'+type+'" name="'+name+'" value="'+esc(value)+'" '+opts+'></label>';
  }
  function controls(rows) {
    const filters=defaultFilters;
    const garderFiltre=(options,key,ancienLibelle="")=>{
      const selected=filters[key];
      return selected&&!options.some(([id])=>id===selected)?
        [...options,[selected,(ancienLibelle||selected)+" (plus de résultat)"]]:options;
    };
    const values=(key)=>garderFiltre(byLabel(rows,key).map(v=>[v,v]),key);
    const clients=garderFiltre([...new Map(rows.map(p=>[p.classement.client_concerne_id,p.classement.client_concerne])
      .filter(([id,nom])=>id&&nom))].sort((a,b)=>a[1].localeCompare(b[1],"fr")),
      "client_concerne_id",filters.client_concerne_libelle);
    return '<form class="card gedon-filtres" data-gedon-filtres role="search" aria-label="Recherche GED&ON">'+
      text("Rechercher un document","q",filters.q,"search",'placeholder="Nom, tiers, client, axe, section, contrat, dossier, référence…"')+
      choices("Type de document","categorie",values("categorie"),filters.categorie)+
      choices("Tiers","client",values("client"),filters.client)+
      choices("Client concerné","client_concerne_id",clients,filters.client_concerne_id)+
      choices("Mot-clé","mot",garderFiltre(keywords(rows).map(v=>[v,v]),"mot"),filters.mot)+
      choices("Source du document","source",[["coffre","Coffre GED&ON"],["solution","Références Solution Plus"]],filters.source)+
      '<label class="check"><input name="inclure" type="checkbox" '+(filters.inclure?"checked":"")+'> Inclure les documents remplacés</label>'+
      '<button type="button" class="button" data-gedon-reinitialiser>Vider les filtres</button></form>';
  }
  const heading=(name,sub,buttons)=>title(name,sub,buttons);
  const add=()=>action("Déposer un document","ged-deposer","","primary");
  function library(rows,suite,rangement,inbox) {
    const n=(suite?.references||[]).filter(r=>r.copiable).length;
    const batch=rangement?.documents_solution==="copie"&&n?action("Copier les originaux éligibles…","ged-copier-suite-lot",String(n)):"";
    return heading("Bibliothèque","Coffre GED&ON et documents référencés",
      action("Actualiser","ged-actualiser")+action("Réorganiser l’existant…","ged-reorganiser")+batch+add())+
      '<div class="gedon-espace">'+controls(rows)+
      (suite?'<p class="caption">Les documents référencés restent à leur emplacement dans Solution Plus. Les copies conservées dans le coffre ne sont pas affichées en double.</p>':
        '<p class="caption" role="status">Les références des modules ne sont pas accessibles pour le moment. Les originaux du coffre restent disponibles.</p>')+
      '<section class="card gestion-card gedon-liste" aria-label="Documents du dossier">'+
      '<div class="card-head"><h2>Documents</h2><p class="caption" role="status" data-gedon-compte></p></div>'+
      '<div class="gedon-liste-scroll" tabindex="0" role="region" aria-label="Liste des documents">'+
      '<table><thead><tr>'+["Document","Type de document","Tiers","Client concerné","Référence","Date","Rangement"].map(h=>'<th scope="col">'+h+'</th>').join("")+
      '</tr></thead><tbody data-gedon-resultats></tbody></table></div>'+
      '<p class="caption" data-gedon-vide hidden>Aucun document ne correspond à la recherche.</p></section>'+
      (rows.length?"":'<p class="caption">Déposez un premier original pour le classer et le retrouver ici.</p>')+
      (suite?.perimetre?.length?'<details class="card gestion-card"><summary>Provenance des références</summary><ul>'+
        suite.perimetre.map(m=>'<li>'+esc(m)+'</li>').join("")+'</ul></details>':"")+
      '</div>';
  }
  function settings(s) {
    const physical=[s.racine_active,"originaux-solution-plus",scope];
    return heading("Paramétrage GED&ON","Stockage local partagé par les utilisateurs de ce dossier",action("Réorganiser l’existant…","ged-reorganiser","","")+action("Modifier les paramètres…","ged-rangement","","primary")+link("Boîte de réception",href("factures-mail")))+
      '<div class="gedon-espace"><section class="card gestion-card"><h2>Dossier racine</h2><p>'+
      esc(s.mode==="gedon"?"Dossier local personnalisé":"Dossier Solution Plus")+'</p><code>'+esc(s.racine_active)+'</code>'+
      '<p class="caption">Le chemin est celui du Mac ou du serveur qui exécute Solution Plus. Le répertoire existe déjà. '+
      'Les originaux sont isolés par dossier Solution Plus sous cette racine.</p></section>'+
      '<section class="card gestion-card"><h2>Documents de Solution Plus</h2><p>'+
      esc(s.documents_solution==="copie"?"Copier dans le coffre":"Référencer sans copier")+'</p>'+
      '<p class="caption">Les références sont lues en local. En mode copie, chaque fichier éligible peut être conservé dans la racine GED&ON après confirmation. Le fichier du module reste intact. Le changement de ce réglage ne déplace ni ne supprime l’existant.</p></section>'+
      '<section class="card gestion-card"><h2>Arborescence des nouveaux documents</h2><p>'+
      (s.arborescence.length?s.arborescence.map(k=>esc(s.niveaux[k])).join(" → "):"Sans sous-dossier de classement")+
      '</p><code>'+esc([...physical,...s.arborescence.map(k=>"{"+s.niveaux[k]+"}")].join("/"))+
      '</code><p class="caption">Changer la racine ou l’arborescence propose de réorganiser les fichiers déjà gérés. Leur empreinte et leurs liens sont conservés.</p></section>'+
      '<section class="card gestion-card"><h2>Nommage des fichiers gérés</h2><p>'+
      ((s.nommage||[]).length?s.nommage.map(k=>esc(s.noms_disponibles[k])).join(" – "):
        "Règle non activée · modèle proposé : Date – Type – Tiers – Référence")+
      '</p><p class="caption">Le nom d’origine reste disponible dans la fiche. Une courte empreinte évite les collisions.</p></section></div>';
  }
  const destinationEcriture = path=>path.startsWith("#compta/journaux-piece-")||path==="#compta/saisie-compta";
  const lienVersEcriture = path=>link("Consulter / modifier l’écriture",path);
  function listeLiens(links=[]) {
    return links.length?'<ul>'+links.map(l=>{
      const path=safeOpen(l.ouvrir);
      const text=(l.module?l.module+" · ":"")+(l.libelle||"Ouvrir");
      return '<li>'+(path?(destinationEcriture(path)?'<span>'+esc(text)+'</span> '+lienVersEcriture(path):
        link(esc(text),path)):esc(text))+'</li>';
    }).join("")+'</ul>':"";
  }
  function ficheReference(q,s) {
    const d=q.fiche,where=safeOpen(d.ouvrir);
    const original=d.mode==="original";
    const exporter=safeOpen(d.telecharger);
    const b=link("Retour à la bibliothèque",href("bibliotheque"))+(where?link("Ouvrir dans "+esc(d.module),where):"")+
      (exporter?link("Ouvrir l’export du module",exporter):"")+
      (original?link("Télécharger le fichier source",refOriginal(d.id,true)):"")+
      (s.documents_solution==="copie"&&d.copiable?action("Copier dans le coffre…","ged-copier-suite",d.id,"primary"):"");
    const contenu=q.texte!=null?'<pre>'+esc(q.texte)+(q.tronque?"\n[Aperçu partiel]":"")+'</pre>':
      original&&d.mime==="application/pdf"?'<object data="'+refOriginal(d.id)+'" type="application/pdf" aria-label="Aperçu du PDF source">'+
        link("Ouvrir le PDF",refOriginal(d.id,true))+'</object>':
      original&&["image/jpeg","image/png"].includes(d.mime)?'<img src="'+refOriginal(d.id)+'" alt="'+esc(d.nom)+'">':
      '<p class="caption">'+(original?"Téléchargez le fichier source pour le consulter dans son application.":"Ouvrez la fiche dans son module pour la consulter.")+'</p>';
    return heading(d.nom,"Référence locale · "+d.module,b)+
      '<div class="gedon-espace"><div class="gedon-fiche"><section class="card gestion-card gedon-apercu"><h2>Aperçu de la source</h2>'+
      contenu+'</section><aside class="card gestion-card gedon-meta"><h2>Source Solution Plus</h2><p>'+
      esc([d.categorie,d.client,d.reference,d.date?date(d.date):""].filter(Boolean).join(" · "))+'</p>'+
      (d.note?'<p class="caption">'+esc(d.note)+'</p>':"")+listeLiens(d.liens)+'</aside></div></div>';
  }
  function piece(p,sourceLinks) {
    const c=p.classement;
    const donnee=(label,valeur,code=false)=>'<div class="gedon-meta-ligne"><dt>'+esc(label)+'</dt><dd>'+
      (code?'<code>'+esc(valeur)+'</code>':esc(valeur||"—"))+'</dd></div>';
    return heading(docTitle(p), p.nom===docTitle(p)?NATURES[p.nature]:p.nom,
      link("Retour à la bibliothèque",href("bibliotheque"))+action("Modifier le classement…","ged-classer",p.id)+
      link("Télécharger l’original",original(p.id,true),"primary"))+
      '<div class="gedon-espace"><div class="gedon-fiche">'+
      '<section class="card gestion-card gedon-apercu"><h2>Aperçu</h2><div data-gedon-apercu role="status">Vérification de l’original…</div></section>'+
      '<aside class="card gestion-card gedon-meta"><h2>Fiche du document</h2><dl>'+
      Object.entries({...labels,...labelsLiens}).filter(([k])=>k!=="titre").map(([k,label])=>
        donnee(label,k==="date_document"?date(c[k]):c[k])).join("")+
      donnee("Mots-clés",c.mots_cles.join(", "))+
      donnee("Nom d’origine",p.nom+" · "+size(p.taille))+
      (p.nom_physique?donnee("Nom sur le disque",p.nom_physique,true):"")+
      donnee("Déposé le",date(p.depose_le.slice(0,10)))+
      donnee("Rangement au dépôt",(p.chemin||[]).join(" / ")||"Sans sous-dossier de classement")+
      donnee("Empreinte de la version",p.version,true)+'</dl>'+
      (p.remplace_par?'<p>'+link("Ouvrir le document corrigé",pieceHref(p.remplace_par))+'</p>':"")+
      (p.remplace?'<p>'+link("Ouvrir la version précédente",pieceHref(p.remplace))+'</p>':"")+
      (!p.remplace && !p.remplace_par && pieces.some(x=>x.id!==p.id&&!x.remplace_par)?
        action("Relier à un original corrigé…","ged-remplacer",p.id):"")+
      (sourceLinks?.length?'<h3>Utilisé dans Solution Plus</h3>'+listeLiens(sourceLinks):"")+
      '<div data-gedon-compta></div></aside></div></div>';
  }
  function historical(state) {
    const docs=state.documents;
    return heading("Récupération historique","Bibliothèque locale de ce navigateur · lecture seule",link("Retour à la bibliothèque",href("bibliotheque")))+
      '<div class="gedon-espace"><section class="card gestion-card"><h2>Documents récupérables</h2>'+
      '<p>'+esc(state.message)+'</p><p class="caption">Aucun document n’est déplacé ni copié dans le coffre automatiquement. Un dépôt volontaire crée une version dans ce dossier. '+
      'Les partages, permissions et autres réglages historiques ne sont pas importés.</p>'+
      (docs.length?'<div class="gedon-reprises">'+docs.map(doc=>'<section class="card gestion-card"><h3>'+
        esc(doc.titre)+'</h3><p class="caption">'+esc([doc.type,doc.client,doc.reference].filter(Boolean).join(" · "))+'</p>'+
        doc.versions.map(v=>'<div class="row-actions"><span>'+esc(v.nom+" · version "+v.numero)+'</span>'+
          action("Télécharger","ged-telecharger-historique",v.chemin)+
          action("Copier dans le coffre…","ged-copier-historique",v.chemin)+'</div>').join("")+'</section>').join("")+'</div>':"")+
      '<p class="caption">Si une pièce ne figure pas ici, utilisez une sauvegarde historique conservée hors navigateur. '+
      'Ce module ne stocke aucun nouveau document ni classement dans le navigateur.</p>'+
      '</section></div>';
  }
  function ressourcesCraft() {
    const apps=[
      ["WordCraft","wordcraft","Documents texte"],
      ["GridCraft","gridcraft","Tableurs"],
      ["DeckCraft","deckcraft","Présentations"],
      ["PdfCraft","pdfcraft","Documents PDF"]
    ];
    return '<section class="card gestion-card stack" aria-label="Ressources officielles des éditeurs Craft">'+
      '<h2>Ressources officielles des éditeurs Craft</h2>'+
      '<p class="caption">Téléchargez les applications originales ou consultez leurs sources sur GitHub. Ces liens n’installent rien et ne transmettent aucun document GED&ON.</p>'+
      '<ul class="stack">'+apps.map(([nom,repo,usage])=>{
        const url='https://github.com/storytold/'+repo;
        const external='target="_blank" rel="noopener noreferrer"';
        return '<li><div class="row-actions"><strong>'+esc(nom)+'</strong><span class="caption">'+esc(usage)+'</span>'+
          '<a class="btn" href="'+url+'/releases" '+external+'>Téléchargements '+esc(nom)+'</a>'+
          '<a class="btn" href="'+url+'" '+external+'>Code source '+esc(nom)+'</a></div></li>';
      }).join("")+'</ul></section>';
  }
  function facturesMail(data) {
    const {inbox,documents}=data, map=new Map(documents.map(d=>[d.id,d]));
    const actions=link("Bibliothèque",href("bibliotheque"))+action("Paramétrer la boîte","ged-mail-config")+
      (inbox.configuree?action("Tester la connexion","ged-mail-tester")+action("Relever la boîte","ged-mail-relever"):"");
    const c=inbox.configuration||{};
    const providers={ovh:"OVHcloud",google:"Google",microsoft:"Microsoft 365",imap:"IMAP personnalisé"};
    const rows=inbox.pieces.filter(item=>item.etat!=="rejete").map(item=>{
      const doc=map.get(item.id);
      if(!doc)return "";
      const pending=item.etat==="attente_ecriture";
      return '<li><div class="row-actions">'+action(esc(docTitle(doc)),"ged-mail-voir",doc.id)+
        '<span class="caption">'+(pending?(item.brouillard?"Au brouillard · en attente de validation":"Classement préparé · saisie comptable à faire"):"Document reçu · à traiter")+'</span>'+
        (pending?link(item.brouillard?"Ouvrir l’écriture au brouillard":"Reprendre la saisie comptable",urlFor("compta","saisie-compta-reception-"+doc.id))+
          (!item.brouillard?action("Revenir au document","ged-mail-revenir",doc.id):""):
          action("Classer le document","ged-mail-classer",doc.id)+action("Rejeter","ged-mail-rejeter",doc.id))+'</div></li>';
    }).join("");
    const rejected=inbox.pieces.filter(item=>item.etat==="rejete");
    const corbeille=rejected.length?'<details><summary>Pièces rejetées ('+rejected.length+')</summary>'+
      '<p class="caption">Récupérables pendant 30 jours. Le courriel d’origine reste intact.</p><ul>'+
      rejected.map(item=>'<li class="row-actions">'+action(esc(docTitle(item)),"ged-mail-voir",item.id)+
        (item.rejete_a?'<span class="caption">Jusqu’au '+esc(new Date(Date.parse(item.rejete_a)+30*86400000).toLocaleDateString("fr-FR"))+'</span>':"")+
        action("Remettre à traiter","ged-mail-reintegrer",item.id)+'</li>').join("")+'</ul></details>':"";
    return heading("Boîte de réception GED&ON","Pièces à traiter",actions)+
      '<section class="card gestion-card stack"><p>Les documents restent en attente jusqu’à leur validation (seuls ou avec une écriture). Une fois validés, retrouve-les dans la bibliothèque. Les courriels restent intacts.</p>'+
      (!inbox.configuree?'<p role="status">Aucune relève active pour ce dossier.</p>':
        c.address?'<p>'+esc(c.address)+' · '+esc(providers[c.provider])+' · '+(c.auto?"Relève automatique (5 min)":"Relève manuelle")+'</p>':"")+
      (inbox.derniere?.erreur?'<p role="status">'+esc(inbox.derniere.erreur)+'</p>':"")+
      (inbox.derniere?.resultat?'<p class="caption">Dernière relève : '+esc(new Date(inbox.derniere.date).toLocaleString("fr-FR"))+
        ' · '+Number(inbox.derniere.resultat.messages||0)+' nouveau(x) mail(s) vérifié(s) · '+
        Number(inbox.derniere.resultat.deposes||0)+' document(s) déposé(s) · '+
        Number(inbox.derniere.resultat.ignores||0)+' pièce(s) ignorée(s) · '+
        Number(inbox.derniere.resultat.echecs||0)+' échec(s).</p>':"")+
      (rows?'<ul class="stack">'+rows+'</ul>':'<p>Aucun document à traiter.</p>')+corbeille+'</section>';
  }
  function render(view,data) {
    if(view==="factures-mail")return facturesMail(data);
    if(view==="ateliers") return heading("Créer dans GED&ON","Éditeurs ArtCraft intégrés et ressources officielles",link("Bibliothèque",href("bibliotheque")))+
      '<div class="gedon-natif stack"><section class="card gestion-card stack"><h2>Éditeurs ArtCraft</h2><p class="caption">Interfaces originales intégrées à Solution Plus. Les documents ne sont enregistrés qu’après validation du classement.</p><div class="row-actions" data-gedon-craft></div></section>'+ressourcesCraft()+
      '<section class="card gestion-card"><p class="caption">Les outils de création ci-dessous sont intégrés à Solution Plus. Ils ne remplacent pas les interfaces des applications Craft originales.</p>'+
      '<div data-gedon-editeurs></div></section></div>';
    if(view==="rangement") return settings(data.rangement);
    if(view==="recuperation") return historical(data.historique);
    pieces=data.documents||[];
    return data.solutionReference?ficheReference(data.solutionReference,data.rangement):
      data.document?piece(data.document,data.solutionRefs?.liens_ged?.[data.document.id]):
      library([...pieces,...(data.solutionRefs?.references||[]).map(refPiece)],data.solutionRefs,data.rangement,data.inbox);
  }
  function tableRows(root,rows) {
    const search=root.querySelector("[data-gedon-filtres]");
    const output=root.querySelector("[data-gedon-resultats]");
    if(!search||!output) return;
    function filter() {
      const f=Object.fromEntries(new FormData(search));
      const ancienClient=defaultFilters.client_concerne_id;
      for(const field of ["q","client","client_concerne_id","categorie","mot","source","inclure"]) defaultFilters[field]=f[field]||"";
      if(ancienClient!==defaultFilters.client_concerne_id) defaultFilters.client_concerne_libelle=
        f.client_concerne_id?search.elements.client_concerne_id.selectedOptions[0]?.textContent||"":"";
      const words=fold(f.q).trim().split(/\s+/).filter(Boolean);
      const result=rows.filter(p=>{
        const c=p.classement;
        const suit=fold([p.nom,p.nom_physique,NATURES[p.nature],p.version,...Object.values(c).flat()].join(" "));
        return (f.inclure||!p.remplace_par)&&(!f.source||f.source===(p.reference_suite?"solution":"coffre"))&&
          (!f.client||f.client===c.client)&&(!f.client_concerne_id||f.client_concerne_id===c.client_concerne_id)&&
          (!f.categorie||f.categorie===c.categorie)&&
          (!f.mot||c.mots_cles.includes(f.mot))&&words.every(w=>suit.includes(w));
      });
      output.innerHTML=result.map(p=>{
        const c=p.classement;
        const reading='<a href="'+(p.reference_suite?refHref(p.id):pieceHref(p.id))+'">'+esc(docTitle(p))+'</a>';
        return '<tr><td>'+reading+(p.reference_suite?' <span class="state">'+esc(p.reference_suite.module)+'</span>':"")+(p.remplace_par?' <span class="state">Remplacé</span>':"")+
          (c.titre&&c.titre!==p.nom?'<br><small>'+esc(p.nom)+'</small>':"")+'</td><td>'+
          esc(c.categorie||NATURES[p.nature])+'</td><td>'+esc(c.client||"—")+'</td><td>'+esc(c.client_concerne||"—")+'</td><td>'+esc(c.reference||c.contrat||"—")+
          '</td><td>'+esc(date(c.date_document||p.depose_le.slice(0,10)))+'</td><td>'+esc(p.reference_suite?"Référencé localement":(p.chemin||[]).join(" / ")||"—")+'</td></tr>';
      }).join("");
      root.querySelector("[data-gedon-compte]").textContent=result.length+" document"+(result.length===1?"":"s");
      root.querySelector("[data-gedon-vide]").hidden=result.length!==0;
      output.closest(".gedon-liste-scroll").hidden=result.length===0;
    }
    search.onsubmit=e=>{e.preventDefault();filter();};
    search.oninput=filter;
    search.querySelector("[data-gedon-reinitialiser]").onclick=()=>{
      for(const field of search.elements) {
        if(field.type==="checkbox")field.checked=false;
        else if(field.name)field.value="";
      }
      filter();search.elements.q.focus();
    };
    filter();
  }
  function monter(view,root,data) {
    if(view==="ateliers") {
      monterCraft(root.querySelector("[data-gedon-craft]"),{
        documents:data.documents||[],
        ouvrir:async d=>{
          const response=await fetch(original(d.id));
          if(!response.ok)throw Error("La pièce n’est pas accessible.");
          return await response.arrayBuffer();
        },
        classer:(file,source,apres)=>deposer(data.rangement,file,source?{
          ...source.classement, titre:source.classement.titre||file.name
        }:{titre:file.name.replace(/\.[^.]+$/,"")},apres)
      });
      return monterEditeursGedon(root.querySelector("[data-gedon-editeurs]"),{
      documents:(data.documents||[]).filter(p=>!p.remplace_par&&p.mime==="application/pdf"),
      generer:payload=>call("gedon/editeurs/generer",payload),
      proposerDepot:({nom,mime,contenu},meta)=>{
        const bytes=Uint8Array.from(atob(contenu),c=>c.charCodeAt(0));
        return deposer(data.rangement,new File([bytes],nom,{type:mime}),{titre:meta.titre});
      }
    });}
    if(view==="factures-mail")return;
    if(view==="recuperation"){history=data.historique;return;}
    prefs=data.rangement;
    const p=data.document;
    if(!p) return tableRows(root,[...pieces,...(data.solutionRefs?.references||[]).map(refPiece)]);
    const pane=root.querySelector("[data-gedon-apercu]");
    call(API("apercu",p.id)).then(a=>{
      if(!pane?.isConnected) return;
      if(a.mode==="texte") {
        pane.innerHTML="<p class=\"caption\">Aperçu en texte, sans exécuter le document."+
          (a.tronque?" La lecture est partielle.":"")+"</p><pre>"+esc(a.texte||"Aucun texte lisible.")+"</pre>";
      } else {
        pane.innerHTML=p.mime==="application/pdf"?
          '<object data="'+original(p.id)+'" type="application/pdf" aria-label="Aperçu du PDF">'+
          link("Ouvrir le PDF",original(p.id))+'</object>':
          '<img src="'+original(p.id)+'" alt="'+esc(p.nom)+'">';
      }
    }).catch(e=>{if(pane?.isConnected) pane.textContent=e.message;});
    const account=root.querySelector("[data-gedon-compta]");
    const liens=data.solutionRefs?.liens_ged?.[p.id]||[];
    // Le catalogue a déjà rendu les écritures liées, sans générer un second lien.
    // La liaison directe reste un secours si le catalogue n’a pas remonté l’écriture.
    if(!liens.some(l=>destinationEcriture(safeOpen(l.ouvrir)))) call(API("liaison",p.id)).then(a=>{
      if(!account?.isConnected) return;
      if(a.validee) account.innerHTML='<p>'+esc("Compta Plus · Écriture "+(a.numero||"validée"))+'</p>'+
        lienVersEcriture(urlFor("compta","journaux-piece-"+encodeURIComponent(JSON.stringify(a.validee))));
      else if(a.brouillard) account.innerHTML='<p>Compta Plus · Brouillard</p>'+
        lienVersEcriture(urlFor("compta","saisie-compta"));
      else if(data.documents?.some(doc=>doc.id===p.id))
        account.innerHTML=link("Préparer une écriture",urlFor("compta","saisie-compta-justificatif-"+p.id));
    }).catch(()=>{});
  }
  function optionsLien(rows,key,c) {
    const affichage=r=>r.code&&r.code!==r.nom?r.nom+" ("+r.code+")":r.nom;
    const counts=new Map();
    for(const r of rows) counts.set(affichage(r),(counts.get(affichage(r))||0)+1);
    const options=rows.map(r=>[r.id,affichage(r)+(counts.get(affichage(r))>1?" · "+r.id:"")]);
    if(c[key+"_id"]&&c[key]&&!rows.some(r=>r.id===c[key+"_id"]))
      options.push([c[key+"_id"],c[key]+" (lien historique)"]);
    return options;
  }
  function sectionsDe(relations,axe,c) {
    if(!axe) return [];
    return optionsLien((relations.sections||[]).filter(s=>s.axe_id===axe),"section_analytique",
      axe===c.axe_analytique_id?c:{});
  }
  async function chargerClassement() {
    const [relations,managed,linked]=await Promise.all([call(API("relations")),call(API("pieces")),
      call(API("references")).catch(()=>null)]);
    const refs=(linked?.references||[]).map(refPiece);
    const valeurs={};
    for(const k of CHAMPS_SUGGERES) {
      // Un numéro de dossier ou de contrat appartient au classement, pas à une
      // déduction depuis le nom d’un fichier. Les autres champs des références
      // proviennent des métadonnées exactes fournies par les modules.
      const rows=["client","categorie","reference"].includes(k)?[...managed,...refs]:managed;
      valeurs[k]=byLabel(rows,k).filter(v=>typeof v==="string"&&v.trim()&&v.length<=140);
    }
    valeurs.tags=keywords(managed);
    return {relations,valeurs};
  }
  function champAvecChoix(label,key,value,max=140) {
    const id="gedon-combo-"+key;
    return '<div class="gestion-field" data-gedon-combo="'+esc(key)+'">'+
      '<label for="'+id+'">'+esc(label)+'</label>'+
      '<div class="gedon-combo-ligne">'+
      '<input id="'+id+'" name="'+esc(key)+'" value="'+esc(value)+'" type="text" maxlength="'+max+
      '" role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="'+id+'-liste" autocomplete="off">'+
      '<button type="button" class="btn" aria-label="'+esc("Afficher les suggestions : "+label)+'" aria-controls="'+id+'-liste" aria-expanded="false" tabindex="-1">▾</button></div>'+
      '<div id="'+id+'-liste" role="listbox" aria-label="'+esc(label)+' : suggestions" hidden></div>'+
      '<small data-gedon-combo-note class="caption" aria-live="polite"></small></div>';
  }
  function classementFields(c={},relations={}) {
    const fields=Object.entries(labels).map(([k,label])=>CHAMPS_SUGGERES.includes(k)?
      champAvecChoix(label,k,c[k]||""):
      text(label,k,c[k]||"",k==="date_document"?"date":"text",k==="date_document"?"":'maxlength="140"'));
    return '<div class="gedon-form-grille" data-gedon-relations>'+fields.join("")+
      choices("Client concerné","client_concerne_id",optionsLien(relations.clients||[],"client_concerne",c),c.client_concerne_id,"Aucun client rattaché")+
      choices("Axe analytique","axe_analytique_id",optionsLien(relations.axes||[],"axe_analytique",c),c.axe_analytique_id,"Aucun axe")+
      choices("Section / projet analytique","section_analytique_id",sectionsDe(relations,c.axe_analytique_id,c),
        c.section_analytique_id,"Aucune section")+
      champAvecChoix("Mots-clés (séparés par des virgules)","tags",(c.mots_cles||[]).join(", "),1220)+'</div>'+
      '<p class="caption">Tapez dans un champ ou ouvrez ses suggestions avec la flèche. Seule la valeur affichée dans le champ est enregistrée. Le tiers figure sur la pièce ; le client concerné et l’axe sont des rattachements vérifiés.</p>';
  }
  const combos=new WeakMap();
  function monterChoix(area,valeurs) {
    const controllers=new Map();
    for(const box of area.querySelectorAll("[data-gedon-combo]")) {
      const key=box.dataset.gedonCombo, field=box.querySelector("input"), list=box.querySelector("[role=listbox]");
      const button=box.querySelector("button"), note=box.querySelector("[data-gedon-combo-note]");
      const known=valeurs[key]||[], initial=field.value.trim(), accepted=new Set();
      let items=[], index=-1, review=null, picking=false, appendTags=false;
      const parts=()=>field.value.split(",").map(v=>v.trim()).filter(Boolean);
      function close() {
        list.hidden=true;field.setAttribute("aria-expanded","false");button.setAttribute("aria-expanded","false");
        index=-1;field.removeAttribute("aria-activedescendant");
      }
      function highlight(i) {
        index=i;
        [...list.children].forEach((el,j)=>{
          el.setAttribute("aria-selected",String(i===j));el.classList.toggle("is-active",i===j);
          el.style.outline=i===j?"2px solid currentColor":"";
        });
        if(i>=0) {
          field.setAttribute("aria-activedescendant",list.children[i].id);
          list.children[i].scrollIntoView?.({block:"nearest"});
        }else field.removeAttribute("aria-activedescendant");
      }
      function open(all=false) {
        appendTags=key==="tags"&&all&&!review;
        const raw=key==="tags"?(appendTags?"":field.value.split(",").at(-1).trim()):field.value.trim();
        const q=rapproche(raw);
        const used=key==="tags"?new Set((appendTags?parts():field.value.split(",").slice(0,-1)).map(rapproche)):new Set();
        const near=valeursProches(raw,known).filter(v=>!used.has(rapproche(v)));
        const matches=[...new Set([...near,...known.filter(v=>!used.has(rapproche(v))&&(all||!q||rapproche(v).includes(q)))])];
        items=review?[...review.candidates.map(v=>({v,label:"Réutiliser « "+v+" »"})),{v:review.value,label:"Garder « "+review.value+" »",keep:true}]:
          matches.map(v=>({v,label:v}));
        list.replaceChildren(...items.map((item,i)=>{
          const el=document.createElement("div");
          el.id=list.id+"-"+i;el.setAttribute("role","option");el.className="btn";
          el.style.cssText="display:block;width:100%;text-align:left;cursor:pointer;white-space:normal";
          el.textContent=item.label;
          el.addEventListener("pointerdown",e=>e.preventDefault());
          el.addEventListener("click",()=>pick(i));
          return el;
        }));
        if(!items.length) {close();note.textContent=all||!known.length?"Aucune valeur existante. Tu peux en saisir une.":"";return;}
        list.hidden=false;field.setAttribute("aria-expanded","true");button.setAttribute("aria-expanded","true");highlight(-1);
      }
      function pick(i) {
        const item=items[i];if(!item)return;
        if(key==="tags") {
          const values=parts();
          if(review) values[review.position]=item.v;
          else if(!appendTags&&field.value.trim()&&!field.value.trim().endsWith(",")) values[values.length-1]=item.v;
          else values.push(item.v);
          field.value=[...new Map(values.map(v=>[rapproche(v),v])).values()].join(", ");
        } else field.value=item.v;
        picking=true;field.dispatchEvent(new Event("input",{bubbles:true}));picking=false;review=null;
        if(item.keep) accepted.add(item.v);
        close();note.textContent="";field.focus();
      }
      field.addEventListener("input",()=>{
        if(picking)return;
        accepted.clear();review=null;note.textContent="";open();
      });
      field.addEventListener("keydown",ev=>{
        if(ev.key==="Escape"&&!list.hidden){ev.preventDefault();ev.stopPropagation();close();return;}
        if(ev.key==="ArrowDown"||ev.key==="ArrowUp") {
          ev.preventDefault();if(list.hidden)open(true);
          if(!list.hidden)highlight(index<0?(ev.key==="ArrowDown"?0:items.length-1):
            Math.max(0,Math.min(items.length-1,index+(ev.key==="ArrowDown"?1:-1))));
        }
        if(ev.key==="Enter"&&!list.hidden&&index>=0){ev.preventDefault();pick(index);}
        if(ev.key==="Tab") close();
      });
      button.addEventListener("pointerdown",ev=>ev.preventDefault());
      button.addEventListener("click",()=>{
        if(!list.hidden){close();return;}
        field.focus();open(true);
      });
      box.addEventListener("focusout",ev=>{if(!box.contains(ev.relatedTarget))close();});
      controllers.set(key,{initial,accepted,check(value,candidates,position){
        review={value,candidates,position};field.focus();open();
        note.textContent="Un libellé proche existe. Réutilise-le ou confirme ta saisie.";
      }});
    }
    combos.set(area,controllers);
  }
  function activerLiens(relations,c={},valeurs={}) {
    const area=document.querySelector("#formulaire [data-gedon-relations]");
    const axis=area?.querySelector('[name="axe_analytique_id"]');
    const section=area?.querySelector('[name="section_analytique_id"]');
    if(!axis||!section) return;
    const update=()=>{
      const previous=section.value;
      const options=sectionsDe(relations,axis.value,c);
      section.replaceChildren(new Option("Aucune section",""),...options.map(([id,nom])=>new Option(nom,id)));
      if(options.some(([id])=>id===previous)) section.value=previous;
      section.disabled=!axis.value;
    };
    axis.addEventListener("change",update);update();monterChoix(area,valeurs);
  }
  function readClass(fields,valeurs) {
    const output={...Object.fromEntries(Object.keys(labels).map(k=>[k,(fields[k]||"").trim()])),
      ...Object.fromEntries(Object.keys(labelsLiens).map(k=>[k+"_id",fields[k+"_id"]||""])),
      mots_cles:[...new Map((fields.tags||"").split(",").map(x=>x.trim()).filter(Boolean).map(x=>[rapproche(x),x])).values()]};
    const controls=combos.get(document.querySelector("#formulaire [data-gedon-relations]"));
    const examiner=(k,value,position)=>{
      const control=controls?.get(k);
      if(!control||control.accepted.has(value)||value===control.initial||
        (k==="tags"&&control.initial.split(",").map(v=>v.trim()).includes(value)))return;
      const proches=valeursProches(value,valeurs[k]||[]);
      if(proches.length){
        control.check(value,proches,position);
        throw Error("Vérifiez le libellé dans le champ indiqué, puis enregistrez. Rien n’a été modifié.");
      }
    };
    for(const k of CHAMPS_SUGGERES)examiner(k,output[k]);
    output.mots_cles.forEach((v,i)=>examiner("tags",v,i));
    return output;
  }
  async function deposer(settings,fichier=null,initial={},apres=null) {
    const {relations,valeurs}=await chargerClassement();
    form("Déposer un document",
      '<p>L’original est conservé sans le modifier. Son nom et son empreinte resteront disponibles.</p>'+
      (fichier?'<p><strong>Document choisi : '+esc(fichier.name)+'</strong></p>':
        '<label class="gestion-field">Fichier à déposer<input name="fichier" type="file" accept="'+ACCEPT+'" required></label>')+
      '<p class="caption">PDF, images, Word, Excel, PowerPoint, TXT ou CSV UTF-8 · 10 Mo max.</p>'+
      choices("Nature comptable","nature",Object.entries(NATURES),"autre","Sélectionner")+
      choices("Dossier racine","stockage",[["solution","Dossier Solution Plus"],
        ...(settings.racine_gedon?[["gedon","Dossier local GED&ON"]]:[])],settings.mode,"Par défaut")+
      classementFields(initial,relations,valeurs),async fields=>{
        const classement=readClass(fields,valeurs);
        const f=fichier||fields.fichier;
        if(!f?.size||f.size>10*1024*1024) throw Error("Sélectionnez un fichier de 10 Mo maximum.");
        const data=new Uint8Array(await f.arrayBuffer());
        let binary="";
        for(let i=0;i<data.length;i+=16384) binary+=String.fromCharCode(...data.subarray(i,i+16384));
        const result=await call(API("deposer"),{nom:f.name,content:btoa(binary),nature:fields.nature||"autre",
          stockage:fields.stockage,classement});
        await refresh(result.reprise?"Original identique retrouvé : aucun doublon ajouté, classement précédent conservé.":
          "Document déposé et classé dans GED&ON.");
        setTimeout(()=>{location.href=pieceHref(result.piece.id);},0);
        if(apres)apres(result);
      },"Déposer le document");
    activerLiens(relations,initial,valeurs);
  }
  function previsualiserReorganisation(projet,apercu) {
    const blo=Array.isArray(apercu.blocages)?apercu.blocages:[];
    const rows=(apercu.documents||[]).filter(d=>d.ancien!==d.nouveau).slice(0,35);
    const summary='<p>'+esc(apercu.a_deplacer)+' fichier(s) à réorganiser · '+esc(apercu.identiques)+
      ' déjà à leur place · '+esc(apercu.total)+' original(aux) géré(s).</p>'+
      '<p><strong>Destination : </strong><code>'+esc(apercu.nouveau.racine_active)+'</code></p>'+
      '<p class="caption">Les fichiers seulement référencés ne bougent pas. Les anciens sous-dossiers vides sont retirés après vérification. La racine, les sauvegardes et les dossiers contenant encore des fichiers sont conservés.</p>'+
      (rows.length?'<div class="scroll"><table><thead><tr><th>Document</th><th>Avant</th><th>Après</th></tr></thead><tbody>'+
        rows.map(row=>'<tr><td>'+esc(row.nom)+'</td><td><code>'+esc(row.ancien)+'</code></td><td><code>'+esc(row.nouveau)+
          '</code></td></tr>').join("")+'</tbody></table></div>':"")+
      (apercu.a_deplacer>rows.length?'<p class="caption">Aperçu limité aux 35 premiers déplacements.</p>':"");
    if(!apercu.applicable) return form("Réorganisation bloquée",summary+
      '<ul>'+blo.slice(0,35).map(d=>'<li>'+esc((d.nom||"Répertoire")+" : "+d.motif)+'</li>').join("")+
      '</ul><p>Aucun fichier ni paramètre ne change.</p>',async()=>{},"Fermer");
    return form("Confirmer le nouveau rangement",summary+
      '<label class="check"><input type="checkbox" name="confirm" required>Appliquer les paramètres et réorganiser les fichiers gérés</label>',
      async f=>{
        const result=await call(API("reorganisation-appliquer"),{...projet,token:apercu.token,confirmer:!!f.confirm});
        await refresh(result.message||"Rangement appliqué.");
        const conserves=[...(result.retenus||[]).map(d=>({nom:d.nom,motif:d.motif})),
          ...(result.dossiers_conserves||[]).map(d=>({nom:d.chemin,motif:d.motif}))];
        if(conserves.length) setTimeout(()=>form("Éléments d’origine conservés",
          '<p>Aucun fichier non déplacé ni dossier non vide n’a été supprimé.</p>'+
          '<ul>'+conserves.slice(0,40).map(d=>'<li>'+esc(d.nom+" : "+d.motif)+'</li>').join("")+'</ul>'+
          (conserves.length>40?'<p>'+esc(conserves.length-40)+' autre(s) élément(s) conservé(s).</p>':""),
          async()=>{},"Fermer"),0);
      },"Appliquer le rangement");
  }
  function preferenceForm(s) {
    const levels=Array.from({length:6},(_,i)=>
      choices("Niveau "+(i+1),"niveau_"+i,Object.entries(s.niveaux),s.arborescence[i],"Aucun niveau"));
    const model=(s.nommage||[]).length?s.nommage:["date","categorie","client","reference"];
    const noms=Array.from({length:6},(_,i)=>choices("Élément "+(i+1)+" du nom","nom_"+i,
      Object.entries(s.noms_disponibles||{}),model[i],"Aucun élément"));
    return form("Configurer le stockage GED&ON",
      '<p>Si la racine ou la structure change, GED&ON présente les déplacements avant d’appliquer les réglages. Créez le nouveau répertoire sur le Mac ou le serveur avant de le sélectionner.</p>'+
      choices("Dossier racine par défaut","mode",[["solution","Dossier Solution Plus"],["gedon","Dossier local personnalisé"]],s.mode,"Sélectionner")+
      text("Chemin absolu du dossier existant","racine",s.racine_gedon,"text",'maxlength="1000" placeholder="/Users/…/Documents/GED"')+
      choices("Documents Solution Plus","documents_solution",[["reference","Référencer sans copier"],["copie","Copier dans le coffre"]],s.documents_solution,"Sélectionner")+
      '<fieldset><legend>Sous-dossiers des documents gérés</legend><div class="gedon-form-grille">'+levels.join("")+'</div>'+
      '<p class="caption">Le tiers et le client concerné sont indépendants. Pour classer par projet, choisissez Axe analytique puis Section / projet analytique.</p></fieldset>'+
      '<fieldset><legend>Nommage sur le disque</legend>'+
      '<label class="check"><input name="nommer" type="checkbox" '+((s.nommage||[]).length?"checked":"")+'> Renommer les fichiers selon cette règle</label>'+
      '<div class="gedon-form-grille">'+noms.join("")+'</div><p class="caption">Seuls les éléments connus sont utilisés, dans l’ordre choisi.</p></fieldset>'+
      '<p class="caption">Le nom de dossier « non renseigné » est utilisé pour les métadonnées manquantes. Sans date de document, la date de dépôt est utilisée.</p>',
      async f=>{
        const arborescence=Array.from({length:6},(_,i)=>f["niveau_"+i]).filter(Boolean);
        if(new Set(arborescence).size!==arborescence.length)throw Error("Chaque niveau de classement doit être différent.");
        const nommage=f.nommer?Array.from({length:6},(_,i)=>f["nom_"+i]).filter(Boolean):[];
        if(f.nommer&&!nommage.length||new Set(nommage).size!==nommage.length)throw Error("Choisissez des éléments différents pour le nom du fichier.");
        const projet={mode:f.mode,racine:f.racine,arborescence,nommage,documents_solution:f.documents_solution,revision:s.revision};
        if(f.mode===s.mode&&(f.mode!=="gedon"||f.racine.trim()===s.racine_gedon)&&JSON.stringify(arborescence)===JSON.stringify(s.arborescence)&&
            JSON.stringify(nommage)===JSON.stringify(s.nommage||[])){
          await call(API("parametres"),projet);
          await refresh("Paramètres enregistrés pour les documents de Solution Plus.");
          return;
        }
        const apercu=await call(API("reorganisation-apercu"),projet);
        setTimeout(()=>previsualiserReorganisation(projet,apercu),0);
      },"Continuer");
  }
  async function act(name,key,data) {
    if(name==="ged-actualiser") return refresh("GED&ON actualisé.");
    if(name==="ged-deposer") return deposer(data.rangement);
    if(name==="ged-rangement") return preferenceForm(data.rangement);
    if(name==="ged-reorganiser"&&data.rangement){
      const s=data.rangement;
      const projet={mode:s.mode,racine:s.racine_gedon,arborescence:s.arborescence,nommage:s.nommage||[],
        documents_solution:s.documents_solution,revision:s.revision};
      return previsualiserReorganisation(projet,await call(API("reorganisation-apercu"),projet));
    }
    if(name==="ged-copier-suite-lot"&&data.rangement?.documents_solution==="copie"&&!data.solutionReference) {
      const s=data.rangement,refs=(data.solutionRefs?.references||[]).filter(r=>r.copiable);
      const subset=refs.slice(0,40);
      if(!subset.length) return;
      return form("Copier les originaux éligibles",
        '<p>'+subset.length+' original(aux) vérifié(s) seront copiés dans la racine GED&ON : <code>'+esc(s.racine_active)+'</code>. Leurs fichiers et liens d’origine restent intacts.</p>'+
        (refs.length>subset.length?'<p>Ce passage est limité à 40 fichiers. Recommencez pour le lot suivant.</p>':"")+
        '<p>Les documents sans fichier source et les aperçus ne sont pas copiés.</p>'+
        '<label class="check"><input type="checkbox" name="confirm" required>Confirmer la copie locale de ce lot</label>',
        async f=>{
          let copies=0,reprises=0;const failures=[];
          for(const d of subset){
            try {
              const result=await call(API("copier-reference"),{id:d.id,sha256:d.sha256,revision:s.revision,confirmer:!!f.confirm,
                classement:{titre:d.nom,client:d.client||"",categorie:d.categorie||d.module,reference:d.reference||"",date_document:d.date||"",mots_cles:[]}});
              if(result.reprise)reprises++;else copies++;
            } catch(error){failures.push(d.nom+" : "+error.message);}
          }
          await refresh(copies+" copie(s) classée(s), "+reprises+" déjà présente(s).");
          if(failures.length) setTimeout(()=>form("Copies non effectuées",
            '<ul>'+failures.map(m=>'<li>'+esc(m)+'</li>').join("")+'</ul><p>Les originaux n’ont pas été modifiés.</p>',
            async()=>{},"Fermer"),0);
        },"Copier ce lot");
    }
    if(name==="ged-copier-suite"&&data.solutionReference?.fiche?.id===key) {
      const d=data.solutionReference.fiche,s=data.rangement,{relations,valeurs}=await chargerClassement();
      const initial={titre:d.nom,client:d.client,categorie:d.categorie,reference:d.reference,date_document:d.date};
      form("Copier le document dans GED&ON",
        '<p>La copie est enregistrée dans la racine GED&ON : <code>'+esc(s.racine_active)+'</code>. Le fichier du module ne change pas.</p>'+
        classementFields(initial,relations,valeurs)+
        '<label class="check"><input type="checkbox" name="confirm" required>Confirmer la copie locale</label>',
        async f=>{
          const result=await call(API("copier-reference"),{id:key,sha256:d.sha256,revision:s.revision,
            confirmer:!!f.confirm,classement:readClass(f,valeurs)});
          await refresh(result.reprise?"Original identique déjà présent : aucune copie en double.":"Copie du document classée dans GED&ON.");
          setTimeout(()=>{location.href=pieceHref(result.piece.id);},0);
        },"Copier dans le coffre");
      activerLiens(relations,initial,valeurs);
      return;
    }
    const p=data.document;
    if(name==="ged-mail-rejeter"||name==="ged-mail-reintegrer"||name==="ged-mail-revenir"){
      const rejected=name==="ged-mail-rejeter",retour=name==="ged-mail-revenir";
      await call(API(rejected?"mail-rejeter":retour?"mail-revenir":"mail-reintegrer"),{id:key});
      return refresh(rejected?"Pièce rejetée, récupérable pendant 30 jours. Aucun courriel modifié.":"Pièce remise à traiter.");
    }
    if(name==="ged-mail-voir"){
      const doc=data.documents?.find(d=>d.id===key);
      if(!doc) throw Error("Ce document n’est plus disponible.");
      return form("Voir le document reçu",classementAvecPiece(doc,
        '<p>'+esc(doc.nom)+'</p><p class="caption">Reçu le '+esc(date(doc.recu.slice(0,10)))+'</p>',false),async()=>{},"Fermer l’aperçu");
    }
    if(name==="ged-mail-classer"){
      const doc=data.documents?.find(d=>d.id===key);
      if(!doc) throw Error("Le document de la boîte de réception est indisponible.");
      const {relations,valeurs}=await chargerClassement();
      form("Classer le document reçu",
        classementAvecPiece(doc,
          classementFields(doc.classement,relations,valeurs)+
          '<div class="gedon-reception-commandes">'+
          '<button type="button" class="primary" data-reception-suite="document">Valider le document</button>'+
          '<button type="button" data-reception-suite="compta">Passer l’écriture</button></div>'+
          '<details class="gedon-reception-options"><summary>Options de saisie</summary>'+
          '<label class="check"><input type="checkbox" name="lire_facture"> Lire la facture avant la saisie</label></details>'+
          '<input type="hidden" name="suite" value="document">'),async f=>{
          const compta=f.suite==="compta";
          const buttons=[...document.querySelectorAll("[data-reception-suite]")];
          for(const btn of buttons) btn.disabled=true;
          try {
            await call(API(compta?"mail-preparer":"mail-classer"),{id:key,revision:doc.revision_classement,classement:readClass(f,valeurs)});
            await refresh(compta?"Classement préparé. L’original reste en attente de validation.":"Document validé et classé dans GED&ON.");
            if(compta)setTimeout(()=>{location.href=urlFor("compta","saisie-compta-reception-"+(f.lire_facture?"ocr-":"")+key);},0);
          } finally {
            for(const btn of buttons) btn.disabled=false;
            const suite=document.querySelector('#action-form input[name="suite"]');
            if(suite) suite.value="document";
          }
        },"Valider le document");
      activerLiens(relations,doc.classement,valeurs);
      const formEl=document.querySelector("#action-form"), next=formEl.querySelector('button[type="submit"]');
      const suite=formEl.querySelector('input[name="suite"]');
      next.hidden=true;
      formEl.querySelector("#actions-form-module").append(
        formEl.querySelector(".gedon-reception-options"),formEl.querySelector(".gedon-reception-commandes"));
      formEl.querySelectorAll("[data-reception-suite]").forEach(btn=>btn.addEventListener("click",()=>{
        if(next.disabled||!formEl.reportValidity())return;
        suite.value=btn.dataset.receptionSuite;
        formEl.requestSubmit(next);
      }));
      return;
    }
    if(name==="ged-mail-config"){
      const c=await call(API("mail-config"));
      const input=(label,key,value,type="text")=>'<label>'+esc(label)+'<input type="'+type+'" name="'+key+
        '" value="'+esc(value||"")+'" autocomplete="'+(type==="password"?"new-password":"off")+'" /></label>';
      const options=[["off","Désactiver la relève"],...Object.entries(c.presets).map(([id,p])=>[id,p.label]),
        ["forget","Retirer la configuration et les identifiants"]];
      form("Boîte de réception de ce dossier",
        '<p>Choisis un fournisseur : les réglages de réception sont remplis automatiquement.</p>'+
        '<label for="ged-mail-provider">Fournisseur</label><select id="ged-mail-provider" name="provider">'+
        options.map(([key,label])=>'<option value="'+key+'"'+(key===(c.enabled?c.provider:"off")?" selected":"")+
          '>'+esc(label)+'</option>').join("")+'</select>'+
        '<p class="caption" data-mail-summary aria-live="polite"></p>'+
        '<p data-mail-note></p>'+
        '<div data-mail-fields class="stack">'+input("Adresse de la boîte","address",c.address,"email")+
        '<div data-mail-ms class="stack">'+input("ID du locataire Microsoft Entra","tenant",c.tenant)+
        input("ID de l’application Microsoft Entra","client",c.client)+'</div>'+
        '<label for="ged-mail-secret" data-mail-secret-label>Mot de passe IMAP ou secret Microsoft</label>'+
        '<input id="ged-mail-secret" type="password" name="secret" autocomplete="new-password" />'+
        '<p class="caption" data-mail-saved>Laisse le champ secret vide pour garder la valeur enregistrée si la boîte ne change pas.</p>'+
        '<details data-mail-imap><summary>Réglages avancés</summary><div class="stack">'+
        input("Serveur IMAP (SSL/TLS, port 993)","host","")+input("Identifiant IMAP (adresse par défaut)","user","")+
        input("Dossier IMAP","folder","INBOX")+'</div></details>'+
        '<label><input type="checkbox" name="auto"'+(c.auto?" checked":"")+' /> Relever automatiquement toutes les 5 minutes quand Solution Plus tourne</label></div>',
        async f=>{
          try{ await call(API("mail-config"),{...f,auto:!!f.auto}); }
          finally{ const field=document.querySelector('#champs input[name="secret"]'); if(field)field.value=""; }
          return refresh("Paramètres de boîte enregistrés pour ce dossier.");
        });
      const dlg=document.querySelector("#formulaire");
      const mode=dlg.querySelector('#ged-mail-provider');
      const fields=dlg.querySelector("[data-mail-fields]"), imap=dlg.querySelector("[data-mail-imap]"), ms=dlg.querySelector("[data-mail-ms]");
      const summary=dlg.querySelector("[data-mail-summary]"), note=dlg.querySelector("[data-mail-note]");
      const secret=dlg.querySelector("#ged-mail-secret"), submit=dlg.querySelector('button[type="submit"]');
      const get=name=>dlg.querySelector('input[name="'+name+'"]');
      const show=(el,yes)=>{el.hidden=!yes;el.style.display=yes?"":"none";el.querySelectorAll("input").forEach(i=>i.disabled=!yes);};
      const showProtocol=()=>{
        const p=c.presets[mode.value];
        const host=p?.protocol==="IMAP"&&p?.ready?(get("host").value.trim()||p.host):p?.host;
        summary.textContent=p?[p.protocol,host,"port "+p.port,p.encryption].filter(Boolean).join(" · "):"";
      };
      const change=()=>{
        const v=mode.value,p=c.presets[v], original=v===c.provider, active=!!p?.ready;
        note.textContent=p?.note||"";
        show(fields,active);
        show(imap,active&&p.protocol==="IMAP");
        show(ms,active&&v==="microsoft");
        imap.open=v==="imap";
        get("host").value=original?(c.host||p?.host||""):(p?.host||"");
        get("host").readOnly=v==="google";
        get("user").value=original?(c.user||""):"";
        get("folder").value=original?(c.folder||"INBOX"):"INBOX";
        get("tenant").value=original?(c.tenant||""):"";
        get("client").value=original?(c.client||""):"";
        secret.value="";
        show(dlg.querySelector("[data-mail-saved]"),active&&original);
        dlg.querySelector("[data-mail-secret-label]").textContent=v==="microsoft"?"Secret de l’application Microsoft":p?.auth||"";
        submit.disabled=!!p&&!p.ready;
        showProtocol();
      };
      get("host").addEventListener("input",showProtocol);
      mode.addEventListener("change",change);change();
      dlg.addEventListener("close",()=>{secret.value="";},{once:true});
      return;
    }
    if(name==="ged-mail-tester"){
      await call(API("mail-tester"),{});
      return refresh("Connexion en lecture seule vérifiée. Aucun message ni document importé.");
    }
    if(name==="ged-mail-relever"){
      notify("Relève de la boîte et lecture des originaux en cours…");
      const r=await call(API("mail-relever"),{});
      return refresh(r.messages+" nouveau(x) mail(s) vérifié(s), "+r.deposes+" document(s) reçu(s), "+r.ignores+" pièce(s) ignorée(s), "+r.echecs+" échec(s). Aucun mail modifié.");
    }
    if(name==="ged-classer"&&p?.id===key) {
      const {relations,valeurs}=await chargerClassement();
      form("Modifier le classement",
        classementAvecPiece(p,'<p>La fiche et la recherche sont mises à jour. L’original reste en place jusqu’à une réorganisation confirmée.</p>'+
        classementFields(p.classement,relations,valeurs)),async f=>{
          await call(API("classer"),{id:key,revision:p.revision_classement,classement:readClass(f,valeurs)});
          await refresh("Classement du document enregistré.");
        });
      activerLiens(relations,p.classement,valeurs);
      return;
    }
    if(name==="ged-remplacer"&&p?.id===key) return form("Relier le corrigé à son original",
      '<p>La fiche ouverte est le nouveau document. L’original restera accessible par le lien et les références comptables ne seront pas modifiées.</p>'+
      choices("Original à remplacer","ancien",pieces.filter(x=>x.id!==key&&!x.remplace_par)
        .map(x=>[x.id,docTitle(x)+" · "+x.version.slice(0,8)]),"","Choisir un original"),async f=>{
        await call(API("remplacer"),{id:key,ancien:f.ancien,revision:p.revision_classement});
        await refresh("Les deux documents sont liés. Le corrigé est proposé dans la recherche.");
      },"Relier les documents");
    if(["ged-telecharger-historique","ged-copier-historique"].includes(name)) {
      const f=await obtenirVersion(scope,key);
      const doc=history.documents.find(row=>row.versions.some(v=>v.chemin===key));
      if(name==="ged-copier-historique"){
        const settings=await call(API("parametres"));
        return deposer(settings,f,doc?{titre:doc.titre,client:doc.client,dossier:doc.dossier,categorie:doc.type,
          contrat:doc.reference,reference:doc.produit,date_document:doc.date,mots_cles:doc.mots_cles}: {});
      }
      const url=URL.createObjectURL(f),a=document.createElement("a");
      a.href=url;a.download=f.name;document.body.append(a);a.click();a.remove();
      setTimeout(()=>URL.revokeObjectURL(url),2000);
    }
  }
  return {load,render,monter,act,deposer};
}

