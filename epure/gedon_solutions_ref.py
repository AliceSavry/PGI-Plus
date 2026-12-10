"""Catalogue en lecture seule des documents déjà détenus par Solution Plus.

Aucun fichier n'est importé, indexé par parcours disque ou retourné à partir d'un chemin
transmis par le navigateur. Les références sont produites depuis les objets du dossier.
"""
import datetime as dt
import hashlib
import hmac
import json
import mimetypes
import os
import re
import stat
from collections import Counter, defaultdict
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, urlencode

import gedon_coffre
import justificatifs_indy
import model
from compta_snapshot import journaux_existants
from pieces_ventes_compta import source_brouillard, source_journal

MAX_FILE = 40 * 1024 * 1024
SHA = re.compile(r"[a-f0-9]{64}",re.ASCII)
STORE_NAME = re.compile(r"[a-f0-9]{32}(?:\.[A-Za-z0-9]{1,11})?",re.ASCII)
PROJECT_ID = re.compile(r"[a-f0-9]{32}",re.ASCII)
COVERAGE = (
    "Gestion Plus : pièces commerciales, pièces jointes des tiers, courriers et contrats WordCraft.",
    "Compta Plus : justificatifs Indy vérifiables et liens des écritures du dossier vers les originaux GED et Gestion.",
    "Projet Plus : documents et présentations enregistrés dans le projet commun, avec leurs tâches de rattachement.",
    "Planif Plus : contrats WordCraft déjà créés, sans recopier un contrat indexé via Gestion.",
    "Risk Plus : accès au DUERP généré depuis le registre enregistré, distinct d’un fichier validé.",
    "Non indexés : fichiers seulement présents dans un autre navigateur, pièces externes et exports non déposés, copies de livres comptables, feuilles GridCraft historiques stockées séparément.",
)


def _records(value):
    return [r for r in value if isinstance(r,dict)] if isinstance(value,list) else []


def _unique(values,k="id"):
    rows=[row for row in _records(values) if isinstance(row.get(k),str) and 0<len(row[k])<=160]
    counts=Counter(r[k] for r in rows)
    return {r[k]:r for r in rows if counts[r[k]]==1}


def _text(x,maxlen=200):
    return x.strip()[:maxlen] if isinstance(x,str) else ""


def _day(value):
    if isinstance(value,str):
        try:
            return dt.date.fromisoformat(value[:10]).isoformat()
        except ValueError:
            return ""
    if isinstance(value,(int,float)) and not isinstance(value,bool) and 0<value<5e12:
        try:
            return dt.datetime.fromtimestamp(value/1000,dt.timezone.utc).date().isoformat()
        except (OverflowError, OSError, ValueError):
            return ""
    return ""


def _target(mod,route):
    return "#"+mod+"/"+route


def _link(module,label,opening=""):
    return {"module":module,"libelle":label,**({"ouvrir":opening} if opening else {})}


def _mime(nom):
    return gedon_coffre.FORMATS.get(Path(nom).suffix.lower(),mimetypes.guess_type(nom)[0] or "application/octet-stream")


def _list_link(row,links):
    for link in links:
        if link not in row:
            row.append(link)


