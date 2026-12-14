const assert=require("node:assert/strict");
const {spawn}=require("node:child_process");
const {once}=require("node:events");
const {createInterface}=require("node:readline");
const {join}=require("node:path");
const {chromium}=require(process.env.PW||"playwright");

// All records and test operations are confined to the ephemeral fixture.
const fixture=join(__dirname,"dossier_fictif.py");
const source=`
import runpy, sys
p=sys.argv[1]
s=open(p).read().replace("            d.save()", '''            for kind,prefix in [("customer","CL"),("supplier","FO")]:
                for suffix,name in [("A","Alpha atelier"),("B","Bravo exclu"),("Z","Zulu atelier")]:
                    d.partners.append({"id":prefix+suffix,"name":prefix+" "+name,"kind":kind})
            for code,name in [("ARA","Article Alpha atelier"),("ARB","Article Bravo exclu"),("ARZ","Article Zulu atelier")]:
                d.items.append({"id":code,"caption":name,"type":1,"vat_rate":0,"account_service":"706000"})
            d.save()''',1)
exec(compile(s,p,"exec"),{"__file__":p,"__name__":"__main__"})
`;
(async()=>{
  const server=spawn(process.env.PYTHON||"python3",["-c",source,fixture],{stdio:["ignore","pipe","inherit"]});
  let browser,page;
  try {
    const [url]=await Promise.race([once(createInterface({input:server.stdout}),"line"),
      once(server,"exit").then(()=>{throw Error("Serveur de test arrêté.");})]);
    browser=await chromium.launch({executablePath:process.env.CHROME||undefined,headless:true,args:["--no-sandbox"]});
    page=await browser.newPage({viewport:{width:1360,height:840},reducedMotion:"reduce"});
    page.setDefaultTimeout(7500);
    const errors=[];
    page.on("pageerror",e=>errors.push(String(e)));
    const B=(name,root=page)=>root.getByRole("button",{name,exact:true});
    const L=(name,root=page)=>root.getByLabel(name,{exact:true});
    const go=name=>page.locator("#navigation").getByRole("link",{name,exact:true}).click();
    const app=name=>page.locator("#pastilles").getByRole("link",{name,exact:true}).click();
    const H=name=>page.getByRole("heading",{name,exact:true}).first().waitFor();
    const modal=()=>page.locator("dialog#formulaire");
    const nav=root=>root.getByRole("navigation",{name:"Navigation entre les fiches"});
    const headerButton=(name,root)=>root.getByRole("columnheader",{name:new RegExp("^"+name)}).locator("button");
    const count=(root,label)=>nav(root).getByText(label,{exact:true}).waitFor();
    const code=()=>L("Numéro de compte",modal()).inputValue();
    const close=async()=>{await B("Fermer",modal()).click();await modal().waitFor({state:"hidden"});};
    const shot=async name=>{if(process.env.APERCUS) await page.screenshot({path:join(process.env.APERCUS,name+".png")});};
    await page.goto(url);
    await page.getByRole("link",{name:/Atelier fictif/}).click();
    await H("Vue stratégique");
    for(const [menu,header,name] of [["Clients","Nom","CL"],["Fournisseurs","Nom","FO"],["Articles et services","Désignation","Article"]]){
      await app("Gestion Plus");await go(menu);
      const table=page.locator("[data-gestion-parcours]");
      await L("Filtrer les lignes",table).fill("atelier");
      await headerButton(header,table).click();await headerButton(header,table).click();
      const names=table.locator("tbody tr:not([hidden]) a");
      assert.deepEqual(await names.allTextContents(),[name+" Zulu atelier",name+" Alpha atelier"]);
      await names.first().click();
      await H(name+" Zulu atelier");await count(page,"Fiche 1 sur 2");
      assert(await B("Précédent",nav(page)).isDisabled());
      await nav(page).getByRole("link",{name:"Suivant",exact:true}).click();
      await H(name+" Alpha atelier");await count(page,"Fiche 2 sur 2");
      assert(await B("Suivant",nav(page)).isDisabled());
      await nav(page).getByRole("link",{name:"Précédent",exact:true}).click();
      await H(name+" Zulu atelier");await count(page,"Fiche 1 sur 2");
      await page.getByRole("link",{name:menu==="Articles et services"?"Retour au catalogue":"Retour à la liste",exact:true}).click();
      await H(menu);
      assert.equal(await L("Filtrer les lignes",table).inputValue(),"atelier");
      assert.deepEqual(await names.allTextContents(),[name+" Zulu atelier",name+" Alpha atelier"]);
    }
    await app("Compta Plus");await go("Plan comptable");
    await B("Créer la comptabilité du dossier…").click();await B("Créer le plan",modal()).click();
    await modal().waitFor({state:"hidden"});
    // Add three test general accounts through the actual management screen.
    for(const [number,label] of [["671991","Alpha navigation test"],["671992","Hors filtre"],["671993","Zulu navigation test"]]){
      await B("Ajouter un compte").click();
      assert.equal(await nav(modal()).count(),0);
      await L("Numéro de compte",modal()).fill(number);
      await L("Intitulé",modal()).fill(label);
      await L("Traitement TVA",modal()).selectOption(number==="671991"?"sans-tva":"sans-taux");
      await B("Enregistrer",modal()).click();await modal().waitFor({state:"hidden"});
    }
    const plan=page.locator(".scroll").first();
    const planSearch=page.getByRole("searchbox",{name:"Filtrer les lignes",exact:true}).first();
    await planSearch.fill("navigation test");
    await headerButton("Intitulé",plan).click();await headerButton("Intitulé",plan).click();
    assert.deepEqual(await plan.locator("tbody tr:not([hidden]) button").allTextContents(),["671993","671991"]);
    await B("671993",plan).click();
    await count(modal(),"Compte 1 sur 2");
    assert(await B("Précédent",nav(modal())).isDisabled());
    await L("Intitulé",modal()).fill("Changement à ne pas enregistrer");
    page.once("dialog", async d=>{assert.match(d.message(),/abandonner les modifications/);await d.dismiss();});
    await B("Suivant",nav(modal())).click();
    assert.equal(await code(),"671993");
    assert.equal(await L("Intitulé",modal()).inputValue(),"Changement à ne pas enregistrer");
    page.once("dialog",d=>d.accept());
    await B("Suivant",nav(modal())).click();
    await count(modal(),"Compte 2 sur 2");
    assert.equal(await code(),"671991");
    assert.equal(await L("Traitement TVA",modal()).inputValue(),"sans-tva");
    assert(await B("Suivant",nav(modal())).isDisabled());
    await shot("01-plan-fiche-compte");
    await B("Précédent",nav(modal())).click();await count(modal(),"Compte 1 sur 2");
    assert.equal(await code(),"671993");
    assert.equal(await L("Intitulé",modal()).inputValue(),"Zulu navigation test");
    assert.equal(await L("Traitement TVA",modal()).inputValue(),"sans-taux");
    await L("Intitulé",modal()).fill("Zulu navigation test enregistré");
    await B("Enregistrer",modal()).click();await modal().waitFor({state:"hidden"});
    assert.equal(await planSearch.inputValue(),"navigation test");
    await plan.getByText("Zulu navigation test enregistré",{exact:true}).waitFor();
    await planSearch.fill("671992");await B("671992",plan).click();await count(modal(),"Compte 1 sur 1");
    assert(await B("Précédent",nav(modal())).isDisabled()&&await B("Suivant",nav(modal())).isDisabled());
    await close();
    await planSearch.fill("");
    for(const [number,label] of [["DEMOA","Alpha dossier test"],["DEMOB","Hors filtre"],["DEMOZ","Zulu dossier test"]]){
      await B("Ajouter un auxiliaire").click();
      assert.equal(await nav(modal()).count(),0);
      await L("Numéro de compte",modal()).fill(number);
      await L("Libellé du compte",modal()).fill(label);
      await L("Compte général de rattachement",modal()).selectOption("411000");
      await B("Enregistrer",modal()).click();await modal().waitFor({state:"hidden"});
    }
    const aux=page.locator(".card").filter({has:page.getByRole("heading",{name:"Comptes auxiliaires",exact:true})});
    await L("Filtrer les lignes",aux).fill("dossier test");
    await headerButton("Intitulé",aux).click();await headerButton("Intitulé",aux).click();
    await B("DEMOZ",aux).click();await count(modal(),"Auxiliaire 1 sur 2");
    assert(await B("Précédent",nav(modal())).isDisabled());
    await B("Suivant",nav(modal())).click();await count(modal(),"Auxiliaire 2 sur 2");
    assert.equal(await code(),"DEMOA");
    assert(await B("Suivant",nav(modal())).isDisabled());
    await shot("02-plan-fiche-auxiliaire");await close();
    assert.deepEqual(errors,[]);
    console.log("OK : clients, fournisseurs, catalogue, comptes et auxiliaires ; ordre filtré, extrémités, annulation et abandon d’une saisie, sauvegarde du compte actif.");
  } catch(e) {
    if(page&&process.env.APERCUS) await page.screenshot({path:join(process.env.APERCUS,"diagnostic.png")});
    throw e;
  } finally {if(browser) await browser.close();server.kill();}
})().catch(err=>{console.error(err);process.exitCode=1;});
