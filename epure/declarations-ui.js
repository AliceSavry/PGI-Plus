import {microUI} from "./micro-urssaf-ui.js";

const sources={
  tva:"https://www.impots.gouv.fr/formulaire/3310-ca3-sd/tva-et-taxes-assimilees-regime-du-reel-normal-mini-reel",
  is:"https://www.impots.gouv.fr/professionnel/imposition-des-resultats",
  vehicules:"https://www.impots.gouv.fr/professionnel/questions/comment-declarer-et-payer-ma-taxe-sur-les-vehicules-de-societes-tvs",
  espace:"https://www.impots.gouv.fr/professionnel"
};
const views=["declarations","declarations-controle-ca","declarations-parametres","declarations-urssaf","declarations-tva","declarations-is","declarations-vehicules"];
export function declarationsUI({esc,euro,date,title,action,link,table,form,notify,opts,input,cell,money,refresh,cotisations,api,configuration}) {
  let period={};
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
    if(kind==="tva"&&["ca3","indetermine"].includes(r.config.tva_format)) {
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
  function tva(r) {
    const t=r.tva;
    const head=title("Préparation TVA","Feuille de travail CA3. Aucun dépôt, aucun paiement.",
      link("Formulaire et notice",sources.tva)+link("Espace professionnel des impôts",sources.espace));
    if(!["ca3","indetermine"].includes(r.config.tva_format)) return head+nav(r)+
      '<p class="plan-warning">Le régime choisi ne correspond pas à une CA3 habituelle. Le calendrier reste disponible.</p>'+
      '<section class="card gestion-card">'+action("Ajouter une échéance","cp-decl-echeance")+calendrier(r,"tva")+'</section>';
    return head+nav(r)+`<div class="stack">
      ${r.config.tva_format==="indetermine"?'<p class="plan-warning">Régime de TVA non confirmé : cet aperçu ne présume pas que tu dois déposer une CA3.</p>':""}
      <div class="card row-actions">${action("Choisir la période…","cp-decl-periode")}
        ${action("Ajouter une échéance","cp-decl-echeance")}</div>
      ${r.erreurTva?`<p class="plan-warning">${esc(r.erreurTva)}</p>`:""}
      ${t?`<section class="card gestion-card compta-etat" data-compta-etat="tva-prepa">
        <div class="card-head"><h2>Préparation TVA · non déposée</h2>${action("Imprimer la préparation","cp-imprimer-etat","tva-prepa")}</div>
        <p>Du ${esc(date(t.debut))} au ${esc(date(t.fin))} · ${esc(t.libelle_statut)}.</p>
        <p class="caption">Sous-totaux des écritures classées ; hors lignes à contrôler, crédits antérieurs et régularisations non rapprochées. Ce solde n’est pas un montant à déclarer tel quel.</p>
        <div class="task-summary"><div><strong>${euro(t.totaux.collectee_centimes)}</strong><span>TVA collectée classée</span></div>
        <div><strong>${euro(t.totaux.deductible_centimes)}</strong><span>TVA déductible classée</span></div>
        <div><strong>${euro(t.totaux.solde_centimes)}</strong><span>Solde indicatif</span></div></div>
        ${table(["Taux","Base ventes","TVA collectée","Base achats","TVA déductible"],t.par_taux.map(l=>`<tr>
          ${cell(l.taux_centiemes/100+" %")}${money(l.base_collectee_centimes)}${money(l.collectee_centimes)}
          ${money(l.base_deductible_centimes)}${money(l.deductible_centimes)}</tr>`),"Aucun taux calculable dans le périmètre.")}
        <h3>Écritures et contrôles</h3>
        ${table(["Date","Journal","N° / Référence","Compte","TVA","Contrôle"],t.lignes.map(l=>`<tr>
          ${cell(date(l.date))}${cell(l.journal)}${cell([l.numero,l.reference].filter(Boolean).join(" · "))}
          ${cell(l.compte)}${l.montant_centimes==null?cell("—"):money(l.montant_centimes)}${cell(l.motif||l.statut)}</tr>`),
          "Aucune ligne à afficher. Vérifie que le journal et la période sont complets.")}
        ${[...t.alertes,...t.limites].map(x=>`<p class="caption">${esc(x)}</p>`).join("")}</section>`:""}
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
        <p><strong>TVA :</strong> ${esc(r.formats[r.config.tva_format]||"À confirmer")}</p></section>`;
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
  function act(name,key,view,r) {
    if(!r) return;
    if(view==="declarations-urssaf"&&name.startsWith("cp-decl-micro-")) return micro.act(name,r.micro);
    if(view==="declarations-urssaf"&&name.startsWith("cp-suivi-")) return cotisations.act(name,key,"cotisations",r.suivi);
    if(name==="cp-decl-config") return form("Paramètres des déclarations",
      Object.entries(r.rubriques).map(([k,label])=>`<label class="check">
        <input type="checkbox" name="${k}" ${r.config.rubriques.includes(k)?"checked":""}>${esc(label)}</label>`).join("")+
      opts("tva_format","Format de préparation TVA",Object.entries(r.formats),r.config.tva_format)+
      input("debits_confirmes_depuis","Option pour les débits confirmée depuis (facultatif)",r.config.debits_confirmes_depuis,"date")+
      '<p class="caption">Activer une rubrique ne confirme pas ton assujettissement. Pour les prestations concernées, renseigne la date d’option uniquement si elle est réellement confirmée.</p>',async f=>{
        const out=await configuration("declarations-compta",{revision:r.revision,
          rubriques:Object.keys(r.rubriques).filter(k=>f[k]==="on"),
          tva_format:f.tva_format,debits_confirmes_depuis:f.debits_confirmes_depuis});
        await refresh(out.message);
      });
    if(name==="cp-decl-periode")return form("Période de préparation TVA",
      input("debut","Du",r.tva?.debut||r.exercice.debut,"date","required")+
      input("fin","Au",r.tva?.fin||r.exercice.fin,"date","required"),async f=>{
        if(f.fin<f.debut) throw Error("La fin de période doit suivre le début.");
        period=f;await refresh("Préparation TVA actualisée.");
      },"Préparer");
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
