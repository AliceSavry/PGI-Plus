"""Instantané autonome compatible avec le stockage web de Compta Plus v1."""
import base64
from collections import Counter

from metier import AXE


def field(value):
    return str(value).replace("%", "%25").replace("\t", "%09").replace(
        "\n", "%0A").replace("\r", "%0D").replace("|", "%7C")


def tsv(rows):
    return "".join("\t".join(field(value) for value in row) + "\n" for row in rows)


def snapshot(key, dossier, report, entries):
    ref = f"solution-{key}"
    start, end = report["debut"], report["fin"]
    exercise = start[:4] if start[:4] == end[:4] else f"{start[:4]}-{end[:4]}"
    name = f"{dossier.company['name']} · Brouillard Solution Plus"
    sections = {p["section"]: p["code"] for p in report["projets"]}
    records = {
        "dossier": [
            ("id", ref), ("nom", name), ("exercice_courant", exercise),
            ("devise", "EUR"), ("gp_source", "Gestion Plus"),
            ("gp_entity_id", key), ("current_user", "Révision"),
        ],
        "exercices": [(exercise, start, end, "ouvert")],
        "axes": [(AXE, "Projets Solution Plus", 0, "")],
        "sections": [(AXE, p["code"], p["nom"], p["code"], 1) for p in report["projets"]],
        "projets": [(p["code"], p["nom"], "actif") for p in report["projets"]],
        "journaux": [("VE", "Ventes", "vente", 1, "", "continue"),
                     ("AC", "Achats", "achat", 1, "", "continue"),
                     ("BQ", "Banque", "banque", 1, "512000", "continue")],
        "ecritures": [],
        "lignes": [],
    }
    accounts = {}
    tiers = {}
    for entry in entries:
        if entry["blocage"]:
            continue
        source = entry["source"]
        day = entry["date"]
        journal = entry["journal"]
        ref_no = entry["reference"]
        records["ecritures"].append((
            source, "", journal, exercise, day, day, day, "", ref_no, ref_no,
            "brouillon", "Gestion Plus", {"VE":"facture", "AC":"achat", "BQ":"reglement"}[journal],
            source, "", f"{key}:{source}", 1, "", "", "", day, "", "", "",
        ))
        for index, row in enumerate(entry["lignes"], 1):
            account = row["compte"]
            analytics = ""
            partner_id = row["tiers"]
            aux_id = row.get("auxiliaire") or partner_id
            if partner_id:
                partner = dossier.partner(partner_id) or {}
                tiers[aux_id] = (aux_id, aux_id, partner.get("name", partner_id),
                                     "client" if account.startswith("411") else "fournisseur",
                                     account, "", 1, "", "", 0)
            if row["section"] in sections and account.startswith(("6", "7")):
                amount = row["debit"] - row["credit"]
                if account.startswith("7"):
                    amount = -amount
                analytics = f"{AXE}={sections[row['section']]}={amount}"
            accounts[account] = (account, account, account[0], account.startswith(("401", "411")),
                                 account.startswith(("401", "411")), account.startswith(("6", "7")), True, "")
            records["lignes"].append((f"{source}-{index}", source, index, account, aux_id,
                                      row["libelle"], row["debit"], row["credit"], row.get("tva",""),
                                      row.get("taux",0), row.get("base",0),
                                      entry["echeance"] if partner_id else "", analytics))
    records["comptes"] = [tuple(int(v) if isinstance(v,bool) else v for v in row)
                          for row in sorted(accounts.values())]
    records["tiers"] = list(tiers.values())
    database = "#COMTAPLUS 1\n" + "".join(f"[{name}]\n{tsv(rows)}" for name,rows in records.items())
    files = {
        "/compta/registry.tsv": tsv([(ref, name, "entreprise", exercise, end, "ouvert")]),
        f"/compta/dossiers/{ref}/dossier.db": database,
    }
    return {"format": "compta-plus/1", "dossiers": [
        [path, base64.b64encode(text.encode()).decode("ascii")] for path,text in files.items()
    ]}


