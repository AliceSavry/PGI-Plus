const {spawn}=require("node:child_process"), {once}=require("node:events");
const {createInterface}=require("node:readline"),{join}=require("node:path");
const assert=require("node:assert/strict"),{chromium}=require(process.env.PW);
(async()=>{const proc=spawn(process.env.PYTHON,["-B",join(__dirname,"dossier_fictif_imap.py")],{stdio:["ignore","pipe","inherit"]});let b;
try{
 const [root]=await Promise.race([once(createInterface({input:proc.stdout}),"line"),once(proc,"exit").then(()=>{throw Error("Serveur de test arrêté.");})]);
 b=await chromium.launch({executablePath:process.env.CHROME});const p=await b.newPage({viewport:{width:1440,height:940}});
 const d=(await (await p.request.get(root+"api/dossiers")).json())[0];
 const base=root+"d/"+d.id+"/";
 const headers={Origin:root.replace(/\/$/,"")};
 const doc=await p.request.post(base+"api/gedon/deposer",{headers,data:{nom:"Contrat fictif.txt",nature:"autre",content:Buffer.from("Un contrat fictif").toString("base64"),classement:{titre:"Contrat fictif",categorie:"Contrat"}}});
 assert.ok(doc.ok(),await doc.text());
 await p.goto(base+"#gedon/");await p.locator("#intro").waitFor({state:"hidden"});
 const bento=p.locator("[data-widget-grid]");
 await bento.getByRole("heading",{name:"Vue stratégique",exact:true}).waitFor();
 for(const titre of ["Indicateurs essentiels","Données récentes","Panneau contextuel","Mes priorités","Accès rapides"])
   await bento.getByRole("heading",{name:titre,exact:true}).waitFor();
 const color=await bento.getByRole("heading",{name:"Vue stratégique",exact:true}).evaluate(el=>getComputedStyle(el).color);
 assert.equal(color,"rgb(255, 255, 255)");
 assert.match(await bento.locator('[data-widget-id="strategie"]').innerText(),/1\s+Documents conservés/);
 await bento.getByRole("link",{name:/^Contrat fictif/}).waitFor();
 if(process.env.SHOT){
   await p.waitForTimeout(1200);
   const intro=p.getByRole("button",{name:"Passer l’introduction",exact:true});
   if(await intro.isVisible())await intro.click();
   await p.locator("#intro").waitFor({state:"hidden"});
   await p.screenshot({path:process.env.SHOT});
 }
 await p.getByRole("button",{name:"Personnaliser",exact:true}).click();
 await p.getByRole("button",{name:"Déplacer Données récentes avant",exact:true}).click();
 assert.equal(await bento.locator("[data-widget-id]").nth(1).getAttribute("data-widget-id"),"recent");
 await p.getByRole("button",{name:"Terminer",exact:true}).click();
 await p.reload();
 assert.equal(await bento.locator("[data-widget-id]").nth(1).getAttribute("data-widget-id"),"recent");
 await p.getByRole("link",{name:"Bibliothèque",exact:true}).click();
 await p.waitForURL(/gedon\/bibliotheque/);
 await p.getByRole("table").getByText("Contrat fictif",{exact:true}).waitFor();
 await p.getByRole("link",{name:"Boîte de réception",exact:true}).click();
 await p.getByText("Aucun document à traiter.",{exact:true}).waitFor();
 console.log("OK : grille Épure, titre blanc, vraies données, personnalisation conservée, accès distincts bibliothèque et réception.");
}finally{if(b)await b.close();proc.kill();}
})().catch(err=>{console.error(err);process.exitCode=1;});

