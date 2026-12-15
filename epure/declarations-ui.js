import {microUI} from "./micro-urssaf-ui.js";

const sources={
  tva:"https://www.impots.gouv.fr/formulaire/3310-ca3-sd/tva-et-taxes-assimilees-regime-du-reel-normal-mini-reel",
  is:"https://www.impots.gouv.fr/professionnel/imposition-des-resultats",
  vehicules:"https://www.impots.gouv.fr/professionnel/questions/comment-declarer-et-payer-ma-taxe-sur-les-vehicules-de-societes-tvs",
  espace:"https://www.impots.gouv.fr/professionnel"
};
const views=["declarations","declarations-controle-ca","declarations-parametres","declarations-urssaf","declarations-tva","declarations-is","declarations-vehicules"];
export function declarationsUI({esc,euro,date,title,action,link,table,form,notify,opts,input,cell,money,refresh,cotisations,api,configuration,ouvrirBalance}) {
  let period={}, revueTva={}, hypotheseTva=null, encaissementsTva={};
  const valeurTva = v=>v==null ? "—":euro(v);
  const lienJournal = (t,id,label,ligne="")=>link(esc(label),
    "#compta/journaux-piece-"+encodeURIComponent(JSON.stringify(["epure-"+t.dossier_id,id,"declarations-tva",ligne])));
  const ligneTva = (metadonnees, code, label)=>metadonnees?.net[code] ? metadonnees.net[code]+" · "+label : label;
  const numeroTva = (value,label)=>{
    if(value===undefined||value==="")return null;
    const normalized=String(value).trim().replace(",",".");
    if(!/^\d{1,9}(?:\.\d{1,2})?$/.test(normalized))throw Error(label+" : montant positif en euros, avec au plus deux décimales.");
    const [entier,decimales=""]=normalized.split(".");
    return Number(entier)*100+Number(decimales.padEnd(2,"0"));
  };
  const CLE_TVA = t=>JSON.stringify([t.dossier_id,t.format,t.exigibilite,t.debut,t.fin,t.revision_livre]);
  const MANUELS_TVA = [
    ["livraisons","Livraisons de biens intracommunautaires exonérées · base HT"],
    ["services_ventes","Prestations B2B rendues non imposables en France · base HT"],
    ["acquisitions","Acquisitions intracommunautaires imposables · base HT"],
    ["dont_acquisitions","TVA brute sur acquisitions intracommunautaires"],
    ["services_achats","Services achetés auprès d’un assujetti non établi en France · base HT"],
    ["taxe_services_achats","TVA brute autoliquidée sur les services achetés"],
    ["deduction_intra","Part déductible de la TVA autoliquidée (non comprise dans les sous-totaux automatiques)"],
    ["credit_precedent","Crédit de TVA antérieur vérifié"],
    ["taxes","Taxes assimilées vérifiées séparément"]
  ];
  const calculSimulation=(t,h,encaissements)=>{
    const man=h?.montants||{};
    const tvaEncaissements=encaissements.flatMap(x=>x.groupes).reduce((a,r)=>a+r.tva,0);
    const brute=t.totaux.collectee_centimes+tvaEncaissements+(man.dont_acquisitions||0)+(man.taxe_services_achats||0);
    const ded=t.totaux.deductible_centimes+(man.credit_precedent||0)+(man.deduction_intra||0);
    const diff=brute-ded;
    const due=Math.max(0,diff),credit=Math.max(0,-diff);
    const vers=man.acomptes??null;
    const net=t.format==="ca12"?(vers==null?null:Math.max(0,due-vers)):due;
    const excedent=t.format==="ca12"&&vers!=null?Math.max(0,vers-due):0;
    return {brute,ded,due,credit,net,excedent:vers==null?null:excedent,excedentaire:vers==null?null:credit+excedent,payer:net==null||man.taxes==null?null:net+man.taxes};
  };
  const micro=microUI({esc,euro,date,action,link,table,form,notify,opts,input,cell,money,refresh,api});
  const keyOf=view=>view.slice("declarations-".length);
  function nav(r) {
    return `<div class="row-actions">${link("Toutes les déclarations","#compta/declarations")}
      ${r.config.rubriques.map(k=>link(esc(r.rubriques[k]),"#compta/declarations-"+k)).join("")}
      ${link("Contrôle du CA","#compta/declarations-controle-ca")}
      ${link("Paramètres déclaratifs","#compta/declarations-parametres")}</div>`;
  }
  async function load(view) {
    const r=await api("declarations");
    if(view==="declarations-controle-ca") return {...r,continuite:await api("controle-ca")};
    const kind=keyOf(view);
    if(!r.config.rubriques.includes(kind)) return r;
    if(kind==="urssaf") return {...r,suivi:await cotisations.load("cotisations"),micro:await micro.load()};
    if(kind==="tva"&&["ca3","ca12","indetermine"].includes(r.config.tva_format)) {
      try { return {...r,tva:await api("preparer-tva?"+new URLSearchParams(period))}; }
      catch(e) {return {...r,erreurTva:e.message};}
    }
    return r;
  }
  function calendrier(r,kind="") {
    const rows=r.echeances.filter(e=>kind?e.nature===kind:!e.nature||r.config.rubriques.includes(e.nature));
    return table(["Déclaration","Période","Échéance","État","Justificatif / référence","Action"],rows.map(e=>`<tr>
      ${cell(e.label)}${cell(e.period)}${cell(date(e.date))}${cell(e.done?"Dépôt noté":"À préparer / déposer")}
      ${cell(e.preuve||"—")}<td>${action("Modifier","cp-decl-echeance",e.id)}</td></tr>`),"Aucune échéance renseignée.");
  }
  function balance(t) {
    const b=t.controle_balance;
    if(!b.filtres.length)return '<p class="caption">Aucun exercice de la balance générale ne couvre cette période.</p>';
    return `<h3>Contrôle avec la balance</h3>
      <p class="caption">Mouvements validés sur la même période, hors solde antérieur. L’écart compare la TVA comptabilisée à la TVA retenue dans cette préparation.</p>
      ${t.exigibilite==="encaissements"?'<p class="caption">La TVA facturée et la TVA encaissée peuvent relever de périodes différentes.</p>':""}
      ${table(["Compte","Rubrique","Balance nette","TVA retenue","Écart"],b.rapprochements.map(l=>`<tr>
        ${cell(l.compte)}${cell(l.libelle)}${money(l.balance)}${money(l.preparation)}${money(l.ecart)}</tr>`),"Aucun compte de TVA.")}
      <details><summary>Détail des comptes de TVA, ventes, clients et trésorerie</summary>
      ${table(["Compte","Libellé","Débit","Crédit","Variation nette (D − C)"],b.lignes.map(l=>`<tr>
        ${cell(l.compte)}${cell(l.libelle)}${money(l.debit)}${money(l.credit)}${money(l.debit-l.credit)}</tr>`),"Aucun mouvement sur ces comptes.")}</details>
      <div class="row-actions">${b.filtres.map((scope,i)=>action(b.filtres.length===1?"Ouvrir la balance générale":"Ouvrir la balance "+scope.exercice,"cp-decl-balance",i)).join("")}</div>`;
  }
  function recettes(t) {
    const parJournal=new Map();
    for(const l of t.encaissements) {
      const cumuls=parJournal.get(l.journal)||[0,0,0];
      cumuls[0]+=l.montant_centimes;
      cumuls[1]+=l.retenu_centimes;
      cumuls[2]+=l.reste_centimes;
      parJournal.set(l.journal,cumuls);
    }
    return `<h3>Encaissements clients validés</h3>
      <p class="caption">Les règlements de banque ou de caisse alimentent la TVA des prestations quand ils sont affectés à une facture de vente validée. Les encaissements partiels sont pris à leur date de règlement.</p>
      ${table(["Journal","Reçu TTC","Retenu TTC","Hors calcul automatique"],[...parJournal].map(([journal,totaux])=>`<tr>
        ${cell({BQ:"Banque (BQ)",CA:"Caisse (CA)"}[journal]||journal)}${totaux.map(money).join("")}</tr>`),
        "Aucun encaissement client validé sur la période.")}
      ${t.encaissements.length?`<details><summary>Détail des règlements (${t.encaissements.length})</summary>
      ${table(["Date","Journal / référence","Reçu TTC","Retenu TTC","Affectation et état"],t.encaissements.map(l=>`<tr>
        ${cell(date(l.date))}<td>${lienJournal(t,l.id,[l.journal,l.numero,l.reference].filter(Boolean).join(" · "))}</td>
        ${money(l.montant_centimes)}${money(l.retenu_centimes)}
        <td>${l.motif?'<div>'+esc(l.motif)+'</div>':""}${l.details.map(d=>
          '<div>'+esc(d.piece+" · "+euro(d.montant_centimes)+" · "+d.motif)+'</div>').join("")}
          ${!l.motif&&l.details.reduce((a,d)=>a+d.montant_centimes,0)<l.montant_centimes?"Part du règlement à affecter.":""}</td></tr>`),"")}</details>`:""}
      ${t.encaissements.some(l=>l.reste_centimes)?link("Ouvrir le lettrage client","#compta/lettrage"):""}`;
  }
  function tva(r) {
    const t=r.tva, m=t?.modele;
    const head=title("Préparation TVA","Feuille de travail non déposée. Aucun dépôt, aucun paiement.",
      link("Formulaire et notice",m?.url||sources.tva)+link("Espace professionnel des impôts",sources.espace));
    if(!["ca3","ca12","indetermine"].includes(r.config.tva_format)) return head+nav(r)+
      '<p class="plan-warning">Le régime choisi ne permet pas une préparation CA3 ou CA12/CA12E. Le calendrier reste disponible.</p>'+
      '<section class="card gestion-card">'+action("Ajouter une échéance","cp-decl-echeance")+calendrier(r,"tva")+'</section>';
    if(!t) return head+nav(r)+`<p class="plan-warning">${esc(r.erreurTva||"Préparation indisponible.")}</p>`+
      action("Choisir la période…","cp-decl-periode");
    const cle=CLE_TVA(t);
    const h=hypotheseTva?.cle===cle ? hypotheseTva:null;
    const ventilations=t.encaissements_a_ventiler.map(l=>encaissementsTva[cle]?.[l.id]).filter(Boolean);
    const simulation=h||ventilations.length?calculSimulation(t,h,ventilations):null;
    const parTauxEnc=new Map();
    for(const x of ventilations.flatMap(x=>x.groupes)) {
      const row=parTauxEnc.get(x.taux)||{base:0,tva:0};
      parTauxEnc.set(x.taux,{base:row.base+x.base,tva:row.tva+x.tva});
    }
    const cases= (m?.intra||{});
    const enAttente=new Set(revueTva[cle]||[]);
    const casInterieur=t.format==="ca3"?"A1 · ":"";
    const caVentile=ventilations.flatMap(x=>x.groupes).reduce((a,r)=>a+r.base,0);
    const caConnu=t.base_ventes_classees_centimes+caVentile;
    const lignesFiscales=t.lignes.filter(l=>l.ligne_id);
    const retenues=lignesFiscales.filter(l=>["retenu","confirme"].includes(l.statut));
    const controleAchats=t.lignes.filter(l=>l.controle_achat);
    const attente=lignesFiscales.filter(l=>l.statut==="a-verifier").length;
    return head+nav(r)+`<div class="stack">
      ${r.config.tva_format==="indetermine"?'<p class="plan-warning">Formulaire à confirmer dans les paramètres ; aucun numéro de case n’est proposé.</p>':""}
      <div class="card row-actions">${action("Choisir la période…","cp-decl-periode")}
        ${action("Choisir l’exigibilité…","cp-decl-exigibilite")}
        ${action("Configurer le formulaire…","cp-decl-config")}
        ${action("Ajouter une échéance","cp-decl-echeance")}</div>
      <section class="card gestion-card compta-etat" data-compta-etat="tva-prepa">
        <div class="card-head"><h2>${esc(m?.nom||"Formulaire à confirmer")} · non déposée</h2>${action("Imprimer la préparation","cp-imprimer-etat","tva-prepa")}</div>
        <p>Du ${esc(date(t.debut))} au ${esc(date(t.fin))} · ${esc(t.libelle_statut)}.</p>
        <p><strong>${t.nombre_ecritures_validees} écritures validées sur la période</strong>
          · ${retenues.length} lignes fiscales retenues · ${attente} à vérifier.</p>
        <p><strong>TVA des prestations</strong> · ${esc(r.exigibilites_tva[t.exigibilite]||"À confirmer")}
        ${t.exigibilite==="debits"&&r.config.debits_confirmes_depuis?" · depuis "+esc(date(r.config.debits_confirmes_depuis)):""}
        ${t.exigibilite==="encaissements"&&r.config.encaissements_depuis?" · depuis "+esc(date(r.config.encaissements_depuis)):""}.</p>
        <p class="plan-warning">Sous-totaux partiels et simulation de travail : ne pas reporter tels quels sur le formulaire. Les opérations ou encaissements non justifiés sont exclus. Aucune déclaration n’est marquée prête au dépôt.</p>
        <p class="caption">Repères du formulaire ${esc(m?.millesime||"non sélectionné")}. Vérifier le formulaire de la période ; une absence de données ne vaut pas déclaration à néant.</p>
        ${t.alertes.map(x=>`<p class="plan-warning">${esc(x)}</p>`).join("")}
        ${t.format==="ca12"?`<p class="caption">${link("Transition du régime simplifié en 2027",t.transition)}</p>`:""}
        ${balance(t)}

        <h3>${t.format==="ca3"?"A · Montant des opérations réalisées":"I · TVA brute"}</h3>
        <p class="caption">La ventilation utilise le taux et la base de la pièce et de l’écriture appariées. Un profil de compte n’établit ni l’exigibilité ni le droit à déduction.</p>
        ${t.comptes_sans_profil?.length?`<details><summary>Comptes 6/7 sans profil de TVA (${t.comptes_sans_profil.length})</summary>
          <p>Un profil facilite la saisie future. Il ne modifie aucune écriture existante et ne suffit pas pour prendre une opération dans la déclaration.</p>
          ${link("Ouvrir le plan comptable","#compta/plan-comptable")}
          ${table(["Compte","Intitulé","Mouvement sur la période"],t.comptes_sans_profil.map(c=>"<tr>"+
            cell(c.compte)+cell(c.libelle)+cell(c.mouvement?"Oui":"—")+"</tr>"),"")}</details>`:""}
        ${table(["Rubrique / référence","Montant HT rapproché","Taux","TVA rapprochée"],t.ventes_par_taux.map(l=>`<tr>
          ${cell(l.case||"—")}${cell(valeurTva(l.base_centimes))}${cell(l.taux_centiemes/100+" %")}${cell(valeurTva(l.tva_centimes))}</tr>`),"Aucun taux calculable.")}
        <p><strong>${esc(casInterieur+"Total HT des ventes taxables rapprochées :")}</strong>
        ${valeurTva(retenues.some(l=>l.nature==="collectee")?t.base_ventes_classees_centimes:null)}.
        Ce sous-total ne comprend pas les autres opérations imposables et ne leur sert pas de substitut.</p>
        ${caVentile?'<p><strong>Sous-total HT des ventes taxables avec les encaissements ventilés :</strong> '+euro(caConnu)+'.</p>':""}
        ${t.ventes_a_rapprocher.length?`<details><summary>Factures de vente validées à rapprocher du journal (${t.ventes_a_rapprocher.length})</summary>
          ${table(["Date","Référence","HT de la pièce","TVA de la pièce"],t.ventes_a_rapprocher.map(l=>`<tr>
            ${cell(date(l.date))}${cell(l.reference)}${cell(valeurTva(l.base_facture_centimes))}${cell(valeurTva(l.tva_facture_centimes))}</tr>`),"")}</details>`:""}

        ${t.exigibilite==="encaissements"?`
        ${recettes(t)}
        ${t.encaissements_a_ventiler.length?`
        <h4>Règlements à ventiler par taux ou par nature</h4>
        <p>Ne renseignez que les bases imposables à l’encaissement et non déjà déclarées. Ne pas répartir au prorata sans justificatif. Tout règlement ou versement non rapproché reste à traiter séparément.</p>
        ${table(["Date","Règlement journalisé","Facture","Somme affectée TTC","Contrôle"],t.encaissements_a_ventiler.map(l=>`<tr>
          ${cell(date(l.date))}${cell(l.reglement)}${cell(l.piece)}${money(l.montant_centimes)}
          <td>${encaissementsTva[cle]?.[l.id]?"Ventilation simulée · ":""}${action("Ventiler…","cp-decl-tva-encaissement",l.id)}</td></tr>`),
          "Aucun règlement à ventiler.")}
        ${ventilations.length?table(["Taux","Base HT ventilée en simulation","TVA simulée"],[...parTauxEnc]
          .sort((a,b)=>a[0]-b[0]).map(([taux,v])=>`<tr>${cell(taux/100+" %")}${money(v.base)}${money(v.tva)}</tr>`),""):""}
        ${ventilations.map(l=>`<p class="caption">${esc(l.reglement+" · "+l.piece+" · "+l.preuve)}
          ${action("Retirer de la simulation","cp-decl-tva-encaissement-retirer",l.id)}</p>`).join("")}`:""}`:""}

        <h3>Opérations intracommunautaires · à rapprocher séparément</h3>
        ${table(["Repère","Nature","Montant saisi"],MANUELS_TVA.slice(0,6).map(([k,label])=>`<tr>
          ${cell(cases[k]|| (k==="acquisitions"&&t.format==="ca12"?"Vérifier CA3":"—"))}
          ${cell(label)}${cell(valeurTva(h?.montants[k]))}</tr>`),"Aucune donnée rapprochée.")}
        <p class="caption">Les prestations reçues auprès d’un assujetti non établi peuvent aussi concerner un prestataire hors UE.
        Les acquisitions intracommunautaires de biens peuvent imposer une CA3 ; ne les reportez pas automatiquement en CA12.
        Pour la CA3, « dont acquisitions » ne doit pas être ajouté une seconde fois à la TVA brute officielle.</p>

        <h3>${t.format==="ca12"?"II · TVA déductible":"B · Décompte de la TVA · TVA déductible"}</h3>
        ${table(["Repère","TVA rapprochée (avant contrôles utilisateur)"],[
          ["immobilisations","Immobilisations",t.tva_immobilisations_classee_centimes,"44562"],
          ["autres_biens_services","Autres biens et services",t.tva_autres_biens_services_classee_centimes,"44566"]
        ].map(([k,label,v,prefix])=>`<tr>${cell(ligneTva(m,k,label))}
          ${cell(valeurTva(retenues.some(l=>l.nature==="deductible"&&l.compte.startsWith(prefix))?v:null))}</tr>`),"Aucune ligne retenue.")}
        ${controleAchats.length?`
        <h4>Déductions à contrôler sur justificatif</h4>
        <p>Confirmez la réception de la facture, l’exigibilité chez le fournisseur et le montant déductible. Le contrôle est enregistré dans la préparation du dossier et reprend la ligne à la date confirmée.</p>
        ${table(["Date comptable","Pièce","Compte","TVA","Déduction","Action"],controleAchats.map(l=>`<tr>
          ${cell(date(l.date))}${cell(l.reference||l.numero)}${cell(l.compte)}${money(l.montant_centimes)}
          ${cell(l.confirmation_achat?[date(l.confirmation_achat.date),l.confirmation_achat.preuve].join(" · "):"À vérifier")}
          <td>${action(l.confirmation_achat?"Modifier le contrôle…":"Contrôler la déduction…","cp-decl-tva-achat",l.ligne_id)}</td></tr>`),"")}`:""}
        <h4>Achats de services et pièces mixtes · exigibilité à contrôler</h4>
        <p>Ces lignes ne sont pas incluses automatiquement. Pour les prestations d’un fournisseur à l’encaissement, attendre l’exigibilité et un justificatif permettant la déduction. Si le fournisseur applique les débits, une facture impayée peut déjà ouvrir un droit à déduction : vérifier la mention et le justificatif.</p>
        ${t.achats_service_a_verifier.length?action("Cocher les services non réglés…","cp-decl-tva-revue"):""}
        ${table(["Date","Pièce","Compte","TVA de la pièce","État du contrôle"],t.achats_service_a_verifier.map(l=>`<tr>
          ${cell(date(l.date))}${cell([l.numero,l.reference].filter(Boolean).join(" · "))}
          ${cell(l.compte)}${money(l.montant_centimes)}${cell(enAttente.has(l.ligne_id)?"Non réglé · à reporter"
          :l.paiement_partiel_ou_total_a_verifier?"Règlement(s) repéré(s) · vérifier les montants":"Aucun règlement rapproché retrouvé")}</tr>`),
          "Aucune ligne de service identifiable avec une pièce source et un compte 4456. Vérifiez aussi les achats sans pièce liée.")}
        <h3>${esc(ligneTva(m,"taxes","Taxes assimilées"))}</h3>
        <p>Reporter le total contrôlé séparément ${t.format==="ca3"?"depuis l’annexe 3310-A":"dans les cases applicables de l’imprimé"} ; pas de déduction sur le crédit de TVA.
        ${link("Formulaire et notices des taxes",m?.assimil||sources.tva)}</p>
        ${m?action("Renseigner les reports et taxes vérifiés…","cp-decl-tva-simulation"):""}
        <h3>${t.format==="ca12"?"III · TVA nette et décompte final":"TVA due ou crédit de TVA"}</h3>
        ${table(["Repère","Sous-total rapproché","Simulation avec saisie manuelle"],[
          ["brute","TVA brute",retenues.some(l=>l.nature==="collectee")?t.totaux.collectee_centimes:null,simulation?.brute],
          ["credit_precedent","Crédit antérieur",null,h?.montants.credit_precedent],
          ["deductible","TVA déductible",retenues.some(l=>l.nature==="deductible")?t.totaux.deductible_centimes:null,simulation?.ded],
          ["due","TVA due",retenues.length?Math.max(0,t.totaux.solde_centimes):null,simulation?.due],
          ["credit","Crédit de TVA",retenues.length?Math.max(0,-t.totaux.solde_centimes):null,simulation?.credit],
          ...(t.format==="ca12"?[["acomptes","Acomptes payés ou restant dus",null,h?.montants.acomptes],["solde","Solde dû avant décompte final",null,simulation?.net],
             ["excedent","Excédent de versement",null,simulation?.excedent],
             ["excedentaire","Solde excédentaire",null,simulation?.excedentaire]]:[]),
          ["taxes","Taxes assimilées",null,h?.montants.taxes],
          ["payer","Total indicatif à payer (hors autres imputations et régularisations)",null,simulation?.payer],
        ].map(([k,label,v,sim])=>`<tr>${cell(ligneTva(m,k,label))}${cell(valeurTva(v))}${cell(valeurTva(sim))}</tr>`),"Préparation incomplète.")}
        ${h?`<p class="caption">Justification de la saisie manuelle : ${esc(h.preuve)}.</p>`:""}
        ${h||ventilations.length||enAttente.size?'<p class="caption">Saisies et coches de contrôle non enregistrées : imprimer cette feuille avant de quitter.</p>':""}
        <h3>Écritures et contrôles</h3>
        ${table(["Date","Journal","N° / Référence","Compte","Taux","Base HT","TVA","Contrôle"],t.lignes.map(l=>`<tr>
          ${cell(date(l.date))}${cell(l.journal)}<td>${lienJournal(t,l.ecriture_id,[l.numero,l.reference].filter(Boolean).join(" · "),
            l.origine==="encaissement"?"":l.ligne_id)}</td>
          ${cell(l.compte)}${cell(l.taux_centiemes?l.taux_centiemes/100+" %":"—")}${cell(valeurTva(l.base_centimes))}
          ${l.montant_centimes==null?cell("—"):money(l.montant_centimes)}${cell(l.motif||l.statut)}</tr>`),
          "Aucune ligne à afficher. Vérifiez la couverture du journal et de la période.")}
        ${t.limites.map(x=>`<p class="caption">${esc(x)}</p>`).join("")}</section>
      ${calendrier(r,"tva")}</div>`;
  }
  function ca(r) {
    const data=r.continuite;
    if(!data)return "";
    const rows=data.series.flatMap(s=>[
      ...s.trous.map(x=>[s,"Numéro absent du périmètre",x.debut===x.fin?""+x.debut:x.debut+" à "+x.fin,x.avant+" → "+x.apres]),
      ...s.doublons.map(x=>[s,"Numéro en double",""+x.n,x.pieces.map(y=>y.reference+" ("+date(y.date)+")").join(" · ")]),
      ...s.chronologie.map(x=>[s,"Rupture chronologique",x.apres,date(x.date_apres)+" avant "+x.avant+" ("+date(x.date_avant)+")"])
    ]).map(([s,m,id,note])=>`<tr>${cell(s.source+" · "+s.serie)}${cell(m)}${cell(id)}${cell(note)}</tr>`);
    rows.push(...data.autres.map(x=>`<tr>${cell(x.source)}${cell(x.motif)}${cell(x.reference||"—")}${cell(x.date?date(x.date):"—")}</tr>`));
    return title("Contrôle du CA · numéros de facture","Repérer les trous, les doublons et les dates qui reculent, sans renuméroter.")+nav(r)+
      `<section class="card gestion-card"><p>Solution Plus : pièces de vente validées. Indy : références présentes au brouillard ou au journal des ventes, pas un export complet d’Indy. Une absence dans ce périmètre ne prouve pas qu’une facture a été émise.</p>
      ${table(["Source","Série","Pièces retrouvées","Premier n°","Dernier n°"],data.series.map(s=>`<tr>${cell(s.source)}${cell(s.serie)}${cell(s.nombre)}${cell(s.premier)}${cell(s.dernier)}</tr>`),"Aucune série reconnue dans le dossier.")}
      <h2>Numéros et dates à contrôler</h2>
      ${table(["Série","Contrôle","Numéro ou référence","Pièces voisines / détail"],rows,"Aucune anomalie repérée entre les références observées.")}
      <p class="caption">Seuls les écarts entre le premier et le dernier numéro observés sont vérifiables. Rapprocher ces résultats avec le journal émetteur ; le contrôle de série ne calcule pas le CA encaissé.</p></section>`;
  }
  function render(view,r) {
    if(!r) return null;
    if(view==="declarations-controle-ca") return ca(r);
    const kind=keyOf(view);
    if(view==="declarations-parametres") return title("Paramètres déclaratifs","Réglages propres à ce dossier, sans effet sur les factures.",
        action("Choisir les rubriques…","cp-decl-config","","primary"))+nav(r)+
        `<section class="card gestion-card"><p><strong>Rubriques affichées :</strong> ${esc(r.config.rubriques.map(k=>r.rubriques[k]).join(", ")||"Aucune")}</p>
        <p><strong>TVA :</strong> ${esc(r.formats[r.config.tva_format]||"À confirmer")}</p>
        <p><strong>Exigibilité des prestations :</strong> ${esc(r.exigibilites_tva[r.config.tva_exigibilite]||"À confirmer")}</p></section>`;
    if(view==="declarations") return title("Déclarations","Préparation, contrôles et échéances du dossier.")+nav(r)+
      `<div class="stack"><div class="row-actions">${action("Ajouter une échéance","cp-decl-echeance")}</div>${calendrier(r)}</div>`;
    if(!r.config.rubriques.includes(kind)) return title(r.rubriques[kind]||"Déclarations","Rubrique désactivée pour ce dossier.")+nav(r);
    if(kind==="urssaf") return nav(r)+micro.render(r.micro)+cotisations.render("cotisations",r.suivi);
    if(kind==="tva") return tva(r);
    const detail=kind==="is"?
      "Préparer séparément la déclaration de résultats et le suivi des acomptes et du solde si le dossier est concerné.":
      "Vérifier les véhicules et périodes d’affectation, les taxes CO₂ et polluants et les exonérations. Les anciennes règles TVS ne sont pas reprises automatiquement.";
    return title(r.rubriques[kind],"Aide et suivi, sans calcul automatique.",link("Consulter la source officielle",sources[kind]))+
      nav(r)+`<section class="card gestion-card"><p>${esc(detail)}</p>
      ${action("Ajouter une échéance","cp-decl-echeance")}${calendrier(r,kind)}</section>`;
  }
  function champsExigibilite(r) {
    return opts("tva_exigibilite","TVA des prestations de services",Object.entries(r.exigibilites_tva),r.config.tva_exigibilite)+
      input("debits_confirmes_depuis","Début de l’option sur les débits",r.config.debits_confirmes_depuis,"date")+
      input("encaissements_depuis","Retour aux encaissements après une option (facultatif)",r.config.encaissements_depuis,"date")+
      '<p class="caption">En cas de retour aux encaissements, renseignez les deux dates d’effet pour conserver l’ancienne période sur les débits. Laissez les dates vides quand les encaissements s’appliquent à tout l’historique.</p>';
  }
  function act(name,key,view,r) {
    if(!r) return;
    if(view==="declarations-urssaf"&&name.startsWith("cp-decl-micro-")) return micro.act(name,r.micro);
    if(view==="declarations-urssaf"&&name.startsWith("cp-suivi-")) return cotisations.act(name,key,"cotisations",r.suivi);
    if(name==="cp-decl-balance"&&r.tva){
      const scope=r.tva.controle_balance.filtres[Number(key)];
      if(scope)return ouvrirBalance(scope);
    }
    if(name==="cp-decl-exigibilite") return form("Exigibilité de la TVA",
      champsExigibilite(r)+
      '<p class="caption">Sur les débits, les prestations éligibles remontent du journal des ventes. Sur les encaissements, la TVA des prestations remonte des règlements clients validés en banque ou en caisse.</p>',
      async f=>{
        const out=await configuration("declarations-compta",{...r.config,...f,revision:r.revision});
        await refresh(out.message);
      });
    if(name==="cp-decl-config") return form("Paramètres des déclarations",
      Object.entries(r.rubriques).map(([k,label])=>`<label class="check">
        <input type="checkbox" name="${k}" ${r.config.rubriques.includes(k)?"checked":""}>${esc(label)}</label>`).join("")+
      opts("tva_format","Format de préparation TVA",Object.entries(r.formats),r.config.tva_format)+
      champsExigibilite(r),async f=>{
        const out=await configuration("declarations-compta",{revision:r.revision,
          rubriques:Object.keys(r.rubriques).filter(k=>f[k]==="on"),
          tva_format:f.tva_format,tva_exigibilite:f.tva_exigibilite,debits_confirmes_depuis:f.debits_confirmes_depuis,
          encaissements_depuis:f.encaissements_depuis});
        await refresh(out.message);
      });
    if(name==="cp-decl-periode")return form("Période de préparation TVA",
      input("debut","Du",r.tva?.debut||r.exercice.debut,"date","required")+
      input("fin","Au",r.tva?.fin||r.exercice.fin,"date","required"),async f=>{
        if(f.fin<f.debut) throw Error("La fin de période doit suivre le début.");
        period=f;revueTva={};hypotheseTva=null;encaissementsTva={};await refresh("Préparation TVA actualisée.");
      },"Préparer");
    if(name==="cp-decl-tva-achat"&&r.tva) {
      const t=r.tva;
      const ligne=t.lignes.find(l=>l.ligne_id===key&&l.controle_achat);
      if(!ligne)return;
      const controle=ligne.confirmation_achat;
      const scope={debut:t.debut,fin:t.fin,ligne_id:key,revision:t.revision_controles,empreinte:ligne.controle_achat.empreinte};
      return form("Contrôler la déduction",
        `<p>${esc(ligne.reference||ligne.numero)} · ${euro(ligne.montant_centimes)} de TVA comptabilisée.
          ${ligne.controle_achat.reception?"Facture reçue le "+esc(date(ligne.controle_achat.reception))+".":""}</p>
          <p>Reprenez une ligne entière et sa date de déduction vérifiée. Une facture de services peut exiger un contrôle du paiement ou de l’option sur les débits du fournisseur. Une déduction partielle reste à traiter séparément.</p>`+
        input("date","Date de déduction vérifiée",controle?.date||"","date")+
        input("preuve","Référence du justificatif",controle?.preuve||"","text",'maxlength="180"')+
        '<label class="check"><input name="confirm" type="checkbox">J’ai le justificatif et je confirme que toute cette ligne est déductible à la date saisie, sans déclaration antérieure.</label>'+
        (controle?'<label class="check"><input name="retirer" type="checkbox">Retirer ce contrôle de la préparation</label>':""),
        async f=>{
          const out=await api("controler-tva-achat",{...scope,date:f.date,preuve:f.preuve,
            confirme:f.confirm==="on",retirer:f.retirer==="on"});
          await refresh(out.message);
        },"Enregistrer le contrôle");
    }
    if(name==="cp-decl-tva-revue"&&r.tva) {
      const t=r.tva, cle=CLE_TVA(t), lignes=t.achats_service_a_verifier;
      const garder=f=>{revueTva={[cle]:lignes.filter((_,i)=>f["ligne_"+i]==="on").map(l=>l.ligne_id)};};
      form("Services non réglés à reporter",
        '<p>Cochez les lignes après avoir vérifié la facture et le règlement. Les coches sont conservées pendant la session.</p>'+
        lignes.map((l,i)=>`<div class="tva-revue-ligne">
          <label class="check"><input type="checkbox" name="ligne_${i}" ${(revueTva[cle]||[]).includes(l.ligne_id)?"checked":""}>
            <span><strong>${esc(l.libelle||l.piece||l.numero)}</strong>
              <small class="caption">${esc([date(l.date),l.reference,l.compte,euro(l.montant_centimes)].join(" · "))}</small></span>
          </label>
          ${l.fournisseur?`<a class="tva-fiche-fournisseur" href="#gestion/tiers-${encodeURIComponent(l.fournisseur.id)}">${esc(l.fournisseur.nom)}</a>`:
            '<span class="caption">Fiche fournisseur indisponible</span>'}
        </div>`).join(""),
        async f=>{garder(f);await refresh("Contrôle des services actualisé.");},
        "Afficher le contrôle");
      const dialog=document.querySelector("#formulaire");
      const saisie=dialog.querySelector("form");
      for(const lien of saisie.querySelectorAll(".tva-fiche-fournisseur")){
        lien.addEventListener("click",event=>{
          if(event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return;
          garder(Object.fromEntries(new FormData(saisie)));
          dialog.close();
        });
      }
      return;
    }
    if(name==="cp-decl-tva-encaissement-retirer"&&r.tva) {
      const cle=CLE_TVA(r.tva);
      if(encaissementsTva[cle])delete encaissementsTva[cle][key];
      return refresh("Ventilation retirée de la simulation uniquement.");
    }
    if(name==="cp-decl-tva-encaissement"&&r.tva) {
      const t=r.tva, cle=CLE_TVA(t), row=t.encaissements_a_ventiler.find(l=>l.id===key);
      if(!row||t.exigibilite!=="encaissements")return;
      const avant=encaissementsTva[cle]?.[key];
      const euros=x=>x==null?"":(x/100).toFixed(2);
      return form("Ventiler un règlement rapproché",
        `<p>${esc([date(row.date),row.reglement,row.piece].join(" · "))} · ${euro(row.montant_centimes)} TTC.
          Le détail documenté de la ventilation est à saisir, y compris le TTC non retenu : biens déjà déclarés, montants non taxés ou autre part à justifier.</p>`+
        row.groupes.map(({taux})=>input("base_"+taux,"HT exigible à "+(taux/100)+" %",euros(avant?.groupes.find(x=>x.taux===taux)?.base),
                                         "text",'inputmode="decimal" maxlength="13"')).join("")+
        input("hors","Part TTC non retenue pour ce règlement",euros(avant?.hors),"text",'inputmode="decimal" maxlength="13"')+
        input("preuve","Référence du détail de règlement et de l’imputation (obligatoire)",avant?.preuve||"","text",'required maxlength="180"')+
        '<label class="check"><input type="checkbox" name="confirm" required>Je confirme l’affectation des montants et l’absence de déclaration antérieure pour la part taxable saisie.</label>',
        async f=>{
          if(f.confirm!=="on"||!String(f.preuve||"").trim())throw Error("La justification et la confirmation de non-duplication sont requises.");
          const hors=numeroTva(f.hors,"TTC non retenu")||0;
          const memeFacture=Object.values(encaissementsTva[cle]||{}).filter(x=>x.id!==key&&x.document_id===row.document_id);
          const groupes=row.groupes.map(g=>{
            const base=numeroTva(f["base_"+g.taux],"HT taxable")||0;
            const tva=Math.floor((base*g.taux+5000)/10000);
            const precedent=memeFacture.flatMap(x=>x.groupes).filter(x=>x.taux===g.taux);
            if(base+precedent.reduce((a,x)=>a+x.base,0)>g.base_max_centimes||
               tva+precedent.reduce((a,x)=>a+x.tva,0)>g.tva_max_centimes)
              throw Error("Le cumul pour ce taux dépasse les montants de la facture.");
            return {taux:g.taux,base,tva};
          });
          if(!groupes.some(g=>g.base>0))throw Error("Indiquez au moins une base exigible, ou ne reprenez pas ce règlement.");
          if(hors+groupes.reduce((a,g)=>a+g.base+g.tva,0)!==row.montant_centimes)
            throw Error("Le HT, la TVA et la part TTC non retenue doivent reconstituer le règlement au centime.");
          encaissementsTva={[cle]:{...encaissementsTva[cle],[key]:{...row,groupes,hors,preuve:f.preuve.trim()}}};
          await refresh("Ventilation reprise uniquement dans la simulation.");
        },"Inclure dans la simulation");
    }
    if(name==="cp-decl-tva-simulation"&&r.tva?.modele) {
      const t=r.tva, cle=CLE_TVA(t);
      const anciens=hypotheseTva?.cle===cle?hypotheseTva:null;
      const fields=MANUELS_TVA.filter(([k])=>t.format==="ca3"||!["acquisitions","dont_acquisitions"].includes(k));
      if(t.format==="ca12")fields.push(["acomptes","Acomptes CA12 effectivement payés et/ou restant dus (ligne 30)"]);
      return form("Saisie manuelle · simulation non déclarative",
        '<p>Saisissez uniquement des éléments vérifiés, qui ne figurent pas déjà dans la TVA rapprochée. Les champs laissés vides restent non renseignés. Les montants ne sont pas enregistrés.</p>'+
        fields.map(([k,label])=>input(k,label,anciens?.montants[k]==null?"":(anciens.montants[k]/100).toFixed(2),"text",'inputmode="decimal" maxlength="13"')).join("")+
        input("preuve","Référence du rapprochement / justificatif",anciens?.preuve||"","text",'required maxlength="180"'),
        async f=>{
          const montants=Object.fromEntries(fields.map(([k,label])=>[k,numeroTva(f[k],label)]));
          if((montants.dont_acquisitions||0)>0&&!(montants.acquisitions>0))throw Error("Renseignez aussi la base HT des acquisitions intracommunautaires.");
          if((montants.taxe_services_achats||0)>0&&!(montants.services_achats>0))throw Error("Renseignez aussi la base HT des services achetés.");
          if((montants.deduction_intra||0)>(montants.dont_acquisitions||0)+(montants.taxe_services_achats||0))
            throw Error("La part déductible ne peut pas dépasser la TVA brute autoliquidée saisie pour ces opérations.");
          if(!String(f.preuve||"").trim())throw Error("Renseignez le justificatif de ce rapprochement.");
          hypotheseTva={cle,montants,preuve:f.preuve.trim()};await refresh("Simulation actualisée, sans enregistrement ni dépôt.");
        },"Calculer la simulation");
    }
    if(name==="cp-decl-echeance") {
      const current=r.echeances.find(e=>e.id===key)||{};
      const nature=current.nature||keyOf(view);
      const choices=Object.entries(r.rubriques).filter(([k])=>r.config.rubriques.includes(k)||current.nature===k);
      return form(key?"Modifier l’échéance":"Nouvelle échéance déclarative",
        opts("nature","Rubrique",choices,nature,"Autre / non classée")+
        input("label","Intitulé",current.label||r.rubriques[nature],"text",'required maxlength="180"')+
        input("period","Période ou exercice",current.period,"text",'maxlength="180"')+
        input("date","Échéance",current.date,"date","required")+
        input("preuve","Référence du justificatif de dépôt",current.preuve,"text",'maxlength="180"')+
        `<label class="check"><input name="done" type="checkbox" ${current.done?"checked":""}>Dépôt effectué en dehors de Solution Plus</label>`,
        async f=>{const out=await configuration("declaration",{...f,id:current.id,revision:r.revision,done:f.done==="on"});
          await refresh(out.message);});
    }
  }
  return {views,load,render,act};
}
