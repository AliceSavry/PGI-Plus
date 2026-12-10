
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
    const page=await browser.newPage({viewport:{width:1360,height:1120},reducedMotion:"reduce",acceptDownloads:true});
    page.setDefaultTimeout(11000);
    const errors=[];
    page.on("pageerror", e=>errors.push(String(e)));
    const posted=[];
    page.on("request", r=>{if(r.method()!=="GET") posted.push(r.url());});
    await page.goto(url);
    const info=await page.evaluate(async()=>{
      const [a]=await (await fetch("/api/dossiers")).json();
      const b=await (await fetch("/api/dossiers",{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({nom:"Second dossier fictif"})})).json();
      return [a.id,b.id];
    });
    const [first,second]=info;
    const frame=page.frameLocator(".gedon-frame");
    const btn=name=>frame.getByRole("button",{name,exact:true});
    async function open(key){
      await page.goto(url+"d/"+key+"/#gedon");
      await page.getByRole("heading",{name:"GED&ON Plus",exact:true}).waitFor();
      await btn("Déposer un document").waitFor();
      await page.waitForFunction(()=> document.querySelector(".gedon-frame")?.contentDocument?.querySelector("#import")?.disabled===false);
    }
    const raw=Buffer.from("GED&ON Plus : pièce exclusivement fictive\r\nAucun document réel.\r\n","utf8");
    async function bytes(key) {
      return page.evaluate(async({key,expected})=>{
        const db=await new Promise((ok,err)=>{const r=indexedDB.open("solution-plus:gedon:"+key);
          r.onsuccess=()=>ok(r.result);r.onerror=()=>err(r.error);});
        try {
          const values=await new Promise((ok,err)=>{const r=db.transaction("bibliotheque").objectStore("bibliotheque").getAll();
            r.onsuccess=()=>ok(r.result);r.onerror=()=>err(r.error);});
          return values.some(b=>b?.length===expected.length&&expected.every((byte,i)=>b[i]===byte));
        } finally {db.close();}
      },{key,expected:[...raw]});
    }
    await open(first);
    const btnLink=page.locator("#pastilles").getByRole("link",{name:"GED&ON Plus",exact:true});
    assert.equal(await btnLink.getAttribute("aria-current"),"page");
    assert.equal(await page.evaluate(()=>getComputedStyle(document.documentElement).getPropertyValue("--accent").trim()),"#138A89");
    assert.equal((await page.request.get(url+"d/"+first+"/gedon-edition/sw.js")).status(),404);
    assert.equal((await page.request.get(url+"d/"+"0".repeat(32)+"/gedon-edition/")).status(),404);
    assert.equal((await page.request.get(url+"d/"+first+"/gedon-edition/gedon_plus_bg.wasm")).headers()["content-type"],"application/wasm");
    assert.equal(await page.evaluate(async()=> (await navigator.serviceWorker.getRegistrations()).length),0);
    assert.equal(await bytes(first),false);
    await frame.locator("#file").setInputFiles({name:"FICTIF.txt",mimeType:"text/plain",buffer:raw});
    await page.waitForTimeout(500); await page.mouse.click(1150,895); await page.waitForTimeout(700);
    for(let i=0;i<40 && !(await bytes(first));i++) await new Promise(resolve=>setTimeout(resolve,150));
    assert.equal(await bytes(first),true);
    await frame.locator("canvas").press("Control+k");
    await page.getByRole("searchbox").waitFor();
    await page.keyboard.press("Escape");
    const [backup]=await Promise.all([page.waitForEvent("download"),btn("Enregistrer une copie").click()]);
    assert.match(backup.suggestedFilename(),/^GEDON-Plus-.*\.zip$/);
    const backupPath=await backup.path();
    await page.locator("#pastilles").getByRole("link",{name:"Gestion Plus",exact:true}).click();
    await page.getByRole("heading",{name:"Gestion Plus",exact:true}).waitFor();
    assert.equal(await page.locator(".gedon-frame").count(),0);
    await btnLink.click();
    await page.waitForFunction(()=>document.querySelector(".gedon-frame")?.contentDocument?.querySelector("#import")?.disabled===false);
    assert.equal(await bytes(first),true);
    await open(second);
    assert.equal(await bytes(second),false);
    await page.setViewportSize({width:390,height:844});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),390);
    // Browser restore operates on the isolated GED copy only.
    const [picker]=await Promise.all([page.waitForEvent("filechooser"),btn("Ouvrir une sauvegarde").click()]);
    page.once("dialog", dialog=>dialog.accept());
    await picker.setFiles(backupPath);
    for(let i=0;i<40 && !(await bytes(second));i++) await new Promise(resolve=>setTimeout(resolve,150));
    assert.equal(await bytes(second),true);
    assert.deepEqual(posted,[url+"api/dossiers"]);
    assert.deepEqual(errors,[]);
    console.log("GED&ON : navigation, palette clavier, WASM, persistance, isolation, export/restauration ZIP et largeur mobile vérifiés.");
  } finally {if(browser) await browser.close();server.kill();}
})().catch(err=>{console.error(err);process.exitCode=1;});
