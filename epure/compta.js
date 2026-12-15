import {profilTvaFields,tvaProfileData,tvaCaption,wireProfilTva,syncProfilTva} from "./tva-saisie-ui.js";

import {GEDON} from "./gedon-coffre-ui.js";
import {acquisitionsBrouillard} from "./assets/acquisitions-compta.js";
import {piecesEcriture,renduPieces} from "./assets/compta-pieces.js";
import {outilLettrage} from "./lettrage-ui.js";
import {suivisCompta} from "./suivis-compta.js";
import {declarationsUI} from "./declarations-ui.js";

export function extensionsCompta(ui) {
  const {esc,euro,date,title,action,link,table,metrics,form,call,refresh,newId,show,notify,enabled,parcoursFormulaire}=ui;
  const gedon=GEDON(ui);
  const auxiliary=["grand-livre-auxiliaire","balance-auxiliaire"];
  const readings=["plan-comptable","grand-livre","balance-comptable",...auxiliary];
  const names={"plan-comptable":"Plan comptable","grand-livre":"Grand livre","balance-comptable":"Balance générale",
    "grand-livre-auxiliaire":"Grand livre auxiliaire","balance-auxiliaire":"Balance auxiliaire"};
  const route=path=>"compta/travail/"+path;
  const queries=new Map();
  const checked=new Set();
  let selected="";
  const cell=x=>`<td>${esc(x??"—")}</td>`;
  const money=n=>`<td class="money">${euro(n)}</td>`;
  const opts=(name,label,rows,value="",empty="")=>`<label class="gestion-field">${label}
    <select name="${name}" aria-label="${esc(label)}">${empty?`<option value="">${esc(empty)}</option>`:""}
    ${rows.map(([k,v])=>`<option value="${esc(k)}" ${String(k)===String(value)?"selected":""}>${esc(v)}</option>`).join("")}</select></label>`;
  const lienEcriture=(l,view)=>{
    if(!l.ecriture_id) return esc(l.reference||"—");
    return link(esc([l.numero,l.reference].filter(Boolean).join(" · ")||"Ouvrir l’écriture"),
      "#compta/journaux-piece-"+encodeURIComponent(JSON.stringify([l.dossier,l.ecriture_id,view,l.ligne_id||l.id||""])));
  };
  const input=(key,label,value="",type="text",attr="")=>`<label class="gestion-field">${label}<input type="${type}" name="${key}"
    value="${esc(value??"")}" ${attr}></label>`;
  const check=(name,label,checked=false)=>`<label class="check"><input type="checkbox" name="${name}" ${checked?"checked":""}>${label}</label>`;
  const lettrage=outilLettrage({esc,euro,date,title,action,link,table,form,notify,opts,input,cell,money,refresh,
    api:(path,body)=>call(route(path),body)});
  const suivis=suivisCompta({esc,euro,date,title,action,link,table,form,notify,opts,input,cell,money,refresh,
    api:(path,body)=>call(route(path),body)});
  const declarations=declarationsUI({esc,euro,date,title,action,link,table,form,notify,opts,input,cell,money,refresh,
    cotisations:suivis,api:(path,body)=>call(route(path),body),configuration:(path,body)=>call("dossier/"+path,body),
    ouvrirBalance:scope=>{
      queries.set("balance-comptable",scope);
      location.hash="compta/balance-comptable";
    }});
  async function load(view) {
    if(declarations.views.includes(view)) return {declarations:await declarations.load(view)};
    if(suivis.views.includes(view)) return {suivi:await suivis.load(view)};
    if(view==="lettrage") return {lettrage:await lettrage.load()};
    if(view==="saisie-compta") return {drafts:await call(route("espace"))};
    if(view==="a-nouveaux") return {ouverture:await call(route(view+"?"+new URLSearchParams(queries.get(view)||{})))};
    if(view==="etats-financiers") return {synthese:await call(route(view+"?"+new URLSearchParams(queries.get(view)||{})))};
    if(view==="revision-comptable"&&enabled(view)) return {revisionCompta:await call(route(view))};
    if(readings.includes(view)) return {reading:await call(route(view+"?"+new URLSearchParams(queries.get(view)||{})))};
    return {};
  }
  function draftsPanel(data,batch=false) {
      const current=data.drafts.ecritures.find(e=>e.id===selected);
      const pieces=piecesEcriture(current);
      const reader=renduPieces(esc,pieces);
      const entries=data.drafts.ecritures;
      if(batch) {
        const available=new Set(entries.map(e=>e.id));
        for(const id of checked) if(!available.has(id)) checked.delete(id);
      }
      const sequence=(data.drafts.controle_sequence||[]).map(s=>s.erreur
        ? `<p class="gestion-notes" role="status">${esc(s.erreur)}</p>`
        : s.retraits_migres ? `<p class="gestion-notes" role="status">Migration : retraits d’essai vérifiés (${esc(s.retraits_migres.join(", "))}). ${s.confirmation_requise===false?"Avertissement déjà confirmé.":"Validation possible après confirmation."} Les numéros ne seront pas réutilisés.</p>`
        : `<p class="caption" role="status">Bac à sable : ${esc(s.retires.join(", "))} retirés et conservés dans l’historique. Prochain numéro : ${esc(s.suivant)}.</p>`).join("");
      return `<div class="brouillard-panel">`+sequence+(batch&&entries.length?`<div class="row-actions brouillard-selection" role="group" aria-label="Actions sur la sélection">
        ${action("Sélectionner les lignes visibles","cp-selection")}
        ${action("Vider la sélection","cp-desactiver")}
        <button type="button" class="primary" data-action="cp-valider-lot" data-livre="${data.drafts.livre?"oui":"non"}"
          ${checked.size&&data.drafts.livre?"":"disabled"}>Valider la sélection…</button>
        <output data-compta-nombre aria-live="polite">${checked.size} sélectionnée(s)</output></div>`:"")+
        `<div class="work-columns brouillard-ecritures${reader?" cp-avec-piece":""}"><div class="brouillard-liste">${table([...(batch?["Sélection"]:[]),"Date","Journal","Libellé","Référence","Origine"],entries.map(e=>`<tr>
          ${batch?`<td><input type="checkbox" data-compta-selection value="${esc(e.id)}"
            aria-label="${esc("Sélectionner "+(e.reference||e.libelle))}" ${checked.has(e.id)?"checked":""}></td>`:""}
          ${cell(date(e.date))}${cell(e.journal)}<td>${action(esc(e.libelle),"cp-detail",e.id)}</td>${cell(e.reference)}
          ${cell(e.extourne?"Contrepassation":e.source?"Gestion Plus":e.banque?"Banque · CSV":e.import_csv?"Import CSV":"Saisie manuelle")}</tr>`),"Aucune écriture au brouillard.").replace('<div class="scroll">', '<div class="scroll" tabindex="0" role="region" aria-label="Liste des écritures au brouillard">')}</div>
          <aside class="card details gestion-card" ${current?"":"hidden"}>${current?`<div class="card-head"><h2>${esc(current.libelle)}</h2>
          ${action("Fermer","cp-detail")}</div><div class="${reader?"cp-detail-piece-grid":"stack"}"><div>${table(["Compte / auxiliaire","Libellé","Débit","Crédit"],current.lignes.map(l=>{
            const aux=l.auxiliaire||l.tiers;
            const label=data.drafts.tiers?.find(([code])=>code===aux)?.[1];
            return `<tr><td>${esc(l.compte)}${aux?`<br><small data-compta-auxiliaire title="${esc(label||aux)}" style="overflow-wrap:anywhere">${esc(aux)}</small>`:""}</td>${cell(l.libelle)}${money(l.debit)}${money(l.credit)}</tr>`;
          }),"Aucune ligne.")}
          ${metrics([["Total débit",euro(current.lignes.reduce((n,l)=>n+l.debit,0))],["Total crédit",euro(current.lignes.reduce((n,l)=>n+l.credit,0))]])}
          
          ${Object.values(current.fiches_immobilisations||{}).length?
            `<div class="row-actions">${link(Object.values(current.fiches_immobilisations).length+" fiche(s) d’immobilisation liée(s)","#compta/immobilisations")}</div>`:""}
          ${current.motif?`<p class="gestion-notes">${esc(current.motif)}</p>`:""}
          ${current.blocage_source?`<p class="gestion-notes">${esc(current.blocage_source)}</p>`:""}
          ${current.comptes_a_revoir?'<p class="caption">Des comptes modifiés dans Gestion ont remplacé les ajustements concernés.</p>':""}
          <div class="row-actions">${current.source?
            (!current.blocage_source?action("Modifier les comptes…","cp-comptes-source",current.source):"")+
            action("Mettre à jour depuis Gestion","cp-synchroniser",current.source)+
            link(current.journal==="BQ"?"Ouvrir le règlement dans Gestion":"Ouvrir la pièce de Gestion",
              "#gestion/"+(current.journal==="BQ"?"reglements-":"piece-")+encodeURIComponent(current.source)):
            current.extourne?"":action("Modifier","cp-ecriture",current.id)}
          ${data.drafts.livre?(current.blocage_source?"":action("Valider définitivement…","cp-valider",current.id,"primary")):link("Configurer le plan comptable","#compta/plan-comptable")}
          ${action("Joindre un justificatif…","cp-gedon-joindre",current.id)}${action("Retirer…","cp-retirer",current.id)}</div></div>${reader}</div>`:""}</aside></div></div>`;
  }
  function renderEtats(r) {
    const book=r.books.find(b=>b.id===r.selection.dossier);
    if(!book) return title("États de synthèse","Aucun dossier comptable disponible.")+
      '<p class="empty">Initialisez d’abord le plan comptable pour consulter les états.</p>';
    const exercise=book.exercices.find(e=>e.nom===r.selection.exercice);
    const selection=opts("dossier","Dossier comptable",r.books.map(b=>[b.id,b.nom]),book.id)+
      opts("exercice","Exercice",book.exercices.map(e=>[e.nom,e.nom]),r.selection.exercice)+
      input("au","Arrêté au",r.selection.au||"","date",exercise?`min="${esc(exercise.debut)}" max="${esc(exercise.fin)}"`:"")+
      action("Appliquer","cp-filtrer");
    const rows=(items,total,name)=>table(["Compte","Intitulé","Montant"],[
      ...items.map(l=>`<tr>${cell(l.compte)}${cell(l.libelle)}${money(l.montant)}</tr>`),
      `<tr class="compta-print-total"><td></td><td><strong>${esc(name)}</strong></td>${money(total)}</tr>`
    ],"");
    const header=`<p class="compta-print-meta">${esc(book.nom)} · Exercice ${esc(r.selection.exercice||"—")} ·
      du ${esc(date(exercise?.debut))} au ${esc(date(r.selection.au))} · EUR</p>`;
    const disclaimer='<p class="caption">État interne établi sur les écritures validées. Ni comptes annuels ni liasse fiscale.</p>';
    const part=(kind,heading,body)=>`<section class="card gestion-card compta-etat" data-compta-etat="${kind}">
      <div class="card-head"><h2>${heading}</h2>${action("Imprimer "+heading.toLowerCase(),"cp-imprimer-etat",kind)}</div>
      ${header}${disclaimer}${body}</section>`;
    const unknown=r.non_classes.length?'<p class="plan-warning">Comptes non classés : vérifiez le plan avant d’utiliser cet état.</p>'+
      rows(r.non_classes,r.non_classes.reduce((n,row)=>n+row.montant,0),"Total non classé"):"";
    const bilan=part("bilan","Bilan",`<div class="task-summary">
      <div><strong>${euro(r.total_actif)}</strong><span>Actif</span></div>
      <div><strong>${euro(r.total_passif)}</strong><span>Passif</span></div>
      <div><strong>${euro(r.ecart)}</strong><span>Écart à examiner</span></div></div>
      <h3>Actif</h3>${rows(r.actif,r.total_actif,"Total actif")}
      <h3>Passif</h3>${rows(r.passif,r.total_passif,"Total passif")}${unknown}`);
    const resultat=part("resultat","Compte de résultat",`<p><strong>Résultat non encore soldé : ${euro(r.resultat)}</strong></p>
      <h3>Charges</h3>${rows(r.charges,r.total_charges,"Total charges")}
      <h3>Produits</h3>${rows(r.produits,r.total_produits,"Total produits")}`);
    const balance=part("balance","Balance",table(["Compte","Intitulé","Débit","Crédit","Solde"],r.balance.map(l=>
      `<tr>${cell(l.compte)}${cell(l.libelle)}${money(l.debit)}${money(l.credit)}${money(l.solde)}</tr>`),"Aucune écriture validée."));
    const accès=link("Grand livre général","#compta/grand-livre")+link("Balance générale","#compta/balance-comptable")+
      link("Grand livre auxiliaire","#compta/grand-livre-auxiliaire")+link("Balance auxiliaire","#compta/balance-auxiliaire");
    return title("États de synthèse","Consulter, imprimer ou enregistrer un PDF depuis le dialogue d’impression.",accès)+
      `<div class="stack"><div class="card gestion-list-filters" data-compta-filtre>${selection}</div>
      ${bilan}${resultat}${balance}</div>`;
  }
  function renderRevision(r) {
    if(!r) return title("Révision comptable","Activez cette rubrique dans « Personnaliser Compta ».",
      link("Personnaliser Compta","#compta/rubriques"));
    const count=r.cycles.filter(c=>c.etat==="verifie").length;
    return title("Révision comptable","Dossier de travail · "+date(r.debut)+" → "+date(r.fin),
      action("Modifier les contrôles…","cp-revision-modifier","","primary"))+
      `<div class="stack"><div class="task-summary">
        <div><strong>${count} / ${r.cycles.length}</strong><span>Cycles vérifiés</span></div>
        <div><strong>Ébauche</strong><span>Aucune écriture ni clôture depuis cet écran</span></div></div>
      ${table(["Cycle","État","Note"],r.cycles.map(c=>`<tr>${cell(c.libelle)}${cell(r.etats[c.etat])}
        <td class="revision-note">${esc(c.note||"—")}</td></tr>`),"Aucun cycle.")}</div>`;
  }
  function controlesBrouillard(work) {
    const lot=work.import_gestion, aControler=lot.a_controler;
    const gain=lot.pretes.length, ignoring=work.ecritures.filter(e=>e.blocage_source).length;
    const values=new Map();
    for(const entry of work.ecritures) {
      if(entry.blocage_source) continue;
      for(const row of entry.lignes) {
        const n=values.get(row.compte)||{debit:0,credit:0};
        n.debit+=row.debit; n.credit+=row.credit;
        values.set(row.compte,n);
      }
    }
    const balance=table(["Compte","Débit","Crédit","Solde débiteur","Solde créditeur"],
      [...values].sort(([a],[b])=>a.localeCompare(b)).map(([compte,n])=>
        `<tr>${cell(compte)}${[n.debit,n.credit,Math.max(0,n.debit-n.credit),Math.max(0,n.credit-n.debit)].map(money).join("")}</tr>`),
      "Aucune ligne de brouillard à totaliser.");
    const pending=table(["Date","Journal","Source","Motif"],aControler.map(e=>
      `<tr>${cell(date(e.date))}${cell(e.journal)}<td>
      ${link(esc(e.reference),"#gestion/"+(e.journal==="BQ"?"reglements-":"piece-")+encodeURIComponent(e.source))}</td>
      <td>${esc(e.raison)}${e.corrigeable?" "+action("Choisir les comptes…","cp-comptes-source",e.source):""}</td></tr>`),
      "Aucune source de Gestion bloquée sur cet exercice.");
    return `<div class="brouillard-espace">
      <p class="caption" role="status">${gain?`${gain} écriture(s) de Gestion à importer.`:"Aucune nouvelle écriture de Gestion à importer."}
      ${aControler.length?`${aControler.length} source(s) à contrôler.`:""} ${work.livre?"":"Plan comptable non configuré : la validation restera indisponible."}
      L’import ne valide aucune écriture.</p>
      ${draftsPanel({drafts:work},true)}
      <details class="card gestion-card" data-brouillard-controles data-brouillard-import>
        <summary>Sources de Gestion à contrôler (${aControler.length})</summary>${pending}</details>
      <details class="card gestion-card" data-brouillard-controles data-brouillard-balance>
        <summary>Balance des écritures au brouillard</summary>
        <p class="caption">Hors écritures validées et sources non importées.${ignoring?` ${ignoring} source(s) en erreur écartée(s) du calcul.`:""}</p>${balance}</details>
    </div>`;
  }
  function renderOuverture(r) {
    if(!r.disponible) return title("Clôture et à-nouveaux","Balance d’ouverture et documents par exercice")+
      '<p class="empty">Initialisez le plan comptable pour utiliser cet écran.</p>'+
      link("Ouvrir le plan comptable","#compta/plan-comptable");
    const e=r.exo,d=r.brouillon;
    const total=(rows,k)=>rows.reduce((n,l)=>n+l[k],0);
    const sources=r.sources||[];
    const status=r.automatique?"Reprise automatique de clôture · écriture(s) validée(s)":
      r.balance.length?"Balance déjà enregistrée · écriture(s) validée(s)":
      d?"Saisie manuelle en attente au brouillard":"Aucune balance d’ouverture enregistrée";
    const sourceList=sources.length?'<div class="row-actions">'+sources.map(x=>link(esc(x.numero+" · "+x.journal+" · "+date(x.date)),
      "#compta/journaux-piece-"+encodeURIComponent(JSON.stringify([r.dossier,x.id,"a-nouveaux",""])))) .join("")+'</div>':"";
    const rows=r.balance.length?r.balance:(d?.lignes||[]).map(l=>({...l,libelle:l.libelle,tiers:l.tiers||""}));
    return title("Clôture et à-nouveaux","Balance d’ouverture et documents par exercice")+
      '<section class="card gestion-card stack">'+
      '<div data-an-filtres>'+opts("exercice","Exercice",r.exercices.map(x=>[x.nom,x.nom+" · "+date(x.debut)+" au "+date(x.fin)]),e.nom)+'</div>'+
      '<h2>Balance d’ouverture · '+esc(date(e.debut))+'</h2><p role="status">'+esc(status)+'</p>'+
      (r.raison?'<p class="caption">'+esc(r.raison)+'</p>':"")+sourceList+
      (rows.length?metrics([["Total débit",euro(total(rows,"debit"))],["Total crédit",euro(total(rows,"credit"))],
          ["Écart",euro(total(rows,"debit")-total(rows,"credit"))]])+
        table(["Compte","Intitulé","Auxiliaire","Débit","Crédit"],rows.map(l=>"<tr>"+
          cell(l.compte)+cell(l.libelle)+cell([l.tiers,l.libelle_tiers].filter(Boolean).join(" · ")||"—")+money(l.debit)+money(l.credit)+"</tr>"),"Aucune ligne."):"")+
      '<div class="row-actions">'+(r.saisissable?(d?
        action("Modifier la balance au brouillard","cp-an-saisir",d.id)+action("Valider définitivement…","cp-valider",d.id)+
        action("Joindre un justificatif à la balance","cp-an-joindre",d.id):
        action("Saisir la balance d’ouverture","cp-an-saisir","","primary")):"")+'</div></section>'+
      '<section class="card gestion-card stack"><div class="card-head"><h2>Documents de clôture · '+esc(e.nom)+'</h2>'+
      action("Ajouter un document de clôture","cp-cloture-document")+'</div>'+
      '<p class="caption">Les originaux sont classés dans GED&ON pour cet exercice. Déposer un document ne clôture pas l’exercice.</p>'+
      (r.documents.length?'<ul>'+r.documents.map(p=>"<li>"+link(esc(p.titre),"#gedon/document-"+p.id)+"</li>").join("")+'</ul>':
       '<p>Aucun document classé pour cet exercice.</p>')+'</section>';
  }
  function render(view,data) {
    if(declarations.views.includes(view)) return declarations.render(view,data.declarations);
    if(suivis.views.includes(view)) return suivis.render(view,data.suivi);
    if(view==="lettrage") return lettrage.render(data.lettrage);
    if(view==="etats-financiers"&&data.synthese) return renderEtats(data.synthese);
    if(view==="revision-comptable") return renderRevision(data.revisionCompta);
    if(view==="a-nouveaux") return renderOuverture(data.ouverture);
    if(view==="saisie-compta"&&data.drafts) {
      const count=data.drafts.import_gestion.pretes.length;
      return title("Brouillard","Écritures à vérifier avant validation · "+date(data.drafts.debut)+" → "+date(data.drafts.fin),
        action("Actualiser","cp-actualiser")+
        `<button type="button" class="button" data-action="cp-importer-gestion" ${count?"":"disabled"}>Importer les écritures de Gestion${count?` (${count})`:""}</button>`+
        action("Importer un document","cp-gedon-facture")+action("Nouvelle écriture","cp-ecriture","","primary"))+
        controlesBrouillard(data.drafts)+`<div class="row-actions">
        ${action("Importer un CSV d’écritures…","cp-importer-csv")}
        ${link("Rapprochement bancaire","#compta/banque")}${link("Exporter le brouillard en CSV","api/compta/travail/export.csv")}</div>`;
    }
    const r=data.reading;
    if(!r) return null;
    const book=r.books.find(b=>b.id===r.selection.dossier);
    const filters=r.books.length?`<div class="card gestion-list-filters" data-compta-filtre>
      ${opts("dossier","Dossier comptable",r.books.map(b=>[b.id,b.nom]),book?.id)}
      ${view==="plan-comptable"?"":opts("exercice","Exercice",book?.exercices.map(e=>[e.nom,e.nom])||[],r.selection.exercice)+
      input("du","Du",r.selection.du,"date")+input("au","Au",r.selection.au,"date")+
      input("compte","Compte général exact",r.selection.compte)+
      (auxiliary.includes(view)?input("tiers","Code auxiliaire exact",r.selection.tiers,"text",
        'list="codes-etats-auxiliaires"')+`<datalist id="codes-etats-auxiliaires">${(r.tiers_auxiliaires||[]).map(t=>
          `<option value="${esc(t.compte)}">${esc(t.libelle)}</option>`).join("")}
          <option value="__sans_auxiliaire__">Sans auxiliaire</option></datalist>`:"")}
      ${view==="plan-comptable"?"":action("Appliquer","cp-filtrer")}</div>`:"";
    let rows;
    if(view==="plan-comptable") rows=table(["Compte","Intitulé","Classe","TVA par défaut","Collectif","Lettrable","Analytique","État"],r.rows.map(c=>`<tr>
      <td>${action(esc(c.compte),"cp-compte",c.compte)}</td>${cell(c.libelle)}${cell(c.classe)}${cell(/^[67]/.test(c.compte)?tvaCaption(c.profil_tva):"—")}${cell(c.collectif?"Oui":"—")}
      ${cell(c.lettrable?"Oui":"—")}${cell(c.analytique?"Oui":"—")}${cell(c.actif?"Actif":"Inactif")}</tr>`),
      "Aucun compte disponible dans le dossier comptable.");
    else if(view==="grand-livre") rows=table(["Compte","Auxiliaire enregistré","Date","Journal","N° / Référence","Libellé","Débit","Crédit","Solde"],r.rows.map(l=>`<tr>
      ${cell(l.compte)}${cell([l.compte_auxiliaire,l.libelle_tiers].filter(Boolean).join(" · ")||"—")}
      ${cell(date(l.date))}${cell(l.journal)}<td>${lienEcriture(l,view)}</td>${cell(l.libelle)}${money(l.debit)}${money(l.credit)}${money(l.solde)}</tr>`),
      "Aucun mouvement validé pour cet exercice et cette période.");
    else if(view==="grand-livre-auxiliaire") rows=table(
      ["Compte","Auxiliaire","Tiers","Date","Journal","N° / Référence","Libellé","Débit","Crédit","Solde"],
      r.rows.map(l=>`<tr>${cell(l.compte)}${cell(l.compte_auxiliaire||"Sans auxiliaire")}${cell(l.libelle_tiers)}
        ${cell(date(l.date))}${cell(l.journal)}<td>${lienEcriture(l,view)}</td>
        ${cell(l.nature==="ouverture"?"Solde d’ouverture":l.libelle)}${money(l.debit)}${money(l.credit)}${money(l.solde)}</tr>`),
      "Aucun mouvement auxiliaire pour cette période.");
    else if(view==="balance-auxiliaire") rows=table(
      ["Compte","Auxiliaire","Tiers","Solde au début","Débit","Crédit","Solde final"],
      r.rows.map(l=>`<tr>${cell(l.compte)}<td>${action(esc(l.compte_auxiliaire||"Sans auxiliaire"),"cp-grand-livre-tiers",
          JSON.stringify([l.compte,l.tiers||"__sans_auxiliaire__"]))}</td>${cell(l.libelle_tiers)}
        ${money(l.initial)}${money(l.debit)}${money(l.credit)}${money(l.solde)}</tr>`),
      "Aucun solde ou mouvement auxiliaire pour cette période.");
    else rows=table(["Compte","Intitulé","Solde au début","Débit","Crédit","Solde final"],r.rows.map(l=>`<tr>
      ${cell(l.compte)}${cell(l.libelle)}${money(l.initial)}${money(l.debit)}${money(l.credit)}${money(l.solde)}</tr>`),
      "Aucun solde ou mouvement validé pour cet exercice et cette période.");
    const plan=view==="plan-comptable";
    if(plan&&book) rows=`<div class="stack"><div>${rows}</div><section class="card gestion-card">
      <div class="card-head"><h2>Comptes auxiliaires</h2>${action("Ajouter un auxiliaire","cp-auxiliaire")}</div>
      ${table(["Auxiliaire","Intitulé","Type","Compte général","État"],r.auxiliaires.map(c=>`<tr>
        <td>${action(esc(c.compte),"cp-auxiliaire",c.id)}</td>${cell(c.libelle)}${cell(c.type==="client"?"Client":"Fournisseur")}
        ${cell(c.general)}${cell(c.actif?"Actif":"Inactif")}</tr>`),"Aucun compte auxiliaire dans ce dossier.")}</section></div>`;
    const tools=plan?
      (r.peut_initialiser?action("Créer la comptabilité du dossier…","cp-initialiser-plan","",book?"":"primary"):"")+
      (book?action("Choisir un modèle…","cp-modele")+action("Ajouter un compte","cp-compte","","primary"):""):"";
    return title(names[view],plan?(book?.plan_version||"Comptes et paramètres du dossier comptable"):
      "Écritures validées du dossier et de l’exercice choisis",tools+
      (["grand-livre","grand-livre-auxiliaire"].includes(view)?link("Brouillard · Modifier les écritures non validées","#compta/saisie-compta"):"")+
      (auxiliary.includes(view)?link(view==="balance-auxiliaire"?"Grand livre auxiliaire":"Balance auxiliaire",
        "#compta/"+(view==="balance-auxiliaire"?"grand-livre-auxiliaire":"balance-auxiliaire")):
        action("Ajouter une copie Compta…","cp-importer")))+filters+rows;
  }
  function draftForm(data,key,proposal=null) {
    const d=data.drafts, old=d.ecritures.find(e=>e.id===key)||proposal||{};
    const ouverture=old.journal==="AN"&&!old.extourne;
    const tvaPossible=!ouverture&&!proposal&&!old.import_csv&&!old.source&&!old.banque_ligne&&!old.gedon_import&&!old.reception_gedon;
    const saisieTva=old.tva_saisie;
    let propositionTva=null;
    const oldProfil=i=>{
      const p=saisieTva?.derogations?.[i];
      return p&&{mode:p.tva_mode,taux:Math.round(Number(String(p.tva_taux).replace(",","."))*100),compte:p.tva_compte};
    };
    const iso=new Date().toLocaleDateString("sv-SE");
    const day=iso>=d.debut&&iso<=d.fin?iso:d.debut;
    const searchKey=value=>String(value??"").normalize("NFD").replace(/\p{Diacritic}/gu,"").toLowerCase();
    const catalogue=d.comptes.map(([code,label],index)=>({
      code:String(code),label:String(label??""),index,key:searchKey(code+" "+label)
    }));
    const byCode=new Map(catalogue.map(c=>[c.code.toUpperCase(),c]));
    const planAPI=route("reperes-comptes");
    let plan=null;
    const validCode=code=>/^[1-9][0-9]{2}[0-9A-Z]{0,12}$/.test(code);
    const allCodes=new Map();
    const updatePlan=refs=>{
      plan=refs;
      allCodes.clear();
      for(const c of refs.comptes||[]) {
        const code=String(c.compte).toUpperCase();
        allCodes.set(code,c);
        if(c.actif) {
          const prior=byCode.get(code);
          if(prior) Object.assign(prior,{label:c.libelle,key:searchKey(code+" "+c.libelle)});
          else {
            const item={code,label:c.libelle,index:catalogue.length,key:searchKey(code+" "+c.libelle)};
            catalogue.push(item);byCode.set(code,item);
          }
        }
      }
      for(const entry of lines.children) {
        accountLabel(entry);
        const creation=entry.querySelector(".cp-compte-creation:not([hidden])");
        if(creation)syncProfilTva(creation,creation.dataset.code,refs.comptes||[]);
      }
      rafraichirTva();
    };
    const acquisitions=acquisitionsBrouillard({esc,euro,newId,old});
    const openingLabel=(old.lignes?.[0]?.libelle||"").trim();
    let rowNumber=0;
    const row=(l={},position=1)=>{
      const id="compta-compte-"+(++rowNumber);
      const automatic=position>0&&(typeof l.libelle_auto==="boolean"
        ?l.libelle_auto:(!l.libelle?.trim()||l.libelle.trim()===openingLabel));
      return `<div class="compta-line" data-libelle-auto="${automatic}" data-immob-line="${esc(l.immobilisation_ligne||newId())}">
      <div class="cp-compte-field">
        ${input("compte","Compte",l.compte,"text",`required autocomplete="off" pattern="[1-9][0-9A-Z]{1,14}" aria-describedby="${id}-intitule"`)}
        <small id="${id}-intitule" class="cp-compte-intitule" aria-live="polite"></small>
        <button type="button" class="cp-compte-bouton" aria-expanded="false" aria-controls="${id}">Choisir un compte…</button>
        <button type="button" class="cp-compte-nouveau" aria-expanded="false" aria-controls="${id}-creation" hidden></button>
      </div>
      ${input("libelle","Libellé de la ligne",l.libelle,"text",'maxlength="180"')}${opts("tiers","Tiers auxiliaire",d.tiers,l.tiers,"Aucun")}
      ${input("debit","Débit (€)",l.debit?l.debit/100:"","number",'min="0" step="0.01"')}
      ${input("credit","Crédit (€)",l.credit?l.credit/100:"","number",'min="0" step="0.01"')}<button type="button" class="cp-remove-line">Retirer</button>
      ${tvaPossible?`<details class="cp-compte-panel" data-tva-derogation hidden><summary>Dérogation TVA pour cette pièce seulement</summary>
      ${profilTvaFields(oldProfil(position))}</details>`:""}
      <div class="cp-compte-panel" data-immob-panel hidden><div class="row-actions">
        <button type="button" data-immob-config>Renseigner l’immobilisation…</button>
        <small data-immob-statut role="status"></small></div></div>
      <section id="${id}-creation" class="cp-compte-panel cp-compte-creation" aria-label="Créer un compte dans le plan" hidden>
        <p class="caption cp-compte-code"></p>
        <label class="gestion-field">Intitulé du nouveau compte<input type="text" class="cp-compte-libelle" maxlength="180" autocomplete="off"></label>
        ${profilTvaFields()}
        <div class="row-actions"><button type="button" class="cp-compte-confirmer">Créer le compte</button>
        <button type="button" class="cp-compte-annuler">Annuler</button></div>
        <p role="status" class="cp-compte-statut"></p>
      </section>
      <section id="${id}" class="cp-compte-panel cp-compte-selection" aria-label="Plan comptable" hidden>
        <label class="gestion-field">Rechercher un compte (code ou intitulé)
          <input type="search" class="cp-compte-recherche" autocomplete="off" aria-controls="${id}-resultats">
        </label>
        <p class="caption cp-compte-aide" aria-live="polite"></p>
        <ul class="cp-compte-resultats" id="${id}-resultats" aria-label="Comptes correspondants"></ul>
      </section>
      </div>`;
    };
    const uid=old.id||newId();
    const memory=gedon.memorySpec(old,proposal);
    const viewer=renduPieces(esc,piecesEcriture(proposal?.piece?{pieces_gedon:[proposal.piece]}:old));
    form(ouverture?"Saisir la balance d’ouverture":old.id?"Modifier l’écriture":proposal?.reception?"Écriture avec pièce reçue":proposal?.justificatif?"Nouvelle écriture avec justificatif":proposal?"Vérifier la facture lue":"Nouvelle écriture",`<div class="${viewer?"cp-form-piece":"stack"}"><div>${proposal?.note||""}<div class="gestion-fields">
      ${ouverture||old.import_csv?
        `<p><strong>Journal</strong> · ${esc(old.journal||"AN")}</p><input type="hidden" name="journal" value="${esc(old.journal||"AN")}">`:
        opts("journal","Journal",d.journaux,old.journal||"OD")}
      ${input("date","Date",(proposal ? old.date||"" : old.date||day),"date",`required min="${esc(d.debut)}" max="${esc(d.fin)}" ${ouverture||old.import_csv?"readonly":""}`)}
      ${input("libelle_ecriture","Libellé",old.libelle,"text","required")}${input("reference","Référence",old.reference,"text",old.import_csv?"readonly":"")}</div>
      <p class="caption">Le libellé de la première ligne se répète sur les autres lignes, sauf si vous le personnalisez.</p>
      <div id="compta-saisie">${(saisieTva?.lignes_base||old.lignes||[{},{}]).map(row).join("")}</div>${gedon.memoryFields(memory)}<div class="row-actions">
      <button type="button" id="compta-add-line">Ajouter une ligne</button><output id="compta-totaux" aria-live="polite"></output></div>
      ${tvaPossible?`<section class="card gestion-card" id="cp-tva-zone" hidden><h3>TVA de cette pièce</h3>
      <p class="caption">Facture française ordinaire. Saisis les lignes HT (coût TTC si la TVA n’est pas déductible), puis le compte 401 ou 411 ; laisse son montant vide pour calculer le TTC. Les cas particuliers se saisissent à part.</p>
      ${saisieTva?'<p class="caption">La ventilation précédente est conservée au brouillard tant que cette modification n’est pas enregistrée. Recalcule-la avant d’enregistrer.</p>':""}
      <button type="button" id="cp-tva-calculer">Proposer la TVA et le TTC</button>
      <div id="cp-tva-apercu" aria-live="polite"></div></section>`:""}</div>${viewer}</div>`,async fields=>{
        syncLabels();
        const lignes=lireLignes();
        if (d.livre) {
          await pendingAccountWrite;
          const state=await call(planAPI);updatePlan(state);
          for(const [index,l] of lignes.entries()) {
            const code=String(l.compte||"").trim().toUpperCase(), account=allCodes.get(code);
            if(!account?.actif) {
              const entry=lines.children[index];
              entry.querySelector(account?".cp-compte-field input[name=compte]":".cp-compte-nouveau")?.focus();
              if(account) throw Error("Le compte "+code+" est inactif. Choisissez un autre compte.");
              throw Error("Le compte "+code+" n’existe pas. Créez-le depuis sa ligne avant d’enregistrer le brouillard.");
            }
            l.compte=code;
          }
        }
        const context=ouverture?[]:await acquisitions.collect(lignes,fields);
        const result=await call(route("enregistrer"),{id:uid,revision:d.revision,journal:fields.journal,date:fields.date,acquisitions:context,
          libelle:fields.libelle_ecriture,reference:fields.reference,lignes,
          ...(propositionTva?{tva_derogations:lireDerogations(),tva_confirmee:{empreinte:propositionTva.empreinte,
            revision_livre:propositionTva.revision_livre,confirme:fields.tva_verifie==="on"}}:{}),
          ...(proposal?.gedon_import?{gedon_import:proposal.gedon_import}:{}),
          ...(proposal?.justificatif?{gedon_justificatif:proposal.justificatif}:{}),
          ...(proposal?.reception?{reception_gedon:proposal.reception}:{}),
          ...(memory?{gedon_nature:fields.gedon_nature,gedon_memoriser:fields.gedon_memoriser==="on"}:{})});
        selected=uid;
        if(location.hash==="#compta/journaux") {
          location.hash="compta/saisie-compta";
          notify(result.message);
        } else await refresh(result.message);
      },"Enregistrer au brouillard");
    const lines=document.querySelector("#compta-saisie"), out=document.querySelector("#compta-totaux");
    const saisie=document.querySelector("#action-form");
    const zoneTVA=document.querySelector("#cp-tva-zone"), apercuTVA=document.querySelector("#cp-tva-apercu");
    const journalTva=()=>saisie.querySelector('[name="journal"]')?.value;
    const lireLignes=()=>[...lines.children].map((el,index)=>({
      ...Object.fromEntries(["compte","libelle","tiers","debit","credit"].map(n=>[n,el.querySelector(`[name="${n}"]`).value])),
      libelle_auto:index>0&&el.dataset.libelleAuto==="true",immobilisation_ligne:el.dataset.immobLine
    }));
    const lireDerogations=()=>Object.fromEntries([...lines.children].flatMap((el,i)=>{
      const box=el.querySelector("[data-tva-derogation]:not([hidden])");
      if(!box)return [];
      const f=Object.fromEntries([...box.querySelectorAll("[name]")].map(x=>[x.name,x.value]));
      return f.tva_mode?[[String(i),tvaProfileData(f)]]:[];
    }));
    const rafraichirTva=()=>{
      if(!zoneTVA)return;
      const journal=journalTva(), prefix=journal==="AC"?"6":"7";
      zoneTVA.hidden=!["AC","VE"].includes(journal);
      for(const row of lines.children) {
        const box=row.querySelector("[data-tva-derogation]");
        if(!box)continue;
        const code=row.querySelector('[name="compte"]').value.trim();
        box.hidden=zoneTVA.hidden||!code.startsWith(prefix);
        syncProfilTva(box,box.hidden?"":code,plan?.comptes||[]);
      }
    };
    if(zoneTVA) {
      const invalider=e=>{
        if(e.target.name==="tva_verifie")return;
        if(propositionTva)apercuTVA.textContent="Lignes modifiées. Recalcule la TVA avant d’enregistrer.";
        propositionTva=null;rafraichirTva();
      };
      saisie.addEventListener("input",invalider);
      // Le formulaire est réutilisé : les gestionnaires sont propres à ce dialogue.
      document.querySelector("#formulaire").addEventListener("close",()=>saisie.removeEventListener("input",invalider),{once:true});
      const btn=zoneTVA.querySelector("button");
      btn.onclick=async()=>{
        propositionTva=null;apercuTVA.textContent="Calcul…";btn.disabled=true;
        try {
          syncLabels();
          const fields=Object.fromEntries(new FormData(saisie));
          propositionTva=await call(route("proposer-tva-saisie"),{id:uid,journal:fields.journal,date:fields.date,
            libelle:fields.libelle_ecriture,reference:fields.reference,lignes:lireLignes(),tva_derogations:lireDerogations()});
          apercuTVA.innerHTML=table(["Compte HT","Traitement","Taux","Compte TVA","Montant TVA","Origine"],propositionTva.ventilation.map(v=>
            "<tr>"+cell(v.compte)+cell(tvaCaption({mode:v.mode,taux:v.taux}))+cell(v.taux?(v.taux/100).toLocaleString("fr-FR")+" %":"—")+
            cell(v.compte_tva||"—")+money(v.montant)+cell(v.origine)+"</tr>"),"Aucune ligne")+
            `<p><strong>Total TTC de la pièce : ${euro(propositionTva.ttc)}</strong></p><label class="check">
              <input type="checkbox" name="tva_verifie" required>Je confirme le régime et le total de la pièce. Pour un achat, je vérifie le justificatif et le droit à déduction.</label>`;
        } catch(e) {apercuTVA.textContent=e.message;} finally {btn.disabled=false;}
      };
      rafraichirTva();
    }
    let pendingAccountWrite=Promise.resolve();
    gedon.wireMemory(memory,lines,proposal);
    if(!ouverture) acquisitions.observer(lines,()=>Object.fromEntries(new FormData(document.querySelector("#action-form"))));
    const syncLabels=()=>{
      const main=lines.firstElementChild?.querySelector('[name="libelle"]')?.value||"";
      for(const entry of [...lines.children].slice(1)) {
        const label=entry.querySelector('[name="libelle"]');
        if(entry.dataset.libelleAuto==="true") label.value=main;
      }
    };
    const accountField=entry=>entry.querySelector('[name="compte"]');
    const accountCode=entry=>accountField(entry).value.trim().toUpperCase();
    const hideCreation=entry=>{
      const panel=entry.querySelector(".cp-compte-creation");
      panel.hidden=true;
      entry.querySelector(".cp-compte-nouveau").setAttribute("aria-expanded","false");
    };
    const accountLabel=entry=>{
      const code=accountCode(entry);
      const known=allCodes.get(code);
      const match=plan?known:byCode.get(code);
      const target=entry.querySelector(".cp-compte-intitule");
      const create=entry.querySelector(".cp-compte-nouveau");
      const panel=entry.querySelector(".cp-compte-creation");
      if(!panel.hidden&&panel.dataset.code!==code)hideCreation(entry);
      const unknown=!!plan?.dossier && validCode(code) && !known;
      target.textContent=known&&!known.actif?known.libelle+" (compte inactif)":match?.libelle||match?.label||
        (unknown?"Compte absent de ton plan comptable.":!d.livre&&validCode(code)?"Initialisez le plan comptable avant de créer un compte.":"");
      if(create.textContent!=="Créer le compte "+code)create.textContent="Créer le compte "+code;
      create.hidden=!unknown;
    };
    const closePickers=()=>{
      for(const panel of lines.querySelectorAll(".cp-compte-selection:not([hidden])")) {
        panel.hidden=true;
        panel.parentElement.querySelector(".cp-compte-bouton").setAttribute("aria-expanded","false");
      }
    };
    const openCreation=entry=>{
      const code=accountCode(entry);
      if(!validCode(code)||!plan?.dossier||allCodes.has(code))return;
      closePickers();
      for(const other of lines.children)if(other!==entry)hideCreation(other);
      const panel=entry.querySelector(".cp-compte-creation");
      if(panel.dataset.code!==code) {
        panel.querySelector(".cp-compte-libelle").value="";
        for(const x of panel.querySelectorAll("[data-tva-profil] [name]"))x.value="";
      }
      panel.dataset.code=code;
      panel.querySelector(".cp-compte-code").textContent="Nouveau compte "+code+" dans le plan du dossier";
      panel.querySelector(".cp-compte-statut").textContent="";
      syncProfilTva(panel,code,plan?.comptes||[]);
      panel.hidden=false;
      entry.querySelector(".cp-compte-nouveau").setAttribute("aria-expanded","true");
      panel.querySelector(".cp-compte-libelle").focus();
    };
    const saveAccount=entry=>{
      const panel=entry.querySelector(".cp-compte-creation");
      const status=panel.querySelector(".cp-compte-statut");
      const btn=panel.querySelector(".cp-compte-confirmer");
      const input=panel.querySelector(".cp-compte-libelle");
      const code=panel.dataset.code, label=input.value.trim();
      if(btn.disabled||panel.hidden||code!==accountCode(entry))return;
      if(!label) {status.textContent="Renseigne l’intitulé du compte.";input.focus();return;}
      btn.disabled=true;
      pendingAccountWrite=(async()=>{
        try {
          const latest=await call(planAPI);updatePlan(latest);
          if(!latest.dossier)throw Error("Le plan comptable doit d’abord être initialisé.");
          const existing=allCodes.get(code);
          if(existing&&!existing.actif)throw Error("Ce compte existe déjà, mais il est inactif dans le plan.");
          if(!existing) {
            const vat=Object.fromEntries([...panel.querySelectorAll("[data-tva-profil] [name]")].map(x=>[x.name,x.value]));
            await call(route("enregistrer-compte"),{...tvaProfileData(vat),compte:code,libelle:label,dossier:latest.dossier,
              revision:latest.revision,actif:true,
              collectif:/^(401|411)/.test(code),lettrable:/^(401|411)/.test(code),analytique:false});
            updatePlan(await call(planAPI));
          }
          hideCreation(entry);
          if(accountCode(entry)===code){input.value="";accountLabel(entry);accountField(entry).focus();}
          notify(existing?"Compte "+code+" déjà disponible.":"Compte "+code+" créé. L’écriture reste à enregistrer.");
        } catch(e) {status.textContent=e.message;input.focus();}
        finally{btn.disabled=false;}
      })();
    };
    const showResults=panel=>{
      const words=searchKey(panel.querySelector(".cp-compte-recherche").value).trim().split(/\s+/).filter(Boolean);
      const found=catalogue.filter(c=>(!plan||allCodes.get(c.code)?.actif)&&words.every(word=>c.key.includes(word)));
      panel.querySelector(".cp-compte-aide").textContent=found.length>60
        ? `${found.length} comptes correspondent. Affinez votre recherche pour afficher les autres.`
        : found.length ? `${found.length} compte(s)` : catalogue.length ? "Aucun compte correspondant." : "Aucun compte disponible dans le plan comptable.";
      panel.querySelector(".cp-compte-resultats").innerHTML=found.slice(0,60).map(c=>
        `<li><button type="button" data-cp-choix="${c.index}"><strong>${esc(c.code)}</strong><span>${esc(c.label)}</span></button></li>`).join("");
    };
    const total=()=>{
      const sum=name=>[...lines.querySelectorAll(`input[name="${name}"]`)].reduce((n,f)=>n+Math.round(Number(f.value||0)*100),0);
      out.textContent="Débit "+euro(sum("debit"))+" · Crédit "+euro(sum("credit"));
    };
    document.querySelector("#compta-add-line").onclick=()=>{
      if(lines.children.length>=100) return;
      closePickers();
      lines.insertAdjacentHTML("beforeend",row());
      syncLabels();
      lines.lastElementChild.querySelector('[name="compte"]').focus();
    };
    lines.oninput=e=>{
      const entry=e.target.closest(".compta-line");
      const creation=e.target.closest(".cp-compte-creation");
      if(creation)syncProfilTva(creation,creation.dataset.code,plan?.comptes||[]);
      if(e.target.matches(".cp-compte-recherche")) return showResults(e.target.closest(".cp-compte-panel"));
      if(e.target.matches('[name="compte"]')) accountLabel(entry);
      if(e.target.matches('[name="libelle"]')) {
        if(entry===lines.firstElementChild) syncLabels();
        else entry.dataset.libelleAuto=String(!e.target.value.trim());
      }
      if(e.target.matches('[name="debit"],[name="credit"]')) total();
    };
    lines.addEventListener("focusout",e=>{
      if(e.target.matches('[name="libelle"]')&&e.target.closest(".compta-line")!==lines.firstElementChild) syncLabels();
    });
    lines.onkeydown=e=>{
      const creation=e.target.closest(".cp-compte-creation:not([hidden])");
      if(creation&&(e.key==="Escape"||e.key==="Enter"&&e.target.matches(".cp-compte-libelle"))) {
        e.preventDefault();e.stopPropagation();
        if(e.key==="Escape") {hideCreation(creation.parentElement);accountField(creation.parentElement).focus();}
        else saveAccount(creation.parentElement);
        return;
      }
      const panel=e.target.closest(".cp-compte-selection:not([hidden])");
      if(e.key==="Escape"&&panel) {
        e.preventDefault(); e.stopPropagation();
        closePickers();
        panel.parentElement.querySelector(".cp-compte-bouton").focus();
      } else if(e.key==="Enter"&&e.target.matches(".cp-compte-recherche")) {
        e.preventDefault();
        panel?.querySelector("[data-cp-choix]")?.focus();
      }
    };
    lines.onclick=e=>{
      const button=e.target.closest("button");
      if(!button) return;
      const entry=button.closest(".compta-line");
      if(button.matches(".cp-remove-line")&&lines.children.length>2) {
        entry.remove(); syncLabels(); total();
        return;
      }
      if(button.matches(".cp-compte-nouveau"))return openCreation(entry);
      if(button.matches(".cp-compte-annuler")) {hideCreation(entry);accountField(entry).focus();return;}
      if(button.matches(".cp-compte-confirmer"))return saveAccount(entry);
      if(button.matches(".cp-compte-bouton")) {
        hideCreation(entry);
        const panel=entry.querySelector(".cp-compte-selection");
        const shouldOpen=panel.hidden;
        closePickers();
        if(shouldOpen) {
          panel.hidden=false; button.setAttribute("aria-expanded","true");
          panel.querySelector("input").value="";
          showResults(panel); panel.querySelector("input").focus();
        }
      } else if(button.matches("[data-cp-choix]")) {
        const found=catalogue[Number(button.dataset.cpChoix)];
        if(!found) return;
        const field=entry.querySelector('[name="compte"]');
        field.value=found.code;
        field.dispatchEvent(new Event("input",{bubbles:true}));
        closePickers(); field.focus();
      }
    };
    for(const entry of lines.children) accountLabel(entry);
    if(d.livre)call(planAPI).then(updatePlan).catch(()=>notify("Plan comptable non chargé. Actualisez si le problème persiste."));
    syncLabels();
    total();
  }
  function applyFilters(view,changed="") {
    const controls=document.querySelectorAll("[data-compta-filtre] input,[data-compta-filtre] select");
    const values=Object.fromEntries([...controls].map(el=>[el.name,el.value]).filter(([,v])=>v));
    if(changed==="dossier") delete values.exercice;
    if(changed==="dossier"||changed==="exercice") {
      delete values.du;
      delete values.au;
      delete values.compte;
      delete values.tiers;
    }
    queries.set(view,values);
    return refresh();
  }
  function change(el,view) {
    if(view==="a-nouveaux"&&el.name==="exercice"&&el.closest("[data-an-filtres]")){
      queries.set(view,{exercice:el.value});return refresh();
    }
    if(view==="lettrage") return lettrage.change(el);
    if(el.matches("[data-compta-selection]")) {
      if(el.checked) checked.add(el.value);
      else checked.delete(el.value);
      updateSelection();
    }
    if(el.closest("[data-compta-filtre]") && ["dossier","exercice"].includes(el.name)) return applyFilters(view,el.name);
  }
  function updateSelection() {
    document.querySelector("[data-compta-nombre]").textContent=checked.size+" sélectionnée(s)";
    const button=document.querySelector('[data-action="cp-valider-lot"]');
    button.disabled=checked.size===0 || button.dataset.livre==="non";
  }
  async function sourceForm(source,draft) {
    const state=await call(route("comptes-source?"+new URLSearchParams({source})));
    const entry=state.ecriture;
    const viewer=renduPieces(esc,piecesEcriture({...entry,...(draft||{})}));
    return form("Modifier les comptes",`<div class="${viewer?"cp-form-piece":"stack"}"><div><p>${esc(entry.reference)}${state.au_brouillard?"":" · Le résultat sera repris au brouillard."}</p>
      <datalist id="compta-source-plan">${state.comptes.map(([code,label])=>`<option value="${esc(code)}">${esc(label)}</option>`).join("")}</datalist>
      <div class="stack">${entry.lignes.map((row,i)=>input("compte_"+i,
        esc(row.libelle+" · "+euro(row.debit||row.credit)+(row.debit?" au débit":" au crédit")),
        row.compte,"text",'required list="compta-source-plan" pattern="[1-9][0-9]{2}[0-9A-Z]{0,12}"')).join("")}</div></div>${viewer}</div>`,
      async fields=>{
        const result=await call(route("modifier-comptes"),{source,revision:state.revision,
          version_gestion:entry.version_gestion,comptes:entry.lignes.map((_,i)=>fields["compte_"+i])});
        selected=entry.id;
        await refresh(result.message);
      },"Enregistrer au brouillard");
  }
  async function validationForm(ids) {
    const state=await call(route("espace"));
    const entries=ids.map(id=>state.ecritures.find(e=>e.id===id));
    if(!entries.length||entries.length>200) return notify("Sélectionnez entre 1 et 200 écritures.");
    if(entries.some(entry=>!entry)) return refresh("La sélection a changé. Vérifiez le brouillard.");
    if(entries.some(entry=>entry.blocage_source)) {
      const entry=entries.find(e=>e.blocage_source);
      return notify(entry.reference+" · "+entry.blocage_source);
    }
    const batch=entries.length>1;
    const migres=[...new Set((state.controle_sequence||[]).filter(s=>s.confirmation_requise!==false&&entries.some(e=>s.debut<=e.date&&e.date<=s.fin))
      .flatMap(s=>s.retraits_migres||[]))];
    const viewer=batch?"":renduPieces(esc,piecesEcriture(entries[0]));
    const piecesPour=entry=>entry.pieces_gedon||[];
    const refGED=entry=>piecesPour(entry).find(p=>p.id===entry.reception_gedon)||piecesPour(entry)[0];
    const refAuto=entry=>refGED(entry)?(refGED(entry).classement?.reference||"GED-"+refGED(entry).id.slice(0,12).toUpperCase()):"";
    form(batch?"Valider les écritures sélectionnées":"Valider définitivement l’écriture",
      `<div class="${viewer?"cp-form-piece":"stack"}"><div><p>${batch?entries.length+" écritures seront enregistrées dans les journaux.":"L’écriture sera enregistrée dans son journal."}</p>
      ${state.valideurs?.length?`<label class="gestion-field">Nom du valideur
        <select name="auteur" aria-label="Nom du valideur" required>
          <option value="">Choisir un nom</option>
          ${state.valideurs.map(n=>`<option value="${esc(n)}" ${n===state.valideur?"selected":""}>${esc(n)}</option>`).join("")}</select></label>`:
        input("auteur","Nom du valideur","","text",'required maxlength="180"')}
      <p class="caption"><a href="#compta/parametres">Gérer la liste dans les paramètres du dossier</a></p>
      <div class="stack">${entries.map((entry,i)=>`<fieldset class="gestion-group">
        <legend>${esc(entry.journal+" · "+entry.libelle)}</legend>
        ${entry.avertissement_reference?`<p class="gestion-notes" role="status">${esc(entry.avertissement_reference)} La validation reste possible.</p>`:""}
        <p class="caption">${esc([...new Set(entry.lignes.map(l=>l.compte))].join(" · "))} · ${euro(entry.lignes.reduce((n,l)=>n+l.debit,0))}</p>
        <div class="gestion-fields">
          ${input("reference_"+i,"Référence de la pièce justificative",entry.reference||(!entry.source?refAuto(entry):""),"text",entry.source||entry.import_csv?"readonly":"required")}
          ${input("date_piece_"+i,"Date de la pièce justificative",refGED(entry)?.classement?.date_document||entry.date,"date","required")}
        </div>${piecesPour(entry).length?`<p class="caption">Pièce jointe : ${esc(piecesPour(entry).map(p=>p.nom).join(", "))}</p>`:""}
        ${!entry.source&&!entry.reference&&refAuto(entry).startsWith("GED-")?`<p class="caption">Référence interne GED&ON, modifiable si le document porte sa propre référence.</p>`:""}
        ${entry.reception_gedon?`<button type="button" class="button" data-reception-relire="${i}">Relire le justificatif</button>
          <p role="status" class="caption" data-reception-resultat></p>`:""}</fieldset>`).join("")}</div>
      ${migres.length?`<p class="gestion-notes" role="status">Les numéros ${esc(migres.join(", "))} correspondent à des écritures d’essai retirées avant la migration. Ils ne seront pas recréés. Ce contrôle ne remplace pas un rapprochement du journal avec la comptabilité d’origine.</p>
      <label class="check"><input type="checkbox" name="confirm_retraits_migres" required>OK, j’ai pris connaissance de cet avertissement</label>`:""}
      <label class="check"><input type="checkbox" name="confirm" required>Je confirme la validation définitive</label></div>${viewer}</div>`,
      async fields=>{
        const rows=entries.map((entry,i)=>({id:entry.id,reference:fields["reference_"+i],
          date_piece:fields["date_piece_"+i],version_gestion:entry.version_gestion}));
        const result=await call(route(batch?"valider-lot":"valider"),{
          ...(batch?{ecritures:rows}:rows[0]),auteur:fields.auteur,revision:state.revision,
          revision_livre:state.revision_livre,confirm:fields.confirm==="on",
          confirm_retraits_migres:fields.confirm_retraits_migres==="on"});
        for(const id of ids) checked.delete(id);
        selected="";
        await refresh([result.message,...(result.avertissements||[])].join(" "));
      },batch?"Valider les écritures":"Valider l’écriture");
    document.querySelectorAll("#formulaire [data-reception-relire]").forEach(btn=>btn.addEventListener("click",async()=>{
      const index=Number(btn.dataset.receptionRelire), entry=entries[index], scope=btn.closest("fieldset");
      const status=scope.querySelector("[data-reception-resultat]"), ref=scope.querySelector('[name="reference_'+index+'"]');
      const initial=ref.value;
      btn.disabled=true;status.textContent="Lecture locale…";
      try{
        const r=await call("gedon/mail-analyser",{id:entry.reception_gedon});
        if(!scope.isConnected)return;
        const num=r.reference_ticket||r.invoice_number;
        if(num && ref.value===initial && (!initial||initial.startsWith("GED-"))) ref.value=num;
        const montant=r.amount_ttc==null?null:Math.round(r.amount_ttc*100);
        const total=entry.lignes.reduce((n,l)=>n+l.debit,0);
        status.textContent=[num?"Référence lue : "+num:"Pas de référence lue",
          montant!=null?"Montant lu : "+euro(montant):"",
          r.date?"Date lue : "+date(r.date):""].filter(Boolean).join(" · ")+
          (montant!=null&&montant!==total?". Le brouillard affiche "+euro(total)+" : vérifie l’écart sur l’original.":". Vérifie l’original.");
      }catch(e){if(scope.isConnected) status.textContent="Lecture indisponible. Vérifie l’original.";
      }finally{btn.disabled=false;}
    }));
  }
  async function synchronizeSource(source) {
    const state=await call(route("comptes-source?"+new URLSearchParams({source})));
    return form("Mettre à jour depuis Gestion",
      '<p>Les comptes de la pièce source seront repris dans cette écriture au brouillard.</p>',async()=>{
        const result=await call(route("mettre-a-jour"),{source,revision:state.revision});
        await refresh(result.message);
      },"Reprendre les comptes de Gestion");
  }
  function comptesVisibles(origin, name, key, disponibles) {
    if(!key) return [];
    const liste=origin?.closest("table");
    if(!liste) return [key];
    return [...liste.querySelectorAll("tbody tr:not([hidden]) button[data-action]")]
      .filter(el=>el.dataset.action===name&&disponibles.has(el.dataset.key))
      .map(el=>el.dataset.key);
  }

  function ficheCompte(state,key,ids,direction="") {
    const account=state.rows.find(c=>c.compte===key);
    if(key&&!account) throw Error("Ce compte n’est plus disponible.");
    const dialog=form(account?"Modifier le compte":"Ajouter un compte",`<div data-form-compte><div class="gestion-fields">
      ${input("compte","Numéro de compte",account?.compte,"text",account?"readonly":'required maxlength="15" pattern="[1-9][0-9][0-9A-Za-z]{0,13}"')}
      ${input("libelle","Intitulé",account?.libelle,"text",'required maxlength="180"')}</div>
      ${check("collectif","Compte collectif",account?.collectif)}${check("lettrable","Lettrable",account?.lettrable)}
      ${check("analytique","Analytique",account?.analytique)}${check("actif","Compte actif",account?.actif??true)}${profilTvaFields(account?.profil_tva)}</div>`,async fields=>{
        const result=await call(route("enregistrer-compte"),{...fields,...tvaProfileData(fields),actuel:key,dossier:state.selection.dossier,revision:state.revision,
          ...Object.fromEntries(["collectif","lettrable","analytique","actif"].map(flag=>[flag,fields[flag]==="on"]))});
        await refresh(result.message);
      });
    const root=document.querySelector("[data-form-compte]");
    const accountInput=root.querySelector('[name="compte"]');
    wireProfilTva(root,()=>accountInput.value,state.rows);
    if(account) parcoursFormulaire(ids,key,"Compte",(id,sens)=>ficheCompte(state,id,ids,sens),direction);
    return dialog;
  }
  function ficheAuxiliaire(state,key,ids,direction="") {
    const account=state.auxiliaires.find(c=>c.id===key);
    if(key&&!account) throw Error("Cet auxiliaire n’est plus disponible.");
    const parents=state.rows.filter(c=>c.compte.startsWith("4")&&c.collectif&&c.actif)
      .map(c=>[c.compte,c.compte+" · "+c.libelle]);
    if(account?.general&&!parents.some(([code])=>code===account.general)) parents.push([account.general,account.general]);
    const dialog=form(account?"Modifier l’auxiliaire":"Ajouter un compte auxiliaire",`<div class="gestion-fields">
      ${input("compte","Numéro de compte",account?.compte,"text",account?"readonly":'required maxlength="32"')}
      ${input("libelle","Libellé du compte",account?.libelle,"text",'required maxlength="180"')}
      ${opts("type","Type de tiers",[["client","Client"],["fournisseur","Fournisseur"]],account?.type||"client")}
      ${opts("general","Compte général de rattachement",parents,account?.general,"Choisir un compte collectif")}</div>
      ${check("actif","Compte actif",account?.actif??true)}`,async fields=>{
        const r=await call(route("enregistrer-auxiliaire"),{...fields,actuel:key,dossier:state.selection.dossier,
          revision:state.revision,actif:fields.actif==="on"});
        await refresh(r.message);
      });
    if(account) parcoursFormulaire(ids,key,"Auxiliaire",(id,sens)=>ficheAuxiliaire(state,id,ids,sens),direction);
    return dialog;
  }


  async function act(name,key,data,view,origin=null) {
    if(name==="cp-an-saisir"){
      const opening=data.ouverture;
      if(!opening?.saisissable) throw Error(opening?.raison||"La balance d’ouverture n’est pas ouverte à la saisie.");
      const drafts=await call(route("espace"));
      if(key&&!drafts.ecritures.some(e=>e.id===key&&e.journal==="AN")) return refresh("La balance a changé. Vérifie son état.");
      return draftForm({drafts},key,key?null:{journal:"AN",date:opening.exo.debut,reference:"AN-"+opening.exo.nom,libelle:"Balance d’ouverture"});
    }
    if(name==="cp-an-joindre"){
      const drafts=await call(route("espace"));
      return gedon.intake({drafts},key,()=>{},()=>{});
    }
    if(name==="cp-cloture-document"){
      const exo=data.ouverture.exo.nom;
      return form("Ajouter un document de clôture",
        '<p>L’original sera classé dans GED&ON pour l’exercice '+esc(exo)+'. Aucune écriture n’est créée.</p>'+
        input("titre","Titre (facultatif)","","text",'maxlength="140"')+
        '<label class="gestion-field">Document <input name="document" type="file" accept=".pdf,.docx,.xlsx,.pptx,.jpg,.jpeg,.png,.txt,.csv" required></label>',
        async f=>{
          const doc=f.document;
          if(!doc?.size||doc.size>10*1024*1024)throw Error("Choisis un document de 10 Mo maximum.");
          const bytes=new Uint8Array(await doc.arrayBuffer());
          let str="";
          for(let i=0;i<bytes.length;i+=16384)str+=String.fromCharCode(...bytes.subarray(i,i+16384));
          const result=await call(route("document-cloture"),{exercice:exo,titre:f.titre,nom:doc.name,content:btoa(str)});
          await refresh(result.reprise?"Original déjà dans GED&ON. Son classement précédent est conservé.":"Document de clôture conservé dans GED&ON.");
        },"Classer dans GED&ON");
    }

    if(name==="cp-ouvrir-brouillard"){location.hash="compta/saisie-compta";return;}
    if(name==="cp-brouillard-detail") {
      const state=await call(route("espace"));
      const draft=state.ecritures.find(e=>e.id===key);
      if(!draft) throw Error("Cette écriture n’est pas (ou n’est plus) au brouillard.");
      selected=key;
      location.hash="compta/saisie-compta";
      return;
    }
    if(name==="cp-tiers-interne") {
      const [livre,ecriture,ligne]=JSON.parse(key);
      const target={livre,ecriture,ligne};
      const state=await call(route("tiers-interne?"+new URLSearchParams(target)));
      const choices=state.tiers.map(t=>[JSON.stringify([t.source,t.tiers]),
        t.nom+" · "+(t.type==="client"?"client":"fournisseur")+" · "+
          (t.source==="gestion"?"Gestion Plus":("Auxiliaire "+t.code))]);
      if(state.note) choices.push(["__retirer__","Retirer la note interne"]);
      if(!choices.length) throw Error("Aucun client ou fournisseur actif compatible dans le dossier. Aucun tiers n’a été créé.");
      const current=state.note?JSON.stringify([state.note.source,state.note.tiers]):"";
      return form("Identifier un tiers · Note interne",
        '<p>Écriture '+esc(state.numero)+' · Compte '+esc(state.compte)+'. Cette note est hors écriture et hors FEC. Elle ne modifie ni l’auxiliaire comptable, ni les soldes, ni le lettrage.</p>'+
        opts("identification","Tiers identifié",choices,current,"Choisir un tiers")+
        '<label class="check"><input type="checkbox" name="confirm" required>Confirmer cette note interne, sans modifier l’écriture</label>',
        async f=>{
          if(!f.identification) throw Error("Choisissez un tiers, ou le retrait de la note existante.");
          const [source,tiers]=f.identification==="__retirer__"?["",""]:JSON.parse(f.identification);
          const result=await call(route("tiers-interne"),{...target,revision:state.revision,source,tiers,confirmer:f.confirm==="on"});
          await refresh(result.message);
        },"Enregistrer la note interne");
    }
    if(name.startsWith("cp-decl-")||view==="declarations-urssaf"&&name.startsWith("cp-suivi-")) {
      return declarations.act(name,key,view,data.declarations);
    }
    if(name.startsWith("cp-suivi-")) return suivis.act(name,key,view,data.suivi);
    if(name.startsWith("cp-lettrage-")) return lettrage.act(name,key,data.lettrage);
    if(name==="cp-grand-livre-tiers") {
      const [compte,tiers]=JSON.parse(key);
      queries.set("grand-livre-auxiliaire",{...data.reading.selection,compte,tiers});
      location.hash="compta/grand-livre-auxiliaire";
      return;
    }
    if(name==="cp-imprimer-etat") {
      const part=[...document.querySelectorAll("[data-compta-etat]")].find(el=>el.dataset.comptaEtat===key);
      if(!part) return;
      if(document.getElementById("compta-print-document")) return;
      const previous=document.title;
      const paper=part.cloneNode(true);
      paper.id="compta-print-document";
      paper.querySelectorAll("button,input,select,.table-tools,.row-actions").forEach(el=>el.remove());
      document.body.append(paper);
      document.body.classList.add("compta-print-mode");
      const clean=()=>{
        paper.remove(); document.body.classList.remove("compta-print-mode");
        document.title=previous;
      };
      document.title=part.querySelector("h2").textContent+" - Solution Plus";
      window.addEventListener("afterprint",clean,{once:true});
      try { window.print(); } catch(error) {
        window.removeEventListener("afterprint",clean);
        clean();throw error;
      }
      return;
    }
    if(name==="cp-revision-modifier"&&data.revisionCompta) {
      const r=data.revisionCompta;
      return form("Suivi des cycles de révision",`<div class="stack">${r.cycles.map(c=>`<fieldset class="card">
        <legend>${esc(c.libelle)}</legend>${opts(c.id+"_etat","État",Object.entries(r.etats),c.etat)}
        <label class="gestion-field">Note<textarea name="${c.id}_note" maxlength="1200" rows="2">${esc(c.note)}</textarea></label>
        </fieldset>`).join("")}</div>`,async fields=>{
        const cycles=Object.fromEntries(r.cycles.map(c=>[c.id,{etat:fields[c.id+"_etat"],note:fields[c.id+"_note"]}]));
        await call(route("revision-comptable"),{revision:r.revision,exercice:r.exercice,cycles});
        await refresh("Contrôles de révision enregistrés.");
      });
    }
    if(name==="cp-actualiser") return refresh("Écritures mises à jour.");
    if(name==="cp-selection"||name==="cp-desactiver") {
      if(name==="cp-desactiver") checked.clear();
      for(const field of document.querySelectorAll("[data-compta-selection]")) {
        if(name==="cp-selection"&&field.getClientRects().length) checked.add(field.value);
        field.checked=checked.has(field.value);
      }
      return updateSelection();
    }
    if(name==="cp-comptes-source") return sourceForm(key,data.drafts?.ecritures.find(e=>e.source===key));
    if(name==="cp-synchroniser") return synchronizeSource(key);
    if(name==="cp-valider-lot") return validationForm([...checked]);
    if(name==="cp-detail") {selected=key;show();return;}
    if(name==="cp-filtrer") return applyFilters(view);
    if(name==="cp-gedon-reception"||name==="cp-gedon-reception-ocr"){
      const existing=data.drafts.ecritures.find(e=>e.reception_gedon===key);
      if(existing) return draftForm(data,existing.id);
      const piece=await call("gedon/mail-piece?"+new URLSearchParams({id:key}));
      if(piece.etat!=="attente_ecriture")throw Error("Classe d’abord le document reçu.");
      let values={};
      if(name==="cp-gedon-reception-ocr"){
        notify("Lecture locale de la pièce, sans enregistrement…");
        try{
          const r=await call("gedon/mail-analyser",{id:key});
          if(r.mode==="ticket"){
            values={date:r.date||"",reference:r.reference_ticket||"",note:'<p class="gestion-notes">'+
              esc("Montant payé lu : "+euro(Math.round(r.amount_ttc*100))+". Vérifie le ticket et saisis les comptes. Aucune TVA n’est déduite.")+'</p>'};
          }else if(r.mode!=="pièce seule"){
            const {memo,gedon_import,...suggestion}=gedon.prepared(r,data.drafts);
            values=suggestion;
          }else{
            values={note:'<p class="caption">'+esc(r.warnings?.[0]||"Lecture incertaine : saisis depuis l’original.")+'</p>'};
          }
        }catch(e){notify("Lecture indisponible : saisis l’écriture manuellement.");}
      }
      return draftForm(data,"",{...values,piece,reception:key,
        note:(values.note||"")+'<p class="caption">La pièce restera dans la boîte de réception jusqu’à la validation définitive.</p>'});
    }
    if(name==="cp-gedon-saisie-manuelle"){
      const piece=(await gedon.list()).find(p=>p.id===key);
      if(!piece)throw Error("Ce justificatif n’est pas disponible dans ce dossier.");
      return draftForm(data,"",{piece,justificatif:piece.id,
        note:'<p class="caption">Le document est joint à l’écriture. Saisis les comptes et les montants, puis enregistre-la au brouillard.</p>'});
    }
    if(name==="cp-gedon-facture"||name==="cp-gedon-joindre") return gedon.intake(data,key,
      async id=>{selected=id;await refresh("Brouillard existant affiché.");},
      result=>draftForm(data,"",gedon.prepared(result,data.drafts)));
    if(name==="cp-ecriture") return draftForm(data,key);
    if(name==="cp-initialiser-plan"||name==="cp-modele") {
      const state=data.reading, initial=name==="cp-initialiser-plan";
      return form(initial?"Créer la comptabilité du dossier":"Choisir un modèle de plan",
        (initial?"":`<p>Les comptes manquants seront ajoutés. Le modèle Standard complète aussi la TVA des comptes qui ont exactement le même numéro et le même intitulé que le modèle et n’ont pas encore de réglage. Les paramètres existants et les écritures sont conservés.</p>`)+
        opts("modele","Modèle du plan",state.modeles,"standard"),async fields=>{
          const result=await call(route(initial?"initialiser-plan":"appliquer-modele"),{
            modele:fields.modele,dossier:state.selection.dossier,revision:state.revision});
          queries.set("plan-comptable",{dossier:result.dossier});
          await refresh(result.message);
        },initial?"Créer le plan":"Appliquer le modèle");
    }
    if(name==="cp-compte"||name==="cp-auxiliaire") {
      const state=data.reading;
      const isAux=name==="cp-auxiliaire";
      const available=new Set(isAux?state.auxiliaires.map(c=>c.id):state.rows.map(c=>c.compte));
      const ids=comptesVisibles(origin,name,key,available);
      return (isAux?ficheAuxiliaire:ficheCompte)(state,key,ids);
    }
    if(name==="cp-valider") return validationForm([key]);
    if(name==="cp-extourne") {
      const [b,i]=key.split("-").map(Number), entry=data.books[b]?.ecritures[i];
      if(!entry) return;
      return form("Préparer une contrepassation",
        `<p>Écriture ${esc(entry.numero)} · ${esc(entry.libelle)}</p>
        <p>Cette action prépare seulement l’écriture inverse au brouillard. Après contrôle, validez-la séparément et saisissez, si nécessaire, une nouvelle écriture correcte. L’écriture d’origine reste intacte.</p>
        ${input("date","Date de comptabilisation",new Date().toLocaleDateString("sv-SE"),"date",`required min="${esc(entry.date)}"`)}
        <label class="gestion-field">Motif de la correction<textarea name="motif" rows="3" maxlength="1000" required></textarea></label>`,
        async fields=>{
          const state=await call(route("espace"));
          const r=await call(route("extourner"),{...fields,id:entry.id,revision:state.revision});
          selected="extourne:"+entry.id;
          location.hash="compta/saisie-compta";
          notify(r.message);
        },"Préparer au brouillard");
    }
    if(name==="cp-retirer") return form("Retirer l’écriture","<p>Confirmer le retrait de cette écriture du brouillard ?</p>",async()=>{
      const result=await call(route("supprimer"),{id:key,revision:data.drafts.revision});
      selected="";
      await refresh(result.message);
    },"Confirmer");
    if(name==="cp-importer-gestion") {
      const current=data.drafts, lot=current.import_gestion;
      const button=document.querySelector('[data-action="cp-importer-gestion"]');
      if(!lot.pretes.length||button?.disabled) return;
      if(button) button.disabled=true;
      try {
        const result=await call(route("importer-gestion"),{revision:current.revision,
          revision_gestion:lot.revision_gestion,revision_livre:lot.revision_livre});
        await refresh(result.message);
      } finally { if(button?.isConnected) button.disabled=false; }
      return;
    }
    if(name==="cp-importer-csv") {
      let preview=null;
      form("Importer un CSV d’écritures",
        `<p>Les écritures sont ajoutées au brouillard, jamais validées par cet import.</p>
         <p>Pour les à-nouveaux (AN), la banque (BQ), la caisse (CA) et les opérations diverses (OD).
           Les factures d’achat et de vente restent dans le parcours d’import Gestion.</p>
         <p>${link("Télécharger le modèle CSV","api/compta/travail/modele-import.csv")}</p>
         <p class="caption">UTF-8, points-virgules, date AAAA-MM-JJ, montants en euros à deux décimales.
           Une ligne par mouvement. Les lignes d’une même écriture partagent sa référence et son journal.
           Utilisez les auxiliaires déjà actifs et, si nécessaire, l’identifiant d’un original GED&amp;ON.</p>
         ${input("csv","Fichier CSV","","file",'required accept=".csv,text/csv"')}
         <button type="button" class="button" data-cp-csv-preview>Vérifier et prévisualiser</button>
         <p role="status" data-cp-csv-status></p><div data-cp-csv-summary></div>
         <label class="check" data-cp-csv-check hidden><input type="checkbox" name="confirm">J’ai contrôlé l’aperçu</label>`,
        async fields=>{
          if(!preview||preview.file!==fields.csv||fields.confirm!=="on")
            throw Error("Vérifiez le fichier et confirmez l’aperçu avant l’ajout.");
          const result=await call(route("importer-csv"),{csv:preview.raw,empreinte:preview.empreinte,confirm:true});
          selected="";
          await refresh(result.message);
        },"Ajouter au brouillard");
      const element=document.querySelector("#action-form");
      const trigger=element.querySelector("[data-cp-csv-preview]");
      const confirmation=element.querySelector("[data-cp-csv-check]");
      const status=element.querySelector("[data-cp-csv-status]");
      const summary=element.querySelector("[data-cp-csv-summary]");
      const submit=element.querySelector('[type="submit"]');
      const file=element.elements.csv, check=element.elements.confirm;
      function reset() {
        preview=null; check.checked=false; confirmation.hidden=true;
        submit.disabled=true; summary.innerHTML=""; status.textContent="";
      }
      reset();
      file.addEventListener("change",reset);
      check.addEventListener("change",()=>{submit.disabled=!preview||!check.checked;});
      trigger.onclick=async()=>{
        reset();
        const f=file.files[0];
        if(!f?.size||f.size>2_000_000) {status.textContent="Sélectionnez un fichier CSV non vide de 2 Mo maximum.";return;}
        trigger.disabled=true;
        status.textContent="Contrôle du fichier…";
        try {
          let raw;
          try {raw=new TextDecoder("utf-8",{fatal:true}).decode(await f.arrayBuffer());}
          catch {throw Error("Le fichier doit être encodé en UTF-8.");}
          const r=await call(route("apercu-csv"),{csv:raw});
          if(!element.isConnected||file.files[0]!==f||!element.closest("dialog")?.open)return;
          preview={file:f,raw,empreinte:r.empreinte};
          status.textContent="Vérification terminée. Rien n’a encore été enregistré.";
          summary.innerHTML=metrics([["Écritures",r.ecritures],["Lignes",r.lignes],["Débit",euro(r.debit)],["Crédit",euro(r.credit)],["Originaux GED&ON",r.justificatifs]])+
            "<p class='caption'>"+(r.ecritures>r.apercu.length?`Premières ${r.apercu.length} écritures sur ${r.ecritures}.`:"Détail des écritures.")+"</p>"+
            table(["Date","Journal","Référence","Libellé","Débit"],r.apercu.map(e=>
              `<tr>${cell(date(e.date))}${cell(e.journal)}${cell(e.reference)}${cell(e.libelle)}${money(e.debit)}</tr>`),"");
          confirmation.hidden=false;
        }catch(e){if(file.files[0]===f)status.textContent=e.message;}
        finally{trigger.disabled=false;}
      };
      return;
    }
    if(name==="cp-importer") return form("Ajouter une copie Compta",
      `<p>Sélectionnez une sauvegarde JSON au format Compta Plus. Les dossiers présents restent disponibles.</p>
      ${input("fichier","Copie Compta","","file",'required accept=".json,application/json"')}`,async fields=>{
        const file=fields.fichier;
        if(!file?.size||file.size>90*1024*1024) throw Error("Choisissez une copie Compta inférieure à 90 Mo.");
        let backup;
        try { backup=JSON.parse(await file.text()); } catch { throw Error("La copie Compta est illisible."); }
        const result=await call(route("ajouter-copie"),backup);
        await refresh(result.message);
      },"Ajouter la copie");
  }
  return {load,render,change,act,draftsPanel};
}

