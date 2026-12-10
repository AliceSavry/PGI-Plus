
"""Projections du moteur Risk Plus pour les rubriques Épure."""
import importlib.util
import sys
import tempfile
from pathlib import Path


# Le moteur Gestion est déjà importé sous « model ». Risk possède un autre
# module de ce nom, chargé ici depuis son propre répertoire de ressources.
_folder = Path(__file__).resolve().parents[1] / "risk-plus" / "desktop"
_spec = importlib.util.spec_from_file_location("epure_risk_model", _folder / "model.py")
risk_model = importlib.util.module_from_spec(_spec)
sys.path.insert(0,str(_folder))
try:
    _spec.loader.exec_module(risk_model)
finally:
    sys.path.remove(str(_folder))


def diagnostic(root):
    row = next((d for d in root.get("dossiers",[]) if d.get("id")==root.get("active")),None)
    if row is None:
        raise ValueError("Aucun diagnostic Risk Plus actif.")
    return risk_model.normalize_state(row.get("state") or {})


def analyser(root, vue):
    state = diagnostic(root)
    if vue == "audit-qualite":
        audit = []
        for i, question in enumerate(risk_model.QUESTIONS):
            response = state["audit"][i]
            audit.append({"index":i,"code":question["code"],"question":question["question"],
                          "theme":question["theme"],"frameworks":question["frameworks"],
                          **response,"lecture":risk_model.doc_state(response)[0]})
        return {"audit":audit,"statuses":risk_model.STATUSES}
    if vue == "matrice-risques":
        ranking = {row:i+1 for i,row in enumerate(risk_model.priority_indices(state))}
        rows = []
        for i,r in enumerate(state["risks"]):
            if not r["title"].strip() or (not state["meta"]["include_examples"] and risk_model.risk_is_example(r)):
                continue
            score = risk_model.risk_criticality(r)
            rows.append({"id":r["id"],"title":r["title"],"owner":r["owner"],
                         "score":score,"frequency":r["frequency"],"gravity":risk_model.risk_gravity(r),
                         "level":risk_model.risk_level(score)["label"],"control":r["control"],
                         "priority":ranking.get(i)})
        return {"matrix":sorted(rows,key=lambda r:r["priority"] or 999)}
    if vue == "objectifs-smart":
        return {"objectifs":[{"id":o["id"],"title":o["title"],"owner":o["owner"],
                    "deadline":o["t"]["deadline"],"status":o["status"],
                    "progress":round(100*risk_model.objective_progress(o)),
                    "health":risk_model.objective_health(o)["label"]} for o in state["objectives"]],
                "statuses":risk_model.SMART_STATUSES}
    if vue == "duerp":
        duerp = state["duerp"]
        return {"units":duerp["units"],"risks":[{**r,"score":risk_model.duerp_risk_score(r),
                    "residual":risk_model.duerp_residual_score(r),
                    "level":risk_model.duerp_level(risk_model.duerp_risk_score(r))["label"]}
                    for r in duerp["risks"]],"actions":duerp["actions"],
                "families":risk_model.DUERP_FAMILIES,"statuses":risk_model.DUERP_RISK_STATUSES,
                "action_statuses":risk_model.DUERP_ACTION_STATUSES,"action_types":risk_model.DUERP_ACTION_TYPES}
    if vue=="kanban-risk":
        return {"statuses":risk_model.ACTION_STATUSES}
    raise FileNotFoundError("Rubrique Risk Plus introuvable.")


def exporter_duerp(root):
    state = diagnostic(root)
    with tempfile.TemporaryDirectory() as temp:
        path=Path(temp)/"DUERP.html"
        risk_model.export_duerp_html(state,path=str(path))
        return path.read_bytes()

