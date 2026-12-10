/** Ateliers natifs Solution Plus. Générer ne dépose rien. */
const layouts=[
  ["docx","WordCraft","Document Word"],
  ["xlsx","Gridcraft","Classeur Excel"],
  ["pptx","Deckcraft","Présentation PowerPoint"],
  ["pdf","PDF Craft","Création, extraction et assemblage"]
];
const limits={rows:100,cols:24,slides:30,pdf:6};
const themes=[["aube","Aube"],["nuit","Nuit"],["ardoise","Ardoise"],["sable","Sable"],
  ["olive","Olive"],["prune","Prune"],["ocean","Océan"],["aurore","Aurores boréales"]];
const column=index=>index<26?String.fromCharCode(65+index):column(Math.floor(index/26)-1)+column(index%26);
const el=(tag,attrs={},...children)=>{
  const node=document.createElement(tag);
  for(const [key,value] of Object.entries(attrs)) {
    if(value===true) node.setAttribute(key,"");
    else if(value!==false&&value!=null) node.setAttribute(key,String(value));
  }
  node.append(...children);
  return node;
};
const field=(label,control)=>{
  if(!control.hasAttribute("aria-label")) control.setAttribute("aria-label",label);
  return el("label",{class:"gestion-field"},label,control);
};
const button=(caption,run,attr={})=>{
  const result=el("button",{type:"button",...attr},caption);
  result.addEventListener("click",run);
  return result;
};
const enter=(value="",attrs={})=>{const input=el("input",{type:"text",...attrs});input.value=value;return input;};
const textarea=(rows,maximum,attrs={})=>el("textarea",{rows,maxlength:maximum,...attrs});
const caption=text=>el("p",{class:"caption"},text);
const chooser=(items,placeholder)=>{
  const node=el("select");
  if(placeholder) node.append(new Option(placeholder,""));
  for(const [value,name] of items) node.append(new Option(name,value));
  return node;
};
const blob=result=>{
  const string=atob(result.contenu), bytes=new Uint8Array(string.length);
  for(let i=0;i<bytes.length;i++) bytes[i]=string.charCodeAt(i);
  return new Blob([bytes],{type:result.mime});
};

function word() {
  const text=textarea(14,60000,{required:true});
  return {body:el("div",{class:"stack"},field("Texte du document",text),
    caption("Une ligne par paragraphe. Pour formater : # Titre, ## Sous-titre, - Puce, **gras**, *italique* ou > Citation.")),
  data:()=>({texte:text.value})};
}

function sheet() {
  const name=enter("Feuille1",{maxlength:31,required:true});
  const header=el("tr",{},el("th",{scope:"col"},"Ligne"));
  const body=el("tbody");
  const table=el("table",{},el("thead",{},header),body);
  const scroll=el("div",{class:"scroll",tabindex:0,role:"region","aria-label":"Grille Gridcraft"},table);
  let rows=0,cols=0;
  const cells=[];
  function appendCell(r,c) {
    const input=enter("",{"aria-label":"Cellule "+column(c)+(r+1),maxlength:400,autocomplete:"off"});
    input.style.minWidth="7.5rem";
    input.style.width="8.5rem";
    input.addEventListener("paste",e=>{
      const raw=e.clipboardData?.getData("text/plain");
      if(!raw||(!raw.includes("\t")&&!/[\r\n]/.test(raw))) return;
      e.preventDefault();
      const matrix=raw.replace(/\r\n?/g,"\n").replace(/\n$/,"").split("\n").map(line=>line.split("\t"));
      const n=matrix.length;
      const w=n>limits.rows?0:Math.max(...matrix.map(v=>v.length));
      if(n+r>limits.rows||w+c>limits.cols||matrix.some(row=>row.some(v=>v.length>400))) {
        alert.textContent="Collage trop grand pour cette grille (100 lignes, 24 colonnes et 400 caractères par cellule).";
        return;
      }
      alert.textContent="";
      while(cols<w+c) addCol();
      while(rows<n+r) addRow();
      matrix.forEach((row,i)=>row.forEach((value,j)=>{cells[r+i][c+j].value=value;}));
      table.dispatchEvent(new Event("input",{bubbles:true}));
    });
    input.addEventListener("keydown",ev=>{
      if(!["ArrowUp","ArrowDown","Enter"].includes(ev.key)) return;
      const next=r+(ev.key==="ArrowUp"?-1:1);
      if(next<0||next>=rows) return;
      ev.preventDefault();cells[next][c].focus();
    });
    cells[r].push(input);
    body.children[r].append(el("td",{},input));
  }
  function addRow() {
    if(rows>=limits.rows) return;
    const r=rows++;
    cells.push([]);
    body.append(el("tr",{},el("th",{scope:"row"},String(r+1))));
    for(let c=0;c<cols;c++) appendCell(r,c);
    addRowButton.disabled=rows===limits.rows;
  }
  function addCol() {
    if(cols>=limits.cols) return;
    const c=cols++;
    header.append(el("th",{scope:"col"},column(c)));
    for(let r=0;r<rows;r++) appendCell(r,c);
    addColButton.disabled=cols===limits.cols;
  }
  const alert=el("p",{role:"status",class:"caption"});
  const addRowButton=button("Ajouter une ligne",()=>{addRow();cells[rows-1][0].focus();});
  const addColButton=button("Ajouter une colonne",()=>{addCol();cells[0][cols-1].focus();});
  for(let c=0;c<4;c++) addCol();
  for(let r=0;r<6;r++) addRow();
  return {body:el("div",{class:"stack"},field("Nom de la feuille",name),scroll,
    el("div",{class:"row-actions"},addRowButton,addColButton),alert,
    caption("Vous pouvez coller un tableau depuis un tableur. Formules locales : =SOMME(A1:A5), MOYENNE, MIN, MAX, NB, ARRONDI, ABS ou SI. Une apostrophe initiale force le texte. Une seule feuille.")),
    data:()=>({feuille:name.value,lignes:cells.map(row=>row.map(c=>c.value))})};
}

