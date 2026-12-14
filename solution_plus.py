#!/usr/bin/env python3
"""Épure Workspace, point d'entrée de la version de travail."""
import argparse
import base64
import copy
import datetime as dt
import getpass
import ipaddress
import json
import sqlite3
import mimetypes
import os
import re
import sys
import threading
import webbrowser
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit
from uuid import uuid4

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / "application"), str(ROOT / "epure")]

import model
import webapp
from comptabilite import flux_import, propositions
from compta_snapshot import snapshot, journaux_existants
from metier import Services, texte, uuid
import projet_cartes
from base_commune import BaseCommune, Conflit
from planif import Agenda, lire_agenda_ecofac
from gestion import Gestion
from parametres import Parametres
from banque import ImportBancaire
from releve_csv import csv_operations, inspect_csv
from risques import analyser, exporter_duerp
import gedon_mail
import gedon_mail_config
import gedon_reception
import import_csv_compta
from compta_travail import ComptaTravail
from pieces_ventes_compta import FacturesVenteCompta, source_brouillard, source_journal
from lettrage import Lettrage
from immobilisations import Immobilisations
from emprunts import Emprunts
from cotisations import Cotisations
from micro_urssaf import MicroUrssaf
from continuite_facturation import inventory
import justificatifs_indy
import gedon_coffre
import gedon_editeurs
import gedon_solutions_ref
import gedon_reorganisation
import gedon_relations
from tva_declaration import TvaDeclaration
import declarations_compta
from livre_comptable import Livre
import tiers_interne

SCOPE = re.compile(r"/d/([a-f0-9]{32})(/.*)?")
STATIC = {
    "/epure/": ROOT / "epure",
    "/PGI-Plus/projet-plus/tablette/": ROOT / "projet-plus" / "tablette",
    "/compta-edition/": ROOT / "compta-plus" / "web",
    "/risk-edition/": ROOT / "risk-plus" / "web",
}
GEDON_WEB = ROOT / "gedon-plus" / "web"
GEDON_ASSETS = {
    "index.html": "text/html; charset=utf-8",
    "app.css": "text/css; charset=utf-8",
    "app.js": "application/javascript; charset=utf-8",
    "gedon_plus.js": "application/javascript; charset=utf-8",
    "gedon_plus_bg.wasm": "application/wasm",
    "icon-192.png": "image/png",
}
GEDON_CSP = ("default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; "
             "img-src 'self' data: blob:; connect-src 'self'; worker-src 'none'; frame-ancestors 'self'; "
             "base-uri 'none'; form-action 'none'; object-src 'none'")

EPURE_FILES = {"tva-saisie-ui.js", "gedon-coffre-ui.js", "index.html", "shell.js", "registre.js", "declarations-ui.js", "micro-urssaf-ui.js", "lettrage-ui.js", "suivis-compta.js", "outils.js", "gestion.js", "projets.js", "risk.js", "compta.js", "planif.js", "tableaux.js", "parametres.js", "banque.js", "epure.css"}


class Dossier(model.Dossier):
    commercial_pdf_epure = True

    @classmethod
    def from_store(cls, store, key, revision, data, path):
        dossier = cls.__new__(cls)
        dossier.store, dossier.key, dossier.revision = store, key, revision
        dossier.path = str(path)
        dossier.demo, dossier.autosave, dossier._seeding = False, False, False
        dossier.data = data
        dossier._upgrade()
        model.apply_display_settings(data["settings"])
        dossier.refresh_virtual_stock()
        dossier._apply_net_breakdown_migration()
        dossier.autosave = True
        return dossier

    def save(self):
        if not hasattr(self, "store"):
            return super().save()
        if not self.autosave or self.demo or self._seeding:
            return
        self.autosave = False
        try:
            super().save()
            self.revision = self.store.ecrire(
                self.key,"gestion","",self.revision,self.data,
                nouveau_projet=getattr(self,"nouveau_projet",None),
            )
        finally:
            self.autosave = True


class Server(webapp.GestionPlusServer):
    def __init__(self, address, data, password="", verbose=False):
        super().__init__(address, None, password=password, verbose=verbose)
        self.RequestHandlerClass = Handler
        self.data = Path(data)
        self.data.mkdir(parents=True, exist_ok=True)
        self.store = BaseCommune(self.data / "solution-plus.sqlite3")
        self.dossiers = {}
        self.current = threading.local()
        self.mail_sync_lock = threading.Lock()
        self.mail_sync_stop = threading.Event()
        self.mail_sync_status = {}

    def sync_factures_mail(self, key, company, *, automatic=False):
        if not self.mail_sync_lock.acquire(blocking=False):
            raise ValueError("Une relève ou un changement de boîte est déjà en cours.")
        source = None
        try:
            settings = gedon_mail_config.read(self.data,key)
            legacy = gedon_mail.config_for(key, company) if settings is None else None
            if automatic and settings and not settings.get("auto"):
                return None
            if settings and settings.get("enabled"):
                source = gedon_mail_config.connection(settings)
            elif legacy:
                source = gedon_mail.Inbox(legacy)
            else:
                raise ValueError("Configure la boîte de réception de ce dossier avant de lancer une relève.")
            result = gedon_mail.sync(self.store, key, source)
            self.mail_sync_status[key] = {"date":gedon_mail.now(), "resultat":result}
            return result
        except (RuntimeError, OSError, gedon_mail_config.imaplib.IMAP4.error) as err:
            message = str(err) if type(err) is RuntimeError else "La lecture de la boîte a été interrompue ; réessaie."
            self.mail_sync_status[key] = {"date":gedon_mail.now(), "erreur":message}
            raise ValueError(message) from None
        finally:
            try:
                if isinstance(source,gedon_mail_config.ImapInbox):
                    source.close()
            finally:
                self.mail_sync_lock.release()

    def serve_forever(self, poll_interval=0.5):
        legacy_key = os.environ.get("GEDON_MAIL_DOSSIER_ID","") if os.environ.get("GEDON_MAIL_AUTO")=="1" else ""
        def worker():
            while not self.mail_sync_stop.wait(300):
                try:
                    gedon_reception.purger(self.store)
                except (ValueError,OSError,sqlite3.Error):
                    pass
                keys={f.stem for f in (self.data/".gedon-boites").glob("*.json")}
                if re.fullmatch(r"[a-f0-9]{32}",legacy_key):
                    keys.add(legacy_key)
                for key in sorted(keys):
                    try:
                        with self.lock:
                            company=self.ouvrir(key).company.get("name","")
                        c=gedon_mail_config.read(self.data,key)
                        if (c and c.get("enabled") and c.get("auto")) or (c is None and key==legacy_key):
                            self.sync_factures_mail(key,company,automatic=True)
                    except (ValueError, FileNotFoundError, OSError):
                        pass
        threading.Thread(target=worker,daemon=True,name="gedon-releve-mail").start()
        try:
            return super().serve_forever(poll_interval)
        finally:
            self.mail_sync_stop.set()

    @property
    def dossier(self):
        return self.current.dossier

    @dossier.setter
    def dossier(self, _unused):
        pass

    def ouvrir(self, key):
        previous = self.dossiers.get(key)
        revision = self.store.revision(key)
        if revision == 0:
            raise FileNotFoundError("Dossier introuvable.")
        if previous is None or previous.revision != revision:
            revision, data = self.store.lire(key,"gestion")
            previous = Dossier.from_store(self.store,key,revision,data,self.data / f"{key}.json")
            self.dossiers[key] = previous
        model.apply_display_settings(previous.settings)
        return previous

    def ajouter(self, name="", source=None, enseignement=False):
        key = uuid4().hex
        if source:
            if not model._read_dossier_header(source):
                raise ValueError("Sélectionnez une sauvegarde JSON de Gestion Plus.")
            data = json.loads(source.read_text(encoding="utf-8"))
            # Les liens des anciens dossiers peuvent pointer sur les originaux.
            data.setdefault("suite", {})["linked"] = []
        else:
            data = model.Dossier.create_blank(str(self.data / f"{key}.json"),
                                              company={"name": name}, persist=False).data
            if enseignement is True:
                data["settings"]["education"]["enabled"] = True
        self.store.nouveau(key,data)
        return key

    def lister(self):
        rows = []
        for key,data in self.store.tous():
            settings = data["settings"]
            rows.append({"id":key,"nom":settings["company"].get("name") or "Dossier sans nom",
                         "exercice":settings["exercise_start"][:4],
                         "enseignement":(settings.get("education") or {}).get("enabled") is True})
        return rows


