import {piecesEcriture,renduPieces} from "./assets/compta-pieces.js";

/* Document originals belong to the GED&ON coffre, never to the accounting book. */
const kinds={auto:"Reconnaissance automatique",facture:"Facture fournisseur",declaration:"Déclaration",autre:"Autre justificatif"};
const MAX=10*1024*1024;
const original=id=>"api/gedon/original?"+new URLSearchParams({id});
const route=(name,id)=>"gedon/"+name+(id?"?"+new URLSearchParams({id}):"");
export const linksGEDON=(esc,pieces=[])=>pieces.length?'<div class="stack"><h3>Justificatifs GED&amp;ON</h3>'+
  pieces.map(p=>'<a class="button" rel="noopener" target="_blank" href="'+original(p.id)+'">Ouvrir '+esc(p.nom)+'</a>').join("")+'</div>':"";
function chooser(esc,pieces,prefs,preselected="") {
  return '<p>Choisissez un original à importer, ou une version déjà conservée dans ce dossier. Un lien seul ou un raccourci de l’atelier historique doit d’abord être importé comme fichier.</p>'+
    (pieces.length?'<label class="gestion-field">Version GED&amp;ON existante<select name="existing"><option value="">Aucune</option>'+
      pieces.map(p=>'<option value="'+esc(p.id)+'"'+(p.id===preselected?" selected":"")+'>'+esc(p.nom+" · "+kinds[p.nature]+" · "+p.id.slice(0,8))+'</option>').join("")+'</select></label>':"")+
    '<label class="gestion-field">Original à importer (PDF, Word .docx, Excel .xlsx, JPEG ou PNG · 10 Mo max.)<input type="file" name="file" accept=".pdf,.docx,.xlsx,.jpg,.jpeg,.png"></label>'+
    '<label class="gestion-field">Nature du nouveau document<select name="nature">'+Object.entries(kinds).map(([v,n])=>
      '<option value="'+v+'">'+n+'</option>').join("")+'</select></label>'+
    '<label class="gestion-field">Rangement du nouvel original<select name="stockage"><option value="solution" '+(prefs.mode==="solution"?"selected":"")+
    '>Dossier Solution Plus</option>'+(prefs.racine_gedon?'<option value="gedon" '+(prefs.mode==="gedon"?"selected":"")+
    '>Dossier défini dans GED&amp;ON</option>':"")+'</select></label>';
}
async function resolvePiece(call,fields,pieces) {
  if(fields.file?.size && fields.existing) throw Error("Choisissez soit un original à importer, soit un document GED&ON existant.");
  if(fields.existing) {
    const piece=pieces.find(p=>p.id===fields.existing);
    if(!piece) throw Error("Version indisponible dans ce dossier.");
    return {piece,reprise:true};
  }
  const f=fields.file;
  if(!f?.size||f.size>MAX) throw Error("Sélectionnez un original de 10 Mo maximum.");
  const bytes=new Uint8Array(await f.arrayBuffer());
  let raw="";
  for(let i=0;i<bytes.length;i+=16384) raw+=String.fromCharCode(...bytes.subarray(i,i+16384));
  return call(route("deposer"),{nom:f.name,content:btoa(raw),nature:fields.nature,stockage:fields.stockage});
}
export function GEDON(ui) {
  const {esc,form,notify,call,refresh}=ui;
  const list=()=>call(route("pieces"));
  const settings=()=>call(route("parametres"));
  async function deposit() {
    return form("Intégrer une pièce dans GED&ON",chooser(esc,[],await settings()),async fields=>{
      const r=await resolvePiece(call,fields,[]);
      await refresh(r.reprise?"Original identique déjà conservé. Aucune copie créée.":"Original conservé dans le coffre GED&ON.");
    },"Déposer");
  }
  async function intake(data,entry,openDraft,review) {
    const current=data.drafts.ecritures.find(e=>e.id===entry);
    const [pieces,prefs]=await Promise.all([list(),settings()]);
    const result=form(current?"Joindre un justificatif à l’écriture":"Intégrer une pièce",
      '<div class="cp-form-piece cp-piece-choix"><div>'+
      (current?'<p>La pièce est conservée dans GED&amp;ON, puis liée à cette écriture. Aucun calcul ni validation automatique.</p>':
        '<p>L’original est d’abord conservé dans GED&amp;ON. Seule une facture fournisseur est analysée. Pour une déclaration ou une autre pièce, ouvrez d’abord l’écriture et utilisez « Joindre un justificatif ».</p>')+
      chooser(esc,pieces,prefs,current?"":entry)+'<p class="caption" role="status" data-gedon-etat></p></div><div class="piece-apercu-choix" data-gedon-choix></div></div>',async fields=>{
        const {piece}=await resolvePiece(call,fields,pieces);
        const d=data.drafts;
        if(current) {
          const r=await call("compta/travail/joindre-gedon",{id:current.id,revision:d.revision,gedon_version:piece.id});
          return refresh(r.message);
        }
        if(!["auto","facture"].includes(piece.nature)) {
          notify("Original conservé. Vous pourrez le joindre à une écriture du brouillard, sans lecture automatique.");
          return;
        }
        const known=await call(route("liaison",piece.id));
        if(known.validee) {
          notify("Cette pièce est déjà liée à l’écriture validée "+known.numero+".");
          setTimeout(()=>{location.hash="compta/journaux-piece-"+encodeURIComponent(JSON.stringify(known.validee));},0);
          return;
        }
        if(known.brouillard) {
          notify("Facture déjà au brouillard : aucune nouvelle écriture créée.");
          setTimeout(()=>openDraft(known.brouillard),0);
          return;
        }
        const status=document.querySelector("[data-gedon-etat]");
        if(status) status.textContent="Original conservé. Lecture locale en cours, jusqu’à deux minutes pour un scan. Aucune écriture n’est créée.";
        let result;
        try { result=await call(route("analyser"),{id:piece.id}); }
        finally { if(status) status.textContent=""; }
        if(result.mode==="pièce seule") {
          notify(result.warnings?.[0]||"Original conservé. Aucune facture proposée.");
          return;
        }
        setTimeout(()=>review(result),0);
      },current?"Déposer ou joindre":"Intégrer et analyser");
    const dialog=document.querySelector("#formulaire"), listing=dialog.querySelector('select[name="existing"]');
    const pane=dialog.querySelector("[data-gedon-choix]"), layout=dialog.querySelector(".cp-piece-choix");
    const update=()=>{
      const doc=pieces.find(p=>p.id===listing?.value);
      layout.classList.toggle("cp-piece-choix-vide",!doc);
      pane.hidden=!doc;
      pane.innerHTML=doc?renduPieces(esc,piecesEcriture({pieces_gedon:[doc]})):"";
    };
    listing?.addEventListener("change",update);update();
    return result;
  }
  async function editStorage() {
    const s=await settings();
    return form("Rangement du coffre GED&ON",'<p>Choisissez le rangement par défaut pour les prochains originaux de ce dossier. Les pièces déjà classées restent où elles sont.</p>'+
      '<label class="gestion-field">Rangement par défaut<select name="mode">'+
      '<option value="solution" '+(s.mode==="solution"?"selected":"")+'>Dossier Solution Plus</option>'+
      '<option value="gedon" '+(s.mode==="gedon"?"selected":"")+'>Dossier défini dans GED&amp;ON</option></select></label>'+
      '<label class="gestion-field">Chemin absolu du dossier GED&amp;ON existant sur le Mac hôte<input name="racine" maxlength="1000" type="text" value="'+esc(s.racine_gedon)+'" placeholder="/Users/…/Documents/GED"></label>',
      async fields=>{
        await call(route("parametres"),{...fields,revision:s.revision});
        await refresh("Rangement du coffre enregistré.");
      },"Enregistrer le rangement");
  }
  function panel(pieces,prefs={}) {
    return '<section class="card gestion-card" aria-label="Coffre des justificatifs"><div class="card-head">'+
      '<h2>Coffre des justificatifs (bac à sable)</h2><div class="row-actions">'+ui.action("Rangement…","ged-rangement")+ui.action("Intégrer une pièce","ged-deposer")+'</div></div>'+
      '<p class="caption">Originaux du dossier conservés en fichiers distincts. Compta n’enregistre qu’un lien vers la version. Rangement par défaut : '+
      esc(prefs.mode==="gedon"?"Dossier GED&ON":"Dossier Solution Plus")+'</p>'+
      ui.table(["Original","Nature","Rangement","Version","Déposé le"],pieces.map(p=>'<tr><td><a rel="noopener" target="_blank" href="'+original(p.id)+'">'+
        esc(p.nom)+'</a></td><td>'+esc(kinds[p.nature]||p.nature)+'</td><td>'+esc(p.stockage==="gedon"?"Dossier GED&ON":"Dossier Solution Plus")+'</td><td><code title="'+esc(p.version)+'">'+esc(p.version.slice(0,12))+
        '</code></td><td>'+esc(p.depose_le.slice(0,10))+'</td></tr>'),"Aucun justificatif conservé dans ce dossier.")+'</section>';
  }

  function memorySpec(old,proposal) {
    const invoices=(old.pieces_gedon||[]).filter(p=>p.nature==="facture");
    const id=proposal?.gedon_import||(invoices.length===1?invoices[0].id:"");
    if(!id) return null;
    const prep=old.gedon_memoire_prep;
    return {piece:id,nature:proposal?.memo?.nature||prep?.nature||"",remember:prep?.confirme===true,
      suggestion:proposal?.memo?.suggestion,tiers:proposal?.memo?.tiers||""};
  }
  function memoryFields(spec) {
    if(!spec) return "";
    return '<fieldset class="gestion-group" data-cp-memoire><legend>Compte connu pour cet achat</legend>'+
      '<label class="gestion-field">Nature de l’achat à mémoriser<input name="gedon_nature" value="'+esc(spec.nature)+'" maxlength="110" placeholder="Ex. marqueurs tableau blanc"></label>'+
      '<p class="caption">Décrivez le même article ou service, sans n° de facture, date ou quantité. La proposition dépend aussi du fournisseur sélectionné sur la ligne 401.</p>'+
      '<div class="row-actions"><button type="button" data-memoire-chercher>Rechercher un compte connu</button>'+
      '<button type="button" data-memoire-utiliser hidden></button></div><p role="status" data-memoire-resultat></p>'+
      '<label class="check"><input type="checkbox" name="gedon_memoriser" '+(spec.remember?"checked":"")+'>'+
      'Mémoriser cette nature et le compte choisi après validation définitive</label></fieldset>';
  }
  function wireMemory(spec,lines,proposal) {
    if(!spec) return;
    const pane=document.querySelector("[data-cp-memoire]"),nature=pane.querySelector('[name="gedon_nature"]');
    const status=pane.querySelector("[data-memoire-resultat]"),search=pane.querySelector("[data-memoire-chercher]");
    const apply=pane.querySelector("[data-memoire-utiliser]");
    const input=(entry,name)=>entry.querySelector('[name="'+name+'"]');
    const selectedTier=()=>{
      const credits=[...lines.children].filter(e=>Number(input(e,"credit").value)>0 && /^401/.test(input(e,"compte").value));
      return credits.length===1?input(credits[0],"tiers").value:"";
    };
    const charge=()=>{
      const rows=[...lines.children].filter(e=>{
        const code=input(e,"compte").value.trim();
        return (!code||/^6[012]/.test(code)) && Number(input(e,"debit").value)>0;
      });
      return rows.length===1?input(rows[0],"compte"):null;
    };
    let active=null;
    const clear=()=>{active=null;apply.hidden=true;status.textContent="";};
    function show(result, manual=false) {
      clear();
      if(result?.etat==="propose") {
        active={compte:result.compte,nature:nature.value,tiers:selectedTier()};
        status.textContent=result.compte+" · "+result.libelle+" — même fournisseur et même nature dans l’écriture validée "+result.numero+
          (result.reference?" (pièce "+result.reference+")":"")+" du "+result.date+". Vérifiez avant d’utiliser.";
        apply.textContent="Utiliser "+result.compte;
        apply.hidden=!charge();
        if(apply.hidden) status.textContent+=" Saisissez une seule ligne de charge pour appliquer la suggestion ici.";
      } else {
        status.textContent=result?.message||(manual?"Aucun compte connu pour ce fournisseur et cette nature.":"");
      }
    }
    nature.addEventListener("input",clear);
    lines.addEventListener("change",e=>{if(e.target.matches('[name="tiers"],[name="compte"]')) clear();});
    search.addEventListener("click",async()=>{
      const tiers=selectedTier(), query=nature.value.trim();
      clear();
      if(!tiers||!query) {status.textContent="Sélectionnez le fournisseur sur la ligne 401 et précisez la nature.";return;}
      search.disabled=true;
      status.textContent="Recherche dans les écritures validées.";
      try {
        const r=await call("compta/travail/suggestion-gedon",{piece:spec.piece,nature:query,tiers});
        if(pane.isConnected&&query===nature.value.trim()&&tiers===selectedTier()) show(r,true);
      } catch(error) { if(pane.isConnected) status.textContent=error.message; }
      finally {search.disabled=false;}
    });
    apply.addEventListener("click",()=>{
      const field=charge();
      if(!active||active.nature!==nature.value||active.tiers!==selectedTier()||!field) {clear();return;}
      const compte=active.compte;
      field.value=compte;field.dispatchEvent(new Event("input",{bubbles:true}));field.focus();
      apply.hidden=true;
      status.textContent="Compte "+compte+" repris dans la ligne. Vous pouvez le modifier avant de l’enregistrer.";
    });
    if(proposal && selectedTier()===spec.tiers && spec.nature && spec.suggestion) show(spec.suggestion);
  }

  function prepared(result,d) {
    const sum=value=>value!==null&&value!==""&&Number.isFinite(Number(value))?Math.round(Number(value)*100):null;
    const ht=sum(result.amount_ht),vat=sum(result.vat_amount),ttc=sum(result.amount_ttc);
    const tier=d.tiers.find(([id])=>id===result.tiers_propose)?.[0]||"";
    const general=d.comptes.find(([num])=>num===(result.tiers_general||"401000"))?.[0]||"";
    const vatCode=d.comptes.find(([num])=>num==="445660")?.[0]||"";
    const label=result.tiers_nom||result.supplier_name||"";
    const lines=[{libelle:"Achats à vérifier",debit:ht>0?ht:null}];
    if(vat>0) lines.push({compte:vatCode,libelle:"TVA à vérifier",debit:vat});
    lines.push({compte:general,tiers:tier,libelle:label,credit:ttc>0?ttc:null});
    const note='<div class="gestion-notes"><strong>À vérifier avant tout enregistrement au brouillard</strong><p>'+
      esc(result.mode+" · "+(label||"Fournisseur non identifié"))+
      '</p>'+
      (result.due_date?'<p>Échéance lue : '+esc(result.due_date)+' · affichée pour contrôle, non enregistrée par cet écran.</p>':"")+
      '<p class="caption">Date et référence '+(result.date&&result.invoice_number?"proposées, à vérifier":"incomplètes : à renseigner")+' ; affichez l’original pour les confirmer.</p>'+
      '<p>Choisissez le compte de charge et confirmez le fournisseur, les dates, les comptes et les montants à partir de la pièce. Les montants issus de la lecture peuvent être estimés ; aucun taux ni régime TVA n’est validé ici.</p>'+
      (result.warnings?.length?'<ul>'+result.warnings.map(x=>'<li>'+esc(x)+'</li>').join("")+'</ul>':"")+'</div>';
    return {journal:"AC",date:result.date||"",reference:result.invoice_number||"",libelle:label?"Facture — "+label:"",
      lignes:lines,gedon_import:result.piece.id,piece:result.piece,note,memo:{nature:result.nature_lue,suggestion:result.imputation,tiers:tier}};
  }
  return {list,settings,editStorage,deposit,intake,panel,prepared,memorySpec,memoryFields,wireMemory};
}
