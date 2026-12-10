export function banqueCompta({esc,euro,date,title,action,link,table,metrics,form,call,refresh,show,urlFor}) {
  const api=(route,body)=>call("compta/banque/"+route,body);
  const brouillard=()=>urlFor("compta","saisie-compta");
  let csv=null, preview=null, selection={};
  const separators=[["semicolon","Point-virgule"],["comma","Virgule"],["tab","Tabulation"],["pipe","Barre verticale"]];
  const select=(name,label,rows,value="")=>`<label class="gestion-field">${label}
    <select name="${name}" aria-label="${esc(label)}"><option value="">Choisir</option>${rows.map(([k,v])=>
      `<option value="${esc(k)}" ${String(k)===String(value)?"selected":""}>${esc(v)}</option>`).join("")}</select></label>`;
  const input=(name,label,type,value="",attr="")=>`<label class="gestion-field">${label}
    <input type="${type}" name="${name}" value="${esc(value)}" ${attr}></label>`;
  const card=(heading,body,tools="")=>`<section class="card gestion-card"><div class="card-head"><h2>${heading}</h2>
    <div class="row-actions">${tools}</div></div>${body}</section>`;
  const cell=value=>`<td>${esc(value||"—")}</td>`;
  const grid=fields=>`<div class="gestion-fields">${fields.join("")}</div>`;
  const accounts=(data,filter)=>data.accounts.filter(([code])=>filter(code)).map(([code,label])=>[code,`${code} · ${label}`]);
  const accountsBank=data=>accounts(data,code=>/^5[01]/.test(code));
  const money=n=>n==null?"—":euro(n);
  const isPointed=row=>row.pointee??Boolean(row.journal);
  const save=async(operation,payload,data)=>refresh((await api(operation,{...payload,revision:data.revision})).message);
  function reconciliation(data) {
    if(!data.account) return "";
    const balanceDiff=data.solde_banque_ajuste==null?null:data.solde_banque_ajuste-data.solde_compta_ajuste;
    const remaining=data.operations.filter(row=>!isPointed(row)&&!row.draft);
    const corrections=data.operations.some(isPointed)?action("Dépointer une opération…","bq-depointer"):"";
    return card("État de rapprochement bancaire",metrics([
      ["Compte",data.account],["Au",date(data.date)],["Solde du relevé",money(data.solde_banque)],["Solde comptable",money(data.solde_compta)],
      ["Solde bancaire ajusté",money(data.solde_banque_ajuste)],["Solde comptable ajusté",money(data.solde_compta_ajuste)],
      ["Écart",money(balanceDiff)],
    ]),action("Changer le compte ou la date","bq-periode")+action("Saisir le solde du relevé","bq-solde"))+
      card("Opérations du relevé à traiter",table(["Date","Libellé","Montant","Pointage","Action"],
        remaining.map(r=>`<tr>${cell(date(r.date))}${cell(r.label)}<td class="money">${euro(r.amount)}</td>
          ${cell(r.suggestions?`${r.suggestions} écriture(s) du même montant`:"À rapprocher")}
          <td><div class="row-actions">${r.suggestions?action("Pointer","bq-pointer",r.id):""}
          ${action("Préparer l’écriture manquante","bq-manquante",r.id)}</div></td></tr>`),
        "Aucune opération du relevé à traiter."),corrections)+
      card("Mouvements comptables en attente sur le relevé",table(["Date","Écriture","Libellé","Montant"],
        data.attente_banque.filter(row=>row.available).map(r=>`<tr>${cell(date(r.date))}${cell(r.number)}${cell(r.label)}<td class="money">${euro(r.amount)}</td></tr>`),
        "Aucun mouvement comptable à rapprocher à cette date."));
  }
  function render(data) {
    const firstTools=action("Choisir un fichier CSV","bq-fichier")+
      (csv?action("Régler la lecture du CSV","bq-format"):"")+
      (csv?.columns&&data.account?action("Associer les colonnes","bq-colonnes","","primary"):"");
    const stats=preview?.result;
    return title("Rapprochement bancaire","Comparez le relevé avec le compte en comptabilité.",link("Ouvrir le brouillard",brouillard()))+
      `<div class="stack">
        ${data.account?"":card("Plan comptable",'<p class="caption">Créez le plan comptable du dossier et son compte financier pour importer les opérations.</p>',
          link("Ouvrir le plan comptable",urlFor("compta","plan-comptable")))}
        ${card("Relevé CSV",`<p class="caption">${csv?.columns?`${esc(csv.name)} · ${csv.count} ligne(s) à examiner ·
          ${csv.format.header_line?`en-tête ligne ${csv.format.header_line}`:"sans en-tête"}`:
          csv?`${esc(csv.name)} · ${esc(csv.error)}`:
          "Chargez un relevé en euros avec une date, un libellé et un montant signé ou des colonnes débit et crédit."}</p>`,firstTools)}
        ${stats?card("Aperçu de l’import",`<p class="caption">${stats.count} à importer · ${stats.duplicates} déjà importée(s) ·
          ${stats.outside} hors exercice · ${stats.invalid} à corriger${stats.count>stats.rows.length?` · ${stats.rows.length} affichées`:""}</p>
          ${table(["Date","Libellé","Montant","Référence"],stats.rows.map(r=>`<tr>${cell(date(r.date))}${cell(r.label)}
            <td class="money">${euro(r.amount)}</td>${cell(r.reference)}</tr>`),"Aucune nouvelle opération sur cet exercice.")}
          ${stats.errors.length?`<details><summary>Lignes à corriger (${stats.invalid})</summary><ul>${stats.errors.map(row=>
            `<li>${esc(row.ligne)} · ${esc(row.motif)}</li>`).join("")}</ul></details>`:""}`,
          stats.count?action("Importer dans le rapprochement","bq-confirmer","","primary"):""):""}
        ${reconciliation(data)}
      </div>`;
  }
  async function prepare(payload) {
    preview={payload,result:await api("csv-apercu",payload)};
    show();
  }
  async function readFile(file,settings) {
    csv={...file,...await api("colonnes",{content:file.content,format:settings})};
    preview=null;
    show();
  }
  async function act(name,key,data) {
    if(name==="bq-fichier") {
      return form("Choisir un relevé CSV",input("file","Fichier CSV","file","",'required accept=".csv,text/csv"'),async f=>{
        if(!f.file?.size||f.file.size>1_500_000) throw Error("Choisissez un CSV de 1,5 Mo maximum.");
        const bytes=new Uint8Array(await f.file.arrayBuffer());
        let binary="";
        for(let i=0;i<bytes.length;i+=8192) binary+=String.fromCharCode(...bytes.subarray(i,i+8192));
        const content=btoa(binary);
        const file={name:f.file.name,content};
        try {
          await readFile(file);
        } catch(error) {
          csv={...file,error:error.message};
          preview=null;
          show();
        }
      },"Lire le fichier");
    }
    if(name==="bq-format") {
      const current=csv.format||{};
      return form("Lecture du CSV",grid([select("separator","Séparateur de colonnes",separators,current.separator),
        input("header_line","Ligne d’en-tête","number",current.header_line??"",'min="0" step="1"'),
        input("data_line","Première ligne d’opération","number",current.data_line??"",'min="1" step="1"')])+
        '<p class="caption">Indiquez 0 si le relevé ne comporte aucun en-tête. Laissez un réglage vide pour le détecter.</p>',
        f=>readFile({name:csv.name,content:csv.content},f),"Relire le fichier");
    }
    if(name==="bq-colonnes") {
      const columns=csv.columns.map((label,i)=>[i,label||`Colonne ${i+1}`]);
      const names=[["date","Date d’opération"],["label","Libellé"],["amount","Montant signé"],
        ["debit","Débit"],["credit","Crédit"],["reference","Identifiant d’opération (facultatif)"],
        ["direction","Sens débit / crédit (facultatif)"],["currency","Devise (facultatif)"]];
      const saved=preview?.payload||{};
      const chosen=saved.mapping||csv.suggested;
      return form("Colonnes et compte du relevé",grid([...names.map(([k,label])=>select(k,label,columns,String(chosen[k]??""))),
        select("date_order","Ordre des dates",[["dmy","Jour / mois / année"],["mdy","Mois / jour / année"]],
          saved.format?.date_order||csv.date_order),
        select("decimal","Séparateur décimal",[["auto","Automatique"],[",","Virgule"],[".","Point"]],saved.format?.decimal||"auto"),
        select("compte_banque","Compte financier",accountsBank(data),saved.compte_banque||data.account)])+
        '<p class="caption">Utilisez le montant signé ou les colonnes débit et crédit.</p>'+
        `<details><summary>Exemple des opérations lues</summary>
          ${table(columns.map(([,label])=>esc(label)),csv.examples.map(row=>
            `<tr>${columns.map(([i])=>cell(row[i])).join("")}</tr>`),"Aucune opération.")}</details>`,
        f=>prepare({content:csv.content,mapping:Object.fromEntries(names.map(([k])=>[k,f[k]])),
          format:{...csv.format,date_order:f.date_order||csv.date_order,decimal:f.decimal||"auto"},
          compte_banque:f.compte_banque}),"Afficher l’aperçu");
    }
    if(name==="bq-confirmer") {
      return form("Confirmer l’import du relevé",`<p>${preview.result.count} opération(s) seront ajoutées à l’état de rapprochement.</p>`,
        async()=>{
          const {payload,result}=preview;
          const saved=await api("csv-importer",{...payload,token:result.token,revision:result.revision,confirm:true});
          selection={compte:payload.compte_banque};
          csv=null;
          preview=null;
          await refresh(saved.message);
        },"Importer dans le rapprochement");
    }
    if(name==="bq-periode") {
      return form("Afficher un rapprochement",grid([select("compte","Compte financier",accountsBank(data),data.account),
        input("date","Date de rapprochement","date",data.date,`required min="${esc(data.start)}" max="${esc(data.end)}"`)]),
        async f=>{await api("espace?"+new URLSearchParams(f));selection=f;await refresh();},"Afficher");
    }
    if(name==="bq-solde") {
      return form("Solde du relevé au "+date(data.date),input("amount","Solde de fin de relevé (€)","text",
        data.solde_banque==null?"":String(data.solde_banque/100).replace(".",","),"required"),
        f=>save("solde",{...f,account:data.account,date:data.date},data));
    }
    if(name==="bq-depointer") {
      const pointed=data.operations.filter(isPointed);
      return form("Retirer un pointage",select("id","Opération pointée",pointed.map(r=>
        [r.id,`${date(r.date)} · ${r.label} · ${euro(r.amount)}${r.journal?` · ${r.journal.number}`:""}`])),async f=>{
        if(!f.id) throw Error("Choisissez une opération pointée.");
        await save("depointer",f,data);
      },"Dépointer");
    }
    const row=data.operations.find(r=>r.id===key);
    if(!row) throw Error("Cette opération ne figure plus dans le rapprochement.");
    if(name==="bq-pointer") {
      const candidates=data.attente_banque.filter(r=>r.available&&r.amount===row.amount);
      candidates.sort((a,b)=>Math.abs(Date.parse(a.date)-Date.parse(row.date))-Math.abs(Date.parse(b.date)-Date.parse(row.date)));
      return form("Pointer l’opération du relevé",
        `<p>${esc(row.label)} · ${date(row.date)} · ${euro(row.amount)}</p>`+
        select("line_id","Écriture existante",candidates.map(r=>[r.id,`${date(r.date)} · ${r.number} · ${r.label}`])),
        f=>save("pointer",{...f,id:key,date:data.date},data),"Pointer");
    }
    if(name==="bq-manquante") {
      const clean=value=>value.toLowerCase().normalize("NFKD").replace(/[^a-z0-9]/g,"");
      const similar=data.attente_banque.some(r=>r.available&&r.amount===row.amount&&
        (r.date===row.date||(row.reference&&clean(r.reference)===clean(row.reference))));
      const contreparties=data.contreparties.filter(a=>a.compte!==data.account);
      form("Préparer l’écriture manquante",`<p>${esc(row.label)} · ${date(row.date)} · ${euro(row.amount)}</p>`+
        select("contrepartie","Compte de contrepartie",contreparties.map(a=>[a.compte,`${a.compte} · ${a.libelle}`]))+
        `<div data-bq-auxiliaire hidden>
          ${select("auxiliaire","Compte auxiliaire",[])}
          <p class="caption" id="bq-auxiliaire-aide" aria-live="polite"></p>
        </div>`+
        (similar?'<label class="check"><input type="checkbox" name="confirm_similar" required>J’ai vérifié l’écriture comptable similaire.</label>':""),
        f=>save("manquante",{...f,id:key,confirm_similar:f.confirm_similar==="on"},data),"Préparer au brouillard");
      const editor=document.getElementById("action-form"), counter=editor.elements.namedItem("contrepartie"),
        auxiliary=editor.elements.namedItem("auxiliaire"), wrapper=editor.querySelector("[data-bq-auxiliaire]"),
        help=editor.querySelector("#bq-auxiliaire-aide");
      counter.required=true;
      auxiliary.setAttribute("aria-describedby",help.id);
      function choisirContrepartie() {
        const account=contreparties.find(a=>a.compte===counter.value);
        const required=Boolean(account?.auxiliaire_requis);
        const eligible=required?data.auxiliaires.filter(a=>a.general===account.compte):[];
        auxiliary.replaceChildren(new Option("Choisir",""),...eligible.map(a=>new Option(`${a.compte} · ${a.libelle}`,a.id)));
        wrapper.hidden=!required;
        auxiliary.required=required;
        auxiliary.disabled=!required;
        auxiliary.setCustomValidity(required&&!eligible.length?"Aucun compte auxiliaire actif pour ce compte.":"");
        help.textContent=!required?"":eligible.length?`Sélectionnez un auxiliaire rattaché à ${account.compte}.`:
          `Aucun auxiliaire actif rattaché à ${account.compte}. Vérifiez les comptes auxiliaires dans le Plan comptable.`;
      }
      counter.addEventListener("change",choisirContrepartie);
      choisirContrepartie();
    }
  }
  return {load:()=>api("espace?"+new URLSearchParams(selection)),render,act};
}