function deck() {
  const theme=chooser(themes), stack=el("div",{class:"stack"});
  const items=[];
  function refresh() {
    items.forEach((item,index)=>{
      item.legend.textContent="Diapositive "+(index+1);
      item.up.disabled=index===0;
      item.remove.disabled=items.length===1;
      item.row.setAttribute("aria-label","Diapositive "+(index+1));
    });
    add.disabled=items.length===limits.slides;
  }
  function slide() {
    if(items.length>=limits.slides) return;
    const title=enter("",{required:true,maxlength:75});
    const subtitle=enter("",{maxlength:100});
    const points=textarea(4,785);
    const item={title,subtitle,points};
    item.legend=el("legend",{},"Diapositive");
    item.up=button("Monter",()=>{
      const i=items.indexOf(item);
      if(i<1)return;
      stack.insertBefore(item.row,items[i-1].row);
      [items[i-1],items[i]]=[items[i],items[i-1]];
      refresh();item.title.focus();stack.dispatchEvent(new Event("input",{bubbles:true}));
    });
    item.remove=button("Retirer",()=>{
      const i=items.indexOf(item);
      if(items.length<2)return;
      item.row.remove();items.splice(i,1);refresh();
      items[Math.min(items.length-1,i)].title.focus();
      stack.dispatchEvent(new Event("input",{bubbles:true}));
    });
    item.row=el("fieldset",{class:"gestion-card"},item.legend,
      field("Titre de la diapositive",title),field("Sous-titre (facultatif)",subtitle),
      field("Puces (une par ligne)",points),el("div",{class:"row-actions"},item.up,item.remove));
    stack.append(item.row);items.push(item);refresh();
    return item;
  }
  const add=button("Ajouter une diapositive",()=>slide()?.title.focus());
  slide();
  return {body:el("div",{class:"stack"},field("Thème",theme),stack,el("div",{class:"row-actions"},add),
    caption("Jusqu’à 30 diapositives et six puces par diapositive.")),
    data:()=>({theme:theme.value,diapositives:items.map(i=>({titre:i.title.value,sous_titre:i.subtitle.value,
      puces:i.points.value.split(/\r?\n/).map(s=>s.trim()).filter(Boolean)}))})};
}

function pdf(documents=[]) {
  const available=[...new Map(documents.filter(d=>d?.mime==="application/pdf"&&/^[a-f0-9]{64}$/.test(d.id||""))
    .map(d=>[d.id,d.nom||"PDF du dossier"])).entries()];
  const type=chooser([["texte","Créer un PDF à partir de texte"],...(available.length?
    [["pages","Extraire des pages ou assembler des PDF du dossier"]]:[])]);
  const text=textarea(12,35000,{required:true}), writing=field("Texte du PDF",text);
  const sources=[], blocks=el("div",{class:"stack"});
  function update() {
    const order=type.value==="pages";
    pages.hidden=!order; writing.hidden=order;
    text.disabled=order;
    sources.forEach((s,i)=>{
      s.document.disabled=!order;s.pages.disabled=!order;
      s.legend.textContent="PDF "+(i+1);
      s.remove.disabled=sources.length===1;
    });
    add.disabled=sources.length===limits.pdf;
  }
  function newSource() {
    const document=chooser(available,"Choisir un PDF");
    const pageRange=enter("",{maxlength:220,placeholder:"Toutes ou 1,3-5"});
    document.required=true;
    const item={document,pages:pageRange,legend:el("legend",{},"PDF")};
    item.remove=button("Retirer ce PDF",()=>{
      if(sources.length<2)return;
      item.row.remove();sources.splice(sources.indexOf(item),1);update();
      blocks.dispatchEvent(new Event("input",{bubbles:true}));
    });
    item.row=el("fieldset",{class:"gestion-card"},item.legend,
      field("Document PDF du dossier",document),field("Pages à copier (facultatif)",pageRange),item.remove);
    blocks.append(item.row);sources.push(item);update();return item;
  }
  const add=button("Ajouter un PDF",()=>{if(sources.length<limits.pdf)newSource().document.focus();});
  const pages=el("div",{class:"stack",hidden:true},blocks,el("div",{class:"row-actions"},add),
    caption("Les sources et les pages sont reprises dans l’ordre choisi. Les PDF chiffrés, signés, interactifs ou annotés ne sont pas repris. Les originaux ne changent pas."));
  if(available.length) newSource();
  type.addEventListener("change",update);update();
  return {body:el("div",{class:"stack"},field("Opération PDF",type),writing,pages,
    !available.length?caption("Importez un premier PDF au coffre pour extraire ou assembler ses pages."):""),
    data:()=>type.value==="texte"?{action:"texte",texte:text.value}:{action:"pages",sources:sources.map(s=>
      ({id:s.document.value,pages:s.pages.value}))}};
}

