const modes=[["","À renseigner"],["taxe","Appliquer un taux de TVA"],["sans-tva","Sans TVA / non applicable"],["sans-taux","Compte générique · aucun taux par défaut"],["non-deductible","TVA non déductible (montant au coût TTC)"]];
const safe=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
export function tvaCaption(profil) {
  return profil?.mode==="taxe"?(profil.taux/100).toLocaleString("fr-FR")+" %"+(profil.compte?" · "+profil.compte:""):
    modes.find(([v])=>v===profil?.mode)?.[1]||"À renseigner";
}
const prefixTva=side=>side==="purchase"?"44566":side==="sale"?"44571":"";
const eligible=(accounts,side)=>accounts.filter(c=>c.actif&&prefixTva(side)&&String(c.compte).startsWith(prefixTva(side)));
const optionsCompte=(accounts,side,current)=>{
  const choices=eligible(accounts,side);
  const old=side&&current&&!choices.some(c=>c.compte===current);
  const def=side==="purchase"?"445660":"445710";
  return `<option value="">${side?"Compte par défaut du journal ("+def+")":"Sélectionnez un compte de classe 6 ou 7"}</option>`+
    (old?`<option value="${safe(current)}" selected>${safe(current)} · Compte conservé, à contrôler</option>`:"")+
    choices.map(c=>`<option value="${safe(c.compte)}" ${current===c.compte?"selected":""}>${safe(c.compte+" · "+c.libelle)}</option>`).join("");
};
const TAUX_ARTICLE=[["550","5,50 %"],["1000","10 %"],["2000","20 %"]];
export function comptesTvaArticle(accounts,profils={}) {
  const optionsBase=(side,current)=>{
    const prefix=side==="sale"?"7":"6";
    const choices=accounts.filter(c=>c.actif&&new RegExp("^"+prefix+"[0-9]{2,14}$").test(c.compte));
    return '<option value="">Choisir un compte HT</option>'+
      (current&&!choices.some(c=>c.compte===current)?`<option value="${safe(current)}" selected>${safe(current)} · Compte conservé, à contrôler</option>`:"")+
      choices.map(c=>`<option value="${safe(c.compte)}" ${current===c.compte?"selected":""}>${safe(c.compte+" · "+c.libelle)}</option>`).join("");
  };
  return TAUX_ARTICLE.map(([taux,libelle])=>`<details class="gestion-card">
    <summary>Imputations à ${libelle}</summary>
    <div class="gestion-fields">${["sale","purchase"].map(side=>{
      const assigned=profils?.[taux]?.[side]||{};
      const label=side==="sale"?" ventes":" achats";
      return `<fieldset data-tva-article="${side}" data-taux="${taux}"><legend>${label.trim()} à ${libelle}</legend>
        <label class="gestion-field">Compte HT${label}<select name="compte_ht_${side}_${taux}" aria-label="Compte HT${label} ${libelle}">
          ${optionsBase(side,assigned.base)}</select></label>
        <label class="gestion-field">Compte TVA${label}<select name="compte_tva_${side}_${taux}" aria-label="Compte TVA${label} ${libelle}">
          ${optionsCompte(accounts,side,assigned.tva).replace(/^<option value="">[^<]+/, '<option value="">Choisir un compte TVA')}</select></label>
        </fieldset>`;
    }).join("")}</div></details>`).join("");
}
export function lireComptesTvaArticle(fields,initial={}) {
  return Object.fromEntries(TAUX_ARTICLE.map(([taux])=>[taux,Object.fromEntries(["sale","purchase"].flatMap(side=>{
    const base=fields["compte_ht_"+side+"_"+taux],tva=fields["compte_tva_"+side+"_"+taux];
    if(base===undefined||tva===undefined)return [];
    if(!base&&!tva)return initial[taux]?.[side]?[[side,null]]:[];
    if(!base||!tva)throw Error("Choisissez le compte HT et le compte TVA d’une même ligne de taux, ou laissez les deux vides.");
    return [[side,{base,tva}]];
  }))]).filter(([,sides])=>Object.keys(sides).length));
}
export function wireTvaArticle(root) {
  const sync=()=>{
    for(const field of root.querySelectorAll("[data-tva-article]")) {
      field.hidden=!["both",field.dataset.tvaArticle].includes(root.elements.usage.value);
      field.disabled=field.hidden;
    }
  };
  root.elements.usage.addEventListener("change",sync);
  sync();
}
export function profilTvaFields(profil={}) {
  const taux=typeof profil?.taux==="number"&&profil.taux?(profil.taux/100).toFixed(2):"";
  const standard=["20.00","10.00","5.50","2.10"];
  const choice=taux?(standard.includes(taux)?taux:"autre"):"";
  return `<fieldset class="cp-profil-tva" data-tva-profil hidden>
    <legend>TVA par défaut</legend>
    <label class="gestion-field">Traitement TVA<select name="tva_mode" aria-label="Traitement TVA">${modes.map(([v,label])=>
      `<option value="${v}" ${v===(profil?.mode||"")?"selected":""}>${label}</option>`).join("")}</select></label>
    <div class="gestion-fields" data-tva-taux hidden>
      <label class="gestion-field">Taux de TVA<select name="tva_choix" aria-label="Taux de TVA"><option value="">Choisir un taux</option>
       ${[...standard,"autre"].map(v=>`<option value="${v}" ${v===choice?"selected":""}>${v==="autre"?"Autre taux":v.replace(".",",")+" %"}</option>`).join("")}</select></label>
      <label class="gestion-field" data-tva-autre hidden>Autre taux (%)<input type="text" name="tva_libre" inputmode="decimal" maxlength="6" value="${choice==="autre"?safe(taux):""}"></label>
      <label class="gestion-field">Compte de TVA (facultatif)<select name="tva_compte" aria-label="Compte de TVA" data-actuel="${safe(profil?.compte)}"><option value="">Compte de TVA par défaut</option></select></label>
    </div><p class="caption">À défaut de compte choisi, 445660 pour les achats ou 445710 pour les ventes, seulement si le compte est actif. Ce réglage ne détermine pas ton assujettissement.</p>
   </fieldset>`;
}
export const tvaProfileData=f=>({tva_mode:f.tva_mode||"",tva_compte:f.tva_compte||"",
  tva_taux:f.tva_choix==="autre"?f.tva_libre||"":f.tva_choix||""});
