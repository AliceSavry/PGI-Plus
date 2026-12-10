const assert=require("node:assert/strict");
const {spawn}=require("node:child_process");
const {once}=require("node:events");
const {createInterface}=require("node:readline");
const {createHash}=require("node:crypto");
const {join}=require("node:path");
const {readFileSync}=require("node:fs");
const {chromium}=require(process.env.PW||"playwright");

// Fixture PDF texte minimale, suffisamment complète pour être aperçue et indexée.
function pdf(lines) {
  const stream=lines.map((l,i)=>"BT /F1 14 Tf 50 "+(780-i*20)+" Td ("+l+") Tj ET").join("\n")+"\n";
  const objects=[
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
    "<< /Length "+stream.length+" >>\nstream\n"+stream+"endstream",
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
  ];
  let output="%PDF-1.4\n";
  const offsets=objects.map((obj,i)=>{
    const start=output.length;
    output+=(i+1)+" 0 obj\n"+obj+"\nendobj\n";
    return start;
  });
  const xref=output.length;
  output+="xref\n0 "+(objects.length+1)+"\n0000000000 65535 f \n"+offsets.map(n=>String(n).padStart(10,"0")+" 00000 n \n").join("");
  output+="trailer\n<< /Size "+(objects.length+1)+" /Root 1 0 R >>\nstartxref\n"+xref+"\n%%EOF\n";
  return Buffer.from(output);
}
(async()=>{
  const server=spawn(process.env.PYTHON||"python3",[join(__dirname,"dossier_fictif.py")],{stdio:["ignore","pipe","inherit"]});
  let browser;
  try {
    console.log("Démarrage du serveur temporaire");
    const [url]=await Promise.race([once(createInterface({input:server.stdout}),"line"),
      once(server,"exit").then(()=>{throw Error("Serveur de test arrêté.");})]);
    console.log("Démarrage de Chrome isolé");
    browser=await chromium.launch({executablePath:process.env.CHROME||undefined,headless:true});
    console.log("Ouverture de la page de test");
    const page=await browser.newPage({viewport:{width:1360,height:990},reducedMotion:"reduce"});
    page.setDefaultTimeout(20000);
    const errors=[];
    page.on("pageerror", e=>errors.push(String(e)));
    const btn=name=>page.getByRole("button",{name,exact:true});
    await page.goto(url);
    const key=(await (await page.request.get(url+"api/dossiers")).json())[0].id;
    const base=url+"d/"+key+"/";
    const second=(await (await page.request.post(url+"api/dossiers",{data:{nom:"Autre dossier fictif"}})).json()).id;
    const api=async(name,data)=>{
      const response=await (data?page.request.post(base+name,{data}):page.request.get(base+name));
      assert(response.ok(), await response.text());
      return response.json();
    };
    const cp="api/compta/travail/";
    await api(cp+"initialiser-plan",{revision:0,modele:"simplifie"});
    await api(cp+"enregistrer-auxiliaire",{revision:1,dossier:"epure-"+key,type:"fournisseur",compte:"FICTIF1",libelle:"Bureau fictif",general:"401000",actif:true});
    const state=await api(cp+"espace");
    const expense=state.comptes.find(([num])=>num==="606000")?.[0]||state.comptes.find(([num])=>num.startsWith("606"))[0];
    const date=state.debut.split("-").reverse().join("/");
    const lines=["BUREAU FICTIF","Facture N ABC-2026-001","Date facture "+date,"Total HT 100,00","Total TVA 20,00","Total TTC 120,00"];
    const raw=pdf(lines);
    const decl=pdf(["DECLARATION FICTIVE","Pas une facture"]);
    const sha=createHash("sha256").update(raw).digest("hex");
    await page.goto(base+"#compta/saisie-compta");
    await btn("Intégrer une pièce").click();
    let modal=page.getByRole("dialog",{name:"Intégrer une pièce"});
    await modal.locator('input[type="file"]').setInputFiles({name:"facture-fictive.pdf",mimeType:"application/pdf",buffer:raw});
    await modal.getByRole("button",{name:"Intégrer et analyser",exact:true}).click();
    modal=page.getByRole("dialog",{name:"Vérifier la facture lue"});
    await modal.waitFor();
    assert.equal((await api(cp+"espace")).ecritures.length,0);
    assert.equal((await api("api/journaux")).flatMap(b=>b.ecritures).length,0);
    assert.equal((await api("api/gedon/pieces"))[0].id,sha);
    const response=await page.request.get(base+"api/gedon/original?id="+sha);
    assert.equal(response.status(),200);
    assert.deepEqual(await response.body(),raw);
    assert.equal((await page.request.get(url+"d/"+second+"/api/gedon/original?id="+sha)).status(),404);
    assert.equal(await modal.locator('input[name="reference"]').inputValue(),"ABC-2026-001");
    assert.equal(await modal.locator('input[name="debit"]').first().inputValue(),"100");
    assert.equal(await modal.locator('input[name="debit"]').nth(1).inputValue(),"20");
    assert.equal(await modal.locator('input[name="credit"]').last().inputValue(),"120");
    const refs=await api(cp+"reperes-comptes");
    const vendor=refs.auxiliaires.find(v=>v.compte==="FICTIF1").id;
    await modal.locator('input[name="compte"]').first().fill(expense);
    await modal.locator('input[name="compte"]').nth(1).fill("445660");
    await modal.locator('input[name="compte"]').last().fill("401000");
    await modal.locator('select[name="tiers"]').last().selectOption(vendor);
    await modal.getByLabel("Nature de l’achat à mémoriser",{exact:true}).fill("Marqueurs tableau blanc");
    await modal.getByLabel("Mémoriser cette nature et le compte choisi après validation définitive",{exact:true}).check();
    await modal.getByRole("button",{name:"Enregistrer au brouillard",exact:true}).click();
    await modal.waitFor({state:"hidden"});
    const draft=(await api(cp+"espace")).ecritures[0];
    assert.deepEqual(draft.gedon_pieces,[sha]);
    assert.equal((await api("api/journaux")).flatMap(b=>b.ecritures).length,0);
    await btn("Intégrer une pièce").click();
    modal=page.getByRole("dialog",{name:"Intégrer une pièce"});
    await modal.locator('input[type="file"]').setInputFiles({name:"nom-different.pdf",mimeType:"application/pdf",buffer:raw});
    await modal.getByRole("button",{name:"Intégrer et analyser",exact:true}).click();
    await modal.waitFor({state:"hidden"});
    await page.getByRole("link",{name:"Ouvrir facture-fictive.pdf",exact:true}).waitFor();
    assert.equal((await api("api/gedon/pieces")).length,1);
    assert.equal((await api(cp+"espace")).ecritures.length,1);
    await btn("Joindre un justificatif…").click();
    modal=page.getByRole("dialog",{name:"Joindre un justificatif à l’écriture"});
    await modal.locator('input[type="file"]').setInputFiles({name:"declaration-fictive.pdf",mimeType:"application/pdf",buffer:decl});
    await modal.locator('select[name="nature"]').selectOption("declaration");
    await modal.getByRole("button",{name:"Déposer ou joindre",exact:true}).click();
    await modal.waitFor({state:"hidden"});
    assert.equal((await api(cp+"espace")).ecritures[0].gedon_pieces.length,2);
    const inventory=await api("api/gedon/pieces");
    const declaration=inventory.find(p=>p.nature==="declaration");
    assert.equal((await api("api/gedon/analyser",{id:declaration.id})).mode,"pièce seule");
    await btn("Valider définitivement…").click();
    modal=page.getByRole("dialog",{name:"Valider définitivement l’écriture"});
    await modal.getByRole("checkbox").check();
    const author=modal.locator('input[name="auteur"]');
    if(await author.count()) await author.fill("Valideur fictif");
    await modal.getByRole("button",{name:"Valider l’écriture",exact:true}).click();
    await modal.waitFor({state:"hidden"});
    assert.equal((await api(cp+"espace")).ecritures.length,0);
    const final=(await api("api/journaux")).flatMap(b=>b.ecritures)[0];
    assert.deepEqual(final.gedon_pieces,[sha,declaration.id]);
    assert.equal(final.statut,"validee");
    await page.goto(base+"#compta/journaux");
    await btn("ABC-2026-001").click();
    await page.getByRole("link",{name:"Ouvrir declaration-fictive.pdf",exact:true}).waitFor();
    await page.goto(base+"#gedon");
    await page.getByRole("heading",{name:"Coffre des justificatifs (bac à sable)",exact:true}).waitFor();
    await page.getByRole("link",{name:"facture-fictive.pdf",exact:true}).waitFor();
    await page.getByRole("button",{name:"Rangement…",exact:true}).click();
    modal=page.getByRole("dialog",{name:"Rangement du coffre GED&ON"});
    assert.equal(await modal.locator('select[name="mode"]').inputValue(),"solution");
    await modal.getByRole("button",{name:"Enregistrer le rangement",exact:true}).click();
    await modal.waitFor({state:"hidden"});
    const moved=await api("api/gedon/liaison?id="+sha);
    assert.equal(moved.validee[1],final.id);
    // Différente numérisation, mêmes faits : alerte informative, pas de fusion.
    const distinct=await api("api/gedon/deposer",{nom:"autre-numérisation.pdf",nature:"facture",content:pdf([...lines,"Fichier different"]).toString("base64")});
    const warning=await api("api/gedon/analyser",{id:distinct.piece.id});
    assert(warning.warnings.some(w=>w.includes("Doublon possible")),JSON.stringify(warning));
    assert.equal((await api("api/gedon/pieces")).length,3);
    await page.goto(base+"#compta/saisie-compta");
    await btn("Intégrer une pièce").click();
    modal=page.getByRole("dialog",{name:"Intégrer une pièce"});
    const sample=pdf(["BUREAU FICTIF","Facture N ABC-2026-002","Date facture "+date,"Designation Quantite Prix Total",
      "Marqueurs tableau blanc 2 50,00 100,00","Total HT 100,00","Total TVA 20,00","Total TTC 120,00"]);
    await modal.locator('input[type="file"]').setInputFiles({name:"facture-autres-marqueurs.pdf",mimeType:"application/pdf",buffer:sample});
    await modal.getByRole("button",{name:"Intégrer et analyser",exact:true}).click();
    modal=page.getByRole("dialog",{name:"Vérifier la facture lue"});
    const use=modal.getByRole("button",{name:"Utiliser "+expense,exact:true});
    await use.waitFor();
    assert.equal(await modal.locator('input[name="compte"]').first().inputValue(),"");
    assert.match(await modal.locator("[data-memoire-resultat]").innerText(),/ABC-2026-001/);
    await use.click();
    assert.equal(await modal.locator('input[name="compte"]').first().inputValue(),expense);
    assert.equal(await modal.locator('input[name="credit"]').last().inputValue(),"120");
    assert.equal((await api(cp+"espace")).ecritures.length,0);
    page.once("dialog", async alert=>alert.accept());
    await page.keyboard.press("Escape");
    await modal.waitFor({state:"hidden"});
    console.log("Suggestion motivée et facultative, aucun compte ni brouillard écrit avant le clic prévu.");
    if(process.env.GED_SCAN) {
      console.log("OCR Mac du scan artificiel");
      const file=readFileSync(process.env.GED_SCAN);
      const isPDF=file.subarray(0,5).toString()==="%PDF-";
      await page.goto(base+"#compta/saisie-compta");
      await btn("Intégrer une pièce").click();
      const drop=page.getByRole("dialog",{name:"Intégrer une pièce"});
      await drop.locator('input[type="file"]').setInputFiles({name:isPDF?"scan.pdf":"scan.png",mimeType:isPDF?"application/pdf":"image/png",buffer:file});
      const started=Date.now();
      await drop.getByRole("button",{name:"Intégrer et analyser",exact:true}).click();
      const review=page.getByRole("dialog",{name:"Vérifier la facture lue"});
      await review.waitFor({timeout:135000});
      assert.match(await review.innerText(),/OCR local \(Vision\)/);
      assert.equal(await review.locator('input[name="reference"]').inputValue(),"TEST-042");
      assert.equal(await review.locator('input[name="credit"]').last().inputValue(),"120");
      assert.equal((await api(cp+"espace")).ecritures.length,0);
      assert.equal((await api("api/journaux")).flatMap(b=>b.ecritures).length,1);
      console.log("Scan sans couche texte reconnu et affiché en revue (aucune écriture créée) en "+((Date.now()-started)/1000).toFixed(1)+" s.");
    }
    assert.deepEqual(errors,[]);
    console.log("GED&ON ↔ Compta : original sans doublon, accès isolé, revue avant écriture, déclaration jointe, puis validation et ouverture de l’original.");
  } finally {if(browser) await browser.close();server.kill();}
})().catch(err=>{console.error(err);process.exitCode=1;});
