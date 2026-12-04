"""Rebuild tablet resources from the application's reference data."""

import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "desktop"))
import model

data = {}
for key, name in (
    ("questions", "questions.json"),
    ("scales", "scales.json"),
    ("legal", "duerp_legal.json"),
    ("lists", "workbook_lists.json"),
):
    data[key] = json.loads((root / "desktop" / "data" / name).read_text(encoding="utf-8"))
workspace = model.new_workspace()
dossier = workspace["dossiers"][0]
dossier.update(id="dos-initial", entity_id="ent-initial")
workspace["active"] = dossier["id"]
data.update(version=1, workspace=workspace)
script = "/* Généré à partir des données de référence de Risk Plus. */\nwindow.RISK_DATA = "
script += json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n"
(root / "web" / "data.js").write_text(script, encoding="utf-8", newline="\n")
