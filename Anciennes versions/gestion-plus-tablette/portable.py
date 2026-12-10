"""Back up and restore the active Gestion Plus dossier on this device."""

import copy
import hashlib
from io import BytesIO
import json
from pathlib import Path
import shutil
import zipfile

import model


DATA_ROOT = Path(model.data_dir())
ACTIVE_FILE = DATA_ROOT / "active-dossier.json"
BACKUP_FORMAT = "comptaplus-backup"
MAX_ARCHIVE = 32 * 1024 * 1024
MAX_CONTENTS = 64 * 1024 * 1024


def active_slot():
    if not ACTIVE_FILE.exists():
        return None
    slot = json.loads(ACTIVE_FILE.read_text(encoding="utf-8"))["slot"]
    if slot not in ("a", "b"):
        raise ValueError("Le dossier actif est introuvable.")
    return slot


def slot_path(slot):
    return DATA_ROOT / f"dossier-{slot}" / "dossier.json"


def active_path():
    slot = active_slot()
    if slot is None:
        return model.data_path()
    path = slot_path(slot)
    if not path.is_file():
        raise ValueError("Le dossier actif est introuvable.")
    return str(path)


def export_backup(dossier):
    data = json.dumps(dossier.data, ensure_ascii=False).encode("utf-8")
    files = dossier.attachment_files()
    manifest = json.dumps({
        "format": BACKUP_FORMAT, "version": 1, "app": "Gestion Plus",
        "dossier_sha256": hashlib.sha256(data).hexdigest(),
        "counts": {"attachments": len(files)},
    })
    if len(files) > 5000 or len(data) + sum(Path(path).stat().st_size for _, path in files) > MAX_CONTENTS:
        raise ValueError("Le dossier dépasse la taille maximale des copies sur le web (64 Mo).")
    output = BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("dossier.json", data)
        archive.writestr("manifest.json", manifest)
        for name, path in files:
            archive.write(path, f"attachments/{name}")
    if output.tell() > MAX_ARCHIVE:
        raise ValueError("La copie compressée dépasse la limite de 32 Mo.")
    return output.getvalue()


def read_dossier(raw):
    data = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(data, dict) or not isinstance(data.get("settings"), dict):
        raise ValueError("Ce fichier ne contient pas de dossier Gestion Plus.")
    if not isinstance(data.get("partners"), list) or not isinstance(data.get("documents"), list):
        raise ValueError("Ce fichier ne contient pas de dossier Gestion Plus.")
    if data.get("version", 1) != model.DATA_VERSION:
        raise ValueError("Cette version du dossier n’est pas compatible avec Gestion Plus web.")
    return data


def read_archive(raw, attachment_root):
    with zipfile.ZipFile(BytesIO(raw)) as archive:
        entries = [entry for entry in archive.infolist() if not entry.is_dir()]
        names = {entry.filename for entry in entries}
        selected = [entry for entry in entries if entry.filename.startswith("attachments/")
                    or entry.filename in {"manifest.json", "dossier.json"}]
        if len(entries) != len(names) or len(selected) > 5002:
            raise ValueError("Cette copie contient trop de fichiers ou des noms en double.")
        if sum(entry.file_size for entry in selected) > MAX_CONTENTS:
            raise ValueError("Le dossier extrait dépasse la taille maximale de 64 Mo.")
        if not {"manifest.json", "dossier.json"} <= names:
            raise ValueError("Cette archive ne contient pas de dossier Gestion Plus.")
        manifest = json.loads(archive.read("manifest.json"))
        payload = archive.read("dossier.json")
        if (not isinstance(manifest, dict) or manifest.get("format") != BACKUP_FORMAT
                or manifest.get("dossier_sha256") != hashlib.sha256(payload).hexdigest()):
            raise ValueError("Cette copie Gestion Plus est endommagée ou son format est inconnu.")
        data = read_dossier(payload)
        for entry in selected:
            if not entry.filename.startswith("attachments/"):
                continue
            parts = entry.filename.split("/")[1:]
            if len(parts) != 2 or any(
                not part or part in (".", "..") or part.endswith(".")
                or not all(char.isalnum() or char in "-_." for char in part)
                for part in parts
            ):
                raise ValueError("Cette copie contient un nom de pièce jointe invalide.")
            target = attachment_root.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(entry) as source, target.open("xb") as destination:
                shutil.copyfileobj(source, destination)
    return data


def restore_backup(current, raw):
    if not raw or len(raw) > MAX_ARCHIVE:
        raise ValueError("Choisissez un fichier de sauvegarde de moins de 32 Mo.")
    slot = "b" if active_slot() == "a" else "a"
    destination = slot_path(slot)
    previous_slot = destination.parent
    if previous_slot.exists():
        shutil.rmtree(previous_slot)
    previous_slot.mkdir()
    candidate = copy.copy(current)
    candidate.path = str(destination)
    candidate.autosave = False
    try:
        if zipfile.is_zipfile(BytesIO(raw)):
            candidate.data = read_archive(raw, Path(candidate.attachments_root()))
        else:
            candidate.data = read_dossier(raw)
        candidate._upgrade()
        model.apply_display_settings(candidate.data["settings"])
        candidate.refresh_virtual_stock()
        candidate._apply_net_breakdown_migration()
        candidate.autosave = True
        candidate.save()
        if not destination.is_file():
            raise OSError("Impossible d’écrire le dossier restauré.")
        model._atomic_write_json(str(ACTIVE_FILE), {"slot": slot})
    except Exception:
        model.apply_display_settings(current.data["settings"])
        shutil.rmtree(previous_slot, ignore_errors=True)
        raise
    return candidate
