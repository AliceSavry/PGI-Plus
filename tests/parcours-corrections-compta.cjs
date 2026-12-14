const assert=require("node:assert/strict");
const {spawn}=require("node:child_process"), {once}=require("node:events");
const {createInterface}=require("node:readline");
const {chromium}=require(process.env.PW||"playwright");
(async()=>{
  const server=spawn(process.env.PYTHON||"python3",[require("node:path").join(__dirname,"dossier_fictif.py")],
    {stdio:["ignore","pipe","inherit"],env:{...process.env,TEST_COMPTA_CORRECTIONS:"1"}});
  let browser;
  try {
    const [url]=await Promise.race([once(createInterface({input:server.stdout}),"line"),
      once(server,"exit").then(()=>{throw Error("Serveur de test arrêté.");})]);
    browser=await chromium.launch({executablePath:process.env.CHROME||undefined,headless:true});
    const page=await browser.newPage({viewport:{width:1250,height:850},reducedMotion:"reduce"});
    page.setDefaultTimeout(7500);
    const errors=[];
    page.on("pageerror", e=>errors.push(String(e)));
    const btn=name=>page.getByRole("button",{name,exact:true});
    const dialog=page.getByRole("dialog",{name:"Confirmer dans Gestion Plus"});
    await page.goto(url);
    const base=await page.evaluate(async()=>"/d/"+((await (await fetch("/api/dossiers")).json())[0].id)+"/");
    const api=(endpoint,payload)=>page.evaluate(async ({base,endpoint,payload})=>{
      const opts=payload?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)}:{};
      const response=await fetch(base+endpoint,opts);
      const data=await response.json();
      if(!response.ok) throw Error(JSON.stringify(data));
      return data;
    },{base,endpoint,payload});
    const cp="api/compta/travail/";
    const {dossier}=await api(cp+"initialiser-plan",{revision:0,modele:"simplifie"});
    await api(cp+"enregistrer-compte",{revision:1,dossier,compte:"706123",libelle:"Prestations fictives",tva_mode:"sans-tva",actif:true});
    await page.goto(url.slice(0,-1)+base+"#compta/saisie-compta");
    await btn("Reprendre des propositions").click();
    await page.getByLabel(/FA-FICTIVE/).check();
    await btn("Reprendre au brouillard").click();
    await btn("FA-FICTIVE").click();
    await btn("Modifier l’écriture…").click();
    await page.locator("#formulaire select").filter({has:page.locator('option[value="706000"]:checked')}).selectOption("706123");
    await page.getByLabel("Libellé de l’écriture",{exact:true}).fill("Formation corrigée");
    await btn("Enregistrer au brouillard").click();
    await btn("Proposer à Gestion Plus…").click();
    await btn("Voir les fiches concernées").click();
    await dialog.getByText("Article SV · Forfait",{exact:true}).waitFor();
    assert.equal((await api("api/gestion/fiche-article?id=SV")).account_service,"706000");
    await dialog.getByRole("button",{name:"Fermer",exact:true}).click();
    await btn("Proposer à Gestion Plus…").click();
    await btn("Voir les fiches concernées").click();
    await dialog.getByRole("checkbox").check();
    await dialog.getByRole("button",{name:"Mettre à jour Gestion Plus",exact:true}).click();
    await dialog.waitFor({state:"hidden"});
    assert.equal((await api("api/gestion/fiche-article?id=SV")).account_service,"706123");
    await btn("Valider définitivement…").click();
    await page.getByLabel("Nom du valideur",{exact:true}).fill("Test navigateur");
    await page.getByLabel("Je confirme la validation définitive").check();
    await btn("Valider l’écriture").click();
    await page.getByText("Aucune écriture au brouillard.",{exact:true}).waitFor();
    const ledger=await api(cp+"grand-livre");
    assert.ok(ledger.rows.some(r=>r.compte==="706123"&&r.reference==="FA-FICTIVE"&&r.credit===10000));
    assert.deepEqual(errors,[]);
    console.log("Correction, proposition, confirmation et validation testées dans Chrome.");
  } finally {if(browser) await browser.close();server.kill();}
})().catch(err=>{console.error(err);process.exitCode=1;});
