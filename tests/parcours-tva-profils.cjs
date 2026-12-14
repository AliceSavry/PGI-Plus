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
  async function compte(code,rate) {
    await btn("Ajouter un compte").click();
    const modal=p.getByRole("dialog",{name:"Ajouter un compte"});
    await modal.getByLabel("Numéro de compte").fill(code);
    await modal.getByLabel("Intitulé",{exact:true}).fill(code+" · Achat fictif");
    await modal.getByLabel("Traitement TVA",{exact:true}).selectOption("taxe");
    await modal.getByLabel("Taux de TVA",{exact:true}).selectOption(rate);
    await btn("Enregistrer").click();
    await modal.waitFor({state:"hidden"});
  }
  await compte("606999","20.00");await compte("606998","10.00");
  await p.goto(base+"#compta/saisie-compta");
  await btn("Nouvelle écriture").click();
  dialog=p.getByRole("dialog",{name:"Nouvelle écriture"});
  await dialog.getByLabel("Journal",{exact:true}).selectOption("AC");
  await dialog.getByLabel("Libellé",{exact:true}).fill("Facture fictive 2 taux");
  await dialog.getByLabel("Référence",{exact:true}).fill("FACT-DEMO");
  const ligne=(n,code,debit=0)=>{
    const row=dialog.locator("#compta-saisie > .compta-line").nth(n);
    return row.getByLabel("Compte",{exact:true}).fill(code)
      .then(()=>debit&&row.getByLabel("Débit (€)",{exact:true}).fill(String(debit)));
  };
  await ligne(0,"606999",100);
  await ligne(1,"606998",50);
  await btn("Ajouter une ligne").click();
  await ligne(2,"401000");
  await btn("Proposer la TVA et le TTC").click();
  await dialog.getByText("Total TTC de la pièce :",{exact:false}).waitFor();
  await dialog.getByText(/175,00/).waitFor();
  await dialog.getByLabel(/Je confirme le régime/).check();
  await btn("Enregistrer au brouillard").click();
  await dialog.waitFor({state:"hidden"});
  const data=await (await p.request.get(base+"api/compta/travail/espace")).json();
  const draft=data.ecritures.find(e=>e.reference==="FACT-DEMO");
  assert.deepEqual(draft.lignes.filter(l=>l.tva).map(l=>[l.compte,l.taux,l.debit]),[["445660",1000,500],["445660",2000,2000]]);
  assert.equal(draft.lignes.find(l=>l.compte==="401000").credit,17500);
  await btn("Nouvelle écriture").click();
  dialog=p.getByRole("dialog",{name:"Nouvelle écriture"});
  await ligne(0,"607998");
  await btn("Créer le compte 607998").click();
  const quick=dialog.getByRole("region",{name:"Créer un compte dans le plan"});
  await quick.getByLabel("Intitulé du nouveau compte").fill("Compte rapide fictif");
  await quick.getByRole("button",{name:"Créer le compte",exact:true}).click();
  await quick.getByText("Compte de classe 6 ou 7",{exact:false}).waitFor();
  await quick.getByLabel("Traitement TVA",{exact:true}).selectOption("sans-tva");
  await quick.getByRole("button",{name:"Créer le compte",exact:true}).click();
  await quick.waitFor({state:"hidden"});
  await dialog.getByRole("button",{name:"Fermer",exact:true}).click();
  if(await p.getByRole("button",{name:"Abandonner",exact:true}).isVisible())
    await p.getByRole("button",{name:"Abandonner",exact:true}).click();
  const plan=await (await p.request.get(base+"api/compta/travail/reperes-comptes")).json();
  assert.equal(plan.comptes.find(c=>c.compte==="607998").profil_tva.mode,"sans-tva");
  assert.deepEqual(errors,[]);
  console.log("Chromium : profils ajoutés depuis le plan ; TVA à 20 % et 10 % proposée puis enregistrée au brouillard.");
 } finally {if(browser)await browser.close();server.kill();}
})().catch(err=>{console.error(err);process.exitCode=1;});
