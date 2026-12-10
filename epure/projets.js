
import {actionRetirerTache,confirmerRetraitTache} from "./assets/projet-retirer-carte.js";

export function extensionsProjets(ui) {
  const {esc,euro,date,title,action,link,table,form,call,refresh,newId,urlFor,icon}=ui;
  const kinds={kanban:"Kanban",gantt:"Diagramme de Gantt","notes-projet":"Documents du projet","equipe-projet":"Équipe du projet"};
  const views=[["projet","Tâches","stack"],["kanban","Kanban","grid"],["gantt","Gantt","planif"],
    ["notes-projet","Documents","ledger"],["equipe-projet","Équipe","rh"]];
  const statuses=[["backlog","Idées"],["todo","À faire"],["doing","En cours"],["done","Terminé"]];
  const iso=()=>new Date().toLocaleDateString("sv-SE");
  const pick=(name,label,opts,value="",empty="")=>`<label class="gestion-field">${label}<select aria-label="${esc(label)}" name="${name}">
    ${empty?`<option value="">${esc(empty)}</option>`:""}${opts.map(([id,n])=>`<option value="${esc(id)}" ${String(id)===String(value)?"selected":""}>${esc(n)}</option>`).join("")}</select></label>`;
  const field=(name,label,value="",type="text",attrs="")=>`<label class="gestion-field">${label}<input name="${name}" value="${esc(value??"")}" type="${type}" ${attrs}></label>`;
  const note=(name,label,text)=>`<label class="gestion-field">${label}<textarea name="${name}" rows="5">${esc(text||"")}</textarea></label>`;
  const grid=(...fields)=>`<div class="gestion-fields">${fields.join("")}</div>`;
  const money=n=>euro(Math.round((Number(n)||0)*100));
  const cell=x=>`<td>${esc(x)}</td>`;
  const projectRoute=view=>/^(kanban|gantt|notes-projet|equipe-projet)(?:-([a-f0-9]{32}))?$/.exec(view);
  const numberOfDay=value=>/^\d{4}-\d{2}-\d{2}$/.test(value) ? Date.parse(value+"T00:00:00Z")/86400000 : NaN;
  function plain(html) {
    const box=document.createElement("template");
    box.innerHTML=String(html||"");
    for(const node of box.content.querySelectorAll("script,style")) node.remove();
    for(const node of box.content.querySelectorAll("p,li,div,h1,h2,h3,br,tr")) node.after("\n");
    return box.content.textContent.trim();
  }

  async function load(view) {
    const route=projectRoute(view);
    if(!route) return {};
    return {extraProject:{kind:route[1],id:route[2]||"", ...(route[2]?await call("etat/projet/"+route[2]):{})}};
  }
  function tabs(view,data) {
    const project=data.extraProject?.id || (data.project ? view.slice(7) : "");
    if(!project) return "";
    return `<nav class="projet-onglets" aria-label="Vues du projet">${views.map(([key,label,glyph])=>{
      const current=view===key+"-"+project;
      return `<a href="${esc(urlFor("projet",key+"-"+project))}" ${current?'aria-current="page"':""}>
        ${icon(glyph)}<span>${label}</span></a>`;
    }).join("")}</nav>`;
  }
  function navigation(kind,id,projects) {
    return `<div class="card gestion-list-filters"><label class="gestion-field">Projet
      <select aria-label="Projet" data-projet-outil="${kind}"><option value="">Choisir un projet</option>
      ${projects.map(p=>`<option value="${esc(p.id)}" ${p.id===id?"selected":""}>${esc(p.nom)}</option>`).join("")}</select></label></div>`;
  }
  function render(data,espace) {
    if(!data.extraProject) return null;
    const {kind,id,contenu:p}=data.extraProject;
    const nav=navigation(kind,id,espace.analytique.projets);
    const add=kind==="notes-projet"?action("Nouveau document","px-note","","primary"):
      kind==="equipe-projet"?action("Ajouter un membre","px-member","","primary"):action("Nouvelle tâche","px-task","","primary");
    return title(kinds[kind],p?.projectName||"",p?add:"")+
      nav+(p ? ({kanban,gantt,"notes-projet":notes,"equipe-projet":membres})[kind](p) :
        `<div class="list-empty">Choisissez un projet pour ouvrir cette rubrique. ${link("Projets et tranches",urlFor("projet","projets"))}</div>`);
  }
  function kanban(p) {
    const owner=id=>p.members?.find(m=>m.id===id)?.name||"Sans responsable";
    return `<div class="epure-kanban">${statuses.map(([id,label])=>{
      const rows=p.tasks.filter(t=>(t.status||"todo")===id);
      return `<section class="card"><h2>${label} <small>${rows.length}</small></h2>${rows.map(t=>`<article class="epure-board-item" data-projet-carte="${esc(t.id)}">
        ${action(esc(t.title||"Tâche sans titre"),"px-task",t.id)}<small>${esc(owner(t.assignee))} · ${esc(t.priority||"Moyenne")}${t.end?" · échéance "+esc(date(t.end)):""}</small>
        <label class="gestion-field">Déplacer<select aria-label="Déplacer ${esc(t.title||"la tâche")}" data-projet-tache="${esc(t.id)}">
          ${statuses.map(([code,titre])=>`<option value="${code}" ${id===code?"selected":""}>${titre}</option>`).join("")}</select></label>
        ${actionRetirerTache(esc,t,"px-task-delete")}</article>`).join("")}
        ${rows.length?"":'<p class="caption">Aucune tâche.</p>'}</section>`;
    }).join("")}</div>`;
  }
  function gantt(p) {
    const scheduled=p.tasks.map(t=>({...t,first:numberOfDay(t.start),last:numberOfDay(t.end)}))
      .filter(t=>Number.isFinite(t.first)&&t.last>=t.first);
    const unscheduled=p.tasks.filter(t=>!scheduled.some(s=>s.id===t.id));
    if(!scheduled.length&&!unscheduled.length) return '<div class="list-empty">Aucune tâche à planifier.</div>';
    const start=Math.min(...scheduled.map(t=>t.first)), end=Math.max(...scheduled.map(t=>t.last));
    const days=(end-start+1)||1;
    const label=day=>date(new Date(day*86400000).toISOString().slice(0,10));
    const name=t=>p.members?.find(x=>x.id===t.assignee)?.name||"—";
    const view=scheduled.length ? `<div class="card gestion-card">
      <div class="card-head"><h2>Calendrier</h2><p>${label(start)} → ${label(end)}</p></div>
      ${table(["Tâche","Responsable","Début","Échéance","Avancement","Durée sur la période"],scheduled.map(t=>{
        const progress=Math.max(0,Math.min(100,Number(t.progress)||0));
        return `<tr><td>${action(esc(t.title),"px-task",t.id)}</td>${cell(name(t))}${cell(date(t.start))}${cell(date(t.end))}
          ${cell(progress+" %")}<td><div class="epure-gantt-track" aria-hidden="true"><span style="left:${(t.first-start)/days*100}%;width:${(t.last-t.first+1)/days*100}%"><i style="width:${progress}%"></i></span></div></td></tr>`;
      }),"Aucune tâche datée.")}</div>`:"";
    return view+(unscheduled.length?`<section class="card gestion-card gestion-related"><h2>À planifier</h2>${table(["Tâche","Responsable"],unscheduled.map(t=>
      `<tr><td>${action(esc(t.title),"px-task",t.id)}</td>${cell(name(t))}</tr>`),"Aucune tâche sans dates.")}</section>`:"");
  }
  function notes(p) {
    return table(["Titre","Dernière modification","Action"],p.pages.map(page=>{
      const time=Number(page.updatedAt);
      return `<tr>${cell(page.title)}${cell(time>0?new Date(time).toLocaleDateString("fr-FR"):"—")}
        <td>${action("Consulter","px-note-read",page.id)} ${action("Modifier","px-note",page.id)}</td></tr>`;
    }),"Aucun document dans ce projet.");
  }
  function membres(p) {
    return table(["Membre","Rôle","Courriel","Tâches attribuées","Action"],(p.members||[]).map(m=>`<tr>
      ${cell(m.name)}${cell(m.id===p.leadId?"Responsable · "+(m.role||""):m.role||"")}${cell(m.email||"")}
      ${cell(p.tasks.filter(t=>t.assignee===m.id).length)}<td>${action("Modifier","px-member",m.id)}</td></tr>`),"Aucun membre enregistré.");
  }
  function change(el,data) {
    if(el.dataset.projetOutil) {
      location.hash="projet/"+el.dataset.projetOutil+(el.value?"-"+el.value:"");
    } else if(el.dataset.projetTache) {
      const status=el.value;
      const snapshot=data.extraProject;
      const p=snapshot.contenu;
      const task=p.tasks.find(t=>t.id===el.dataset.projetTache);
      if(!task||!statuses.some(([code])=>code===status)||task.status===status) return;
      const progress=status==="done"?100:task.status==="done"?0:task.progress;
      el.disabled=true;
      return save(snapshot,{...p,tasks:p.tasks.map(t=>t===task?{...task,status,progress,updatedAt:Date.now()}:t)},"Tâche déplacée.")
        .catch(e=>{el.value=task.status; throw e;}).finally(()=>{el.disabled=false;});
    }
  }
  async function save(s,p,message) {
    await call("etat/projet/"+s.id,{revision:s.revision,contenu:p});
    await refresh(message);
  }
  function taskForm(s,key) {
    const p=s.contenu,old=p.tasks.find(t=>t.id===key)||{};
    const people=(p.members||[]).map(m=>[m.id,m.name]);
    form(old.id?"Modifier la tâche":"Nouvelle tâche",
      actionRetirerTache(esc,old,"px-task-delete",true)+field("title","Intitulé",old.title,"text","required")+
      grid(pick("status","État",statuses,old.status||"todo"),
        pick("assignee","Responsable",people,old.assignee,"Sans responsable"),
        pick("priority","Priorité",["Basse","Moyenne","Haute","Urgente"].map(l=>[l,l]),old.priority||"Moyenne"),
        field("tag","Étiquette",old.tag),field("start","Début",old.start||iso(),"date","required"),
        field("end","Échéance",old.end||iso(),"date","required"),field("progress","Avancement (%)",old.progress||0,"number",'min="0" max="100" step="1"'),
        field("budget","Budget (€)",old.budget||0,"number",'min="0" step="0.01"'))+
      note("notes","Notes",old.notes),async f=>{
        if(f.end<f.start) throw Error("L’échéance précède le début.");
        const task={...old,...f,id:old.id||newId(),deps:old.deps||[],attachments:old.attachments||[],
          budget:Number(f.budget||0),progress:f.status==="done"?100:Number(f.progress||0),updatedAt:Date.now()};
        const tasks=old.id?p.tasks.map(t=>t===old?task:t):[...p.tasks,task];
        await save(s,{...p,tasks},"Tâche enregistrée.");
      });
  }
  function act(name,key,data) {
    const s=data.extraProject, p=s?.contenu;
    if(!p) return;
    if(name==="px-task") return taskForm(s,key);
    if(name==="px-task-delete") return confirmerRetraitTache({esc,date,call,refresh,statuses},s.id,key);
    if(name==="px-note-read") {
      const page=p.pages.find(x=>x.id===key);
      if(page) form(page.title,`<p class="gestion-notes">${esc(plain(page.html))}</p>`,async()=>{},"Fermer");
    }
    if(name==="px-note") {
      const page=p.pages.find(x=>x.id===key)||{}, text=plain(page.html);
      return form(page.id?"Modifier le document":"Nouveau document",field("title","Titre",page.title,"text","required")+
        note("body","Texte",text)+(page.id?'<p class="caption">Si vous modifiez le texte, la nouvelle version reprend une mise en forme simple.</p>':""),async f=>{
        const html=page.id&&f.body===text?page.html:f.body.split(/\r?\n/).map(line=>`<p>${esc(line)}</p>`).join("");
        const record={...page,id:page.id||newId(),title:f.title,html,emoji:page.emoji||"📄",updatedAt:Date.now()};
        const pages=page.id?p.pages.map(x=>x===page?record:x):[...p.pages,record];
        await save(s,{...p,pages,selectedPageId:record.id},"Document enregistré.");
      });
    }
    if(name==="px-member") {
      const m=p.members?.find(x=>x.id===key)||{};
      return form(m.id?"Modifier le membre":"Ajouter un membre",grid(field("name","Nom",m.name,"text","required"),
        field("role","Rôle",m.role),field("email","Courriel",m.email,"email"))+
        `<label class="check"><input type="checkbox" name="lead" ${m.id===p.leadId?"checked":""}>Responsable du projet</label>`,async f=>{
        const name=f.name.trim();
        if(!name) throw Error("Saisissez le nom du membre.");
        const initials=name.split(/\s+/).slice(0,2).map(s=>s[0].toUpperCase()).join("");
        const record={...m,id:m.id||newId(),name,role:f.role.trim(),email:f.email.trim(),initials,color:m.color||"#e7d3c2"};
        const rows=m.id?p.members.map(x=>x===m?record:x):[...(p.members||[]),record];
        const leadId=f.lead==="on"?record.id:p.leadId===record.id?"":p.leadId;
        await save(s,{...p,leadId,members:rows.map(x=>({...x,lead:x.id===leadId}))},"Équipe mise à jour.");
      });
    }
  }
  return {load,render,change,act,projectRoute,tabs};
}

