const {spawn}=require("node:child_process"), {once}=require("node:events");
const {createInterface}=require("node:readline"),{join}=require("node:path");
const assert=require("node:assert/strict"),{chromium}=require(process.env.PW);
(async()=>{const proc=spawn(process.env.PYTHON,["-B",join(__dirname,"dossier_fictif_factures_mail.py")],{stdio:["ignore","pipe","inherit"]});let b;
try{
 const [root]=await Promise.race([once(createInterface({input:proc.stdout}),"line"),once(proc,"exit").then(()=>{throw Error("Serveur de test arrêté.");})]);
 b=await chromium.launch({executablePath:process.env.CHROME});const p=await b.newPage();
 const d=(await (await p.request.get(root+"api/dossiers")).json())[0];
 const base=root+"d/"+d.id+"/";
 const api=async(path,data)=>{const u=base+"api/"+path;
   const opts={data,headers:{Origin:root.replace(/\/$/,"")}};
   const r=data?await p.request.post(u,opts):await p.request.get(u);assert.ok(r.ok(),await r.text());return r.json();};
 const count=await api("gedon/mail-relever",{});assert.equal(count.messages,3); assert.equal(count.deposes,2);
 assert.deepEqual(await api("gedon/pieces"),[]);
 const inbox=await api("gedon/mail-arrivees");
 const scan=inbox.pieces.find(x=>x.mime==="image/png");
 await api("gedon/mail-preparer",{id:scan.id,revision:scan.revision_classement,classement:{titre:"Facture fictive",categorie:"Facture fournisseur"}});
 const ocr=await api("gedon/mail-analyser",{id:scan.id});assert.ok(ocr.piece.id===scan.id);
 assert.deepEqual(await api("gedon/pieces"),[]); // OCR ne publie pas l’original.
 assert.equal((await api("compta/travail/espace")).ecritures.length,0);
 console.log("OK : pagination Microsoft, déduplication et OCR déclenché sans publication ni écriture.");
}finally{if(b)await b.close();proc.kill();}
})().catch(err=>{console.error(err);process.exitCode=1;});

