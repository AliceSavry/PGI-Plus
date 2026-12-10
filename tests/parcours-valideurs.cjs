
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
    await api(cp+"enregistrer",{id:randomUUID(),revision:0,journal:"OD",date:when,libelle:"Opération de test",
      lignes:[{compte:"512000",debit:50},{compte:"706000",credit:50}]});
    await page.goto(url.slice(0,-1)+base+"#compta/parametres");
    const button=name=>page.getByRole("button",{name,exact:true});
    await button("Gérer les utilisateurs").click();
    const modal=page.getByRole("dialog",{name:"Gérer les utilisateurs du dossier"});
    await modal.getByLabel("Noms des utilisateurs, un par ligne").fill("Alice fictive\nComptable fictif");
    await modal.getByLabel("Valideur proposé par défaut",{exact:true}).selectOption("Alice fictive");
    await modal.getByRole("button",{name:"Enregistrer",exact:true}).click();
    await modal.waitFor({state:"hidden"});
    assert.deepEqual((await api("api/dossier/parametres")).utilisateurs,["Alice fictive","Comptable fictif"]);
    await page.goto(url.slice(0,-1)+base+"#compta/saisie-compta");
    await button("Opération de test").click();
    await button("Valider définitivement…").click();
    const val=page.getByRole("dialog",{name:"Valider définitivement l’écriture"});
    assert.equal(await val.getByRole("combobox",{name:"Nom du valideur"}).inputValue(),"Alice fictive");
    await val.getByRole("combobox",{name:"Nom du valideur"}).selectOption("Comptable fictif");
    await val.getByLabel("Référence de la pièce justificative",{exact:true}).fill("PJ-DEMO");
    await val.getByRole("checkbox").check();
    const [sent]=await Promise.all([page.waitForRequest(r=>r.url().endsWith(cp+"valider")),button("Valider l’écriture").click()]);
    assert.equal(sent.postDataJSON().auteur,"Comptable fictif");
    await val.waitFor({state:"hidden"});
    assert.equal((await api(cp+"espace")).ecritures.length,0);
    assert.deepEqual(errors,[]);
    console.log("Paramètres, nom prérempli, changement de valideur et validation vérifiés dans Chrome.");
  } finally {if(browser) await browser.close();server.kill();}
})().catch(err=>{console.error(err);process.exitCode=1;});
