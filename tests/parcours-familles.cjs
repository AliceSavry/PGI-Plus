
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
      const response=await fetch(base+"api/gestion/"+endpoint,opts);
      const data=await response.json();
      if(!response.ok) throw Error(JSON.stringify(data));
      return data;
    },{base,endpoint,payload});
    await api("famille",{id:"PARENT",name:"Groupe de test",kind:"article",parametres:{account_sale:"707101",manage_stock:"0"}});
    await api("article",{id:"ARTICLE-1",caption:"Fiche ancienne",type:0,account_sale:"707555",
      family_choice:"PARENT",manage_stock:true,sale_price_ht:100,epure_inherited:[]});
    await page.goto(url.slice(0,-1)+base+"#gestion/familles");
    const button=name=>page.getByRole("button",{name,exact:true});
    const confirmation=page.getByRole("dialog",{name:"Confirmer la mise à jour des fiches"});
    async function apercu(){
      await button("Appliquer aux fiches…").click();
      await page.getByLabel("Groupe de test (PARENT)",{exact:true}).check();
      await button("Voir les changements").click();
      await confirmation.getByText(/Fiche ancienne · ARTICLE-1/).click();
      await confirmation.getByRole("cell",{name:"707101",exact:true}).waitFor();
    }
    await apercu();
    assert.equal((await api("fiche-article?id=ARTICLE-1")).account_sale,"707555");
    await confirmation.getByRole("button",{name:"Fermer",exact:true}).click();
    await apercu();
    await confirmation.getByRole("checkbox").check();
    await confirmation.getByRole("button",{name:"Mettre à jour",exact:true}).click();
    await confirmation.waitFor({state:"hidden"});
    assert.equal((await api("fiche-article?id=ARTICLE-1")).account_sale,"707101");
    await api("famille",{id:"PARENT",family_id:"PARENT",name:"Groupe de test",kind:"article",parametres:{account_sale:"707102"}});
    assert.equal((await api("fiche-article?id=ARTICLE-1")).account_sale,"707102");
    await page.setViewportSize({width:390,height:844});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),390);
    assert.deepEqual(errors,[]);
    console.log("Familles : aperçu, annulation, confirmation et futurs changements vérifiés dans Chrome.");
  } finally {if(browser) await browser.close();server.kill();}
})().catch(err=>{console.error(err);process.exitCode=1;});
