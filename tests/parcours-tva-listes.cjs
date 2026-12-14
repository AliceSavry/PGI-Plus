const assert=require("node:assert/strict");
const { chromium }=require("playwright");
const { spawn }=require("node:child_process");
const { join }=require("node:path");
const { once }=require("node:events");
const { createInterface }=require("node:readline");
(async()=>{
 const server=spawn(process.env.PYTHON||"python3",["-c",`
from pathlib import Path
import tempfile
import solution_plus as app
with tempfile.TemporaryDirectory() as working:
 root=Path(working)
 with app.Server(("127.0.0.1",0),root) as server:
  server.ajouter("Atelier TVA fictif",enseignement=True)
  print(f"http://127.0.0.1:{server.server_port}/",flush=True)
  server.serve_forever()
   `],{cwd:join(__dirname,".."),stdio:["ignore","pipe","inherit"]});
 let browser;
 try {
  const [url]=await Promise.race([once(createInterface({input:server.stdout}),"line"),
   once(server,"exit").then(()=>{throw Error("Serveur de test arrêté.");})]);
  browser=await chromium.launch({executablePath:process.env.CHROME||undefined,headless:true,args:["--no-sandbox"]});
  const p=await browser.newPage({viewport:{width:1366,height:840},reducedMotion:"reduce"});
  p.setDefaultTimeout(7500);
  const errors=[];
  p.on("pageerror", e=>errors.push(String(e)));
  const [d]=await (await p.request.get(url+"api/dossiers")).json();
  const base=url+"d/"+d.id+"/";
  const btn=n=>p.getByRole("button",{name:n,exact:true});
  await p.goto(base+"#compta/plan-comptable");
  await p.locator("#intro").waitFor({state:"hidden"});
  await btn("Créer la comptabilité du dossier…").click();
  let dialog=p.getByRole("dialog",{name:"Créer la comptabilité du dossier"});
  await dialog.getByLabel("Modèle du plan").selectOption("standard");
  await btn("Créer le plan").click();
  await dialog.waitFor({state:"hidden"});
  const values=locator=>locator.locator("option").evaluateAll(xs=>xs.map(s=>s.value).filter(Boolean));
  await btn("706020").click();
  dialog=p.getByRole("dialog",{name:"Modifier le compte"});
  let select=dialog.getByLabel("Compte de TVA",{exact:true});
  assert.equal(await select.inputValue(),"4457120");
  assert((await values(select)).every(s=>s.startsWith("44571")));
  await btn("Enregistrer").click();
  await dialog.waitFor({state:"hidden"});

  await btn("Ajouter un compte").click();
  dialog=p.getByRole("dialog",{name:"Ajouter un compte"});
  const code=dialog.getByLabel("Numéro de compte",{exact:true});
  await code.fill("606321");
  await dialog.getByLabel("Intitulé",{exact:true}).fill("Compte TVA fictif");
  await dialog.getByLabel("Traitement TVA",{exact:true}).selectOption("taxe");
  await dialog.getByLabel("Taux de TVA",{exact:true}).selectOption("20.00");
  select=dialog.getByLabel("Compte de TVA",{exact:true});
  assert((await values(select)).includes("4456620"));
  assert((await values(select)).every(s=>s.startsWith("44566")));
  await select.selectOption("4456620");
  await code.fill("706321");
  assert.equal(await select.inputValue(),"");
  assert((await values(select)).every(s=>s.startsWith("44571")));
  await select.selectOption("4457120");
  await btn("Enregistrer").click();
  await dialog.waitFor({state:"hidden"});
  await p.goto(base+"#gestion/catalogue");
  await btn("Nouvel article").click();
  dialog=p.getByRole("dialog",{name:"Nouvel article"});
  await dialog.getByLabel("Code",{exact:true}).fill("TVA-COURS");
  await dialog.getByLabel("Désignation",{exact:true}).fill("Prestation pédagogique fictive");
  await dialog.getByLabel("Prix de vente HT (€)",{exact:true}).fill("100");
  const usage=dialog.locator('[name="usage"]');
  await usage.selectOption("both");
  for(const [libelle,suffix] of [["5,50 %","55"],["10 %","10"],["20 %","20"]]){
    await dialog.getByText("Imputations à "+libelle,{exact:true}).click();
    const vente=dialog.getByLabel("Compte TVA ventes "+libelle,{exact:true});
    const achats=dialog.getByLabel("Compte TVA achats "+libelle,{exact:true});
    assert((await values(vente)).every(s=>s.startsWith("44571")));
    assert((await values(achats)).every(s=>s.startsWith("44566")));
    assert(!(await values(achats)).includes("44567"));
    await vente.selectOption("44571"+suffix);
    await achats.selectOption("44566"+suffix);
    await dialog.getByLabel("Compte HT ventes "+libelle,{exact:true}).selectOption("7060"+suffix);
    await dialog.getByLabel("Compte HT achats "+libelle,{exact:true}).selectOption("6070"+suffix);
  }
  const ventes=dialog.getByLabel("Compte TVA ventes 20 %",{exact:true});
  const achats=dialog.getByLabel("Compte TVA achats 20 %",{exact:true});
  await usage.selectOption("sale");
  await achats.waitFor({state:"hidden"});
  await usage.selectOption("purchase");
  await ventes.waitFor({state:"hidden"});
  await usage.selectOption("both");
  assert.equal(await ventes.inputValue(),"4457120");
  assert.equal(await achats.inputValue(),"4456620");
  await btn("Enregistrer").click();
  await dialog.waitFor({state:"hidden"});
  const article=await (await p.request.get(base+"api/gestion/fiche-article?id=TVA-COURS")).json();
  assert.equal(article.vat_accounts_by_rate["2000"].sale.tva,"4457120");
  assert.equal(article.vat_accounts_by_rate["1000"].purchase.tva,"4456610");
  assert.equal(article.vat_accounts_by_rate["550"].purchase.base,"607055");
  const fixtures=await p.request.post(base+"api/gestion/tiers",{data:{id:"C-COURS",name:"Client de recette",kind:"customer",epure_inherited:[]}});
  assert(fixtures.ok());
  await p.goto(base+"#gestion/atelier");
  await btn("Nouvelle pièce").click();
  dialog=p.getByRole("dialog",{name:"Nouvelle pièce commerciale"});
  await dialog.getByLabel("Nature de la pièce",{exact:true}).selectOption("2");
  await dialog.getByLabel("Tiers",{exact:true}).selectOption("C-COURS");
  await dialog.getByLabel("Article ou prestation",{exact:true}).selectOption("TVA-COURS");
  const tauxFacture=dialog.getByLabel("Taux de TVA (%)",{exact:true});
  assert.equal(await tauxFacture.inputValue(),"20");
  await tauxFacture.fill("10");
  await dialog.getByText("Comptes HT / TVA : 706010 / 4457110 à 10 %.",{exact:true}).waitFor();
  await btn("Créer le brouillon").click();
  await p.waitForURL(/#gestion\/piece-/);
  const pieceId=decodeURIComponent(new URL(p.url()).hash.split("piece-")[1]);
  const piece=await (await p.request.get(base+"gestion/api/documents/"+encodeURIComponent(pieceId))).json();
  assert.equal(piece.data.lines[0].vat_profile_snapshot.tva,"4457110");
  assert.deepEqual(errors,[]);
  console.log("Chromium : filtre et conservation des comptes en Plan/Articles, passage achat/vente/les deux, enregistrement vérifié.");
 } finally {if(browser)await browser.close();server.kill();}
})().catch(err=>{console.error(err);process.exitCode=1;});
