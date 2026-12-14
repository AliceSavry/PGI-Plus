import {profilTvaFields,tvaProfileData,wireProfilTva,comptesTvaArticle,lireComptesTvaArticle,wireTvaArticle} from "./tva-saisie-ui.js";

export function gestionMetier({esc,euro,date,title,action,link,table,metrics,icon,call,gestion,urlFor,form,refresh,go,
                              enabled,notify,show}) {
  const api=(path,body)=>call("gestion/"+path,body);
  const target=encodeURIComponent;
  const amount=v=>euro(Math.round((Number(v)||0)*100));
  const today=()=>new Date().toLocaleDateString("sv-SE");
  const pair=items=>items.map(i=>[i.value,i.label]);
  const options=items=>items.map(i=>[i,i]);
  const href=(view)=>urlFor("gestion",view);
  const piece=(id,label)=>link(esc(label),href("piece-"+target(id)));
  const query=(path,params)=>path+"?"+new URLSearchParams(params);
  const download=(route,params={})=>query("gestion/api/"+route,params);
  const extraDownload=(route,params={})=>query("api/gestion/export/"+route,params);
  const primary=(caption,name,key="")=>action(caption,name,key,"primary");
  const grid=parts=>`<div class="gestion-fields">${parts.join("")}</div>`;
  const text=(name,label,value="",type="text",attr="")=>`<label class="gestion-field">${label}<input type="${type}" name="${name}" value="${esc(value??"")}" ${attr}></label>`;
  const req=(name,label,value="",type="text",attr="")=>text(name,label,value,type,"required "+attr);
  const number=(name,label,value="",step="0.01",attr="")=>text(name,label,value,"number",`step="${step}" ${attr}`);
  const select=(name,label,pairs,value="",empty="")=>`<label class="gestion-field">${label}
    <select name="${name}" aria-label="${esc(label)}">${empty?`<option value="">${esc(empty)}</option>`:""}
    ${pairs.map(([k,v])=>`<option value="${esc(k)}" ${String(k)===String(value)?"selected":""}>${esc(v)}</option>`).join("")}</select></label>`;
  const check=(name,label,value)=>`<label class="check"><input type="checkbox" name="${name}" ${value?"checked":""}>${label}</label>`;
  const textarea=(name,label,value)=>`<label class="gestion-field">${label}<textarea name="${name}" rows="3">${esc(value||"")}</textarea></label>`;
  const lineDescription=value=>`<label class="gestion-field">Détail sous l’article
    <textarea name="description" rows="4" maxlength="16000">${esc(value||"")}</textarea></label>`;
  const card=(heading,body,buttons="")=>`<section class="card gestion-card"><div class="card-head"><h2>${heading}</h2><div class="row-actions">${buttons}</div></div>${body}</section>`;
  const group=(heading,body)=>`<fieldset class="gestion-group"><legend>${heading}</legend>${body}</fieldset>`;
  const dates=(d)=>date(d)||"—";
  const column=(v,css="")=>`<td${css?` class="${css}"`:""}>${esc(v)}</td>`;
  const price=v=>column(amount(v),"money");
  const part=(name,body,btn="")=>title(name,"",btn)+body;
  const sectionList=["clients","fournisseurs","tiers"];
  const statuses=[["0","Actif"],["1","En sommeil"],["2","Bloqué"]];
  const salesTypes=[
    ["devis","Devis",[1,3]],["commande","Commande",[4]],["livraison","Bon de livraison",[6]],
    ["facture","Facture",[2]],["avoir","Avoir",[9,11]],["acompte","Facture d’acompte",[10]],
    ["avenant","Avenant",[5]],["situation","Situation / avancement",[7]],["retour","Bon de retour",[8]],
  ];
  let salesType="";
  let parcours=null;
  let lienNavigation=null;
  let journalQuery={}, expense=null;
  const formElement=()=>document.querySelector("#action-form");
  const valOf=(data,name)=>data[name]==="on";
  const loadGestion=(path)=>gestion(path).then(x=>x.data);
  const found=(kind,rows)=>rows.filter(p=>p.kind===kind);
  const recordId=(view,section)=>decodeURIComponent(view.slice(section.length+1));
  const loadPartners=kind=>loadGestion("partners?kind="+kind+"&archived=1").then(r=>r.partners);
  const loadItems=()=>loadGestion("items?archived=1").then(r=>r.items);
  const loadDocuments=group=>loadGestion(query("documents",{
    flow:group==="atelier"?"sale":"purchase",types:group==="depenses"?"23,24,25,26":""
  })).then(r=>r.documents);
  const listFor=(group,html)=>`<div data-gestion-parcours="${group}">${html}</div>`;

  function suivre(event) {
    if(event.button!==0||event.altKey||event.ctrlKey||event.metaKey||event.shiftKey) return;
    const anchor=event.target.closest("a");
    if(!anchor?.hash || anchor.pathname!==location.pathname || anchor.target==="_blank") return;
    if(anchor.dataset.ficheDirection) {
      lienNavigation={hash:anchor.hash,direction:anchor.dataset.ficheDirection};
      return;
    }
    const row=anchor.closest("tr[data-gestion-id]");
    const list=row?.closest("[data-gestion-parcours]");
    if(!list) {
      parcours=null;
      return;
    }
    parcours={group:list.dataset.gestionParcours,
      ids:[...list.querySelectorAll("tbody tr[data-gestion-id]:not([hidden])")].map(r=>r.dataset.gestionId)};
  }

  function focusNavigation(root) {
    const pending=lienNavigation;
    lienNavigation=null;
    if(!pending||location.hash!==pending.hash) return;
    (root.querySelector(`a[data-fiche-direction="${pending.direction}"]`)||
      root.querySelector("a[data-fiche-direction]")||root.querySelector(".gestion-parcours"))?.focus();
  }

  async function sequence(group,id,types=[]) {
    const source=parcours;
    const sameList=source && (source.group===group || (group==="achats" && source.group==="depenses"));
    const context=sameList && source.ids.includes(id) ? source : null;
    const sourceGroup=context?.group||group;
    const {ids:current}=await api(query("parcours",{liste:sourceGroup,types:types.join(",")}));
    if(!context) return {group:sourceGroup,ids:current};
    const available=new Set(current);
    return {group:sourceGroup,ids:context.ids.filter(key=>available.has(key))};
  }

  function recordNavigation(sequence,prefix,id) {
    const {ids}=sequence;
    const index=ids.indexOf(id);
    if(index<0) return "";
    const control=(direction,label,neighbor)=>neighbor===undefined
      ? `<button type="button" disabled>${label}</button>`
      : `<a class="button" data-fiche-direction="${direction}" rel="${direction}" href="${esc(href(prefix+"-"+target(neighbor)))}">${label}</a>`;
    return `<nav class="gestion-parcours" aria-label="Navigation entre les fiches" tabindex="-1">${control("prev","Précédent",ids[index-1])}
      <span aria-live="polite">Fiche ${index+1} sur ${ids.length}</span>${control("next","Suivant",ids[index+1])}</nav>`;
  }

  async function load(view) {
    if (sectionList.includes(view)) {
      const categories=view==="tiers"?["customer","supplier"]:[view==="clients"?"customer":"supplier"];
      const rows=await Promise.all(categories.map(loadPartners));
      return {partners:rows.flat()};
    }
    if(view.startsWith("tiers-")) {
      const id=recordId(view,"tiers");
      const partner=await api(query("fiche-tiers",{id}));
      const navigation=await sequence(partner.kind==="customer"?"clients":"fournisseurs",id);
      return {partner,navigation};
    }
    if(view==="catalogue") return {items:await loadItems()};
    if(view.startsWith("article-")) {
      const id=recordId(view,"article");
      const [item,navigation]=await Promise.all([api(query("fiche-article",{id})),sequence("catalogue",id)]);
      return {item,navigation};
    }
    if(["atelier","achats","depenses"].includes(view)) {
      return {documents:await loadDocuments(view)};
    }
    if(view.startsWith("piece-")) {
      const id=recordId(view,"piece");
      const [piece,links]=await Promise.all([loadGestion("documents/"+target(id)),api(query("fiche-piece",{id}))]);
      const {flow,type}=piece.document;
      const types=salesTypes.find(([value,,codes])=>salesType===value && codes.includes(type))?.[2];
      const navigation=await sequence(flow==="purchase"?"achats":"atelier",id,types);
      return {piece,links,navigation};
    }
    if(view.startsWith("reglements-")) return {reglementFiche:await api(query("fiche-reglement",{id:decodeURIComponent(view.slice(11))}))};
    if(view==="reglements") {
      const [cust,supp,pay]=await Promise.all(["customer","supplier"].map(kind=>loadGestion("commitments?status=all&kind="+kind)).concat(api("reglements")));
      return {commitments:[...cust.commitments,...supp.commitments],...pay};
    }
    if(view==="conditions-reglement") return {paymentSetup:await api(view)};
    if(view==="stocks") {
      const [stock,docs]=await Promise.all([api("stocks"),loadGestion("documents?types=6,8,22")]);
      return {stock,stockDocs:docs.documents};
    }
    if(view==="mouvements") return {ledger:await api(query("mouvements",journalQuery))};
    if(view==="reapprovisionnement") return {supplies:await api(view)};
    if(view==="equipements") return {equipment:await api(view)};
    if(view.startsWith("equipement-")) return {machine:await api(query("equipement",{id:recordId(view,"equipement")}))};
    if(view==="familles") return {families:await api(view)};
    if(view==="gammes") return {ranges:await api(view)};
    if(view==="journal") return {events:await api(view)};
    if(view==="relances") return {reminders:await api(view)};
    if(view==="rapports") return {reports:await api(view)};
    if(view==="courriers") return {letters:await api(view)};
    if(view.startsWith("courrier-")) return {letter:await api(query("courrier",{id:recordId(view,"courrier")}))};
    if(view==="pieces-jointes") return {attachments:await api(view)};
    if(view==="reglages") {
      const [r,o,c]=await Promise.all([loadGestion("bootstrap"),loadGestion("options"),gestion("cgv")]);
      return {company:r.company,choiceLists:o.lists,cgv:c.data||c};
    }
    return {};
  }

  function documentTable(rows,empty) {
    return table(["Numéro","Type","Tiers","Date","Échéance","État","Montant TTC"],rows.map(d=>`<tr data-gestion-id="${esc(d.id)}">
      <td>${piece(d.id,d.number)}</td>${column(d.type_label)}${column(d.partner_name)}${column(dates(d.date))}
      ${column([2,7,9,10,11,23,24,25,26].includes(d.type)?dates(d.due_date):"—")}
      <td><span class="state">${esc(d.state)}</span></td>${price(d.total_ttc)}</tr>`),empty);
  }
  function fichePiece(data) {
    const p=data.piece,d=p.document,edit=p.can_edit,origin=data.links.origin_id;
    const pdf="gestion/api/documents/"+target(d.id)+"/pdf";
    const tools=(edit?action("Modifier la pièce","gp-entete",d.id):"")+
      (p.can_validate?primary("Valider la pièce","gp-valider",d.id):"")+
      (p.targets.length?action("Transformer la pièce","gp-transformer",d.id):"")+
      (p.can_deliver&&d.remaining_to_deliver>0?action(d.flow==="purchase"?"Réceptionner":"Livrer","gp-livraison",d.id):"")+
      (edit&&[1,2,3,4,7,21,23].includes(d.type)?action("Créer un acompte","gp-acompte",d.id):"")+
      (edit&&[2,7,23].includes(d.type)&&data.links.available_deposits.length?action("Rattacher un acompte","gp-acompte-affecter",d.id):"")+
      (d.type===4?action("Réapprovisionner","gp-reappro-piece",d.id):"")+
      `<a class="button" href="${esc(pdf)}?apercu=1" target="_blank" rel="noopener">Aperçu PDF</a>`+
      link("Télécharger le PDF",pdf);
    const rows=p.lines.map(l=>`<tr><td><strong>${esc(l.caption)}</strong>
      ${edit?action(esc(l.description||"Ajouter un détail"),"gp-ligne-detail",l.id,"gestion-ligne-lien gestion-notes"):
        l.description?`<small class="gestion-line gestion-notes">${esc(l.description)}</small>`:""}
      ${l.planning_dates.map((day,index)=>edit?action(esc(day),"gp-ligne-date",JSON.stringify([l.id,index]),"gestion-ligne-lien"):
        `<small class="gestion-line">${esc(day)}</small>`).join("")}</td>
      ${column(l.qty)}${price(l.pu_ht)}${column(l.discount+" %")}${column((p.vat_regime==="Exonération formation professionnelle continue"?0:l.vat_rate)+" %")}${price(l.amount_ht)}
      ${edit?`<td><div class="row-actions">${action("Modifier","gp-ligne-edit",l.id)}${action("Retirer","gp-ligne-delete",l.id)}</div></td>`:""}</tr>`);
    return title(d.number,d.type_label+" · "+d.partner_name,link("Toutes les pièces",href(data.navigation.group)))+
      recordNavigation(data.navigation,"piece",d.id)+
      `<div class="work-columns"><div class="stack">
        ${card("Lignes de la pièce",table(["Désignation","Quantité","Prix HT","Remise","TVA","Montant HT",...(edit?["Actions"]:[])],rows,
        "Aucune ligne sur cette pièce."),edit?action("Ajouter une ligne","gp-ligne",d.id):"")}
        ${data.links.deposits.length?card("Acomptes",documentTable(data.links.deposits,"Aucun acompte.")):""}
        ${data.links.children.length?card("Pièces liées",documentTable(data.links.children,"Aucune pièce liée.")):""}
        ${p.history?.length?card("Historique",table(["Date","Action","Détail"],p.history.map(h=>`<tr>${column(h.date||h.at)}${column(h.action)}${column(h.detail)}</tr>`),"Aucun événement.")):""}
      </div><aside class="card details gestion-card">
        <h2>${esc(d.state)}</h2>
        ${metrics([["Date",dates(d.date)],p.validity_date?["Valide jusqu’au",dates(p.validity_date)]:["Échéance",dates(p.due_date)],
          ["Référence",p.reference||"—"],["Régime de TVA",p.vat_regime||"—"],
          ["Hors taxes",amount(d.total_ht)],["TVA",amount(d.vat)],["Total TTC",amount(d.total_ttc)],
          ["Net à payer",amount(d.net_to_pay)]])}
        ${p.notes?`<p class="gestion-notes">${esc(p.notes)}</p>`:""}
        ${data.links.ocr.length?`<div class="plan-warning"><strong>Facture importée · à vérifier</strong><ul>${data.links.ocr.map(w=>`<li>${esc(w)}</li>`).join("")}</ul></div>`:""}
        <div class="row-actions">${tools}${action("Vérifier","gp-verifier",d.id)}
        ${origin?piece(origin,"Pièce d’origine"):""}${edit?action("Supprimer le brouillon…","gp-piece-delete",d.id):""}</div>
      </aside></div>`;
  }

  function render(view,data) {
    if(data.partners) {
      const kind=view==="clients"?"customer":view==="fournisseurs"?"supplier":"";
      const button=kind==="customer"?"Nouveau client":kind==="supplier"?"Nouveau fournisseur":"Nouveau tiers";
      return title(view==="clients"?"Clients":view==="fournisseurs"?"Fournisseurs":"Tiers","Coordonnées et conditions commerciales",
        (kind!=="supplier"?action("Importer des clients…","gp-import-tiers"):"")+primary(button,"gp-tiers",kind))+
        (kind!=="supplier"?importPreview():"")+listFor(view,table(["Code","Nom","Ville","Courriel","État"],data.partners.map(p=>`<tr data-gestion-id="${esc(p.id)}">${column(p.id)}
          <td>${link(esc(p.name),href("tiers-"+target(p.id)))}</td>${column(p.city)}${column(p.email)}
          <td><span class="state">${esc(p.archived?"Archivé":p.is_prospect?"Prospect":p.status)}</span></td></tr>`),"Aucune fiche dans ce dossier."));
    }
    if(data.partner) {
      const p=data.partner,client=p.kind==="customer";
      return title(p.name,client?"Client":"Fournisseur",link("Retour à la liste",href(client?"clients":"fournisseurs"))+
        primary("Modifier la fiche","gp-tiers-edit",p.id))+
        recordNavigation(data.navigation,"tiers",p.id)+
        `<div class="work-columns"><div class="stack">
          ${card("Pièces du tiers",documentTable(p.documents,"Aucune pièce pour ce tiers."))}
          ${card("Contacts",table(["Nom","Fonction","Téléphone","Courriel"],p.contacts.map((c,i)=>`<tr><td>${action(esc([c.first_name,c.last_name].filter(Boolean).join(" ")||c.name||"Contact"),"gp-contact",i)}</td>${column(c.function)}${column(c.phone)}${column(c.email)}</tr>`),"Aucun contact."),action("Ajouter un contact","gp-contact"))}
          ${card("Articles liés",table(["Article","Référence client","Prix HT","Remise"],p.linked_items.map((i,n)=>`<tr><td>${action(esc(i.item_id),"gp-liaison-article",n)}</td>${column(i.reference)}${i.price==null?column("—"):price(i.price)}${column(i.discount+" %")}</tr>`),"Aucun article lié."),client?action("Lier un article","gp-liaison-article"):"")}
        </div><aside class="card details gestion-card"><h2>Fiche du tiers</h2>${metrics([["Code",p.id],["État",p.archived?"Archivé":p.status],
          ["Adresse",[p.address1,p.address2,p.zip,p.city,p.country].filter(Boolean).join(" " )||"—"],["Téléphone",p.phone||"—"],["Courriel",p.email||"—"],["SIRET",p.siret||"—"],
          ["TVA",p.vat_number||"—"],["Compte",p.account||"—"],["Échéance",p.payment_term||"—"],
          ["Mode de règlement",p.settlement_mode||"—"],["Encours",amount(p.balance)]])}
          <div class="row-actions">${action(p.archived?"Réactiver":"Archiver…","gp-tiers-statut",p.id)}
          ${enabled().includes("equipements")&&client?link("Équipements",href("equipements")):""}</div></aside></div>`;
    }
    if(data.items) return title("Articles et services","Catalogue, tarifs et références",primary("Nouvel article","gp-article"))+
      listFor(view,table(["Référence","Désignation","Type","Prix de vente HT","TVA","Stock réel","État"],data.items.map(i=>`<tr data-gestion-id="${esc(i.id)}">${column(i.id)}
        <td>${link(esc(i.caption),href("article-"+target(i.id)))}</td>${column(i.type_label)}${price(i.sale_price_ht)}
        ${column(i.vat_rate+" %")}${column(i.manage_stock?i.real_stock:"—")}${column(i.archived?"Archivé":statuses[i.active_state]?.[1]||"Actif")}</tr>`),"Aucun article dans le catalogue."));
    if(data.item) {
      const i=data.item;
      return title(i.caption,i.id+" · "+i.type_label,link("Retour au catalogue",href("catalogue"))+primary("Modifier l’article","gp-article",i.id))+
        recordNavigation(data.navigation,"article",i.id)+
        `<div class="gestion-modules">${card("Tarifs et comptes",metrics([["Prix d’achat HT",amount(i.purchase_price)],["Prix de vente HT",amount(i.sale_price_ht)],
        ["TVA",i.vat_rate+" %"],["Compte de vente",i.account_sale||i.account_service||"—"],["Compte d’achat",i.account_purchase||i.account_purchase_service||"—"],
        ...Object.entries(i.vat_accounts_by_rate||{}).flatMap(([rate,profiles])=>
          Object.entries(profiles).filter(([side])=>[side,"both"].includes(i.usage)).map(([side,c])=>
            [(side==="sale"?"Vente":"Achat")+" · "+(Number(rate)/100).toLocaleString("fr-FR")+" %",c.base+" → "+c.tva]))]))}
        ${card("Stock",metrics([["Stock réel",i.real_stock],["Stock virtuel",i.virtual_stock],["Stock réservé",i.reserved_stock],
        ["Seuil de commande",i.reorder_level],["Dépôt",i.storehouse||"—"],["Emplacement",i.location||"—"],["Valorisation",amount(i.stock_value)]]),
        i.manage_stock?action("Ajuster le stock","gp-ajustement",i.id):"")}
        ${card("Références",metrics([["Famille",i.family||"—"],["Unité",i.unit],["Code-barres",i.barcode||"—"],["Usage",i.usage_label]]),
        action(i.active_state?"Réactiver":"Mettre en sommeil","gp-article-statut",i.id))}</div>
        <div class="stack gestion-related">
        ${card("Fournisseurs de l’article",table(["Fournisseur","Référence","Prix HT","Préféré"],(i.suppliers||[]).map((s,k)=>`<tr>
        <td>${action(esc(s.supplier_id),"gp-article-fournisseur",k)}</td>${column(s.reference)}${price(s.price)}${column(s.main?"Oui":"—")}</tr>`),
        "Aucun fournisseur lié."),action("Lier un fournisseur","gp-article-fournisseur"))}
        ${i.type===3?card("Composants de fabrication",table(["Article","Quantité","Coût HT"],(i.components||[]).map((c,k)=>
        `<tr><td>${action(esc(c.item_id),"gp-article-composant",k)}</td>${column(c.qty)}${price(c.price)}</tr>`),
        "Aucun composant."),action("Ajouter un composant","gp-article-composant")):""}</div>`;
    }
    if(data.documents) {
      const purchase=view!=="atelier";
      const chosen=salesTypes.find(([key])=>key===salesType);
      const rows=!purchase&&chosen ? data.documents.filter(d=>chosen[2].includes(d.type)) : data.documents;
      const types=purchase?"":`<div class="card gestion-list-filters" data-gestion-piece-filter>
        ${select("type_pieces","Type de pièce",salesTypes,salesType,"Tous les types")}
        <p role="status">${rows.length} pièce${rows.length===1?"":"s"}</p></div>`;
      return title(view==="depenses"?"Dépenses":purchase?"Documents d’achat":"Pièces commerciales",
        purchase?"Demandes de prix, commandes, réceptions et factures fournisseurs":"Devis, commandes, livraisons, retours et factures clients",
        (view==="depenses"?action("Lire une facture…","gp-ocr"):"")+primary("Nouvelle pièce","gp-document",purchase?"23":"1"))+
        (view==="depenses"&&expense?renderExpense():"")+types+
        listFor(view,`<div ${purchase?"":'data-table-category="État"'}>${documentTable(rows,chosen&&!purchase?"Aucune pièce de ce type.":"Aucune pièce pour ce circuit.")}</div>`);
    }
    if(data.piece) return fichePiece(data);
    return renderExtra(view,data);
  }


  function renderExtra(view,data) {
    if(data.attachments) return title("Pièces jointes","Justificatifs des clients et fournisseurs",primary("Joindre un fichier","gp-piece-joindre"))+
      table(["Fichier","Tiers","Portée","Pièce liée","Ajout","Action"],data.attachments.pieces.map((a,i)=>`<tr>
        <td>${link(esc(a.name),extraDownload("piece-jointe",{id:a.id,tiers:a.tiers}))}</td><td>${link(esc(a.nom_tiers),href("tiers-"+target(a.tiers)))}</td>
        ${column(a.libelle_portee)}${column(a.doc_number)}${column(a.added)}<td>${action("Modifier la portée","gp-piece-portee",i)}</td></tr>`),
        "Aucune pièce jointe enregistrée.");
    if(data.stock) {
      const current=data.stock.items.filter(i=>i.manage_stock);
      return part("Stocks et inventaires",`<div class="stack">
        ${card("Situation des stocks",table(["Article","Dépôt","Réel","Réservé","Virtuel","Valorisation"],current.map(i=>
          `<tr><td>${link(esc(i.caption),href("article-"+target(i.id)))}</td>${column(i.storehouse)}${column(i.real_stock)}
          ${column(i.reserved_stock)}${column(i.virtual_stock)}${price(i.stock_value)}</tr>`),"Aucun article géré en stock."))}
        ${card("Bons de stock",documentTable(data.stockDocs,"Aucun bon de livraison, de réception ou de retour."),
          action("Bon de réception","gp-document","22")+action("Bon de livraison","gp-document","6")+action("Bon de retour","gp-document","8"))}
        ${card("Inventaires enregistrés",table(["Numéro","Date","Type","Dépôt","Articles ajustés","Valeur de l’écart"],
          data.stock.inventories.map(i=>`<tr><td>${action(esc(i.number),"gp-inventaire-detail",i.number)}</td>${column(dates(i.date))}
          ${column(i.kind)}${column(i.storehouse)}${column(i.changed)}${price(i.value)}</tr>`),"Aucun inventaire validé."))}
        ${card("Derniers mouvements",table(["Date","Pièce","Article","Dépôt","Type","Quantité"],data.stock.movements.map(m=>
          `<tr>${column(dates(m.date))}${column(m.document)}${column(m.caption||m.item_id)}${column(m.storehouse)}${column(m.type)}${column(m.qty)}</tr>`),"Aucun mouvement enregistré."))}
      </div>`,action("Ajuster le stock","gp-ajustement")+primary("Nouvel inventaire","gp-inventaire"));
    }
    if(data.ledger) {
      const l=data.ledger;
      return title("Journal de stock","Entrées, sorties et soldes par mouvement",action("Filtrer le journal","gp-journal-filtre")+
        link("Exporter en CSV",extraDownload("mouvements",journalQuery)))+
        card("Mouvements",metrics([["Entrées",l.totaux.entries],["Sorties",l.totaux.exits],["Solde",l.totaux.balance]])+
          table(["Date","Pièce","Article","Dépôt","Type","Quantité","Solde après","Coût unitaire"],l.rows.map(r=>`<tr>
            ${column(dates(r.date))}<td>${r.doc_id?piece(r.doc_id,r.document):esc(r.document)}</td>${column(r.item_caption)}
            ${column(r.storehouse)}${column(r.movement_type_label)}${column(r.qty)}${column(r.stock_after??"—")}${price(r.unit_cost)}</tr>`),
            "Aucun mouvement sur cette sélection."));
    }
    if(data.supplies) return title("Réapprovisionnement","Articles achetables sous le seuil de commande")+
      table(["Article","Stock réel","Seuil","Fournisseur par défaut","Prix d’achat HT","Action"],data.supplies.map(i=>`<tr>${column(i.caption)}
      ${column(i.stock)}${column(i.threshold)}${column(i.supplier||"—")}${price(i.purchase_price)}
      <td>${action("Commander","gp-reappro",i.id)}</td></tr>`),"Aucun article à réapprovisionner.");
    if(data.equipment) return title("Équipements","Parc client, contrats et garanties",primary("Nouvel équipement","gp-machine"))+
      table(["Code","Équipement","Client","N° de série","Site","Couverture","État"],data.equipment.map(e=>`<tr>${column(e.id)}
      <td>${link(esc(e.name),href("equipement-"+target(e.id)))}</td>${column(e.client)}${column(e.serial)}
      ${column(e.site)}${column(e.coverage)}${column(e.active!==false?"Actif":"Inactif")}</tr>`),"Aucun équipement enregistré.");
    if(data.machine) {
      const e=data.machine;
      return title(e.name,e.id+" · "+e.client,link("Tous les équipements",href("equipements"))+primary("Modifier l’équipement","gp-machine",e.id))+
        `<div class="work-columns"><div class="stack">
          ${card("Interventions",table(["Date","Créneau","Statut","Notes"],e.interventions.map(s=>`<tr>${column(dates(s.date))}${column(s.number)}
          ${column(s.status)}${column(s.notes)}</tr>`),"Aucune intervention enregistrée."),link("Ouvrir Planif Plus",urlFor("planif","agenda")))}
          ${card("Historique",table(["Date","Action","Détail"],(e.history||[]).map(h=>`<tr>${column(h.date)}${column(h.action)}${column(h.detail)}</tr>`),"Aucun événement."))}
        </div><aside class="card details gestion-card"><h2>Fiche équipement</h2>${metrics([["Client",e.client],["Catégorie",e.category||"—"],
        ["N° de série",e.serial||"—"],["Site",e.site||"—"],["Contrat",e.contract||"—"],["Début du contrat",dates(e.contract_start)],
        ["Fin du contrat",dates(e.contract_end)],["Garantie",e.coverage||"—"],["État",e.active!==false?"Actif":"Inactif"]])}
        ${e.notes?`<p class="gestion-notes">${esc(e.notes)}</p>`:""}<div class="row-actions">${action("Retirer l’équipement…","gp-machine-delete",e.id)}</div></aside></div>`;
    }
    if(data.families) {
      const familyTable=(rows,kind)=>table(["Code","Nom","Description"],rows.map(f=>`<tr>${column(f.id)}
        <td>${action(esc(f.name),"gp-famille",kind+":"+f.id)}</td>${column(f.description)}</tr>`),"Aucune famille enregistrée.");
      return title("Familles","Classement du catalogue et des tiers",primary("Appliquer aux fiches…","gp-diffuser-familles"))+
        `<div class="stack">${card("Articles",familyTable(data.families.articles,"article"),action("Nouvelle famille d’articles","gp-famille","article:"))}
        ${card("Clients",familyTable(found("customer",data.families.tiers),"customer"),action("Nouvelle famille de clients","gp-famille","customer:"))}
        ${card("Fournisseurs",familyTable(found("supplier",data.families.tiers),"supplier"),action("Nouvelle famille de fournisseurs","gp-famille","supplier:"))}</div>`;
    }
    if(data.ranges) return title("Gammes et déclinaisons","Variantes du catalogue",primary("Nouvelle gamme","gp-gamme"))+
      table(["Gamme","Article de base","Axes","Déclinaisons"],data.ranges.map(r=>`<tr>
        <td>${action(esc(r.name),"gp-gamme",r.id)}</td><td>${link(esc(r.base_item_id),href("article-"+target(r.base_item_id)))}</td>
        ${column(r.options.map(o=>o.name).join(" · "))}<td>${r.variants.map(([id,label])=>link(esc(label),href("article-"+target(id)))).join(" ")}</td></tr>`),
        "Aucune gamme enregistrée.");
    if(data.events) return title("Journal d’activité","Dernières opérations consignées dans le dossier")+
      table(["Date","Utilisateur","Action","Détail","Référence"],data.events.map(e=>`<tr>${column(e.date)}
      ${column(e.user)}${column(e.action)}${column(e.detail)}${column(e.ref)}</tr>`),"Aucune opération enregistrée.");
    if(data.reminders) return title("Relances","Échéances sélectionnées par les règles de relance du dossier")+
      table(["Client","Pièce","Échéance","Retard","Niveau","Restant dû","Mode","Action"],data.reminders.map(r=>`<tr>${column(r.client)}
      ${column(r.document)}${column(dates(r.due))}${column(r.day_count+" j")}${column(r.level)}${price(r.remaining)}${column(r.mode)}<td>${action("Préparer la relance","gp-relance",r.id)}</td></tr>`),
      "Aucune échéance à relancer aujourd’hui.");
    if(data.paymentSetup) {
      const {conditions,rules,kinds,defaults}=data.paymentSetup, labels=Object.fromEntries(kinds);
      return title("Conditions de règlement","Modèles de calcul des échéances du dossier",
        action("Tester une échéance","gp-condition-test")+primary("Nouvelle condition","gp-condition"))+
        `<div class="stack">${card("Conditions par défaut",metrics([["Ventes",defaults.sale],["Achats",defaults.purchase]])+
          '<p class="caption">Ces règles s’appliquent aux nouvelles pièces lorsque le tiers n’a pas de condition propre.</p>',
          action("Modifier les défauts","gp-conditions-defaut"))}
        ${card("Conditions personnalisées",table(["Nom","Calcul","Date de référence","Délai ou jour","Action"],
          Object.entries(rules).map(([name,r])=>`<tr>${column(name)}${column(labels[r.kind])}
            ${column(r.base==="receipt"?"Réception de la facture":"Date de la pièce")}
            ${column(r.day??(r.days!=null?r.days+" j":"—"))}<td>${action("Modifier","gp-condition",name)}</td></tr>`),
          "Aucune condition personnalisée."))}
        ${card("Conditions disponibles",`<p class="caption">${conditions.map(esc).join(" · ")}</p>`)}</div>`;
    }
    if(data.reglementFiche) {
      const {reglement:r,verrou,comptes_banque}=data.reglementFiche;
      const bank=r.treasury_account||((r.mode==="Virement"&&r.bank)?"512000":"");
      return title("Règlement "+(r.reference||r.id),"Échéances et règlements",
        link("Tous les règlements",href("reglements"))+
        (verrou?"":primary("Corriger le règlement…","gp-corriger-reglement",r.id)))+
        card("Règlement enregistré",metrics([["Date",dates(r.date)],["Mode",r.mode],["Banque",r.bank||"—"],
            ["Compte bancaire",bank||"Non renseigné"],["Montant",amount(r.amount)],
            ["Échéances affectées",(r.allocations||[]).length]])+
            (verrou?`<p class="gestion-notes">${esc(verrou)}</p>`:r.mode==="Virement"&&!bank?
                '<p class="gestion-notes">Il manque le compte bancaire de ce virement. Renseignez-le pour lever le blocage dans Compta Plus.</p>':"")+
            (!comptes_banque.length&&!verrou?link("Configurer les comptes bancaires","#compta/plan-comptable"):"")+
            link("Voir les écritures proposées","#compta/ecritures"));
    }
    if(data.commitments) {
      const c=data.commitments;
      return title("Échéances et règlements","Encaissements, décaissements et remises en banque",
        link("Conditions de règlement",href("conditions-reglement")))+
        `<div class="stack">${card("Échéances",table(["Pièce","Tiers","Type","Échéance","Montant","Réglé","Reste à régler","Action"],
        c.map(r=>`<tr><td>${r.doc_id?piece(r.doc_id,r.doc_number):esc(r.doc_number)}</td>${column(r.partner_name)}
        ${column(r.kind==="customer"?"Client":"Fournisseur")}${column(dates(r.due_date))}${price(r.amount)}${price(r.paid)}${price(r.remaining)}
        <td>${r.remaining>0?action("Régler","gp-payer",r.id):"Soldée"}</td></tr>`),"Aucune échéance enregistrée."),action("Régler plusieurs échéances","gp-payer-groupe"))}
        ${card("Règlements enregistrés",table(["Date","Référence","Type","Mode","Montant"],data.reglements.map(r=>`<tr>
          ${column(dates(r.date))}<td>${link(esc(r.reference||r.id),href("reglements-"+target(r.id)))}</td>${column(r.kind==="customer"?"Client":"Fournisseur")}${column(r.mode)}${price(r.amount)}</tr>`),"Aucun règlement."))}
        ${card("Remises en banque",table(["Date","Référence","Banque","Règlements","Montant"],data.remises.map(r=>`<tr>${column(dates(r.date))}
          ${column(r.reference)}${column(r.bank)}${column(r.count)}${price(r.amount)}</tr>`),"Aucune remise enregistrée."),action("Nouvelle remise","gp-remise"))}
        ${card("Échéances prévues des brouillons",table(["Pièce","Type","Tiers","Échéance prévue","Condition","Net à régler"],
          data.drafts.map(r=>`<tr><td>${piece(r.id,r.number)}</td>${column(r.type_label)}
          ${column(r.partner_name)}${column(dates(r.due_date))}${column(r.due_date_mode==="manual"?"Date manuelle":r.condition)}
          ${price(r.net_to_pay)}</tr>`),"Aucun brouillon avec échéance."))}</div>`;
    }
    if(data.reports) {
      const r=data.reports;
      const top=(rows,name)=>table([name,"Montant HT"],rows.map(row=>`<tr>${column(row[0])}${price(row[1])}</tr>`),"Aucune donnée sur l’exercice.");
      return title("Rapports et exports","Indicateurs de l’exercice et téléchargement des listes")+
        `<div class="stack">${card("Activité",metrics([["Chiffre d’affaires HT",amount(r.kpis.ca)],["Encours",amount(r.kpis.unpaid)],["Échu",amount(r.kpis.late)]]))}
        <div class="gestion-modules">${card("Palmarès clients",top(r.clients,"Client"))}${card("Palmarès articles",top(r.articles,"Article"))}</div>
        ${card("Exports",table(["Données","CSV","Excel"],[["partners","Tiers"],["items","Articles"],["documents","Pièces commerciales"],
          ["commitments","Échéances"]].map(([key,l])=>`<tr>${column(l)}<td>${link("CSV",download("export/csv",{table:key}))}</td><td>${link("Excel",download("export/xlsx",{table:key}))}</td></tr>`),"Aucun export."),
          link("Exporter les données Gestion en JSON",download("export/json")))}</div>`;
    }
    if(data.letters) return title("Courriers et contrats","Documents créés depuis les modèles du dossier",primary("Nouveau document","gp-courrier"))+
      table(["Titre","Type","État","Document Word"],data.letters.documents.map(l=>`<tr><td>
      ${link(esc(l.title),href("courrier-"+target(l.id)))}</td>${column(l.kind)}${column(l.status)}<td>${link("Télécharger",extraDownload("courrier",{id:l.id}))}</td></tr>`),
      "Aucun document enregistré.");
    if(data.letter) {
      const l=data.letter;
      return title(l.title,l.status||"Document",action("Modifier le document","gp-courrier-edit",l.id)+link("Télécharger en Word",extraDownload("courrier",{id:l.id})))+
        card("Contenu",`<div class="gestion-document">${l.paragraphs.map(p=>`<p>${esc(p)}</p>`).join("")}</div>`);
    }
    if(data.company) {
      const c=data.company;
      return title("Paramètres de gestion","Identité et options du dossier")+
        `<div class="stack">${card("Entreprise",metrics([["Raison sociale",c.name],["SIRET",c.siret||"—"],["TVA",c.vat_number||"—"],
        ["Courriel",c.email||"—"],["Ville",c.city||"—"]]),link("Paramètres du dossier",href("parametres")))}
        ${card("Conditions générales de vente",metrics([["Titre",data.cgv.title],["Version",data.cgv.version],["Jointes par défaut",data.cgv.attach_by_default?"Oui":"Non"]]),
          action("Modifier les CGV","gp-cgv")+link("Télécharger en Word",download("cgv/docx")))}
        ${card("Listes de choix",table(["Liste","Valeurs"],data.choiceLists.filter(l=>!l.name.startsWith("planning_")).map(l=>`<tr>
          <td>${action(esc(l.label),"gp-choix",l.name)}</td>${column(l.values.map(v=>v.label).join(" · "))}</tr>`),"Aucune liste à configurer."))}</div>`;
    }
    return null;
  }

  function renderExpense() {
    const e=expense;
    return card("Vérifier la facture lue",metrics([["Référence",e.invoice_number||"—"],["Date",e.date||"—"],
      ["HT",e.amount_ht==null?"—":amount(e.amount_ht)],["TVA",e.vat_amount==null?"—":amount(e.vat_amount)],
      ["TTC",e.amount_ttc==null?"—":amount(e.amount_ttc)]])+
      (e.warnings?.length?`<ul>${e.warnings.map(x=>`<li>${esc(x)}</li>`).join("")}</ul>`:""),
      action("Fermer","gp-ocr-fermer")+primary("Préparer le brouillon","gp-document-ocr"));
  }



  function diffuserFamilles(data) {
    const families=[
      ...data.families.articles.map(f=>({...f,kind:"article"})),
      ...data.families.tiers.filter(f=>["customer","supplier"].includes(f.kind))
    ];
    const kindLabel={article:"Articles",customer:"Clients",supplier:"Fournisseurs"};
    const section=(kind)=>group(kindLabel[kind],
      families.map((f,i)=>f.kind===kind?check("fam_"+i,esc(f.name+" ("+f.id+")"),false):"").join("")||
      '<p class="caption">Aucune famille.</p>');
    return form("Appliquer les familles aux fiches",'<p class="caption">Sélectionne les familles à reprendre. Une famille d’articles inclut ses sous-familles, qui gardent la priorité pour leurs propres réglages. Les fiches archivées et les documents enregistrés ne sont pas modifiés.</p>'+
      grid(Object.keys(kindLabel).map(section))+
      check("conserver","Conserver les exceptions déjà choisies en fiche",false),async fields=>{
        const selection=families.flatMap((f,i)=>valOf(fields,"fam_"+i)?[[f.kind,f.id]]:[]);
        if(!selection.length) throw Error("Sélectionne au moins une famille.");
        const conserver=valOf(fields,"conserver");
        const preview=await api(query("apercu-heritage",{selection:JSON.stringify(selection),conserver:conserver?"1":"0"}));
        if(!preview.total&&!preview.total_alertes) return notify("Ces fiches sont déjà à jour ou aucun réglage n’est défini.");
        const v=x=>typeof x==="boolean"?(x?"Oui":"Non"):x===null||x===""?"—":String(x);
        const detail=preview.fiches.map(r=>`<details><summary>${esc(r.nom)} · ${esc(r.id)} · ${esc(r.famille)}
          ${r.valeurs.length?` (${r.valeurs.length} changement(s))`:" (suivra les prochaines modifications)"}</summary>
          ${r.valeurs.length?table(["Paramètre","Avant","Après"],r.valeurs.map(x=>`<tr>${column(x.champ)}${column(v(x.avant))}${column(v(x.apres))}</tr>`),""):""}
          </details>`).join("");
        const messages=preview.alertes.map(w=>`<li>${esc(w.id)} : ${esc(w.raison)}</li>`).join("");
        setTimeout(()=>form("Confirmer la mise à jour des fiches",`
          <p><strong>${preview.total} fiche(s)</strong> concernée(s), dont ${preview.seulement_heritage} sans changement de valeur immédiat.
          ${preview.archivees?esc(preview.archivees+" fiche(s) archivée(s) laissée(s) de côté."):""}</p>
          <p class="caption">Les champs concernés suivront ensuite la famille. Les valeurs d’origine sont conservées comme valeurs de repli.</p>
          ${preview.total_alertes?`<p><strong>${preview.total_alertes} compte(s) collectif(s) non modifié(s)</strong></p><ul>${messages}</ul>`:""}
          ${preview.total>preview.fiches.length?`<p>Aperçu des ${preview.fiches.length} premières fiches. Sélectionne moins de familles pour vérifier toutes les lignes.</p>`:""}
          <div class="stack">${detail}</div>
          ${preview.total?'<label class="check"><input name="confirm" type="checkbox" required>Appliquer les réglages aux fiches concernées</label>':""}`,
          async confirmation=>{
            if(!preview.total) return;
            const result=await api("appliquer-heritage",{selection,conserver,jeton:preview.jeton,confirm:valOf(confirmation,"confirm")});
            await refreshResponse(result);
          },preview.total?"Mettre à jour":"Fermer"),0);
    },"Voir les changements");
  }

  function parameterField(key,label,kind,value,look,blank) {
    if(kind==="bool") return select(key,label,[["1","Oui"],["0","Non"]],value==null?"":value===true||value==="1"?"1":"0",blank);
    if(kind==="usage") return select(key,label,pair(look.item_usages),value,blank);
    const lists={reglement:look.payment_modes,condition:look.payment_terms,tarif:look.price_lists};
    if(lists[kind]) return select(key,label,options([...new Set([...lists[kind],...(value?[value]:[])])]),value,blank);
    if(["percent","margin","days","positive"].includes(kind)) return number(key,label,value,kind==="days"?"1":"0.01");
    return text(key,label,value);
  }
  function inheritChecks(spec,old,created) {
    return group("Hériter de la famille",
      "<p>Cochez les paramètres qui doivent suivre la famille. Décochez un champ pour garder la valeur de cette fiche. Sans valeur définie sur la famille, la valeur de la fiche s’applique.</p>"+
      grid(Object.entries(spec).map(([k,[label]])=>check("inh_"+k,label,created||(old||[]).includes(k)))));
  }
  const inheritance=(values,spec)=>Object.keys(spec).filter(k=>valOf(values,"inh_"+k));
  const planPath="compta/travail/";
  function accountField(name,label,value,aux=false) {
    const list=aux?"gestion-auxiliaires":"gestion-comptes";
    return `<div class="gestion-compte">${text(name,label,value,"text",'list="'+list+'"')}
      <button type="button" data-gestion-compte="${name}" aria-label="Créer un compte · ${esc(label)}">＋</button></div>`;
  }
  function bindAccounts(el,initial) {
    let plan=initial;
    const generalList=el.querySelector("#gestion-comptes"), auxList=el.querySelector("#gestion-auxiliaires");
    const setLists=()=>{
      generalList.replaceChildren(...plan.comptes.filter(c=>c.actif).map(c=>new Option(c.libelle,c.compte)));
      auxList.replaceChildren(...plan.auxiliaires.filter(c=>c.actif).map(c=>new Option(c.libelle,c.compte)));
    };
    const linkAux=()=>{
      const code=el.elements.subsidiary?.value.trim().toUpperCase();
      const match=plan.auxiliaires.find(a=>a.compte===code&&a.actif);
      if(!match) return;
      el.elements.account.value=match.general;
      if(el.elements.inh_account) el.elements.inh_account.checked=false;
    };
    setLists();
    el.elements.subsidiary?.addEventListener("change",linkAux);
    for(const button of el.querySelectorAll("[data-gestion-compte]")) button.onclick=async()=>{
      const input=el.elements[button.dataset.gestionCompte];
      try {
        plan=await call(planPath+"reperes-comptes");
        const tier=el.elements.kind?.value==="supplier"?"fournisseur":"client";
        createSharedAccount(plan,input.value,tier,input.name==="subsidiary",el.elements.account?.value,(number,fields)=>{
          input.value=number;
          if(el.elements["inh_"+input.name]) el.elements["inh_"+input.name].checked=false;
          if(input.name==="subsidiary") {
            el.elements.account.value=fields.general;
            if(el.elements.inh_account) el.elements.inh_account.checked=false;
          }
          input.dispatchEvent(new Event("input",{bubbles:true}));
          call(planPath+"reperes-comptes").then(result=>{plan=result;setLists();}).catch(error=>notify(error.message));
        });
      } catch(error) {notify(error.message);}
    };
  }

  function createSharedAccount(plan,code,tier,aux,general,created) {
    const available=plan.comptes.filter(c=>c.actif&&c.collectif&&c.compte.startsWith("4"));
    const collectifs=available.map(c=>[c.compte,c.compte+" · "+c.libelle]);
    if(!plan.dossier) collectifs.push(["401000","401000 · Fournisseurs"],["411000","411000 · Clients"]);
    const dialog=document.createElement("dialog"), heading=aux?"Créer un compte auxiliaire":"Créer un compte général";
    dialog.setAttribute("aria-labelledby","gestion-compte-titre");
    const defaultGeneral=general|| (tier==="fournisseur"?"401000":"411000");
    dialog.innerHTML=`<div class="dialog-head"><h2 id="gestion-compte-titre">${heading}</h2><button type="button" aria-label="Fermer">×</button></div>
      <form class="stack">${grid([req("compte","Numéro de compte",code,"text",aux?'maxlength="32"':'maxlength="15"'),
        req("libelle","Libellé du compte","","text",'maxlength="180"'),
        ...(!plan.dossier?[select("modele","Modèle du plan",plan.modeles,"standard")]:[])])}
      ${aux?select("general","Compte général de rattachement",collectifs,defaultGeneral,"Choisir un compte collectif"):
        check("collectif","Compte collectif",/^(401|411)/.test(code))+check("lettrable","Lettrable",/^(401|411)/.test(code))+
        check("analytique","Analytique",/^[67]/.test(code))}
      ${check("actif","Compte actif",true)}${aux?"":profilTvaFields()}
      <p class="form-error" role="alert"></p><div class="row-actions"><button type="submit" class="primary">Créer le compte</button></div></form>`;
    document.body.append(dialog);
    const local=dialog.querySelector("form");
    if(aux) local.elements.general.required=true;
    else wireProfilTva(local,()=>local.elements.compte.value,plan.comptes||[]);
    dialog.querySelector(".dialog-head button").onclick=()=>dialog.close();
    dialog.addEventListener("close",()=>dialog.remove(),{once:true});
    local.onsubmit=async event=>{
      event.preventDefault();
      const fields=Object.fromEntries(new FormData(local)), submit=local.querySelector('[type="submit"]');
      submit.disabled=true;
      try {
        const route=aux?"enregistrer-auxiliaire":"enregistrer-compte";
        const result=await call(planPath+route,{...fields,...(aux?{}:tvaProfileData(fields)),type:tier,gestion:true,revision:plan.revision,
          ...Object.fromEntries(["collectif","lettrable","analytique","actif"].map(k=>[k,valOf(fields,k)]))});
        created(result.compte,fields);
        dialog.close();
        notify(result.message);
      } catch(error) {dialog.querySelector('[role="alert"]').textContent=error.message;}
      finally {submit.disabled=false;}
    };
    dialog.showModal();
    local.elements.compte.focus();
  }
  const accountLists='<datalist id="gestion-comptes"></datalist><datalist id="gestion-auxiliaires"></datalist>';

  async function tierForm(existing,kind) {
    const p=existing||{};
    const [lookup,refs,plan]=await Promise.all([loadGestion("lookups"),api("reperes"),call(planPath+"reperes-comptes")]);
    const familyOptions=type=>refs.partner_families.filter(f=>f[2]===type);
    form(existing?"Modifier le tiers":kind==="supplier"?"Nouveau fournisseur":kind==="customer"?"Nouveau client":"Nouveau tiers",
      grid([req("id","Code",p.id,"text",existing?"readonly":""),kind?
        `<input type="hidden" name="kind" value="${esc(kind)}">`:select("kind","Type",[["customer","Client"],["supplier","Fournisseur"]],"customer"),
        req("name","Nom",p.name),text("civility","Civilité sur les documents",p.civility,"text",'maxlength="32"'),
        select("legal_form","Forme juridique",options(lookup.legal_forms),p.legal_form,"Choisir"),
        text("contact","Contact principal",p.contact),text("email","Courriel",p.email,"email"),text("phone","Téléphone",p.phone,"tel"),
        text("mobile","Portable",p.mobile,"tel"),text("address1","Adresse",p.address1),text("address2","Complément",p.address2),
        text("zip","Code postal",p.zip),text("city","Ville",p.city),text("country","Pays",p.country||"FR"),
        text("siret","SIRET",p.siret),text("vat_number","N° de TVA",p.vat_number),
        select("family_id","Famille",familyOptions(kind||"customer"),p.family_id,"Sans famille"),select("active_state","État",statuses,p.active_state??0)])+
      group("Conditions commerciales",grid([select("payment_term","Condition de règlement",options(lookup.payment_terms),p.payment_term,"Selon le délai ou le dossier"),
        select("settlement_mode","Mode de règlement",options(lookup.payment_modes),p.settlement_mode||"Virement","Par défaut"),
        select("price_list","Tarif",options(lookup.price_lists),p.price_list,"Par défaut"),number("discount","Remise (%)",p.discount),
        number("financial_discount","Escompte (%)",p.financial_discount),number("due_days","Délai (jours)",p.due_days,"1",'min="0"'),number("allowed_amount","Encours autorisé (€)",p.allowed_amount),
        accountField("account","Compte collectif",p.account),accountField("subsidiary","Compte auxiliaire",p.subsidiary,true)])+
        check("is_prospect","Prospect",p.is_prospect)+check("is_private_individual","Particulier",p.is_private_individual))+
      inheritChecks(refs.family_fields.tiers,p.epure_inherited,!existing)+accountLists+textarea("notes","Notes",p.notes),async fields=>{
        const payload={...fields,partner_id:p.id,active_state:Number(fields.active_state),is_prospect:valOf(fields,"is_prospect"),
          is_private_individual:valOf(fields,"is_private_individual")};
        if(!existing&&fields.kind==="supplier") payload.is_prospect=false;
        if(!fields.family_id&&p.family_id) payload.family="";
        payload.epure_inherited=inheritance(fields,refs.family_fields.tiers);
        let result=await api("tiers",payload);
        if(result.homonymes) {
          const libelles=result.homonymes.slice(0,5).map(x=>x.id+" · "+x.name).join("\n");
          const autres=result.homonymes.length>5?"\n…":"";
          if(!window.confirm("Une fiche du même type porte déjà ce nom :\n"+libelles+autres+
            "\n\nCréer une fiche distincte ?")) {
            throw Error("Fiche non créée. Modifiez le nom ou ouvrez la fiche existante.");
          }
          result=await api("tiers",{...payload,confirmer_homonymes:result.homonymes.map(x=>x.id)});
          if(result.homonymes) throw Error("La liste des fiches a changé. Vérifiez le nom et réessayez.");
        }
        await refresh(existing?"Fiche mise à jour.":"Fiche créée.");
      });
    if(!kind) formElement().elements.kind.onchange=()=>{
      const el=formElement().elements;
      el.family_id.replaceChildren(new Option("Sans famille",""),...familyOptions(el.kind.value).map(([v,l])=>new Option(l,v)));
    };
    bindAccounts(formElement(),plan);
  }

  async function articleForm(i={}) {
    const [look,refs,plan]=await Promise.all([loadGestion("lookups"),api("reperes"),call(planPath+"reperes-comptes")]);
    const nature=[["0","Article"],["1","Prestation"],["2","Nomenclature commerciale"],["3","Nomenclature de fabrication"]];
    form(i.id?"Modifier l’article":"Nouvel article",
      grid([req("id","Code",i.id,"text",i.id?"readonly":""),req("caption","Désignation",i.caption),
        select("type","Type",nature,i.type??0),select("usage","Utilisable en",pair(look.item_usages),i.usage||"both"),
        select("family_choice","Famille",refs.article_family_options.map(([id,n,parent])=>[id,parent?(refs.article_family_options.find(f=>f[0]===parent)?.[1]||"")+" / "+n:n]),i.subfamily_id||i.family_id||refs.item_families.find(x=>x[1]==="Divers")?.[0]),
        select("unit","Unité",pair(look.units),i.unit||"U"),text("barcode","Code-barres",i.barcode),
        number("purchase_price","Prix d’achat HT (€)",i.purchase_price,"0.00001",'min="0"'),
        number("sale_price_ht","Prix de vente HT (€)",i.sale_price_ht,"0.00001",'required min="0"'),
        number("vat_rate","Taux de TVA (%)",i.vat_rate??20,"0.01",'required min="0" max="100"')])+
      group("Stock",check("manage_stock","Gérer le stock",i.manage_stock!==false)+check("allow_negative","Autoriser un stock négatif",i.allow_negative)+
        grid([select("storehouse","Dépôt",options(look.storehouses),i.storehouse,"Par défaut"),text("location","Emplacement",i.location),
          number("min_stock","Stock minimum",i.min_stock,"0.001"),number("reorder_level","Seuil de commande",i.reorder_level,"0.001")]))+
      group("Comptes et taxes",grid([accountField("account_sale","Compte de vente de biens",i.account_sale),
        accountField("account_purchase","Compte d’achat de biens",i.account_purchase),accountField("account_service","Compte de vente de services",i.account_service),
        accountField("account_purchase_service","Compte d’achat de services",i.account_purchase_service),number("ecotax","Écotaxe",i.ecotax)])+
        '<p class="caption">Le taux réellement facturé détermine les deux comptes des nouvelles lignes. Une imputation existante n’est pas changée par la modification de la fiche.</p>'+
        comptesTvaArticle(plan.comptes||[],i.vat_accounts_by_rate))+
      group("Paramètres complémentaires",grid(["charge_rate","margin_rate","stock_account","stock_variation_account","exclude_discount","exclude_financial"].map(k=>
        parameterField(k,...refs.family_fields.article[k],i[k],look,"Par défaut")))+
        check("epure_margin_price","Calculer le prix de vente d’après le coût et la marge",i.epure_margin_price))+
      inheritChecks(refs.family_fields.article,i.epure_inherited,!i.id)+
      accountLists+textarea("description","Description",i.description),async fields=>{
        const values={...fields,type:Number(fields.type),manage_stock:fields.type!=="1"&&valOf(fields,"manage_stock"),
          allow_negative:valOf(fields,"allow_negative"),item_id:i.id,
          vat_accounts_by_rate:lireComptesTvaArticle(fields,i.vat_accounts_by_rate),
          epure_margin_price:valOf(fields,"epure_margin_price"),epure_inherited:inheritance(fields,refs.family_fields.article)};
        // Une fiche neuve reçoit les comptes du moteur lorsqu'ils ne sont pas saisis.
        if(!i.id) for(const k of Object.keys(values)) if(k.startsWith("account_")&&!values[k]) delete values[k];
        await api("article",values); await refresh(i.id?"Article mis à jour.":"Article créé.");
      });
    bindAccounts(formElement(),plan);
    wireTvaArticle(formElement());
  }
  function lineFields(items,refs,l={},editing=false) {
    return grid([...(editing?[]:[select("item_id","Article ou prestation",pair(items),l.item_id,"Ligne libre")]),
      text("caption","Désignation libre",l.caption),req("qty","Quantité",l.qty??1,"number",'min="0.001" step="any"'),
      number("pu_ht","Prix unitaire HT (€)",l.pu_ht,"0.00001",'min="0" placeholder="Tarif du dossier"'),
      number("discount","Remise de ligne (%)",l.discount,"0.01",'min="0" max="100"'),
      number("vat_rate","Taux de TVA (%)",l.vat_rate,"0.01",'min="0" max="100" placeholder="Taux de l’article" list="tva-taux-courants"'),
      select("purchase_nature","Nature d’achat",options(refs.purchase_natures),l.purchase_nature,"Par défaut")])+lineDescription(l.description);
  }

  function lineEndpoint(documentId,lineId) {
    return "documents/"+target(documentId)+"/lines/"+target(lineId);
  }

  function editLineDetail(p,key) {
    const line=p.lines.find(l=>l.id===key);
    if(!p.can_edit||!line) return;
    return form("Détail de la ligne",`<p>${esc(line.caption)}</p>`+lineDescription(line.description),async f=>{
      await gestion(lineEndpoint(p.document.id,line.id),{description:f.description});
      await refresh("Détail de la ligne enregistré.");
    });
  }

  function editLineDate(p,key) {
    const [id,index]=JSON.parse(key);
    const line=p.lines.find(l=>l.id===id);
    const previous=line?.planning_dates[index];
    if(!p.can_edit||previous===undefined) return;
    const parts=/^(\d{2})\/(\d{2})\/(\d{4}|\d{2})(?:\s+(\d{2}:\d{2})(?:\s*[–-]\s*(\d{2}:\d{2}))?)?$/.exec(previous);
    let fields=req("affichage","Date et horaires affichés",previous,"text",'maxlength="160"');
    let isShort=false;
    if(parts) {
      const [,day,month,year,start,end]=parts;
      isShort=year.length===2;
      const fullYear=isShort ? (Number(year)<69?"20":"19")+year : year;
      fields=req("date","Date",`${fullYear}-${month}-${day}`,"date")+
        grid([text("debut","Heure de début",start,"time"),text("fin","Heure de fin",end,"time")]);
    }
    return form("Modifier la date affichée",`<p class="caption">La modification porte sur la pièce commerciale. Le créneau reste géré dans Planif Plus.</p>`+
      fields,async f=>{
        let value=f.affichage;
        if(parts) {
          if(f.fin && (!f.debut||f.fin<=f.debut)) throw Error("Renseignez une heure de fin après l’heure de début.");
          const [year,month,day]=f.date.split("-");
          const printedYear=isShort&&Number(year)>=1969&&Number(year)<=2068?year.slice(-2):year;
          value=`${day}/${month}/${printedYear}`+(f.debut?" "+f.debut:"")+(f.fin?"–"+f.fin:"");
        }
        await gestion(lineEndpoint(p.document.id,line.id),{planning_date:{index,previous,value}});
        await refresh("Date affichée mise à jour.");
      });
  }

  function bindDuePreview(el,documentType,partnerId) {
    let revision=0;
    const output=el.querySelector("[data-gp-echeance]");
    const update=async()=>{
      const current=++revision,type=Number(el.elements.type?.value||documentType);
      const f=el.elements,quote=type===1||type===3;
      const manual=!quote&&f.due_date_mode?.value==="manual";
      for(const field of [f.due_date,f.due_date_mode,f.payment_received_date]) if(field) field.closest("label").hidden=quote;
      if(f.validity_days) f.validity_days.closest("label").hidden=!quote;
      if(f.due_date_mode) {
        f.due_date.readOnly=!manual;
        f.due_date.required=manual;
      }
      if(manual) {
        output.textContent=f.due_date.value?"Échéance manuelle · "+date(f.due_date.value):"Saisissez l’échéance manuelle.";
        return;
      }
      if(!f.date.value) {output.textContent="";return;}
      try {
        const fields={date:f.date.value,type,tiers:f.partner_id?.value||partnerId||"",
          payment_term:f.payment_term.value,payment_received_date:quote?"":f.payment_received_date.value,
          validity_days:quote?f.validity_days.value:""};
        const result=await api(query("calcul-echeance",fields));
        if(current!==revision) return;
        if(!quote&&f.due_date_mode) f.due_date.value=result.date;
        output.textContent=(quote?"Valide jusqu’au ":"Échéance calculée · ")+date(result.date)+
          (!quote&&!f.payment_term.value?" · "+result.condition:"")+
          (!quote&&result.on_receipt&&!f.payment_received_date.value?" · Date de la pièce utilisée en attendant la réception":"");
      } catch(error) {
        if(current===revision) output.textContent=error.message;
      }
    };
    for(const name of ["type","date","due_date","due_date_mode","payment_term","payment_received_date","validity_days","partner_id"])
      el.elements[name]?.addEventListener("change",update);
    update();
  }

  function paymentConditionForm(setup,key) {
    const r=setup.rules[key]||{kind:"net",base:"issue",days:0};
    form(key?"Modifier la condition":"Nouvelle condition de règlement",
      grid([req("name","Nom de la condition",key,"text",'maxlength="80" '+(key?"readonly":"")),
        select("kind","Calcul",setup.kinds,r.kind),
        select("base","Date de référence",[["issue","Date de la pièce"],["receipt","Réception de la facture"]],r.base),
        number("days","Délai (jours calendaires)",r.days??0,"1",'min="0" max="3650"'),
        number("day","Jour du mois",r.day??15,"1",'min="1" max="31"')])+
        (key?'<p class="caption">Le changement recalcule les échéances automatiques des brouillons liés à cette condition.</p>':""),
      async f=>refreshResponse(await api("enregistrer-condition",{...f,id:key})));
    const f=formElement().elements;
    const toggle=()=>{
      const hasDays=["net","days_then_month_end","month_end_then_days"].includes(f.kind.value);
      const fixed=f.kind.value==="fixed_day";
      f.days.closest("label").hidden=f.days.disabled=!hasDays;
      f.day.closest("label").hidden=f.day.disabled=!fixed;
    };
    f.kind.addEventListener("change",toggle);
    toggle();
  }

  function testPaymentCondition(setup) {
    form("Tester une échéance",grid([req("date","Date de la pièce",today(),"date"),
      select("payment_term","Condition de règlement",options(setup.conditions),setup.defaults.sale),
      text("payment_received_date","Date de réception","","date")])+
      '<output class="caption" data-gp-echeance aria-live="polite"></output>',
      async()=>{},"Fermer");
    bindDuePreview(formElement(),2);
  }

  async function pieceForm(intent,key,data,espace) {
    const [look,refs]=await Promise.all([loadGestion("lookups"),api("reperes")]);
    const creating=intent==="gp-document"||intent==="gp-document-ocr", adding=intent==="gp-ligne";
    const p=data.piece,d=p?.document;
    const editing=!creating&&!adding;
    const fromCode=creating?key||"23":d.type;
    const purchase=Number(fromCode)>=20;
    const flow=purchase?"purchase":"sale";
    const initialParty=purchase?look.suppliers:look.customers.filter(c=>!c.blocked);
    const articles=f=>look.items.filter(i=>i.usage==="both"||i.usage===f);
    const l=editing?p.lines.find(l=>l.id===key):{};
    const prefill=intent==="gp-document-ocr"&&expense?expense:null;
    const matches=initialParty.filter(x=>prefill?.supplier_name&&x.label.toLowerCase().includes(prefill.supplier_name.toLowerCase()));
    const imported=(prefill?.lines||[]).filter(r=>r.description && (r.pu_ht!=null || r.amount_ht!=null)).map(r=>({
      caption:r.description,qty:r.qty||1,pu_ht:r.pu_ht??(r.amount_ht/(r.qty||1)),vat_rate:r.vat_rate??20
    }));
    const shipping=prefill?.shipping_ht||0;
    const base=prefill?.amount_ht!=null?Math.max(0,prefill.amount_ht-shipping):null;
    const fromExpense=base!=null?{caption:"Facture "+(prefill.invoice_number||"fournisseur"),
      pu_ht:base,vat_rate:base>0?Math.round((prefill.vat_amount||0)/Math.max(prefill.amount_ht,1)*10000)/100:0}:l;
    const selectDoc=select("type","Nature de la pièce",pair(refs.types.sale.concat(refs.types.purchase)),fromCode);
    const refsBlock=creating?grid([selectDoc,select("partner_id","Tiers",pair(initialParty),matches.length===1?matches[0].value:"","Choisir un tiers"),
      req("date","Date",prefill?.date||today(),"date"),
      select("payment_term","Condition de règlement",options(look.payment_terms),"","Selon le tiers ou le dossier"),
      text("payment_received_date","Date de réception","", "date"),
      number("validity_days","Validité du devis (jours)","","1",'min="0" max="900"'),
      select("due_date_mode","Calcul de l’échéance",[["auto","Selon la condition de règlement"],["manual","Date manuelle"]],prefill?.due_date?"manual":"auto"),
      text("due_date","Échéance",prefill?.due_date,"date"),text("reference","Référence",prefill?.invoice_number),
      select("section_projet","Projet analytique",espace.analytique.projets.map(p=>[p.section,p.nom]),"","Sans affectation")])+
      '<output class="caption" data-gp-echeance aria-live="polite"></output>':"";
    form(creating?"Nouvelle pièce commerciale":adding?"Ajouter une ligne":"Modifier la ligne",
      refsBlock+(imported.length?check("lignes_ocr",`Reprendre les ${imported.length} lignes reconnues`,true):"")+
      lineFields(articles(flow),refs,fromExpense,editing)+'<datalist id="tva-taux-courants"><option value="5.5"><option value="10"><option value="20"></datalist>'+
      (editing&&l.item_id?check("reprendre_imputation_tva","Reprendre les comptes de la fiche pour ce taux",false):"")+
      '<output class="caption" data-vat-line-preview aria-live="polite"></output>'+
      (editing?check("exclude_footer","Exclure de la remise de pied",l.exclude_footer)+
        check("exclude_finance","Exclure de l’escompte",l.exclude_finance):""),
      async fields=>{
        const line=Object.fromEntries(["item_id","caption","description","qty","pu_ht","discount","vat_rate","purchase_nature"].map(k=>[k,fields[k]]));
        if(!editing&&!line.item_id&&!line.caption?.trim()&&!creating) throw Error("Choisissez un article ou saisissez un libellé.");
        if(!line.item_id&&line.caption?.trim()&&!editing&&line.pu_ht==="") throw Error("Renseignez le prix HT de la ligne libre.");
        if(creating) {
          if(!fields.partner_id) throw Error("Sélectionnez un tiers.");
          const rows=valOf(fields,"lignes_ocr")?imported:(line.item_id||line.caption?.trim()?[line]:[]);
          const payload={type:fields.type,partner_id:fields.partner_id,date:fields.date,
            reference:fields.reference,section_projet:fields.section_projet,lines:rows,
            payment_term:fields.payment_term,due_date:fields.due_date,due_date_mode:fields.due_date_mode,
            payment_received_date:fields.payment_received_date,validity_days:fields.validity_days};
          if(prefill&&Number(fields.type)===23) {
            Object.assign(payload,{shipping_ht:shipping,ocr:{invoice_number:prefill.invoice_number,
              kind:prefill.kind,confidence:prefill.confidence,warnings:prefill.warnings,amount_ht:prefill.amount_ht}});
          }
          const result=prefill&&Number(fields.type)===23?await api("brouillon-facture",payload):await gestion("documents",payload);
          expense=null;
          go("piece-"+target(result.data.document.id));
        } else {
          const endpoint=editing?lineEndpoint(d.id,key):"documents/"+target(d.id)+"/lines";
          await gestion(endpoint,editing?{...line,exclude_footer:valOf(fields,"exclude_footer"),exclude_finance:valOf(fields,"exclude_finance"),
            reprendre_imputation_tva:valOf(fields,"reprendre_imputation_tva")}:line);
          await refresh(editing?"Ligne modifiée.":"Ligne ajoutée.");
        }
      },creating?"Créer le brouillon":adding?"Ajouter":"Enregistrer");
    const el=formElement().elements;
    if(creating) el.type.onchange=()=>{
      const buy=Number(el.type.value)>=20;
      const parties=buy?look.suppliers:look.customers.filter(x=>!x.blocked);
      const repl=(select,rows,label)=>select.replaceChildren(new Option(label,""),...rows.map(r=>new Option(r.label,r.value)));
      repl(el.partner_id,parties,"Choisir un tiers");
      repl(el.item_id,articles(buy?"purchase":"sale"),"Ligne libre");
    };
    const rate=el.vat_rate;
    let tauxPropose="";
    const afficheTva=()=>{
      const point=formElement().querySelector("[data-vat-line-preview]");
      const item=look.items.find(i=>i.value===(el.item_id?.value||l.item_id));
      const sens=(creating?Number(el.type.value)>=20:purchase)?"purchase":"sale";
      const effect=rate.value===""?item?.vat_rate:Number(rate.value);
      const n=String(Math.round((effect||0)*100));
      const snap=l.vat_profile_snapshot;
      const selection=editing&&snap?.taux===n&&!el.reprendre_imputation_tva?.checked?snap:item?.vat_accounts_by_rate?.[n]?.[sens];
      point.textContent=selection?.base&&selection?.tva?("Comptes HT / TVA : "+selection.base+" / "+selection.tva+" à "+(effect||0).toLocaleString("fr-FR")+" %."):
        (n!=="0"&&Object.values(item?.vat_accounts_by_rate||{}).some(p=>p[sens])?"Aucune imputation pour ce taux et ce sens ; la proposition comptable devra être contrôlée.":"");
    };
    rate.addEventListener("input",afficheTva);
    el.reprendre_imputation_tva?.addEventListener("change",afficheTva);
    el.item_id?.addEventListener("change",()=>{
      const item=look.items.find(i=>i.value===el.item_id.value);
      if(rate.value===""||rate.value===tauxPropose) {
        tauxPropose=item?String(item.vat_rate):"";
        rate.value=tauxPropose;
      }
      afficheTva();
    });
    afficheTva();
    if(creating) bindDuePreview(formElement(),fromCode);
  }

  async function editDocument(p) {
    const look=await loadGestion("lookups");
    form("Modifier la pièce",grid([req("date","Date",p.date,"date"),
      select("vat_regime","Régime de TVA",(look.vat_regimes||[]).filter(v=>p.document.type<20||v!==look.vat_regime_formation).map(v=>[v,v]),p.vat_regime),
      select("due_date_mode","Calcul de l’échéance",[["auto","Selon la condition de règlement"],["manual","Date manuelle"]],p.due_date_mode||"auto"),
      text("due_date","Échéance",p.due_date,"date"),
      text("payment_received_date","Date de réception",p.payment_received_date,"date"),
      number("validity_days","Validité du devis (jours)",p.validity_days,"1",'min="0" max="900"'),
      text("delivery_date","Date de livraison",p.delivery_date,"date"),text("reference","Référence",p.reference),
      text("buyer_reference","Référence acheteur",p.buyer_reference),text("service_code","Code service",p.service_code),
      select("payment_term","Délai de règlement",options(look.payment_terms),p.payment_term,"Par défaut"),
      select("payment_mode","Mode de règlement",options(look.payment_modes),p.payment_mode,"Par défaut"),
      number("discount_rate","Remise de pied (%)",p.discount_rate),number("financial_discount_rate","Escompte (%)",p.financial_discount_rate),
      number("shipping_ht","Frais de port HT",p.shipping_ht),number("shipping_vat_rate","TVA du port (%)",p.shipping_vat_rate)])+
      '<output class="caption" data-gp-echeance aria-live="polite"></output>'+
      check("attach_cgv","Joindre les CGV",p.document.attach_cgv)+textarea("notes","Notes",p.notes),async fields=>{
        await gestion("documents/"+target(p.document.id),{...fields,attach_cgv:valOf(fields,"attach_cgv")});
        await refresh("Pièce mise à jour.");
      });
    bindDuePreview(formElement(),p.document.type,p.document.partner_id);
  }
  function livraison(p) {
    const d=p.document, rows=p.lines.filter(l=>l.qty>l.delivered_qty);
    const noun=d.flow==="purchase"?"réception":"livraison";
    form("Préparer la "+noun,`<p>Indiquez les quantités à transférer. Le reliquat reste sur la commande. Si nécessaire, le moteur valide d’abord la commande d’origine.</p>`+
      grid(rows.map((l,i)=>number("qty_"+i,esc(l.caption),Math.max(0,l.qty-l.delivered_qty),"0.001",
        'min="0" max="'+esc(Math.max(0,l.qty-l.delivered_qty))+'"'))),async fields=>{
        const quantities=Object.fromEntries(rows.map((r,i)=>[r.id,Number(fields["qty_"+i])]).filter(([,n])=>n>0));
        if(!Object.keys(quantities).length) throw Error("Renseignez au moins une quantité.");
        const output=await gestion("documents/"+target(d.id)+"/deliver",{quantities});
        go("piece-"+target(output.detail.document.id));
      },"Créer le bon de "+noun);
  }

  async function inventory() {
    const [stock,look]=await Promise.all([api("stocks"),loadGestion("lookups")]);
    const choices=stock.items.filter(i=>i.manage_stock).map(i=>[i.id,i.id+" — "+i.caption]);
    if(!choices.length) throw Error("Créez un article géré en stock pour démarrer un inventaire.");
    const row=(id="")=>`<div class="gestion-repeat">${select("item_id","Article",choices,id,"Choisir")}
      ${req("new_qty","Quantité comptée","","number",'min="0" step="0.001"')}
      ${number("unit_price","Coût unitaire","","0.00001",'min="0"')}
      <button type="button" class="gestion-remove">Retirer</button></div>`;
    form("Nouvel inventaire",grid([req("date","Date",today(),"date"),select("storehouse","Dépôt",options(look.storehouses),look.storehouses[0]),
      select("kind","Type d’inventaire",options(["Périodique","Initial"]),"Périodique")])+
      `<div id="gestion-inventaire">${row()}</div><button type="button" id="gestion-ajout">Ajouter un comptage</button>
       <p>La validation met à jour les quantités et inscrit les écarts dans les mouvements de stock.</p>`,async fields=>{
        const lines=[...formElement().querySelectorAll(".gestion-repeat")].map(el=>
          Object.fromEntries([...el.querySelectorAll("input,select")].map(i=>[i.name,i.value])));
        if(!lines.length||lines.some(r=>!r.item_id)) throw Error("Choisissez un article sur chaque ligne.");
        if(new Set(lines.map(r=>r.item_id)).size!==lines.length) throw Error("Un article ne peut figurer qu’une fois dans l’inventaire.");
        await gestion("inventory",{date:fields.date,storehouse:fields.storehouse,kind:fields.kind,lines});
        await refresh("Inventaire validé.");
      },"Valider l’inventaire");
    const list=document.querySelector("#gestion-inventaire");
    document.querySelector("#gestion-ajout").onclick=()=>list.insertAdjacentHTML("beforeend",row());
    list.onclick=e=>{if(e.target.matches(".gestion-remove")) e.target.closest(".gestion-repeat").remove();};
  }

  async function machineForm(e={}) {
    const [look,refs]=await Promise.all([loadGestion("lookups"),api("reperes")]);
    form(e.id?"Modifier l’équipement":"Nouvel équipement",
      grid([select("client_id","Client",pair(look.customers),e.client_id,"Choisir un client"),req("name","Nom de l’équipement",e.name),
        text("serial","Numéro de série",e.serial),text("category","Catégorie",e.category),text("site","Site",e.site),text("contract","Contrat",e.contract),
        text("contract_start","Début du contrat",e.contract_start,"date"),text("contract_end","Fin du contrat",e.contract_end,"date"),
        select("guarantee_type","Garantie",options(refs.guarantees),e.guarantee_type,"Sans type"),
        select("extension_guarantee_type","Extension de garantie",options(refs.guarantees),e.extension_guarantee_type,"Sans extension")])+
      group("Couvertures",grid([["parts","Pièces"],["labour","Main d’œuvre"],["travel","Déplacement"]].flatMap(([k,l])=>
        [text(k+"_start","Début · "+l,e[k+"_start"],"date"),text(k+"_end","Fin · "+l,e[k+"_end"],"date")])))+
      textarea("notes","Notes",e.notes)+check("active","Équipement actif",e.active!==false),async fields=>{
        const result=await api("equipement",{...fields,id:e.id,active:valOf(fields,"active")});
        if(e.id) await refresh(result.message);
        else go("equipement-"+target(result.id));
      });
  }


  function corrigerReglement(data) {
    const {reglement:r,comptes_banque,verrou,modes,revision,revision_compta}=data.reglementFiche;
    if(verrou) return notify(verrou);
    const bank=r.treasury_account||((r.mode==="Virement"&&r.bank)?"512000":"");
    form("Corriger le règlement",'<p>La date, le montant et les échéances affectées restent inchangés. Pour un virement, sélectionnez le compte bancaire réel.</p>'+
      grid([select("mode","Mode de règlement",options([...new Set([...modes,r.mode].filter(Boolean))]),r.mode),
        select("treasury_account","Compte bancaire",comptes_banque.map(c=>[c.compte,c.compte+" · "+c.libelle]),bank,"Choisir un compte"),
        text("bank","Libellé de la banque",r.bank),text("reference","Référence",r.reference)])+
      (!comptes_banque.length?'<p class="gestion-notes">Aucun compte bancaire 512 actif dans le plan comptable.</p>':""),
      async fields=>{
        const result=await api("corriger-reglement",{...fields,id:r.id,revision,revision_compta});
        await refreshResponse(result);
      },"Enregistrer la correction");
    const el=document.querySelector("#action-form");
    const update=()=>{
      const v=el.elements.mode.value==="Virement";
      el.elements.treasury_account.disabled=!v;
      el.elements.treasury_account.required=v;
    };
    el.elements.mode.addEventListener("change",update);
    update();
  }
  async function payment(data,key) {
    const look=await loadGestion("lookups"), rows=data.commitments.filter(c=>c.remaining>0);
    const one=rows.find(c=>c.id===key);
    if(!rows.length) throw Error("Aucune échéance ouverte à régler.");
    form("Enregistrer un règlement",(one?metrics([["Échéance",one.doc_number],["Restant dû",amount(one.remaining)]]) :
      group("Échéances",rows.map((r,i)=>check("due_"+i,esc(r.doc_number+" · "+r.partner_name+" · "+amount(r.remaining)),false)).join("")))+
      grid([req("amount","Montant (€)",one?.remaining,"number",'min="0.01" step="0.01"'+(one?' max="'+esc(one.remaining)+'"':"")),
        select("mode","Mode de règlement",options(look.payment_modes),"Virement"),req("date","Date",today(),"date"),text("reference","Référence"),
        text("bank","Banque"),select("remittance_mode","Mode de remise",options(look.remittance_modes),"","Aucun"),
        text("due_date","Échéance de l’effet","","date")]),async fields=>{
        const chosen=one?[one]:rows.filter((r,i)=>valOf(fields,"due_"+i));
        if(!chosen.length) throw Error("Sélectionnez une échéance.");
        if(new Set(chosen.map(r=>r.kind+":"+r.partner_id)).size!==1) throw Error("Sélectionnez des échéances d’un même tiers.");
        await api("reglement",{...fields,commitment_ids:chosen.map(r=>r.id)});
        await refresh("Règlement enregistré.");
      });
  }
  async function readUpload(file,max) {
    if(!file?.size || file.size>max) throw Error("Choisissez un fichier dans la limite indiquée.");
    const buffer=new Uint8Array(await file.arrayBuffer());
    let binary="";
    for(let i=0;i<buffer.length;i+=0x8000) binary+=String.fromCharCode(...buffer.subarray(i,i+0x8000));
    return btoa(binary);
  }
  let importDraft=null;
  function importer() {
    form("Importer des clients",`<p>Fichier Excel ou CSV, 12 Mo maximum. Vérifiez les correspondances et les doublons avant de confirmer.</p>`+
      text("file","Fichier","", "file",'accept=".xlsx,.xlsm,.csv,.tsv,.txt"')+
      textarea("text","Ou coller les lignes du tableau","")+
      select("policy","Doublons",[["skip","Ignorer"],["update","Mettre à jour"]],"skip"),async fields=>{
        const payload={text:fields.text,policy:fields.policy,has_header:true};
        if(fields.file?.size) Object.assign(payload,{file_b64:await readUpload(fields.file,12*1024*1024),filename:fields.file.name});
        const preview=await api("apercu-clients",payload);
        importDraft={payload,preview};
        show();
      },"Prévisualiser");
  }
  function importPreview() {
    if(!importDraft) return "";
    const p=importDraft.preview;
    return card("Aperçu de l’import des clients",`<p>${esc(p.fatal||"Vérifiez les colonnes reconnues.")}</p>
      ${grid(p.headers.map((header,i)=>select("mapping_"+i,esc(header),p.fields.map(f=>[f.key,f.label]),p.mapping[i],"Ignorer")))}
      ${table(["Ligne","Client","Action","Remarques"],p.entries.map(e=>`<tr>${column(e.row)}${column(e.name)}${column(e.action)}
      ${column([...(e.errors||[]),...(e.warnings||[])].join(" · "))}</tr>`),"Aucune ligne trouvée.")}
      <div class="row-actions">${action("Recalculer l’aperçu","gp-import-recalculer")}${p.fatal?"":primary("Confirmer l’import","gp-import-appliquer")}</div>`,
      action("Fermer","gp-import-fermer"));
  }
  function importMapping() {
    const selections=document.querySelectorAll('select[name^="mapping_"]');
    return Object.fromEntries([...selections].filter(x=>x.value).map(x=>[x.name.slice(8),x.value]));
  }
  function confirm(title,paragraph,operation,verb) {
    form(title,`<p>${esc(paragraph)}</p>`,operation,verb);
  }
  function refreshResponse(result) { return refresh(result.message); }

  async function act(name,key,data,espace,view) {
    switch(name) {
    case "gp-piece-joindre": {
      const look=await loadGestion("lookups");
      return form("Joindre un fichier",select("tiers","Tiers",pair(look.customers.concat(look.suppliers)),"","Choisir un tiers")+
        text("file","Fichier","","file","required")+select("portee","Portée",data.attachments.portees,0)+text("note","Note"),async f=>{
          const result=await api("joindre",{tiers:f.tiers,nom:f.file.name,note:f.note,portee:f.portee,
            contenu:await readUpload(f.file,10*1024*1024)});
          await refreshResponse(result);
        },"Joindre le fichier");
    }
    case "gp-piece-portee": {
      const a=data.attachments.pieces[Number(key)];
      return form("Modifier la portée",select("portee","Portée",data.attachments.portees,a.portee),async f=>
        refreshResponse(await api("portee-piece",{...f,tiers:a.tiers,id:a.id})));
    }
    case "gp-tiers": return tierForm(null,key);
    case "gp-tiers-edit": return tierForm(data.partner,data.partner.kind);
    case "gp-tiers-statut": {
      const p=data.partner, verb=p.archived?"Réactiver":"Archiver";
      return confirm(verb+" la fiche",verb+" la fiche de "+p.name+" ?",async()=>refreshResponse(
        await api("archive-tiers",{id:p.id,archived:!p.archived})),verb);
    }
    case "gp-contact": {
      const p=data.partner,c=key===""?{}:p.contacts[Number(key)];
      return form(c.id?"Modifier le contact":"Ajouter un contact",grid([req("name","Nom",c.name),
        text("function","Fonction",c.function),text("phone","Téléphone",c.phone,"tel"),
        text("mobile","Portable",c.mobile,"tel"),text("email","Courriel",c.email,"email")]), async fields=>refreshResponse(
        await api("contact",{id:p.id,index:key===""?null:Number(key),contact_id:c.id,fields})));
    }
    case "gp-liaison-article": {
      const p=data.partner,l=key===""?{}:p.linked_items[Number(key)],lookup=await loadGestion("lookups");
      return form("Article lié au client",select("item_id","Article",pair(lookup.items.filter(i=>i.usage==="both"||i.usage==="sale")),l.item_id)+
        text("reference","Référence client",l.reference)+number("price","Prix négocié HT",l.price)+number("discount","Remise (%)",l.discount)+
        (key!==""?check("remove","Retirer cette liaison",false):""),async f=>refreshResponse(
          await api("article-lie",{id:p.id,previous:l.item_id,remove:valOf(f,"remove"),fields:f})));
    }
    case "gp-article": return articleForm(data.item);
    case "gp-article-fournisseur": {
      const i=data.item, s=key===""?{}:i.suppliers[Number(key)], look=await loadGestion("lookups");
      return form("Fournisseur de l’article",select("supplier_id","Fournisseur",pair(look.suppliers),s.supplier_id,"Choisir")+
        text("reference","Référence fournisseur",s.reference)+number("price","Prix d’achat HT",s.price,"0.00001")+
        check("main","Fournisseur principal",s.main)+(key!==""?check("remove","Retirer la liaison",false):""),async f=>refreshResponse(
          await api("fournisseur-article",{...f,id:i.id,main:valOf(f,"main"),remove:valOf(f,"remove")})));
    }
    case "gp-article-composant": {
      const i=data.item, c=key===""?{}:i.components[Number(key)], look=await loadGestion("lookups");
      return form("Composant de fabrication",select("item_id","Article",pair(look.items.filter(r=>r.type!==3)),c.item_id,"Choisir")+
        req("qty","Quantité",c.qty??1,"number",'min="0.001" step="0.001"')+number("price","Coût HT",c.price)+
        check("exclude_price","Exclure du prix",c.exclude_price)+(key!==""?check("remove","Retirer le composant",false):""),async f=>refreshResponse(
          await api("composant",{...f,id:i.id,exclude_price:valOf(f,"exclude_price"),remove:valOf(f,"remove")})));
    }
    case "gp-article-statut": {
      await gestion("items/status",{ids:[key],active_state:data.item.active_state?0:1}); await refresh("Statut modifié."); break;
    }
    case "gp-document":
    case "gp-document-ocr":
    case "gp-ligne":
    case "gp-ligne-edit": return pieceForm(name,key,data,espace);
    case "gp-ligne-detail": return editLineDetail(data.piece,key);
    case "gp-ligne-date": return editLineDate(data.piece,key);
    case "gp-ligne-delete":
      return confirm("Retirer la ligne","La ligne sera retirée du brouillon.",async()=>{
        await gestion("documents/"+target(data.piece.document.id)+"/lines/"+target(key),{},"DELETE");
        await refresh("Ligne retirée.");
      },"Retirer la ligne");
    case "gp-entete": return editDocument(data.piece);
    case "gp-condition": return paymentConditionForm(data.paymentSetup,key);
    case "gp-condition-test": return testPaymentCondition(data.paymentSetup);
    case "gp-conditions-defaut": {
      const {conditions,defaults}=data.paymentSetup;
      return form("Conditions par défaut",grid([select("sale","Ventes",options(conditions),defaults.sale),
        select("purchase","Achats",options(conditions),defaults.purchase)]),async f=>refreshResponse(await api("defauts-reglement",f)));
    }
    case "gp-livraison": return livraison(data.piece);
    case "gp-transformer":
      return form("Transformer la pièce",select("target_type","Pièce à créer",pair(data.piece.targets)),async fields=>{
        const result=await gestion("documents/"+target(key)+"/transform",fields); go("piece-"+target(result.detail.document.id));
      },"Créer la pièce liée");
    case "gp-valider": {
      const p=data.piece,d=p.document;
      const full=value=>value?value.split("-").reverse().join("/"):"—";
      const exercice=espace?.analytique;
      const hors=exercice?.debut&&exercice?.fin&&d.date&&
        (d.date<exercice.debut||d.date>exercice.fin);
      const avant=p.due_date&&d.date&&p.due_date<d.date;
      const controle=hors||avant
        ? `<div class="gestion-group" role="alert"><strong>Vérifiez les dates avant de valider</strong>
           ${hors?`<p>La date de la pièce est hors de l’exercice courant (${esc(full(exercice.debut))} au ${esc(full(exercice.fin))}). Vérifiez l’exercice auquel elle doit être rattachée en comptabilité.</p>`:""}
           ${avant?"<p>L’échéance précède la date de la pièce.</p>":""}</div>
           <label class="check"><input type="checkbox" name="dates_verifiees" required> J’ai vérifié ces dates et je confirme la validation de cette pièce.</label>`
        : "<p>Vérifiez les dates avant d’attribuer un numéro définitif.</p>";
      return form("Valider la pièce",metrics([["Type",d.type_label||"Pièce commerciale"],
        ["Client ou fournisseur",d.partner_name||"—"],["Référence",d.number||"Brouillon"],
        ["Date de la pièce",full(d.date)],["Échéance",full(p.due_date)],["Total TTC",amount(d.total_ttc)]])+
        controle,async fields=>{
          if((hors||avant)&&!valOf(fields,"dates_verifiees")) throw Error("Confirmez que vous avez vérifié ces dates.");
          await gestion("documents/"+target(key)+"/validate",{}); await refresh("Pièce validée.");
        },"Confirmer la validation");
    }
    case "gp-piece-delete":
      return confirm("Supprimer le brouillon","Supprimer cette pièce et ses lignes ?",async()=>{
        await api("supprimer-piece",{id:key}); go(data.piece.document.flow==="purchase"?"achats":"atelier");
      },"Supprimer");
    case "gp-acompte":
      return form("Créer une facture d’acompte",grid([number("percent","Pourcentage",30,"0.01",'min="0" max="100"'),
        number("amount","Montant fixe (facultatif)","","0.01",'min="0"'),select("base","Base de calcul",options(["TTC","HT"]),"TTC"),
        number("vat_rate","Taux de TVA (%)","","0.01",'min="0" max="100"'),number("due_days","Échéance (jours)","","1",'min="0"')])+
        text("label","Libellé"),async fields=>{
          const result=await api("acompte",{...fields,id:key}); go("piece-"+target(result.id));
        },"Créer le brouillon");
    case "gp-acompte-affecter":
      return form("Rattacher un acompte",select("deposit_id","Facture d’acompte",data.links.available_deposits.map(d=>[d.id,d.number+" · "+amount(d.total_ttc)])),async fields=>
        refreshResponse(await api("affecter-acompte",{...fields,id:key})),"Rattacher");
    case "gp-verifier": {
      const state=await api(query("controle-piece",{id:key}));
      const format=(row)=>typeof row==="string"?row:row.message||row.label||row.detail||"";
      const all=[...(state.blocking||[]),...(state.warnings||[])].map(format).filter(Boolean);
      return form("Contrôle de la pièce",all.length?`<ul>${all.map(s=>`<li>${esc(s)}</li>`).join("")}</ul>`:"<p>Le contrôle n’a signalé aucun blocage ou avertissement.</p>",async()=>{},"Fermer");
    }
    case "gp-reappro-piece":
      return confirm("Réapprovisionner la commande","Créer les commandes fournisseurs pour les articles manquants de cette commande client ?",async()=>{
        const result=await api("reapprovisionner-piece",{id:key});
        if(result.ids.length===1) go("piece-"+target(result.ids[0]));
        else { notify(result.message); go("achats"); }
      },"Créer les commandes");
    case "gp-inventaire": return inventory();
    case "gp-inventaire-detail": {
      const inv=data.stock.inventories.find(x=>x.number===key);
      return form("Inventaire "+inv.number,table(["Article","Ancien stock","Compté","Écart","Coût"],
        inv.lines.map(r=>`<tr>${column(r.caption)}${column(r.old_qty)}${column(r.new_qty)}${column(r.diff)}${price(r.unit_price)}</tr>`),
        "Aucun comptage."),async()=>{},"Fermer");
    }
    case "gp-ajustement": {
      const stock=data.stock||await api("stocks");
      return form("Ajuster le stock",select("id","Article",stock.items.filter(i=>i.manage_stock).map(i=>[i.id,i.caption]),key,"Choisir")+
        req("qty","Quantité (+ entrée, − sortie)","","number",'step="0.001"')+number("cost","Coût unitaire HT","","0.00001")+
        req("reason","Motif"), async fields=>refreshResponse(await api("ajuster-stock",fields)),"Enregistrer le mouvement");
    }
    case "gp-journal-filtre": {
      const look=await loadGestion("lookups");
      return form("Filtrer le journal",grid([select("article","Article",pair(look.items),journalQuery.article,"Tous"),
        select("sens","Sens",[["all","Tous"],["in","Entrées"],["out","Sorties"]],journalQuery.sens||"all"),
        select("type","Type",Object.entries(data.ledger.types),journalQuery.type,"Tous"),text("du","Du",journalQuery.du,"date"),
        text("au","Au",journalQuery.au,"date")]),async fields=>{journalQuery=fields; await refresh();},"Appliquer");
    }
    case "gp-reappro": {
      const i=data.supplies.find(x=>x.id===key),look=await loadGestion("lookups");
      return form("Créer une commande fournisseur",`<p>${esc(i.caption)}</p>`+
        select("supplier","Fournisseur",pair(look.suppliers),i.supplier,"Choisir")+
        req("qty","Quantité",Math.max(1,i.threshold-i.stock),"number",'min="0.001" step="0.001"'),async f=>{
          const result=await api("reapprovisionner",{supplier:f.supplier,lines:[{id:i.id,qty:f.qty}]});
          go("piece-"+target(result.id));
        },"Créer le brouillon");
    }
    case "gp-machine": return machineForm(data.machine);
    case "gp-machine-delete":
      return confirm("Retirer l’équipement","Les interventions déjà enregistrées seront conservées.",async()=>{
        const result=await api("retirer-equipement",{id:key}); notify(result.message); go("equipements");
      },"Retirer");
    case "gp-diffuser-familles": return diffuserFamilles(data);
    case "gp-famille": {
      const [kind,id]=key.split(":");
      const list=kind==="article"?data.families.articles:found(kind,data.families.tiers);
      const f=list.find(x=>x.id===id)||{};
      const [refs,look]=await Promise.all([api("reperes"),loadGestion("lookups")]);
      const spec=refs.family_fields[kind==="article"?"article":"tiers"];
      const defaults=f.parametres||{};
      return form(id?"Modifier la famille":"Nouvelle famille",grid([text("id","Code",f.id,"text",id?"readonly":""),
        req("name","Nom",f.name),...(kind==="article"?[select("parent_id","Famille parente",list.filter(x=>x.id!==id&&!x.parent_id).map(x=>[x.id,x.name]),f.parent_id,"Aucune")]:[])])+
        textarea("description","Description",f.description)+group("Paramètres transmis aux fiches",'<p>Un champ vide ne fixe aucune valeur. Une sous-famille reprend les paramètres non renseignés de sa famille parente. Seules les fiches déjà configurées pour hériter suivent automatiquement. Pour reprendre les fiches existantes, utilisez « Appliquer aux fiches » dans la liste des familles.</p>'+
        grid(Object.entries(spec).map(([k,[l,t]])=>parameterField(k,l,t,defaults[k],look,"Non défini"))))+
        (id?check("retirer","Supprimer cette famille",false):""),async fields=>{
          const parametres=Object.fromEntries(Object.keys(spec).map(k=>[k,fields[k]]));
          const result=valOf(fields,"retirer")?await api("retirer-famille",{kind,id}):await api("famille",{id:fields.id,name:fields.name,description:fields.description,parent_id:fields.parent_id,kind,family_id:id,parametres});
          await refreshResponse(result);
        });
    }
    case "gp-gamme": {
      const r=data.ranges.find(x=>x.id===key)||{}, look=await loadGestion("lookups");
      const list=Array.from({length:5},(_,i)=>r.options?.[i]||{});
      return form(key?"Modifier la gamme":"Nouvelle gamme",req("name","Nom de la gamme",r.name)+
        select("base_item_id","Article de base",pair(look.items),r.base_item_id,"Choisir")+textarea("description","Description",r.description)+
        group("Axes et valeurs séparées par une virgule",list.map((o,i)=>grid([text("ax_"+i,"Axe "+(i+1),o.name),
          text("values_"+i,"Valeurs "+(i+1),o.values?.join(", "))])).join(""))+
        (key?check("retirer","Retirer la gamme et conserver les articles",false):""),async f=>{
          const result=valOf(f,"retirer")?await api("supprimer-gamme",{id:key}):await api("gamme",{id:key,name:f.name,
            base_item_id:f.base_item_id,description:f.description,
            options:list.map((_,i)=>({name:f["ax_"+i],values:f["values_"+i]}))});
          await refreshResponse(result);
        });
    }
    case "gp-relance":
      return confirm("Générer le courrier de relance","Créer le courrier et inscrire la relance dans le dossier ?",async()=>{
        const result=await api("relance",{id:key}); notify(result.message); go("courrier-"+target(result.id));
      },"Générer le courrier");
    case "gp-corriger-reglement": return corrigerReglement(data);
    case "gp-payer": return payment(data,key);
    case "gp-payer-groupe": return payment(data,"");
    case "gp-remise": {
      const used=new Set(data.remises.flatMap(r=>r.settlement_ids||[]));
      const rows=data.reglements.filter(r=>r.kind==="customer"&&!used.has(r.id));
      if(!rows.length) throw Error("Aucun règlement client disponible pour une remise.");
      return form("Créer une remise en banque",group("Règlements",rows.map((r,i)=>check("reg_"+i,
        esc(dates(r.date)+" · "+(r.reference||r.mode)+" · "+amount(r.amount)),false)).join(""))+
        grid([text("bank","Banque"),text("reference","Référence")]),async f=>refreshResponse(await api("remise",{...f,
          ids:rows.filter((r,i)=>valOf(f,"reg_"+i)).map(r=>r.id)})),"Créer la remise");
    }
    case "gp-courrier": {
      const look=await loadGestion("lookups");
      return form("Nouveau courrier ou contrat",select("template","Modèle",data.letters.modeles)+
        select("partner","Tiers",pair(look.customers.concat(look.suppliers)),"","Sans tiers")+text("title","Titre"),async fields=>{
        const d=await api("courrier",fields); go("courrier-"+target(d.id));
      },"Créer le document");
    }
    case "gp-courrier-edit": {
      const l=data.letter;
      return form("Modifier le document",req("title","Titre",l.title)+select("status","État",options(l.statuses),l.status)+
        l.paragraphs.map((p,i)=>textarea("p_"+i,"Paragraphe "+(i+1),p)).join(""),async f=>refreshResponse(
          await api("modifier-courrier",{id:key,title:f.title,status:f.status,version:l.version,
            paragraphs:l.paragraphs.map((_,i)=>f["p_"+i])})));
    }
    case "gp-cgv":
      return form("Conditions générales de vente",req("title","Titre",data.cgv.title)+textarea("text","Texte",data.cgv.text)+
        check("attach_by_default","Joindre aux nouvelles pièces",data.cgv.attach_by_default),async fields=>{
          await gestion("cgv",{...fields,attach_by_default:valOf(fields,"attach_by_default")}); await refresh("CGV enregistrées.");
        });
    case "gp-choix": {
      const found=data.choiceLists.find(x=>x.name===key),choices=found.values.map(v=>[v.value,v.label]);
      return form(found.label,`<p>${esc(found.description)}</p>`+
        select("action","Action",[["add","Ajouter"],["rename","Renommer"],["move","Déplacer"],["delete","Retirer"],["reset","Rétablir les valeurs par défaut"]])+
        select("value","Option existante",choices,"","Choisir")+text("new","Nouvelle valeur")+
        (found.units?text("code","Code d’unité"):"")+select("direction","Déplacer",[["-1","Vers le haut"],["1","Vers le bas"]]),
        async f=>refreshResponse(await gestion("options/"+target(key),{...f,label:f.new,value:f.action==="add"?f.new:f.value})));
    }
    case "gp-ocr":
      return form("Lire une facture fournisseur",`<p>PDF, Factur-X, XML ou image, jusqu’à 10 Mo.</p>`+
        text("file","Facture","","file",'required accept=".pdf,.xml,.jpg,.jpeg,.png,.tif,.tiff"'),async fields=>{
          const ext=fields.file.name.match(/\.[^.]+$/)?.[0]||"";
          expense=await api("lire-facture",{format:ext,content:await readUpload(fields.file,10*1024*1024)});
          show();
        },"Prévisualiser");
    case "gp-ocr-fermer": expense=null; show(); break;
    case "gp-import-tiers": return importer();
    case "gp-import-fermer": importDraft=null; show(); break;
    case "gp-import-recalculer": {
      const payload={...importDraft.payload,mapping:importMapping()};
      importDraft={payload,preview:await api("apercu-clients",payload)}; show(); break;
    }
    case "gp-import-appliquer": {
      const payload={...importDraft.payload,mapping:importMapping()};
      return confirm("Confirmer l’import","Enregistrer les fiches après le contrôle des doublons ?",async()=>{
        const result=await api("importer-clients",{...payload,confirmed:true}); importDraft=null;
        await refresh(result.result.message);
      },"Importer les clients");
    }
    }
  }

  function change(field) {
    if(field.name!=="type_pieces" || !field.closest("[data-gestion-piece-filter]")) return;
    salesType=field.value;
    show();
    document.querySelector("[data-gestion-piece-filter] select")?.focus();
  }
  return {load,render,act,change,suivre,focusNavigation};
}

