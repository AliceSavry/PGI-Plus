
export function outilLettrage({esc,euro,date,title,action,link,table,form,notify,opts,input,cell,money,refresh,api}) {
  let query={}, scopes=[], selectable=[];
  const selected=new Set();
  const status={ouvert:"Non lettré",partiel:"Partiellement lettré",lettre:"Lettré"};
  const note=(required=false)=>`<label class="gestion-field">${required?"Motif du délettrage":"Note facultative"}
    <textarea name="note" rows="2" maxlength="500" ${required?"required":""}></textarea></label>`;
  const amount=c=>c==null?"—":euro(c);
  const author=r=>r.auteurs?.length?opts("auteur","Opérateur",r.auteurs.map(n=>[n,n]),r.auteur):
    input("auteur","Opérateur",r.auteur||"","text",'required maxlength="180"');
  const scopeText=s=>s.libelle?.startsWith(s.compte)?s.libelle:[s.compte,s.libelle||s.tiers].filter(Boolean).join(" · ");
  const cents=v=>{
    const s=String(v).trim().replace(",",".");
    if(!/^\d{1,12}(?:\.\d{1,2})?$/.test(s)) throw Error("Saisissez les montants à deux décimales au maximum.");
    const [ent,dec=""]=s.split(".");
    const n=Number(ent)*100+Number(dec.padEnd(2,"0"));
    if(!Number.isSafeInteger(n)||n<=0) throw Error("Chaque montant affecté doit être positif.");
    return n;
  };
  const picked=()=>selectable.filter(l=>selected.has(l.id));
  const totals=(lines,value=l=>l.reste)=>{
    let debit=0,credit=0;
    for(const l of lines) if(l.debit>0) debit+=value(l); else credit+=value(l);
    return {debit,credit};
  };
  const balance=({debit,credit})=>{
    const diff=debit-credit;
    return euro(Math.abs(diff))+(diff>0?" débiteur":diff<0?" créditeur":"");
  };
  const selectionText=lines=>{
    if(!lines.length) return "Cochez les lignes pour afficher le solde de la sélection.";
    const t=totals(lines);
    const rule=!t.debit||!t.credit?"Sélectionnez aussi une ligne du côté opposé.":
      t.debit===t.credit?"Lettrage complet possible.":"Lettrage partiel uniquement.";
    return lines.length+" ligne(s) · Débit "+euro(t.debit)+" · Crédit "+euro(t.credit)+
      " · Solde : "+balance(t)+" · "+rule;
  };
  function updateSelection(block){
    if(!block) return;
    const lines=picked(), {debit,credit}=totals(lines);
    const output=block.querySelector("[data-lettrage-count]");
    if(output) output.textContent=selectionText(lines);
    const full=block.querySelector('[data-action="cp-lettrage-complet"]');
    const partial=block.querySelector('[data-action="cp-lettrage-partiel"]');
    if(full) full.disabled=!debit||debit!==credit;
    if(partial) partial.disabled=!debit||!credit;
  }
  const common=r=>({...r.selection,revision:r.revision,revision_livre:r.revision_livre});
  const load=()=>api("lettrage?"+new URLSearchParams(query));
  function render(r) {
    if(!r) return null;
    scopes=r.scopes||[];
    const index=scopes.findIndex(s=>s.compte===r.selection.compte&&(s.tiers||"")===(r.selection.tiers||""));
    selectable=r.lignes.filter(l=>l.modifiable&&l.reste>0);
    const available=new Set(selectable.map(l=>l.id));
    const selectedTotals=totals(picked());
    const guarded=(caption,key,disabled,style)=>action(caption,key,"",style)
      .replace("<button",disabled?"<button disabled":"<button");
    for(const id of selected) if(!available.has(id)) selected.delete(id);
    const filters=`<div class="card gestion-list-filters" data-compta-lettrage>
      ${opts("dossier","Dossier comptable",r.books.map(b=>[b.id,b.nom]),r.selection.dossier)}
      ${opts("scope","Compte et auxiliaire",scopes.map((s,i)=>[i,scopeText(s)]),index,"Choisir un compte")}
      ${opts("filtre","Afficher",[["tous","Toutes les lignes"],["ouverts","Avec un reste à lettrer"],["partiels","Partiellement lettrées"],["lettres","Entièrement lettrées"]],r.selection.filtre)}</div>`;
    const rows=r.lignes.map(l=>`<tr><td>${l.modifiable&&l.reste>0?
      `<input type="checkbox" data-lettrage-ligne value="${esc(l.id)}" aria-label="Sélectionner ${esc(l.reference||l.libelle||l.numero)}" ${selected.has(l.id)?"checked":""}>`:"—"}</td>
      ${cell(date(l.date))}${cell(l.journal)}${cell(l.numero)}${cell(l.reference)}${cell(l.libelle)}
      ${money(l.debit)}${money(l.credit)}${money(l.lettre_centimes)}${money(l.reste)}
      ${cell(status[l.statut]||l.statut)}${cell((l.lettres||[]).join(", ")||"—")}</tr>`);
    const groups=r.groupes.map(g=>`<details class="card gestion-card lettrage-groupe"><summary>
      <strong>${esc(g.code)}</strong> · ${g.mode==="partiel"?"Partiel":g.mode==="complet"?"Complet":"Repris"} · ${esc(amount(g.montant))}
      ${g.statut==="annule"?" · Délettré":""}</summary>
      <p class="caption">${esc([g.date,g.auteur,g.note].filter(Boolean).join(" · "))}</p>
      ${g.annulation?`<p class="revision-note">Délettrage : ${esc(typeof g.annulation==="string"?g.annulation:[g.annulation.date,g.annulation.auteur,g.annulation.note].filter(Boolean).join(" · "))}</p>`:""}
      ${table(["Écriture","Référence","Montant affecté"],(g.allocations||[]).map(a=>`<tr>${cell(a.numero||a.id)}${cell(a.reference)}${money(a.montant)}</tr>`),"Aucun détail d’affectation disponible.")}
      ${g.modifiable&&g.statut==="actif"?action("Délettrer…","cp-lettrage-defaire",g.id):""}</details>`);
    return title("Lettrage des comptes","Associer les lignes opposées d’un même compte sans modifier les écritures.",
      link("Balance auxiliaire","#compta/balance-auxiliaire")+link("Grand livre auxiliaire","#compta/grand-livre-auxiliaire"))+
      `<div class="lettrage-espace">${filters}
      ${(Array.isArray(r.limites)?r.limites:r.limites?[r.limites]:[]).map(x=>`<p class="caption">${esc(x)}</p>`).join("")}
      ${r.modifiable?`<div class="card gestion-card" data-lettrage-controle>
        <strong>Contrôle de la sélection</strong>
        <p><output data-lettrage-count aria-live="polite">${esc(selectionText(picked()))}</output></p>
        <div class="row-actions">${guarded("Lettrer intégralement…","cp-lettrage-complet",!selectedTotals.debit||selectedTotals.debit!==selectedTotals.credit,"primary")}
        ${guarded("Lettrer partiellement…","cp-lettrage-partiel",!selectedTotals.debit||!selectedTotals.credit)}</div></div>`:""}
      <div class="lettrage-table">${table(["Sélection","Date","Journal","N°","Référence","Libellé","Débit","Crédit","Affecté","Reste","État","Lettres"],rows,
        "Aucune ligne pour ce compte et ce filtre.")}</div>
      <div class="lettrage-historique"><h2>Vérifier les lettrages</h2>${groups.join("")||'<p class="empty">Aucun groupe de lettrage à afficher.</p>'}</div></div>`;
  }
  function change(el) {
    if(el.matches("[data-lettrage-ligne]")){
      if(el.checked) selected.add(el.value); else selected.delete(el.value);
      updateSelection(el.closest(".lettrage-espace")?.querySelector("[data-lettrage-controle]"));
      return;
    }
    if(!el.closest("[data-compta-lettrage]")) return;
    if(el.name==="dossier") query={dossier:el.value};
    if(el.name==="scope") {
      const match=el.value===""?null:scopes[Number(el.value)];
      query={...query,compte:match?.compte||"",tiers:match?.tiers||""};
    }
    if(el.name==="filtre") query={...query,filtre:el.value};
    selected.clear();
    return refresh();
  }
  function act(name,key,r) {
    if(!r) return;
    if(name==="cp-lettrage-defaire"){
      const g=r.groupes.find(x=>x.id===key&&x.modifiable&&x.statut==="actif");
      if(!g) return;
      return form("Délettrer "+g.code,
        "<p>Les affectations de ce groupe seront annulées. Les écritures et la trace du lettrage seront conservées.</p>"+author(r)+note(true),
        async fields=>{
          const out=await api("delettrer",{...common(r),groupe:g.id,auteur:fields.auteur,note:fields.note});
          selected.clear();await refresh(out.message);
        },"Confirmer le délettrage");
    }
    const partial=name==="cp-lettrage-partiel";
    if(name!=="cp-lettrage-complet"&&!partial) return;
    const lines=r.lignes.filter(l=>selected.has(l.id)&&l.modifiable&&l.reste>0);
    if(!lines.some(l=>l.debit>0)||!lines.some(l=>l.credit>0)) return notify("Sélectionnez au moins une ligne au débit et une au crédit.");
    const {debit:deb,credit:cred}=totals(lines);
    if(!partial&&deb!==cred) return notify("Les restes à lettrer ne sont pas égaux. Utilisez le lettrage partiel.");
    const match=Math.min(deb,cred);
    let debRest=match,credRest=match;
    const inputs=lines.map((l,i)=>{
      const pot=l.debit?debRest:credRest;
      const n=Math.min(pot,l.reste);
      if(l.debit) debRest-=n;else credRest-=n;
      return `<div class="row-actions"><span>${esc(l.reference||l.libelle||l.numero)} ·
        ${l.debit?"Débit":"Crédit"} · reste ${euro(l.reste)}</span>
        ${partial?input("montant_"+i,"Montant à affecter (€)",n?n/100:"","number",`min="0" max="${l.reste/100}" step="0.01"`):""}</div>`;
    }).join("");
    const calculate=read=>{
      const values=new Map(lines.map((l,i)=>{
        const raw=read(i);
        const n=partial?(raw&&Number(raw)!==0?cents(raw):0):l.reste;
        if(n>l.reste) throw Error("Le montant affecté dépasse le reste de la ligne.");
        return [l.id,n];
      }));
      const t=totals(lines,l=>values.get(l.id));
      const remains={debit:deb-t.debit,credit:cred-t.credit};
      const issue=!t.debit&&!t.credit?"Saisissez un montant à affecter.":
        t.debit!==t.credit?"Les montants affectés au débit et au crédit doivent être égaux.":
        partial&&!remains.debit&&!remains.credit?"Toutes les lignes seraient soldées : choisissez le lettrage complet.":"";
      return {t,remains,issue,allocations:[...values].filter(([,n])=>n>0).map(([id,montant])=>({id,montant}))};
    };
    form(partial?"Lettrage partiel":"Lettrage complet",
      `<p>Débit ouvert ${euro(deb)} · Crédit ouvert ${euro(cred)} · Solde de la sélection : ${balance({debit:deb,credit:cred})}.</p>
      ${partial?'<p>Laissez vide pour ne pas affecter une ligne.</p>':""}
      <div data-lettrage-montants>${inputs}</div>
      ${partial?'<p><output data-lettrage-apercu aria-live="polite"></output></p>':""}
      ${author(r)}${note()}`,async fields=>{
        const {issue,allocations}=calculate(i=>fields["montant_"+i]);
        if(issue) throw Error(issue);
        const out=await api("lettrer",{...common(r),mode:partial?"partiel":"complet",auteur:fields.auteur,note:fields.note,allocations});
        selected.clear();await refresh(out.message);
      },partial?"Enregistrer le lettrage partiel":"Confirmer le lettrage");
    if(partial){
      const amounts=document.querySelector("[data-lettrage-montants]");
      const modal=amounts?.closest("form");
      const output=modal?.querySelector("[data-lettrage-apercu]");
      const submit=modal?.querySelector('button[type="submit"]');
      const update=()=>{
        if(!output||!submit) return;
        try{
          const {t,remains,issue}=calculate(i=>modal.elements.namedItem("montant_"+i)?.value);
          output.textContent="Affecté : débit "+euro(t.debit)+" · crédit "+euro(t.credit)+
            " · Écart à affecter : "+balance(t)+
            (issue?" · "+issue:" · Après lettrage : reste au débit "+euro(remains.debit)+" · au crédit "+euro(remains.credit)+".");
          submit.disabled=!!issue;
        }catch(e){output.textContent=e.message;submit.disabled=true;}
      };
      amounts?.addEventListener("input",update);
      update();
    }
  }
  return {load,render,change,act};
}
