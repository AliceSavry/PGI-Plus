const {spawn}=require("node:child_process"), {once}=require("node:events");
const {createInterface}=require("node:readline"),{join}=require("node:path"),{randomUUID}=require("node:crypto");
const assert=require("node:assert/strict"),{chromium}=require(process.env.PW);
(async()=>{const proc=spawn(process.env.PYTHON,["-B",join(__dirname,"dossier_fictif_a_nouveaux.py")],{stdio:["ignore","pipe","inherit"]});let b;
try{
 const [root]=await Promise.race([once(createInterface({input:proc.stdout}),"line"),once(proc,"exit").then(()=>{throw Error("Serveur de test arrêté.");})]);
 b=await chromium.launch({executablePath:process.env.CHROME});const p=await b.newPage({viewport:{width:1250,height:950}});
 const ds=await (await p.request.get(root+"api/dossiers")).json();
 const base=d=>root+"d/"+d.id+"/"; const cl=base(ds.find(d=>d.nom==="Cloture fictive")), auto=base(ds.find(d=>d.nom==="Reprise fictive"));
 const api=async(base,path,data)=>{const u=base+"api/compta/travail/"+path;
   const r=data?await p.request.post(u,{data}):await p.request.get(u);return r;};
 const j=async(...v)=>{const r=await api(...v);assert.ok(r.ok(),await r.text());return r.json();};
 await p.goto(cl+"#compta/a-nouveaux");await p.locator("#intro").waitFor({state:"hidden"});
 const state=await j(cl,"a-nouveaux");assert.ok(state.saisissable);
 await p.getByRole("button",{name:"Saisir la balance d’ouverture",exact:true}).click();
 const form=p.getByRole("dialog",{name:"Saisir la balance d’ouverture",exact:true});
 await form.waitFor();assert.equal(await form.locator('input[name=date]').inputValue(),state.exo.debut);
 assert.equal(await form.locator('input[name=date]').getAttribute("readonly"),"");
 await form.locator("input[name=compte]").nth(0).fill("218300");
 await form.locator("input[name=debit]").nth(0).fill("120");
 await form.locator("input[name=compte]").nth(1).fill("101000");
 await form.locator("input[name=credit]").nth(1).fill("120");
 await form.getByRole("button",{name:"Enregistrer au brouillard",exact:true}).click();
 await p.getByText("Saisie manuelle en attente au brouillard",{exact:true}).waitFor();
 let r=await j(cl,"a-nouveaux");
 assert.equal(r.brouillon.lignes.length,2);assert.ok(!r.brouillon.immobilisations);
 const d=await j(cl,"espace");
 let next={...r.brouillon,id:randomUUID().replaceAll("-",""),revision:d.revision,
   lignes:[{compte:"218300",debit:"120"},{compte:"101000",credit:"120"}]};
 assert.equal((await api(cl,"enregistrer",next)).status(),400);
 await p.getByRole("button",{name:"Ajouter un document de clôture",exact:true}).click();
 const doc=p.getByRole("dialog",{name:"Ajouter un document de clôture",exact:true});
 await doc.getByLabel("Document",{exact:true}).setInputFiles({name:"Cloture fictive.txt",mimeType:"text/plain",buffer:Buffer.from("Cloture fictive")});
 await doc.getByRole("button",{name:"Classer dans GED&ON",exact:true}).click();
 await p.getByRole("link",{name:"Cloture fictive.txt",exact:true}).waitFor();
 r=await j(cl,"a-nouveaux");assert.equal(r.documents.length,1);assert.equal(r.sources.length,0);
 const draft=(await j(cl,"espace")).ecritures[0], e=await j(cl,"espace");
 await j(cl,"valider",{id:draft.id,revision:e.revision,revision_livre:e.revision_livre,confirm:true,auteur:"Recette",reference:"AN-TEST",date_piece:draft.date});
 r=await j(cl,"a-nouveaux");assert.ok(!r.saisissable&&r.sources.length===1&&r.balance.length===2);
 await p.goto(auto+"#compta/a-nouveaux");await p.locator("#intro").waitFor({state:"hidden"});
 await p.getByText("Reprise automatique de clôture · écriture(s) validée(s)",{exact:true}).waitFor();
 r=await j(auto,"a-nouveaux");assert.ok(!r.saisissable&&r.automatique&&r.balance.length===2);
 assert.equal(await p.getByRole("button",{name:"Saisir la balance d’ouverture",exact:true}).count(),0);
 console.log("OK : saisie AN, immobilisation non relancée, doublon bloqué, document de clôture et reprise automatique consultable.");
}finally{if(b)await b.close();proc.kill();}
})().catch(err=>{console.error(err);process.exitCode=1;});

