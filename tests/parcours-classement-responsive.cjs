const assert = require("node:assert/strict");
const {spawn} = require("node:child_process");
const {once} = require("node:events");
const {createInterface} = require("node:readline");
const {join} = require("node:path");
const {chromium} = require(process.env.PW);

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

(async () => {
  const proc = spawn(process.env.PYTHON, ["-B", join(__dirname, "dossier_fictif_imap.py")],
    {stdio:["ignore","pipe","inherit"]});
  let browser;
  try {
    const [root] = await Promise.race([
      once(createInterface({input:proc.stdout}), "line"),
      once(proc, "exit").then(() => { throw Error("Serveur de test arrêté."); })
    ]);
    browser = await chromium.launch({executablePath:process.env.CHROME});
    const p = await browser.newPage({viewport:{width:1250,height:800}});
    const [d] = await (await p.request.get(root+"api/dossiers")).json();
    const base = root+"d/"+d.id+"/";
    const api = async (path, data) => {
      const url = base+"api/"+path;
      const r = data ? await p.request.post(url, {data, headers:{Origin:new URL(root).origin}}) : await p.request.get(url);
      assert.ok(r.ok(), await r.text());
      return r.json();
    };
    const long = "FOURNISSEURFICTIF".repeat(7);
    const {piece} = await api("gedon/deposer", {
      nom:"Original de recette.txt", content:Buffer.from("Aperçu de recette GED&ON").toString("base64"),
      nature:"autre", classement:{titre:"Classement fictif",client:long,categorie:"Justificatif"}
    });
    const pdfDoc = (await api("gedon/deposer", {
      nom:"EV-C007.pdf",content:pdf(),nature:"autre",classement:{
        titre:"Évaluation informatique client C007",dossier:"Continuité informatique SID",
        categorie:"Évaluation des risques",reference:"EV-C007",client:long,date_document:"2025-12-11",
      }
    })).piece;
    for (const [width,height] of [[320,420],[740,360],[1024,520],[1366,760],[1440,900],[1920,1080]]) {
      await p.setViewportSize({width,height});
      await p.goto(base+"#gedon/document-"+pdfDoc.id);
      await p.locator("#intro").waitFor({state:"hidden"});
      await p.locator('object[aria-label="Aperçu du PDF"]').waitFor();
      const pane = await p.locator(".gedon-meta").evaluate(el => {
        const rect = n=>{const r=n.getBoundingClientRect();return {x:r.x,y:r.y,w:r.width,h:r.height};};
        const pairs=[...el.querySelectorAll(".gedon-meta-ligne")].map(row=>{
          const dd=row.querySelector("dd");
          return {dt:rect(row.querySelector("dt")),dd:rect(dd),value:dd.textContent,scroll:dd.scrollWidth,
            client:dd.clientWidth,line:parseFloat(getComputedStyle(dd).lineHeight)};
        });
        return {card:rect(el),preview:rect(el.previousElementSibling),pairs};
      });
      assert.ok(width>830 ? pane.card.x>pane.preview.x : pane.card.y>pane.preview.y);
      assert.ok(pane.card.x>=-1&&pane.card.x+pane.card.w<=width+1,JSON.stringify({width,pane:pane.card}));
      assert.ok(pane.pairs.length>=11);
      for(const row of pane.pairs) {
        assert.ok(row.dd.w>=100&&row.scroll<=row.client+1,JSON.stringify({width,row}));
        if (row.dt.y<row.dd.y-5) assert.ok(Math.abs(row.dt.x-row.dd.x)<1);
        else assert.ok(row.dd.w>row.dt.w,JSON.stringify({width,row}));
      }
      const categorie=pane.pairs.find(x=>x.value==="Évaluation des risques");
      assert.ok(categorie && categorie.dd.h<=categorie.line*2+1,JSON.stringify({width,categorie}));
      if(process.env.GED_SCREEN&&[320,1366].includes(width)) await p.screenshot({path:join(process.env.GED_SCREEN,"fiche-"+width+".png")});
    }

    const main = p.getByRole("dialog",{name:"Modifier le classement",exact:true});
    const open = async () => {
      await p.goto(base+"#gedon/document-"+piece.id);
      await p.locator("#intro").waitFor({state:"hidden"});
      await p.getByRole("button",{name:"Modifier le classement…",exact:true}).click();
      await main.locator(".gedon-classement-apercu").waitFor();
      assert.equal(await main.evaluate(el => el.ownerDocument.activeElement.id), "titre-form");
    };
    const fit = async (modal, screen, actions) => {
      const box = await modal.boundingBox();
      assert.ok(box && box.x >= -1 && box.x+box.width <= screen.width+1, JSON.stringify({screen,box}));
      assert.ok(box.y >= -1 && box.y+box.height <= screen.height+1, JSON.stringify({screen,box}));
      for (const action of ["Fermer",...actions]) {
        const rect = await modal.getByRole("button",{name:action,exact:true}).boundingBox();
        assert.ok(rect && rect.y >= -1 && rect.y+rect.height <= screen.height+1, action+" hors écran");
      }
      const sizes = await modal.locator("#champs").evaluate(el => ({
        client: el.clientWidth, scroll: el.scrollWidth, height:el.clientHeight,
      }));
      assert.ok(sizes.height >= 115, JSON.stringify({screen,sizes}));
      assert.ok(sizes.scroll <= sizes.client+1, JSON.stringify({screen,sizes}));
    };

    for (const [width,height] of [[320,420],[390,630],[600,500],[740,360],[820,590],[1024,520],[1440,900]]) {
      const screen={width,height};
      await p.setViewportSize(screen);
      await open();
      await fit(main,screen,["Enregistrer"]);
      if(process.env.GED_SCREEN && [320,1440].includes(width)) await p.screenshot({path:join(process.env.GED_SCREEN,"classement-"+width+".png")});
      const grid = await main.locator(".gedon-form-grille").evaluate(el => getComputedStyle(el).gridTemplateColumns.split(" ").length);
      assert.equal(grid,width<=600?1:2);
      const fields=await main.locator(".gedon-classement-champs").boundingBox();
      const group=main.locator(".gedon-classement-apercu");
      assert.equal(await group.evaluate(el=>el.open),width>760&&height>500);
      if (width<=760||height<=500) await group.getByText("Aperçu du document",{exact:true}).click();
      await main.getByText("Aperçu de recette GED&ON",{exact:true}).waitFor();
      const preview=await group.boundingBox();
      assert.ok(width>900 ? preview.x>fields.x : preview.y<fields.y,JSON.stringify({width,fields,preview}));
      const tag=main.getByRole("combobox",{name:/^Mots-clés/});
      await tag.scrollIntoViewIfNeeded();
      await fit(main,screen,["Enregistrer"]);
      const tiers=main.getByRole("combobox",{name:/^Tiers \(/});
      await tiers.press("ArrowDown");
      const option=main.getByRole("option",{name:long,exact:true});
      await option.waitFor();
      await fit(main,screen,["Enregistrer"]);
      await tiers.press("Escape");
      await main.getByRole("button",{name:"Fermer",exact:true}).click();
      await main.waitFor({state:"hidden"});
    }

    await p.setViewportSize({width:320,height:420});
    await open();
    await main.getByLabel("Titre",{exact:true}).fill("Classement enregistré à 320 pixels");
    await main.getByRole("button",{name:"Enregistrer",exact:true}).click();
    await main.waitFor({state:"hidden"});
    assert.equal((await api("gedon/fiche?id="+piece.id)).classement.titre,"Classement enregistré à 320 pixels");

    await api("gedon/mail-config",{provider:"ovh",address:"recette@example.test",secret:"secret-recette-fictif"});
    await p.waitForTimeout(2100); // Le serveur IMAP fictif date le message une seconde avant la relève.
    await api("gedon/mail-relever",{});
    await p.goto(base+"#gedon/factures-mail");
    const startMail=async name => {
      await p.getByRole("listitem").filter({hasText:name}).getByRole("button",{name:"Classer le document",exact:true}).click();
      const modal=p.getByRole("dialog",{name:"Classer le document reçu",exact:true});
      await modal.waitFor();
      return modal;
    };
    const mail=await startMail("Contrat test");
    await mail.locator(".gedon-classement-apercu").getByText("Aperçu du document",{exact:true}).click();
    await mail.getByText("Contrat fictif, texte de recette",{exact:true}).waitFor();
    await fit(mail,{width:320,height:420},["Valider le document","Passer l’écriture"]);
    assert.equal(await mail.getByRole("button",{name:"Valider le document",exact:true}).count(),1);
    await mail.getByRole("combobox",{name:"Type de document",exact:true}).fill("Justificatif");
    if(process.env.GED_SCREEN) await p.screenshot({path:join(process.env.GED_SCREEN,"classement-reception-320.png")});
    await mail.getByRole("button",{name:"Valider le document",exact:true}).click();
    await mail.waitFor({state:"hidden",timeout:6000}).catch(async e=>{throw Error((await mail.locator("#erreur").textContent())||e.message);});
    const note=await startMail("Justificatif test");
    await fit(note,{width:320,height:420},["Valider le document","Passer l’écriture"]);
    await note.getByRole("combobox",{name:"Type de document",exact:true}).fill("Justificatif");
    await note.getByText("Options de saisie",{exact:true}).click();
    await note.getByRole("checkbox",{name:"Lire la facture avant la saisie",exact:true}).waitFor();
    await fit(note,{width:320,height:420},["Valider le document","Passer l’écriture"]);
    await note.getByText("Options de saisie",{exact:true}).click();
    await note.getByRole("button",{name:"Passer l’écriture",exact:true}).click();
    const cp=p.getByRole("dialog",{name:"Écriture avec pièce reçue",exact:true});
    await cp.getByText("Note de frais fictive",{exact:true}).waitFor();
    assert.equal(await cp.getByRole("button",{name:"Passer l’écriture",exact:true}).count(),0);
    assert.ok(await cp.getByRole("button",{name:"Enregistrer au brouillard",exact:true}).isVisible());
    assert.equal((await api("compta/travail/espace")).ecritures.length,0);
    console.log("OK : fiche PDF à 320–1920 px, libellés et valeurs lisibles ; fenêtres de classement à 320–1440 px, suggestions, aperçu, archivage et préparation comptable.");
  } finally { if(browser) await browser.close(); proc.kill(); }
})().catch(err=>{console.error(err);process.exitCode=1;});
