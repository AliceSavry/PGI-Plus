const today=()=>new Date().toLocaleDateString("sv-SE");
const dayName=new Intl.DateTimeFormat("fr-FR",{weekday:"short",day:"numeric",month:"short",timeZone:"UTC"});
const fullDay=new Intl.DateTimeFormat("fr-FR",{dateStyle:"full",timeZone:"UTC"});
const hours=new Intl.NumberFormat("fr-FR",{maximumFractionDigits:2});
function shift(day,count) {
  const d=new Date(day+"T12:00:00Z");
  d.setUTCDate(d.getUTCDate()+count);
  return d.toISOString().slice(0,10);
}
const monday=day=>shift(day,-((new Date(day+"T12:00:00Z").getUTCDay()+6)%7));
function month(day,delta=0) {
  const first=new Date(day.slice(0,7)+"-01T12:00:00Z");
  first.setUTCMonth(first.getUTCMonth()+delta);
  const a=first.toISOString().slice(0,10);
  first.setUTCMonth(first.getUTCMonth()+1);
  return [a,shift(first.toISOString().slice(0,10),-1)];
}

export function planification({esc,date,euro,action,link,table,title,metrics,icon,call,gestion,form,refresh,show,newId,urlFor,notify}) {
  let data, roster, mode="list", anchor=today(), range=month(anchor), detail="", selected=new Set();
  let filters={}, panel="", draft=null, folder=null, folderSource=null;
  const money=n=>euro(Math.round((n||0)*100));
  const options=arr=>arr.map(x=>[x,x]);
  const api=(path,body)=>call("planif/"+path,body);
  const exportURL=(format,rows)=>"api/planif/export?"+new URLSearchParams([["format",format],...(rows?.length===0?[["vide","1"]]:(rows||[]).map(id=>["id",id]))]);
  const piece=(id,label)=>link(esc(label),urlFor("gestion","piece-"+encodeURIComponent(id)));
  const label=s=>s.title || s.item_names.join(", ") || s.event_type;
  const get=id=>data.slots.find(s=>s.id===id);
  const primary=(caption,name,key="")=>action(caption,name,key,"primary");
  const input=(name,label,type="text",value="",attr="")=>`<label class="plan-field">${label}<input name="${name}" type="${type}" value="${esc(value??"")}" ${attr}></label>`;
  const select=(name,label,opts,value="",empty="")=>`<label class="plan-field">${label}<select name="${name}" aria-label="${esc(label)}">
    ${empty?`<option value="">${esc(empty)}</option>`:""}${opts.map(([id,text])=>`<option value="${esc(id)}" ${String(id)===String(value)?"selected":""}>${esc(text)}</option>`).join("")}</select></label>`;
  const check=(name,label,on)=>`<label class="check"><input type="checkbox" name="${name}" ${on?"checked":""}>${label}</label>`;
  const textarea=(name,label,value)=>`<label class="plan-field">${label}<textarea name="${name}" rows="3">${esc(value||"")}</textarea></label>`;
  const derogation=()=>check("force","Maintenir la réservation malgré un conflit",false)+
    input("motif_conflit","Motif de la dérogation","text","",'maxlength="500" minlength="8"');
  function bindDerogation() {
    const {force,motif_conflit:motif}=document.querySelector("#action-form").elements;
    const sync=()=>{
      motif.closest("label").hidden=!force.checked;
      motif.disabled=!force.checked;
      motif.required=force.checked;
    };
    force.addEventListener("change",sync);
    sync();
  }
  const chosen=()=>[...selected];
  const bounds=()=>({
    day:[anchor,anchor],week:[monday(anchor),shift(monday(anchor),6)],
    month:month(anchor),period:range
  })[mode]||["","9999"];
  const visible=()=>{
    const [from,to]=bounds();
    return data.slots.filter(s=>s.date>=from && s.date<=to && (!filters.client || s.client_id===filters.client) &&
      (!filters.article || s.items.some(i=>i.item_id===filters.article)) &&
      (!filters.person || s.colleagues.includes(filters.person)) && (!filters.status || s.status===filters.status));
  };
  const commands=s=>`<div class="row-actions">
    ${s.devis?piece(s.devis,"Devis"):""}${s.facture?piece(s.facture,"Facture"):""}
    ${s.contract?link("Contrat Word",exportURL("docx",[s.contract])):""}</div>`;
  const open=s=>action(esc(label(s)),"planif-detail",s.id,"plan-name");
  const tick=s=>`<input data-plan-id="${esc(s.id)}" aria-label="Sélectionner ${esc(label(s))}" type="checkbox" ${selected.has(s.id)?"checked":""}>`;

  function list(rows) {
    return table(["Choisir","Date","Créneau","Client / Intervenants","Statut","HT","Pièces liées"],rows.map(s=>`<tr>
      <td>${tick(s)}</td><td><strong>${date(s.date)}</strong><small class="plan-line">${esc(s.start)}–${esc(s.end)}</small></td>
      <td>${open(s)}<small class="plan-line">${esc(s.event_type)}${s.conflict_note?" · Conflit":""}</small></td>
      <td>${esc(s.client_name||"—")}<small class="plan-line">${esc(s.colleagues.join(", "))}</small></td>
      <td><span class="state">${esc(s.status)}</span>${s.solution_internal||!s.to_invoice&&!s.facture?'<small class="plan-line">Hors facturation</small>':""}</td>
      <td class="money">${s.solution_internal?"—":money(s.net_amount)}</td><td>${commands(s)}</td></tr>`),"Aucun créneau sur cette vue.");
  }
  const minutes=clock=>{
    const [h,m]=String(clock).split(":").map(Number);
    return h*60+m;
  };
  const time=min=>String(Math.floor(min/60)).padStart(2,"0")+":"+String(min%60).padStart(2,"0");
  function timeGrid(rows) {
    const daily=mode==="day";
    const first=daily?anchor:monday(anchor);
    const [start,end]=data.hours.map(h=>h*60);
    const length=end-start, height=length*.88;
    const pos=m=>(m-start)/length*100;
    return `<div class="plan-week-scroll"><div class="plan-week ${daily?"plan-single-day":""}" style="--plan-height:${height}px">
      <div class="plan-hour-column" aria-hidden="true"><div></div><div>
        ${Array.from({length:Math.round(length/60)+1},(_,i)=>`<span style="top:${i*60/length*100}%">${time(start+60*i)}</span>`).join("")}</div></div>
      ${Array.from({length:daily?1:7},(_,i)=>{
        const day=shift(first,i);
        const lanes=[];
        const events=rows.filter(s=>s.date===day).map(s=>{
          const begin=Math.max(start,minutes(s.start)), finish=Math.min(end,minutes(s.end));
          const free=lanes.findIndex(t=>t<=begin);
          const lane=free<0?lanes.length:free;
          lanes[lane]=Math.max(finish,begin+40);
          return {s,begin,finish,lane};
        }).filter(({begin,finish})=>finish>begin);
        return `<section class="plan-day ${day===today()?"is-today":""}">
          <header><h3>${(daily?fullDay:dayName).format(new Date(day+"T12:00:00Z"))}</h3>
            <button data-action="planif-new-day" data-key="${day}" aria-label="Nouveau créneau le ${date(day)}">＋</button></header>
          <div class="plan-lane" data-plan-day="${day}" style="--plan-hour:${60/length*100}%">
            ${events.map(({s,begin,finish,lane})=>`<div class="plan-event" data-status="${esc(s.status)}"
              title="${esc(s.start+"–"+s.end+" · "+label(s)+" · "+s.status)}"
              style="--top:${pos(begin)}%;--height:${(finish-begin)/length*100}%;--left:${lane/lanes.length*100}%;--width:${100/lanes.length}%">
              <small>${esc(s.start)}–${esc(s.end)}${s.conflict_note?" · Conflit":""}</small>${open(s)}${tick(s)}</div>`).join("")}
          </div></section>`;
      }).join("")}</div></div>`;
  }
  function monthGrid(rows) {
    const [start,end]=month(anchor);
    const first=monday(start), last=shift(monday(end),6);
    const byDay=new Map();
    for(const slot of rows) {
      if(!byDay.has(slot.date)) byDay.set(slot.date,[]);
      byDay.get(slot.date).push(slot);
    }
    const headings=["Lun.","Mar.","Mer.","Jeu.","Ven.","Sam.","Dim."].map(label=>`<strong>${label}</strong>`).join("");
    const days=[];
    for(let day=first;day<=last;day=shift(day,1)) {
      const current=day>=start&&day<=end, events=byDay.get(day)||[], rest=events.length-3;
      days.push(`<section class="plan-month-day ${current?"":"outside"} ${day===today()?"is-today":""}">
        <button type="button" class="plan-month-number" data-action="planif-open-day" data-key="${day}"
          aria-label="Ouvrir le ${date(day)}" ${day===today()?'aria-current="date"':""}>${Number(day.slice(-2))}</button>
        ${events.slice(0,3).map(s=>`<div class="plan-month-event" data-status="${esc(s.status)}" title="${esc(s.start+" · "+label(s))}">
          <small>${esc(s.start)}</small>${open(s)}</div>`).join("")}
        ${rest>0?action(rest+" autre"+(rest>1?"s":""),"planif-open-day",day,"plan-month-more"):""}</section>`);
    }
    return `<div class="plan-week-scroll"><div class="plan-month-grid">${headings}${days.join("")}</div></div>`;
  }
  function pointer(event) {
    const lane=event.target.closest(".plan-lane");
    if(!lane||event.target.closest(".plan-event")||event.button!==0||event.pointerType==="touch") return;
    const [start,end]=data.hours.map(h=>h*60), rect=lane.getBoundingClientRect();
    const snapped=(y,min,max)=>Math.max(min,Math.min(max,
      start+15*Math.round((y-rect.top)/rect.height*(end-start)/15)));
    const from=snapped(event.clientY,start,end-15);
    const brush=document.createElement("span");
    brush.className="plan-brush";
    lane.append(brush);
    lane.setPointerCapture(event.pointerId);
    let bounds=[from,Math.min(end,from+30)];
    const draw=()=>{
      brush.style.top=(bounds[0]-start)/(end-start)*100+"%";
      brush.style.height=(bounds[1]-bounds[0])/(end-start)*100+"%";
      brush.textContent=time(bounds[0])+"–"+time(bounds[1]);
    };
    draw();
    lane.onpointermove=e=>{
      const to=snapped(e.clientY,start,end);
      bounds=[Math.min(from,to),Math.min(end,Math.max(to,from+15))];
      draw();
    };
    lane.onlostpointercapture=()=>{brush.remove(); lane.onpointermove=null; lane.onpointerup=null;};
    lane.onpointerup=()=>edit("",{day:lane.dataset.planDay,start:time(bounds[0]),end:time(bounds[1])});
  }
  function inspector(s) {
    if (!s) return '<aside class="details" hidden></aside>';
    return `<aside class="card details plan-detail"><div class="card-head"><h2>${esc(label(s))}</h2>${action("Fermer","planif-detail")}</div>
      <p class="caption">${date(s.date)} · ${esc(s.start)}–${esc(s.end)} · ${esc(s.status)}</p>
      ${s.conflict_note?`<p class="plan-warning">Conflit · ${esc(s.conflict_note)}</p>`:""}
      ${metrics([["Réservation",s.number||"—"],["Client",s.client_name||"—"],["Articles",s.item_names.join(", ")||"—"],
        ["Intervenants",s.colleagues.join(", ")||"—"],["Mode",s.mode||"—"],["Lieu",s.location||"—"],
        ["Durée",hours.format(s.duration)+" h"],["Montant HT",s.solution_internal?"Hors facturation":money(s.net_amount)],
        ["Coût prévu",s.predicted_cost==null?"—":money(s.predicted_cost)],["Coût de la quantité",s.cost_amount==null?"—":money(s.cost_amount)],
        ["Rappel",s.alarm_next?.replace("T"," · ")||"—"]])}
      ${s.notes?`<p class="plan-notes">${esc(s.notes)}</p>`:""}
      <div class="row-actions">${action("Modifier","planif-edit",s.id)}${action("Dupliquer","planif-copy",s.id)}
        ${s.status!=="Réalisé"?action("Marquer réalisé","planif-done",s.id):""}
        ${s.to_invoice&&!s.facture?action("Transférer…","planif-transfer",s.id):""}
        ${link("iCalendar",exportURL("ics",[s.id]))}${action("Lien Google Agenda","planif-google",s.id)}
        ${s.facture||s.contract?"":action("Supprimer…","planif-delete",s.id)}</div>
      ${commands(s)}
      ${s.history?.length?`<details class="plan-history"><summary>Historique</summary>${s.history.slice().reverse().map(h=>`<p><b>${esc(h.action)}</b> · ${esc(h.date)}<br>${esc(h.detail)}</p>`).join("")}</details>`:""}</aside>`;
  }

  function render(view) {
    if (view==="intervenants") return title("Intervenants","Équipe et formateurs du dossier",primary("Nouvel intervenant","planif-person"))+
      table(["Nom","Fonction","Équipe","Coordonnées","État"],roster.colleagues.map(p=>`<tr><td>${action(esc(p.name),"planif-person",p.id)}</td><td>${esc(p.role)}</td><td>${esc(p.team)}</td><td>${esc(p.email||p.phone)}</td><td>${p.active?"Actif":"Inactif"} ${p.usage.total?"":action("Supprimer…","planif-delete-person",p.id)}</td></tr>`),"Aucun intervenant enregistré.");
    const rows=visible(), live=rows.filter(s=>s.status!=="Annulé"), s=get(detail), count=selected.size;
    const dates=mode==="day"?input("anchor","Date","date",anchor,'data-plan-date'):
      mode==="week"?input("anchor","Semaine du","date",monday(anchor),'data-plan-date'):
      mode==="month"?input("month","Mois de l’agenda","month",anchor.slice(0,7),'data-plan-date'):
      mode==="period"?input("from","Du","date",range[0],'data-plan-date')+input("to","Au","date",range[1],'data-plan-date'):"";
    return title("Agenda","Rendez-vous, formations et interventions",action("Réserver plusieurs créneaux","planif-series")+
      primary(icon("plus")+"Nouveau créneau","planif-new"))+
      `<section class="plan-summary" aria-label="Indicateurs de la vue">
        ${[["Créneaux",rows.length],["Heures planifiées",hours.format(live.reduce((n,s)=>n+s.duration,0))+" h"],
           ["Montant HT",money(live.reduce((n,s)=>n+s.net_amount,0))],
           ["Réalisés à facturer",live.filter(s=>s.status==="Réalisé"&&s.to_invoice&&!s.facture&&!s.devis).length]]
          .map(([k,v])=>`<div><span>${k}</span><strong>${v}</strong></div>`).join("")}</section>
      <section class="plan-toolbar card">
        <div class="row-actions"><div class="plan-tabs" aria-label="Vue de l’agenda">${[["list","Liste"],["day","Jour"],["week","Semaine"],["month","Mois"],["period","Période"]].map(([key,name])=>
          `<button data-action="planif-view" data-key="${key}" aria-pressed="${mode===key}">${name}</button>`).join("")}</div>
        ${dates?`<div class="plan-dates"><button data-action="planif-shift" data-key="-1" aria-label="Période précédente">←</button>
          ${dates}<button data-action="planif-shift" data-key="1" aria-label="Période suivante">→</button>
          ${action(["week","day"].includes(mode)?"Aujourd’hui":"Ce mois","planif-today")}</div>`:""}
        <details class="plan-menu"><summary>Agendas et exports</summary><div class="card stack">
          ${action("Importer un agenda…","planif-import")}${action("Synchroniser un dossier…","planif-sync")}
          ${action("Adresse d’abonnement","planif-feed")}
          ${[["ics","Calendrier iCalendar"],["google","CSV Google Agenda"],["html","Liens Google Agenda"],["csv","Liste CSV"],["xlsx","Classeur Excel"]].map(([f,l])=>link(l,exportURL(f,count?chosen():rows.map(s=>s.id)))).join("")}
        </div></details></div>
        <div class="plan-filters" data-plan-filters>${select("client","Client",data.clients,filters.client,"Tous")}
        ${select("article","Produit ou service",data.articles,filters.article,"Tous")}
        ${select("person","Intervenant",data.people,filters.person,"Tous")}
        ${select("status","Statut",options(data.statuses),filters.status,"Tous")}
        ${action("Réinitialiser","planif-reset")}</div>
      </section>
      <div class="plan-selection row-actions">${action("Sélectionner la vue","planif-select")}${count?action("Désélectionner","planif-clear"):""}
        <span role="status">${count?count+" sélectionné(s)":rows.length+" créneau(x) dans la vue"}</span>
        ${count?action("Modifier la sélection…","planif-bulk")+action("Transférer la sélection…","planif-transfer"):""}
        ${action("Facturer les sessions…","planif-bill")}</div>
      ${panel}${draft?renderImport():""}
      <div class="work-columns"><div>${mode==="month"?monthGrid(rows):["day","week"].includes(mode)?timeGrid(rows):list(rows)}</div>${inspector(s)}</div>`;
  }

  function itemFields(row={},i=0) {
    const opts=[...data.articles];
    if(row.item_id&&!opts.some(a=>a[0]===row.item_id)) opts.push([row.item_id,row.item_id]);
    return `<div class="plan-item">${select("item_id","Produit ou service",opts,row.item_id,"Choisir")}
      ${input("quantity","Quantité","number",row.quantity??"",'min="0" step="0.001" placeholder="Durée"')}
      ${input("unit_price","Prix unitaire HT","number",row.unit_price??"",'min="0" step="0.0001" placeholder="Tarif du dossier"')}
      <button type="button" class="plan-remove" ${i===0?"hidden":""} aria-label="Retirer cet article">×</button></div>`;
  }
  function edit(key,{series=false,copy=false,day="",start="09:00",end="17:00"}={}) {
    const row=get(key)||{}, adding=!row.id||copy;
    const dateStart=day||row.date||(["day","week","month"].includes(mode)?anchor:today());
    const bound=`required min="${String(data.hours[0]).padStart(2,"0")}:00" max="${data.hours[1]}:00"`;
    const id=adding?newId():row.id;
    const rowType=row.solution_internal?"interne":row.event_type==="Formation"?"formation":"rdv";
    const peopleOptions=[...new Set([...data.people.map(p=>p[0]),...(row.colleagues||[])])];
    const clientOpts=[...data.clients];
    if(row.client_id&&!clientOpts.some(c=>c[0]===row.client_id)) clientOpts.push([row.client_id,row.client_name||row.client_id]);
    const weekdays=[[1,"Lun."],[2,"Mar."],[3,"Mer."],[4,"Jeu."],[5,"Ven."],[6,"Sam."],[0,"Dim."]];

    const seriesRow=(d=dateStart)=>`<div class="plan-reservation plan-form-grid">
      ${input("session_date","Date de la réservation","date",d,"required")}
      ${input("session_start","Début de la réservation","time",row.start||start,bound)}
      ${input("session_end","Fin de la réservation","time",row.end||end,bound)}
      ${select("session_status","Statut de la réservation",options(data.statuses),"Réservé")}
      ${input("session_notes","Note de la réservation")}
      <button type="button" class="plan-remove-reservation">Retirer la ligne</button></div>`;

    form(series?"Réserver plusieurs créneaux":adding?"Nouveau créneau":"Modifier le créneau",
      `<div class="plan-form-grid">${select("type","Type",[["rdv","Rendez-vous facturable"],["interne","Rendez-vous non facturable"],["formation","Journée de formation"]],rowType)}
      ${input("title","Intitulé","text",row.title,'maxlength="180"')}
      ${input("date","Jour","date",dateStart,"required")}
      ${series?input("until","Jusqu’au","date",dateStart,"required"):adding?input("repeat","Répétitions hebdomadaires","number",1,'required min="1" max="52"'):""}
      ${input("start","Début","time",row.start||start,bound)}${input("end","Fin","time",row.end||end,bound)}
      ${select("status","Statut",options(data.statuses),adding?"Réservé":row.status)}
      ${select("event_type","Type d’événement",options(data.types),row.event_type||data.types.find(t=>t==="Autre"))}
      ${select("client_id","Client",clientOpts,row.client_id,"Sans client")}
      ${select("equipment_id","Équipement",[],row.equipment_id,"Sans équipement")}
      ${select("mode","Mode",options(data.modes),row.mode||data.modes[0])}
      ${input("location","Lieu ou lien de connexion","text",row.location)}</div>
      ${series?`<fieldset class="plan-fieldset"><legend>Jours à réserver</legend><div class="row-actions">${weekdays.map(([k,l])=>check("weekday_"+k,l,k>=1&&k<=5)).join("")}</div></fieldset>`:""}
      ${series?`<details class="plan-form-section" id="planif-custom-series"><summary>Saisir les réservations une par une</summary>
        <div id="planif-custom-rows">${seriesRow()}</div><button type="button" id="planif-add-reservation">Ajouter une réservation</button></details>`:""}
      <fieldset class="plan-fieldset"><legend>Intervenants</legend><div class="row-actions">${peopleOptions.map((p,i)=>check("person_"+i,esc(p),row.colleagues?.includes(p))).join("")||"Ajoutez des intervenants dans la rubrique Intervenants."}</div></fieldset>
      ${textarea("notes","Notes de préparation",row.notes)}
      <details class="plan-form-section" open><summary>Articles et facturation</summary>
        <div id="planif-items">${(row.items?.length?row.items:[{}]).map(itemFields).join("")}</div>
        <button type="button" id="planif-add-item">Ajouter un article</button>
        <div class="plan-form-grid">${input("vat_rate","TVA (%)","number",row.vat_rate,'min="0" max="100" step="0.01" placeholder="Taux de l’article"')}
          ${input("hourly_cost","Coût horaire (€)","number",row.hourly_cost,'min="0" step="0.0001"')}
          ${input("achieved_hours","Durée réalisée (h)","number",row.achieved_hours,'min="0" step="0.001"')}
          ${select("quantity_source","Base de calcul",[["planned","Durée prévue"],["achieved","Durée réalisée"]],row.quantity_source||"planned")}</div>
        ${check("quantity_from_duration","Calculer la quantité à partir de la durée",row.quantity_from_duration)}
        ${check("to_invoice","Inclure dans la facturation des sessions",copy||row.to_invoice!==false)}
        <div class="plan-form-grid">${select("travel","Déplacement",[["blocked","Non facturable et bloqué"],["free","Non facturé"],["billed","Facturable"]],row.travel_billable?"billed":row.travel_blocked===false?"free":"blocked")}
        ${input("travel_amount","Déplacement HT","number",row.travel_amount,'min="0" step="0.01"')}${input("travel_note","Note de déplacement","text",row.travel_note)}</div>
      </details>
      <details class="plan-form-section"><summary>Rappel d’agenda</summary>${check("alarm_enabled","Activer le rappel",row.alarm_enabled)}
      <div class="plan-form-grid">${input("alarm_value","Valeur","number",row.alarm_value??15,'min="0" max="32767" step="1"')}
      ${select("alarm_type","Unité",data.alarms,row.alarm_type??1)}</div></details>
      ${derogation()}`,
      async fields=>{
        const dates=[];
        let reservations;
        if(series&&document.querySelector("#planif-custom-series").open) {
          reservations=[...document.querySelectorAll(".plan-reservation")].map(el=>
            Object.fromEntries([...el.querySelectorAll("input,select")].map(f=>[f.name.slice(8),f.value])));
          if(!reservations.length) throw Error("Ajoutez au moins une réservation.");
        } else if(series) {
          if(fields.until<fields.date||fields.until>shift(fields.date,365)) throw Error("Choisissez une période de réservation de 366 jours maximum.");
          for(let d=fields.date;d<=fields.until;d=shift(d,1)) if(fields["weekday_"+new Date(d+"T12:00:00Z").getUTCDay()]) dates.push(d);
          if(!dates.length) throw Error("Aucun jour sélectionné dans cette période.");
        } else for(let i=0;i<Number(fields.repeat||1);i++) dates.push(shift(fields.date,7*i));
        const items=[...document.querySelectorAll(".plan-item")].map(el=>Object.fromEntries([...el.querySelectorAll("input,select")].map(f=>[f.name,f.value]))).filter(i=>i.item_id);
        const result=await api("enregistrer",{...fields,id,dates,reservations,revision:adding?"":row.revision,
          solution_internal:fields.type==="interne", items, colleagues:peopleOptions.filter((p,i)=>fields["person_"+i]),
          ...Object.fromEntries(["quantity_from_duration","to_invoice","alarm_enabled","force"].map(k=>[k,!!fields[k]])),
          travel_billable:fields.travel==="billed",travel_blocked:fields.travel==="blocked"});
        if(["day","week","month"].includes(mode)) anchor=fields.date;
        if(!adding) detail=key;
        if(!location.hash.endsWith("/agenda")) location.hash="planif/agenda";
        else await refresh(result.message);
      },series?"Réserver":"Enregistrer");
    bindDerogation();
    if(series) {
      const section=document.querySelector("#planif-custom-series"), rows=document.querySelector("#planif-custom-rows");
      section.ontoggle=()=>{
        for(const field of rows.querySelectorAll("input,select")) field.disabled=!section.open;
      };
      for(const field of rows.querySelectorAll("input,select")) field.disabled=true;
      document.querySelector("#planif-add-reservation").onclick=()=>rows.insertAdjacentHTML("beforeend",seriesRow());
      rows.onclick=e=>{if(e.target.matches(".plan-remove-reservation")) e.target.closest(".plan-reservation").remove();};
    }
    const el=document.querySelector("#action-form").elements;
    const updateEquipment=()=>{
      const current=el.equipment_id.value||row.equipment_id;
      el.equipment_id.replaceChildren(new Option("Sans équipement",""),...data.equipment.filter(e=>e[2]===el.client_id.value)
        .map(e=>new Option(e[1],e[0],false,e[0]===current)));
    };
    updateEquipment();
    el.client_id.onchange=updateEquipment;
    el.type.onchange=()=>{
      if(el.type.value==="formation" && data.types.includes("Formation")) el.event_type.value="Formation";
      el.to_invoice.checked=el.type.value!=="interne";
    };
    const items=document.querySelector("#planif-items");
    document.querySelector("#planif-add-item").onclick=()=>{
      items.insertAdjacentHTML("beforeend",itemFields({},1));
      items.lastElementChild.querySelector("select").focus();
    };
    items.onclick=e=>{if(e.target.matches(".plan-remove")) e.target.closest(".plan-item").remove();};
  }

  function resultPanel(name,body) {
    return `<section class="card plan-result"><div class="card-head"><h2>${esc(name)}</h2>${action("Fermer","planif-close")}</div>${body}</section>`;
  }
  const lines=arr=>arr?.length?`<ul>${arr.map(x=>`<li>${esc(x)}</li>`).join("")}</ul>`:"";
  let transfer=null;
  function transferForm(key,monthly) {
    const [from,to]=["day","week","month","period"].includes(mode)?bounds():month(today());
    const destinations=[["invoice","Factures"],["quote","Devis"],["contrat_prestation","Contrats de prestation"],["contrat_sous_traitance","Contrats de sous-traitance"]];
    form(monthly?"Facturer les sessions":"Transférer les créneaux",
      monthly?`<div class="plan-form-grid">${input("from","Du","date",from,"required")}${input("to","Au","date",to,"required")}</div>${check("done","Sessions réalisées uniquement",true)}${check("filtered","Respecter les filtres de l’agenda",true)}`:
        select("destination","Destination",destinations,"invoice")+select("role","Notre rôle en sous-traitance",
          [["sous_traitant","Notre société sous-traitante"],["donneur_ordres","Notre société donneur d’ordres"]],"sous_traitant")+
          check("remember_role","Mémoriser ce rôle sur les fiches clients",false),async fields=>{
        if(monthly&&fields.to<fields.from) throw Error("La fin de période précède le début.");
        const filtered=fields.filtered?data.slots.filter(s=>(!filters.client||s.client_id===filters.client)&&
          (!filters.article||s.items.some(i=>i.item_id===filters.article))&&(!filters.person||s.colleagues.includes(filters.person))&&(!filters.status||s.status===filters.status)):data.slots;
        const ids=monthly?filtered.filter(s=>s.date>=fields.from&&s.date<=fields.to).map(s=>s.id):key?[key]:chosen();
        if(!ids.length) throw Error("Aucun créneau sur cette sélection.");
        const payload={ids,destination:fields.destination||"invoice",only_done:!!fields.done,role:fields.role,remember_role:!!fields.remember_role};
        const preview=await api("apercu-transfert",payload);
        transfer={...payload,revision:preview.revision};
        panel=resultPanel("Aperçu du transfert",metrics([["Créneaux éligibles",preview.count],["Clients",preview.clients],
          ["Durée prévue",hours.format(preview.hours)+" h"],["Montant HT",money(preview.total)],["Créneaux non réalisés",preview.not_done]])+
          lines(preview.skipped)+(preview.count?primary("Créer les brouillons","planif-confirm-transfer"):""));
        show();
      },"Voir l’aperçu");
  }

  function renderImport() {
    return resultPanel("Vérifier l’import d’agenda",
      `<p class="caption">${esc(draft.source)} · ${draft.preview.events} événement(s)</p>${lines(draft.preview.warnings)}
      <div class="plan-import">${draft.preview.candidates.map((c,i)=>{
        const actionable=["create","update"].includes(c.action);
        return `<fieldset class="plan-fieldset" data-import-row="${i}" ${actionable?"":"disabled"}><legend>${esc(c.summary)}</legend>
          <p>${date(c.date)} · ${esc(c.start)}–${esc(c.end)} · ${esc(c.reason||(c.action==="update"?"Mettre à jour":"Créer"))}</p>
          ${check("include","Importer",actionable)}${check("internal","Rendez-vous non facturable",c.internal)}
          <div class="plan-form-grid">${select("client_id","Client",data.clients,c.client_id,"Choisir")}
          ${select("item_id","Produit ou service",data.articles,c.item_id,"Choisir")}
          ${input("quantity","Quantité","number","",'step="0.001" min="0"')}${input("unit_price","Prix HT","number","",'step="0.0001" min="0"')}</div></fieldset>`;
      }).join("")}</div>${primary("Importer les événements retenus","planif-apply-import")}`);
  }
  async function previewCalendar(text,source) {
    const preview=await api("apercu-import",{text,source});
    draft={preview,text,source};
    panel="";
    show();
  }
  async function readExternalCalendar(address) {
    let response;
    const controller=new AbortController();
    const timeout=setTimeout(()=>controller.abort(),15000);
    try {
      response=await fetch(address,{credentials:"omit",referrerPolicy:"no-referrer",signal:controller.signal});
      if(!response.ok) throw Error("L’agenda publié est indisponible.");
      return await response.text();
    } catch (error) {
      if(error.name==="TypeError"||error.name==="AbortError") {
        throw Error("Le navigateur n’a pas pu lire cette adresse. Téléchargez le fichier iCalendar puis sélectionnez-le ici.");
      }
      throw error;
    } finally { clearTimeout(timeout); }
  }
  function importForm() {
    form("Importer un agenda",
      `<p>Choisissez un fichier exporté depuis Apple Calendrier, Outlook ou Google Agenda, ou saisissez l’adresse d’un agenda publié. Les liens NetYParéo Ecofac sont lus par Solution Plus.</p>
      ${input("file","Fichier iCalendar","file","",'accept=".ics,.ical,.ifb,.txt,text/calendar"')}
      ${input("url","Adresse HTTPS de l’agenda","url","",'autocomplete="off"')}`,async fields=>{
        const file=fields.file;
        if(file?.size) return previewCalendar(await file.text(),file.name);
        if(!fields.url) throw Error("Choisissez un fichier ou renseignez une adresse.");
        const url=new URL(fields.url);
        if(!["https:","webcal:"].includes(url.protocol)||url.username||url.password) {
          throw Error("Indiquez une adresse iCalendar HTTPS ou webcal, sans identifiants.");
        }
        if(url.hostname==="mon-espace.ecofac.fr") {
          const calendar=await api("lire-ecofac",{url:url.href});
          return previewCalendar(calendar.text,calendar.source);
        }
        const address=url.protocol==="webcal:"?"https:"+url.href.slice(7):url.href;
        await previewCalendar(await readExternalCalendar(address),"Agenda en ligne");
      },"Prévisualiser");
  }


  async function act(name,key) {
    switch(name) {
    case "planif-view": mode=key; show(); break;
    case "planif-open-day": anchor=key; mode="day"; show(); document.querySelector("[data-plan-date]")?.focus(); break;
    case "planif-today": anchor=today(); range=month(anchor); show(); break;
    case "planif-shift":
      if(mode==="day"||mode==="week") anchor=shift(anchor,(mode==="day"?1:7)*Number(key));
      else if(mode==="month") anchor=month(anchor,Number(key))[0];
      else range=month(range[0],Number(key));
      show(); break;
    case "planif-reset": filters={}; show(); break;
    case "planif-select": visible().forEach(s=>selected.add(s.id)); show(); break;
    case "planif-clear": selected.clear(); show(); break;
    case "planif-close": panel=""; draft=null; folder=null; transfer=null; show(); break;
    case "planif-detail":
      { const previous=detail; detail=key; show();
        const target=key?document.querySelector(".plan-detail button"):
          [...document.querySelectorAll('[data-action="planif-detail"]')].find(b=>b.dataset.key===previous);
        target?.focus();
        break; }
    case "planif-new": edit(""); break;
    case "planif-new-day": edit("",{day:key}); break;
    case "planif-series": edit("",{series:true}); break;
    case "planif-edit": edit(key); break;
    case "planif-copy": edit(key,{copy:true}); break;
    case "planif-bulk":
      form("Modifier la sélection",
        `<p>${selected.size} créneau(x). Seuls les champs renseignés changent.</p>`+
        select("status","Statut",options(data.statuses),"","Conserver")+
        select("client_id","Client",data.clients,"","Conserver")+
        select("item_id","Produit ou service",data.articles,"","Conserver")+
        select("colleague","Intervenant principal",data.people,"","Conserver")+
        derogation(),async fields=>{
          const {force,motif_conflit,...changes}=fields;
          const result=await api("modifier",{operation:"bulk",ids:chosen(),changes:Object.fromEntries(Object.entries(changes).filter(([,v])=>v)),force:!!force,motif_conflit});
          await refresh(result.message);
        });
      bindDerogation();
      break;
    case "planif-done":
      { const r=await api("modifier",{operation:"bulk",ids:[key],changes:{status:"Réalisé"}});
        await refresh(r.message); break; }
    case "planif-delete":
      form("Supprimer le créneau",`<p>Confirmer la suppression de « ${esc(label(get(key)))} » le ${date(get(key).date)} ?</p>`,async()=>{
        const r=await api("modifier",{operation:"delete",ids:[key]});
        selected.delete(key); detail=""; await refresh(r.message);
      },"Confirmer la suppression");
      break;
    case "planif-bill": transferForm("",true); break;
    case "planif-transfer": transferForm(key,false); break;
    case "planif-confirm-transfer":
      { if(!transfer) break;
        const payload=transfer;
        transfer=null;
        let result;
        try { result=await api("transferer",payload); }
        catch(error) { transfer=payload; throw error; }
        panel=resultPanel("Brouillons créés",`<div class="row-actions">${(result.pieces||[]).map(d=>piece(d.id,d.nom)).join("")}
          ${(result.contracts||[]).map(d=>link(esc(d.title),exportURL("docx",[d.id]))).join("")}</div>`+lines(result.skipped));
        selected.clear();
        await refresh("Transfert enregistré.");
        break; }
    case "planif-person":
      { const p=roster.colleagues.find(p=>p.id===key)||{};
        form(p.id?"Modifier l’intervenant":"Nouvel intervenant",
          input("id","Code intervenant","text",p.id,p.id?"readonly":"")+input("name","Nom","text",p.name,"required")+input("role","Fonction","text",p.role)+
          input("team","Équipe","text",p.team)+input("email","Courriel","email",p.email)+
          input("phone","Téléphone","tel",p.phone)+input("mobile","Portable","tel",p.mobile)+
          textarea("notes","Notes",p.notes)+check("active","Intervenant actif",p.active!==false),async d=>{
            const r=await gestion("colleagues",{...d,active:!!d.active,colleague_id:p.id});
            await refresh(r.message);
          }); break; }
    case "planif-delete-person":
      { const person=roster.colleagues.find(p=>p.id===key);
        form("Supprimer l’intervenant",`<p>Confirmer la suppression de « ${esc(person.name)} » ?</p>`,async()=>{
          const r=await api("supprimer-intervenant",{id:key}); await refresh(r.message);
        },"Confirmer la suppression"); break; }
    case "planif-import": importForm(); break;
    case "planif-apply-import":
      { if(!draft) break;
        const choices=Object.fromEntries([...document.querySelectorAll("[data-import-row]:not(:disabled)")].map(el=>{
          const fields=Object.fromEntries([...el.querySelectorAll("input,select")].map(f=>[f.name,f.type==="checkbox"?f.checked:f.value]));
          return [draft.preview.candidates[Number(el.dataset.importRow)].uid,fields];
        }));
        const previous=draft;
        draft=null;
        let r;
        try { r=await api("importer",{text:previous.text,source:previous.source,choices}); }
        catch(error) { draft=previous; throw error; }
        panel=resultPanel("Import d’agenda",metrics([["Créés",r.created],["Mis à jour",r.updated],["Identiques",r.unchanged],["Ignorés",r.skipped]])+
          lines([...(r.notes||[]),...(r.errors||[])])+(folder?action("Écrire l’agenda mis à jour","planif-write-folder"):""));
        await refresh("Import terminé.");
        break; }
    case "planif-feed":
      { const href=new URL("api/planif/abonnement.ics",location.href).href;
        panel=resultPanel("S’abonner au calendrier",
          `<p class="caption">Copiez cette adresse dans Apple Calendrier, Outlook ou un lecteur d’agendas prenant en charge l’accès à votre serveur Solution Plus. Le flux est en lecture seule.</p>
          ${input("adresse","Adresse du calendrier","url",href,"readonly")}<div class="row-actions">${action("Copier l’adresse","planif-copy-link")}${link("Télécharger le calendrier",exportURL("ics"))}</div>`);
        show(); break; }
    case "planif-google":
      { const r=await api("google?id="+encodeURIComponent(key));
        panel=resultPanel("Google Agenda",input("adresse","Lien à copier","url",r.url,"readonly")+
          `<div class="row-actions">${action("Copier le lien","planif-copy-link")}<a class="button" rel="noopener noreferrer" target="_blank" href="${esc(r.url)}">Ouvrir dans Google Agenda</a></div>`);
        show(); break; }
    case "planif-copy-link":
      { const field=document.querySelector('.plan-result input[name="adresse"]');
        try {
          await navigator.clipboard.writeText(field.value);
          notify("Adresse copiée.");
        } catch {
          field.focus(); field.select();
          notify("Adresse sélectionnée. Utilisez la commande Copier du navigateur.");
        }
        break; }
    case "planif-sync":
      { if(!window.showDirectoryPicker) {
          panel=resultPanel("Synchroniser par fichier",`<p>Importez le fichier iCalendar de votre dossier partagé, puis téléchargez l’agenda mis à jour dans ce dossier.</p>
            <div class="row-actions">${action("Importer le fichier","planif-import")}${link("Télécharger l’agenda",exportURL("ics"))}</div>`); show(); break;
        }
        try { folder=await window.showDirectoryPicker({mode:"readwrite"}); }
        catch(e) { if(e.name==="AbortError") break; throw e; }
        folderSource=null;
        for(const name of ["gestion-plus-planning.ics","compta-plus-planning.ics"]) {
          try { folderSource=await (await folder.getFileHandle(name)).getFile(); break; }
          catch(e) { if(e.name!=="NotFoundError") throw e; }
        }
        if(folderSource) await previewCalendar(await folderSource.text(),folderSource.name);
        else {
          panel=resultPanel("Publier dans le dossier partagé",
            `<p>Créer gestion-plus-planning.ics dans « ${esc(folder.name)} ».</p>${primary("Écrire l’agenda","planif-write-folder")}`);
          show();
        }
        break; }
    case "planif-write-folder":
      { if(!folder) break;
        const response=await fetch(exportURL("ics"));
        if(!response.ok) throw Error("Le calendrier n’a pas pu être préparé.");
        const calendarName="gestion-plus-planning.ics";
        if(folderSource) {
          const latest=await (await folder.getFileHandle(folderSource.name)).getFile();
          if(latest.lastModified!==folderSource.lastModified||latest.size!==folderSource.size)
            throw Error("Le calendrier partagé a changé. Relisez le dossier avant d’écrire.");
          const backup=await folder.getFileHandle(folderSource.name+".bak",{create:true});
          const backupWriter=await backup.createWritable();
          await backupWriter.write(folderSource);
          await backupWriter.close();
        }
        const handle=await folder.getFileHandle(calendarName,{create:true});
        const writer=await handle.createWritable();
        await writer.write(await response.blob());
        await writer.close();
        panel=resultPanel("Dossier partagé",`<p>${calendarName} enregistré dans « ${esc(folder.name)} ».</p>`);
        folder=null;
        show();
        break; }
    }
  }

  function change(el) {
    if(el.matches("[data-plan-id]")) {
      const key=el.dataset.planId;
      if(el.checked) selected.add(key); else selected.delete(key);
      show();
      [...document.querySelectorAll("[data-plan-id]")].find(input=>input.dataset.planId===key)?.focus();
    } else if(el.matches("[data-plan-date]")&&el.value) {
      if(el.name==="anchor") anchor=el.value;
      else if(el.name==="month") anchor=el.value+"-01";
      else {
        const i=el.name==="from"?0:1;
        range[i]=el.value;
        if(range[1]<range[0]) range[1-i]=el.value;
      }
      show();
    } else if(el.closest("[data-plan-filters]")) {
      filters[el.name]=el.value;
      show();
      document.querySelector(`[data-plan-filters] select[name="${el.name}"]`)?.focus();
    }
  }
  async function load(view) {
    const overview=api("espace");
    if(view==="intervenants") {
      const [d,r]=await Promise.all([overview,gestion("colleagues")]);
      return {data:d,roster:r.data};
    }
    return {data:await overview};
  }
  function update(snapshot) {
    data=snapshot.data;
    roster=snapshot.roster;
    selected=new Set([...selected].filter(id=>get(id)));
  }
  return {act,change,load,update,render,pointer};
}