def journaux_existants(state):
    """Projection en lecture seule du format de store.rs (dossier.db version 1)."""
    from urllib.parse import unquote

    books = []
    for path, encoded in state.get("dossiers", []):
        if not path.endswith("/dossier.db"):
            continue
        lines = base64.b64decode(encoded, validate=True).decode("utf-8").split("\n")
        if not lines or lines[0].rstrip("\r") != "#COMTAPLUS 1":
            raise ValueError("Format du dossier comptable non reconnu pour la consultation.")
        book_id = path.split("/")[-2]
        book = {"id": book_id, "nom": book_id, "courant": "", "plan_version":"", "ecritures": [],
                "comptes": [], "exercices": [], "auxiliaires":[]}
        section, postings, links, purchase_codes, tax_profiles = "", {}, {}, {}, {}
        for raw in lines[1:]:
            line = raw.rstrip("\r")
            if line.startswith("[") and line.endswith("]"):
                section = line[1:-1]
                continue
            if not line or section not in ("dossier", "ecritures", "lignes", "comptes", "exercices", "gedon_liens", "tiers", "pieces_achat", "tva_profils_comptes"):
                continue
            row = [unquote(field) for field in line.split("\t")]
            if section == "dossier" and len(row) >= 2:
                if row[0] == "nom":
                    book["nom"] = row[1]
                if row[0] == "exercice_courant":
                    book["courant"] = row[1]
                if row[0] == "plan_version":
                    book["plan_version"] = row[1]
            elif section == "exercices" and len(row) >= 4:
                book["exercices"].append({"nom":row[0],"debut":row[1],"fin":row[2],"statut":row[3]})
            elif section == "comptes" and len(row) >= 7:
                book["comptes"].append({"compte":row[0],"libelle":row[1],"classe":row[2],
                    "collectif":row[3]=="1","lettrable":row[4]=="1","analytique":row[5]=="1","actif":row[6]=="1"})
            elif section == "tiers" and len(row)>=7:
                book["auxiliaires"].append({"id":row[0],"compte":row[1],"libelle":row[2],"type":row[3],
                                            "general":row[4],"actif":row[6]=="1"})
            elif section == "ecritures" and len(row) >= 11:
                book["ecritures"].append({"id": row[0], "numero":row[1], "journal": row[2],
                    "exercice":row[3], "date": row[6],"libelle": row[8], "reference": row[9],
                    "statut": row[10],"origine":row[11] if len(row)>11 else "",
                    "document_source":row[13] if len(row)>13 else "",
                    "date_validation":row[7],"date_piece":row[5],
                    "valideur":row[21] if len(row)>21 else "",
                    "extourne_de":row[17] if len(row)>17 else "",
                    "extourne_par":row[18] if len(row)>18 else "",
                    "motif":row[22] if len(row)>22 and row[11]=="extourne" else ""})
            elif section == "tva_profils_comptes" and len(row)==4 and row[1] in ("taxe","sans-tva","non-deductible","sans-taux"):
                if row[2].isdecimal() and len(row[2])<=5:
                    tax_profiles[row[0]]={"mode":row[1],"taux":int(row[2]),"compte":row[3]}
            elif section == "pieces_achat" and len(row)==3:
                purchase_codes[row[0]]=row[2]
            elif section == "gedon_liens" and len(row)>=3:
                links.setdefault(row[0],[]).append((row[1],row[2]))
            elif section == "lignes" and len(row) >= 8:
                postings.setdefault(row[1], []).append({
                    "id":row[0],"compte": row[3], "tiers":row[4],"libelle": row[5], "debit": int(row[6]), "credit": int(row[7])})
        for compte in book["comptes"]:
            compte["profil_tva"]=tax_profiles.get(compte["compte"])
        ids=Counter(row["id"] for row in book["auxiliaires"])
        book["auxiliaires"]=[a for a in book["auxiliaires"] if a["id"] and ids[a["id"]]==1]
        for entry in book["ecritures"]:
            entry["lignes"] = postings.get(entry["id"], [])
            if entry["id"] in purchase_codes:
                entry["numero_piece_achat"] = purchase_codes[entry["id"]]
            pins=links.get(entry["id"],[])
            entry["gedon_pieces"]=[ref for ref,_ in pins]
            entry["gedon_import"]=next((ref for ref,nature in pins if nature=="facture"),"")
        books.append(book)
    return books
