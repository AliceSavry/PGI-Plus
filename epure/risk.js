
export function extensionsRisk(ui) {
  const {esc,title,action,link,table,form,call,refresh}=ui;
  const routes=new Set(["audit-qualite","matrice-risques","kanban-risk","objectifs-smart","duerp"]);
  const input=(key,label,value="",type="text",attr="")=>`<label class="gestion-field">${label}
    <input name="${key}" type="${type}" value="${esc(value??"")}" ${attr}></label>`;
  const text=(key,label,value)=>`<label class="gestion-field">${label}<textarea name="${key}" rows="3">${esc(value||"")}</textarea></label>`;
  const pick=(key,label,values,selected="",placeholder="")=>`<label class="gestion-field">${label}<select name="${key}" aria-label="${esc(label)}">
    ${placeholder?`<option value="">${esc(placeholder)}</option>`:""}${values.map(v=>{
      const [id,label]=Array.isArray(v)?v:[v,v];
      return `<option value="${esc(id)}" ${String(id)===String(selected)?"selected":""}>${esc(label)}</option>`;
    }).join("")}</select></label>`;
  const number=(key,label,value,min,max)=>input(key,label,value,"number",`min="${min}" max="${max}" step="1"`);
  const cells=(...rows)=>rows.map(value=>`<td>${esc(value??"—")}</td>`).join("");
  const card=(heading,body,buttons="")=>`<section class="card gestion-card"><div class="card-head"><h2>${heading}</h2><div class="row-actions">${buttons}</div></div>${body}</section>`;
  const grid=(...controls)=>`<div class="gestion-fields">${controls.join("")}</div>`;
  const primary=(caption,name,key="")=>action(caption,name,key,"primary");
  const current=s=>s.contenu.dossiers.find(d=>d.id===s.contenu.active);
  const today=()=>new Date().toLocaleDateString("fr-FR");
  const seq=rows=>Math.max(0,...rows.map(r=>Number(r.id)||0))+1;
  const replace=(rows,old,newItem)=>old?rows.map(r=>r===old?newItem:r):[...rows,newItem];
  const val=(data,key)=>data[key]===""?null:Number(data[key]);
  let theme="";

  function load(view) {
    return routes.has(view)?call("risk/rubrique/"+view):null;
  }
  function render(view,data) {
    const x=data.riskExtra;
    if(!x) return null;
    const dossier=current(data.risk),state=dossier.state||{};
    if(view==="audit-qualite") {
      const topics=[...new Set(x.audit.map(a=>a.theme))];
      const rows=theme?x.audit.filter(a=>a.theme===theme):x.audit;
      return title("Audit qualité",dossier.name)+
        `<div class="card gestion-list-filters" data-risk-filter>${pick("audit_theme","Thème",topics,theme,"Tous les thèmes")}</div>`+
        table(["Question","Thème","Référentiels","Statut","Constat"],rows.map(r=>`<tr>
          <td>${action(esc(r.question),"rx-audit",r.index)}</td>${cells(r.theme,r.frameworks,r.status,r.finding||r.lecture)}</tr>`),
          "Aucune question pour ce thème.");
    }
    if(view==="matrice-risques") return title("Matrice des risques",dossier.name)+
      table(["Risque","Fréquence","Gravité","Score / 25","Criticité","Maîtrise","Priorité","Responsable"],x.matrix.map(r=>
        `<tr>${cells(r.title,r.frequency,r.gravity,r.score,r.level,r.control,r.priority,r.owner)}</tr>`),
        "Aucun risque coté dans le diagnostic.");
    if(view==="kanban-risk") return title("Kanban des actions",dossier.name,primary("Nouvelle action","action-risque"))+
      `<div class="epure-kanban epure-kanban-three">${x.statuses.map(status=>{
        const rows=(state.actions||[]).map((a,i)=>({...a,index:i})).filter(a=>a.text&&(a.progress||"À faire")===status);
        return `<section class="card"><h2>${esc(status)} <small>${rows.length}</small></h2>${rows.map(a=>`<article class="epure-board-item">
          ${action(esc(a.text),"action-risque",a.index)}<small>${esc(a.owner||"Sans responsable")} · ${esc(a.deadline||"Échéance à définir")}</small>
          <label class="gestion-field">Déplacer<select aria-label="Déplacer ${esc(a.text)}" data-risk-action="${a.index}">
          ${x.statuses.map(s=>`<option ${s===status?"selected":""}>${esc(s)}</option>`).join("")}</select></label></article>`).join("")}
          ${rows.length?"":'<p class="caption">Aucune action.</p>'}</section>`;
      }).join("")}</div>`;
    if(view==="objectifs-smart") return title("Objectifs SMART",dossier.name,primary("Nouvel objectif","rx-objectif"))+
      table(["Objectif","Responsable","Échéance","État","Avancement","Suivi"],x.objectifs.map(o=>
        `<tr><td>${action(esc(o.title||"Objectif sans nom"),"rx-objectif",o.id)}</td>
          ${cells(o.owner,o.deadline,o.status,o.progress+" %",o.health)}</tr>`),"Aucun objectif enregistré.");
    if(view==="duerp") {
      const report=link("Télécharger le DUERP","api/risk/duerp.html");
      const unitName=id=>x.units.find(u=>String(u.id)===String(id))?.name||"—";
      return title("DUERP",dossier.name,report)+`<div class="stack">
        ${card("Unités de travail",table(["Unité","Effectif","Activités","Lieux"],x.units.map(u=>`<tr><td>
          ${action(esc(u.name),"rx-unite",u.id)}</td>${cells(u.effectif,u.activities,u.locations)}</tr>`),"Ajoutez une unité pour commencer."),
          primary("Nouvelle unité","rx-unite"))}
        ${card("Évaluation des risques",table(["Risque","Unité","Famille","Score / 25","Criticité","Score résiduel","Statut"],x.risks.map(r=>`<tr>
          <td>${action(esc(r.title),"rx-duerp-risque",r.id)}</td>${cells(unitName(r.unit_id),r.family,r.score,r.level,r.residual,r.status)}</tr>`),
          "Aucun risque professionnel enregistré."),x.units.length?primary("Nouveau risque professionnel","rx-duerp-risque"):"")}
        ${card("Actions de prévention",table(["Mesure","Risque","Type","Responsable","Échéance","État"],x.actions.map(a=>`<tr>
          <td>${action(esc(a.measure),"rx-duerp-action",a.id)}</td>${cells(x.risks.find(r=>r.id===a.risk_id)?.title,a.kind,a.owner,a.deadline,a.status)}</tr>`),
          "Aucune mesure de prévention enregistrée."),x.risks.length?primary("Nouvelle mesure","rx-duerp-action"):"")}</div>`;
    }
    return null;
  }

  async function save(s,state,message) {
    const dossier=current(s);
    await call("etat/risk",{revision:s.revision,contenu:{...s.contenu,dossiers:s.contenu.dossiers.map(d=>
      d.id===dossier.id?{...d,updated:today(),state}:d)}});
    await refresh(message);
  }
  function change(el,data,repaint) {
    if(el.name==="audit_theme"&&el.closest("[data-risk-filter]")) {
      theme=el.value;
      repaint();
      document.querySelector("[data-risk-filter] select")?.focus();
    }
    if(el.dataset.riskAction!==undefined) {
      const s=data.risk,state=current(s).state,i=Number(el.dataset.riskAction),target=state.actions[i];
      if(!target||target.progress===el.value||!data.riskExtra.statuses.includes(el.value)) return;
      const progress=el.value;
      el.disabled=true;
      return save(s,{...state,actions:state.actions.map((a,j)=>j===i?{...a,progress}:a)},"Action déplacée.")
        .catch(e=>{el.value=target.progress||"À faire";throw e;}).finally(()=>{el.disabled=false;});
    }
  }
  function act(name,key,data) {
    const s=data.risk, x=data.riskExtra,state=current(s).state||{};
    const d=state.duerp||{};
    if(name==="rx-audit") {
      const r=x.audit[Number(key)];
      return form(r.code,`<p>${esc(r.question)}</p><p class="caption">${esc(r.frameworks)}</p>`+
        pick("status","Statut",x.statuses,r.status)+text("finding","Constat ou justification",r.finding),async f=>{
        const audit=Array.from({length:Math.max((state.audit||[]).length,r.index+1)},(_,i)=>
          i===r.index?{...(state.audit?.[i]||{}),...f}:state.audit?.[i]||{status:"Non évalué",finding:""});
        await save(s,{...state,audit},"Réponse enregistrée.");
      });
    }
    if(name==="rx-objectif") {
      const rows=state.objectives||[],o=rows.find(o=>String(o.id)===key);
      return form(o?"Modifier l’objectif":"Nouvel objectif",input("title","Intitulé",o?.title,"text","required")+
        grid(input("owner","Responsable",o?.owner),pick("status","État",x.statuses,o?.status||"Brouillon"),
          input("start","Date de début (jj/mm/aaaa)",o?.t?.start),input("deadline","Échéance (jj/mm/aaaa)",o?.t?.deadline))+
        text("result","Spécifique · résultat attendu",o?.s?.result)+text("scope","Périmètre",o?.s?.scope)+
        grid(input("indicator","Indicateur",o?.m?.indicator),input("unit","Unité",o?.m?.unit),
          input("baseline","Valeur initiale",o?.m?.baseline),input("target","Valeur cible",o?.m?.target),
          input("current","Valeur actuelle",o?.m?.current),number("progress","Avancement manuel (%)",o?.manual_progress,0,100))+
        text("obstacles","Atteignable · obstacles et leviers",o?.a?.obstacles)+text("resources","Réaliste · ressources",o?.r?.resources)+
        text("notes","Notes",o?.notes),async f=>{
          const next={...o,id:o?.id||seq(rows),created:o?.created||today(),title:f.title,owner:f.owner,status:f.status,
            manual_progress:Number(f.progress||0),notes:f.notes,s:{...o?.s,result:f.result,scope:f.scope},
            m:{...o?.m,indicator:f.indicator,unit:f.unit,baseline:f.baseline,target:f.target,current:f.current},
            a:{...o?.a,obstacles:f.obstacles},r:{...o?.r,resources:f.resources},t:{...o?.t,start:f.start,deadline:f.deadline}};
          await save(s,{...state,objectives:replace(rows,o,next)},"Objectif enregistré.");
        });
    }
    if(name==="rx-unite") {
      const rows=d.units||[],u=rows.find(r=>String(r.id)===key);
      return form(u?"Modifier l’unité de travail":"Nouvelle unité de travail",
        grid(input("name","Nom de l’unité",u?.name,"text","required"),number("effectif","Effectif",u?.effectif,0,100000))+
        text("activities","Activités",u?.activities)+text("locations","Lieux de travail",u?.locations),async f=>{
          const id=u?.id||Math.max(d.next_unit_id||1,seq(rows));
          const next={...u,...f,effectif:Number(f.effectif||0),id};
          await save(s,{...state,duerp:{...d,units:replace(rows,u,next),next_unit_id:Math.max(d.next_unit_id||1,id+1)}},"Unité enregistrée.");
        });
    }
    if(name==="rx-duerp-risque") {
      const rows=d.risks||[],r=rows.find(r=>String(r.id)===key);
      return form(r?"Modifier le risque professionnel":"Nouveau risque professionnel",input("title","Danger ou risque",r?.title,"text","required")+
        grid(pick("unit_id","Unité de travail",x.units.map(u=>[u.id,u.name]),r?.unit_id),
          pick("family","Famille",x.families,r?.family),pick("status","Statut",x.statuses,r?.status||"À évaluer"),
          input("owner","Responsable",r?.owner),input("deadline","Échéance (jj/mm/aaaa)",r?.deadline))+
        text("situation","Situation d’exposition",r?.situation)+text("existing","Maîtrise existante",r?.existing)+
        text("prevention","Prévention ou protection",r?.prevention)+grid(number("frequency","Fréquence",r?.frequency,1,5),
          number("gravity","Gravité",r?.gravity,1,5),number("residual_frequency","Fréquence résiduelle",r?.residual_frequency,1,5),
          number("residual_gravity","Gravité résiduelle",r?.residual_gravity,1,5)),async f=>{
          const id=r?.id||Math.max(d.next_risk_id||1,seq(rows));
          const next={...r,...f,id,unit_id:Number(f.unit_id)};
          for(const k of ["frequency","gravity","residual_frequency","residual_gravity"]) next[k]=val(f,k);
          await save(s,{...state,duerp:{...d,risks:replace(rows,r,next),next_risk_id:Math.max(d.next_risk_id||1,id+1)}},"Risque professionnel enregistré.");
        });
    }
    if(name==="rx-duerp-action") {
      const rows=d.actions||[],a=rows.find(a=>String(a.id)===key);
      return form(a?"Modifier la mesure":"Nouvelle mesure de prévention",
        input("measure","Mesure de prévention",a?.measure,"text","required")+
        grid(pick("risk_id","Risque professionnel",x.risks.map(r=>[r.id,r.title]),a?.risk_id),
          pick("kind","Type de mesure",x.action_types,a?.kind),pick("status","État",x.action_statuses,a?.status||"À faire"),
          input("owner","Responsable",a?.owner),input("deadline","Échéance (jj/mm/aaaa)",a?.deadline),
          input("budget","Budget",a?.budget),input("indicator","Indicateur",a?.indicator))+
        text("resources","Ressources",a?.resources)+text("conditions","Conditions de mise en œuvre",a?.conditions),async f=>{
          const id=a?.id||Math.max(d.next_action_id||1,seq(rows));
          await save(s,{...state,duerp:{...d,actions:replace(rows,a,{...a,...f,risk_id:Number(f.risk_id),id}),
            next_action_id:Math.max(d.next_action_id||1,id+1)}},"Mesure enregistrée.");
        });
    }
  }
  return {load,render,change,act};
}