class Handler(webapp.WebHandler):
    def do_GET(self):
        self.route("GET")

    def _write(self, method):
        self.route(method)

    def route(self, method):
        if not self._require_auth():
            return
        if method != "GET" and not self._write_origin_allowed():
            self.close_connection = True
            return self._error(403, "Modification depuis un autre site refusée.")
        url = urlsplit(self.path)
        match = SCOPE.fullmatch(url.path)
        try:
            if not match:
                if url.path == "/api/dossiers":
                    return self.registre(method)
                if method != "GET":
                    self.close_connection = True
                    return self._error(404, "Route inconnue.")
                return self.fichier(url.path, url.query)
            key, path = match.groups()
            path = path or "/"
            if path == "/api/gestion/lire-facture" and method == "POST":
                with self.server.lock:
                    self.server.ouvrir(key)
                return self._json(200,Gestion.lire_facture(self._read_json(max_body=15*1024*1024)))
            if path == "/api/planif/lire-ecofac" and method == "POST":
                with self.server.lock:
                    self.server.ouvrir(key)
                payload = self._read_json(max_body=4096)
                return self._json(200, lire_agenda_ecofac(payload))
            if path in ("/api/gedon/mail-config","/api/gedon/mail-tester"):
                from ipaddress import ip_address
                peer=ip_address(self.client_address[0])
                host=urlsplit("//"+self.headers.get("Host","")).hostname
                if not peer.is_loopback or host not in ("localhost","127.0.0.1","::1"):
                    return self._error(403,"Le paramétrage des accès doit être fait sur le poste serveur.")
                with self.server.lock:
                    self.server.ouvrir(key)
                if method=="GET" and path.endswith("mail-config"):
                    return self._json(200,{**gedon_mail_config.public(gedon_mail_config.read(self.server.data,key)),
                                           "presets":gedon_mail_config.PRESETS})
                if method=="POST":
                    data=self._read_json(max_body=10000)
                    if not isinstance(data,dict):
                        raise ValueError("Paramètres de boîte invalides.")
                    if not self.server.mail_sync_lock.acquire(blocking=False):
                        raise ValueError("Une relève est en cours. Réessaie dans un instant.")
                    try:
                        if path.endswith("mail-tester"):
                            c=gedon_mail_config.read(self.server.data,key)
                            if not c or not c.get("enabled"):
                                raise ValueError("Enregistre d’abord une boîte de réception.")
                            try:
                                gedon_mail_config.test(c)
                            except RuntimeError as err:
                                raise ValueError(str(err)) from None
                            return self._json(200,{"ok":True})
                        conf=gedon_mail_config.write(self.server.data,key,data)
                        self.server.mail_sync_status.pop(key,None)
                        return self._json(200,conf)
                    finally:
                        self.server.mail_sync_lock.release()
            if path=="/api/gedon/mail-relever" and method=="POST":
                data=self._read_json(max_body=1024)
                if data!={}:
                    raise ValueError("Demande de relève invalide.")
                with self.server.lock:
                    company=self.server.ouvrir(key).company.get("name","")
                return self._json(200,self.server.sync_factures_mail(key,company))
            if path=="/api/gedon/mail-analyser" and method=="POST":
                data=self._read_json(max_body=4096)
                with self.server.lock:
                    dossier=self.server.ouvrir(key)
                version=data.get("id") if isinstance(data,dict) else None
                info,raw=gedon_reception.lire(self.server.store,key,version,True)
                if info["etat"]!="attente_ecriture":
                    raise ValueError("Classe d’abord le document reçu.")
                result=gedon_coffre.analyser(self.server.store,key,version,instantane=({**info,"nature":"auto"},raw))
                return self._json(200,ComptaTravail(self.server.store,key,Services(dossier)).enrichir_gedon(result))
            if path=="/api/gedon/analyser" and method=="POST":
                data=self._read_json(max_body=4096)
                if not isinstance(data,dict):
                    raise ValueError("Demande de lecture illisible.")
                with self.server.lock:
                    dossier=self.server.ouvrir(key)
                result=gedon_coffre.analyser(self.server.store,key,data.get("id"))
                compta=ComptaTravail(self.server.store,key,Services(dossier))
                return self._json(200,compta.enrichir_gedon(result))
            with self.server.lock:
                dossier = self.server.ouvrir(key)
                if path.startswith("/gestion/"):
                    return self.gestion(dossier, path.removeprefix("/gestion"), url.query, method)
                if path.startswith("/api/"):
                    return self.api(key, Services(dossier), path, url.query, method)
            if method=="GET" and path.startswith("/gedon-edition/"):
                return self.gedon_asset(path.removeprefix("/gedon-edition/"))
            if method == "GET" and path == "/":
                return self.fichier("/")
            self.close_connection = True
            self._error(404, "Route inconnue.")
        except FileNotFoundError as exc:
            self.close_connection = True
            self._error(404, str(exc))
        except (ValueError, KeyError, TypeError) as exc:
            self.close_connection = True
            self._error(400, str(exc))
        except Conflit as exc:
            self.close_connection = True
            self._error(409, str(exc))
        except (OSError, sqlite3.Error):
            self.close_connection = True
            self._error(500, "L’accès au dossier ou l’enregistrement a échoué.")

    def gedon_asset(self, relative):
        name=relative or "index.html"
        kind=GEDON_ASSETS.get(name)
        asset=GEDON_WEB/name
        if not kind or not asset.is_file():
            raise FileNotFoundError("Ressource GED&ON introuvable.")
        headers={"Content-Security-Policy":GEDON_CSP} if name=="index.html" else {}
        return self._send(200,asset.read_bytes(),kind,headers)

    def registre(self, method):
        with self.server.lock:
            if method == "POST":
                payload = self._read_json()
                name = texte(payload, "nom")
                enseignement = payload.get("enseignement",False)
                if type(enseignement) is not bool:
                    raise ValueError("Choisissez explicitement le mode de création du dossier.")
                key = self.server.ajouter(name,enseignement=enseignement)
                return self._json(201, {"id": key})
            if method == "GET":
                return self._json(200, self.server.lister())
        self._error(405, "Méthode non autorisée.")

    def gestion(self, dossier, path, query, method):
        if path.startswith("/api/suite/") and method != "GET":
            self.close_connection = True
            return self._error(403, "Les dossiers externes sont désactivés dans le bac à sable.")
        self.server.current.dossier = dossier
        old = self.path
        self.path = path + ("?" + query if query else "")
        try:
            if method == "GET":
                super().do_GET()
            else:
                super()._write(method)
        finally:
            self.path = old
            del self.server.current.dossier

    def _static(self, path):
        # Les liens de l'application historique deviennent relatifs au dossier.
        if path == "/style.css":
            original = (ROOT / "application" / "web" / "style.css").read_bytes()
            theme = b":root{--navy:#243C34;--navy-2:#365747;--navy-3:#527B68;--orange:#527B68;--orange-soft:#E2E9E1;--bg:#F6F7F2;--blue-soft:#EEF3ED;--ink:#192322;--muted:#4E5E59;--line:#CCD6CE}"
            return self._send(200, original + b"\n" + theme, "text/css; charset=utf-8")
        if path in ("/", "/index.html", "/app.js"):
            file = "app.js" if path == "/app.js" else "index.html"
            content = (ROOT / "application" / "web" / file).read_text(encoding="utf-8")
            if file == "app.js":
                content = content.replace("/api/", "./api/").replace(
                    'navigate("dashboard");\n    } catch (error)',
                    'navigate("dashboard");\n      const piece = new URLSearchParams(location.search).get("piece");\n'
                    '      const client = new URLSearchParams(location.search).get("client");\n'
                    '      if (piece) await openDocument(piece);\n'
                    '      else if (client) await openPartnerForm(client, "customer");\n    } catch (error)')
            else:
                content = content.replace('href="/', 'href="./').replace('src="/', 'src="./')
            return self._send(200, content.encode(), mimetypes.guess_type(file)[0] + "; charset=utf-8")
        return super()._static(path)

    def api(self, key, service, path, query, method):
        if path=="/api/projet/retirer-tache":
            payload={name:values[0] for name,values in parse_qs(query).items()} if method=="GET" else self._read_json(max_body=4096)
            if not isinstance(payload,dict):
                raise ValueError("Demande de suppression illisible.")
            projet=uuid(payload.get("projet"))
            carte=texte(payload,"carte")
            revision,contenu=self.module_data(key,service,"projet",projet)
            if method=="GET":
                return self._json(200,{"revision":revision,"tache":projet_cartes.details(contenu,carte)})
            if method!="POST" or payload.get("confirm") is not True:
                raise ValueError("Confirmez la suppression de cette carte.")
            if type(payload.get("revision")) is not int or payload["revision"]!=revision:
                raise Conflit("Le projet a changé. Actualisez le Kanban et contrôlez à nouveau cette carte.")
            remplacement=texte(payload,"remplacement",required=False)
            nouveau=projet_cartes.retirer(contenu,carte,remplacement)
            version=self.server.store.ecrire(key,"projet",projet,revision,nouveau)
            return self._json(200,{"message":"Carte supprimée." + (" Dépendances reportées vers la carte choisie." if remplacement else " Les autres cartes sont inchangées."),"revision":version})
        if path.startswith("/api/gedon/"):
            operation=path.removeprefix("/api/gedon/")
            if method=="POST" and operation in ("reorganisation-apercu","reorganisation-appliquer"):
                action=gedon_reorganisation.previsualiser if operation=="reorganisation-apercu" else gedon_reorganisation.appliquer
                return self._json(200,action(self.server.store,key,self._read_json(max_body=16000)))
            if method=="GET" and operation=="relations":
                return self._json(200,gedon_relations.catalogue(self.server.store,key))
            if method=="GET" and operation=="references":
                return self._json(200,gedon_solutions_ref.references(self.server.store,key,service.dossier))
            if method=="GET" and operation in ("reference","reference-original"):
                vid=parse_qs(query).get("id",[""])[0]
                if operation=="reference":
                    return self._json(200,gedon_solutions_ref.consulter(self.server.store,key,service.dossier,vid))
                fiche,raw=gedon_solutions_ref.original(self.server.store,key,service.dossier,vid)
                mime=fiche["mime"]
                download=parse_qs(query).get("telecharger",[""])[0]=="1"
                dispo="inline" if not download and mime in ("application/pdf","image/png","image/jpeg") else "attachment"
                return self._send(200,raw,mime,{"X-Content-Type-Options":"nosniff","Cache-Control":"no-store",
                    "Content-Disposition":dispo+"; filename*=UTF-8''"+quote(fiche["nom"],safe=""),
                    "Content-Security-Policy":"default-src 'none'; frame-ancestors 'self'; sandbox"})
            if method=="POST" and operation=="copier-reference":
                body=self._read_json(max_body=16000)
                if not isinstance(body,dict) or body.get("confirmer") is not True:
                    raise ValueError("Confirmez la copie de cette pièce dans la racine GED&ON.")
                prefs=gedon_coffre.parametres(self.server.store,key)
                if prefs["documents_solution"]!="copie":
                    raise ValueError("Activez le mode Copier dans le coffre dans le paramétrage GED&ON.")
                if type(body.get("revision")) is not int or body["revision"]!=prefs["revision"]:
                    raise Conflit("Les paramètres du coffre ont changé. Vérifiez le dossier de destination avant de copier.")
                fiche,raw=gedon_solutions_ref.original(self.server.store,key,service.dossier,body.get("id",""))
                if not fiche["copiable"] or fiche.get("sha256")!=body.get("sha256"):
                    raise ValueError("L’original n’est plus disponible à l’identique. Actualisez la fiche avant de copier.")
                return self._json(200,gedon_coffre.deposer(self.server.store,key,{
                    "nom":fiche["nom"],"content":base64.b64encode(raw).decode("ascii"),
                    "nature":"autre","stockage":prefs["mode"],"classement":body.get("classement",{})}))
            if method=="POST" and operation=="editeurs/generer":
                payload=self._read_json(max_body=gedon_editeurs.MAX_BODY)
                return self._json(200,gedon_editeurs.generer(payload,
                    lambda version: gedon_coffre.chercher(self.server.store,key,version,original=True)))
            if method=="GET" and operation=="mail-arrivees":
                company=service.dossier.company.get("name","")
                config=gedon_mail_config.read(self.server.data,key)
                suivies={d.get("reception_gedon"):d["id"] for d in ComptaTravail(self.server.store,key,service).drafts.values()
                         if d.get("reception_gedon")}
                return self._json(200, {
                    "disponible":True, "configuree":bool(config.get("enabled")) if config is not None else gedon_mail.config_for(key,company) is not None,
                    "configuration":gedon_mail_config.public(config),
                    "derniere":self.server.mail_sync_status.get(key),
                    "pieces":[{**p,"brouillard":suivies.get(p["id"],"")} for p in gedon_reception.lister(self.server.store,key)]})
            if method=="GET" and operation=="pieces":
                ignores = gedon_reception.masquees(self.server.store,key)
                return self._json(200,[p for p in gedon_coffre.lister(self.server.store,key) if p["id"] not in ignores])
            if operation=="parametres":
                if method=="GET":
                    return self._json(200,gedon_coffre.parametres(self.server.store,key))
                if method=="POST":
                    return self._json(200,gedon_coffre.regler(self.server.store,key,self._read_json(max_body=4096)))
            if method=="GET" and operation in ("fiche","apercu"):
                version=parse_qs(query).get("id",[""])[0]
                read=gedon_reception.original_ou_coffre if operation=="fiche" else gedon_reception.apercu
                return self._json(200,read(self.server.store,key,version))
            if method=="GET" and operation=="mail-piece":
                version=parse_qs(query).get("id",[""])[0]
                return self._json(200,gedon_reception.lire(self.server.store,key,version))
            if method=="POST" and operation in ("mail-rejeter","mail-reintegrer","mail-revenir"):
                body=self._read_json(max_body=1024)
                piece_id=body.get("id") if isinstance(body,dict) else None
                if operation=="mail-rejeter" and isinstance(piece_id,str):
                    if (ComptaTravail(self.server.store,key,service).import_gedon(piece_id)
                        or gedon_solutions_ref.references(self.server.store,key,service.dossier).get("liens_ged",{}).get(piece_id)):
                        raise ValueError("Cette pièce est déjà utilisée dans Solution Plus.")
                if operation=="mail-revenir":
                    if any(d.get("reception_gedon")==piece_id for d in ComptaTravail(self.server.store,key,service).drafts.values()):
                        raise ValueError("Retire d’abord le brouillard pour revenir au document.")
                    gedon_reception.lire(self.server.store,key,piece_id)
                    gedon_reception.remettre_en_attente(self.server.store,key,piece_id)
                else:
                    gedon_reception.rejeter(self.server.store,key,piece_id,retablir=operation=="mail-reintegrer")
                return self._json(200,{"ok":True})
            if method=="POST" and operation in ("mail-classer","mail-preparer"):
                body=self._read_json(max_body=12000)
                return self._json(200,gedon_reception.classer(self.server.store,key,body,pour_ecriture=operation=="mail-preparer"))
            if method=="POST" and operation in ("classer","remplacer"):
                return self._json(200,gedon_coffre.classer(self.server.store,key,
                    self._read_json(max_body=12000),liaison=operation=="remplacer"))
            if method=="GET" and operation=="original":
                params=parse_qs(query)
                version=params.get("id",[""])[0]
                info,raw=gedon_reception.original_ou_coffre(self.server.store,key,version,True)
                return self._send(200,raw,info["mime"],{"X-Content-Type-Options":"nosniff","Cache-Control":"no-store",
                    "Content-Disposition":("inline" if info["mime"] in ("application/pdf","image/png","image/jpeg")
                           and params.get("telecharger",[""])[0]!="1" else "attachment")
                            +"; filename*=UTF-8''"+quote(info["nom"],safe=""),
                    "Content-Security-Policy":"default-src 'none'; frame-ancestors 'self'; sandbox"})
            if method=="GET" and operation=="liaison":
                version=parse_qs(query).get("id",[""])[0]
                gedon_coffre.chercher(self.server.store,key,version)
                return self._json(200,ComptaTravail(self.server.store,key,service).import_gedon(version))
            if method=="POST" and operation=="deposer":
                return self._json(200,gedon_coffre.deposer(self.server.store,key,self._read_json(max_body=gedon_coffre.MAX_BODY)))
            raise FileNotFoundError("Fonction GED&ON introuvable.")
        if path.startswith("/api/compta/banque/"):
            operation = path.rsplit("/",1)[1]
            bank = ImportBancaire(self.server.store,key,service)
            if method == "GET" and operation == "espace":
                return self._json(200,bank.lire({name:values[0] for name,values in parse_qs(query).items()}))
            if method == "POST":
                payload = self._read_json()
                if operation == "colonnes":
                    return self._json(200,inspect_csv(payload.get("content",""),payload.get("format")))
                if operation in ("csv-apercu","csv-importer"):
                    rows, errors = csv_operations(payload.get("content",""),payload.get("mapping"),payload.get("format"))
                    return self._json(200,bank.traiter(payload,rows,errors,operation=="csv-importer"))
                if operation in ("solde","pointer","depointer","manquante"):
                    return self._json(200,bank.rapprocher(operation,payload))
        if path.startswith("/api/dossier/"):
            settings = Parametres(service.dossier,self.server.store,key)
            operation = path.removeprefix("/api/dossier/")
            if method == "GET" and operation == "parametres":
                return self._json(200,settings.lire())
            if method == "GET" and operation == "logo":
                data, kind = settings.logo()
                return self._send(200,data,kind,{"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"})
            if method == "POST":
                return self._json(200,settings.enregistrer(operation,self._read_json()))
        if path.startswith("/api/risk/") and method == "GET":
            revision, state=self.module_data(key,service,"risk")
            if path=="/api/risk/duerp.html":
                return self._send(200,exporter_duerp(state),"text/html; charset=utf-8",
                                  {"Content-Disposition":'attachment; filename="DUERP.html"'})
            if path.startswith("/api/risk/rubrique/"):
                return self._json(200,{"risk":{"revision":revision,"contenu":state},
                                      "riskExtra":analyser(state,path.removeprefix("/api/risk/rubrique/"))})
        if path.startswith("/api/compta/travail/"):
            operation=path.removeprefix("/api/compta/travail/")
            compta=ComptaTravail(self.server.store,key,service)
            if method == "GET":
                if operation=="espace":
                    space=compta.workspace()
                    notes=justificatifs_indy.metadata(self.server.store,key)
                    coffre={x["id"]:x for x in gedon_coffre.lister(self.server.store,key)}
                    pieces=FacturesVenteCompta(self.server.store,key,service.dossier)
                    for e in space["ecritures"]:
                        e["piece_gestion"]=pieces.fiche(source_brouillard(e))
                        e["pieces_gedon"]=[coffre.get(ref,{"id":ref,"nom":"Original indisponible 🚩"}) for ref in e.get("gedon_pieces",[])]
                        if e.get("reception_gedon"):
                            i=e["reception_gedon"]
                            try:
                                p=gedon_reception.lire(self.server.store,key,i)
                                e["pieces_gedon"]=[p if item["id"]==i else item for item in e["pieces_gedon"]]
                            except FileNotFoundError:
                                pass
                        e["justificatif"]=e["journal"]=="VE" and e.get("date")==notes.get(e.get("reference"))
                    return self._json(200,space)
                if operation=="tiers-interne":
                    params={name:values[0] for name,values in parse_qs(query).items()}
                    return self._json(200,tiers_interne.lire(self.server.store,key,params))
                if operation=="reperes-comptes":
                    return self._json(200,compta.references_plan())
                if operation=="modele-import.csv":
                    return self._send(200,import_csv_compta.modele(),"text/csv; charset=utf-8",
                                      {"Content-Disposition":'attachment; filename="Modele-import-brouillard.csv"'})
                if operation=="export.csv":
                    return self._send(200,compta.export_drafts(),"text/csv; charset=utf-8",
                                      {"Content-Disposition":'attachment; filename="Brouillard-Solution-Plus.csv"'})
                params={name:values[0] for name,values in parse_qs(query).items()}
                if operation=="justificatif-gestion":
                    pdf,info=FacturesVenteCompta(self.server.store,key,service.dossier).lire_pdf(params.get("source"))
                    return self._send(200,pdf,info["mime"],{"X-Content-Type-Options":"nosniff","Cache-Control":"no-store",
                        "Content-Disposition":"inline; filename*=UTF-8''"+quote(info["nom"],safe=""),
                        "Content-Security-Policy":"default-src 'none'; frame-ancestors 'self'; sandbox",
                        "X-Solution-Plus-Piece":info["etat"]})
                if operation=="justificatif-indy":
                    pdf,name=justificatifs_indy.get_pdf(self.server.store,key,params.get("reference"))
                    return self._send(200,pdf,"application/pdf",{"X-Content-Type-Options":"nosniff","Cache-Control":"no-store",
                        "Content-Disposition":"inline; filename*=UTF-8''"+quote(name,safe="")})
                if operation=="comptes-source":
                    return self._json(200,compta.comptes_source(params.get("source","")))
                if operation=="immobilisations":
                    return self._json(200,Immobilisations(self.server.store,key,service).lire())
                if operation=="emprunts":
                    return self._json(200,Emprunts(self.server.store,key,service).lire())
                if operation=="cotisations":
                    return self._json(200,Cotisations(self.server.store,key,service).lire())
                if operation=="lettrage":
                    return self._json(200,Lettrage(self.server.store,key,service).lire(params))
                if operation=="declarations":
                    return self._json(200,declarations_compta.lire(service.dossier))
                if operation=="controle-ca":
                    return self._json(200,inventory(self.server.store,key,service.dossier))
                if operation=="micro-urssaf":
                    if "urssaf" not in declarations_compta.configuration(service.dossier)["rubriques"]:
                        raise ValueError("Activez la rubrique URSSAF du dirigeant.")
                    return self._json(200,MicroUrssaf(self.server.store,key,service).load(params.get("mois")))
                if operation=="preparer-tva":
                    config=declarations_compta.configuration(service.dossier)
                    if "tva" not in config["rubriques"]:
                        raise ValueError("Activez la TVA dans les paramètres des déclarations.")
                    if config["tva_format"] in ("autre","sans-ca3"):
                        raise ValueError("Le dossier n’est pas paramétré pour une préparation CA3 ou CA12.")
                    params["format"] = config["tva_format"]
                    params["exigibilite"] = config["tva_exigibilite"]
                    if config["tva_format"] in ("ca3","ca12") and config["tva_exigibilite"]=="debits" and config["debits_confirmes_depuis"]:
                        params["debits_confirmes_depuis"]=config["debits_confirmes_depuis"]
                    else:
                        params.pop("debits_confirmes_depuis",None)
                    return self._json(200,TvaDeclaration(self.server.store,key,service).lire(params))
                if operation=="a-nouveaux":
                    return self._json(200,compta.a_nouveaux(params.get("exercice")))
                if operation=="etats-financiers":
                    return self._json(200,compta.etats_financiers(params))
                if operation=="revision-comptable":
                    return self._json(200,compta.revision_comptable())
                return self._json(200,compta.lire_etat(operation,params))
            if method == "POST":
                if operation in ("apercu-csv","importer-csv"):
                    return self._json(200,import_csv_compta.operation(compta,operation,
                        self._read_json(max_body=import_csv_compta.MAX_REQUETE)))
                if operation in ("enregistrer-immobilisation","archiver-immobilisation","restaurer-immobilisation"):
                    action=operation.removesuffix("-immobilisation")
                    return self._json(200,Immobilisations(self.server.store,key,service).modifier(
                        action,self._read_json(max_body=65536)))
                if operation in ("enregistrer-emprunt","archiver-emprunt","reactiver-emprunt",
                                 "pointer-echeance-emprunt","depointer-echeance-emprunt"):
                    return self._json(200,Emprunts(self.server.store,key,service).modifier(
                        operation,self._read_json(max_body=65536)))
                if operation in ("enregistrer-cotisation","archiver-cotisation","reactiver-cotisation"):
                    return self._json(200,Cotisations(self.server.store,key,service).modifier(
                        operation,self._read_json(max_body=65536)))
                if operation in ("lettrer","delettrer"):
                    return self._json(200,Lettrage(self.server.store,key,service).modifier(
                        operation,self._read_json(max_body=65536)))
                if operation in ("micro-profil","micro-article","micro-calcul"):
                    if "urssaf" not in declarations_compta.configuration(service.dossier)["rubriques"]:
                        raise ValueError("Activez la rubrique URSSAF du dirigeant.")
                    return self._json(200,MicroUrssaf(self.server.store,key,service).modify(
                        operation,self._read_json(max_body=65536)))
                if operation=="tiers-interne":
                    return self._json(200,tiers_interne.enregistrer(self.server.store,key,self._read_json(max_body=4096)))
                if operation=="suggestion-gedon":
                    return self._json(200,compta.proposer_imputation(self._read_json(max_body=4096)))
                if operation=="proposer-tva-saisie":
                    return self._json(200,compta.proposer_tva_saisie(self._read_json(max_body=65536)))
                if operation=="rattacher-justificatif-indy":
                    return self._json(200,justificatifs_indy.attach(self.server.store,key,self._read_json(max_body=8*1024*1024)))
                if operation=="document-cloture":
                    return self._json(200,compta.document_cloture(self._read_json(max_body=gedon_coffre.MAX_BODY)))
                if operation=="revision-comptable":
                    return self._json(200,compta.revision_comptable(self._read_json(max_body=65536)))
                if operation=="ajouter-copie":
                    backup=self._read_json(max_body=96*1024*1024)
                    check_compta(backup)
                    return self._json(200,compta.ajouter_copie(backup))
                if operation in ("initialiser-plan","appliquer-modele","enregistrer-compte","enregistrer-auxiliaire"):
                    return self._json(200,compta.modifier_plan(operation,self._read_json()))
                return self._json(200,compta.change(operation,self._read_json()))
        if path.startswith("/api/gestion/"):
            operation = path.removeprefix("/api/gestion/")
            gestion = Gestion(service.dossier)
            if method == "GET":
                params = {name:values[0] for name,values in parse_qs(query).items()}
                if operation.startswith("export/"):
                    data, kind, filename = gestion.exporter(operation.removeprefix("export/"),params)
                    return self._send(200,data,kind,{"Content-Disposition":"attachment; filename*=UTF-8''"+quote(filename,safe="")})
                return self._json(200,gestion.lire(operation,params))
            if method == "POST":
                limit = webapp.MAX_IMPORT_FILE * 4 // 3 + 65536 if operation in ("apercu-clients","importer-clients") else webapp.MAX_BODY
                if operation=="joindre":
                    limit=15*1024*1024
                payload = self._read_json(max_body=limit)
                if operation == "apercu-clients":
                    return self._json(200, gestion.apercu_clients(payload))
                if operation=="tiers":
                    homonymes=gestion.homonymes_creation(payload)
                    if homonymes:
                        return self._json(200,{"homonymes":homonymes})
                auxiliary = None
                previous_account = None
                if operation=="tiers" and payload.get("subsidiary"):
                    refs=ComptaTravail(self.server.store,key,service).references_plan()
                    code=str(payload.get("subsidiary")).strip().upper()
                    auxiliary=next((a for a in refs["auxiliaires"] if a["compte"]==code),None)
                    if auxiliary:
                        previous=service.dossier.partner(payload.get("partner_id")) or {}
                        previous_account=(previous.get("subsidiary"),previous.get("account"))
                        expected="fournisseur" if payload.get("kind")=="supplier" else "client"
                        if auxiliary["type"]!=expected:
                            raise ValueError("Le compte auxiliaire ne correspond pas au type de tiers.")
                        if not auxiliary["actif"] and previous_account[0]!=code:
                            raise ValueError("Sélectionnez un compte auxiliaire actif.")
                        payload["subsidiary"]=code
                        payload["account"]=payload.get("account") or auxiliary["general"]
                with service.transaction():
                    result=gestion.modifier(operation,payload)
                    if auxiliary:
                        partner=service.dossier.partner(result["id"])
                        actual=(partner.get("subsidiary"),partner.get("account"))
                        if actual[1]!=auxiliary["general"] and actual!=previous_account:
                            raise ValueError(f"Le compte auxiliaire {actual[0]} est rattaché au compte {auxiliary['general']}.")
                return self._json(200,result)
        if path.startswith("/api/planif/"):
            return self.agenda(Agenda(service),path.removeprefix("/api/planif/"),query,method)
        if path.startswith("/api/etat/"):
            return self.etat(key, service, path.split("/")[3:], method)
        if method == "GET":
            if path == "/api/journaux":
                _, state = self.module_data(key,service,"compta")
                books = journaux_existants(state)
                notes = justificatifs_indy.metadata(self.server.store,key)
                coffre={x["id"]:x for x in gedon_coffre.lister(self.server.store,key)}
                pieces=FacturesVenteCompta(self.server.store,key,service.dossier)
                annotations=tiers_interne.notes_valides(self.server.store,key)
                for book in books:
                    book["tenue_solution"] = book["id"]=="epure-"+key
                    parties={a["id"]:a for a in book["auxiliaires"]}
                    reversals = {e["extourne_de"]: e["numero"] for e in book["ecritures"]
                                 if e["extourne_de"] and e["statut"]=="validee"}
                    for entry in book["ecritures"]:
                        for line in entry["lignes"]:
                            party=parties.get(line["tiers"])
                            if party:
                                line["auxiliaire_enregistre"]=party
                            elif not line["tiers"] and book["tenue_solution"] and entry["statut"]=="validee":
                                line["tiers_interne"]=annotations.get((entry["id"],line["id"]))
                        entry["piece_gestion"]=pieces.fiche(source_journal(entry,book["tenue_solution"]))
                        entry["pieces_gedon"]=[coffre.get(ref,{"id":ref,"nom":"Original indisponible 🚩"}) for ref in entry.get("gedon_pieces",[])] if book["tenue_solution"] else []
                        entry["justificatif"]=book["tenue_solution"] and entry["journal"]=="VE" and bool(entry.get("date_piece")) and entry["date_piece"]==notes.get(entry.get("reference"))
                        entry["extourne_par"] = entry["extourne_par"] or reversals.get(entry["id"],"")
                return self._json(200,books)
            if path == "/api/espace":
                workspace = service.workspace()
                for project in workspace["analytique"]["projets"]:
                    _, data = self.server.store.lire(key,"projet",project["id"])
                    if data:
                        tasks = data.get("tasks", [])
                        project["taches"] = len(tasks)
                        project["terminees"] = sum(task.get("status") == "done" for task in tasks)
                return self._json(200, workspace)
            if path in ("/api/analytique", "/api/ecritures", "/api/compta-copie", "/api/compta-import"):
                params = parse_qs(query)
                report = service.bilan(params.get("debut", [None])[0], params.get("fin", [None])[0])
                if path.endswith("analytique"):
                    return self._json(200, report)
                entries = propositions(service.dossier, report["debut"], report["fin"])
                if path.endswith("compta-import"):
                    return self._send(200,flux_import(service.dossier,key,entries,report["projets"]),
                                      "text/csv; charset=utf-8", {
                        "Content-Disposition": 'attachment; filename="Solution-Plus-transfert.csv"'
                    })
                if path.endswith("compta-copie"):
                    return self._json(200, snapshot(key, service.dossier, report, entries), {
                        "Content-Disposition": 'attachment; filename="Compta-Plus-brouillon.json"'
                    })
                return self._json(200,ComptaTravail(self.server.store,key,service).marquer_propositions(entries))
        if method == "POST":
            actions = {"/api/projets": lambda payload: self.creer_projet(service,payload), "/api/tranches": service.tranche,
                       "/api/affectations": service.affecter, "/api/creneaux": service.planifier,
                       "/api/transferts-planif": service.transferer_creneau}
            if path in actions:
                payload = self._read_json(max_body=16*1024*1024 if path=="/api/projets" else webapp.MAX_BODY)
                try:
                    with service.transaction():
                        result = actions[path](payload)
                finally:
                    service.dossier.nouveau_projet = None
                return self._json(200, result)
        self.close_connection = True
        self._error(404, "Route inconnue.")

    def agenda(self, agenda, route, query, method):
        params = parse_qs(query)
        if method == "GET":
            if route == "espace":
                return self._json(200,agenda.overview())
            if route == "google":
                return self._json(200,agenda.calendar_link(params.get("id",[""])[0]))
            if route in ("export","abonnement.ics"):
                format = params.get("format",["ics"])[0]
                ids = [] if params.get("vide") == ["1"] else params.get("id")
                if route == "abonnement.ics":
                    data, kind, _ = agenda.export("ics")
                    return self._send(200,data,kind)
                data, kind, filename = agenda.export(format,ids)
                return self._send(200,data,kind,{"Content-Disposition":f'attachment; filename="{filename}"'})
        if method == "POST":
            actions = {"enregistrer":agenda.save,"modifier":agenda.change,"supprimer-intervenant":agenda.delete_person,
                       "transferer":lambda data:agenda.billing(data,commit=True),
                       "importer":lambda data:agenda.import_calendar(data,commit=True)}
            if route in ("apercu-transfert","apercu-import") or route in actions:
                payload = self._read_json()
                if route == "apercu-transfert":
                    return self._json(200,agenda.billing(payload))
                if route == "apercu-import":
                    return self._json(200,agenda.import_calendar(payload))
                with agenda.service.transaction():
                    result = actions[route](payload)
                return self._json(200,result)
        self.close_connection = True
        return self._error(404,"Commande Planif introuvable.")

    def creer_projet(self, service, payload):
        key = uuid(payload.get("id"))
        if key in service.projects:
            return service.projects[key]
        project = service.project(payload)
        data = payload.get("workspace")
        if data is None:
            data = blank_project(project["nom"])
        elif check_projet(data) != project["nom"]:
            raise ValueError("Le nom du projet diffère du nom inscrit dans la sauvegarde.")
        service.dossier.nouveau_projet = (key,data)
        return project

    def etat(self, key, service, address, method):
        module = address[0]
        if module not in ("projet","risk","compta") or len(address) != (2 if module=="projet" else 1):
            self.close_connection = True
            return self._error(404,"Module introuvable.")
        obj = uuid(address[1]) if module=="projet" else ""
        revision, data = self.module_data(key, service, module, obj)
        if method == "GET":
            return self._json(200,{"revision":revision,"contenu":data})
        if method != "POST":
            self.close_connection = True
            return self._error(405,"Méthode non autorisée.")
        limit = {"projet": 16, "risk": 16, "compta": 96}[module] * 1024 * 1024
        payload = self._read_json(max_body=limit)
        previous = data
        data = payload.get("contenu")
        if type(payload.get("revision")) is not int or not isinstance(data, dict):
            raise ValueError("État ou révision invalide.")
        current = service.dossier
        gestion = None
        changed = None
        if module=="projet":
            name = check_projet(data)
            projet_cartes.verifier_retraits(previous,data)
            project = service.trouver_projet({"projet":obj})
            section = current.analytical_section(project["section"])
            if name != project["nom"]:
                changed = copy.deepcopy(current.data)
                changed["solution_projects"][obj]["nom"] = name
                next(s for s in changed["analytical_sections"] if s["id"]==section["id"])["label"] = name
                gestion = (current.revision,changed)
        elif module=="risk":
            if not isinstance(data.get("dossiers"),list) or not data["dossiers"]:
                raise ValueError("Sauvegarde Risk Plus invalide.")
        else:
            check_compta(data)
            preserver_ecritures(key,previous,data)
        revision = self.server.store.ecrire(key,module,obj,payload["revision"],data,gestion)
        if changed is not None:
            current.data = changed
            current.revision += 1
        return self._json(200,{"revision":revision})

    def module_data(self, key, service, module, obj=""):
        revision, data = self.server.store.lire(key,module,obj)
        if module=="projet":
            project = service.trouver_projet({"projet":obj})
            return revision, data if data is not None else blank_project(project["nom"])
        if module=="risk" and data is None:
            name = service.dossier.company["name"]
            today = dt.date.today().strftime("%d/%m/%Y")
            data = {"version":3,"active":key,"dossiers":[{
                "id":key,"name":name,"entity_id":key,"entity_name":name,
                "kind":"entreprise","created":today,"updated":today,"sample":False,
                "state":{"version":1,"meta":{"entreprise":name,"client":name,
                                             "date":today,"include_examples":False,"scopes":15}}
            }]}
        if module=="compta" and data is None:
            data = {"format":"compta-plus/1","dossiers":[]}
        return revision, data

    def fichier(self, path, query=''):
        if path == "/":
            path = "/epure/index.html"
        for prefix, root in STATIC.items():
            if not path.startswith(prefix):
                continue
            relative = path.removeprefix(prefix)
            if prefix == "/epure/" and not (relative in EPURE_FILES or relative.startswith("assets/")):
                break
            target = (root / relative).resolve()
            if not target.is_relative_to(root):
                break
            if target.is_dir():
                target = target / "index.html"
            if not target.is_file() or not target.resolve().is_relative_to(root):
                break
            kind = mimetypes.guess_type(target)[0] or "application/octet-stream"
            data = self.edition_asset(prefix, relative, target)
            if prefix == "/epure/" and relative == "index.html":
                sprite = (root / "assets" / "pictogrammes.svg").read_bytes()
                data = data.replace("<!-- Pictogrammes Épure -->".encode(), sprite)
            if target.suffix == ".html":
                data = self.inject_store(prefix, target, query, data)
            return self._send(200, data, kind + (
                "; charset=utf-8" if kind.startswith("text/") or kind == "application/javascript" else ""))
        self._error(404, "Fichier introuvable.")


    def inject_store(self, prefix, target, query, data):
        params = parse_qs(query)
        project = params.get("projet",[""])[0]
        key = params.get("dossier",[""])[0]
        if prefix == "/PGI-Plus/projet-plus/tablette/" and target.parent.name == "espace" \
                and re.fullmatch(r"[a-f0-9]{32}-[a-f0-9]{32}",project):
            key, obj = project.split("-")
            module = "projet"
            path = f"/d/{key}/api/etat/projet/{obj}"
        elif prefix == "/risk-edition/" and re.fullmatch(r"[a-f0-9]{32}",key):
            obj, module = "", "risk"
            path = f"/d/{key}/api/etat/risk"
        else:
            return data
        with self.server.lock:
            service = Services(self.server.ouvrir(key))
            revision, state = self.module_data(key,service,module,obj)
        content = json.dumps({"revision":revision,"contenu":state},ensure_ascii=True).replace("<","\\u003c")
        insertion = (f'<script type="application/json" id="solution-state">{content}</script>'
                     f'<script src="/epure/assets/shared-store.js" data-endpoint="{path}"></script>')
        return data.replace(b"<head>",b"<head>"+insertion.encode(),1)

    @staticmethod
    def edition_asset(prefix, relative, target):
        data = target.read_bytes()
        if prefix == "/PGI-Plus/projet-plus/tablette/" and relative.startswith("_next/") and target.suffix == ".js":
            # L’édition générée conserve son fonctionnement autonome si
            # elle est ouverte sans dossier Solution Plus.
            data = data.replace(b'window.localStorage.getItem(sy)',
                b'(window.SolutionShared ? window.SolutionShared.get() : window.localStorage.getItem(sy))')
            data = data.replace(b'window.localStorage.setItem(sy,',
                b'(window.SolutionShared ? (_, value) => window.SolutionShared.set(value) : '
                b'window.localStorage.setItem.bind(window.localStorage))(sy,')
        if prefix == "/compta-edition/" and relative == "app.js":
            data = data.replace(b'const android =', b"""
const standalone = new URLSearchParams(location.search);
const dossierId = standalone.get("dossier") || "";
const scopeDb = /^[a-f0-9]{32}$/.test(dossierId) ? ":" + dossierId : "";
const preview = scopeDb && standalone.get("brouillard") === "1";
const android =""")
            data = data.replace(b'let database;',b'let database; let revision = 0;')
            data = data.replace(b'indexedDB.open("compta-plus-dossiers",', b'indexedDB.open("compta-plus-dossiers" + scopeDb,')
            data = data.replace(b'new BroadcastChannel("compta-plus-version-1-stockage")',
                                b'new BroadcastChannel("compta-plus-version-1-stockage" + scopeDb)')
            data = data.replace(b'function readDisk() {',b"""async function readDisk() {
  if (scopeDb) {
    const response = await fetch("/d/" + dossierId + "/api/etat/compta");
    if (!response.ok) throw new Error("Chargement de la base commune impossible.");
    const result = await response.json();
    revision = result.revision;
    return safeBackup(JSON.stringify(result.contenu));
  }""")
            data = data.replace(b'function writeDisk(entries) {',b"""async function writeDisk(entries) {
  if (scopeDb) {
    const contenu = {format:"compta-plus/1",dossiers:entries.map(([path,value])=>[path,encode(value)])};
    const response=await fetch("/d/" + dossierId + "/api/etat/compta",{
      method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({revision,contenu})});
    const result=await response.json();
    if (!response.ok) throw new Error(result.error);
    revision=result.revision;
    return;
  }""")
            data = data.replace(b'  database = await openDatabase();', b'  if (!scopeDb) database = await openDatabase();')
            data = data.replace(b'if (!android && "serviceWorker" in navigator)', b'if (false)')
            data = data.replace(b'  if (!scopeDb) database = await openDatabase();', """
  if (preview) {
    const dates = new URLSearchParams();
    for (const key of ["debut","fin"]) if (standalone.has(key)) dates.set(key,standalone.get(key));
    const response = await fetch("/d/" + dossierId + "/api/compta-copie?" + dates);
    if (!response.ok) throw new Error("Impossible de charger le brouillard Solution Plus.");
    active = false;
    await init();
    await start(document.querySelector("#app"), safeBackup(await response.text()));
    document.querySelector(".actions").style.display = "none";
    showStatus("Copie temporaire du brouillard. Les modifications de cette copie ne sont pas enregistrées.");
    return;
  }
  if (!scopeDb) database = await openDatabase();""".encode())
        if prefix == "/risk-edition/" and relative == "risk_plus.js":
            data = data.replace(b'const ret = arg1.getItem(getStringFromWasm0(arg2, arg3));',
                b'const key=getStringFromWasm0(arg2,arg3); const ret=window.SolutionShared '
                b'&& key.startsWith("riskplus.web.") ? window.SolutionShared.get() : arg1.getItem(key);')
            data = data.replace(b'arg0.setItem(getStringFromWasm0(arg1, arg2), getStringFromWasm0(arg3, arg4));',
                b'const key=getStringFromWasm0(arg1,arg2), value=getStringFromWasm0(arg3,arg4); '
                b'if(window.SolutionShared && key.startsWith("riskplus.web.")) window.SolutionShared.set(value); '
                b'else arg0.setItem(key,value);')
        if prefix == "/risk-edition/" and relative == "app.js":
            data = data.replace(b'if (!android && "serviceWorker" in navigator)', b'if (false)')
        return data


