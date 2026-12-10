// Lecteur de secours, limité aux originaux de l'ancien espace de ce navigateur.
// Aucun appel réseau, aucune écriture IndexedDB, aucun portage des anciennes ACL.
const ETAT="/gedon/etat-gedon.json";
const RACINE="/gedon/bibliotheque/";
const COLLECTION="bibliotheque";
const MAX_ETAT=16*1024*1024, MAX_PIECE=32*1024*1024;
const MAX_DOCUMENTS=10000, MAX_VERSIONS=20000;
const HEX=/^[0-9a-f]{64}$/;
const FORMAT=/\.(?:pdf|jpe?g|png|txt|csv|docx|xlsx|pptx|json)$/i;
const CONTROLE=/[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/g;
const REPRISE_RESTREINTE="Seules les pièces standard non restreintes de l’espace historique ouvert par défaut sont récupérables ici. Rien n’est déplacé.";

function champ(v,taille=180) {
  return typeof v==="string"?v.replace(CONTROLE,"").trim().slice(0,taille):"";
}
function id(v) {
  return typeof v==="string"&&/^[a-zA-Z0-9_.-]{1,140}$/.test(v)?v:"";
}
function cheminRelatif(v) {
  if(typeof v!=="string"||!v||v.length>1000||/[\\:\u0000-\u001f\u007f]/.test(v)||!FORMAT.test(v)) return "";
  const parts=v.split("/");
  return parts.length<=20&&parts.every(p=>p&&p!=="."&&p!==".."&&!p.startsWith("."))?v:"";
}
function nomFichier(v) {
  return typeof v==="string"&&v.length&&v.length<=255&&v.trim()&&FORMAT.test(v)&&
    !/[\\/:\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/.test(v)?v:"";
}
function nomBase(scope) {
  if (typeof scope!=="string"||!/^[a-f0-9]{32}$/.test(scope)||
      !location.pathname.match(/^\/d\/([a-f0-9]{32})(?:\/|$)/)?.slice(1).includes(scope)) {
    throw Error("Le dossier historique ne correspond pas au dossier ouvert.");
  }
  return "solution-plus:gedon:"+scope;
}
function requete(req) {
  return new Promise((ok,ko)=>{
    req.onsuccess=()=>ok(req.result);
    req.onerror=()=>ko(req.error||Error("Lecture historique impossible."));
  });
}
async function ouvrir(scope) {
  const name=nomBase(scope);
  if(typeof globalThis.indexedDB?.databases!=="function") {
    throw Error("La détection non destructive de l’atelier historique n’est pas disponible dans ce navigateur.");
  }
  if(!(await indexedDB.databases()).some(db=>db.name===name)) return null;
  return new Promise((ok,ko)=>{
    const req=indexedDB.open(name);
    // Si la base disparaît entre l'inventaire et l'ouverture, annuler sa création.
    req.onupgradeneeded=()=>req.transaction.abort();
    req.onsuccess=()=>ok(req.result);
    req.onerror=()=>ko(Error("La bibliothèque historique n’est plus disponible."));
    req.onblocked=()=>ko(Error("Fermez l’atelier historique, puis réessayez."));
  });
}
function octets(v,max) {
  const b=v instanceof Uint8Array?v:v instanceof ArrayBuffer?new Uint8Array(v):null;
  return b&&b.byteLength>0&&b.byteLength<=max?b:null;
}
async function lireEtat(db) {
  if(!db.objectStoreNames.contains(COLLECTION)) return null;
  const store=db.transaction(COLLECTION,"readonly").objectStore(COLLECTION);
  const raw=await requete(store.get(ETAT));
  if(raw===undefined) return null;
  const b=octets(raw,MAX_ETAT);
  if(!b) throw Error("L’index historique est absent ou dépasse la limite de lecture.");
  let etat;
  try { etat=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(b)); }
  catch { throw Error("L’index historique n’est pas lisible. Aucun fichier n’a été modifié."); }
  if(etat?.schema_version!==1||!Array.isArray(etat.documents)||!Array.isArray(etat.tenants)||
      etat.documents.length>MAX_DOCUMENTS) throw Error("Ce format d’index historique ne peut pas être récupéré ici.");
  return etat;
}
function projeter(etat) {
  if(!etat) return [];
  const premier=id(etat.tenants[0]?.id);
  if(!premier) return [];
  const proprietaires=new Map();
  let total=0;
  // Une clé également citée par un document masqué est ambiguë : ne jamais l'exposer.
  for(const d of etat.documents) if(Array.isArray(d?.versions)) {
    if((total+=d.versions.length)>MAX_VERSIONS) throw Error("La bibliothèque historique est trop grande pour cette vue.");
    for(const v of d.versions) {
      const chemin=cheminRelatif(v?.relative_path);
      if(chemin) proprietaires.set(chemin,(proprietaires.get(chemin)||0)+1);
    }
  }
  return etat.documents.flatMap(d=>{
    const dossier=id(d?.id);
    if(!dossier||d.tenant_id!==premier||d.confidentiality!=="Standard"||
        !Array.isArray(d.allowed_user_ids)||d.allowed_user_ids.length||
        !["AClasser","AValider","Valide"].includes(d.status)||!Array.isArray(d.versions)) return [];
    const versions=d.versions.flatMap(v=>{
      const chemin=cheminRelatif(v?.relative_path), nom=nomFichier(v?.original_name), version=id(v?.id);
      if(!chemin||!nom||!version||proprietaires.get(chemin)!==1||!HEX.test(v.sha256)||
          !Number.isSafeInteger(v.size)||v.size<=0||v.size>MAX_PIECE||
          !Number.isSafeInteger(v.number)||v.number<=0) return [];
      return [{id:version,nom,chemin,sha256:v.sha256,taille:v.size,numero:v.number,date:champ(v.created_at,40)}];
    }).sort((a,b)=>b.numero-a.numero);
    if(!versions.length) return [];
    return [{id:dossier,titre:champ(d.title)||versions[0].nom,type:champ(d.doc_type),
      client:champ(d.client_name),dossier:champ(d.folder_id),reference:champ(d.contract_ref||d.invoice_ref),
      produit:champ(d.product_ref),date:champ(d.doc_date,10),mots_cles:Array.isArray(d.keywords)?
        d.keywords.slice(0,25).map(x=>champ(x,80)).filter(Boolean):[],versions}];
  });
}
export async function lireHistorique(scope) {
  let db;
  try {
    db=await ouvrir(scope);
    const candidates=projeter(db?await lireEtat(db):null);
    if(!candidates.length) return {documents:[],message:"Aucun original historique récupérable dans ce navigateur. "+REPRISE_RESTREINTE};
    const store=db.transaction(COLLECTION,"readonly").objectStore(COLLECTION);
    const disponibles=new Set(await Promise.all(candidates.flatMap(d=>d.versions.map(v=>
      requete(store.getKey(RACINE+v.chemin))))));
    const documents=candidates.map(d=>({...d,versions:d.versions.filter(v=>disponibles.has(RACINE+v.chemin))}))
      .filter(d=>d.versions.length>0);
    return {documents,message:(documents.length?"":"Aucun original historique disponible dans ce navigateur. ")+REPRISE_RESTREINTE};
  } catch(e) {
    return {documents:[],message:e instanceof Error&&e.name==="Error"?e.message:
      "Impossible de lire la bibliothèque historique de ce navigateur. Aucun fichier n’a été modifié."};
  } finally {db?.close();}
}
export async function obtenirVersion(scope,chemin) {
  const cle=cheminRelatif(chemin);
  if(!cle||!globalThis.crypto?.subtle) throw Error("Cet original historique ne peut pas être vérifié ici.");
  const db=await ouvrir(scope);
  if(!db) throw Error("Aucune bibliothèque historique dans ce navigateur.");
  try {
    if(!db.objectStoreNames.contains(COLLECTION)) throw Error("Cette bibliothèque n’a pas d’index historique.");
    const store=db.transaction(COLLECTION,"readonly").objectStore(COLLECTION);
    const index=await requete(store.get(ETAT));
    const b=octets(index,MAX_ETAT);
    if(!b) throw Error("L’index historique n’est pas accessible.");
    const etat=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(b));
    if(etat?.schema_version!==1||!Array.isArray(etat.documents)||!Array.isArray(etat.tenants)||
        etat.documents.length>MAX_DOCUMENTS) throw Error("L’index historique ne peut pas être récupéré ici.");
    const version=projeter(etat).flatMap(d=>d.versions).find(v=>v.chemin===cle);
    if(!version) throw Error("Version historique non autorisée ou indisponible.");
    const raw=octets(await requete(store.get(RACINE+cle)),MAX_PIECE);
    if(!raw||raw.byteLength!==version.taille) throw Error("La taille de l’original historique ne correspond pas à son index.");
    const fingerprint=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",raw)),
      n=>n.toString(16).padStart(2,"0")).join("");
    if(fingerprint!==version.sha256) throw Error("L’empreinte de l’original historique ne correspond pas à son index.");
    return new File([raw],version.nom,{type:"application/octet-stream"});
  } finally {db.close();}
}