export function syncProfilTva(root,code,accounts=[]) {
  const box=root.querySelector("[data-tva-profil]");
  if(!box)return;
  const is67=/^[67]/.test(String(code)), mode=box.querySelector('[name=tva_mode]');
  const side=String(code).startsWith("6")?"purchase":String(code).startsWith("7")?"sale":"";
  const dest=box.querySelector('[name=tva_compte]');
  const signature=JSON.stringify([side,eligible(accounts,side).map(c=>[c.compte,c.libelle])]);
  if(dest.dataset.etat!==signature) {
    const initial=!dest.dataset.etat, previous=dest.value, actuel=dest.dataset.actuel||"";
    const current=initial?actuel:previous;
    const keep=(current.startsWith(prefixTva(side))||current&&current===actuel&&dest.dataset.sens===side)&&side?current:"";
    dest.innerHTML=optionsCompte(accounts,side,keep);
    dest.dataset.etat=signature;dest.dataset.sens=side;
  }
  box.hidden=!is67;
  box.disabled=!is67;
  const nondeduct=mode.querySelector('[value="non-deductible"]');
  nondeduct.hidden=!String(code).startsWith("6");
  nondeduct.disabled=nondeduct.hidden;
  if(nondeduct.hidden&&mode.value==="non-deductible")mode.value="";
  const vat=mode.value==="taxe";
  box.querySelector("[data-tva-taux]").hidden=!vat;
  box.querySelector("[data-tva-autre]").hidden=!vat||box.querySelector('[name=tva_choix]').value!=="autre";
}
export function wireProfilTva(root,code,accounts=[]) {
  const box=root.querySelector("[data-tva-profil]");
  if(!box)return;
  const sync=()=>syncProfilTva(root,code(),accounts);
  root.addEventListener("input",sync);
  root.closest("dialog")?.addEventListener("close",()=>root.removeEventListener("input",sync),{once:true});
  sync();
}
