from pathlib import Path
import shutil


here = Path(__file__).resolve().parent
source = here.parent / "application"
destination = here / "src" / "gestionplus" / "core"
modules = (
    "assistant.py", "calendar_sync.py", "client_import.py", "deckcraft.py", "doc_design.py", "ebp_compat.py",
    "gridcraft.py", "model.py", "pdp.py", "qualite.py", "suite_plus.py",
    "updates.py",
    "webapp.py", "wordcraft.py", "xlsx.py",
)

destination.mkdir(parents=True, exist_ok=True)
for name in modules:
    shutil.copyfile(source / name, destination / name)
release = here.parent / "application" / "CREDITS.md"
shutil.copyfile(release, destination / release.name)
shutil.copytree(source / "web", destination / "web", dirs_exist_ok=True)
