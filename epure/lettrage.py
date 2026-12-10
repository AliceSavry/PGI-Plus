"""Lettrage Solution Plus : rapprochement de lignes validées, sans modifier le journal."""
from collections import defaultdict
import datetime as dt
import json
from uuid import uuid4

from base_commune import Conflit
from livre_comptable import ouvrir_livre
from parametres import nom_utilisateur, profils_utilisateurs

MODULE = "compta-lettrage"
FILTERS = frozenset(("tous", "ouverts", "partiels", "lettres"))
MAX_NOTE = 1000


class Lettrage:
    def __init__(self, store, key, service):
        self.store, self.key, self.service = store, key, service
        self.managed = "epure-" + key

    def _value(self, db, module, obj=""):
        row = self.store._lire(db, self.key, module, obj)
        return (row[0], json.loads(row[1])) if row else (0, {})

    @staticmethod
    def _note(value, mandatory=False):
        if not isinstance(value, str) or len(value) > MAX_NOTE:
            raise ValueError(f"Saisissez une note de {MAX_NOTE} caractères maximum.")
        value = value.strip()
        if mandatory and not value:
            raise ValueError("Indiquez le motif du délettrage.")
        return value

    def _actors(self):
        names, default = profils_utilisateurs(self.service.dossier.settings)
        return list(names), default or "Utilisateur Solution Plus"

    @staticmethod
    def _read_lignes(book):
        entries = book.table("ecritures")
        exercises = book.table("exercices")
        meta = book.table("dossier")
        locks = [meta.get("verrou", ["", ""])[1]]
        locks_by_exercise = defaultdict(list)
        for row in book.rows("locks"):
            if len(row) > 1:
                if row[0] in ("", "global", "compta", "journal"):
                    locks.append(row[1])
                else:
                    locks_by_exercise[row[0]].append(row[1])
        accounts = book.table("comptes")
        tiers = book.table("tiers")
        out = {}
        for r in book.rows("lignes"):
            if len(r) < 8:
                continue
            id, entry_id, _, account, third, label, debit, credit = r[:8]
            entry = entries.get(entry_id, [])
            if len(entry) < 11 or entry[10] != "validee":
                continue
            debit, credit = int(debit), int(credit)
            if not ((debit > 0 and credit == 0) or (credit > 0 and debit == 0)):
                continue
            if id in out:
                raise ValueError("Deux lignes comptables validées partagent le même identifiant : vérifiez la copie.")
            day = entry[6]
            exercise = exercises.get(entry[3], [])
            before_lock = any(lock and day <= lock for lock in [*locks, *locks_by_exercise[entry[3]]])
            writable = len(exercise) >= 4 and exercise[3] == "ouvert" and not before_lock
            # Une ligne d'un exercice clos reste consultable mais n'est pas réaffectée.
            out[id] = {"id": id, "ecriture": entry_id, "date": day, "exercice": entry[3],
                       "journal": entry[2], "numero": entry[1], "reference": entry[9],
                       "libelle": label or entry[8], "compte": account, "tiers": third,
                       "debit": debit, "credit": credit, "montant": debit + credit,
                       "echeance": r[11] if len(r) > 11 else "", "periode_ouverte": writable}
        return out, accounts, tiers

    @staticmethod
    def _native(book, lignes):
        """Lire les lettrages natifs existants. Cette vue ne les édite pas."""
        current, all_groups = {}, []
        events = book.rows("lettrages")
        for ordinal, ev in enumerate(events):
            if len(ev) < 8:
                continue
            _, code, _, id, _, day, amount, action, *rest = ev
            if id not in lignes or not code:
                continue
            line = lignes[id]
            scope = (code, line["compte"], line["tiers"])
            actor, note = (rest + ["", ""])[:2]
            group = current.get(scope)
            value = {"date": day, "auteur": actor, "note": note}
            if action == "lettrer":
                if group is None:
                    group = {**value, "id": f"natif-{ordinal}", "code": code, "mode": "natif",
                             "compte": line["compte"], "tiers": line["tiers"], "annulation": None,
                             "allocations": [], "actives": {}}
                    current[scope] = group
                    all_groups.append(group)
                # Dans le format d'origine une lettre active marque la ligne.
                # Réserver toute la ligne évite d'utiliser deux fois un solde
                # issu d'une ancienne convention de calcul du tiers.
                allocation = dict(id=id, montant=line["montant"], montant_origine=int(amount or "0"))
                group["actives"][id] = allocation
                group["allocations"] = [a for a in group["allocations"] if a["id"] != id] + [allocation]
            elif action == "delettrer" and group is not None:
                group["actives"].pop(id, None)
                if not group["actives"]:
                    group["annulation"] = value
                    current.pop(scope, None)
        reserved = defaultdict(set)
        for group in current.values():
            for id in group["actives"]:
                reserved[id].add(group["code"])
        return all_groups, reserved, {row[1] for row in events if len(row) > 1}

    @staticmethod
    def _share(allocation, rows):
        ref = rows.get(allocation["id"]) or allocation.get("ligne", {})
        result = {k: ref.get(k, "") for k in (
            "date", "journal", "numero", "reference", "libelle", "compte", "tiers", "debit", "credit"
        )}
        result.update(id=allocation["id"], montant=allocation["montant"])
        return result

    @staticmethod
    def _book_paths(data):
        return {p.split("/")[-2]: p for p in data
                if p.startswith("/compta/dossiers/") and p.endswith("/dossier.db")
                and len(p.split("/")) == 5}

    def _prepare(self, db, params):
        version, book_state = self._value(db, "compta")
        files = dict(book_state.get("dossiers", []))
        paths = self._book_paths(files)
        books, loaded = [], {}
        for book_id in sorted(paths, key=lambda x: (x != self.managed, x)):
            book = ouvrir_livre(files, book_id)
            loaded[book_id] = book
            label = book.table("dossier").get("nom", ["", book_id])[1]
            books.append({"id": book_id, "nom": label, "modifiable": book_id == self.managed})
        picked = params.get("dossier") or (books[0]["id"] if books else "")
        if picked and picked not in loaded:
            raise ValueError("Le dossier comptable sélectionné n’existe plus.")
        filtered = params.get("filtre") or "tous"
        if filtered not in FILTERS:
            raise ValueError("Choisissez un filtre de lettrage valide.")
        selector = {"dossier": picked, "compte": "", "tiers": "", "filtre": filtered}
        users, author = self._actors()
        view = {"revision": 0, "revision_livre": version, "books": books, "scopes": [],
                "selection": selector, "modifiable": False, "lignes": [], "groupes": [], "historique": [],
                "auteur": author, "auteurs": users,
                "limites": ["Le lettrage ne change aucune écriture ni échéance Gestion.",
                            "Dans cette version, la consultation des lettrages est propre à Solution Plus."]}
        if not picked:
            return view, {}, {}, set()
        book = loaded[picked]
        rev, state = self._value(db, MODULE, picked)
        rows, accounts, tiers = self._read_lignes(book)
        native_groups, native_reserved, native_codes = self._native(book, rows)
        view["revision"] = rev
        groups = state.get("groupes", [])
        writable_book = picked == self.managed
        if not writable_book:
            view["limites"].append("Copie comptable importée : consultation seule.")
        if native_groups:
            view["limites"].append("Les lettrages d’origine sont en lecture seule ; leurs lignes restent réservées.")
        scope_groups = defaultdict(list)
        spent = defaultdict(int)
        managed_codes = defaultdict(set)
        excluded = set()
        for group in groups:
            scope = (group["compte"], group["tiers"])
            scope_groups[scope].append(group)
            for allocation in group["allocations"]:
                id = allocation["id"]
                row = rows.get(id)
                if group.get("annulation"):
                    continue
                if row is None or (row["compte"], row["tiers"]) != scope:
                    excluded.add(scope)
                    continue
                spent[id] += allocation["montant"]
                managed_codes[id].add(group["code"])
                if spent[id] > row["montant"] or id in native_reserved:
                    excluded.add(scope)
        for group in native_groups:
            scope_groups[(group["compte"], group["tiers"])].append(group)
        eligible = {code for code, a in accounts.items() if len(a) >= 7 and a[4] == "1"}
        scope_rows = defaultdict(list)
        for row in rows.values():
            id = row["id"]
            scope = (row["compte"], row["tiers"])
            if row["compte"] not in eligible and scope not in scope_groups:
                continue
            codes = sorted(native_reserved.get(id, set()) | managed_codes.get(id, set()))
            reserved = row["montant"] if id in native_reserved else min(row["montant"], spent[id])
            rest = row["montant"] - reserved
            status = "lettre" if rest == 0 else "partiel" if reserved else "ouvert"
            row.update(lettre=", ".join(codes), lettres=codes, lettre_centimes=reserved, reste=rest,
                       statut=status, natif=id in native_reserved)
            scope_rows[scope].append(row)

        def scope_label(scope):
            account, tiers_id = scope
            info = tiers.get(tiers_id, [])
            if len(info) >= 3:
                return f"{account} · {info[1]} · {info[2]}"
            label = accounts.get(account, ["", account])[1]
            return f"{account} · {tiers_id or label}"

        scopes = sorted(scope_rows.keys() | scope_groups.keys(),
                        key=lambda scope: (not any(row["periode_ouverte"] and row["reste"]
                                                 for row in scope_rows[scope]),
                                           scope[0], scope_label(scope).casefold()))
        if params.get("compte"):
            scope = (params["compte"], params.get("tiers") or "")
            if scope not in scopes:
                if params.get("tiers") is None:
                    scope = next((p for p in scopes if p[0] == scope[0]), scope)
                if scope not in scopes:
                    raise ValueError("Le compte ou l’auxiliaire sélectionné n’est plus disponible.")
        else:
            scope = scopes[0] if scopes else ("", "")
        for account, tier in scopes:
            a = accounts.get(account, [])
            third = tiers.get(tier, [])
            writable = (writable_book and account in eligible and len(a) >= 7 and a[6] == "1"
                        and (account, tier) not in excluded
                        and (not tier or not third or (len(third) >= 7 and third[4] == account and third[6] == "1")))
            view["scopes"].append({"compte": account, "tiers": tier, "libelle": scope_label((account, tier)),
                                   "modifiable": writable})
            if (account, tier) == scope:
                view["modifiable"] = writable
        selector.update(compte=scope[0], tiers=scope[1])
        if scope in excluded:
            view["limites"].append("Une allocation antérieure n’est plus cohérente avec les écritures. Consultez l’historique avant toute modification.")
        targets = {row["id"]: row for row in scope_rows[scope]}
        for row in targets.values():
            row["modifiable"] = view["modifiable"] and row["periode_ouverte"] and not row["natif"] and row["reste"] > 0
            status = row["statut"]
            include = (filtered == "tous" or (filtered == "ouverts" and row["reste"] > 0)
                       or (filtered == "partiels" and status == "partiel")
                       or (filtered == "lettres" and status == "lettre"))
            if include:
                view["lignes"].append(row)
        view["lignes"].sort(key=lambda row: (row["date"], row["numero"], row["id"]))
        for group in reversed(scope_groups[scope]):
            annule = bool(group["annulation"])
            allocations = [self._share(a, rows) for a in group["allocations"]]
            montant = group.get("montant")
            if montant is None:
                total_d = sum(a["montant"] for a in allocations if a["debit"])
                total_c = sum(a["montant"] for a in allocations if a["credit"])
                montant = min(total_d, total_c)
            writable = (view["modifiable"] and not annule and group["mode"] != "natif"
                        and all(a["id"] in targets and targets[a["id"]]["periode_ouverte"]
                                and not targets[a["id"]]["natif"] for a in allocations))
            item = {k: group[k] for k in ("id", "code", "mode", "date", "auteur", "note", "annulation")}
            item.update(statut="annule" if annule else "actif", allocations=allocations,
                        montant=montant, modifiable=writable)
            view["groupes"].append(item)
            view["historique"].append({"action": "lettrer", "code": item["code"], "groupe": item["id"],
                                      "date": item["date"], "auteur": item["auteur"], "note": item["note"]})
            if annule:
                view["historique"].append({"action": "delettrer", "code": item["code"], "groupe": item["id"],
                                          **item["annulation"]})
        view["historique"].sort(key=lambda row: row["date"], reverse=True)
        return view, state, targets, native_codes

    def lire(self, params):
        if not isinstance(params, dict):
            raise ValueError("Paramètres de consultation invalides.")
        with self.store.connexion() as db:
            db.execute("BEGIN")
            return self._prepare(db, params)[0]

    def _nouveau(self, payload, targets, state, selector, actor, note, now, native_codes):
        mode = payload.get("mode")
        if mode not in ("complet", "partiel"):
            raise ValueError("Choisissez un lettrage complet ou partiel.")
        allocations = payload.get("allocations")
        if not isinstance(allocations, list) or not 2 <= len(allocations) <= 200:
            raise ValueError("Sélectionnez entre 2 et 200 lignes.")
        seen = set()
        debit = credit = 0
        all_full = True
        prepared = []
        for allocation in allocations:
            if not isinstance(allocation, dict) or not isinstance(allocation.get("id"), str):
                raise ValueError("Une ligne sélectionnée est invalide.")
            id = allocation["id"]
            if id in seen:
                raise ValueError("Une même ligne ne peut pas être sélectionnée deux fois.")
            seen.add(id)
            line = targets.get(id)
            if not line or not line["modifiable"]:
                raise ValueError("Une ligne ne peut plus être lettrée dans ce compte ou cette période.")
            amount = allocation.get("montant", line["reste"] if mode == "complet" else None)
            if type(amount) is not int or not 0 < amount <= line["reste"]:
                raise ValueError("Saisissez un montant en centimes positif, au maximum égal au reste de la ligne.")
            if amount != line["reste"]:
                all_full = False
            if line["debit"]:
                debit += amount
            else:
                credit += amount
            data = {k: line[k] for k in (
                "date", "journal", "numero", "reference", "libelle", "compte", "tiers", "debit", "credit"
            )}
            prepared.append({"id": id, "montant": amount, "ligne": data})
        if debit != credit:
            raise ValueError("Le total à lettrer au débit doit être égal au total au crédit.")
        if mode == "complet" and not all_full:
            raise ValueError("Le lettrage complet doit solder toutes les lignes sélectionnées.")
        if mode == "partiel" and all_full:
            raise ValueError("Toutes les lignes seraient soldées : choisissez un lettrage complet.")
        codes = native_codes | {g["code"] for g in state.get("groupes", [])}
        number = state.get("compteur", 0) + 1
        while f"L{number:06d}" in codes:
            number += 1
        code = f"L{number:06d}"
        state["compteur"] = number
        state.setdefault("groupes", []).append({"id": uuid4().hex, "code": code, "mode": mode,
            "date": now, "auteur": actor, "note": note, "montant": debit,
            "compte": selector["compte"], "tiers": selector["tiers"],
            "allocations": prepared, "annulation": None})
        return f"Lettrage {mode} {code} enregistré."

    def modifier(self, operation, payload):
        if operation not in ("lettrer", "delettrer"):
            raise ValueError("Action de lettrage inconnue.")
        if not isinstance(payload, dict) or type(payload.get("revision")) is not int or type(payload.get("revision_livre")) is not int:
            raise ValueError("Révision de lettrage invalide.")
        if (payload.get("dossier") != self.managed or not isinstance(payload.get("compte"), str)
                or not payload["compte"] or not isinstance(payload.get("tiers"), str)):
            raise ValueError("Choisissez le dossier comptable actif et un compte à modifier.")
        note = self._note(payload.get("note", ""), operation == "delettrer")
        actor = nom_utilisateur(payload.get("auteur") or self._actors()[1])
        now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="microseconds")
        with self.store.connexion() as db:
            # La révision du journal et la disponibilité des lignes sont
            # vérifiées sous le même verrou que la modification du lettrage.
            db.execute("BEGIN IMMEDIATE")
            view, state, targets, native_codes = self._prepare(db, payload)
            if view["revision"] != payload["revision"] or view["revision_livre"] != payload["revision_livre"]:
                raise Conflit("Les écritures ou les lettrages ont changé. Actualisez avant de poursuivre.")
            if not view["modifiable"]:
                raise ValueError("Ce compte ou cet auxiliaire est en lecture seule ou n’est pas lettrable.")
            if operation == "lettrer":
                message = self._nouveau(payload, targets, state, view["selection"], actor, note, now, native_codes)
            else:
                id = payload.get("groupe")
                displayed = next((g for g in view["groupes"] if g["id"] == id and g["modifiable"]), None)
                group = next((g for g in state.get("groupes", []) if g["id"] == id), None)
                if not displayed or not group:
                    raise ValueError("Ce lettrage ne peut pas être annulé depuis cette vue.")
                group["annulation"] = {"date": now, "auteur": actor, "note": note}
                message = f"Lettrage {group['code']} annulé. Les montants sont de nouveau disponibles."
            self.store._ecrire(db, self.key, MODULE, self.managed, view["revision"], state)
            result = self._prepare(db, payload)[0]
            return {"message": message, **result}
