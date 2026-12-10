
const eligible=l=>/^(20|21|23)/.test(String(l.compte||"").trim())&&centimes(l.debit)>0&&!centimes(l.credit);
function centimes(value) {
  const match=String(value??"").trim().replace(",",".").match(/^(\d+)(?:\.(\d{1,2}))?$/);
  if(!match) return 0;
  const amount=Number(match[1])*100+Number((match[2]||"").padEnd(2,"0"));
  return Number.isSafeInteger(amount)?amount:0;
}
const compte=l=>String(l.compte||"").trim().toUpperCase();

export function acquisitionsBrouillard({esc,euro,newId,old}) {
  const pending=new Map(), links=old.immobilisations||{}, records=old.fiches_immobilisations||{};
  let dialogOpen=false;
  const stored=(token,line)=>{
    const choice=pending.get(token);
    const signature=l=>l&&l.compte===compte(line)&&l.debit===centimes(line.debit);
    if(signature(choice)) return choice;
    if(signature(links[token])) return {act:links[token].id?"fiche":"sans",fiche:records[token]};
    return null;
  };
  function dataRow(entry) {
    return Object.fromEntries([...entry.querySelectorAll("input[name],select[name]")].map(f=>[f.name,f.value]));
  }
  function sync(entry) {
    const line=dataRow(entry), panel=entry.querySelector("[data-immob-panel]");
    if(!panel) return;
    panel.hidden=!eligible(line);
    if(panel.hidden) return;
    const choice=stored(entry.dataset.immobLine,line);
    panel.querySelector("[data-immob-statut]").textContent=choice?
      choice.act==="fiche"?"Fiche prévue avec l’écriture":"Ligne sans acquisition":"Acquisition ? Renseignez la fiche ou écartez cette ligne.";
  }
  function ask(token,line,fields) {
    if(dialogOpen) return Promise.resolve(null);
    const account=compte(line), montant=centimes(line.debit), previous=pending.get(token)?.fiche||records[token]||{};
    const forced=/^(23|211)/.test(account);
    const sans=forced||previous.non_amortissable;
    const date=fields.date||"";
    const input=(key,label,value="",type="text",attributes="")=>
      `<label class="gestion-field">${esc(label)}<input name="${key}" type="${type}" value="${esc(value??"")}" ${attributes}></label>`;
    const dialog=document.createElement("dialog");
    dialog.className="gestion-card cp-immob-dialog";
    dialog.style.maxWidth="min(680px, calc(100vw - 32px))";
    dialog.style.maxHeight="calc(100vh - 40px)";
    dialog.style.overflow="auto";
    dialog.setAttribute("aria-label","Saisir une immobilisation");
    dialog.innerHTML=`<form>
      <h2>Saisir une immobilisation</h2>
      <p>Compte <strong>${esc(account)}</strong> · Débit <strong>${esc(euro(montant))}</strong>.
      La fiche sera liée à cette écriture et à ses justificatifs GED&amp;ON à l’enregistrement du brouillard.</p>
      ${forced?'<p class="caption">Compte de terrain ou d’immobilisation en cours : suivi sans amortissement.</p>':""}
      <div class="gestion-fields">
        ${input("designation","Désignation de l’immobilisation",previous.libelle||line.libelle||fields.libelle_ecriture,"text",'required maxlength="180"')}
        ${input("date_acquisition","Date d’acquisition",previous.date_acquisition||date,"date","required")}
        <label class="gestion-field">Amortissement
          <select name="mode" ${forced?"disabled":""}>
            <option value="lineaire" ${!sans?"selected":""}>Linéaire</option>
            <option value="sans" ${sans?"selected":""}>Suivi sans amortissement</option>
          </select>
        </label>
        ${input("date_service","Date de mise en service",previous.date_service||date,"date")}
        ${input("duree_mois","Durée (mois)",previous.duree_mois||"","number",'min="1" max="600" step="1"')}
        ${input("residuel","Valeur résiduelle (€)",(previous.residuel_centimes||0)/100,"number","min=\"0\" max=\""+montant/100+"\" step=\"0.01\"")}
        ${input("compte_amortissement","Compte d’amortissement (facultatif)",previous.compte_amortissement,"text",'maxlength="15" pattern="[0-9A-Za-z]{3,15}"')}
        ${input("compte_dotation","Compte de dotation (facultatif)",previous.compte_dotation,"text",'maxlength="15" pattern="[0-9A-Za-z]{3,15}"')}
      </div>
      <label class="gestion-field">Notes (facultatif)<textarea name="notes" rows="2" maxlength="1200">${esc(previous.notes||"")}</textarea></label>
      <p class="caption">Aucune dotation, écriture ni sortie automatique.</p>
      <p class="gestion-notes" data-immob-erreur role="alert"></p>
      <div class="row-actions">
        <button type="button" data-back>Revenir à l’écriture</button>
        <button type="button" data-skip>Pas une acquisition</button>
        <button type="submit" class="primary">Retenir la fiche</button>
      </div>
    </form>`;
    const form=dialog.querySelector("form"), controls=form.elements;
    const toggle=()=>{
      const linear=controls.mode.value==="lineaire";
      controls.date_service.required=linear;
      for(const name of ["duree_mois","residuel","compte_amortissement","compte_dotation"]) {
        const field=controls[name];
        field.disabled=!linear;
        field.closest("label").hidden=!linear;
      }
      controls.duree_mois.required=linear;
    };
    controls.mode.addEventListener("change",toggle);
    toggle();
    dialogOpen=true;
    document.body.append(dialog);
    return new Promise(resolve=>{
      const finish=(answer)=>{
        if(answer) pending.set(token,{...answer,compte:account,debit:montant});
        dialogOpen=false;
        dialog.close();dialog.remove();resolve(answer);
      };
      dialog.addEventListener("cancel",e=>{e.preventDefault();finish(null);});
      dialog.querySelector("[data-back]").onclick=()=>finish(null);
      dialog.querySelector("[data-skip]").onclick=()=>finish({act:"sans"});
      form.addEventListener("submit",e=>{
        e.preventDefault();
        const get=k=>controls[k].value, linear=get("mode")==="lineaire";
        const service=get("date_service");
        if(service&&service<get("date_acquisition")) {
          dialog.querySelector("[data-immob-erreur]").textContent="La mise en service ne peut pas précéder l’acquisition.";
          return;
        }
        finish({act:"fiche",fiche:{libelle:get("designation"),date_acquisition:get("date_acquisition"),
          date_service:service,non_amortissable:!linear,duree_mois:linear?Number(get("duree_mois")):0,
          residuel_centimes:linear?centimes(get("residuel")):0,compte_amortissement:get("compte_amortissement"),
          compte_dotation:get("compte_dotation"),notes:get("notes")}});
      });
      dialog.showModal();
      controls.designation.focus();
    });
  }
  return {
    observer(lines,readFields) {
      const row=e=>e.target.closest(".compta-line");
      const update=e=>{const entry=row(e);if(entry) sync(entry);};
      lines.addEventListener("input",update);
      lines.addEventListener("change",update);
      lines.addEventListener("click",async e=>{
        const entry=row(e);
        if(!entry) return;
        if(!e.target.closest("[data-immob-config]")) {queueMicrotask(()=>sync(entry));return;}
        const line=dataRow(entry);
        if(!eligible(line)) return;
        await ask(entry.dataset.immobLine,line,readFields());
        sync(entry);
      });
      [...lines.children].forEach(sync);
    },
    async collect(lines,fields) {
      const result=[];
      for(const line of lines.filter(eligible)) {
        const token=line.immobilisation_ligne;
        const chosen=stored(token,line);
        let explicit=pending.get(token);
        if(!chosen) {
          const answer=await ask(token,line,fields);
          if(!answer) throw Error("Écriture non enregistrée. Renseignez l’immobilisation ou choisissez « Pas une acquisition ».");
          explicit=pending.get(token);
        } else if(explicit?.compte!==compte(line)||explicit?.debit!==centimes(line.debit)) {
          explicit=null;
        }
        if(explicit) result.push({ligne:token,action:explicit.act,...(explicit.fiche?{fiche:explicit.fiche}:{})});
      }
      return result;
    },
  };
}