def blank_project(name):
    return {"projectName":name,"projectDescription":"","tasks":[],
            "pages":[{"id":"p1","title":"Notes du projet","emoji":"📄","updatedAt":0,"html":"<p></p>"}],
            "selectedPageId":"p1","leadId":"u1","members":[{
                "id":"u1","name":"Vous","initials":"VO","role":"Responsable de projet","color":"#e7d3c2"
            }]}


def check_projet(data):
    if (not isinstance(data,dict) or not isinstance(data.get("tasks"),list)
            or not isinstance(data.get("pages"),list)):
        raise ValueError("Sauvegarde Projet Plus invalide.")
    if any(not isinstance(item,dict) for item in data["tasks"] + data["pages"]):
        raise ValueError("Tâche ou document Projet Plus invalide.")
    return texte(data,"projectName")


def check_compta(data):
    files = data.get("dossiers")
    if data.get("format") != "compta-plus/1" or not isinstance(files,list):
        raise ValueError("Sauvegarde Compta Plus invalide.")
    names = set()
    for pair in files:
        if not isinstance(pair,list) or len(pair)!=2 or not all(isinstance(s,str) for s in pair):
            raise ValueError("Fichier Compta Plus invalide.")
        name, raw = pair
        if (name in names or not name.startswith("/compta/") or any(c in name for c in ("\\",":","\x00"))
                or any(part in ("",".","..") for part in name[8:].split("/"))):
            raise ValueError("Chemin Compta Plus invalide.")
        base64.b64decode(raw,validate=True)
        names.add(name)


