"""Jointure explicite vente Gestion ↔ Compta. Aucun export ni émission."""
import base64
import copy
import hashlib
import hmac
import os
import re
import stat
from pathlib import Path

import doc_design
import model
from compta_snapshot import journaux_existants


SOURCE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,119}")
BASENAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,123}\.pdf", re.IGNORECASE)
SHA256 = re.compile(r"[0-9a-f]{64}")
VENTES = {2, 7, 10}
MAX_PDF = 20 * 1024 * 1024
MIME = "application/pdf"
CONSERVE = "PDF conservé dans Gestion. Il ne prouve pas l’envoi au client."
RECONSTITUE = "PDF conservé introuvable. Cet aperçu reconstitué n’est pas le PDF d’origine."
ABSENT = "Pièce source introuvable ou non validée dans ce dossier Gestion."
INCOHERENT = "Le PDF conservé ne correspond pas à cette facture Gestion. Aucun fichier ne sera substitué."


def source_brouillard(entry):
    source = entry.get("source")
    if (isinstance(source, str) and SOURCE.fullmatch(source)
            and entry.get("journal") == "VE" and not entry.get("extourne")
            and entry.get("id") == "gestion:" + source):
        return source
    return None


def source_journal(entry, tenue_solution):
    source = entry.get("document_source")
    if (tenue_solution and isinstance(source, str) and SOURCE.fullmatch(source)
            and entry.get("journal") == "VE" and entry.get("statut") == "validee"
            and entry.get("origine") in ("gestion_plus", "Gestion Plus")
            and not entry.get("extourne_de")):
        return source
    return None


