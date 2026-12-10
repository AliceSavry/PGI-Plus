
export function suivisCompta({esc,euro,date,title,action,link,table,form,notify,opts,input,cell,money,refresh,api}) {
  const views=["immobilisations","emprunts","cotisations"];
  const day=()=>new Date().toLocaleDateString("sv-SE");
  const grid=parts=>`<div class="gestion-fields">${parts.join("")}</div>`;
  const txt=(key,label,value,req=false,max=180)=>input(key,label,value,"text",(req?"required ":"")+"maxlength="+max);
  const dt=(key,label,value,req=false)=>input(key,label,value,"date",req?"required":"");
  const num=(key,label,value,step,attr="")=>input(key,label,value,"number",`step="${step}" ${attr}`);
  const from=c=>c==null?"":c/100;
  const eur=(key,label,c,req=false,signed=false)=>num(key,label,from(c),"0.01",(signed?"":'min="0" ')+(req?"required":""));
  const textarea=(key,label,value,max=1200)=>`<label class="gestion-field">${esc(label)}
    <textarea name="${key}" rows="3" maxlength="${max}">${esc(value||"")}</textarea></label>`;
  const moneyOrDash=n=>n==null?cell("—"):money(n);
  function cents(value) {
    const s=String(value??"").trim().replace(",",".");
    if(!s) return null;
    if(!/^-?\d{1,12}(?:\.\d{1,2})?$/.test(s)) throw Error("Saisissez un montant avec deux décimales au maximum.");
    const [ent,dec=""]=s.replace(/^-/,"").split(".");
    const n=(Number(ent)*100+Number(dec.padEnd(2,"0")))*(s.startsWith("-")?-1:1);
    if(!Number.isSafeInteger(n)) throw Error("Montant trop élevé.");
    return n;
  }
  const limits=a=>(Array.isArray(a)?a:a?[a]:[]).map(t=>`<p class="caption">${esc(t)}</p>`).join("");
  const card=(heading,body)=>`<section class="card gestion-card"><div class="card-head"><h2>${heading}</h2></div>${body}</section>`;
  const detail=(name,body,open=false)=>`<details class="card gestion-card" ${open?"open":""}>
    <summary>${esc(name)}</summary>${body}</details>`;
  const post=async(route,payload)=>{const a=await api(route,payload);await refresh(a.message);};
  function lienAcquisition(a) {
    const e=a.ecriture_liee;
    if(!e) return "—";
    const label=e.numero||[e.journal,e.reference].filter(Boolean).join(" · ")||"Brouillard";
    const entry=e.statut==="validee"
      ?link("Écriture "+esc(label),"#compta/journaux-piece-"+encodeURIComponent(JSON.stringify([e.livre,e.id])))
      :e.statut==="brouillard"?link("Brouillard "+esc(label),"#compta/saisie-compta"):"Brouillard retiré";
    const rectification=e.contrepassation?`<p class="caption">Écriture contrepassée : ${esc(e.contrepassation.numero)}.</p>`:"";
    const originals=(e.gedon_versions||[]).filter(pin=>/^[a-f0-9]{64}$/.test(pin)).map((pin,i)=>
      `<a class="button" href="api/gedon/original?${new URLSearchParams({id:pin})}" target="_blank" rel="noopener noreferrer">Justificatif ${i+1} · GED&amp;ON</a>`);
    return `<div class="row-actions">${entry}${originals.join("")}</div>${rectification}`;
  }
  function renderImm(r) {
    const rows=r.fiches.map(a=>`<tr>${cell(a.libelle)}${cell(a.reference||"—")}${cell(date(a.date_service))}${money(a.cout_centimes)}
      ${money(a.dotation_exercice_centimes)}${money(a.vnc_fin_exercice_centimes)}
      ${cell(a.archivee?"Archivée":a.ecriture_liee?.statut==="brouillard"?"Au brouillard":a.non_amortissable?"Sans amortissement":"Active")}
      <td>${lienAcquisition(a)}</td>
      <td>${(a.archivee?"":action("Modifier","cp-suivi-im-edit",a.id))}${action(a.archivee?"Restaurer":"Archiver…","cp-suivi-im-archive",a.id)}</td></tr>`);
    const plans=r.fiches.filter(a=>!a.archivee).map(a=>detail(a.libelle+" · plan d’amortissement",
      table(["Période","Dotation","Cumul","Valeur nette"],a.plan.map(l=>`<tr>
      ${cell(date(l.debut)+" → "+date(l.fin))}${money(l.dotation_centimes)}
      ${money(l.cumul_centimes)}${money(l.vnc_centimes)}</tr>`),"Aucune dotation.")));
    return title("Immobilisations","Amortissement linéaire comptable · exercice du "+date(r.exercice.debut)+" au "+date(r.exercice.fin),
      action("Nouvelle immobilisation","cp-suivi-im-edit","","primary"))+`<div class="stack">
       <p class="caption">Plan de suivi, sans écriture de dotation automatique. Les acquisitions au brouillard restent provisoires ; leur plan est indicatif, pas comptabilisé.</p>
       ${table(["Immobilisation","Référence","Mise en service","Coût","Dotation de l’exercice","VNC fin d’exercice","État","Écriture et justificatif","Actions"],rows,
       "Aucune immobilisation enregistrée.")}${plans.join("")}</div>`;
  }
  function renderLoans(r) {
    const rows=r.emprunts.map(a=>`<tr>${cell(a.libelle)}${cell(a.preteur||"—")}${money(a.capital)}
      ${cell(a.taux+" %")}${money(a.total_interets)}${money(a.capital_restant_suivi)}${cell(a.archive?"Archivé":"Actif")}
      <td>${(a.archive?"":action("Modifier","cp-suivi-em-edit",a.id))}${action(a.archive?"Restaurer":"Archiver…","cp-suivi-em-archive",a.id)}</td></tr>`);
    const schedules=r.emprunts.filter(a=>!a.archive).map(a=>detail(a.libelle+" · échéancier",
      table(["N°","Date","Échéance","Capital","Intérêts","Capital restant théorique","Pointage"],a.echeancier.map(x=>`<tr>
        ${cell(x.numero)}${cell(date(x.date))}${money(x.echeance)}${money(x.capital)}${money(x.interets)}${money(x.reste)}
        <td>${x.regle_le?`<span>Réglée le ${esc(date(x.regle_le))}</span>`:""}
        ${action(x.regle_le?"Annuler le pointage…":"Marquer comme réglée…","cp-suivi-em-point",JSON.stringify([a.id,x.numero]))}</td></tr>`),
        "Aucune échéance.")));
    return title("Emprunts","Échéanciers mensuels à taux fixe et suivi des règlements",
      action("Nouvel emprunt","cp-suivi-em-edit","","primary"))+`<div class="stack">${limits(r.limites)}
      <p class="caption">Le pointage est un repère de suivi. Il ne crée ni paiement ni écriture. Rapprochez le plan avec l’échéancier du prêteur.</p>
      ${table(["Emprunt","Prêteur","Capital","Taux","Intérêts prévus","Capital restant selon pointages","État","Actions"],rows,"Aucun emprunt enregistré.")}
      ${schedules.join("")}</div>`;
  }
  function renderCot(r) {
    const rows=r.periodes.map(a=>`<tr><td>${(a.archive?esc(a.libelle):action(esc(a.libelle),"cp-suivi-co-edit",a.id))}</td>
      ${cell(r.aide?.[a.regime]?.libelle||a.regime)}${cell(date(a.debut)+" → "+date(a.fin))}${cell(date(a.echeance))}
      ${moneyOrDash(a.base_attendue)}${moneyOrDash(a.base_declaree)}${moneyOrDash(a.ecart_base)}
      ${moneyOrDash(a.appele)}${moneyOrDash(a.paye)}${moneyOrDash(a.solde)}${cell(a.archive?"Archivée":a.statut)}
      <td>${action(a.archive?"Restaurer":"Archiver…","cp-suivi-co-archive",a.id)}</td></tr>`);
    const help=Object.values(r.aide||{}).map(a=>detail(a.libelle,
      `<ol>${a.etapes.map(l=>`<li>${esc(l)}</li>`).join("")}</ol>
       ${a.lien&&/^https:\/\//.test(a.lien)?link("Consulter la source officielle",a.lien):""}`));
    return title("URSSAF du dirigeant","Vérifier les cotisations par régime et période ; le suivi employeur reste distinct.",
      action("Nouvelle période","cp-suivi-co-edit","","primary"))+`<div class="stack">${limits(r.limites)}
      ${table(["Suivi","Régime","Période","Échéance","Base attendue","Base déclarée","Écart de base","Appelé","Payé","Solde","État","Actions"],rows,
      "Aucune période enregistrée.")}${card("Aide à la déclaration",help.join(""))}</div>`;
  }
  function editImm(r,a) {
    const attached=["brouillard","validee"].includes(a.ecriture_liee?.statut);
    form(a.id?"Modifier l’immobilisation":"Nouvelle immobilisation",grid([
      txt("libelle","Libellé",a.libelle,true),txt("reference","Référence de la pièce",a.reference),
      dt("date_acquisition","Acquisition",a.date_acquisition||day(),true),dt("date_service","Mise en service",a.date_service||day()),
      opts("mode_amortissement","Amortissement",[["lineaire","Linéaire"],["sans","Suivi sans amortissement"]],a.non_amortissable?"sans":"lineaire"),
      attached?input("cout_centimes","Coût d’entrée lié (€)",from(a.cout_centimes),"number","readonly"):eur("cout_centimes","Coût d’entrée (€)",a.cout_centimes,true),eur("residuel_centimes","Valeur résiduelle (€)",a.residuel_centimes),
      num("duree_mois","Durée (mois)",a.duree_mois||"",1,'min="1" max="600"'),
      attached?input("compte_immobilisation","Compte immobilisation lié",a.compte_immobilisation,"text","readonly"):
        txt("compte_immobilisation","Compte immobilisation",a.compte_immobilisation,false,15),
      txt("compte_amortissement","Compte amortissement",a.compte_amortissement,false,15),
      txt("compte_dotation","Compte dotation",a.compte_dotation,false,15),attached?"":txt("source_piece_id","Identifiant d’une pièce d’achat (facultatif)",a.source_piece_id,false,60)
    ])+textarea("notes","Notes",a.notes),f=>post("enregistrer-immobilisation",{...f,revision:r.revision,id:a.id,
       cout_centimes:cents(f.cout_centimes),residuel_centimes:cents(f.residuel_centimes)??0,duree_mois:Number(f.duree_mois),
       non_amortissable:f.mode_amortissement==="sans"}));
    const editor=document.querySelector("#action-form"), mode=editor.elements.mode_amortissement;
    const sync=()=>{
      const active=mode.value==="lineaire";
      editor.elements.date_service.required=active;
      for(const field of ["duree_mois","residuel_centimes","compte_amortissement","compte_dotation"]) {
        editor.elements[field].disabled=!active;
        editor.elements[field].closest("label").hidden=!active;
      }
      editor.elements.duree_mois.required=active;
    };
    mode.addEventListener("change",sync);sync();
  }
  function editLoan(r,a) {
    return form(a.id?"Modifier l’emprunt":"Nouvel emprunt",grid([
      txt("libelle","Libellé",a.libelle,true),txt("preteur","Prêteur",a.preteur),txt("reference","Référence du contrat",a.reference),
      eur("capital","Capital emprunté (€)",a.capital,true),
      num("taux","Taux annuel nominal (%)",a.taux??0,0.0001,'required min="0"'),
      num("duree","Durée (mois)",a.duree,1,'required min="1" max="600"'),
      dt("premiere_echeance","Première échéance",a.premiere_echeance||day(),true)
    ])+textarea("notes","Notes",a.notes),f=>post("enregistrer-emprunt",{...f,revision:r.revision,id:a.id,capital:cents(f.capital),duree:Number(f.duree)}));
  }
  function editCot(r,a) {
    return form(a.id?"Modifier le suivi de cotisations":"Nouvelle période de cotisations",grid([
      txt("libelle","Libellé de la période",a.libelle,true),opts("regime","Régime",Object.entries(r.aide).map(([k,v])=>[k,v.libelle]),a.regime||"autre"),
      dt("debut","Du",a.debut,true),dt("fin","Au",a.fin,true),dt("echeance","Échéance",a.echeance),dt("declare_le","Déclarée le",a.declare_le),
      eur("base_attendue","Base attendue (€)",a.base_attendue,false,true),eur("base_declaree","Base déclarée (€)",a.base_declaree,false,true),
      eur("appele","Cotisations appelées (€)",a.appele),eur("paye","Cotisations payées (€)",a.paye),txt("reference","Référence Urssaf / justificatif",a.reference)
    ])+textarea("notes","Notes",a.notes)+'<p class="caption">Laissez vide si le montant est inconnu ; 0 signifie un montant vérifié à zéro.</p>',f=>
      post("enregistrer-cotisation",{...f,revision:r.revision,id:a.id,...Object.fromEntries(
        ["base_attendue","base_declaree","appele","paye"].map(k=>[k,cents(f[k])]))}));
  }
  function act(name,key,view,r) {
    if(!r) return;
    if(name==="cp-suivi-em-point") {
      const [id,numero]=JSON.parse(key);
      const loan=r.emprunts.find(e=>e.id===id);
      const row=loan?.echeancier.find(x=>x.numero===numero);
      if(!row)return;
      if(row.regle_le) return form("Annuler le pointage de l’échéance",'<p>Le suivi sera modifié, pas la comptabilité.</p>',
        ()=>post("depointer-echeance-emprunt",{revision:r.revision,id,numero}),"Annuler le pointage");
      return form("Marquer une échéance comme réglée",dt("regle_le","Date du règlement",day(),true),
        f=>post("pointer-echeance-emprunt",{revision:r.revision,id,numero,regle_le:f.regle_le}),"Enregistrer le pointage");
    }
    const items=view==="immobilisations"?r.fiches:view==="emprunts"?r.emprunts:r.periodes;
    const item=key?items.find(x=>x.id===key):{};
    if(!item) return;
    if(name==="cp-suivi-im-edit") return editImm(r,item);
    if(name==="cp-suivi-em-edit") return editLoan(r,item);
    if(name==="cp-suivi-co-edit") return editCot(r,item);
    const archived=item.archivee||item.archive;
    const route=view==="immobilisations"?(archived?"restaurer":"archiver")+"-immobilisation":
      (archived?"reactiver":"archiver")+(view==="emprunts"?"-emprunt":"-cotisation");
    return form(archived?"Restaurer la fiche":"Archiver la fiche",
      '<p>La fiche et son historique sont conservés. Aucun mouvement comptable ne sera créé.</p>',
      ()=>post(route,{revision:r.revision,id:item.id}),archived?"Restaurer":"Archiver");
  }
  const load=view=>api(view);
  const render=(view,data)=>!data?null:view==="immobilisations"?renderImm(data):view==="emprunts"?renderLoans(data):renderCot(data);
  return {views,load,render,act};
}