def preserver_ecritures(key, previous, incoming):
    former = dict(previous.get("dossiers",[]))
    after = dict(incoming.get("dossiers",[]))
    managed = f"/compta/dossiers/epure-{key}/dossier.db"
    if former.get(managed) != after.get(managed):
        raise ValueError("Le dossier comptable Solution Plus s’enregistre dans ses écrans de travail.")
    for path in former.keys():
        if not path.endswith("/dossier.db") or path==managed or former[path]==after.get(path):
            continue
        entries, lines = Livre(former,path).immuables()
        if not entries:
            continue
        if path not in after:
            raise ValueError("Ce dossier contient des écritures validées.")
        new_entries, new_lines = Livre(after,path).immuables()
        attached = {i:row for i,row in new_lines.items() if row[1] in entries}
        if not all(new_entries.get(i)==row for i,row in entries.items()) or attached!=lines:
            raise ValueError("Une écriture validée doit être conservée dans son état d’origine.")


def main():
    parser = argparse.ArgumentParser(description="Solution Plus · Épure Workspace")
    parser.add_argument("mode", choices=["monoposte", "serveur", "client"], nargs="?", default="monoposte")
    parser.add_argument("--hote", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8791)
    parser.add_argument("--url")
    parser.add_argument("--dossier-donnees", type=Path, help="Répertoire local des dossiers et du coffre.")
    parser.add_argument("--importer", type=Path)
    parser.add_argument("--sans-navigateur", action="store_true")
    parser.add_argument("--journal", action="store_true")
    args = parser.parse_args()
    if args.mode == "client":
        url = args.url or f"http://127.0.0.1:{args.port}/"
        if urlsplit(url).scheme not in ("http", "https") or not urlsplit(url).hostname:
            parser.error("Indiquez une URL de serveur HTTP ou HTTPS.")
        webbrowser.open(url)
        return
    address = ipaddress.IPv4Address(args.hote)
    if args.mode == "monoposte" and not address.is_loopback:
        parser.error("Le mode monoposte écoute uniquement sur cet ordinateur.")
    password = ""
    if not address.is_loopback:
        password = os.environ.get("SOLUTION_PLUS_PASSWORD") or getpass.getpass("Mot de passe Solution Plus : ")
        if not password.strip():
            parser.error("Le mot de passe serveur est obligatoire hors accès local.")
    choix = args.dossier_donnees or os.environ.get("SOLUTION_PLUS_DATA_DIR")
    data = Path(choix).expanduser().resolve() if choix else ROOT / "donnees-travail"
    if data == ROOT or data == Path.home() or data == Path(data.anchor):
        parser.error("Choisissez un sous-dossier dédié aux données de Solution Plus.")
    if data.exists() and not data.is_dir():
        parser.error("Le dossier des données n’est pas un répertoire.")
    os.environ["GESTION_PLUS_DATA"] = str(data / "gestion")
    with Server((str(address), args.port), data, password, args.journal) as server:
        if args.importer:
            server.ajouter(source=args.importer)
        host = "127.0.0.1" if address.is_unspecified else str(address)
        url = f"http://{host}:{server.server_port}/"
        print(f"Solution Plus · {url}", flush=True)
        if args.mode == "monoposte" and not args.sans_navigateur:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
