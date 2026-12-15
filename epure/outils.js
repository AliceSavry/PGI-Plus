import {piecesEcriture,renduPieces} from "./assets/compta-pieces.js";
import {actionRetirerTache,confirmerRetraitTache} from "./assets/projet-retirer-carte.js";

// Les vues Solution Plus utilisent les services du dossier. Les calculs de
// pièces, de TVA et d'échéances restent dans le moteur métier.
export function outils({esc, euro, date, title, action, table, field, sel, form,call, refresh, newId}) {
  const etats = [["backlog","Idées"],["todo","À faire"],["doing","En cours"],["done","Terminé"]];
  const today = () => new Date().toLocaleDateString("sv-SE");
  const val = value => 'value="'+esc(value??"")+'"';
  const option = (name,label,value="") => `<label>${label}<input name="${name}" maxlength="180" ${val(value)}></label>`;
  const primary = (label,name,id="") => action(label,name,id,"primary");
  const target = id => encodeURIComponent(id);
  const activeRisk = data => data.contenu.dossiers.find(d=>d?.id===data.contenu.active);
  const rowsFrom = (data,key) => Array.isArray(data?.[key]) ? data[key] : [];
  const visibleRisk = r=>r && String(r.title||"").trim();

  async function load(app, view) {
    if (app==="compta" && (view==="journaux" || view.startsWith("journaux-piece-"))) {
      return {books:await call("journaux")};
    }
    if (app==="risk") return {risk:await call("etat/risk")};
    if (app==="projet" && view.startsWith("projet-")) return {project:await call("etat/projet/"+target(view.slice(7)))};
    return {};
  }

  function riskSummary(data) {
    const dossier=activeRisk(data), state=dossier?.state;
    return {nom:dossier?.name || "Aucun registre actif", fiches:rowsFrom(state,"risks").filter(visibleRisk).length,
      actions:rowsFrom(state,"actions").filter(a=>a?.text?.trim()).length,
      avecResponsable:rowsFrom(state,"risks").filter(r=>visibleRisk(r) && r.owner?.trim()).length};
  }

  function lignesJournal(entry,focus="") {
    const canAnnotate=entry.tenue&&entry.statut==="validee"&&/^[a-f0-9]{32}$/.test(entry.id);
    return table(["Compte","Auxiliaire enregistré","Libellé","Débit","Crédit","Tiers identifié · Note interne"],entry.lignes.map(l=>{
      const aux=l.auxiliaire_enregistre;
      const auxText=l.tiers?(aux?[aux.compte,aux.libelle].filter(Boolean).join(" · "):l.tiers+" (intitulé indisponible)"):"—";
      const note=l.tiers_interne;
      const key=JSON.stringify([entry.bookId,entry.id,l.id]);
      const annotation=canAnnotate&&!l.tiers&&/^[a-f0-9]{32}$/.test(l.id)?
        (note?'<strong>'+esc(note.nom)+'</strong><br><small>'+esc(note.type+" · hors écriture et hors FEC"+
          (note.enregistre_le?" · "+date(note.enregistre_le.slice(0,10)):""))+'</small><br>':"")+
        action(note?"Modifier le tiers identifié…":"Identifier un tiers…","cp-tiers-interne",key):"—";
      return `<tr><td>${esc(l.compte)}${focus&&focus===l.id?'<br><small class="state">Ligne ouverte</small>':""}</td>
        <td>${esc(auxText)}</td><td>${esc(l.libelle)}</td><td class="money">${euro(l.debit)}</td>
        <td class="money">${euro(l.credit)}</td><td>${annotation}</td></tr>`;
    }),"Aucune ligne.");
  }
  function sourceJournal(entry) {
    if(!entry.tenue||entry.origine!=="gestion_plus"||!entry.document_source) return "";
    const route=entry.journal==="BQ"?"reglements-":"piece-";
    return '<a class="button" href="#gestion/'+route+encodeURIComponent(entry.document_source)+'">Ouvrir la source Gestion Plus</a>';
  }
  function render(app,view,data,espace,selection) {
    if (data.books) {
      const entries=data.books.flatMap((book,b)=>book.ecritures.map((entry,i)=>({
        ...entry,book:book.nom,bookId:book.id,tenue:book.tenue_solution,key:b+"-"+i
      })));
      const direct=view.startsWith("journaux-piece-");
      let focus=[];
      if(direct) try {focus=JSON.parse(decodeURIComponent(view.slice("journaux-piece-".length)));} catch {}
      const entry=direct?entries.find(e=>e.bookId===focus?.[0]&&e.id===focus?.[1]):entries.find(e=>e.key===selection);
      const reader=renduPieces(esc,piecesEcriture(entry));
      const numeroPiece=entry?.numero_piece_achat
        ? `<p><strong>N° de pièce achat : ${esc(entry.numero_piece_achat)}</strong></p>` : "";
      if(direct) {
        const retour={"grand-livre":"Retour au grand livre","grand-livre-auxiliaire":"Retour au grand livre auxiliaire",
          "declarations-tva":"Retour à la préparation de TVA"};
        const back='<a class="button" href="#compta/'+(Object.hasOwn(retour,focus?.[2])?focus[2]:"journaux")+'">'+
          (Object.hasOwn(retour,focus?.[2])?retour[focus[2]]:"Retour aux journaux")+'</a>';

        if(!entry) return title("Écriture introuvable","Vérifiez le dossier comptable ou actualisez les états.",back);
        const reverse=entry.tenue&&entry.statut==="validee"&&!entry.extourne_de&&!entry.extourne_par;
        const openDraft=entry.tenue&&entry.statut!=="validee"?primary("Ouvrir cette écriture au brouillard","cp-brouillard-detail",entry.id):"";
        return title(entry.libelle||entry.reference||"Détail de l’écriture",entry.book+" · "+entry.journal+" · "+date(entry.date),
          back+(reverse?primary("Préparer une contrepassation…","cp-extourne",entry.key):"")+openDraft+sourceJournal(entry))+
          `<section class="card gestion-card ${reader?"cp-detail-piece-grid":""}"><div><p class="caption">N° ${esc(entry.numero||"—")} · Pièce ${esc(entry.reference||"—")} · ${esc(entry.statut)}</p>
          ${numeroPiece}
          ${entry.date_piece?`<p class="caption">Date de pièce : ${date(entry.date_piece)}${entry.date_validation?" · Validation : "+date(entry.date_validation):""}
            ${entry.valideur?" · "+esc(entry.valideur):""}</p>`:""}
          ${entry.statut==="validee"?'<p>Écriture validée définitivement (PCG, art. 1031-3). Pour corriger : préparez une contrepassation, puis saisissez séparément la nouvelle écriture correcte si nécessaire.</p>':""}
          ${entry.extourne_par?`<p>Contrepassée par ${esc(entry.extourne_par)}</p>`:""}
          ${lignesJournal(entry,focus?.[3])}</div>${reader}</section>`;
      }
      return title("Journaux enregistrés","Consultation des écritures du dossier comptable partagé",
        action("Mettre à jour","cp-actualiser")+primary("Ouvrir le brouillard","cp-ouvrir-brouillard"))+
        `<div class="work-columns${reader?" cp-avec-piece":""}"><div>${table(["Dossier comptable","Journal","Date","Écriture","N° de pièce achat","Statut"],entries.map(e=>
          `<tr><td>${esc(e.book)}</td><td>${esc(e.journal)}</td><td>${date(e.date)}</td><td>${action(esc(e.reference||e.libelle||e.id),"journal-detail",e.key)}</td><td>${esc(e.numero_piece_achat||"—")}</td><td>${esc(e.statut)}</td></tr>`),"Aucune écriture enregistrée dans ce dossier comptable.")}</div>
        <aside class="card details" ${entry?"":"hidden"}>${entry?`<div class="card-head"><h2>${esc(entry.libelle)}</h2>${action("Fermer","journal-detail")}</div><div class="${reader?"cp-detail-piece-grid":"stack"}"><div>
          ${entry.numero?`<p class="caption">${esc(entry.numero)}${entry.date_validation?" · Validée le "+date(entry.date_validation):""}
            ${entry.valideur?" · "+esc(entry.valideur):""}</p>`:""}
          ${numeroPiece}
          ${lignesJournal(entry)}
          ${entry.motif?`<p class="gestion-notes">${esc(entry.motif)}</p>`:""}
          ${entry.extourne_par?`<p class="caption">Contrepassée par ${esc(entry.extourne_par)}</p>`:""}
          ${entry.tenue&&entry.statut==="validee"&&!entry.extourne_de&&!entry.extourne_par?
            action("Préparer une contrepassation…","cp-extourne",entry.key):""}${sourceJournal(entry)}</div>${reader}</div>`:""}</aside></div>`;
    }
    if (data.project) {
      const p=data.project.contenu, labels=Object.fromEntries(etats);
      return title(p.projectName,"Tâches et suivi du projet",action("Renommer","renommer-projet")+primary("Nouvelle tâche","tache"))+
        `<div class="task-summary">${etats.map(([k,label])=>`<div><strong>${p.tasks.filter(t=>t.status===k).length}</strong><span>${label}</span></div>`).join("")}</div>`+
        table(["Tâche","État","Priorité","Échéance","Actions"],p.tasks.map(t=>`<tr data-projet-carte="${esc(t.id)}"><td>${action(esc(t.title||"Tâche sans titre"),"tache",t.id)}</td><td><span class="state">${esc(labels[t.status]||t.status)}</span></td><td>${esc(t.priority)}</td><td>${date(t.end)}</td><td>${actionRetirerTache(esc,t,"projet-retirer-tache")}</td></tr>`),"Aucune tâche. Ajoutez la première étape du projet.");
    }
    if (app==="risk" && view==="actions") {
      const dossier=activeRisk(data.risk);
      if (!dossier) return title("Plan d’actions","Aucun diagnostic actif.");
      const actions=rowsFrom(dossier.state,"actions").map((a,i)=>({...a,index:i})).filter(a=>a.text || a.question || a.owner || a.deadline);
      return title("Plan d’actions",dossier.name,primary("Nouvelle action","action-risque"))+
        table(["Action","Responsable","Échéance","Avancement"],actions.map(a=>`<tr><td>${action(esc(a.text||a.question||"Action à préciser"),"action-risque",a.index)}</td><td>${esc(a.owner)}</td><td>${esc(a.deadline)}</td><td><span class="state">${esc(a.progress||"À faire")}</span></td></tr>`),"Aucune action renseignée.");
    }
    if (app==="risk" && view==="atelier") {
      const dossier=activeRisk(data.risk);
      if (!dossier) return title("Registre des risques","Aucun diagnostic actif dans cette sauvegarde.");
      const risks=rowsFrom(dossier.state,"risks").filter(visibleRisk);
      return title("Registre des risques",dossier.name,primary("Nouveau risque","risque"))+
        table(["Risque","Catégorie","Responsable","Plan d’action"],risks.map(r=>`<tr><td>${action(esc(r.title),"risque",r.id)}</td><td>${esc(r.category)}</td><td>${esc(r.owner)}</td><td>${esc(r.plan)}</td></tr>`),"Aucune fiche de risque enregistrée dans ce diagnostic.");
    }
    return null;
  }

  async function act(name,key,data,espace,view) {
    if (name==="projet-retirer-tache" && data.project && view.startsWith("projet-")) {
      await confirmerRetraitTache({esc,date,call,refresh,statuses:etats},view.slice(7),key);
    } else if (name==="tache") {
      const state=data.project, project=state.contenu, old=project.tasks.find(t=>t.id===key);
      form(old?"Modifier la tâche":"Nouvelle tâche",actionRetirerTache(esc,old,"projet-retirer-tache",true)+field("title","Intitulé","text",val(old?.title))+sel("status","État",etats,old?.status||"todo")+
        sel("priority","Priorité",["Basse","Moyenne","Haute","Urgente"].map(p=>[p,p]),old?.priority||"Moyenne")+
        field("start","Début","date",val(old?.start||today()))+field("end","Échéance","date",val(old?.end||today())),async d=>{
          if (d.end<d.start) throw Error("L’échéance précède le début.");
          const fresh={id:newId(),assignee:project.leadId||"",tag:"",budget:0,notes:"",deps:[],attachments:[],progress:0};
          const task={...(old||fresh),...d,updatedAt:Date.now()};
          if (task.status==="done") task.progress=100;
          else if (old?.status==="done") task.progress=0;
          const tasks=old?project.tasks.map(t=>t.id===old.id?task:t):[...project.tasks,task];
          await call("etat/projet/"+target(view.slice(7)),{revision:state.revision,contenu:{...project,tasks}});
          await refresh("Tâche enregistrée.");
        });
    } else if (name==="action-risque") {
      const state=data.risk, root=state.contenu, dossier=activeRisk(state), sheet=dossier.state||{}, actions=rowsFrom(sheet,"actions");
      const old=key!=="" ? actions[Number(key)] : null;
      form(old?"Modifier l’action":"Nouvelle action",field("text","Action à mener","text",val(old?.text))+option("owner","Responsable",old?.owner)+
        option("deadline","Échéance (jj/mm/aaaa)",old?.deadline)+sel("progress","Avancement",["À faire","En cours","Réalisée"].map(x=>[x,x]),old?.progress||"À faire"),async d=>{
          const next=[...actions];
          const empty=actions.findIndex(a=>!a.text && !a.question && !a.owner && !a.deadline);
          const index=old ? Number(key) : empty<0 ? next.length : empty;
          next[index]={...next[index],...d};
          await call("etat/risk",{revision:state.revision,contenu:{...root,dossiers:root.dossiers.map(r=>r===dossier?{...dossier,state:{...sheet,actions:next}}:r)}});
          await refresh("Action enregistrée.");
        });
    } else if (name==="renommer-projet") {
      const state=data.project;
      form("Renommer le projet",field("nom","Nom du projet","text",'maxlength="180" '+val(state.contenu.projectName)),async d=>{
        await call("etat/projet/"+target(view.slice(7)),{revision:state.revision,contenu:{...state.contenu,projectName:d.nom}});
        await refresh("Nom du projet et de sa section analytique mis à jour.");
      });
    } else if (name==="risque") {
      const state=data.risk, root=state.contenu, dossier=activeRisk(state), sheet=dossier.state||{}, risks=rowsFrom(sheet,"risks");
      const old=key ? risks.find(r=>String(r.id)===key) : null;
      const score=(n,label,min,max)=>field(n,label,"number",`min="${min}" max="${max}" step="1" ${val(old?.[n]??"")}`);
      form(old?"Modifier le risque":"Nouveau risque",field("title","Intitulé","text",val(old?.title))+option("category","Catégorie",old?.category)+
        option("owner","Responsable",old?.owner)+option("plan","Plan d’action",old?.plan)+score("frequency","Fréquence (1 à 5)",1,5)+
        score("social","Impact social (0 à 5)",0,5)+score("economic","Impact économique (0 à 5)",0,5)+score("environmental","Impact environnemental (0 à 5)",0,5)+score("control","Maîtrise (0 à 5)",0,5),async d=>{
          for (const k of ["frequency","social","economic","environmental","control"]) d[k]=Number(d[k]);
          const id=old?.id??risks.reduce((next,r)=>Math.max(next,Number(r.id)+1||1),sheet.next_risk_id||1);
          const risk={...old,...d,id};
          const next={...sheet,risks:old?risks.map(r=>r.id===id?risk:r):[...risks,risk]};
          if (!old) next.next_risk_id=id+1;
          await call("etat/risk",{revision:state.revision,contenu:{...root,dossiers:root.dossiers.map(r=>r===dossier?{...dossier,state:next}:r)}});
          await refresh("Fiche de risque enregistrée.");
        });
    } else return false;
    return true;
  }
  return {load,render,act,riskSummary};
}
