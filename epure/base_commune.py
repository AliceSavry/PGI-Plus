"""Stockage partagé des dossiers Solution Plus et des états métier des modules."""
import json
import sqlite3
from contextlib import contextmanager


class Conflit(Exception):
    """Le serveur refuse d'écraser une révision plus récente."""


class BaseCommune:
    def __init__(self, path):
        self.path = path
        with self.connexion() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS dossiers (
                    id TEXT PRIMARY KEY
                );
                CREATE TABLE IF NOT EXISTS etats (
                    dossier TEXT NOT NULL REFERENCES dossiers(id),
                    module TEXT NOT NULL,
                    objet TEXT NOT NULL DEFAULT '',
                    revision INTEGER NOT NULL,
                    contenu TEXT NOT NULL CHECK (json_valid(contenu)),
                    PRIMARY KEY (dossier, module, objet)
                );
            """)

    @contextmanager
    def connexion(self):
        db = sqlite3.connect(self.path, timeout=5)
        try:
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db
        finally:
            db.close()

    def nouveau(self, dossier, gestion):
        with self.connexion() as db:
            db.execute("INSERT INTO dossiers VALUES (?)", (dossier,))
            self._ecrire(db, dossier, "gestion", "", 0, gestion)

    def tous(self):
        with self.connexion() as db:
            rows = db.execute(
                "SELECT dossier, contenu FROM etats WHERE module='gestion' ORDER BY rowid"
            ).fetchall()
        return [(key,json.loads(data)) for key,data in rows]

    @staticmethod
    def _lire(db, dossier, module, objet):
        return db.execute(
            "SELECT revision, contenu FROM etats WHERE dossier=? AND module=? AND objet=?",
            (dossier,module,objet),
        ).fetchone()

    def lire(self, dossier, module, objet=""):
        with self.connexion() as db:
            row = self._lire(db,dossier,module,objet)
        return (row[0],json.loads(row[1])) if row else (0,None)

    def revision(self, dossier):
        with self.connexion() as db:
            row = db.execute(
                "SELECT revision FROM etats WHERE dossier=? AND module='gestion' AND objet=''",
                (dossier,),
            ).fetchone()
        return row[0] if row else 0

    def noms_equipe(self, dossier):
        with self.connexion() as db:
            rows = db.execute("""
                SELECT DISTINCT json_extract(CASE WHEN m.type='object' THEN m.value END,'$.name')
                FROM etats JOIN json_each(etats.contenu,'$.members') m
                WHERE dossier=? AND module='projet' AND m.type='object'
            """,(dossier,)).fetchall()
        return sorted({name.strip() for (name,) in rows if isinstance(name,str)
                       and name.strip().casefold() not in ("","vous","administrateur") and len(name.strip())<=180},
                      key=str.casefold)

    @staticmethod
    def _ecrire(db, dossier, module, objet, attendu, contenu):
        value = json.dumps(contenu, ensure_ascii=False, allow_nan=False, separators=(",",":"))
        result = db.execute("""
            INSERT INTO etats (dossier,module,objet,revision,contenu)
            SELECT ?,?,?,1,? WHERE ?=0 OR EXISTS (
                SELECT 1 FROM etats WHERE dossier=? AND module=? AND objet=?
            )
            ON CONFLICT (dossier,module,objet) DO UPDATE
                SET contenu=excluded.contenu, revision=etats.revision+1
                WHERE etats.revision=?
        """,(dossier,module,objet,value,attendu,dossier,module,objet,attendu))
        if result.rowcount != 1:
            raise Conflit("Une autre fenêtre a enregistré ce dossier. Exportez votre modification puis rechargez pour retrouver la version commune.")
        return attendu+1

    @classmethod
    def _verifier_gestion(cls, db, dossier, attendu):
        if attendu is not None and cls._lire(db,dossier,"gestion","")[0] != attendu:
            raise Conflit("Les données de Gestion ont changé. Actualisez les écritures et vérifiez leurs comptes.")

    def ecrire(self, dossier, module, objet, attendu, contenu, gestion=None, nouveau_projet=None,
               revision_gestion=None, etats_lies=(), revision_livre=None):
        with self.connexion() as db:
            revision = self._ecrire(db,dossier,module,objet,attendu,contenu)
            self._verifier_gestion(db,dossier,revision_gestion)
            if revision_livre is not None and self._lire(db,dossier,"compta","")[0] != revision_livre:
                raise Conflit("Le plan ou le journal comptable a changé. Actualisez le brouillard avant de relancer l’import.")
            if gestion is not None:
                self._ecrire(db,dossier,"gestion","",gestion[0],gestion[1])
            if nouveau_projet is not None:
                key, snapshot = nouveau_projet
                self._ecrire(db,dossier,"projet",key,0,snapshot)
            for autre_module, autre_objet, autre_revision, autre_contenu in etats_lies:
                self._ecrire(db,dossier,autre_module,autre_objet,autre_revision,autre_contenu)
        return revision

    def valider_compta(self, dossier, version_livre, livre, version_brouillard, brouillard, revision_gestion=None, etats_lies=(), documents_recus=()):
        with self.connexion() as db:
            if documents_recus:
                from gedon_reception import terminer_dans
                db.execute("PRAGMA secure_delete=ON")
                terminer_dans(db,dossier,documents_recus)
            self._ecrire(db,dossier,"compta","",version_livre,livre)
            self._ecrire(db,dossier,"compta-brouillard","",version_brouillard,brouillard)
            self._verifier_gestion(db,dossier,revision_gestion)
            for module, objet, attendu, contenu in etats_lies:
                self._ecrire(db,dossier,module,objet,attendu,contenu)