class FacturesVenteCompta:
    def __init__(self, store, key, dossier):
        self.store, self.key, self.dossier = store, key, dossier
        self.documents, self.tiers = {}, {}
        # L’absence et un identifiant dupliqué sont tous deux non résolus.
        for doc in dossier.documents:
            ident = doc.get("id")
            self.documents[ident] = doc if ident not in self.documents else None
        for tiers in dossier.partners:
            ident = tiers.get("id")
            self.tiers[ident] = tiers if ident not in self.tiers else None
        # Cette projection ne peut pas appeler attachments_root() en démo :
        # cette méthode pourrait créer un répertoire au cours d’une lecture.
        path = Path(dossier.path).absolute()
        self.root = path.with_suffix(".attachments")

    @staticmethod
    def _number(doc):
        number = doc.get("number")
        return number.strip() if isinstance(number, str) else ""

    @staticmethod
    def _filename(number, reconstitue=False):
        forbidden = chr(92) + '/:*?"<>|'
        clean = "".join("-" if ch in forbidden or ord(ch)<32 or ord(ch)==127 else ch
                        for ch in number).strip(" .")[:140] or "facture"
        return clean + (" - aperçu reconstitué.pdf" if reconstitue else ".pdf")

    @staticmethod
    def _type(doc):
        value = doc.get("type")
        return int(value) if type(value) is int or (isinstance(value,str) and value in ("2","7","10")) else None

    @staticmethod
    def _safe_partner(partner):
        return "".join(ch if (ch.isalnum() or ch in "-_") else "_"
                       for ch in partner)[:64] or "tiers"

    def _inspect(self, source):
        if not isinstance(source, str) or not SOURCE.fullmatch(source):
            return None, None, None
        doc = self.documents.get(source)
        if not doc:
            return dict(source=source,nom="Pièce Gestion",mime=MIME,etat="indisponible",message=ABSENT), None, None
        typ = self._type(doc)
        if doc.get("flow")!="sale" or typ not in VENTES:
            return None, None, None
        number = self._number(doc)
        if (doc.get("validation_state") not in (1,"1") or not number
                or number.upper().startswith("TMP")):
            return dict(source=source,nom="Pièce Gestion",mime=MIME,etat="indisponible",message=ABSENT), doc, None
        info = dict(source=source,nom=self._filename(number),mime=MIME,etat="indisponible",message=INCOHERENT)
        partner_id=doc.get("partner_id")
        partner=self.tiers.get(partner_id) if isinstance(partner_id,str) and partner_id else None
        if not partner:
            info["message"]="Le tiers de la facture n’est plus disponible dans ce dossier Gestion."
            return info,doc,None
        folder=self._safe_partner(partner_id)
        candidates=[]
        attachments=partner.get("attachments") or []
        if not isinstance(attachments,list):
            return info,doc,None
        for attachment in attachments:
            if (not isinstance(attachment,dict) or attachment.get("doc_id")!=source
                    or attachment.get("note")!="PDF de la pièce"):
                continue
            name=attachment.get("stored_name")
            digest=attachment.get("sha256")
            size=attachment.get("size")
            if (attachment.get("doc_number")!=number or self._type({"type":attachment.get("doc_type")})!=typ
                    or attachment.get("mime")!=MIME or not isinstance(name,str) or not BASENAME.fullmatch(name)
                    or not isinstance(digest,str) or not SHA256.fullmatch(digest)
                    or type(size) is not int or not 1<=size<=MAX_PDF):
                return info,doc,None
            candidates.append((folder,name,size,digest))
        # Plusieurs traces sont acceptables seulement si elles décrivent les mêmes octets.
        if len({(size,digest) for _,_,size,digest in candidates})>1:
            return info,doc,None
        if self.root.is_symlink() or (self.root/folder).is_symlink():
            return info,doc,None
        for candidate in candidates:
            path=self.root/folder/candidate[1]
            if path.is_symlink() or (path.exists() and not path.is_file()):
                return info,doc,None
            if path.is_file():
                return {**info,"etat":"conserve","message":CONSERVE},doc,candidate
        # Pas de reconstitution si une association contradictoire ou un fichier
        # corrompu est identifié ; uniquement à défaut de copie disponible.
        return {**info,"etat":"reconstitue","message":RECONSTITUE,
                "nom":self._filename(number,reconstitue=True)},doc,None

    def fiche(self, source):
        """Métadonnées sans charger tous les PDF lorsque le journal s’ouvre."""
        info,_,_=self._inspect(source)
        return info

    def _scoped(self, source):
        _, snapshot=self.store.lire(self.key,"compta-brouillard")
        drafts=(snapshot or {}).get("ecritures",{})
        if any(source_brouillard(e)==source for e in drafts.values()):
            return True
        _, snapshot=self.store.lire(self.key,"compta")
        for book in journaux_existants(snapshot or {}):
            if book["id"]=="epure-"+self.key:
                return any(source_journal(e,True)==source for e in book["ecritures"])
        return False

    def _octets(self, candidate):
        folder,name,size,digest=candidate
        # Ouvrir les trois composants sans suivre de lien symbolique, y compris
        # si un autre processus remplace un composant entre l’aperçu et le GET.
        flags=os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        root_fd=os.open(self.root,flags)
        try:
            tier_fd=os.open(folder,flags,dir_fd=root_fd)
            try:
                fd=os.open(name,os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,dir_fd=tier_fd)
                with os.fdopen(fd,"rb") as stream:
                    status=os.fstat(stream.fileno())
                    if not stat.S_ISREG(status.st_mode) or status.st_size!=size:
                        raise ValueError(INCOHERENT)
                    data=stream.read(MAX_PDF+1)
            finally:
                os.close(tier_fd)
        finally:
            os.close(root_fd)
        if (len(data)!=size or not data.startswith(b"%PDF-")
                or not hmac.compare_digest(hashlib.sha256(data).hexdigest(),digest)):
            raise ValueError(INCOHERENT)
        return data

    def _apercu(self, doc):
        # Le moteur recalcule et ajuste certains champs du document pendant
        # l’impression. On isole tout le modèle mémoire et on interdit la
        # sauvegarde ; ni pièce, ni fichier de Gestion ne sont modifiés.
        dossier=copy.copy(self.dossier)
        dossier.data=copy.deepcopy(self.dossier.data)
        dossier.autosave=False
        work=copy.deepcopy(doc)
        logo=None
        epure=getattr(dossier,"commercial_pdf_epure",False)
        if epure and (dossier.settings.get("documents") or {}).get("show_logo",True):
            stored=dossier.company.get("logo_data")
            if (isinstance(stored,dict) and isinstance(stored.get("content"),str)
                    and len(stored["content"])<=6*1024*1024
                    and model.document_template(work,dossier.settings)["show_logo"]):
                try:
                    logo=doc_design.logo_from_bytes(base64.b64decode(stored["content"],validate=True))
                except (ValueError,TypeError):
                    pass
        pages=doc_design.build_document_pages(dossier,work,dossier.recalc(work),epure=epure,logo=logo)
        for page in pages:
            page.text(doc_design.MARGIN,14,"COPIE RECONSTITUÉE · POUR CONSULTATION",8,True,color="#A23A18")
        data=doc_design.pages_to_pdf(pages,logo)
        if len(data)>MAX_PDF:
            raise ValueError("L’aperçu PDF dépasse la taille maximale.")
        return data

    def lire_pdf(self, source):
        if not isinstance(source,str) or not SOURCE.fullmatch(source) or not self._scoped(source):
            raise FileNotFoundError("Facture Gestion non reliée à une écriture dans ce dossier.")
        info,doc,candidate=self._inspect(source)
        if not info or info["etat"]=="indisponible":
            raise FileNotFoundError(info["message"] if info else "Cette pièce n’est pas une facture de vente Gestion.")
        if info["etat"]=="conserve":
            try:
                content=self._octets(candidate)
            except OSError as exc:
                raise FileNotFoundError("Le PDF conservé n’est plus accessible dans ce dossier.") from exc
        else:
            content=self._apercu(doc)
        return content,info