/**
 * generer(payload) effectue un POST de calcul sans stockage.
 * proposerDepot({nom,mime,contenu}, {titre,format}) ouvre le classement natif.
 * documents : versions PDF déjà importées dans le dossier, jamais des chemins.
 */
export function monterEditeursGedon(element,{generer,proposerDepot,documents=[],format:initial="docx"}) {
  if(typeof generer!=="function") throw Error("Le moteur de création GED&ON n’est pas disponible.");
  const tabs=el("div",{class:"row-actions","aria-label":"Choisir un atelier",role:"group"});
  const panel=el("div",{class:"stack"});
  let active, tabsById=new Map(), sections=new Map(), disposed=false;
  for(const [format,nom,description] of layouts) {
    const studio=({docx:word,xlsx:sheet,pptx:deck,pdf})[format](documents);
    const title=enter("",{required:true,maxlength:140,autocomplete:"off"});
    const submit=el("button",{type:"submit",class:"primary"},"Générer le fichier");
    const result=el("div",{class:"stack",hidden:true});
    const status=el("p",{role:"status",class:"caption"});
    const alert=el("p",{role:"alert",class:"gestion-notes",hidden:true});
    const form=el("form",{class:"stack"},field("Titre du fichier",title),studio.body,
      el("div",{class:"row-actions"},submit),status,alert,result);
    const section=el("section",{class:"card gestion-card stack","aria-label":nom},el("h3",{},nom),caption(description),form);
    let version=0;
    function modified() {
      version++;
      result.hidden=true; result.replaceChildren();
      alert.hidden=true; alert.textContent="";
      status.textContent="";
    }
    form.addEventListener("input",modified);
    async function run(fn) {
      try {alert.hidden=true;alert.textContent="";return await fn();}
      catch(error) {
        if(disposed) return;
        alert.textContent=error?.message||"L’opération n’a pas abouti.";
        alert.hidden=false;
      }
    }
    form.addEventListener("submit",async e=>{
      e.preventDefault();
      const now=++version;
      const request={format,titre:title.value.trim(),...studio.data()};
      result.hidden=true;result.replaceChildren();
      submit.disabled=true;
      status.textContent="Génération en cours…";
      try {
        await run(async()=>{
          const candidate=await generer(request);
          if(disposed||now!==version) return;
          if(!candidate?.nom||!candidate.mime||typeof candidate.contenu!=="string") throw Error("Le fichier généré est indisponible.");
          const tools=el("div",{class:"row-actions"});
          tools.append(button("Télécharger le fichier",()=>run(async()=>{
            const address=URL.createObjectURL(blob(candidate));
            const anchor=el("a",{href:address,download:candidate.nom});
            document.body.append(anchor);anchor.click();anchor.remove();
            setTimeout(()=>URL.revokeObjectURL(address),30000);
          })));
          if(typeof proposerDepot==="function") {
            const dep=button("Classer dans GED&ON",async()=>{
              dep.disabled=true;
              try {await run(()=>proposerDepot(candidate,{titre:request.titre,format}));}
              finally {dep.disabled=false;}
            });
            tools.append(dep);
          }
          result.append(el("p",{},el("strong",{},candidate.nom)),caption("Fichier généré, pas encore classé."),tools);
          result.hidden=false;
        });
      } finally {submit.disabled=false;status.textContent="";}
    });
    const tab=button(nom,()=>show(format),{"aria-pressed":false});
    tab.title=description;
    tabs.append(tab);panel.append(section);tabsById.set(format,tab);sections.set(format,section);
  }
  function show(format) {
    active=tabsById.has(format)?format:"docx";
    for(const [id,tab] of tabsById) {
      tab.setAttribute("aria-pressed",id===active?"true":"false");
      tab.classList.toggle("primary",id===active);
      sections.get(id).hidden=id!==active;
    }
  }
  element.replaceChildren(el("h2",{},"Ateliers GED&ON"),tabs,
    caption("Créez un nouveau fichier ici. Aucun original existant n’est modifié. Téléchargez-le ou classez-le explicitement avant de quitter."),panel);
  show(initial);
  return {ouvrir:show,detruire(){disposed=true;element.replaceChildren();}};
}
