const {spawn}=require("node:child_process"), {once}=require("node:events");
const {createInterface}=require("node:readline"),{join}=require("node:path");
const assert=require("node:assert/strict"),{chromium}=require(process.env.PW);
function pdf(){
 const stream="BT /F1 14 Tf 50 350 Td (Piece fictive GEDON) Tj ET";
 let out="%PDF-1.4\n", entries=[0];
 const objects=["<< /Type /Catalog /Pages 2 0 R >>","<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
  "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 400] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
  "<< /Length "+stream.length+" >>\nstream\n"+stream+"\nendstream","<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"];
 for(let i=0;i<objects.length;i++){entries.push(out.length);out+=(i+1)+" 0 obj\n"+objects[i]+"\nendobj\n";}
 let xref=out.length;out+="xref\n0 6\n0000000000 65535 f \n"+entries.slice(1).map(n=>String(n).padStart(10,"0")+" 00000 n \n").join("")+
 "trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n"+xref+"\n%%EOF\n";
 return Buffer.from(out).toString("base64");
}
(async()=>{const proc=spawn(process.env.PYTHON,["-B",join(__dirname,"dossier_fictif_factures_mail.py")],{stdio:["ignore","pipe","inherit"]});let b;
try{
 const [root]=await Promise.race([once(createInterface({input:proc.stdout}),"line"),once(proc,"exit").then(()=>{throw Error("Serveur de test arrêté.");})]);
 b=await chromium.launch({executablePath:process.env.CHROME});const p=await b.newPage({viewport:{width:1250,height:950}});
 const d=(await (await p.request.get(root+"api/dossiers")).json())[0];
 const base=root+"d/"+d.id+"/";
 const api=async(path,data)=>{const r=data?await p.request.post(base+"api/"+path,{data}):await p.request.get(base+"api/"+path);assert.ok(r.ok(),await r.text());return r.json();};
 const sample=(await api("gedon/deposer",{nom:"Recette aperçu.pdf",content:pdf(),nature:"autre"})).piece;
 await p.goto(base+"#gedon/document-"+sample.id);await p.locator("#intro").waitFor({state:"hidden"});
 await p.getByRole("button",{name:"Modifier le classement…",exact:true}).click();
 let dlog=p.getByRole("dialog",{name:"Modifier le classement",exact:true});
 const vis=dlog.locator("cp-piece-apercu canvas");
 await vis.waitFor();
 const anchor=await dlog.getByLabel("Titre",{exact:true}).boundingBox();
 const view=await dlog.locator("cp-piece-apercu").boundingBox();assert.ok(view.x>anchor.x);
 await dlog.getByRole("button",{name:"Agrandir l’aperçu",exact:true}).click();
 let float=p.getByRole("dialog",{name:"Aperçu agrandi du justificatif",exact:true});
 await float.locator("canvas").waitFor();
 await float.getByRole("button",{name:"Fermer l’aperçu agrandi",exact:true}).click();
 await dlog.getByRole("button",{name:"Fermer",exact:true}).click();
 await p.getByRole("link",{name:"Préparer une écriture",exact:true}).click();
 dlog=p.getByRole("dialog",{name:"Nouvelle écriture avec justificatif",exact:true});
 await dlog.locator("cp-piece-apercu canvas").waitFor();
 await dlog.getByRole("button",{name:"Fermer",exact:true}).click();
 await p.goto(base+"#gedon/factures-mail");
 await p.getByRole("button",{name:"Relever la boîte",exact:true}).click();
 await p.getByRole("button",{name:"Classer le document",exact:true}).first().waitFor();
 await p.getByRole("listitem").filter({hasText:"Note-cor-tech"}).getByRole("button",{name:"Classer le document",exact:true}).click();
 await p.getByRole("dialog",{name:"Classer le document reçu",exact:true}).getByText("Note fictive Cor-Tech",{exact:true}).waitFor();
 assert.equal((await api("compta/travail/espace")).ecritures.length,0);
 console.log("OK : PDF rendu à côté du formulaire, aperçu agrandi, PDF pendant la saisie et texte pendant le classement mail."); 
}finally{if(b)await b.close();proc.kill();}
})().catch(err=>{console.error(err);process.exitCode=1;});

