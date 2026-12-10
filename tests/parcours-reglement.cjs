
const assert=require("node:assert/strict");
const {spawn}=require("node:child_process");
const {once}=require("node:events");
const {createInterface}=require("node:readline");
const {join}=require("node:path");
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
      const response=await fetch(base+endpoint,opts);
      const data=await response.json();
      if(!response.ok||data.ok===false) throw Error(JSON.stringify(data));
      return data;
    },{base,endpoint,payload});
    const cr="api/compta/travail/";
    const {dossier}=await api(cr+"initialiser-plan",{revision:0,modele:"simplifie"});
    await api(cr+"enregistrer-compte",{revision:1,dossier,compte:"512222",libelle:"Banque de test",actif:true});
    const when=(await api(cr+"espace")).debut;
    const created=await api("gestion/api/documents",{type:2,partner_id:"C1",date:when,lines:[{item_id:"SV",caption:"Prestation fictive",qty:1,pu_ht:100,vat_rate:0}]});
    await api("gestion/api/documents/"+created.data.document.id+"/validate",{});
    const due=(await api("gestion/api/commitments?status=all&kind=customer")).data.commitments[0].id;
    await api("api/gestion/reglement",{commitment_ids:[due],mode:"Virement",amount:100,date:when});
    const sid=(await api("api/gestion/reglements")).reglements[0].id;
    await page.goto(url.slice(0,-1)+base+"#compta/ecritures");
    const button=name=>page.getByRole("button",{name,exact:true});
    await button(sid).click();
    await page.getByText(/Sélectionnez le compte bancaire de ce virement/).waitFor();
    await page.getByRole("link",{name:"Ouvrir le règlement dans Gestion",exact:true}).click();
    await button("Corriger le règlement…").click();
    assert.equal(await page.getByLabel("Mode de règlement",{exact:true}).inputValue(),"Virement");
    await page.getByLabel("Compte bancaire",{exact:true}).selectOption("512222");
    await button("Enregistrer la correction").click();
    await page.getByRole("dialog",{name:"Corriger le règlement"}).waitFor({state:"hidden"});
    assert.equal((await api("api/gestion/fiche-reglement?id="+sid)).reglement.treasury_account,"512222");
    await page.getByRole("link",{name:"Voir les écritures proposées",exact:true}).click();
    await button(sid).click();
    await page.getByText("512222",{exact:false}).first().waitFor();
    assert.deepEqual(errors,[]);
    console.log("Compta → correction Gestion → retour à la proposition bancaire vérifiés dans Chrome.");
  } finally {if(browser) await browser.close();server.kill();}
})().catch(err=>{console.error(err);process.exitCode=1;});
