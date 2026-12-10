"""Liens atomiques entre écritures d’acquisition, fiches et originaux GED&ON.

Ce module conserve les liens dans le registre, pas dans les écritures
comptables signées. Retirer un brouillard archive les fiches correspondantes.
"""
import datetime as dt
from uuid import uuid4

from immobilisations import Immobilisations, MODULE, _NB_FICHES_MAX
from metier import uuid


def est_acquisition(ligne):
    return ligne["compte"].startswith(("20","21","23")) and ligne["debit"]>0 and not ligne["credit"]


def _now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


class Acquisitions:
    def __init__(self,store,key,service):
        self.registre=Immobilisations(store,key,service)
        self.revision,data=store.lire(key,MODULE)
        self.data=data or {}
        self.fiches=dict(self.data.get("fiches",{}))
        self.change=False

    def etats_lies(self):
        return [(MODULE,"",self.revision,{**self.data,"fiches":self.fiches})] if self.change else []

    def afficher(self,draft):
        actifs={}
        for token, relation in draft.get("immobilisations",{}).items():
            fiche=self.fiches.get(relation.get("id"))
            if fiche:
                actifs[token]=fiche
        return {**draft,"fiches_immobilisations":actifs}

    def _contexte(self,draft,token):
        return {"statut":"brouillard","brouillard":draft["id"],"ligne_brouillard":token,
                "journal":draft["journal"],"date":draft["date"],"reference":draft.get("reference",""),
                "gedon_versions":list(dict.fromkeys(draft.get("gedon_pieces",[])))}

    def _archiver(self,ident,motif):
        fiche=self.fiches.get(ident)
        if not fiche:
            raise ValueError("La fiche d’immobilisation liée est introuvable. Actualisez le dossier.")
        link={**fiche["ecriture_liee"],"statut":"retire","motif":motif}
        self.fiches[ident]={**fiche,"archivee":True,"ecriture_liee":link,"modifie_le":_now()}
        self.change=True

    def retirer(self,draft,motif):
        for row in draft.get("immobilisations",{}).values():
            if row.get("id"):
                self._archiver(row["id"],motif)

    def synchroniser(self,draft,previous,decisions):
        lignes=draft["lignes"]
        eligibles=[line for line in lignes if est_acquisition(line)]
        if any(not l.get("immobilisation_ligne") for l in eligibles):
            raise ValueError("Renseignez le contexte de la ligne d’immobilisation ou indiquez « Pas une acquisition ».")
        tokens=[l["immobilisation_ligne"] for l in lignes if l.get("immobilisation_ligne")]
        if len(set(tokens))!=len(tokens):
            raise ValueError("Identifiants de lignes en double.")
        old=previous.get("immobilisations",{})
        if decisions is None: decisions=[]
        if not isinstance(decisions,list) or len(decisions)>100 or any(not isinstance(d,dict) for d in decisions):
            raise ValueError("Vérifiez les décisions d’immobilisation.")
        by_token={}
        for d in decisions:
            token=uuid(d.get("ligne"))
            if token in by_token:
                raise ValueError("Une ligne a plusieurs décisions d’immobilisation.")
            by_token[token]=d
        candidates={l["immobilisation_ligne"]:l for l in eligibles}
        if set(by_token)-set(candidates):
            raise ValueError("Une décision d’immobilisation ne correspond plus à une ligne.")
        active={}
        for token,l in candidates.items():
            prior=old.get(token,{})
            decision=by_token.get(token)
            compte, amount=l["compte"],l["debit"]
            if not decision:
                if not prior or (prior["compte"],prior["debit"]) != (compte,amount):
                    raise ValueError(f"Indiquez si la ligne {compte} correspond à une acquisition.")
                active[token]=prior
                continue
            if decision.get("action")=="sans":
                active[token]={"compte":compte,"debit":amount}
                if prior.get("id"):
                    self._archiver(prior["id"],"Ligne désignée comme n’étant pas une acquisition.")
                continue
            data=decision.get("fiche")
            if decision.get("action")!="fiche" or not isinstance(data,dict):
                raise ValueError("Choisissez de renseigner la fiche ou d’écarter la ligne.")
            ident=prior.get("id")
            existing=self.fiches.get(ident) if ident else None
            if ident and not existing:
                raise ValueError("La fiche liée est introuvable. Actualisez le dossier.")
            if not existing and len(self.fiches)>=_NB_FICHES_MAX:
                raise ValueError("Le registre a atteint sa limite de 500 fiches.")
            supplied={k:data[k] for k in ("libelle","date_acquisition","date_service","residuel_centimes",
                      "duree_mois","compte_amortissement","compte_dotation","notes","non_amortissable") if k in data}
            profile={**supplied,"cout_centimes":amount,"compte_immobilisation":compte,
                     "reference":draft.get("reference","")[:120],"source_piece_id":"","_depuis_ecriture":True}
            profile.setdefault("libelle",l["libelle"])
            profile.setdefault("date_acquisition",draft["date"])
            if compte.startswith(("23","211")) and not profile.get("non_amortissable"):
                raise ValueError("Pour un terrain ou une immobilisation en cours, sélectionnez le suivi sans amortissement.")
            ident=ident or uuid4().hex
            fiche=self.registre.preparer_fiche(ident,profile,existing,_now())
            self.fiches[ident]={**fiche,"ecriture_liee":self._contexte(draft,token)}
            self.change=True
            active[token]={"id":ident,"compte":compte,"debit":amount}
        for token,prior in old.items():
            if token not in candidates and prior.get("id"):
                self._archiver(prior["id"],"Ligne d’acquisition retirée ou reclassée dans le brouillard.")
        if active:
            draft["immobilisations"]=active
            self.rattacher_pieces(draft)
        else:
            draft.pop("immobilisations",None)
        return any(row.get("id") for row in active.values())

    def rattacher_pieces(self,draft):
        for token,relation in draft.get("immobilisations",{}).items():
            if not relation.get("id"):
                continue
            ident=relation["id"]
            fiche=self.fiches.get(ident)
            if not fiche:
                raise ValueError("La fiche liée est introuvable. Actualisez le dossier.")
            contexte=self._contexte(draft,token)
            if fiche["ecriture_liee"]!=contexte:
                self.fiches[ident]={**fiche,"ecriture_liee":contexte,"modifie_le":_now()}
                self.change=True

    def valider(self,draft,entry,lignes_livre,book_id):
        by_position={int(l[2]):l for l in lignes_livre}
        for pos,line in enumerate(draft["lignes"],1):
            token=line.get("immobilisation_ligne")
            relation=draft["immobilisations"].get(token,{})
            if not relation.get("id"):
                continue
            ident=relation["id"]
            fiche=self.fiches.get(ident)
            target=by_position.get(pos)
            if not fiche or not target or target[3]!=relation["compte"] or int(target[6])!=relation["debit"]:
                raise ValueError("La ligne d’immobilisation a changé. Contrôlez le brouillard.")
            link={**self._contexte(draft,token),"statut":"validee","livre":book_id,"id":entry[0],
                  "numero":entry[1],"ligne":target[0],"reference":entry[9]}
            self.fiches[ident]={**fiche,"ecriture_liee":link,"modifie_le":_now()}
            self.change=True

    def contrepasser(self,original,entry,book_id):
        for ident,fiche in self.fiches.copy().items():
            link=fiche.get("ecriture_liee",{})
            if link.get("id")==original and link.get("livre")==book_id:
                extourne={"id":entry[0],"numero":entry[1],"date":entry[6]}
                self.fiches[ident]={**fiche,"ecriture_liee":{**link,"contrepassation":extourne},"modifie_le":_now()}
                self.change=True
