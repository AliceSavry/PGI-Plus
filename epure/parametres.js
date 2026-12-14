export function parametresDossier({esc,date,title,action,link,table,metrics,form,call,refresh,urlFor}) {
  const api=(route,body)=>call("dossier/"+route,body);
  const input=(key,label,value="",type="text",attr="")=>`<label class="gestion-field">${label}
    <input name="${key}" type="${type}" value="${esc(value??"")}" ${attr}></label>`;
  const grid=fields=>`<div class="gestion-fields">${fields.join("")}</div>`;
  const card=(heading,body,buttons="")=>`<section class="card gestion-card"><div class="card-head"><h2>${heading}</h2>
    <div class="row-actions">${buttons}</div></div>${body}</section>`;
  const cell=value=>`<td>${esc(value||"—")}</td>`;
  const save=async(route,payload)=>refresh((await api(route,payload)).message);
  const identity=[
    ["name","Nom du dossier / Raison sociale"],["legal_form","Forme juridique"],["civility","Civilité sur les documents"],
    ["siren","SIREN"],["siret","SIRET"],["vat_number","N° de TVA"],["naf","Code NAF"],["ape","Code APE"],
    ["nda","NDA · Déclaration d’activité"],["nova","N° NOVA"],["rcs","RCS"],["capital","Capital"],["manager","Responsable"],
    ["address1","Adresse"],["address2","Complément"],["zip","Code postal"],["city","Ville"],["country","Pays"],
    ["email","Courriel","email"],["phone","Téléphone","tel"],["website","Site web"],["bank","Banque"],["iban","IBAN"],
    ["bic","BIC"],["doc_header_text","Mentions d’en-tête"],["doc_footer_text","Mentions de pied de document"],
  ];
  function render(data) {
    const {company:c,logo,exercise,exercises,declarations,enseignement}=data;
    return title("Paramètres du dossier",c.name)+`<div class="stack">
      ${card("Identité et logo",`<div class="dossier-identite">${logo?'<img src="api/dossier/logo" alt="Logo du dossier">':""}
        <div>${metrics([["Raison sociale",c.name],["SIREN",c.siren||"—"],["SIRET",c.siret||"—"],
          ["NAF / APE",c.naf||c.ape||"—"],["NDA",c.nda||"—"],["N° TVA",c.vat_number||"—"]])}</div></div>`,
        action("Modifier le logo","pd-logo")+action("Modifier l’identité","pd-identite","","primary"))}
      ${card("Mode Enseignement",`<p><strong>${enseignement.actif?"Actif · dossier de formation":"Inactif · contrôles standard"}</strong></p>
        <p class="caption">Pour travailler uniquement avec des données fictives. Les pièces exportées en PDF portent le filigrane « ÉDUCATION ».</p>
        ${enseignement.raison?`<p class="caption">${esc(enseignement.raison)}</p>`:""}`,
        action("Configurer le mode Enseignement","pd-enseignement"))}
      ${card("TVA des ventes",metrics([["Régime des nouvelles pièces",data.tva_ventes]])+
        '<p class="caption">La franchise en base et l’exonération formation impriment des mentions différentes. Le régime est modifiable sur un brouillon.</p>',
        action("Modifier le régime par défaut","pd-tva-ventes"))}
      ${card("Exercice courant",metrics([["Début",date(exercise.start)],["Fin",date(exercise.end)]])+
        (exercises.length?table(["Exercice comptable","Début","Fin","État"],exercises.map(([name,start,end,status])=>
          `<tr>${cell(name)}${cell(date(start))}${cell(date(end))}${cell(status==="ouvert"?"Ouvert":status)}</tr>`),""):""),
        action("Régler les dates d’exercice","pd-exercice"))}
      ${card("Utilisateurs du dossier",metrics([["Valideur proposé par défaut",data.utilisateur||"Aucun"],
        ["Noms disponibles",data.utilisateurs.length]])+
        `<p class="caption">${data.utilisateurs.map(esc).join(" · ")||"Aucun nom configuré. Le valideur peut renseigner son nom à la validation."}</p>`,
        action("Modifier l’utilisateur","pd-utilisateur")+action("Gérer les utilisateurs","pd-utilisateurs","", "primary"))}
      ${card("Calendrier déclaratif",table(["Déclaration","Période","Date limite","État","Action"],
        declarations.map(d=>`<tr>${cell(d.label)}${cell(d.period)}${cell(date(d.date))}
          ${cell(d.done?"Effectuée":"À déclarer")}<td>${action("Modifier","pd-declaration",d.id)}</td></tr>`),
        "Aucune date déclarative renseignée."),action("Ajouter une date déclarative","pd-declaration"))}
      ${card("Réglages des applications",`<div class="row-actions">
        ${link("Conditions de règlement",urlFor("gestion","conditions-reglement"))}
        ${link("CGV et listes de Gestion",urlFor("gestion","reglages"))}
        ${link("Plan comptable",urlFor("compta","plan-comptable"))}
        ${link("Rapprochement bancaire",urlFor("compta","banque"))}
        ${link("Intervenants de Planif",urlFor("planif","intervenants"))}
        ${link("Personnaliser Projet",urlFor("projet","rubriques"))}
        ${link("Personnaliser Risk",urlFor("risk","rubriques"))}
      </div>`)}
    </div>`;
  }
  function act(name,key,data) {
    if(name==="pd-identite") {
      form("Modifier l’identité du dossier",grid(identity.map(([k,label,type])=>
        input(k,label,data.company[k],type,k==="name"?'required maxlength="180"':""))),f=>save("identite",f));
      const {siren,siret,country}=document.querySelector("#action-form").elements;
      const synchroniser=()=>{
        const french=country.value.trim().toUpperCase()==="FR";
        const digits=siret.value.replaceAll(/\s/g,"");
        siren.readOnly=french&&/^\d{14}$/.test(digits);
        if(siren.readOnly) siren.value=digits.slice(0,9);
      };
      for(const field of [siret,country]) field.addEventListener("input",synchroniser);
      synchroniser();
    } else if(name==="pd-enseignement") {
      const mode=data.enseignement;
      const intro='<p>Le mode Enseignement est réservé aux exercices fictifs. Il rend certains contrôles non bloquants, notamment le SIRET, et filigrane les pièces commerciales PDF « ÉDUCATION ». Ne l’utilisez pas pour une facturation réelle.</p>';
      if(!mode.modifiable) return form("Mode Enseignement",intro+
        `<p class="caption">${esc(mode.raison)}</p>`,()=>{},"Compris");
      if(mode.actif) return form("Désactiver le mode Enseignement",
        '<p>Les contrôles standard de ce dossier vide seront rétablis.</p>',
        ()=>save("enseignement",{actif:false,revision:data.revision}),"Désactiver");
      return form("Activer le mode Enseignement",intro+
        '<label class="gestion-field">Tapez ENSEIGNEMENT pour confirmer<input name="confirmation" required maxlength="20" autocomplete="off"></label>',
        f=>save("enseignement",{actif:true,confirmation:f.confirmation,revision:data.revision}),"Activer pour ce dossier");
    } else if(name==="pd-tva-ventes") {
      form("TVA par défaut des ventes",
        '<label class="gestion-field">Régime des nouvelles pièces<select name="regime" required>'+
        data.regimes_tva_ventes.map(v=>'<option value="'+esc(v)+'" '+(v===data.tva_ventes?'selected':'')+'>'+esc(v)+'</option>').join("")+
        '</select></label><p class="caption">Ne choisissez l’exonération formation que pour les prestations éligibles. Si vos activités sont mixtes, choisissez le régime sur chaque brouillon. Aucune pièce déjà créée n’est modifiée.</p>',
        f=>save("tva-ventes",{regime:f.regime,revision:data.revision}));
    } else if(name==="pd-utilisateurs") {
      form("Gérer les utilisateurs du dossier",
        `<label class="gestion-field">Noms des utilisateurs, un par ligne
          <textarea name="noms" rows="6" maxlength="7240">${esc(data.utilisateurs.join("\n"))}</textarea></label>
          <label class="gestion-field">Valideur proposé par défaut
          <select name="defaut" aria-label="Valideur proposé par défaut"></select></label>
          <p class="caption">Ces noms servent à identifier la validation. Ils ne créent pas de comptes d’accès et n’altèrent pas les validations passées.</p>`,
        f=>save("utilisateurs",{noms:f.noms.split(/\r?\n/).map(x=>x.trim()).filter(Boolean),defaut:f.defaut,revision:data.revision}));
      const el=document.querySelector("#action-form");
      const rebuild=(selected)=>{
        const names=el.elements.noms.value.split(/\r?\n/).map(x=>x.trim().normalize("NFC")).filter(Boolean);
        el.elements.defaut.replaceChildren(new Option("Aucun défaut",""),...names.map(n=>new Option(n,n)));
        el.elements.defaut.value=names.includes(selected)?selected:"";
      };
      rebuild(data.utilisateur);
      el.elements.noms.addEventListener("input",()=>rebuild(el.elements.defaut.value));
    } else if(name==="pd-utilisateur") {
      form("Utilisateur du dossier",input("name","Nom et prénom",data.utilisateur,"text",
        'required maxlength="180" list="dossier-membres-projet"')+
        `<datalist id="dossier-membres-projet">${data.noms_projet.map(name=>`<option value="${esc(name)}"></option>`).join("")}</datalist>`+
        '<p class="caption">Ce nom sera repris lors de la validation des écritures de ce dossier. Les noms des équipes de Projet Plus sont proposés à la saisie.</p>',
        f=>save("utilisateur",f));
    } else if(name==="pd-logo") {
      form("Logo du dossier",input("image","Logo PNG ou JPEG","","file",'accept="image/png,image/jpeg"')+
        (data.logo?'<label class="check"><input type="checkbox" name="remove">Retirer le logo actuel</label>':""),
        async f=>{
          if(f.remove==="on") return save("logo",{remove:true});
          if(!f.image?.size||f.image.size>1_500_000) throw Error("Choisissez une image de 1,5 Mo maximum.");
          const bytes=new Uint8Array(await f.image.arrayBuffer());
          let binary="";
          for(let offset=0;offset<bytes.length;offset+=8192) binary+=String.fromCharCode(...bytes.subarray(offset,offset+8192));
          await save("logo",{content:btoa(binary)});
        });
    } else if(name==="pd-exercice") {
      form("Dates de l’exercice courant",grid([input("start","Début de l’exercice",data.exercise.start,"date","required"),
        input("end","Fin de l’exercice",data.exercise.end,"date","required")]),f=>save("exercice",f));
    } else if(name==="pd-declaration") {
      const row=data.declarations.find(d=>d.id===key)||{};
      form(key?"Modifier la date déclarative":"Ajouter une date déclarative",
        grid([input("label","Déclaration",row.label,"text",'required maxlength="180"'),
          input("period","Période concernée",row.period,"text",'maxlength="180"'),
          input("date","Date limite",row.date,"date","required")])+
        `<label class="check"><input type="checkbox" name="done" ${row.done?"checked":""}>Déclaration effectuée</label>`+
        (key?'<label class="check"><input type="checkbox" name="remove">Retirer cette date du calendrier</label>':""),
        f=>save("declaration",{...f,id:key,done:f.done==="on",remove:f.remove==="on"}));
    }
  }
  return {load:()=>api("parametres"),render,act};
}