class _Plain(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack=[]
        self.parts=[]

    def handle_starttag(self,tag,attrs):
        if tag in {"script","style","template","iframe","object","head"}:
            self.stack.append(tag)
        elif not self.stack and tag in {"p","br","div","li","tr","blockquote","h1","h2","h3","h4","section"}:
            self.parts.append("\n")

    def handle_endtag(self,tag):
        if self.stack and tag==self.stack[-1]:
            self.stack.pop()
        elif not self.stack and tag in {"td","th"}:
            self.parts.append(" ")

    def handle_data(self,data):
        if not self.stack:
            self.parts.append(data)


def _html_txt(html):
    parser=_Plain()
    parser.feed(_text(html,400_000))
    parser.close()
    return "\n".join(line.strip() for line in "".join(parser.parts).split("\n") if line.strip())


def _letter(body):
    return "\n".join("".join(_text(x.get("text"),16000) + " " for x in _records(row.get("runs"))).strip()
                     for row in _records(body.get("paragraphs"))[:700])


def _slides(body):
    lines=[]
    for slide in _records(body.get("slides"))[:100]:
        chunks=[]
        for item in (slide,*_records(slide.get("blocks"))[:150]):
            for f in ("title","subtitle","text","body"):
                if value:=_text(item.get(f),8000):
                    chunks.append(value)
        if chunks:
            lines.append("\n".join(chunks))
    return "\n\n".join(lines)


def _sheet_titles(body):
    sheets=body.get("sheets")
    if isinstance(sheets,dict):
        return "\n".join(_text(x) for x in sheets.keys())[:16000]
    return "\n".join(_text(s.get("name") or s.get("title")) for s in _records(sheets))[:16000]


def _consume_file(root,folder,name,size,digest):
    # Descripteurs relatifs et aucun suivi de lien symbolique. Aucune entrée HTTP
    # n'est convertie en chemin ; folder/name viennent de métadonnées validées.
    flags=os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    try:
        rootfd=os.open(root,flags)
        try:
            dfd=os.open(folder,flags,dir_fd=rootfd)
            try:
                fd=os.open(name,os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,dir_fd=dfd)
                with os.fdopen(fd,"rb") as stream:
                    status=os.fstat(stream.fileno())
                    if not stat.S_ISREG(status.st_mode) or not 0<status.st_size<=MAX_FILE:
                        raise FileNotFoundError
                    if type(size) is int and size>0 and size!=status.st_size:
                        raise ValueError("La taille du fichier Gestion a changé. Aucun original n’est servi.")
                    raw=stream.read(MAX_FILE+1)
            finally:
                os.close(dfd)
        finally:
            os.close(rootfd)
    except OSError:
        raise FileNotFoundError("L’original Gestion référencé n’est pas accessible.") from None
    if len(raw)!=status.st_size or (digest and not hmac.compare_digest(hashlib.sha256(raw).hexdigest(),digest)):
        raise ValueError("L’empreinte du fichier Gestion a changé. Aucun original n’est servi.")
    return raw


class Catalogue:
    def __init__(self,store,key,d):
        self.store,self.key,self.d=store,key,d
        self.rows={}
        self.readers={}
        self.texts={}
        self.ged={r["id"]:[] for r in gedon_coffre.lister(store,key)}
        self.native_links=defaultdict(list)
        self.indy_links=defaultdict(list)
        self.partners=_unique(d.data.get("partners",[]))
        self._compta()
        self._gestion()
        self._projet()
        self._risques()

    def _fiche(self,module,kind,entity,nom,*,categorie,mode="source",reference="",date="",client="",
               ouvrir="",mime="",note="",sha256="",taille=0,liens=None,telecharger="",texte=None,reader=None):
        value=[self.key,module,kind,*entity]
        id=hashlib.sha256(json.dumps(value,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
        if id in self.rows:
            return self.rows[id]
        nom=_text(nom) or "Document sans titre"
        row={"id":id,"module":module,"categorie":categorie,"nom":nom,"reference":_text(reference),
             "date":_day(date),"client":_text(client),"mode":mode,"mime":mime,"ouvrir":ouvrir,
             "sha256":sha256,"taille":taille,"copiable":bool(reader and sha256 and 0<taille<=gedon_coffre.MAX_FILE
                and Path(nom).suffix.lower() in gedon_coffre.FORMATS),"liens":liens or [],"note":note,
             "telecharger":telecharger}
        self.rows[id]=row
        if reader is not None:
            self.readers[id]=reader
        if texte is not None:
            self.texts[id]=texte
        return row

    def _compta(self):
        drafts=(self.store.lire(self.key,"compta-brouillard")[1] or {}).get("ecritures",{})
        drafts=list(drafts.values()) if isinstance(drafts,dict) else []
        _, state=self.store.lire(self.key,"compta")
        pair=[]
        for b in journaux_existants(state or {}):
            if b["id"]=="epure-"+self.key:
                pair.extend((b,e) for e in b["ecritures"] if e["statut"]=="validee")
        for book,e in [(None,e) for e in drafts]+pair:
            if not isinstance(e,dict):
                continue
            ref=_text(e.get("numero") or e.get("reference") or e.get("libelle")) or "Écriture au brouillard"
            opening=(_target("compta","journaux-piece-"+quote(json.dumps([book["id"],e["id"]],ensure_ascii=False,
                separators=(",",":")),safe="")) if book else _target("compta","saisie-compta"))
            lien=_link("Compta Plus",("Écriture " if book else "Brouillard · ")+ref,opening)
            pins=e.get("gedon_pieces",[])
            for pin in pins if isinstance(pins,list) else []:
                if isinstance(pin,str) and pin in self.ged:
                    _list_link(self.ged[pin],[lien])
            source=source_journal(e,True) if book else source_brouillard(e)
            if source:
                _list_link(self.native_links[source],[lien])
            candidate=(e.get("reference"),e.get("date_piece") if book else e.get("date"))
            if e.get("journal")=="VE" and not e.get("extourne_de") and all(isinstance(s,str) for s in candidate):
                self.indy_links[candidate].append(lien)
        with self.store.connexion() as db:
            indy=db.execute("""SELECT objet,json_extract(contenu,'$.date'),
                json_extract(contenu,'$.sha256'),length(json_extract(contenu,'$.pdf'))
                FROM etats WHERE dossier=? AND module=?""",(self.key,justificatifs_indy.MODULE)).fetchall()
        for ref,day,sha,length in indy:
            links=self.indy_links.get((ref,day),[])
            if not (len(links)==1 and isinstance(sha,str) and SHA.fullmatch(sha) and
                    isinstance(ref,str) and justificatifs_indy.REF.fullmatch(ref)):
                continue
            # La taille exacte de la version est déterminée sans décoder tous les PDF.
            # L'estimation surestime éventuellement de deux octets.
            size=(length//4)*3 if isinstance(length,int) and length>0 else 0
            self._fiche("Compta Plus","indy",[ref,day],ref+".pdf",categorie="Justificatif Indy",
                mode="original",date=day,reference=ref,mime="application/pdf",sha256=sha,taille=size,
                note="PDF Indy rattaché à une écriture unique du dossier. L’empreinte est contrôlée à l’ouverture.",
                liens=list(links),reader=lambda r=ref: justificatifs_indy.get_pdf(self.store,self.key,r)[0])

    def _gestion(self):
        docs=_unique(self.d.data.get("documents",[]))
        # Deux versions incompatibles de la même pièce sont affichées séparément,
        # jamais sélectionnées d'office comme le PDF officiel de la fiche.
        attachments=[]
        associated=defaultdict(list)
        base=Path(self.d.path).absolute().with_suffix(".attachments")
        for partner,p in self.partners.items():
            folder="".join(ch if (ch.isalnum() or ch in "-_") else "_" for ch in partner)[:64] or "tiers"
            for aid,a in _unique(p.get("attachments")).items():
                filename=_text(a.get("stored_name"))
                digest=a.get("sha256")
                digest=digest if isinstance(digest,str) and SHA.fullmatch(digest) else ""
                size = a.get("size")
                size = size if type(size) is int and 0<size<=MAX_FILE else 0
                name=Path(_text(a.get("name")) or "Original").name
                original_file=bool(STORE_NAME.fullmatch(filename) and size)
                if original_file:
                    root=base/folder
                    file=root/filename
                    if base.is_symlink() or root.is_symlink() or file.is_symlink() or not file.is_file():
                        original_file=False
                row=(partner,p,aid,a,name,filename,folder,size,digest,original_file)
                attachments.append(row)
                doc=docs.get(a.get("doc_id")) if isinstance(a.get("doc_id"),str) else None
                if (original_file and digest and doc and a.get("note")=="PDF de la pièce"
                    and doc.get("partner_id")==partner and a.get("doc_number")==doc.get("number") and
                    str(a.get("doc_type"))==str(doc.get("type")) and name.lower().endswith(".pdf") and
                    filename.lower().endswith(".pdf") and a.get("mime")=="application/pdf"):
                    associated[doc["id"]].append(row)
        included=set()
        for ident,doc in docs.items():
            partner=doc.get("partner_id")
            p=self.partners.get(partner,{}) if isinstance(partner,str) else {}
            candidates=associated[ident]
            title=_text(doc.get("number")) or _text(doc.get("label")) or ident
            try:
                label=model.doc_type_label(doc.get("type"))
            except (TypeError,ValueError):
                label="Pièce commerciale"
            source=_target("gestion","piece-"+quote(ident,safe=""))
            links=[_link("Gestion Plus",title,source),*self.native_links.get(ident,[])]
            meta=dict(categorie=label,reference=title,date=doc.get("date"),client=p.get("name"),
                      ouvrir=source,liens=links)
            if candidates and len({(a[7],a[8]) for a in candidates})==1:
                for a in candidates:
                    included.add((a[0],a[2]))
                _,_,_,_,name,filename,folder,size,digest,_=candidates[0]
                self._fiche("Gestion Plus","piece",[ident],name,**meta,mode="original",
                    mime="application/pdf",sha256=digest,taille=size,
                    note="PDF conservé avec cette pièce Gestion. Cette présence ne prouve pas l’envoi à un tiers.",
                    reader=lambda f=folder,n=filename,s=size,h=digest:_consume_file(base,f,n,s,h))
            else:
                message=("Plusieurs PDF différents sont référencés : aucun n’est présenté comme l’unique original."
                         if candidates else "Fiche commerciale de Gestion. Aucun PDF original vérifié n’est associé.")
                self._fiche("Gestion Plus","piece",[ident],title,**meta,note=message)
        for partner,p,aid,a,name,filename,folder,size,digest,ok in attachments:
            if (partner,aid) in included:
                continue
            # Ouverture du registre natif des pièces jointes ; l’accès au fichier exact
            # passe par le registre ci-dessus, pas par l’URL/chemin stocké sur la fiche.
            tier=_target("gestion","pieces-jointes")
            ref=_text(a.get("doc_number"))
            links=[_link("Gestion Plus",_text(p.get("name")) or "Pièce jointe du tiers",tier)]
            self._fiche("Gestion Plus","pj",[partner,aid],name,categorie="Pièce jointe d’un tiers",
                date=a.get("added"),mode="original" if ok else "source",reference=ref,client=p.get("name"),
                ouvrir=tier,mime=_mime(name) if ok else "",sha256=digest if ok else "",taille=size,
                note=("Pièce jointe d’un tiers. Empreinte vérifiée à l’ouverture." if ok and digest else
                      "Pièce jointe sans empreinte enregistrée. Téléchargement en lecture seule, sans copie automatique." if ok else
                      "La fiche subsiste mais le fichier local est indisponible ou non pris en charge."),
                liens=links,reader=(lambda f=folder,n=filename,s=size,h=digest:_consume_file(base,f,n,s,h)) if ok else None)
        contracts=defaultdict(list)
        for slot in _records(self.d.data.get("planning_slots")):
            if isinstance(slot.get("contract_id"),str) and slot["contract_id"]:
                _list_link(contracts[slot["contract_id"]],[_link("Planif Plus","Contrat de planification",_target("planif","agenda"))])
        for wid,w in _unique(self.d.data.get("wordcraft_docs")).items():
            partner=w.get("partner_id")
            p=self.partners.get(partner,{}) if isinstance(partner,str) else {}
            label="Contrat WordCraft" if w.get("kind")=="contrat" else "Document WordCraft"
            opening=_target("gestion","courrier-"+quote(wid,safe=""))
            self._fiche("Gestion Plus","wordcraft",[wid],w.get("title"),categorie=label,mode="texte",
                date=w.get("updated") or w.get("created"),reference=wid,client=p.get("name"),ouvrir=opening,
                note="Document WordCraft enregistré dans Gestion. Le DOCX est un export généré depuis cette version.",
                liens=[_link("Gestion Plus",label,opening),*contracts[wid]],texte=lambda w=w:_letter(w),
                telecharger="api/gestion/export/courrier?"+urlencode({"id":wid}))
        for gid,book in _unique(self.d.data.get("gridcraft_docs")).items():
            self._fiche("Gestion Plus","gridcraft",[gid],book.get("title") or book.get("name"),categorie="Classeur GridCraft",
                date=book.get("updated") or book.get("created"),reference=gid,mode="texte",
                note="Classeur enregistré localement dans le dossier. Aperçu des noms d’onglets, sans exporter les cellules.",
                texte=lambda book=book:_sheet_titles(book))
        for did,deck in _unique(self.d.data.get("deckcraft_decks")).items():
            self._fiche("Gestion Plus","deckcraft",[did],deck.get("title"),categorie="Présentation DeckCraft",
                date=deck.get("updated") or deck.get("created"),reference=did,mode="texte",
                note="Présentation enregistrée dans le dossier ; aperçu textuel sans reproduire la mise en page.",
                texte=lambda deck=deck:_slides(deck))

    def _projet(self):
        projects=self.d.data.get("solution_projects")
        projects=projects if isinstance(projects,dict) else {}
        for pid,project in projects.items():
            if not isinstance(pid,str) or not PROJECT_ID.fullmatch(pid) or not isinstance(project,dict):
                continue
            _,p=self.store.lire(self.key,"projet",pid)
            if not isinstance(p,dict):
                continue
            pnom=_text(p.get("projectName") or project.get("nom")) or "Projet"
            tasks=defaultdict(list)
            for tid,t in _unique(p.get("tasks")).items():
                for a in _records(t.get("attachments")):
                    typ,ref=a.get("kind"),a.get("refId")
                    if typ in ("doc","deck","grid") and isinstance(ref,str):
                        _list_link(tasks[(typ,ref)],[_link("Projet Plus","Tâche : "+(_text(t.get("title")) or tid),
                                                      _target("projet","kanban-"+pid))])
            for typ,rows in [("doc",p.get("pages")),("deck",p.get("decks"))]:
                for rid,r in _unique(rows).items():
                    opening=_target("projet",("notes-projet-" if typ=="doc" else "projet-")+pid)
                    self._fiche("Projet Plus",typ,[pid,rid],r.get("title"),categorie="Document de projet" if typ=="doc" else
                        "Présentation de projet",date=r.get("updatedAt") or r.get("createdAt"),client=pnom,
                        mode="texte",reference=rid,ouvrir=opening,liens=[_link("Projet Plus",pnom,opening),*tasks[(typ,rid)]],
                        note="Version courante enregistrée dans le projet. Aperçu en texte, sans exécuter la mise en forme.",
                        texte=(lambda r=r:_html_txt(r.get("html"))) if typ=="doc" else (lambda r=r:_slides(r)))
            for (typ,rid),links in tasks.items():
                if typ!="grid":
                    continue
                self._fiche("Projet Plus",typ,[pid,rid],rid,categorie="Référence à une feuille GridCraft",
                    reference=rid,client=pnom,ouvrir=_target("projet","projet-"+pid),liens=links,
                    note="Feuille référencée par le projet. Son contenu n’est pas stocké avec les documents communs.")

    def _risques(self):
        _,data=self.store.lire(self.key,"risk")
        if not isinstance(data,dict):
            return
        dossiers=_unique(data.get("dossiers"))
        actif=data.get("active")
        r=dossiers.get(actif) if isinstance(actif,str) else None
        if r and not r.get("sample") and isinstance(r.get("state"),dict):
            self._fiche("Risk Plus","duerp",[actif],"Document unique d’évaluation des risques",
                categorie="DUERP · export généré",mode="source",client=r.get("entity_name") or r.get("name"),
                ouvrir=_target("risk","duerp"),telecharger="api/risk/duerp.html",
                note="Rapport généré à partir du diagnostic enregistré. Ce n’est ni un PDF original ni une version validée.")

    def liste(self):
        result=[]
        exact={}
        for row in sorted(self.rows.values(),key=lambda x:(x["date"],x["nom"],x["id"]),reverse=True):
            h=row["sha256"]
            source_links=[_link(row["module"],row["nom"],row["ouvrir"]),*row["liens"]]
            if h and h in self.ged:
                _list_link(self.ged[h],source_links)
                continue
            if h and h in exact:
                _list_link(exact[h]["liens"],source_links)
                continue
            if h:
                exact[h]=row
            result.append(row)
        return {"references":result,"liens_ged":{k:v for k,v in self.ged.items() if v},"perimetre":list(COVERAGE)}

    def find(self,id):
        if not isinstance(id,str) or not SHA.fullmatch(id) or id not in self.rows:
            raise FileNotFoundError("Référence introuvable dans ce dossier.")
        return self.rows[id]


def references(store,key,dossier):
    return Catalogue(store,key,dossier).liste()


def consulter(store,key,dossier,id):
    cat=Catalogue(store,key,dossier)
    row=cat.find(id)
    if id not in cat.texts:
        return {"fiche":row}
    text=cat.texts[id]()
    return {"fiche":row,"texte":text[:18000],"tronque":len(text)>18000}


def original(store,key,dossier,id):
    cat=Catalogue(store,key,dossier)
    row=cat.find(id)
    if id not in cat.readers or row["mode"]!="original":
        raise FileNotFoundError("Cette référence ne possède pas d’original enregistré.")
    raw=cat.readers[id]()
    signatures={"application/pdf":b"%PDF-","image/png":b"\x89PNG\r\n\x1a\n","image/jpeg":b"\xff\xd8\xff"}
    mint=signatures.get(row["mime"])
    if mint and not raw.startswith(mint):
        raise ValueError("Le contenu ne correspond pas au format du fichier référencé.")
    return {**row,"taille":len(raw)},raw

