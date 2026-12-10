// Les filtres et le tri restent en place à l’ouverture du volet de détail.
const preferences=new Map();
const collator=new Intl.Collator("fr",{numeric:true,sensitivity:"base"});
const normaliser=text=>text.normalize("NFD").replace(/\p{Diacritic}/gu,"").toLowerCase();
function valeur(cell) {
  const txt=cell.textContent.trim();
  if (cell.classList.contains("money")) return Number(txt.replace(/[^\d,-]/g,"").replace(",","."));
  const d=/^(\d{2})\/(\d{2})\/(\d{4})$/.exec(txt);
  return d ? d[3]+d[2]+d[1] : txt;
}
export function activerTableaux(root,vue,selection) {
  for (const zone of root.querySelectorAll(".scroll")) {
    if (zone.closest(".details")) continue;
    const table=zone.querySelector("table"), body=table.tBodies[0], rows=[...body.rows];
    const headers=[...table.tHead.rows[0].cells];
    const key=vue+":"+headers.map(h=>h.textContent).join("|");
    const state=preferences.get(key)||{query:"",sort:-1,order:1,compact:false,category:"",widths:{}};
    preferences.set(key,state);
    const tools=document.createElement("div");
    tools.className="table-tools";
    tools.innerHTML='<input type="search" aria-label="Filtrer les lignes" placeholder="Filtrer les lignes…"><span role="status"></span><button type="button">Vue compacte</button>';
    zone.before(tools);
    const search=tools.querySelector("input"), density=tools.querySelector("button");
    const status=tools.querySelector("span");
    const category=zone.closest("[data-table-category]")?.dataset.tableCategory;
    const catIndex=headers.findIndex(h=>category ? h.textContent===category :
      ["Journal","État","Type","Avancement","Catégorie","Statut"].includes(h.textContent));
    if (catIndex>=0) {
      const categories=[...new Set(rows.map(r=>r.cells[catIndex].textContent.trim()).filter(Boolean))].sort(collator.compare);
      if (categories.length>1) {
        const select=document.createElement("select"), name=headers[catIndex].textContent;
        select.setAttribute("aria-label","Filtrer par "+name.toLowerCase());
        select.append(new Option(name+" · Tout",""),...categories.map(c=>new Option(c,c)));
        if (!categories.includes(state.category)) state.category="";
        select.value=state.category;
        select.onchange=()=>{state.category=select.value;filter();};
        search.after(select);
      } else state.category="";
    } else state.category="";
    search.value=state.query;
    const indexed=new Map(rows.map(r=>[r,normaliser(r.innerText)]));
    for (const r of rows) {
      const control=r.querySelector('[data-action="detail"]');
      if (control?.dataset.key && control.dataset.key===selection) r.classList.add("selected");
    }
    function filter() {
      const q=normaliser(search.value.trim());
      state.query=search.value;
      let shown=0;
      for (const r of rows) {
        r.hidden=(q!=="" && !indexed.get(r).includes(q)) || (state.category!=="" && r.cells[catIndex].textContent.trim()!==state.category);
        if (!r.hidden) shown++;
      }
      status.textContent=shown+" / "+rows.length+(rows.length===1?" ligne":" lignes");
    }
    function sort() {
      if (state.sort<0) return;
      rows.sort((a,b)=>{
        const x=valeur(a.cells[state.sort]),y=valeur(b.cells[state.sort]);
        return state.order*(typeof x==="number"&&typeof y==="number"?x-y:collator.compare(x,y));
      });
      body.append(...rows);
      headers.forEach((h,i)=>h.setAttribute("aria-sort",i===state.sort?(state.order===1?"ascending":"descending"):"none"));
    }
    headers.forEach((h,i)=>{
      const b=document.createElement("button");
      b.textContent=h.textContent;
      b.title="Trier par "+b.textContent;
      b.onclick=()=>{state.order=state.sort===i?-state.order:1;state.sort=i;sort();};
      h.replaceChildren(b);
      const grip=document.createElement("span");
      grip.className="col-grip";
      grip.tabIndex=0;
      grip.setAttribute("role","separator");
      grip.setAttribute("aria-orientation","vertical");
      grip.setAttribute("aria-label","Largeur de la colonne "+b.textContent);
      grip.title="Glisser ou utiliser les flèches gauche et droite";
      grip.setAttribute("aria-valuemin","64");
      grip.setAttribute("aria-valuemax","800");
      const width=n=>{
        const w=Math.min(800,Math.max(64,Math.round(n)));
        h.style.minWidth=w+"px";
        h.style.width=w+"px";
        state.widths[i]=w;
        grip.setAttribute("aria-valuenow",String(w));
      };
      h.append(grip);
      if (state.widths[i]) width(state.widths[i]);
      else grip.setAttribute("aria-valuenow",String(Math.round(h.getBoundingClientRect().width)));
      grip.onpointerdown=e=>{
        const start=e.clientX, original=h.getBoundingClientRect().width;
        grip.setPointerCapture(e.pointerId);
        grip.onpointermove=move=>width(original+move.clientX-start);
        grip.onlostpointercapture=()=>{grip.onpointermove=null;};
      };
      grip.onkeydown=e=>{
        if (!["ArrowLeft","ArrowRight"].includes(e.key)) return;
        e.preventDefault();
        width((state.widths[i]||h.getBoundingClientRect().width)+(e.key==="ArrowLeft"?-16:16));
      };
      if (rows[0].cells[i].classList.contains("money")) h.classList.add("money");
    });
    function compact() {
      zone.classList.toggle("compact",state.compact);
      density.setAttribute("aria-pressed",String(state.compact));
    }
    density.onclick=()=>{state.compact=!state.compact;compact();};
    search.oninput=filter;
    filter();sort();compact();
  }
}
