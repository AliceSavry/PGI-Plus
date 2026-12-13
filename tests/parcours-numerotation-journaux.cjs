
const assert=require("node:assert/strict");
const {spawn}=require("node:child_process");
const {once}=require("node:events");
const {createInterface}=require("node:readline");
const {join}=require("node:path");
const {randomUUID}=require("node:crypto");
const {chromium}=require(process.env.PW||"playwright");
(async()=>{
  const server=spawn(process.env.PYTHON||"python3",[join(__dirname,"dossier_fictif.py")],{stdio:["ignore","pipe","inherit"]});
  let browser;
  try {
    const [url]=await Promise.race([once(createInterface({input:server.stdout}),"line"),
      once(server,"exit").then(()=>{throw Error("Serveur de test arrêté.");})]);
    browser=await chromium.launch({executablePath:process.env.CHROME||undefined,headless:true});
    const page=await browser.newPage({viewport:{width:1360,height:920},reducedMotion:"reduce"});
    page.setDefaultTimeout(7500);
    const errors=[];
    page.on("pageerror", e=>errors.push(String(e)));
    await page.goto(url);
    const base=await page.evaluate(async()=>"/d/"+((await (await fetch("/api/dossiers")).json())[0].id)+"/");
    const api=(endpoint,payload)=>page.evaluate(async ({base,endpoint,payload})=>{
      const opts=payload?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)}:{};
      const response=await fetch(base+endpoint,opts); const data=await response.json();
      if(!response.ok||data.ok===false) throw Error(JSON.stringify(data));
      return data;
    },{base,endpoint,payload});
    const cp="api/compta/travail/";
    await api(cp+"initialiser-plan",{revision:0,modele:"simplifie"});
    const when=(await api(cp+"espace")).debut;
    const add=async (journal,reference,libelle)=>{
      const state=await api(cp+"espace"); const id=randomUUID();
      await api(cp+"enregistrer",{id,revision:state.revision,journal,date:when,libelle,reference,
        lignes:[{compte:"625",debit:3.50},{compte:"512000",credit:3.50}]});
      return id;
    };
    const first=await add("VE","FACT-001","Première vente");
    const state=await api(cp+"espace");
    await api(cp+"valider",{id:first,revision:state.revision,revision_livre:state.revision_livre,date_piece:when,
      reference:"FACT-001",auteur:"Alice fictive",confirm:true});
    await add("VE","FACT-004","Vente avec écart");
    await add("AC","TICKET-PAPIER","Achat de test");
    const button=name=>page.getByRole("button",{name,exact:true});
    const validate=async (name,warning)=>{
      await page.goto(url.slice(0,-1)+base+"#compta/saisie-compta");
      await button(name).click();
      await button("Valider définitivement…").click();
      const dlg=page.getByRole("dialog",{name:"Valider définitivement l’écriture"});
      if(warning) await dlg.getByText("Écart dans les références de vente", {exact:false}).waitFor();
      const author=dlg.getByLabel("Nom du valideur",{exact:true});
      if(await author.evaluate(el=>el.tagName)==="INPUT") await author.fill("Alice fictive");
      else if(!(await author.inputValue())) await author.selectOption({index:1});
      await dlg.getByRole("checkbox").check();
      await button("Valider l’écriture").click();
      await dlg.waitFor({state:"hidden"});
    };
    await validate("Vente avec écart",true);
    await validate("Achat de test",false);
    await page.goto(url.slice(0,-1)+base+"#compta/journaux");
    await page.getByRole("columnheader",{name:"N° de pièce achat"}).waitFor();
    const row=page.getByRole("row",{name:/TICKET-PAPIER/});
    const numero=when.slice(2,7)+"-001";
    await row.getByText(numero,{exact:true}).waitFor();
    await row.getByRole("button",{name:"TICKET-PAPIER",exact:true}).click();
    await page.getByText("N° de pièce achat : "+numero,{exact:true}).waitFor();
    assert.deepEqual(errors,[]);
    console.log("Avertissement de vente non bloquant et numéro d’achat visible dans le journal et le détail.");
  } finally {if(browser) await browser.close();server.kill();}
})().catch(err=>{console.error(err);process.exitCode=1;});
