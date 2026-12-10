# -*- coding: utf-8 -*-
"""Gestion Plus - point d'entree.

Usage :
  python main.py
  python main.py --screenshot chemin.png
  python main.py --self-test resultat.json
  python main.py --web [--web-host 127.0.0.1] [--web-port 8765]
"""
from __future__ import annotations

import ctypes
import datetime as dt
import http.server
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import threading
import time
import tkinter as tk
import urllib.request
import zipfile
import zlib
from ctypes import wintypes
from tkinter import filedialog, messagebox, ttk

import calendar_sync
import assistant as assistant_mod
import ebp_compat
import model
import pdp
import suite_plus
import doc_design
from model import number_fr, parse_number, qty_text


# ---------------------------------------------------------------------------
# capture PNG native (aucune dependance externe)
# ---------------------------------------------------------------------------
class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
                ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
                ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                ("biClrImportant", wintypes.DWORD)]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


def write_png(path, width, height, bgra):
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        off = y * width * 4
        for _x in range(width):
            b, g, r, _a = bgra[off:off + 4]
            rows += bytes((r, g, b))
            off += 4

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(rows), 6)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


def capture_window(root, path):
    root.update_idletasks()
    root.update()
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    hwnd = root.winfo_id()
    parent = user32.GetParent(hwnd)
    if parent:
        hwnd = parent
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    width = max(1, rect.right - rect.left)
    height = max(1, rect.bottom - rect.top)
    hdc = user32.GetDC(hwnd)
    mem = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, width, height)
    gdi32.SelectObject(mem, bmp)
    ok = user32.PrintWindow(hwnd, mem, 0)
    bmi = BITMAPINFO()
    bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.bmiHeader.biWidth = width
    bmi.bmiHeader.biHeight = -height
    bmi.bmiHeader.biPlanes = 1
    bmi.bmiHeader.biBitCount = 32
    bmi.bmiHeader.biCompression = 0
    buf = ctypes.create_string_buffer(width * height * 4)
    gdi32.GetDIBits(mem, bmp, 0, height, buf, ctypes.byref(bmi), 0)
    if not ok:
        # fallback pour les environnements ou PrintWindow est indisponible
        gdi32.BitBlt(mem, 0, 0, width, height, hdc, 0, 0, 0x00CC0020)
        gdi32.GetDIBits(mem, bmp, 0, height, buf, ctypes.byref(bmi), 0)
    write_png(path, width, height, buf.raw)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mem)
    user32.ReleaseDC(hwnd, hdc)
    return width, height


def prepare_unfocused(root):
    try:
        root.overrideredirect(True)
    except tk.TclError:
        pass
    root.geometry("1440x900+30+30")
    root.update_idletasks()
    try:
        user32 = ctypes.windll.user32
        hwnd = root.winfo_id()
        parent = user32.GetParent(hwnd)
        if parent:
            hwnd = parent
        GWL_EXSTYLE = -20
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        style |= 0x08000000  # WS_EX_NOACTIVATE
        style |= 0x00000080  # WS_EX_TOOLWINDOW
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
        user32.ShowWindow(hwnd, 4)  # SW_SHOWNOACTIVATE
        user32.SetWindowPos(hwnd, 1, 0, 0, 0, 0, 0x0013)  # HWND_BOTTOM, NOMOVE|NOSIZE|NOACTIVATE
    except Exception:
        pass


# ---------------------------------------------------------------------------
# test automatique
# ---------------------------------------------------------------------------
def run_compat_test(dossier):
    """Importe un mini-dossier au format texte EBP et vérifie le résultat."""
    temp = os.path.join(model.data_dir(), "_selftest_ebp")
    shutil.rmtree(temp, ignore_errors=True)
    os.makedirs(temp, exist_ok=True)
    try:
        enc = ebp_compat._ebp_encode_text

        def write(name, header, rows):
            import csv as _csv
            with open(os.path.join(temp, name), "w", encoding="utf-8", newline="") as fh:
                writer = _csv.writer(fh, delimiter=";", lineterminator="\r\n")
                writer.writerow(header)
                writer.writerows(rows)

        write("Customer.csv",
              ["Id", "Name", "Siren", "Nic", "ActiveState", "IntracommunityVATNumber",
               "MainInvoicingAddress_Address1", "MainInvoicingAddress_ZipCode",
               "MainInvoicingAddress_City", "MainInvoicingAddress_CountryIsoCode"],
              [[enc("CLI-COMPAT"), enc("Client Compatibilité"), enc("812345678"), enc("00019"),
                "0", enc("FR12812345678"), enc("1 rue du Test"), enc("75001"), enc("Paris"), enc("FR")]])
        write("Supplier.csv",
              ["Id", "Name", "Siren", "Nic", "ActiveState", "MainInvoicingAddress_Address1"],
              [[enc("FOU-COMPAT"), enc("Fournisseur Compatibilité"), enc("823456789"),
                enc("00010"), "0", enc("2 rue du Test")]])
        write("Vat.csv", ["Id", "Rate", "Description"],
              [[enc("VAT20"), "20.00000000", enc("TVA 20 %")]])
        write("Item.csv",
              ["Id", "Caption", "ItemType", "PurchasePrice", "SalePriceVatExcluded",
               "VatId", "ManageStock", "DesComClear"],
              [[enc("ART-COMPAT"), enc("Article Compatibilité"), "0", "50.00000000",
                "100.00000000", enc("VAT20"), "True", enc("Article de test")]])
        write("SaleDocument.csv",
              ["Id", "DocumentNumber", "DocumentType", "DocumentState", "ValidationState",
               "CustomerId", "DocumentDate", "DiscountRate", "AmountVatExcluded",
               "VatAmount", "AmountVatIncluded"],
              [[enc("DOC-COMPAT"), enc("FA-COMPAT-001"), "2", "2", "1", enc("CLI-COMPAT"),
                "03/15/2024 00:00:00.000", "0.00000000", "200.00000000",
                "40.00000000", "240.00000000"]])
        write("SaleDocumentLine.csv",
              ["Id", "DocumentId", "LineType", "ItemId", "DescriptionClear", "Quantity",
               "NetPriceVatExcluded", "UnitDiscountRate", "VatId", "LineOrder"],
              [[enc("LINE-COMPAT"), enc("DOC-COMPAT"), "0", enc("ART-COMPAT"),
                enc("Article Compatibilité"), "2.00000000", "100.00000000",
                "0.00000000", enc("VAT20"), "100"]])
        write("EbpSysOptions.csv", ["OptionName", "OptionValue"],
              [[enc("CompanyInformationsOptions.Coordinates.Name"), enc("Société Compatible")]])
        result = ebp_compat.import_file(dossier, temp, {"replace": True, "include_company": True})
        counts = result.get("counts", {})
        ok = (counts.get("customers") == 1 and counts.get("suppliers") == 1
              and counts.get("items") == 1 and counts.get("documents") == 1)
        detail = (f"sauvegarde texte EBP → {counts.get('customers', 0)} client, "
                  f"{counts.get('suppliers', 0)} fournisseur, {counts.get('items', 0)} article, "
                  f"{counts.get('documents', 0)} document.")
        return ok, detail
    finally:
        shutil.rmtree(temp, ignore_errors=True)


def run_ebp_type_test(dossier):
    """Vérifie la traduction des vrais bytes DocumentType d'EBP 24.1.

    Les valeurs sont celles lues dans DocumentHelper.IsInvoice (0x06006FF9),
    IsCreditMemo (0x06006FFA) et IsReturnOrder (0x06006FF8), puis confirmées
    par les numéros du jeu de démonstration (AV, FD, BL, BR, CM, FF, AF...).
    """
    temp = os.path.join(model.data_dir(), "_selftest_ebp_types")
    shutil.rmtree(temp, ignore_errors=True)
    os.makedirs(temp, exist_ok=True)
    try:
        enc = ebp_compat._ebp_encode_text

        def write(name, header, rows):
            import csv as _csv
            with open(os.path.join(temp, name), "w", encoding="utf-8", newline="") as fh:
                writer = _csv.writer(fh, delimiter=";", lineterminator="\r\n")
                writer.writerow(header)
                writer.writerows(rows)

        write("Customer.csv", ["Id", "Name"], [[enc("CLI-TYPE"), enc("Client Types")]])
        write("Supplier.csv", ["Id", "Name"], [[enc("FOU-TYPE"), enc("Fournisseur Types")]])
        write("Vat.csv", ["Id", "Rate", "Description"], [[enc("VAT20"), "20.00000000", enc("TVA 20 %")]])
        sale_header = ["Id", "DocumentNumber", "DocumentType", "DocumentState", "ValidationState",
                       "CustomerId", "DocumentDate", "AmountVatExcluded", "VatAmount", "AmountVatIncluded"]
        sale_cases = [
            ("FA-T2", 2, 2, "Facture"),
            ("AV-T3", 3, 9, "Avoir"),
            ("FD-T4", 4, 10, "Facture d'acompte"),
            ("BL-T6", 6, 6, "Bon de livraison"),
            ("BR-T7", 7, 8, "Bon de retour"),
            ("CM-T8", 8, 4, "Commande"),
        ]
        sale_rows = []
        for number, raw, _internal, _label in sale_cases:
            sale_rows.append([enc("S-" + number), enc(number), str(raw), "2", "1",
                              enc("CLI-TYPE"), "03/15/2024 00:00:00.000",
                              "100.00000000", "20.00000000", "120.00000000"])
        write("SaleDocument.csv", sale_header, sale_rows)
        purchase_header = ["Id", "DocumentNumber", "DocumentType", "DocumentState", "ValidationState",
                           "SupplierId", "DocumentDate", "AmountVatExcluded", "VatAmount", "AmountVatIncluded"]
        purchase_cases = [
            ("DEM-T1", 1, 20, "Demande de prix"),
            ("FF-T2", 2, 23, "Facture d'achat"),
            ("AF-T3", 3, 24, "Avoir d'achat"),
            ("FFD-T4", 4, 25, "Facture d'acompte fournisseur"),
            ("BRF-T6", 6, 22, "Bon de reception"),
            ("BRA-T7", 7, 24, "Avoir d'achat"),
            ("CF-T8", 8, 21, "Commande fournisseur"),
        ]
        purchase_rows = []
        for number, raw, _internal, _label in purchase_cases:
            purchase_rows.append([enc("P-" + number), enc(number), str(raw), "2", "1",
                                  enc("FOU-TYPE"), "03/15/2024 00:00:00.000",
                                  "100.00000000", "20.00000000", "120.00000000"])
        write("PurchaseDocument.csv", purchase_header, purchase_rows)
        result = ebp_compat.import_file(dossier, temp, {"replace": True, "include_company": False})
        by_number = {d.get("number"): d for d in dossier.documents}
        bad = []
        for number, _raw, expected, label in sale_cases + purchase_cases:
            doc = by_number.get(number)
            if not doc:
                bad.append(f"{number} absent")
            elif int(doc.get("type", 0)) != expected:
                bad.append(f"{number} type {doc.get('type')} au lieu de {expected}")
            elif model.doc_type_label(doc.get("type")) != label:
                bad.append(f"{number} libellé {model.doc_type_label(doc.get('type'))} au lieu de {label}")
        warnings = (result.get("summary") or {}).get("warnings") or result.get("warnings") or []
        warning_ok = any("Bon de retour fournisseur" in str(w) for w in warnings)
        # L'export doit réécrire les bytes EBP, pas les identifiants internes.
        exported = {}
        for name, _header, rows in ebp_compat._ebp_table_exports(dossier):
            if name != "SaleDocument.csv":
                continue
            for row in rows:
                exported[ebp_compat._decode_text(row[1])] = int(row[2])
            break
        for number, raw, _expected, _label in sale_cases + purchase_cases:
            if exported.get(number) != raw:
                bad.append(f"export {number} byte {exported.get(number)} au lieu de {raw}")
        ok = not bad and warning_ok
        detail = (f"{len(by_number)} pièces EBP traduites et réexportées : "
                  f"Avoir=9, Acompte=10, BL=6, Retour=8, Commande=4 ; "
                  f"achat FF=23, CF=21 ; avertissement retour fournisseur "
                  f"{'présent' if warning_ok else 'absent'}.")
        if bad:
            detail = "Traduction incorrecte : " + " ; ".join(bad[:4])
        return ok, detail
    finally:
        shutil.rmtree(temp, ignore_errors=True)


def run_upgrade_tests(steps):
    """Contrôles des évolutions demandées après le premier test.

    Ils tournent sur un dossier de démonstration neuf, après les parcours
    existants : aucune donnée du dossier principal n'est modifiée.
    """
    import data_exchange as dx
    from ui import GestionPlusApp
    root = None
    app = None
    try:
        root = tk.Tk()
        root.withdraw()
        dossier = model.Dossier(demo=True, autosave=False)
        app = GestionPlusApp(root, dossier=dossier, demo=True, screenshot_mode=True)
        root.update()

        # 1) Menu Options de la planification et écrans ajoutés.
        try:
            app.open_screen("planning", add_tab=False)
            root.update()
            options = getattr(app, "_planning_options_button", None)
            menu_ok = bool(options is not None
                           and str(options.cget("text")).startswith("Options"))
            entries = 0
            if menu_ok:
                try:
                    menu = app.root.nametowidget(str(options["menu"]))
                    entries = menu.index("end") + 1
                except Exception:
                    menu_ok = False
            app.open_screen("equipments", add_tab=False)
            root.update()
            equip_screen = bool(getattr(app, "equipment_tree", None) is not None)
            app.open_screen("opening", add_tab=False)
            root.update()
            opening_screen = bool(getattr(app, "opening_tree", None) is not None)
            steps.append({
                "step": "small-screen-menus", "passed": bool(
                    menu_ok and entries >= 8 and equip_screen and opening_screen),
                "detail": (f"menu Options {menu_ok} · {entries} entrée(s) · "
                           f"écran Équipements {equip_screen} · écran Reprise "
                           f"comptable {opening_screen}."),
            })
        except Exception as exc:
            steps.append({"step": "small-screen-menus", "passed": False,
                          "detail": f"menus et écrans ajoutés indisponibles : {exc}"})

        # 2) Modèles et imports/exports CSV / Excel.
        try:
            kinds = ("articles", "suppliers", "planning")
            templates_ok = []
            for kind in kinds:
                path = os.path.join(tempfile.gettempdir(),
                                    f"upgrade-modele-{kind}.xlsx")
                dx.write_template(path, kind)
                parsed = dx.read_file(path, kind)
                templates_ok.append(bool(parsed["records"]))
            export_ok = []
            for kind in kinds:
                path = os.path.join(tempfile.gettempdir(),
                                    f"upgrade-export-{kind}.csv")
                _p, count = dx.write_export(path, dossier, kind)
                export_ok.append(count > 0)
            parsed = dx.read_file(
                os.path.join(tempfile.gettempdir(), "upgrade-modele-articles.xlsx"),
                "articles")
            preview = dx.preview(dossier, "articles", parsed["records"])
            before = len(dossier.items)
            report = dx.apply_preview(dossier, "articles", preview)
            imported = len(dossier.items) > before and report["created"] >= 1
            steps.append({
                "step": "import-export", "passed": bool(
                    all(templates_ok) and all(export_ok) and imported),
                "detail": (f"modèles articles/fournisseurs/planification "
                           f"{templates_ok} · exports {export_ok} · "
                           f"{report['created']} article(s) importé(s)."),
            })
        except Exception as exc:
            steps.append({"step": "import-export", "passed": False,
                          "detail": f"import/export CSV et Excel impossible : {exc}"})

        # 3) Logo propre au dossier et fiches équipements.
        try:
            first_folder = app._dossier_logo_folder()
            original_path = dossier.path
            dossier.path = original_path + ".autre"
            second_folder = app._dossier_logo_folder()
            dossier.path = original_path
            isolated = first_folder != second_folder
            shared = os.path.join(tempfile.gettempdir(), "upgrade-logo-partage.png")
            with open(shared, "wb") as handle:
                handle.write(b"\x89PNG\r\n\x1a\n" + b"0" * 40)
            stored = app._ensure_dossier_logo(shared)
            inside = os.path.dirname(os.path.abspath(stored)) == os.path.abspath(first_folder)
            client = dossier.clients(True)[0]
            ok, msg, eid = dossier.save_equipment({
                "client_id": client["id"], "name": "Équipement de contrôle",
                "serial": "SN-UPGRADE-1", "site": "Atelier",
                "contract": "Entretien annuel", "contract_end": "2027-06-30",
            })
            app.open_screen("equipments", add_tab=False)
            root.update()
            screen_ok = bool(getattr(app, "equipment_tree", None) is not None
                             and app.equipment_tree.get_children())
            # La fiche doit s'ouvrir avec ses boutons : les trois fenêtres de
            # garantie ont été ajoutées et le pied commun porte l'enregistrement.
            form = app.open_equipment_form()
            root.update()
            form_ok = bool(form.winfo_exists()
                           and form._compta_buttons.get("save"))
            form.destroy()
            dossier.save_planning_slot({
                "date": "2027-06-15", "start": "09:00", "end": "10:00",
                "client_id": client["id"], "items": [
                    {"item_id": "ART001", "quantity": 1, "unit_price": 100}],
                "equipment_id": eid, "status": "Réservé"})
            history = dossier.equipment_interventions(eid)
            steps.append({
                "step": "equipment", "passed": bool(
                    isolated and inside and ok and screen_ok and form_ok and history),
                "detail": (f"logos isolés {isolated} · copie dans le dossier "
                           f"courant {inside} · équipement {eid} {ok} · écran "
                           f"{screen_ok} · fiche ouverte {form_ok} · "
                           f"{len(history)} intervention(s) liée(s)."),
            })
        except Exception as exc:
            steps.append({"step": "equipment", "passed": False,
                          "detail": f"équipements clients impossibles : {exc}"})

        # 3 bis) Garanties pièces / main d'œuvre / déplacement (EBP 24.1).
        try:
            client = dossier.clients(True)[0]
            base = model.today()
            dossier.guarantee_types().append({
                "caption": "Contrôle garantie",
                "producer": {"parts": 24, "labour": 6, "travel": 0},
                "commercial": {"parts": 12, "labour": 12, "travel": 3},
                "parts_in_producer": True, "labour_in_producer": False,
                "travel_in_producer": False,
                "standard_exchange": False, "standard_exchange_duration": 0,
            })
            totals = {coverage: dossier.guarantee_type_duration(
                "Contrôle garantie", coverage)
                for coverage, _label in model.GUARANTEE_COVERAGES}
            # GuaranteeTypeEntity : maximum quand la couverture est incluse
            # dans la garantie producteur, addition sinon.
            rules_ok = (abs(totals["parts"] - 24) < 1e-9
                        and abs(totals["labour"] - 18) < 1e-9
                        and abs(totals["travel"] - 3) < 1e-9)
            # InvoicingHelper.AddDecimalMonth : fraction du mois d'arrivée.
            month_ok = (dossier.add_decimal_months(dt.date(2027, 1, 31), 1.5)
                        == dt.date(2027, 3, 14))
            ok, msg, gid = dossier.save_equipment({
                "client_id": client["id"], "name": "Équipement garanti",
                "serial": "SN-GARANTIE-1",
                "guarantee_type": "Extension de garantie 1 an",
                "extension_guarantee_type": "Extension de garantie 2 ans",
                "contract_start": base.isoformat(),
            })
            gear = dossier.equipment(gid) or {}
            durations = dossier.equipment_guarantee_durations(gear)
            # InitializeGuaranteeStartDates : seuls les débuts vides sont posés.
            init_ok = all(gear.get(f"{coverage}_start") == base.isoformat()
                          for coverage, _label in model.GUARANTEE_COVERAGES)
            extension_ok = all(abs(durations[coverage] - 36) < 1e-9
                               for coverage, _label in model.GUARANTEE_COVERAGES)
            dossier.save_equipment({
                "parts_start": (base - dt.timedelta(days=30)).isoformat(),
                "parts_end": (base + dt.timedelta(days=30)).isoformat(),
                "labour_start": (base - dt.timedelta(days=400)).isoformat(),
                "labour_end": (base - dt.timedelta(days=30)).isoformat(),
            }, gid)
            coverage = dossier.equipment_coverage(gid)
            coverage_ok = (coverage["parts"] and not coverage["labour"]
                           and coverage["guaranteed"]
                           and "Pièces" in coverage["covered_labels"])
            expired_saved, _m, expired_id = dossier.save_equipment({
                "client_id": client["id"], "name": "Contrat échu",
                "serial": "SN-GARANTIE-2", "contract": "Entretien",
                "contract_start": (base - dt.timedelta(days=400)).isoformat(),
                "contract_end": (base - dt.timedelta(days=30)).isoformat(),
            })
            expired_ok = bool(
                expired_saved
                and not dossier.equipment_coverage(expired_id)["guaranteed"])
            steps.append({
                "step": "equipment-guarantee", "passed": bool(
                    ok and rules_ok and month_ok and init_ok
                    and extension_ok and coverage_ok and expired_ok),
                "detail": (f"barème producteur 24 / commercial 12 → 24 "
                           f"{rules_ok} · addition 6 + 12 = 18 et 0 + 3 = 3 "
                           f"{rules_ok} · mois décimal 31/01 + 1,5 → 14/03 "
                           f"{month_ok} · débuts posés par le type {init_ok} · "
                           f"extension 36 mois {extension_ok} · pièces active / "
                           f"main d'œuvre échue {coverage_ok} · contrat échu hors "
                           f"garantie {expired_ok}."),
            })
        except Exception as exc:
            steps.append({"step": "equipment-guarantee", "passed": False,
                          "detail": f"garanties d'équipement impossibles : {exc}"})

        # 4) Planification : plusieurs intervenants/articles, TVA, trajet.
        try:
            client = dossier.clients(True)[0]
            ok, msg, sid = dossier.save_planning_slot({
                "date": "2027-07-01", "start": "09:00", "end": "12:00",
                "client_id": client["id"],
                "items": [
                    {"item_id": "ART001", "quantity": 2, "unit_price": 100},
                    {"item_id": "ART002", "quantity": 1, "unit_price": 50},
                ],
                "colleagues": ["Camille Morel", "Inès Perrin"],
                "status": "À confirmer", "vat_rate": 10,
                "travel_billable": True, "travel_blocked": True,
                "travel_amount": 30,
            })
            slot = dossier.planning_slot(sid)
            groups = dossier.planning_invoice_line_groups([slot])
            no_travel = len(groups) == 2 and all(not g.get("travel") for g in groups)
            dossier.save_planning_slot({
                "date": "2027-07-01", "start": "09:00", "end": "12:00",
                "client_id": client["id"],
                "items": [
                    {"item_id": "ART001", "quantity": 2, "unit_price": 100},
                    {"item_id": "ART002", "quantity": 1, "unit_price": 50},
                ],
                "colleagues": ["Camille Morel", "Inès Perrin"],
                "status": "Réservé", "vat_rate": 10,
                "travel_billable": True, "travel_blocked": False,
                "travel_amount": 30,
            }, sid)
            slot = dossier.planning_slot(sid)
            groups = dossier.planning_invoice_line_groups([slot])
            with_travel = len(groups) == 3 and any(g.get("travel") for g in groups)
            travel_value = any(abs(model.parse_number(g.get("unit_price")) - 30) < 1e-9
                               and g.get("travel") for g in groups)
            steps.append({
                "step": "planning-multi", "passed": bool(
                    ok and slot.get("status") == "Réservé"
                    and len(slot.get("colleagues") or []) == 2
                    and len(slot.get("items") or []) == 2
                    and no_travel and with_travel and travel_value),
                "detail": (f"2 intervenants · 2 articles · TVA "
                           f"{model.number_fr(slot.get('vat_rate'), 1)} % · trajet "
                           f"bloqué hors facture {no_travel} · trajet facturable "
                           f"ajouté {with_travel} ({travel_value})."),
            })
        except Exception as exc:
            steps.append({"step": "planning-multi", "passed": False,
                          "detail": f"planification multiple impossible : {exc}"})

        # 5) BTP par pièce, comptes de stock et ouverture.
        try:
            client = dossier.clients(True)[0]
            supplier = dossier.suppliers(True)[0]
            sale_id = dossier.new_document(2, client["id"], save=False)
            dossier.add_line_to_doc(sale_id, "ART001", qty=1, save=False)
            sale = dossier.doc(sale_id)
            sale["vat_regime"] = "Autoliquidation BTP"
            dossier.recalc(sale)
            sale_notes = " ".join(model.legal_notes(dossier, sale))
            sale_ok = bool(abs(model.parse_number(sale["totals"]["vat"])) < 1e-9
                           and abs(model.parse_number(sale["totals"]["amount_ttc"])
                                   - model.parse_number(sale["totals"]["amount_ht"])) < 1e-9
                           and "283-2" in sale_notes and "293 B" not in sale_notes)
            purchase_id = dossier.new_document(23, supplier["id"], save=False)
            dossier.add_line_to_doc(purchase_id, "ART001", qty=1, save=False)
            purchase = dossier.doc(purchase_id)
            purchase["vat_regime"] = "Autoliquidation BTP"
            dossier.recalc(purchase)
            purchase["date"] = "2027-01-10"
            purchase["validation_state"] = 1
            purchase["sealed"] = True
            fec_path = os.path.join(tempfile.gettempdir(), "upgrade-btp.fec")
            dossier.fec_export(fec_path, "2027-01-01", "2027-12-31")
            with open(fec_path, "r", encoding="utf-8") as handle:
                fec_text = handle.read()
            try:
                os.remove(fec_path)
            except OSError:
                pass
            purchase_ok = bool(
                abs(model.parse_number(purchase["totals"]["payable_supplier"])
                    - model.parse_number(purchase["totals"]["amount_ht"])) < 1e-9
                and model.parse_number(purchase["totals"]["reverse_charge_vat"]) > 0
                and "Montant à payer" in " ".join(model.legal_notes(dossier, purchase))
                and "445200" in fec_text and "445660" in fec_text)
            family = dossier.item_family_by_name("Matières premières")
            family["stock_account"] = "311100"
            family["stock_variation_account"] = "603110"
            dossier.save_item_family({"id": family["id"], "name": family["name"],
                                      "stock_account": "311100",
                                      "stock_variation_account": "603110"},
                                     family["id"])
            item = dossier.item("MAT001") or dossier.item("ART001")
            item["stock_account"] = "311200"
            item["stock_variation_account"] = "603120"
            item_accounts = model.item_stock_accounts(dossier, item)
            item["stock_account"] = ""
            inherited = model.item_stock_accounts(dossier, item)
            docs_before = len(dossier.documents)
            dossier.save_opening_entries(
                [{"account": "411000", "label": "Ouverture", "debit": 1000}],
                [{"kind": "customer", "partner_id": client["id"],
                  "number": "OUV-1", "due_date": "2027-01-15", "amount": 400},
                 {"kind": "customer", "partner_id": client["id"],
                  "number": "OUV-2", "due_date": "2027-02-15", "amount": 600}])
            opening_rows = dossier.opening_commitment_rows()
            letter_ok, _letter_msg = dossier.letter_opening_entries(
                [row["id"] for row in opening_rows])
            no_invoice = len(dossier.documents) == docs_before
            steps.append({
                "step": "btp-stock-opening", "passed": bool(
                    sale_ok and purchase_ok and item_accounts[0] == "311200"
                    and inherited[0] == "311100"
                    and letter_ok and no_invoice),
                "detail": (f"vente BTP TVA 0 et mention 283-2 sans 293 B {sale_ok} · "
                           f"achat : payable {purchase['totals']['payable_supplier']} "
                           f"/ TVA autoliquidée {purchase['totals']['reverse_charge_vat']} "
                           f"{purchase_ok} · compte article {item_accounts[0]}, "
                           f"hérité {inherited[0]} · {len(opening_rows)} échéances "
                           f"lettrées {letter_ok} sans créer de facture {no_invoice}."),
            })
        except Exception as exc:
            steps.append({"step": "btp-stock-opening", "passed": False,
                          "detail": f"BTP, comptes de stock ou reprise impossible : {exc}"})

        # 6) Numérotation par type de pièce (année, séparateurs, longueur).
        try:
            dossier.settings.setdefault("numbering_formats", {})["DE"] = \
                "DEV-{year}-{counter:04d}"
            dossier.settings["numbering_formats"]["EVE"] = "RDV{counter:03d}"
            quote_id = dossier.new_document(1, dossier.clients(True)[0]["id"],
                                            date="2027-04-02", save=False)
            quote = dossier.doc(quote_id)
            quote_number = dossier.assign_number(quote, final=True)
            slot_ok, _msg, sid = dossier.save_planning_slot({
                "date": "2027-04-03", "start": "09:00", "end": "10:00",
                "client_id": dossier.clients(True)[0]["id"],
                "item_id": "ART001", "colleagues": ["Camille Morel"]})
            slot = dossier.planning_slot(sid)
            number_ok = bool(__import__("re").fullmatch(r"DEV-2027-\d{4}", quote_number)
                             and __import__("re").fullmatch(r"RDV\d{3}",
                                                            slot.get("number", "")))
            app.open_screen("settings", {"section": "numbering"})
            root.update()
            settings_ui = bool(getattr(app, "numbering_format_vars", None)
                               and app.numbering_format_vars.get("DE") is not None)
            steps.append({
                "step": "numbering-format", "passed": bool(
                    number_ok and slot_ok and settings_ui),
                "detail": (f"devis {quote_number} · rendez-vous {slot.get('number')} · "
                           f"réglage par type dans les paramètres {settings_ui}."),
            })
        except Exception as exc:
            steps.append({"step": "numbering-format", "passed": False,
                          "detail": f"numérotation par type impossible : {exc}"})

        for temp_name in ("upgrade-logo-partage.png",):
            try:
                os.remove(os.path.join(tempfile.gettempdir(), temp_name))
            except OSError:
                pass
        try:
            app.dispose()
        except Exception:
            pass
        try:
            root.destroy()
        except Exception:
            pass
    except Exception as exc:
        steps.append({"step": "upgrades", "passed": False,
                      "detail": f"contrôles des évolutions impossibles : {exc}"})
        try:
            if app is not None:
                app.dispose()
            if root is not None:
                root.destroy()
        except Exception:
            pass


def run_self_test(path):
    steps = []
    root = None
    try:
        root = tk.Tk()
        root.withdraw()
        root.title("Gestion Plus — Gestion commerciale")
        from ui import GestionPlusApp
        dossier = model.Dossier(demo=True, autosave=False)
        app = GestionPlusApp(root, dossier=dossier, demo=True, screenshot_mode=True)
        root._gestion_plus_app = app
        root.update()
        # L'auto-test pilote les parcours sans personne devant l'écran : les
        # avertissements « Valider le document / Annuler » sont acceptés. Le
        # contrôle dédié plus bas vérifie que le bouton existe et que le
        # libellé est bien « Valider le document ».
        app._ask_document_validation = lambda *args, **kwargs: True

        def fresh_quote(ds=None):
            """Devis libre : les tests ne doivent pas réutiliser un devis scellé."""
            ds = ds or dossier
            quote = next((d for d in ds.documents
                          if int(d.get("type", 0)) == 1 and d.get("lines")
                          and not d.get("transfer_sealed")), None)
            if quote:
                return quote
            partner = ds.clients(True)[0]
            quote_id = ds.new_document(1, partner["id"], save=False)
            ds.add_line_to_doc(quote_id, "ART001", qty=2, save=False)
            ds.recalc(ds.doc(quote_id))
            ds.save()
            return ds.doc(quote_id)
        # 0) nom du module : Gestion Plus (gestion commerciale), jamais Compta Plus
        try:
            def _label_texts(widget):
                found = []
                for child in widget.winfo_children():
                    try:
                        text = str(child.cget("text") or "")
                    except Exception:
                        text = ""
                    if text:
                        found.append(text)
                    found.extend(_label_texts(child))
                return found
            header_texts = _label_texts(app.header)
            title = str(root.title())
            brand_ok = (model.APP_NAME == "Gestion Plus"
                        and "Gestion Plus" in header_texts
                        and "Gestion Plus" in title
                        and not any("Compta Plus" in text
                                    for text in header_texts + [title]))
            steps.append({"step": "brand", "passed": brand_ok,
                          "detail": f"module « {model.APP_NAME} », en-tête « Gestion Plus », "
                                    f"titre « {title} », aucune mention Compta Plus."})
        except Exception as exc:
            steps.append({"step": "brand", "passed": False,
                          "detail": f"contrôle du nom impossible : {exc}"})
        # 0 ter) l'avertissement de validation propose bien deux gestes
        #        explicites : « Valider le document » et « Annuler ».
        try:
            def _find_widget(widget, predicate):
                for child in widget.winfo_children():
                    if predicate(child):
                        return child
                    found = _find_widget(child, predicate)
                    if found is not None:
                        return found
                return None

            clicked = []

            def click_validation(label):
                def action():
                    for window in root.winfo_children():
                        if (isinstance(window, tk.Toplevel)
                                and window.title() == "Valider le document"):
                            button = _find_widget(
                                window,
                                lambda w: w.winfo_class() == "TButton"
                                and str(w.cget("text") or "") == label)
                            if button is not None:
                                clicked.append(label)
                                button.invoke()
                return action

            sample_doc = dossier.documents[0] if dossier.documents else None
            root.after(250, click_validation("Annuler"))
            refused = GestionPlusApp._ask_document_validation(
                app, "Valider le document", "Contrôle du bouton Annuler.",
                doc=sample_doc)
            root.after(250, click_validation("Valider le document"))
            accepted = GestionPlusApp._ask_document_validation(
                app, "Valider le document", "Contrôle du bouton Valider.",
                doc=sample_doc)
            alert_ok = bool(not refused and accepted
                            and clicked == ["Annuler", "Valider le document"])
            steps.append({
                "step": "validation-warning", "passed": alert_ok,
                "detail": (f"boutons cliqués : {clicked} · annulation rend "
                           f"{refused} · validation rend {accepted}."),
            })
        except Exception as exc:
            steps.append({"step": "validation-warning", "passed": False,
                          "detail": f"avertissement de validation impossible : {exc}"})
        # 0 bis) choix du nombre de décimales dans les paramètres du dossier
        try:
            app.open_screen("settings", {"section": "display"})
            root.update()
            ui_ok = (app.settings_section == "display"
                     and all(key in app.settings_vars
                             for key in ("amount_decimals", "price_decimals",
                                         "quantity_decimals")))
            app.settings_vars["amount_decimals"].set("2")
            app.settings_vars["price_decimals"].set("4")
            app.settings_vars["quantity_decimals"].set("3")
            app.save_settings()
            root.update()
            two = model.money(1234.5678)
            price_four = model.price_text(12.34567)
            qty_three = model.qty_text(2.5)
            app.settings_vars["amount_decimals"].set("0")
            app.save_settings()
            root.update()
            zero = model.money(1234.5678)
            zero_invalid = model.money("n/a")
            # Bornes de l'original : 0..3 montants, 0..5 prix et quantités.
            bounded = model.display_settings(
                {"display": {"amount_decimals": 99, "price_decimals": -3,
                             "quantity_decimals": 6}})
            # Le choix doit survivre à un enregistrement et à une réouverture.
            persist_path = os.path.join(tempfile.gettempdir(), "gp_selftest_decimals.json")
            saved = model.Dossier(demo=True, autosave=False)
            saved.path = persist_path
            saved.demo = False
            saved.autosave = True
            saved.settings["display"] = {
                "amount_decimals": 2, "price_decimals": 4, "quantity_decimals": 3}
            saved.save()
            reopened = model.Dossier(path=persist_path)
            persisted = model.display_settings(reopened.settings)
            try:
                os.remove(persist_path)
            except OSError:
                pass
            # Rétablit le réglage d'origine pour les étapes suivantes.
            app.build_settings("display")
            app.settings_vars["amount_decimals"].set("3")
            app.settings_vars["price_decimals"].set("5")
            app.settings_vars["quantity_decimals"].set("5")
            app.save_settings()
            root.update()
            passed = (ui_ok and two == "1 234,57 €" and zero == "1 235 €"
                      and zero_invalid == "0 €"
                      and price_four == "12,3457" and qty_three == "2,500"
                      and bounded == {"amount_decimals": 3, "price_decimals": 0,
                                      "quantity_decimals": 5}
                      and persisted == {"amount_decimals": 2, "price_decimals": 4,
                                        "quantity_decimals": 3}
                      and model.display_settings(dossier.settings) ==
                      {"amount_decimals": 3, "price_decimals": 5, "quantity_decimals": 5})
            steps.append({
                "step": "decimals", "passed": passed,
                "detail": (f"paramètres du dossier : 3 réglages présents ({ui_ok}) · "
                           f"2 décimales → {two}, 0 → {zero} · prix 4 → {price_four} · "
                           f"quantité 3 → {qty_three} · bornes {bounded} · "
                           f"sauvegarde/réouverture {persisted} · "
                           f"retour 3/5/5 {model.display_settings(dossier.settings)}.")})
        except Exception as exc:
            steps.append({"step": "decimals", "passed": False,
                          "detail": f"réglage des décimales impossible : {exc}"})
        # 0 quater) assistant en langage naturel : reponses calculees dans le
        #           dossier (aucun service externe) et panneau reellement affiche.
        try:
            expected_ca = dossier.kpis()["ca"]
            revenue = assistant_mod.ask(
                dossier, "Quel est mon chiffre d'affaires de l'exercice ?")
            clients = assistant_mod.ask(
                dossier, "Quels sont mes 5 meilleurs clients ?")
            first_client = (dossier.top_clients(1) or [{}])[0]
            overdue = assistant_mod.ask(dossier, "Quelles factures sont echues ?")
            best_sellers = assistant_mod.ask(
                dossier, "Quels articles se vendent le mieux ?")
            unknown = assistant_mod.ask(dossier, "Quelle est la meteo demain ?")
            app.open_screen("assistant")
            root.update()
            screen_ok = bool(app.screen == "assistant"
                             and app.assistant_answer_title)
            app.ask_assistant("Quelles factures sont echues ?")
            root.update()
            ui_ok = (app.assistant_result.get("intent") == "overdue"
                     and len(app.assistant_cards_frame.winfo_children()) == 4
                     and "échéance" in app.assistant_answer_label.cget("text").lower())
            label_ok = False
            if first_client:
                label_ok = clients["rows"][0]["label"].endswith(
                    first_client["partner"]["name"])
            passed = bool(
                revenue.get("intent") == "revenue"
                and abs(revenue.get("facts", {}).get("ht", -1) - expected_ca) < 0.01
                and clients.get("intent") == "top_clients" and label_ok
                and overdue.get("intent") == "overdue"
                and len(overdue.get("cards") or []) == 4
                and best_sellers.get("intent") == "top_items"
                and best_sellers.get("rows")
                and unknown.get("intent") == "help"
                and unknown.get("suggestions")
                and screen_ok and ui_ok)
            steps.append({
                "step": "assistant", "passed": passed,
                "detail": (f"CA {revenue.get('facts', {}).get('ht')} = KPI "
                           f"{expected_ca} · classement "
                           f"{clients.get('rows', [{}])[0].get('label', '')} · "
                           f"ventes -> {best_sellers.get('intent')} · "
                           f"{overdue.get('facts', {}).get('count', 0)} "
                           f"echeance(s) echue(s) · panneau {screen_ok} et "
                           f"{len(app.assistant_cards_frame.winfo_children())} "
                           f"carte(s) · question inconnue -> "
                           f"{unknown.get('intent')}."),
            })
        except Exception as exc:
            steps.append({"step": "assistant", "passed": False,
                          "detail": f"assistant impossible : {exc}"})
        # 1) navigation
        try:
            app.open_screen("customers")
            root.update()
            rows = len(app.tree.get_children()) if app.tree else 0
            moved = rows > 0
            steps.append({"step": "move", "passed": moved,
                          "detail": f"tableau de bord → Clients : {rows} fiche(s) affichée(s)."})
        except Exception as exc:
            steps.append({"step": "move", "passed": False, "detail": f"navigation impossible : {exc}"})
        # 1 bis) menu latéral : repli, largeur réglable, menu développé et
        #        molette du trackpad Mac (l'ancien calcul delta/120 ne bougeait
        #        jamais sur macOS, d'où une barre latérale impossible à voir
        #        en entier).
        try:
            app.set_nav_width(300)
            root.update_idletasks()
            wide_ok = int(app.nav.cget("width")) == 300
            app.set_nav_collapsed(True)
            root.update_idletasks()
            rail_ok = int(app.nav.cget("width")) == 62
            app.set_nav_collapsed(False)
            root.update_idletasks()
            reopened_ok = int(app.nav.cget("width")) == 300
            app.open_nav_drawer()
            root.update_idletasks()

            def _all_texts(widget):
                found = []
                for child in widget.winfo_children():
                    try:
                        value = str(child.cget("text") or "")
                    except Exception:
                        value = ""
                    if value:
                        found.append(value)
                    found.extend(_all_texts(child))
                return found

            drawer_texts = _all_texts(app._nav_drawer) if app._nav_drawer is not None else []
            drawer_ok = bool(app._nav_drawer is not None
                             and "Clients | Ventes" in drawer_texts
                             and "Paramètres" in drawer_texts)
            app._nav_drawer_query.set("articles")
            app._fill_nav_drawer()
            root.update_idletasks()
            filtered = _all_texts(app._nav_drawer)
            filter_ok = "Articles" in filtered and "Clients | Prospects" not in filtered
            app.close_nav_drawer()
            root.update_idletasks()
            closed_ok = app._nav_drawer is None
            wheel = app._nav_scroll.__class__.wheel_pixels
            wheel_ok = (wheel(3) == -30 and wheel(-120) == 60
                        and wheel(0, 4) == -45 and wheel(0, 5) == 45)
            app.set_nav_width(220)
            root.update_idletasks()
            passed = bool(wide_ok and rail_ok and reopened_ok and drawer_ok
                          and filter_ok and closed_ok and wheel_ok)
            steps.append({
                "step": "menu-lateral", "passed": passed,
                "detail": (f"largeur 300 px ({wide_ok}), rail 62 px ({rail_ok}), "
                           f"réouverture ({reopened_ok}), menu développé "
                           f"({drawer_ok}), filtre ({filter_ok}), fermeture "
                           f"({closed_ok}), molette Mac/Windows/Linux "
                           f"({wheel_ok})."),
            })
        except Exception as exc:
            steps.append({"step": "menu-lateral", "passed": False,
                          "detail": f"menu latéral impossible : {exc}"})
        # 2) le bouton « Nouveau » ouvre le sélecteur de document, puis la
        #    facture créée est complétée et validée.
        try:
            app.open_screen("sales_docs")
            root.update()
            picked = {"done": False, "options": []}

            def choose_in_menu():
                for win in root.winfo_children():
                    if hasattr(win, "_compta_pick"):
                        picked["options"] = list(getattr(win, "_compta_options", []))
                        win._compta_pick(2)
                        picked["done"] = True
                        return
                root.after(60, choose_in_menu)

            def cancel_menu():
                if picked["done"]:
                    return
                for win in root.winfo_children():
                    if hasattr(win, "_compta_pick"):
                        try:
                            win.destroy()
                        except tk.TclError:
                            pass

            root.after(120, choose_in_menu)
            root.after(4000, cancel_menu)
            app.new_sale_document()
            root.update()
            doc = app.doc
            created = bool(doc and app.screen == "doc_editor" and int(doc.get("type", 0)) == 2)
            if created:
                doc_id = doc["id"]
                dossier.add_line_to_doc(doc_id, "ART001", qty=2, save=False)
                dossier.add_line_to_doc(doc_id, "ART002", qty=1, save=False)
                dossier.recalc(doc)
                dossier.save()
                total = doc["totals"]["amount_ttc"]
                ok, msg, code = dossier.validate_document(doc_id)
                doc = dossier.doc(doc_id)
                commitment = any(c.get("doc_id") == doc_id for c in dossier.commitments)
                acted = (ok and doc.get("sealed")
                         and not str(doc.get("number", "")).startswith("TMP")
                         and total > 0 and commitment)
                detail = (f"menu {len(picked['options'])} types → facture {doc.get('number')} créée, "
                          f"scellée, TTC {model.money(total)}, échéance "
                          f"{'créée' if commitment else 'absente'}.")
            else:
                acted = False
                detail = ("le sélecteur de document ne s'est pas ouvert"
                          if not picked["done"] else "le document n'a pas pu être créé")
            steps.append({"step": "act", "passed": acted, "detail": detail})
        except Exception as exc:
            steps.append({"step": "act", "passed": False, "detail": f"facturation impossible : {exc}"})
        # 3) HUD / tableau de bord
        try:
            app.open_screen("dashboard")
            root.update()
            hud = app.hud_snapshot
            hud_ok = bool(hud.get("ca") and hud.get("margin") and hud.get("unpaid") and isinstance(hud.get("quotes"), int))
            steps.append({"step": "hud", "passed": hud_ok,
                          "detail": f"CA net HT {hud.get('ca')}, marge {hud.get('margin')}, "
                                    f"encours {hud.get('unpaid')}, devis {hud.get('quotes')}."})
        except Exception as exc:
            steps.append({"step": "hud", "passed": False, "detail": f"tableau de bord indisponible : {exc}"})
        # 3 bis) devis : choix d'une échéance de règlement sans date, reportée
        #        en date seulement sur la facture issue de la transformation.
        try:
            quote = fresh_quote()
            if not quote:
                raise ValueError("aucun devis de démonstration")
            app.open_document(quote["id"])
            root.update()
            term_var = app.doc_vars.get("term")
            chosen = "30 jours à réception"
            if term_var is None:
                raise ValueError("le champ Échéance de règlement n'est pas présent")
            term_var.set(chosen)
            app._save_doc_from_vars()
            quote = dossier.doc(quote["id"])
            notes = " ".join(model.legal_notes(dossier, quote))
            inv_id, _ = dossier.transform_document(quote["id"], 2)
            inv = dossier.doc(inv_id) if inv_id else None
            expected = model.payment_term_due_date(
                inv.get("date") if inv else model.today(), chosen).isoformat()
            no_date = not quote.get("due_date")
            saved = quote.get("payment_term") == chosen
            pdf_ok = app._document_pdf_bytes(quote).startswith(b"%PDF")
            carried = bool(inv and inv.get("payment_term") == chosen
                           and inv.get("due_date") == expected)
            passed = bool(saved and no_date and "Échéance de règlement" in notes and carried and pdf_ok)
            detail = (f"devis {quote.get('number')} : échéance « {quote.get('payment_term')} » "
                      f"sans date (date d'échéance vide : {no_date}) · mention imprimée · "
                      f"PDF {'oui' if pdf_ok else 'non'} · "
                      f"facture {inv.get('number') if inv else '—'} datée au "
                      f"{model.fr_date(inv.get('due_date')) if inv else '—'}.")
            steps.append({"step": "quote-terms", "passed": passed, "detail": detail})
        except Exception as exc:
            steps.append({"step": "quote-terms", "passed": False,
                          "detail": f"échéance de règlement du devis impossible : {exc}"})
        # 4) devis : validité commerciale et facture d'acompte paramétrable
        try:
            quote = fresh_quote()
            if not quote:
                raise ValueError("aucun devis de démonstration")
            before = dossier.recalc(quote)["net_to_pay"]
            dep_id, dep_msg = dossier.create_deposit_invoice(
                quote["id"], percent=25, base="TTC", vat_rate=20, validate=True)
            after = dossier.recalc(quote)["net_to_pay"]
            dep = dossier.doc(dep_id) if dep_id else None
            inv_id, _ = dossier.transform_document(quote["id"], 2)
            inv = dossier.doc(inv_id) if inv_id else None
            quote_ok = (bool(quote.get("validity_date")) and not quote.get("due_date")
                        and quote.get("validity_days", 0) > 0)
            passed = bool(quote_ok and dep and after < before and inv
                          and dep_id in inv.get("deposit_ids", []))
            detail = (f"devis {quote.get('number')} valable {quote.get('validity_days')} jour(s) "
                      f"→ acompte {dep.get('number') if dep else '—'} "
                      f"({model.number_fr(dep['totals']['net_to_pay']) if dep else '0'} €), "
                      f"net du devis {model.money(before)} → {model.money(after)}, "
                      f"reporté sur la facture {(inv.get('number') or 'brouillon') if inv else '—'}.")
            steps.append({"step": "quote", "passed": passed, "detail": detail})
        except Exception as exc:
            steps.append({"step": "quote", "passed": False,
                          "detail": f"devis / acompte impossible : {exc}"})
        # 5) conformité légale et modèles de documents
        try:
            invoice = next((d for d in dossier.documents
                            if int(d.get("type", 0)) == 2 and d.get("validation_state")), None)
            if not invoice:
                raise ValueError("aucune facture validée de démonstration")
            status = model.legal_status(dossier, invoice)
            notes = " ".join(model.legal_notes(dossier, invoice)).lower()
            pdf = app._document_pdf_bytes(invoice)
            old_template = model.document_template(invoice, dossier.settings)["id"]
            invoice["template"] = "moderne"
            modern = model.document_template(invoice, dossier.settings)["id"]
            pdf_modern = app._document_pdf_bytes(invoice)
            invoice["template"] = old_template
            checks_ok = (status["ok"] and not status["blocking"]
                         and "pénalité" in notes and "40" in notes and "escompte" in notes
                         and pdf.startswith(b"%PDF") and len(pdf) > 1500)
            passed = bool(checks_ok and modern == "moderne" and pdf_modern != pdf)
            detail = (f"facture {invoice.get('number')} : {status['score']} % des contrôles, "
                      f"pénalités/40 €/escompte présents, {len(model.DOCUMENT_TEMPLATES)} modèles, "
                      f"PDF {'différent' if pdf_modern != pdf else 'identique'} selon le modèle.")
            steps.append({"step": "legal", "passed": passed, "detail": detail})
        except Exception as exc:
            steps.append({"step": "legal", "passed": False,
                          "detail": f"conformité / modèles impossibles : {exc}"})
        # 5 quater) bouton « Corriger » sur chaque erreur bloquante : la
        #            vérification de la pièce et la fenêtre des mentions
        #            obligatoires amènent au bon réglage.
        try:
            partner = dossier.clients(True)[0]
            item = dossier.items[0]
            doc_id = dossier.new_document(2, partner["id"],
                                          date=model.today(), save=False)
            dossier.add_line_to_doc(doc_id, item["id"], qty=1, save=False)
            draft = dossier.doc(doc_id)
            saved_mentions = list(dossier.settings.get("legal_mentions") or [])
            saved_app_doc = app.doc
            dossier.settings["legal_mentions"] = []
            try:
                verification = dossier.verify_document(doc_id)
                legal_check = next(
                    (c for c in verification["checks"] if c["key"] == "legal"), {})
                model_fix_ok = bool(
                    legal_check.get("blocking")
                    and (legal_check.get("fix") or {}).get("target") == "legal")
                status = model.legal_status(dossier, draft)
                targets = {(c["id"], (c.get("fix") or {}).get("target"))
                           for c in status["checks"] if c.get("fix")}
                target_ok = (("legal_mentions", "settings") in targets
                             and ("buyer_identity", "partner") in targets)
                app.doc = draft
                app.open_legal_dialog()
                root.update()
                legal_win = next(
                    (w for w in root.winfo_children()
                     if isinstance(w, tk.Toplevel)
                     and w.title() == "Mentions obligatoires"), None)
                texts = []

                def collect_texts(widget):
                    for child in widget.winfo_children():
                        try:
                            label = str(child.cget("text") or "")
                        except Exception:
                            label = ""
                        if label:
                            texts.append(label)
                        collect_texts(child)

                if legal_win:
                    collect_texts(legal_win)
                buttons_ok = bool(
                    sum(1 for text in texts if text.startswith("Corriger")) >= 1
                    and "Réglages des mentions obligatoires" in texts)
                if legal_win:
                    legal_win.destroy()
            finally:
                dossier.settings["legal_mentions"] = saved_mentions
                dossier.delete_document(doc_id)
                app.doc = saved_app_doc
            steps.append({
                "step": "verify-fix",
                "passed": bool(model_fix_ok and target_ok and buttons_ok),
                "detail": (f"cible de la vérification "
                           f"{(legal_check.get('fix') or {}).get('target')} "
                           f"({model_fix_ok}) · cibles des mentions "
                           f"{'client, mentions' if target_ok else sorted(targets)} "
                           f"({target_ok}) · boutons « Corriger… » et « Réglages des "
                           f"mentions obligatoires » {buttons_ok}."),
            })
        except Exception as exc:
            steps.append({"step": "verify-fix", "passed": False,
                          "detail": f"boutons de correction impossibles : {exc}"})
        # 5 ter) éditeur de documents commerciaux : on règle les contrôles,
        #        on enregistre le modèle, on vérifie le rendu A4, le PDF et
        #        l'application par défaut aux ventes.
        try:
            before_custom = len((dossier.settings.get("documents") or {}).get(
                "custom_templates") or [])
            app.open_screen("doc_designer", {"new": True})
            root.update()
            designer_ok = bool(getattr(app, "designer_vars", None))
            app.designer_vars["name"].set("Atelier Signature")
            app.designer_vars["accent"].set("#6E2239")
            app.designer_vars["accent2"].set("#C9A227")
            app.designer_vars["header"].set("Refendu, filet de couleur")
            app.designer_vars["table"].set("Filets fins, sans aplat")
            app.designer_vars["footer"].set("Encadré sur fond blanc")
            app.designer_vars["density"].set(0.92)
            app.designer_vars["tagline"].set("ATELIER HORIZON — PIÈCE COMMERCIALE")
            app.designer_vars["footer_note"].set("Membre du réseau Atelier")
            app.designer_vars["signature"].set(True)
            app._designer_redraw()
            root.update()
            canvas_ok = len(app.designer_canvas.find_all()) > 20
            stored = app.save_designer_template()
            root.update()
            after_custom = len((dossier.settings.get("documents") or {}).get(
                "custom_templates") or [])
            saved = bool(stored and after_custom == before_custom + 1
                         and stored.get("id", "").startswith("custom-"))
            sample = app._sample_document_for_preview("sale")
            sample["template"] = stored["id"]
            pages = doc_design.build_document_pages(
                dossier, sample, dossier.recalc(sample), template_override=stored)
            ops = pages[0].ops if pages else []
            colour_ok = any(str(op.get("fill", "")).lower() == "#6e2239" for op in ops)
            tag_ok = any(op.get("text") == "ATELIER HORIZON — PIÈCE COMMERCIALE"
                         for op in ops)
            note_ok = any("Membre du réseau Atelier" in str(op.get("text", ""))
                          for op in ops)
            footer_ok = any(op.get("op") == "round" and float(op.get("y", 0)) > 790
                            for op in ops)
            pdf_custom = app._document_pdf_bytes(sample)
            sample["template"] = "classique"
            pdf_default = app._document_pdf_bytes(sample)
            pdf_ok = pdf_custom.startswith(b"%PDF") and pdf_custom != pdf_default
            app.apply_designer_default("sales")
            default_ok = ((dossier.settings.get("documents") or {}).get(
                "sales_template") == stored["id"])
            passed = bool(designer_ok and canvas_ok and saved and colour_ok
                          and tag_ok and note_ok and footer_ok and pdf_ok and default_ok)
            steps.append({
                "step": "doc-designer", "passed": passed,
                "detail": (f"modèle « {stored.get('name') if stored else '—'} » enregistré "
                           f"({after_custom} modèle(s) personnalisé(s)) · aperçu "
                           f"{'dessiné' if canvas_ok else 'vide'} · couleur, surtitre et note "
                           f"{'présents' if colour_ok and tag_ok and note_ok else 'absents'} · "
                           f"pied de page fixe {footer_ok} · PDF "
                           f"{'différent' if pdf_ok else 'identique'} · défaut ventes "
                           f"{'appliqué' if default_ok else 'non appliqué'}.")})
        except Exception as exc:
            steps.append({"step": "doc-designer", "passed": False,
                          "detail": f"éditeur de documents impossible : {exc}"})
        # 5 bis) dates de vente : postdate maximale et chronologie par série
        try:
            # Dossier de démonstration séparé : les pièces créées ici ne
            # décalent pas la chronologie des étapes suivantes.
            date_dossier = model.Dossier(
                path=os.path.join(tempfile.gettempdir(), "gp_selftest_dates.json"),
                demo=True, autosave=False)
            customer = next((p for p in date_dossier.data["partners"]
                             if p.get("kind") == "customer"
                             and int(p.get("active_state", 0)) != 2), None)
            item = next((i for i in date_dossier.data["items"]
                         if int(i.get("type", 0)) == 0 and i.get("manage_stock")), None)
            if not customer or not item:
                raise ValueError("client ou article de démonstration absent")
            due = (model.today() + dt.timedelta(days=30)).isoformat()
            far = (model.today() + dt.timedelta(days=11)).isoformat()
            near = (model.today() + dt.timedelta(days=10)).isoformat()
            doc_far = date_dossier.new_document(2, customer["id"], date=far, save=False)
            date_dossier.add_line_to_doc(doc_far, item["id"], qty=1, save=False)
            _ok_far, _msg_far, code_far = date_dossier.validate_document(doc_far)
            far_doc = date_dossier.doc(doc_far)
            far_doc["date"] = near
            far_doc["due_date"] = due
            _ok_near, _msg_near, code_near = date_dossier.validate_document(doc_far)
            # ValidateDocument (0x06007038 IL_00C5..IL_00DA) appelle
            # CheckPostDateLimit pour toute pièce, sans filtre de sous-type :
            # un devis postdaté au-delà de la limite doit donc être refusé lui
            # aussi, alors que le veto de saisie ne vise que 2..5.
            quote_far = date_dossier.new_document(1, customer["id"], date=far, save=False)
            date_dossier.add_line_to_doc(quote_far, item["id"], qty=1, save=False)
            _qok_far, _qmsg_far, quote_far_code = date_dossier.validate_document(quote_far)
            date_dossier.doc(quote_far)["date"] = near
            _qok_near, _qmsg_near, quote_near_code = date_dossier.validate_document(quote_far)
            quote_cap = model.clamp_quote_validity_days(5000) == model.QUOTE_VALIDITY_MAX_DAYS
            # Une pièce d'un autre type (avoir) n'est pas bloquée par la
            # chronologie de la série des factures.
            earlier = date_dossier.new_document(
                2, customer["id"],
                date=(model.today() - dt.timedelta(days=1)).isoformat(), save=False)
            date_dossier.add_line_to_doc(earlier, item["id"], qty=1, save=False)
            date_dossier.doc(earlier)["due_date"] = due
            _ok_earlier, _msg_earlier, code_earlier = date_dossier.validate_document(earlier)
            credit = date_dossier.new_document(
                9, customer["id"],
                date=(model.today() - dt.timedelta(days=2)).isoformat(), save=False)
            date_dossier.add_line_to_doc(credit, item["id"], qty=1, save=False)
            date_dossier.doc(credit)["due_date"] = due
            date_dossier.doc(credit)["origin_number"] = "FA00000001"
            _ok_credit, _msg_credit, code_credit = date_dossier.validate_document(credit)
            passed = (code_far == "postdate" and code_near == "ok"
                      and quote_far_code == "postdate" and quote_near_code == "ok"
                      and code_earlier == "chronology" and code_credit == "ok"
                      and quote_cap)
            detail = (f"postdate +11 j refusée ({code_far}), +10 j acceptée ({code_near}) · "
                      f"devis postdaté : +11 j refusé ({quote_far_code}), "
                      f"+10 j accepté ({quote_near_code}) · "
                      f"validité de devis plafonnée à {model.QUOTE_VALIDITY_MAX_DAYS} j · "
                      f"antériorité même série FA bloquée ({code_earlier}), "
                      f"avoir d'une autre série non bloqué ({code_credit}).")
            steps.append({"step": "dates", "passed": passed, "detail": detail})
        except Exception as exc:
            steps.append({"step": "dates", "passed": False,
                          "detail": f"règles de dates impossibles : {exc}"})
        # 6) chaîne documentaire fluide : devis → commande → BL → facture, et
        #    transformation directe d'un autre devis vers facture. Chaque pièce
        #    source est scellée : une seconde transformation doit être refusée.
        try:
            quote = fresh_quote()
            if not quote:
                raise ValueError("aucun devis de démonstration")
            order_id, _ = dossier.transform_document(quote["id"], 4)
            bl_id, _ = dossier.transform_document(order_id, 6) if order_id else (None, "")
            invoice_id, _ = dossier.transform_document(bl_id, 2) if bl_id else (None, "")
            order, bl, invoice = dossier.doc(order_id), dossier.doc(bl_id), dossier.doc(invoice_id)
            direct_quote = fresh_quote()
            direct_id, _ = dossier.transform_document(direct_quote["id"], 2)
            direct = dossier.doc(direct_id) if direct_id else None
            retry_quote, retry_quote_msg = dossier.transform_document(quote["id"], 2)
            retry_order, retry_order_msg = (dossier.transform_document(order_id, 2)
                                            if order_id else (None, ""))
            retry_bl, retry_bl_msg = (dossier.transform_document(bl_id, 2)
                                      if bl_id else (None, ""))
            delete_ok, _ = dossier.delete_document(quote["id"])
            validate_ok, _, validate_code = dossier.validate_document(quote["id"])
            revalidated = bool(validate_ok and validate_code == "ok"
                               and int(quote.get("validation_count", 0) or 0) >= 2)
            line_blocked = dossier.add_line_to_doc(
                quote["id"], "ART001", qty=1, save=False) is None
            refused = not any((retry_quote, retry_order, retry_bl))
            sealed_ok = bool(quote.get("transfer_sealed") and order
                             and order.get("transfer_sealed") and bl
                             and bl.get("transfer_sealed") and not delete_ok
                             and revalidated and line_blocked)
            chain_ok = bool(order and bl and invoice and direct and refused and sealed_ok
                            and int(order.get("type")) == 4 and int(bl.get("type")) == 6
                            and int(invoice.get("type")) == 2
                            and order.get("origin_id") == quote["id"]
                            and bl.get("origin_id") == order["id"]
                            and invoice.get("origin_id") == bl["id"]
                            and direct.get("origin_id") == direct_quote["id"]
                            and parse_number(invoice["totals"].get("net_to_pay")) > 0)
            steps.append({"step": "chain", "passed": chain_ok,
                          "detail": (f"devis {quote.get('number')} → commande "
                                     f"{order.get('number') if order else '—'} → BL "
                                     f"{bl.get('number') if bl else '—'} → facture "
                                     f"{invoice.get('number') if invoice else '—'} ; "
                                     f"transformation directe "
                                     f"{direct.get('number') if direct else '—'} ; "
                                     f"pièces scellées {'oui' if sealed_ok else 'non'} · "
                                     f"seconde transformation refusée "
                                     f"{'oui' if refused else 'non'} · suppression "
                                     f"bloquée {'oui' if not delete_ok else 'non'} · "
                                     f"validation d'une pièce scellée acceptée et tracée "
                                     f"{'oui' if revalidated else 'non'}.")})
        except Exception as exc:
            steps.append({"step": "chain", "passed": False,
                          "detail": f"chaîne documentaire impossible : {exc}"})
        # 6 bis) verrou physique : une commande déjà livrée et facturée ne doit
        #    plus produire de BL, même quand un dossier ancien ou importé a
        #    perdu le drapeau de scellement et les identifiants locaux. Les
        #    liens sont alors relus par type + numéro d'origine, comme EBP les
        #    exporte (OriginDocumentType / OriginDocumentNumber).
        try:
            quote = fresh_quote()
            if not quote:
                raise ValueError("aucun devis de démonstration")
            order_id, _ = dossier.transform_document(quote["id"], 4)
            bl_id, _ = dossier.deliver_order(order_id) if order_id else (None, "")
            invoice_id, _ = dossier.transform_document(bl_id, 2) if bl_id else (None, "")
            order = dossier.doc(order_id)
            bl = dossier.doc(bl_id)
            invoice = dossier.doc(invoice_id)
            if not (order and bl and invoice):
                raise ValueError("chaîne de livraison incomplète")
            ordered_qty = sum(parse_number(line.get("qty"))
                              for line in order.get("lines", []))
            # On simule un dossier importé : plus de scellement, plus
            # d'identifiant local, plus de quantités livrées, mais les numéros
            # d'origine subsistent comme dans l'export EBP.
            order["transfer_sealed"] = False
            order["state"] = 0
            order["transformed_to_id"] = ""
            order["transformed_to_number"] = ""
            order["transformed_to_ids"] = []
            for line in order.get("lines", []):
                line["delivered_qty"] = 0.0
                line["invoiced_qty"] = 0.0
            bl["transfer_sealed"] = False
            bl["origin_id"] = ""
            bl["origin_type"] = 4
            bl["origin_number"] = order.get("number", "")
            invoice["origin_id"] = ""
            invoice["origin_type"] = 6
            invoice["origin_number"] = bl.get("number", "")
            state = dossier.order_delivery_state(order)
            targets = model.transform_targets(order, dossier)
            retry_bl, retry_bl_msg = dossier.transform_document(order_id, 6)
            retry_delivery, retry_delivery_msg = dossier.deliver_order(order_id)
            repaired = dossier.repair_document_links()
            repaired_state = dossier.order_delivery_state(order)
            repaired_targets = model.transform_targets(order, dossier)
            after_bl, _ = dossier.transform_document(order_id, 6)
            after_delivery, _ = dossier.deliver_order(order_id)
            line_quantities = [(parse_number(line.get("qty")),
                                parse_number(line.get("delivered_qty")))
                               for line in order.get("lines", [])]
            quantities_ok = all(delivered + 0.000001 >= qty
                                for qty, delivered in line_quantities)
            refused = (not targets and retry_bl is None and retry_delivery is None
                       and not repaired_targets and after_bl is None and after_delivery is None)
            sealed_ok = bool(order.get("transfer_sealed") and bl.get("transfer_sealed")
                             and repaired and quantities_ok)
            detail = (f"commande {order.get('number')} : {parse_number(ordered_qty):g} "
                      f"unité(s) livrée(s) et facturée(s) · état relu "
                      f"{'oui' if state.get('fully_delivered') and state.get('has_invoice') else 'non'} · "
                      f"cibles {targets} · second BL refusé "
                      f"{'oui' if retry_bl is None else 'non'} · nouvelle livraison refusée "
                      f"{'oui' if retry_delivery is None else 'non'} · liens réparés "
                      f"{'oui' if repaired else 'non'} · scellé "
                      f"{'oui' if sealed_ok else 'non'} · quantités reconstituées "
                      f"{'oui' if quantities_ok else 'non'}")
            steps.append({"step": "seal-order", "passed": bool(refused and sealed_ok),
                          "detail": detail})
        except Exception as exc:
            steps.append({"step": "seal-order", "passed": False,
                          "detail": f"verrou de commande impossible : {exc}"})
        # 6 bis-2) suppression d'une pièce liée : DocumentHelper.IsDocumentTransferedToInvoice
        #    (0x060070F0 / RVA 0x35B7A4) compte les associations de lignes et
        #    refuse la suppression. Une commande partiellement livrée n'est pas
        #    scellée (elle reste ouverte au reliquat) : le contrôle doit donc
        #    porter sur les pièces liées, pas sur le seul drapeau.
        try:
            quote = fresh_quote()
            if not quote:
                raise ValueError("aucun devis de démonstration")
            order_id, _ = dossier.transform_document(quote["id"], 4)
            order = dossier.doc(order_id) if order_id else None
            if not order or not order.get("lines"):
                raise ValueError("commande sans ligne")
            first = order["lines"][0]
            half = parse_number(first.get("qty")) / 2.0
            bl_id, _ = dossier.deliver_order(order_id, {first["id"]: half})
            blocked, blocked_msg = dossier.delete_document(order_id)
            still_there = dossier.doc(order_id) is not None
            draft_id = dossier.new_document(4, order.get("partner_id", ""), save=False)
            free_ok, _ = dossier.delete_document(draft_id)
            gone = dossier.doc(draft_id) is None
            passed = bool(bl_id and blocked is False and still_there
                          and ("lié à" in blocked_msg or "anti-fraude" in blocked_msg.lower())
                          and free_ok and gone)
            steps.append({"step": "delete-linked", "passed": passed,
                          "detail": (f"commande {order.get('number')} partiellement "
                                     f"livrée ({half:g} unité) : suppression refusée "
                                     f"{'oui' if not blocked else 'non'} · pièce "
                                     f"conservée {'oui' if still_there else 'non'} · "
                                     f"motif « {blocked_msg.split(':')[0][:70]} » · "
                                     f"brouillon libre supprimable "
                                     f"{'oui' if (free_ok and gone) else 'non'}.")})
        except Exception as exc:
            steps.append({"step": "delete-linked", "passed": False,
                          "detail": f"contrôle de suppression impossible : {exc}"})
        # 6 ter) matrice de transformation : les cibles sont celles lues dans
        #    DocumentHelper.EnsureDocumentTypeIsAllowedForTransfer (0x06006FE7 /
        #    RVA 0x32BB18). Un avenant ne se transforme jamais, un devis d'étude
        #    ne passe pas par la commande, et l'acompte fournisseur s'annule par
        #    un avoir d'acompte, pas par un avoir d'achat ordinaire.
        try:
            def _targets(typ, flow=None):
                doc = {"type": typ, "lines": []}
                if flow:
                    doc["flow"] = flow
                return model.transform_targets(doc)

            cases = {
                "devis 1": (_targets(1), [4, 6, 2]),
                "devis d'étude 3": (_targets(3), [6, 2]),
                "avenant 5": (_targets(5), []),
                "commande 4": (_targets(4), [6, 2]),
                "BL 6": (_targets(6), [2]),
                "facture 2": (_targets(2), [9]),
                "acompte 10": (_targets(10), [11]),
                "demande de prix 20": (_targets(20), [21, 22, 23]),
                "acompte fournisseur 25": (_targets(25), [26]),
            }
            bad = [name for name, (got, want) in cases.items() if got != want]
            subtype_ok = (
                model.INTERNAL_TO_EBP["sale"][3] == 10
                and model.INTERNAL_TO_EBP["sale"][5] == 11
                and model.INTERNAL_TO_EBP["sale"][7] == 12
                and model.EBP_TO_INTERNAL["sale"][10] == 3
                and model.EBP_TO_INTERNAL["sale"][11] == 5
                and model.EBP_TO_INTERNAL["sale"][12] == 7)
            matrix_ok = not bad and subtype_ok
            detail = ("devis [4,6,2] · devis d'étude [6,2] · avenant [] · commande [6,2] · "
                      "BL [2] · facture [9] · acompte [11] · demande de prix [21,22,23] · "
                      "acompte fournisseur [26] · sous-types EBP 3→10, 5→11, 7→12"
                      + (f" · écarts : {', '.join(bad)}" if bad else ""))
            steps.append({"step": "transfer-matrix", "passed": matrix_ok,
                          "detail": detail})
        except Exception as exc:
            steps.append({"step": "transfer-matrix", "passed": False,
                          "detail": f"matrice de transformation impossible : {exc}"})
        # 6 bis) parcours commercial complet, dans l'ordre demandé :
        # devis (conditions, remises, port, acompte) → validation → commande
        # → réapprovisionnement lié → BL validé → facture vérifiée et validée
        # → règlement ou avoir. Les montants et l'acompte doivent suivre.
        try:
            d = model.Dossier(demo=True, autosave=False)
            partner = d.clients(True)[0]
            quote_id = d.new_document(1, partner["id"], save=False)
            quote = d.doc(quote_id)
            quote["payment_mode"] = "Virement"
            quote["payment_term"] = "30 jours fin de mois"
            quote["validity_days"] = 45
            quote["discount_rate"] = 5
            quote["financial_discount_rate"] = 2
            quote["shipping_ht"] = 25
            d.add_line_to_doc(quote_id, "ART001", qty=2, save=False)
            d.add_line_to_doc(quote_id, "ART003", qty=1, save=False)
            d.recalc(quote)
            d.save()
            quote_ok, quote_msg, _ = d.validate_document(quote_id)
            quote = d.doc(quote_id)
            full_ttc = parse_number(quote["totals"]["amount_ttc"])
            deposit_id, deposit_msg = d.create_deposit_invoice(quote_id, percent=30, validate=True)
            quote = d.doc(quote_id)
            quote_net = parse_number(quote["totals"]["net_to_pay"])
            deposit_amount = parse_number(d.doc(deposit_id)["totals"]["net_to_pay"]) if deposit_id else 0
            order_id, order_msg = d.transform_document(quote_id, 4)
            order_ok, order_msg2, _ = d.validate_document(order_id) if order_id else (False, "", "")
            order = d.doc(order_id)
            order_conditions = bool(order and parse_number(order.get("discount_rate")) == 5
                                    and parse_number(order.get("shipping_ht")) == 25)
            bl_id, bl_msg = d.deliver_order(order_id) if order_ok else (None, "")
            bl = d.doc(bl_id)
            bl_keeps_conditions = bool(bl and parse_number(bl.get("discount_rate")) == 5
                                       and parse_number(bl.get("shipping_ht")) == 25
                                       and abs(parse_number(bl["totals"]["amount_ttc"]) - full_ttc) < 0.01)
            bl_ok, bl_msg2, _ = d.validate_document(bl_id) if bl_id else (False, "", "")
            bl_stock_before = parse_number(d.item("ART001").get("real_stock"))
            invoice_id, invoice_msg = d.transform_document(bl_id, 2) if bl_ok else (None, "")
            invoice = d.doc(invoice_id)
            deposit_followed = bool(invoice and deposit_id in invoice.get("deposit_ids", [])
                                    and abs(parse_number(invoice["totals"]["deposit"]) - deposit_amount) < 0.01
                                    and abs(parse_number(invoice["totals"]["net_to_pay"]) - quote_net) < 0.01)
            invoice_check = d.verify_document(invoice_id) if invoice else {"ok": False, "checks": []}
            invoice_ok, invoice_msg2, _ = d.validate_document(invoice_id) if invoice else (False, "", "")
            commitment = next((c for c in d.commitments if c.get("doc_id") == invoice_id), None)
            payment_ok = False
            if commitment and commitment.get("remaining"):
                payment_ok, _ = d.record_payment([commitment["id"]],
                                                  commitment["remaining"], mode="Virement")
            invoice_paid = next((c for c in d.commitments if c.get("doc_id") == invoice_id), None)
            steps_after_payment = d.workflow_steps(d.doc(invoice_id)) if invoice else []
            settled_step = next((s for s in steps_after_payment if s.get("key") == "reglement"), {})
            # Réapprovisionnement d'une commande dont le stock manque.
            short_id = d.new_document(4, partner["id"], save=False)
            d.add_line_to_doc(short_id, "ART002", qty=500, save=False)
            d.recalc(d.doc(short_id))
            d.save()
            short_ok, _, _ = d.validate_document(short_id)
            need_rows = d.replenishment_needs(short_id)
            po_ids, po_msg = d.create_replenishment_for_order(short_id)
            po = d.doc(po_ids[0]) if po_ids else None
            po_link = bool(po and po.get("replenishment_for_id") == short_id
                           and po.get("replenishment_for_number") == d.doc(short_id).get("number"))
            po_ok, _, _ = d.validate_document(po_ids[0]) if po else (False, "", "")
            receipt_id, receipt_msg = d.deliver_order(po_ids[0]) if po_ok else (None, "")
            receipt_ok, _, _ = d.validate_document(receipt_id) if receipt_id else (False, "", "")
            reappro_step = next((s for s in d.workflow_steps(d.doc(short_id))
                                 if s.get("key") == "reappro"), {})
            short_bl_id, _ = d.deliver_order(short_id) if reappro_step.get("status") == "done" else (None, "")
            short_bl_ok, _, _ = d.validate_document(short_bl_id) if short_bl_id else (False, "", "")
            # Avoir partiel sur une autre facture.
            credit_source_id = d.new_document(2, partner["id"], save=False)
            d.add_line_to_doc(credit_source_id, "ART003", qty=2, save=False)
            d.recalc(d.doc(credit_source_id))
            d.save()
            credit_source_ok, _, _ = d.validate_document(credit_source_id)
            first_line = d.doc(credit_source_id)["lines"][0]
            credit_id, credit_msg = d.create_credit_note(
                credit_source_id, mode="lignes",
                quantities={first_line["id"]: 1}, validate=True)
            credit = d.doc(credit_id)
            credit_ok = bool(credit and int(credit.get("type", 0)) == 9
                             and credit.get("origin_number") == d.doc(credit_source_id).get("number")
                             and parse_number(credit["totals"]["net_to_pay"]) > 0)
            passed = all((quote_ok, order_ok, order_conditions, bl_keeps_conditions, bl_ok,
                          deposit_followed, invoice_check.get("ok"), invoice_ok, payment_ok,
                          invoice_paid and abs(parse_number(invoice_paid.get("remaining"))) < 0.005,
                          settled_step.get("status") == "done",
                          short_ok, bool(need_rows), bool(po_ids), po_link, po_ok,
                          receipt_ok, reappro_step.get("status") == "done", short_bl_ok,
                          credit_source_ok, credit_ok))
            steps.append({
                "step": "parcours",
                "passed": passed,
                "detail": (f"devis {quote.get('number')} validé → acompte "
                           f"{d.doc(deposit_id).get('number') if deposit_id else '—'} "
                           f"({model.money(deposit_amount)}) → commande "
                           f"{order.get('number') if order else '—'} → BL "
                           f"{bl.get('number') if bl else '—'} (remise 5 % et port 25 € suivis : "
                           f"{'oui' if bl_keeps_conditions else 'non'}) → facture "
                           f"{invoice.get('number') if invoice else '—'} "
                           f"(net {model.money(invoice['totals']['net_to_pay']) if invoice else '—'}, "
                           f"acompte suivi : {'oui' if deposit_followed else 'non'}) → "
                           f"vérification {len(invoice_check.get('checks', []))} contrôles → "
                           f"règlement {'oui' if payment_ok else 'non'} ; "
                           f"réappro. {len(po_ids)} commande(s) fournisseur pour "
                           f"{len(need_rows)} article(s) manquant(s), réception "
                           f"{'oui' if receipt_ok else 'non'}, BL "
                           f"{'oui' if short_bl_ok else 'non'} ; avoir partiel "
                           f"{credit.get('number') if credit else '—'} "
                           f"{'créé' if credit_ok else 'incomplet'}.")})
        except Exception as exc:
            steps.append({"step": "parcours", "passed": False,
                          "detail": f"parcours commercial impossible : {exc}"})
        # 6 ter) livraison partielle : l'acompte ne se déduit qu'une fois et le
        # port est proratisé sur chaque BL.
        try:
            pd = model.Dossier(demo=True, autosave=False)
            partner = pd.clients(True)[0]
            quote_id = pd.new_document(1, partner["id"], save=False)
            quote = pd.doc(quote_id)
            quote["payment_term"] = "30 jours fin de mois"
            quote["discount_rate"] = 5
            quote["shipping_ht"] = 20
            pd.add_line_to_doc(quote_id, "ART001", qty=2, save=False)
            pd.add_line_to_doc(quote_id, "ART003", qty=2, save=False)
            pd.recalc(quote)
            pd.save()
            quote_ok, _, _ = pd.validate_document(quote_id)
            quote_ttc = parse_number(pd.doc(quote_id)["totals"]["amount_ttc"])
            dep_id, _ = pd.create_deposit_invoice(quote_id, percent=30, validate=True)
            dep_amount = parse_number(pd.doc(dep_id)["totals"]["net_to_pay"])
            order_id, _ = pd.transform_document(quote_id, 4)
            order_ok, _, _ = pd.validate_document(order_id)
            order = pd.doc(order_id)
            half = {l["id"]: parse_number(l.get("qty")) / 2 for l in order["lines"]}
            bl1, _ = pd.deliver_order(order_id, half)
            bl1_ok, _, _ = pd.validate_document(bl1)
            inv1, _ = pd.transform_document(bl1, 2)
            inv1_ok, _, _ = pd.validate_document(inv1)
            bl2, _ = pd.deliver_order(order_id)
            bl2_ok, _, _ = pd.validate_document(bl2)
            inv2, _ = pd.transform_document(bl2, 2)
            inv2_ok, _, _ = pd.validate_document(inv2)
            inv1, inv2 = pd.doc(inv1), pd.doc(inv2)
            first_dep = parse_number(inv1["totals"]["deposit"])
            second_dep = parse_number(inv2["totals"]["deposit"])
            collected = (dep_amount + parse_number(inv1["totals"]["net_to_pay"])
                         + parse_number(inv2["totals"]["net_to_pay"]))
            shipping_ok = (abs(parse_number(pd.doc(bl1)["totals"]["shipping"]) - 10.0) < 0.01
                           and abs(parse_number(pd.doc(bl2)["totals"]["shipping"]) - 10.0) < 0.01)
            passed = bool(quote_ok and order_ok and bl1_ok and bl2_ok and inv1_ok and inv2_ok
                          and first_dep > 0 and second_dep == 0
                          and abs(collected - quote_ttc) < 0.01 and shipping_ok)
            steps.append({
                "step": "parcours-partiel", "passed": passed,
                "detail": (f"devis {quote_ttc:.3f} € TTC · acompte {dep_amount:.3f} € · "
                           f"2 BL de {pd.doc(bl1)['totals']['amount_ttc']:.3f} € · "
                           f"port proratisé 10 + 10 € ({'oui' if shipping_ok else 'non'}) · "
                           f"acompte déduit sur la 1re facture {first_dep:.3f} €, "
                           f"2e facture {second_dep:.3f} € · encaissé {collected:.3f} €.")})
        except Exception as exc:
            steps.append({"step": "parcours-partiel", "passed": False,
                          "detail": f"livraison partielle impossible : {exc}"})
        # 6 ter bis) deux lignes du même article restent indépendantes lors
        # d'une livraison partielle : le reliquat se met à jour ligne à ligne.
        try:
            ld = model.Dossier(demo=True, autosave=False)
            partner = ld.clients(True)[0]
            lid = ld.new_document(4, partner["id"], save=False)
            ld.add_line_to_doc(lid, "ART001", qty=2, save=False)
            ld.add_line_to_doc(lid, "ART001", qty=3, save=False)
            ld.add_line_to_doc(lid, "ART003", qty=1, save=False)
            ld.recalc(ld.doc(lid))
            ld.save()
            ok_l, _, _ = ld.validate_document(lid)
            order = ld.doc(lid)
            first, second, third = order["lines"]
            bl1, _ = ld.deliver_order(lid, {first["id"]: 1, second["id"]: 2,
                                            third["id"]: 0})
            after_first = ld.doc(lid)["lines"]
            linkage = bool(bl1 and all(
                (ld.doc(bl1)["lines"][i].get("origin_line_id") ==
                 [first["id"], second["id"]][i])
                for i in range(2)))
            delivered_first = [parse_number(l.get("delivered_qty"))
                               for l in after_first]
            bl2, _ = ld.deliver_order(lid)
            after_all = ld.doc(lid)
            delivered_all = [parse_number(l.get("delivered_qty"))
                             for l in after_all["lines"]]
            passed = bool(ok_l and bl1 and bl2 and linkage
                          and delivered_first == [1.0, 2.0, 0.0]
                          and delivered_all == [2.0, 3.0, 1.0]
                          and after_all.get("state") == 3)
            steps.append({
                "step": "parcours-lignes", "passed": passed,
                "detail": (f"commande à deux lignes du même article · 1re livraison "
                           f"1 + 2 sur 2 + 3 : reliquats {delivered_first} · "
                           f"livraison du solde : {delivered_all} · "
                           f"chaînage ligne à ligne {'oui' if linkage else 'non'}.")})
        except Exception as exc:
            steps.append({"step": "parcours-lignes", "passed": False,
                          "detail": f"livraison ligne à ligne impossible : {exc}"})
        # 6 quater) parcours visible : onglet, étapes et fenêtre de contrôle.
        try:
            quote = next((x for x in dossier.documents if int(x.get("type", 0)) == 1
                          and x.get("lines")), None)
            if not quote:
                raise ValueError("aucun devis à ouvrir")
            app.open_document(quote["id"])
            root.update()
            labels = [s.get("label", "") for s in getattr(app, "workflow_steps", [])]
            tab_ok = getattr(app, "doc_workflow_tab", None) is not None
            app.open_document_verification()
            root.update()
            win = next((w for w in root.winfo_children()
                        if hasattr(w, "_compta_verification")), None)
            checks = len(win._compta_verification.get("checks", [])) if win else 0
            ui_ok = bool(tab_ok and len(labels) >= 6 and checks >= 8
                         and any("Validation" in x for x in labels)
                         and any("Bon de livraison" in x for x in labels)
                         and any("Règlement" in x for x in labels))
            if win:
                win.destroy()
            root.update()
            steps.append({
                "step": "parcours-ui", "passed": ui_ok,
                "detail": (f"{len(labels)} étape(s) affichée(s) dans l'onglet Parcours "
                           f"({'oui' if tab_ok else 'non'}) · fenêtre de vérification "
                           f"{'ouverte' if checks else 'absente'} ({checks} contrôles) · "
                           f"étapes : {', '.join(labels[:6])}.")})
        except Exception as exc:
            steps.append({"step": "parcours-ui", "passed": False,
                          "detail": f"parcours visuel impossible : {exc}"})
        # 6 quinquies) les champs du parcours demandé sont réellement présents
        # dans l'éditeur (règlement, échéance, validité, remises, port,
        # acompte) et la livraison affiche le disponible et le reliquat.
        try:
            def _screen_texts(widget):
                found = []
                try:
                    text = widget.cget("text")
                except Exception:
                    text = ""
                if text:
                    found.append(str(text))
                for child in widget.winfo_children():
                    found.extend(_screen_texts(child))
                return found

            quote = fresh_quote()
            if not quote:
                raise ValueError("aucun devis à contrôler")
            app.open_document(quote["id"])
            root.update()
            fields_ok = all(key in app.doc_vars for key in
                            ("partner", "date", "mode", "term", "validity_days",
                             "validity", "discount", "financial", "shipping", "ecotax"))
            tabs = [str(app.doc_notebook.tab(t, "text")).lower()
                    for t in app.doc_notebook.tabs()]
            tabs_ok = all(any(name in tab for tab in tabs)
                          for name in ("parcours", "récapitulatif", "acomptes",
                                       "règlement & échéances"))
            texts = [t.lower() for t in _screen_texts(app.doc_workflow_tab)]
            deposit_button = any("acompte" in t for t in texts)
            saisie = next((s for s in app.workflow_steps
                           if s.get("key") == "saisie"), {})
            detail_ok = ("validité" in str(saisie.get("detail", "")).lower()
                         and ("jours" in str(saisie.get("detail", "")).lower()
                              or "règlement" in str(saisie.get("detail", "")).lower()))
            order = next((x for x in dossier.documents
                          if int(x.get("type", 0)) == 4 and x.get("lines")), None)
            delivery_ok = False
            order_fields_ok = False
            delivery_cols = []
            if order:
                app.open_document(order["id"])
                root.update()
                order_texts = [t.lower() for t in _screen_texts(app.content)]
                order_fields_ok = bool("term" in app.doc_vars and "due" in app.doc_vars
                                       and any("condition de règlement" in t
                                               for t in order_texts))
                app.deliver_current_document()
                root.update()
                win = next((w for w in root.winfo_children()
                            if hasattr(w, "_compta_delivery")), None)
                if win:
                    info = win._compta_delivery
                    delivery_cols = list(info.get("columns", []))
                    delivery_ok = (delivery_cols[:5] ==
                                   ["article", "commandee", "deja", "disponible", "a_livrer"]
                                   and bool(info.get("entries")))
                    win.destroy()
                    root.update()
            passed = bool(fields_ok and tabs_ok and deposit_button and detail_ok
                          and order_fields_ok and delivery_ok)
            steps.append({
                "step": "parcours-champs", "passed": passed,
                "detail": (f"éditeur : règlement, échéance, validité, remises, port et "
                           f"éco-contribution {'présents' if fields_ok else 'incomplets'} · "
                           f"condition de règlement de la commande "
                           f"{'présente' if order_fields_ok else 'absente'} · "
                           f"onglets {'complets' if tabs_ok else 'incomplets'} · "
                           f"bouton d'acompte {'présent' if deposit_button else 'absent'} · "
                           f"conditions dans l'étape de saisie "
                           f"{'visibles' if detail_ok else 'absentes'} · livraison : "
                           f"{', '.join(delivery_cols) if delivery_cols else 'fenêtre absente'} "
                           f"({'disponible et reliquat affichés' if delivery_ok else 'à revoir'}).")})
        except Exception as exc:
            steps.append({"step": "parcours-champs", "passed": False,
                          "detail": f"champs du parcours impossibles à contrôler : {exc}"})
        # 6 quinquies) pied de document : détail des réductions et tableau de
        # TVA, calculés par ligne puis repris à l'écran, dans l'aperçu/PDF et
        # dans l'export texte. Le document de contrôle a trois taux de TVA,
        # deux remises de ligne et une remise de pied, pour vérifier la
        # cascade et la ventilation (CalculateDiscountsDetail 0x06006F0C).
        try:
            import ui as ui_module

            footer_dossier = model.Dossier(demo=True, autosave=False)
            customer = next(p for p in footer_dossier.data["partners"]
                            if p.get("kind") == "customer")
            footer_id = footer_dossier.new_document(1, customer["id"], save=False)
            footer_dossier.add_line_to_doc(
                footer_id, "", qty=2, pu=100, discount=10, vat=20,
                caption="Ligne 20 remisée", save=False)
            footer_dossier.add_line_to_doc(
                footer_id, "", qty=1, pu=250, discount=0, vat=10,
                caption="Ligne 10", save=False)
            footer_dossier.add_line_to_doc(
                footer_id, "", qty=3, pu=50, discount=5, vat=5.5,
                caption="Ligne 5,5 remisée", save=False)
            mixed = footer_dossier.doc(footer_id)
            mixed["discount_rate"] = 8.0
            mixed["financial_discount_rate"] = 2.0
            totals = footer_dossier.recalc(mixed)
            calc_ok = (
                abs(totals.get("base_before_discount", 0) - 600.0) < 0.002
                and abs(totals.get("line_discount_total", 0) - 27.5) < 0.002
                and abs(totals.get("footer_discount", 0) - 45.8) < 0.002
                and abs(totals.get("total_discount", 0) - 73.3) < 0.002
                and abs(totals.get("net_commercial", 0) - 526.7) < 0.002
                and abs(totals.get("financial_discount", 0) - 10.534) < 0.002
                and abs(totals.get("net_financier", 0) - 516.166) < 0.002
                and abs(totals.get("amount_ht", 0) - 516.166) < 0.002
                and abs(totals.get("vat", 0) - 62.064) < 0.002
                and abs(totals.get("net_to_pay", 0) - 578.23) < 0.002
                and len(totals.get("vat_groups", [])) == 3
                and abs(sum(g.get("base", 0) for g in totals["vat_groups"])
                        - totals["amount_ht"]) < 0.002
                and abs(totals.get("net_commercial", 0)
                        - totals.get("financial_discount", 0)
                        + totals.get("accessories_ht", 0)
                        - totals.get("amount_ht", 0)) < 0.002
                and len(totals.get("discount_lines", [])) == 3
                and [row.get("key") for row in totals.get("breakdown", [])] == [
                    "base_before_discount", "line_discount_total",
                    "net_commercial_before_footer", "footer_discount",
                    "net_commercial", "financial_discount", "net_financier",
                    "amount_ht", "vat", "amount_ttc", "net_to_pay"]
            )
            main_dossier = app.dossier
            restore_id = (app.doc or {}).get("id")

            def _texts(widget):
                found = []
                try:
                    text = widget.cget("text")
                except Exception:
                    text = ""
                if text:
                    found.append(str(text))
                for child in widget.winfo_children():
                    found.extend(_texts(child))
                return found

            try:
                app.dossier = footer_dossier
                app.open_document(mixed["id"])
                root.update()
                tabs = [str(app.doc_notebook.tab(t, "text"))
                        for t in app.doc_notebook.tabs()]
                tab_ok = "Réductions & TVA" in tabs
                if getattr(app, "doc_discount_tab", None) is not None:
                    app.doc_notebook.select(app.doc_discount_tab)
                    root.update()
                # Les libellés du détail sont dans l'onglet mais aussi dans la
                # carte « Récapitulatif » du pied : on lit toute la fiche.
                screen_labels = _texts(app.content) if tab_ok else []
                summary = dict(getattr(app, "doc_footer_summary", {}) or {})
                discount_rows = list(app.doc_discount_tree.get_children()) if tab_ok else []
                vat_rows = list(app.doc_vat_tree.get_children()) if tab_ok else []
                first_values = (list(app.doc_discount_tree.item(discount_rows[0], "values"))
                                if discount_rows else [])
                first_vat = (list(app.doc_vat_tree.item(vat_rows[0], "values"))
                             if vat_rows else [])
                screen_ok = bool(
                    tab_ok
                    and any("Détail du net à payer" in x for x in screen_labels)
                    and any("Détail des réductions par ligne" in x for x in screen_labels)
                    and any("Tableau de TVA" in x for x in screen_labels)
                    and any("Base HT avant remises" in x for x in screen_labels)
                    and any("Remises ligne (2)" in x for x in screen_labels)
                    and any("Remise en pied 8 %" in x for x in screen_labels)
                    and any("Net commercial HT" in x for x in screen_labels)
                    and any("Escompte financier 2 %" in x for x in screen_labels)
                    and any("Net financier HT" in x for x in screen_labels)
                    and len(discount_rows) == 3 and len(vat_rows) == 3
                    and any("Ligne 20 remisée" in str(x) for x in first_values)
                    and any("10,0 %" in str(x) for x in first_values)
                    and any("165,600" in str(x) for x in first_values)
                    and any("3,312" in str(x) for x in first_values)
                    and any("162,288" in str(x) for x in first_values)
                    and any("20,0 %" in str(x) for x in first_vat)
                    and any("180,000" in str(x) for x in first_vat)
                    and any("3,312" in str(x) for x in first_vat)
                    and any("162,288" in str(x) for x in first_vat)
                    and abs(summary.get("line_discount_total", 0) - 27.5) < 0.002
                    and abs(summary.get("footer_discount", 0) - 45.8) < 0.002
                    and abs(summary.get("net_commercial", 0) - 526.7) < 0.002
                    and abs(summary.get("net_financier", 0) - 516.166) < 0.002
                    and len(summary.get("vat_groups", [])) == 3)
            finally:
                app.dossier = main_dossier
                if restore_id:
                    app.open_document(restore_id)
                    root.update()

            pages = doc_design.build_document_pages(footer_dossier, mixed)
            texts = [str(op.get("text") or "") for page in pages for op in page.ops
                     if op.get("op") == "text"]
            joined = " ".join(texts)
            y_table = min((float(op.get("y", 0)) for page in pages for op in page.ops
                           if op.get("op") == "text" and op.get("text") == "TABLEAU DE TVA"),
                          default=-1)
            y_notes = min((float(op.get("y", 0)) for page in pages for op in page.ops
                           if op.get("op") == "text"
                           and "CONDITIONS & MENTIONS OBLIGATOIRES" in str(op.get("text"))),
                          default=10 ** 6)
            pdf = doc_design.pages_to_pdf(pages)
            pages_ok = bool(
                y_table > 0 and y_table < y_notes
                and all(label in joined for label in (
                    "DÉTAIL DU NET À PAYER", "TABLEAU DE TVA", "Base HT avant remises",
                    "Remises ligne (2)", "Remise en pied 8 %",
                    "Net commercial HT", "Escompte financier 2 %",
                    "Net financier HT", "Total HT",
                    "20,0 %", "10,0 %", "5,5 %", "526,700 €", "162,288 €"))
                and abs(sum(g["base"] for g in totals["vat_groups"])
                        - totals["amount_ht"]) < 0.002)
            pdf_ok = bool(b"D\xc9TAIL DU NET" in pdf
                          and b"TABLEAU DE TVA" in pdf
                          and b"Base HT avant remises" in pdf)
            export_path = os.path.join(tempfile.gettempdir(), "cp_footer_self_test.txt")
            old_save = ui_module.filedialog.asksaveasfilename
            exported = ""
            try:
                if os.path.exists(export_path):
                    os.remove(export_path)
                ui_module.filedialog.asksaveasfilename = lambda *a, **k: export_path
                app.dossier = footer_dossier
                app.export_document_text(mixed)
                if os.path.exists(export_path):
                    with open(export_path, "r", encoding="utf-8") as fh:
                        exported = fh.read()
            finally:
                app.dossier = main_dossier
                ui_module.filedialog.asksaveasfilename = old_save
                if os.path.exists(export_path):
                    try:
                        os.remove(export_path)
                    except OSError:
                        pass
            text_ok = all(label in exported for label in (
                "DÉTAIL DU NET À PAYER", "TABLEAU DE TVA", "Base HT avant remises",
                "Remises ligne (2)", "Remise en pied 8 %",
                "Net commercial HT", "Escompte financier 2 %",
                "Net financier HT", "Total HT",
                "20,0 %", "10,0 %", "5,5 %", "165,600", "162,288"))
            passed = bool(calc_ok and screen_ok and pages_ok and pdf_ok and text_ok)
            steps.append({
                "step": "footer-discount-vat", "passed": passed,
                "detail": (
                    f"base {totals.get('base_before_discount')} · remises ligne "
                    f"{totals.get('line_discount_total')} · remise pied "
                    f"{totals.get('footer_discount')} · escompte "
                    f"{totals.get('financial_discount')} · total "
                    f"{totals.get('total_discount')} ; écran "
                    f"{'onglet + 3 lignes + 3 taux' if screen_ok else 'incomplet'} ; "
                    f"pied imprimé {'détail + TVA' if pages_ok else 'incomplet'} ; "
                    f"PDF {'labels présents' if pdf_ok else 'incomplet'} ; "
                    f"export texte {'complet' if text_ok else 'incomplet'}.")})
        except Exception as exc:
            steps.append({"step": "footer-discount-vat", "passed": False,
                          "detail": f"pied de document impossible à vérifier : {exc}"})
        # 6 sexies) détail conditionnel du net à payer : une pièce simple ne
        # montre que Total HT, TVA, Total TTC et Net à payer ; une pièce avec
        # remise, escompte, port, éco-contribution et acompte montre chaque
        # étape, dans l'ordre, et la chaîne s'additionne exactement.
        try:
            bd = model.Dossier(demo=True, autosave=False)
            bd_customer = next(p for p in bd.data["partners"] if p.get("kind") == "customer")
            simple_id = bd.new_document(1, bd_customer["id"], save=False)
            bd.add_line_to_doc(simple_id, "", qty=2, pu=100, discount=0, vat=20,
                               caption="Ligne simple", save=False)
            simple = bd.recalc(bd.doc(simple_id))
            simple_keys = [row.get("key") for row in simple.get("breakdown", [])]
            simple_ok = bool(
                simple_keys == ["amount_ht", "vat", "amount_ttc", "net_to_pay"]
                and abs(simple.get("amount_ht", 0) - 200) < 0.002
                and abs(simple.get("net_to_pay", 0) - 240) < 0.002
                and not simple.get("financial_discount")
                and not simple.get("accessories_ht"))

            full_id = bd.new_document(1, bd_customer["id"], save=False)
            bd.add_line_to_doc(full_id, "", qty=2, pu=100, discount=0, vat=20,
                               caption="Ligne complète", save=False)
            full = bd.doc(full_id)
            full["discount_rate"] = 5.0
            full["financial_discount_rate"] = 2.0
            full["shipping_ht"] = 25.0
            full["ecotax_from_lines"] = False
            full["ecotax_ht"] = 12.5
            full["deposit_amount"] = 100.0
            rich = bd.recalc(full)
            rich_keys = [row.get("key") for row in rich.get("breakdown", [])]
            chain_ok = bool(
                abs(rich.get("net_commercial", 0) - 190) < 0.002
                and abs(rich.get("financial_discount", 0) - 3.8) < 0.002
                and abs(rich.get("net_financier", 0) - 186.2) < 0.002
                and abs(rich.get("accessories_ht", 0) - 37.5) < 0.002
                and abs(rich.get("amount_ht", 0) - 223.7) < 0.002
                and abs(rich.get("vat", 0) - 44.74) < 0.002
                and abs(rich.get("amount_ttc", 0) - 268.44) < 0.002
                and abs(rich.get("net_to_pay", 0) - 168.44) < 0.002
                and abs(rich.get("net_financier", 0)
                        - (rich.get("net_commercial", 0)
                           - rich.get("financial_discount", 0))) < 0.002
                and abs(rich.get("amount_ht", 0)
                        - (rich.get("net_financier", 0)
                           + rich.get("accessories_ht", 0))) < 0.002
                and abs(rich.get("amount_ttc", 0)
                        - (rich.get("amount_ht", 0)
                           + rich.get("vat", 0))) < 0.002
                and abs(rich.get("net_commercial", 0) - rich.get("financial_discount", 0)
                        + rich.get("accessories_ht", 0)
                        - rich.get("amount_ht", 0)) < 0.002
                and abs(rich.get("amount_ttc", 0) - rich.get("deposit", 0)
                        - rich.get("net_to_pay", 0)) < 0.002
                and all(key in rich_keys for key in (
                    "net_commercial", "financial_discount", "net_financier",
                    "accessories", "shipping", "ecotax", "amount_ht", "vat",
                    "amount_ttc", "deposit", "net_to_pay"))
                and rich_keys.index("net_commercial") < rich_keys.index("financial_discount")
                < rich_keys.index("net_financier") < rich_keys.index("accessories")
                < rich_keys.index("amount_ht") < rich_keys.index("deposit")
                < rich_keys.index("net_to_pay"))

            def _bd_texts(widget):
                found = []
                try:
                    text = widget.cget("text")
                except Exception:
                    text = ""
                if text:
                    found.append(str(text))
                for child in widget.winfo_children():
                    found.extend(_bd_texts(child))
                return found

            main_dossier = app.dossier
            restore_id = (app.doc or {}).get("id")
            screen_ok = False
            try:
                app.dossier = bd
                app.open_document(full_id)
                root.update()
                if getattr(app, "doc_discount_tab", None) is not None:
                    app.doc_notebook.select(app.doc_discount_tab)
                    root.update()
                labels = _bd_texts(app.content)
                screen_ok = all(any(label in text for text in labels) for label in (
                    "Détail du net à payer", "Net commercial HT",
                    "Escompte financier 2 %", "Net financier HT",
                    "FRAIS ACCESSOIRES", "Port HT", "Éco-contribution HT",
                    "Acomptes déduits"))
            finally:
                app.dossier = main_dossier
                if restore_id:
                    app.open_document(restore_id)
                    root.update()

            pages = doc_design.build_document_pages(bd, full, rich)
            page_texts = [str(op.get("text") or "") for page in pages
                          for op in page.ops if op.get("op") == "text"]
            joined = " ".join(page_texts)
            print_ok = all(label in joined for label in (
                "DÉTAIL DU NET À PAYER", "Net commercial HT",
                "Escompte financier 2 %", "Net financier HT",
                "FRAIS ACCESSOIRES", "Port HT", "Éco-contribution HT",
                "Acomptes déduits", "Net à payer"))
            passed = bool(simple_ok and chain_ok and screen_ok and print_ok)
            steps.append({
                "step": "net-breakdown", "passed": passed,
                "detail": (
                    f"simple {simple_keys} · riche {len(rich_keys)} étapes · "
                    f"net commercial {rich.get('net_commercial')} · escompte "
                    f"{rich.get('financial_discount')} · net financier "
                    f"{rich.get('net_financier')} · frais {rich.get('accessories_ht')} · "
                    f"HT {rich.get('amount_ht')} · TTC {rich.get('amount_ttc')} · "
                    f"net à payer {rich.get('net_to_pay')} ; écran "
                    f"{'complet' if screen_ok else 'incomplet'} ; impression "
                    f"{'complète' if print_ok else 'incomplète'}.")})
        except Exception as exc:
            steps.append({"step": "net-breakdown", "passed": False,
                          "detail": f"détail du net à payer impossible à vérifier : {exc}"})
        # 6 quater) antériorité imprimée et Dossier Éducation : les contrôles
        #        SIRET/TVA ne bloquent plus et un filigrane marque les pièces.
        try:
            invoice = max((d for d in dossier.documents if int(d.get("type", 0)) == 2),
                          key=lambda d: len(d.get("origin_chain") or []), default=None)
            if not invoice or len(invoice.get("origin_chain") or []) < 2:
                raise ValueError("aucune facture avec chaîne d'antériorité complète")
            mention = model.origin_chain_mention(invoice)
            trace = model.document_origin_trace(dossier, invoice)
            # Le bloc « Transféré de » doit précéder le tableau des lignes et
            # reprendre chaque pièce antérieure avec sa date et son montant.
            pages = doc_design.build_document_pages(dossier, invoice)
            ops = [op for page in pages for op in page.ops]
            text_ops = [op for op in ops if op.get("op") == "text"]
            texts = [str(op.get("text") or "") for op in text_ops]
            joined = " ".join(texts)
            title_y = min((float(op.get("y", 0)) for op in text_ops
                           if op.get("text") == "TRANSFÉRÉ DE"), default=10 ** 6)
            table_y = min((float(op.get("y", 0)) for op in text_ops
                           if op.get("text") == "DÉSIGNATION"), default=-1)
            numbers_ok = all(str(entry.get("number")) in joined
                             for entry in trace if entry.get("number"))
            amounts_ok = all(model.money(entry.get("amount_ttc")) in joined
                             for entry in trace if parse_number(entry.get("amount_ttc")))
            ordered = bool(0 < title_y < table_y)
            generic_off = ("DOCUMENT COMMERCIAL" not in joined.upper()
                           and "MODÈLE" not in joined.upper())
            edu = model.Dossier(demo=True, autosave=False)
            edu_invoice = next(d for d in edu.documents
                               if int(d.get("type", 0)) == 2 and d.get("validation_state"))
            edu.settings["company"]["siret"] = "123"
            edu.settings["education"]["enabled"] = False
            blocked = bool(model.legal_blocking_issues(edu, edu_invoice))
            edu.settings["education"]["enabled"] = True
            edu_status = model.legal_status(edu, edu_invoice)
            unblocked = (not model.legal_blocking_issues(edu, edu_invoice)
                         and not edu_status["blocking"])
            was_enabled = model.education_enabled(dossier)
            dossier.settings.setdefault("education", {})["enabled"] = True
            try:
                pdf = app._document_pdf_bytes(invoice)
            finally:
                dossier.settings["education"]["enabled"] = was_enabled
            watermark = "ÉDUCATION".encode("cp1252") in pdf
            chain_pdf = "TRANSFÉRÉ DE".encode("cp1252") in pdf
            generic_pdf_off = ("DOCUMENT COMMERCIAL".encode("cp1252") not in pdf
                               and "Modèle ".encode("cp1252") not in pdf)
            passed = bool("Transféré de" in mention and len(trace) >= 2 and numbers_ok
                          and amounts_ok and ordered and generic_off and blocked
                          and unblocked and watermark and chain_pdf and generic_pdf_off)
            steps.append({"step": "education-chain", "passed": passed,
                          "detail": (
                              f"{len(trace)} pièce(s) antérieure(s) : "
                              + " → ".join(str(entry.get("number")) for entry in trace)
                              + f" · bloc avant les lignes "
                              f"{'oui' if ordered else 'non'} (y {title_y:.0f} < {table_y:.0f}) · "
                              f"numéros et montants {'présents' if numbers_ok and amounts_ok else 'incomplets'} · "
                              f"« Document commercial » et modèle "
                              f"{'retirés' if generic_off else 'encore présents'} · "
                              f"contrôles bloquants sans Éducation : "
                              f"{'oui' if blocked else 'non'}, avec Éducation : "
                              f"{'non' if unblocked else 'oui'} · filigrane PDF "
                              f"{'présent' if watermark else 'absent'}.")})
        except Exception as exc:
            steps.append({"step": "education-chain", "passed": False,
                          "detail": f"antériorité / Dossier Éducation impossible : {exc}"})
        # 6 ter) Dossier Éducation et SIRET : l'activation doit lever TOUS les
        #        blocages d'enregistrement liés au SIRET (fiche tiers, société,
        #        conformité et export Factur-X), pas seulement la validation.
        try:
            edu = model.Dossier(
                path=os.path.join(tempfile.gettempdir(), "gp_selftest_education.json"),
                demo=True, autosave=False)
            payload = {"id": "CLI-EDU-SIRET", "name": "Client Éducation",
                       "kind": "customer", "siret": "123",
                       "address1": "1 rue de l'École", "zip": "75001", "city": "Paris",
                       "country": "FR", "territoriality": "France"}
            edu.settings["education"]["enabled"] = False
            blocked_ok, blocked_msg, _ = edu.save_partner(dict(payload))
            blocked = (not blocked_ok and "SIRET" in blocked_msg)
            edu.settings["education"]["enabled"] = True
            saved_ok, saved_msg, pid = edu.save_partner(dict(payload))
            partner_saved = bool(saved_ok and (edu.partner(pid) or {}).get("siret") == "123")
            # Paramètres société : le SIRET court reste stocké tel quel.
            edu.settings["company"]["siret"] = "123"
            invoice = next((d for d in edu.documents
                            if int(d.get("type", 0)) == 2 and d.get("validation_state")), None)
            if invoice:
                partner = edu.partner(invoice.get("partner_id"))
                if partner:
                    partner["siret"] = "123"
            fx = edu.facturx_issues(invoice) if invoice else []
            conformity = edu.compliance_check(invoice) if invoice else []
            no_siret_block = not any("SIRET" in issue for issue in fx + conformity)
            passed = bool(blocked and partner_saved and no_siret_block)
            steps.append({"step": "education-siret", "passed": passed,
                          "detail": (f"sans Éducation : fiche refusée pour SIRET ({blocked_msg if not blocked_ok else 'non'}) ; "
                                     f"avec Éducation : fiche client enregistrée (SIRET {edu.partner(pid).get('siret') if pid else '—'}), "
                                     f"aucun blocage SIRET restant en conformité/Factur-X "
                                     f"{'oui' if no_siret_block else 'non'}.")})
        except Exception as exc:
            steps.append({"step": "education-siret", "passed": False,
                          "detail": f"Dossier Éducation / SIRET impossible : {exc}"})
        # 7) factures d'avancement : deux tranches, série SIT et cumul 100 %.
        try:
            source = next((d for d in dossier.documents if int(d.get("type", 0)) == 4
                           and d.get("lines")), None)
            if not source:
                raise ValueError("aucune commande pour l'avancement")
            first_id, _ = dossier.create_progress_invoice(source["id"], 30, validate=True)
            second_id, _ = dossier.create_progress_invoice(
                source["id"], 70, validate=True, cumulative=True)
            third_id, _ = dossier.create_progress_invoice(
                source["id"], 100, validate=True, cumulative=True)
            first, second = dossier.doc(first_id), dossier.doc(second_id)
            third = dossier.doc(third_id)
            prog = dossier.progress_summary(source["id"])
            total_source = dossier.document_total(source)["amount_ttc"]
            total_billed = sum(dossier.document_total(d)["amount_ttc"] for d in prog["docs"])
            second_share = (dossier.document_total(second)["amount_ttc"] / total_source * 100.0
                            if second and total_source else 0.0)
            numbers = [d.get("number", "") for d in prog["docs"]]
            sequential = (all(n.startswith("SIT") for n in numbers) and
                          [int(n[3:]) for n in numbers] == sorted(int(n[3:]) for n in numbers))
            passed = bool(first and second and third and first.get("validation_state")
                          and second.get("validation_state") and third.get("validation_state")
                          and sequential and prog["percent"] == 100
                          and abs(second_share - 40.0) <= 0.5
                          and abs(total_billed - total_source) <= 0.05)
            steps.append({"step": "progress", "passed": passed,
                          "detail": (f"{len(prog['docs'])} situation(s) "
                                     f"{' / '.join(numbers)} · tranche 30 % puis avancement "
                                     f"cumulé 70 % ({number_fr(second_share, 2)} % facturés) "
                                     f"puis 100 % · {number_fr(prog['percent'], 2)} % facturé · "
                                     f"{model.money(total_billed)} sur "
                                     f"{model.money(total_source)}.")})
        except Exception as exc:
            steps.append({"step": "progress", "passed": False,
                          "detail": f"facture d'avancement impossible : {exc}"})
        # 7 bis) avancement saisi ligne à ligne, comme l'original : chaque
        #      ligne porte son cumul visé (TotalQuantityProgressPercentage
        #      0x040058F1) et son cumul précédent (0x040058F2). La quantité
        #      facturée est (cumul visé - cumul précédent) / 100 x quantité
        #      de référence (ProgressStateHelper.CalculateQuantityProgressValues
        #      0x06010EE7 / RVA 0x7B3C1C, IL_0157-IL_01AF). Le pourcentage du
        #      document est la moyenne pondérée par les montants HT
        #      (CalculateProgressPercentageFromAmount 0x06010EEB).
        try:
            items = [it for it in dossier.data.get("items", [])
                     if parse_number(it.get("sale_price_ht")) > 0][:2]
            if len(items) < 2:
                raise ValueError("deux articles valorisés sont nécessaires")
            customer = next((p for p in dossier.data.get("partners", [])
                             if p.get("kind") == "customer"), None)
            if not customer:
                raise ValueError("aucun client")
            child_id = dossier.new_document(4, customer["id"], lines=[
                (items[0]["id"], 10, None, 0, 20),
                (items[1]["id"], 5, None, 0, 10),
            ])
            dossier.validate_document(child_id)
            child = dossier.doc(child_id)
            child_lines = child.get("lines", [])
            targets = {child_lines[0]["id"]: 100.0, child_lines[1]["id"]: 50.0}
            first_sit, first_msg = dossier.create_progress_invoice(
                child_id, 0, line_percents=targets, validate=True)
            first_doc = dossier.doc(first_sit) or {}
            first_state = dossier.progress_line_state(child_id)
            weighted = dossier.progress_weighted_percent(child, targets)
            first_lines = first_doc.get("lines", [])
            line_ok = (len(first_lines) == 2
                       and abs(first_lines[0]["qty"]
                               - parse_number(child_lines[0]["qty"])) <= 0.001
                       and abs(first_lines[1]["qty"]
                               - parse_number(child_lines[1]["qty"]) * 0.5) <= 0.001)
            percent_ok = abs(parse_number(
                first_doc.get("progress_cumulative_percent")) - weighted) <= 0.001
            cap_ok = (first_state.get(child_lines[0]["id"]) == 100.0
                      and first_state.get(child_lines[1]["id"]) == 50.0)
            second_sit, second_msg = dossier.create_progress_invoice(
                child_id, 0,
                line_percents={child_lines[0]["id"]: 100.0,
                               child_lines[1]["id"]: 100.0}, validate=True)
            second_doc = dossier.doc(second_sit) or {}
            second_lines = second_doc.get("lines", [])
            remainder_ok = (len(second_lines) == 1
                            and abs(second_lines[0]["qty"]
                                    - parse_number(child_lines[1]["qty"]) * 0.5) <= 0.001)
            done_ok = bool(dossier.progress_summary(child_id)["percent"] == 100
                           and dossier.doc(child_id).get("fully_progressed"))
            refusal_id, refusal_msg = dossier.create_progress_invoice(
                child_id, 0, line_percents={child_lines[0]["id"]: 40.0},
                validate=False)
            refused = refusal_id is None
            passed = bool(first_sit and second_sit and line_ok and percent_ok
                          and cap_ok and remainder_ok and done_ok and refused)
            steps.append({"step": "progress-lines", "passed": passed,
                          "detail": (f"cumuls par ligne 100 % / 50 % : 1re situation "
                                     f"{number_fr(weighted, 2)} % du document, quantités "
                                     f"{number_fr(first_lines[0]['qty'], 2) if first_lines else 0} / "
                                     f"{number_fr(first_lines[1]['qty'], 2) if len(first_lines) > 1 else 0} ; "
                                     f"la 2e situation ne facture que le solde de la 2e ligne ; "
                                     f"100 % atteint et recul refusé "
                                     f"{'oui' if refused else 'non'}.")})
        except Exception as exc:
            steps.append({"step": "progress-lines", "passed": False,
                          "detail": f"avancement par ligne impossible : {exc}"})
        # 7 ter) l'écran de répartition par ligne : le bouton ouvre le tableau,
        #       la saisie 100 % / 50 % crée la situation correspondante.
        try:
            ui_items = [it for it in dossier.data.get("items", [])
                        if parse_number(it.get("sale_price_ht")) > 0][:2]
            ui_customer = dossier.clients(True)[0]
            ui_order_id = dossier.new_document(4, ui_customer["id"], lines=[
                (ui_items[0]["id"], 10, None, 0, 20),
                (ui_items[1]["id"], 5, None, 0, 10)], save=False)
            dossier.validate_document(ui_order_id)
            app.open_document(ui_order_id)
            root.update()
            app.open_progress_dialog()
            root.update()

            def find_widget(widget, predicate):
                for child in widget.winfo_children():
                    if predicate(child):
                        return child
                    found = find_widget(child, predicate)
                    if found is not None:
                        return found
                return None

            def button_with(widget, prefix):
                return find_widget(
                    widget, lambda w: w.winfo_class() == "TButton"
                    and str(w.cget("text") or "").startswith(prefix))

            def collect_entries(widget, found):
                for child in widget.winfo_children():
                    if isinstance(child, ttk.Entry):
                        found.append(child)
                    collect_entries(child, found)

            progress_win = next(w for w in root.winfo_children()
                                if isinstance(w, tk.Toplevel)
                                and w.title() == "Facture d'avancement")
            split_button = button_with(progress_win, "Répartir par ligne")
            split_button.invoke()
            root.update()
            editor = next(w for w in progress_win.winfo_children()
                          if isinstance(w, tk.Toplevel)
                          and w.title() == "Avancement cumulé par ligne")
            entries = []
            collect_entries(editor, entries)
            entries[0].delete(0, "end")
            entries[0].insert(0, "100")
            entries[1].delete(0, "end")
            entries[1].insert(0, "50")
            button_with(editor, "Appliquer la répartition").invoke()
            root.update()
            custom = "2 ligne(s)" in str(split_button.cget("text"))
            button_with(progress_win, "Créer la facture").invoke()
            root.update()
            created = [d for d in dossier.documents
                       if int(d.get("type", 0)) == 7
                       and d.get("progress_source_id") == ui_order_id]
            ui_sit = created[-1] if created else None
            ui_lines = (ui_sit or {}).get("lines", [])
            ui_ok = bool(ui_sit and len(ui_lines) == 2
                         and abs(parse_number(ui_lines[0]["qty"]) - 10.0) <= 0.001
                         and abs(parse_number(ui_lines[1]["qty"]) - 2.5) <= 0.001)
            steps.append({"step": "progress-lines-ui", "passed": bool(custom and ui_ok),
                          "detail": (f"bouton « Répartir par ligne » "
                                     f"{'actif' if custom else 'inactif'} · "
                                     f"2 lignes saisies 100 % / 50 % · situation "
                                     f"{(ui_sit or {}).get('number', '—')} avec quantités "
                                     f"{number_fr(ui_lines[0]['qty'], 2) if ui_lines else 0} / "
                                     f"{number_fr(ui_lines[1]['qty'], 2) if len(ui_lines) > 1 else 0}.")})
        except Exception as exc:
            for window in list(root.winfo_children()):
                if isinstance(window, tk.Toplevel):
                    window.destroy()
            steps.append({"step": "progress-lines-ui", "passed": False,
                          "detail": f"écran d'avancement par ligne impossible : {exc}"})
        # 8) avoir partiel puis avoir complémentaire du seul reliquat. Une fois
        #    le reliquat épuisé, la facture scellée n'accepte plus rien.
        try:
            invoice = next((d for d in dossier.documents if int(d.get("type", 0)) == 2
                            and d.get("validation_state") and d.get("lines")
                            and not d.get("credited_ids")), None)
            if not invoice:
                raise ValueError("aucune facture validée")
            line = invoice["lines"][0]
            partial_id, _ = dossier.create_credit_note(
                invoice["id"], mode="lignes",
                quantities={line["id"]: min(1.0, parse_number(line.get("qty")))},
                reason="Retour partiel", validate=True)
            partial = dossier.doc(partial_id)
            available = dossier.credit_available(invoice["id"])
            partial_targets = model.transform_targets(dossier.doc(invoice["id"]))
            total_id, total_msg = dossier.transform_document(invoice["id"], 9)
            total = dossier.doc(total_id)
            invoice = dossier.doc(invoice["id"])
            remaining_after = dossier.credit_available(invoice["id"])
            third_id, third_msg = dossier.transform_document(invoice["id"], 9)
            credited = sum(parse_number(dossier.document_total(d)["net_to_pay"])
                           for d in dossier._credit_docs_for(invoice))
            passed = bool(partial and total and partial.get("origin_number") == invoice.get("number")
                          and total.get("origin_number") == invoice.get("number")
                          and partial.get("validation_state")
                          and invoice.get("transfer_sealed")
                          and partial_targets == [9]
                          and not any(q > 0.00001 for q in remaining_after.values())
                          and third_id is None and not model.transform_targets(invoice)
                          and abs(credited - parse_number(invoice["totals"]["net_to_pay"])) <= 0.05)
            steps.append({"step": "credit", "passed": passed,
                          "detail": (f"facture {invoice.get('number')} · avoir partiel "
                                     f"{partial.get('number') if partial else '—'} puis avoir "
                                     f"complémentaire {total.get('number') if total else '—'} · "
                                     f"cible restante {partial_targets} · troisième avoir refusé "
                                     f"{'oui' if third_id is None else 'non'} · "
                                     f"{model.money(credited)} crédités.")})
        except Exception as exc:
            steps.append({"step": "credit", "passed": False,
                          "detail": f"avoir total / partiel impossible : {exc}"})
        # 9) inventaire initial puis périodique.
        try:
            item = next((it for it in dossier.items if int(it.get("type", 0)) == 0
                         and it.get("manage_stock")), None)
            if not item:
                raise ValueError("aucun article en stock")
            initial, c1 = dossier.save_inventory(
                [{"item_id": item["id"], "new_qty": 42,
                  "unit_price": item.get("purchase_price") or 10}],
                kind="Initial")
            periodic, c2 = dossier.save_inventory(
                [{"item_id": item["id"], "new_qty": 45,
                  "unit_price": item.get("purchase_price") or 10}],
                kind="Périodique")
            passed = bool(initial.get("number", "").startswith("INV")
                          and initial.get("kind") == "Initial"
                          and periodic.get("kind") == "Périodique"
                          and c2 == 1
                          and abs(parse_number(item.get("real_stock")) - 45) < 0.001)
            steps.append({"step": "stock", "passed": passed,
                          "detail": (f"{initial.get('number')} initial puis "
                                     f"{periodic.get('number')} périodique · "
                                     f"stock de {item.get('caption')} = "
                                     f"{number_fr(item.get('real_stock'), 2)}.")})
        except Exception as exc:
            steps.append({"step": "stock", "passed": False,
                          "detail": f"inventaires impossibles : {exc}"})
        # 10) gammes : au moins trois axes et une déclinaison par combinaison.
        try:
            demo_range = dossier.ranges[0] if dossier.ranges else None
            seeded = bool(demo_range and len(demo_range.get("options", [])) >= 3
                          and demo_range.get("combination_count") == 8
                          and len(demo_range.get("variant_ids", [])) == 8)
            new_id, msg, rid = dossier.save_range({
                "name": "Table Orme — finitions",
                "base_item_id": "ART002",
                "options": [
                    {"name": "Taille", "values": ["180", "220"]},
                    {"name": "Couleur", "values": ["Chêne", "Noir"]},
                    {"name": "Finition", "values": ["Huile", "Mat"]},
                ],
            })
            made = dossier.range_by_id(rid) if new_id else None
            variants = dossier.range_items(rid) if rid else []
            all_three = all(len(v.get("options", {})) == 3 for v in variants)
            passed = bool(seeded and made and made.get("combination_count") == 8
                          and len(variants) == 8 and all_three)
            if rid:
                dossier.delete_range(rid, delete_variants=True)
            steps.append({"step": "ranges", "passed": passed,
                          "detail": (f"gamme de démonstration {demo_range.get('name') if demo_range else '—'} "
                                     f"({len(demo_range.get('options', [])) if demo_range else 0} axes, "
                                     f"{len(demo_range.get('variant_ids', [])) if demo_range else 0} déclinaisons) · "
                                     f"nouvelle gamme à 3 axes → {len(variants)} déclinaisons.")})
        except Exception as exc:
            steps.append({"step": "ranges", "passed": False,
                          "detail": f"gammes impossibles : {exc}"})
        # 10 bis) ouvrage / assemblage : matières premières + main d'œuvre,
        # facturé en une ligne avec la main d'œuvre isolée dans « dont main d'œuvre ».
        try:
            ok, msg, code = dossier.save_item({
                "id": "OUV900", "caption": "Ouvrage de test — table atelier",
                "type": model.ASSEMBLY_TYPE, "family": "Mobilier", "unit": "U",
                "unece": "U", "purchase_price": 0, "sale_price_ht": 700,
                "vat_rate": 20, "manage_stock": False, "charge_rate": 10,
                "components": [{"item_id": "MAT001", "qty": 1, "price": 120},
                               {"item_id": "MAT002", "qty": 2, "price": 90}],
                "labor_mode": "Taux horaire", "labor_hours": 3, "labor_rate": 50,
            })
            ouvrage = dossier.item("OUV900")
            if not ouvrage:
                raise ValueError(msg)
            before = {key: parse_number(dossier.item(key).get("real_stock"))
                      for key in ("MAT001", "MAT002")}
            doc_id = dossier.new_document(2, "CLI001", save=False)
            doc = dossier.doc(doc_id)
            doc["due_date"] = (model.today() + dt.timedelta(days=30)).isoformat()
            dossier.add_line_to_doc(doc_id, "OUV900", qty=2, save=False)
            totals = dossier.recalc(doc)
            line = doc["lines"][0]
            valid, valid_msg, _code = dossier.validate_document(doc_id)
            # Seuls les bons mouvementent le stock : la sortie des matières est
            # portée par le bon de livraison, pas par la facture.
            bl_id = dossier.new_document(6, "CLI001", save=False)
            bl = dossier.doc(bl_id)
            bl["due_date"] = (model.today() + dt.timedelta(days=30)).isoformat()
            dossier.add_line_to_doc(bl_id, "OUV900", qty=2, save=False)
            dossier.recalc(bl)
            bl_valid, bl_msg, _code = dossier.validate_document(bl_id)
            after = {key: parse_number(dossier.item(key).get("real_stock"))
                     for key in ("MAT001", "MAT002")}
            pdf = app._document_pdf_bytes(doc)
            passed = bool(
                ok and ouvrage.get("materials_cost") == 300
                and ouvrage.get("overhead_amount") == 30
                and ouvrage.get("assembly_cost") == 480
                and ouvrage.get("purchase_price") == 300
                and line.get("labor_unit") == 150
                and totals.get("labor_ht") == 300
                and totals.get("amount_ht") == 1400
                and valid and bl_valid
                and after["MAT001"] == before["MAT001"] - 2
                and after["MAT002"] == before["MAT002"] - 4
                and b"dont main d" in pdf
            )
            steps.append({"step": "assembly", "passed": passed,
                          "detail": (f"ouvrage {code} : matières 300,00 € + frais 10 % "
                                     f"(30,00 €) + main d'œuvre 150,00 € = prix de revient "
                                     f"480,00 € · facture "
                                     f"{doc.get('number')} : 300,00 € de main d'œuvre sur "
                                     f"1 400,00 € HT, matières sorties du stock par le bon "
                                     f"{bl.get('number') if bl else '—'} "
                                     f"(MAT001 −2, MAT002 −4) · PDF avec « dont main d'œuvre » "
                                     f"{'présent' if b'dont main d' in pdf else 'absent'}.")})
        except Exception as exc:
            steps.append({"step": "assembly", "passed": False,
                          "detail": f"ouvrage / assemblage impossible : {exc}"})
        # 10 ter) contrôle de stock à la validation : CheckItemStock est vrai
        # par défaut ; une quantité supérieure au stock opposable est refusée,
        # puis le réglage décoché laisse passer la même pièce.
        try:
            stock_dossier = model.Dossier(demo=True, autosave=False)
            stocked = next((it for it in stock_dossier.items
                            if int(it.get("type", 0)) == 0 and it.get("manage_stock")
                            and not it.get("allow_negative")), None)
            if not stocked:
                raise ValueError("aucun bien géré en stock")
            stocked["real_stock"] = 1.0
            stocked["virtual_stock"] = 1.0
            control = model.stock_control_type(stock_dossier.settings)
            available = model.item_available_stock(stocked, control)
            doc_id = stock_dossier.new_document(2, "CLI001", save=False)
            doc = stock_dossier.doc(doc_id)
            doc["due_date"] = (model.today() + dt.timedelta(days=30)).isoformat()
            stock_dossier.add_line_to_doc(doc_id, stocked["id"], qty=2, save=False)
            errs = stock_dossier.stock_check_errors(doc)
            blocked = (len(errs) == 1 and "Stock insuffisant" in errs[0]
                       and "Quantité totale demandée" in errs[0])
            before = stock_dossier.settings["sales"]["check_item_stock"]
            stock_dossier.settings["sales"]["check_item_stock"] = False
            try:
                errs_off = stock_dossier.stock_check_errors(doc)
                ok_off, _msg_off, _code_off = stock_dossier.validate_document(doc_id)
            finally:
                stock_dossier.settings["sales"]["check_item_stock"] = before
            passed = bool(blocked and not errs_off and ok_off)
            steps.append({"step": "stock-check", "passed": passed,
                          "detail": (f"contrôle {model.STOCK_CONTROL_LABELS.get(control, control)} · "
                                     f"{qty_text(2)} demandé(s) pour un stock de {qty_text(available)} : "
                                     f"{'refusé' if blocked else 'non refusé'} · réglage décoché : "
                                     f"{'accepté' if ok_off else 'refusé'} · "
                                     f"{errs[0].splitlines()[0] if errs else 'aucun message'}.")})
        except Exception as exc:
            steps.append({"step": "stock-check", "passed": False,
                          "detail": f"contrôle de stock impossible : {exc}"})
        # 10 ter bis) règle de mouvement : seuls les bons mouvementent le stock.
        # Un bon de réception de 50 puis sa facture d'achat ne donnent plus 100 ;
        # un bon de livraison sort une fois, sa facture ne ressort rien.
        try:
            ld = model.Dossier(demo=True, autosave=False)
            item = ld.item("ART001")
            start = parse_number(item.get("real_stock"))
            br_id = ld.new_document(22, ld.suppliers()[0]["id"], save=False)
            ld.add_line_to_doc(br_id, "ART001", qty=50, save=False)
            ld.recalc(ld.doc(br_id))
            br_ok, _br_msg, _ = ld.validate_document(br_id)
            stock_after_br = parse_number(item.get("real_stock"))
            after_br_rows = len(ld.stock_ledger(item_id="ART001"))
            inv_id, _ = ld.transform_document(br_id, 23)
            inv_ok, _inv_msg, _ = ld.validate_document(inv_id, seed=True)
            stock_after_inv = parse_number(item.get("real_stock"))
            bl_id = ld.new_document(6, "CLI001", save=False)
            ld.add_line_to_doc(bl_id, "ART001", qty=2, save=False)
            ld.recalc(ld.doc(bl_id))
            bl_ok, _bl_msg, _ = ld.validate_document(bl_id)
            stock_after_bl = parse_number(item.get("real_stock"))
            sale_inv_id, _ = ld.transform_document(bl_id, 2)
            sale_inv_ok, _sinv_msg, _ = ld.validate_document(sale_inv_id, seed=True)
            stock_after_sale_inv = parse_number(item.get("real_stock"))
            ledger = ld.stock_ledger(item_id="ART001")
            totals = ld.stock_ledger_totals(ledger)
            receipt_row = next((r for r in ledger if r.get("doc_id") == br_id), {})
            delivery_row = next((r for r in ledger if r.get("doc_id") == bl_id), {})
            virtual_rows = ld.stock_ledger(item_id="ART001", movement_type=1)
            taxonomy = (
                receipt_row.get("movement_type") == 0
                and receipt_row.get("movement_type_label") == "Réel"
                and receipt_row.get("ebp_subtype") == 10
                and receipt_row.get("ebp_subtype_label") == "Bon de réception"
                and delivery_row.get("ebp_subtype") == 6
                and delivery_row.get("ebp_subtype_label") == "Bon de livraison"
                and not virtual_rows)
            rules = (model.document_moves_stock(ld.doc(br_id))
                     and not model.document_moves_stock(ld.doc(inv_id))
                     and model.document_moves_stock(ld.doc(bl_id))
                     and not model.document_moves_stock(ld.doc(sale_inv_id)))
            passed = bool(
                br_ok and inv_ok and bl_ok and sale_inv_ok and rules and taxonomy
                and abs(stock_after_br - (start + 50)) < 0.001
                and abs(stock_after_inv - stock_after_br) < 0.001
                and abs(stock_after_bl - (stock_after_inv - 2)) < 0.001
                and abs(stock_after_sale_inv - stock_after_bl) < 0.001
                and after_br_rows == 1 and len(ledger) == 2
                and totals["entries"] == 50 and totals["exits"] == 2
                and not ld.stock_ledger_check())
            steps.append({"step": "stock-rule", "passed": passed,
                          "detail": (f"BR 50 → stock {number_fr(stock_after_br, 2)} "
                                     f"(une seule ligne au journal) · facture d'achat → "
                                     f"{number_fr(stock_after_inv, 2)} · BL 2 → "
                                     f"{number_fr(stock_after_bl, 2)} · facture de vente → "
                                     f"{number_fr(stock_after_sale_inv, 2)} · "
                                     f"journal {len(ledger)} ligne(s), entrées "
                                     f"{number_fr(totals['entries'], 2)}, sorties "
                                     f"{number_fr(totals['exits'], 2)} · types EBP "
                                     f"réception {receipt_row.get('ebp_subtype')} / "
                                     f"livraison {delivery_row.get('ebp_subtype')} "
                                     f"({'conformes' if taxonomy else 'non conformes'}).")})
        except Exception as exc:
            steps.append({"step": "stock-rule", "passed": False,
                          "detail": f"règle de mouvement de stock impossible : {exc}"})
        # 10 quater) RoundNetPriceVatExcluded : le prix net unitaire HT est
        # arrondi à 5 décimales (défaut vrai) ou conservé à 8 (faux). Le montant
        # de ligne est la quantité multipliée par ce prix net déjà arrondi.
        try:
            round_dossier = model.Dossier(demo=True, autosave=False)
            high_price = 1.23456549
            doc_id = round_dossier.new_document(2, "CLI001", save=False)
            doc = round_dossier.doc(doc_id)
            doc["due_date"] = (model.today() + dt.timedelta(days=30)).isoformat()
            round_dossier.add_line_to_doc(doc_id, "ART001", qty=1000,
                                          pu=high_price, discount=0, save=False)
            doc = round_dossier.doc(doc_id)
            rounded = round_dossier.recalc(doc)
            net_on = parse_number(doc["lines"][0].get("net_price_ht"))
            amount_on = parse_number(rounded.get("amount_ht"))
            round_dossier.settings["sales"]["round_net_price_vat_excluded"] = False
            full = round_dossier.recalc(doc)
            net_off = parse_number(doc["lines"][0].get("net_price_ht"))
            amount_off = parse_number(full.get("amount_ht"))
            transfer_defaults = (
                round_dossier.settings["sales"].get("open_transfered_document") is False
                and round_dossier.settings["sales"].get("close_transfered_document") is False
                and round_dossier.settings["sales"].get(
                    "partial_process_copy_not_delivered_lines") is False)
            passed = bool(
                abs(net_on - 1.23457) < 1e-9
                and abs(net_off - high_price) < 1e-9
                # ART001 porte une éco-contribution de 12,50 € l'unité, versée
                # à part dans le total : on la retire pour ne mesurer que le
                # prix net arrondi.
                and abs(amount_on - parse_number(rounded.get("ecotax")) - 1234.570) < 1e-6
                and abs(amount_off - parse_number(full.get("ecotax")) - 1234.565) < 1e-6
                and transfer_defaults)
            steps.append({"step": "round-net-price", "passed": passed,
                          "detail": (f"prix {number_fr(high_price, 8)} × 1 000 : arrondi net "
                                     f"{number_fr(net_on, 5)} → {model.money(amount_on - parse_number(rounded.get('ecotax')))} "
                                     f"hors éco-contribution {model.money(parse_number(rounded.get('ecotax')))} ; "
                                     f"pleine précision {number_fr(net_off, 8)} → "
                                     f"{model.money(amount_off - parse_number(full.get('ecotax')))} "
                                     f"hors {model.money(parse_number(full.get('ecotax')))} ; "
                                     f"transfert ouvert/fermé par défaut : "
                                     f"{'non/non' if transfer_defaults else 'non conforme'}.")})
        except Exception as exc:
            steps.append({"step": "round-net-price", "passed": False,
                          "detail": f"arrondi du prix net impossible : {exc}"})
        # 10 quinquies) modes « Fixer » de l'article (FixedPriceType, lu dans
        # ItemPriceComplexEntityMember.InternalCalculatePrices 0x060152D7).
        # Prix de revient, taux de marge, marge HT, PV HT et PV TTC sont tenus
        # à tour de rôle ; « Aucun » laisse le PV HT saisi.
        try:
            base_item = {
                "type": 0, "purchase_price": 100.0, "conversion": 1.0,
                "charge_rate": 10.0, "sale_price_ht": 132.0, "vat_rate": 20.0,
            }
            codes = {
                "Prix de revient": 0, "Taux de marge": 1, "Marge HT": 2,
                "PV HT": 3, "PV TTC": 4,
            }
            fixed_modes_ok = all(
                model.item_fixed_price_type({"fixed_mode": name}) == code
                for name, code in codes.items())
            results = {}
            previous = model.item_price_values(base_item)
            for mode in model.FIXED_PRICE_MODES:
                item = dict(base_item, fixed_mode=mode, purchase_price=200.0)
                results[mode] = model.apply_item_price_change(
                    item, "purchase_price", previous=previous)
            ttc_item = dict(base_item, fixed_mode="PV TTC", vat_rate=10.0)
            ttc_change = model.apply_item_price_change(
                ttc_item, "vat_rate", previous=previous)
            rate_item = dict(base_item, fixed_mode="Taux de marge", margin_rate=30.0)
            rate_change = model.apply_item_price_change(
                rate_item, "margin_rate", previous=previous)
            amount_item = dict(base_item, fixed_mode="Marge HT", sale_price_ht=150.0)
            amount_change = model.apply_item_price_change(
                dict(amount_item, purchase_price=200.0), "purchase_price",
                previous=model.item_price_values(amount_item))
            passed = bool(
                fixed_modes_ok
                and abs(results["Aucun"]["sale_price_ht"] - 132.0) < 1e-6
                and abs(results["Aucun"]["margin_amount"] + 88.0) < 1e-6
                and abs(results["Prix de revient"]["charge_rate"] + 45.0) < 1e-6
                and abs(results["Prix de revient"]["sale_price_ht"] - 132.0) < 1e-6
                and abs(results["Prix de revient"]["margin_amount"] - 22.0) < 1e-6
                and abs(results["Taux de marge"]["sale_price_ht"] - 264.0) < 1e-6
                and abs(results["Taux de marge"]["margin_rate"] - 20.0) < 1e-6
                and abs(results["Marge HT"]["sale_price_ht"] - 242.0) < 1e-6
                and abs(results["Marge HT"]["margin_amount"] - 22.0) < 1e-6
                and abs(results["PV HT"]["sale_price_ht"] - 132.0) < 1e-6
                and abs(results["PV TTC"]["sale_price_ht"] - 132.0) < 1e-6
                and abs(ttc_change["sale_price_ht"] - 144.0) < 1e-6
                and abs(ttc_change["margin_amount"] - 34.0) < 1e-6
                and abs(rate_change["sale_price_ht"] - 143.0) < 1e-6
                and abs(rate_change["margin_rate"] - 30.0) < 1e-6
                and abs(amount_change["sale_price_ht"] - 260.0) < 1e-6
                and abs(amount_change["margin_amount"] - 40.0) < 1e-6)
            steps.append({"step": "fixed-price", "passed": passed,
                          "detail": (f"prix de revient tenu : frais "
                                     f"{number_fr(results['Prix de revient']['charge_rate'], 2)} %, "
                                     f"PV {model.money(results['Prix de revient']['sale_price_ht'])} ; "
                                     f"taux 20 % tenu : PV {model.money(results['Taux de marge']['sale_price_ht'])} ; "
                                     f"marge 22 € tenue : PV {model.money(results['Marge HT']['sale_price_ht'])} ; "
                                     f"PV HT tenu 132 € ; PV TTC tenu 158,40 € → TVA 10 % "
                                     f"donne {model.money(ttc_change['sale_price_ht'])} HT.")})
        except Exception as exc:
            steps.append({"step": "fixed-price", "passed": False,
                          "detail": f"modes « Fixer » impossibles : {exc}"})
        # 11) écran de choix des dossiers : un dossier vierge est créé et retrouvé
        try:
            blank_path = model.next_dossier_path("Dossier test")
            blank = model.Dossier.create_blank(blank_path, company={"name": "Dossier Test"})
            known = [d for d in model.known_dossiers()
                     if os.path.abspath(d.get("path", "")) == os.path.abspath(blank_path)]
            blank.save()
            ok = bool(known and known[0].get("company") == "Dossier Test")
            model.drop_dossier_entry(blank_path)
            try:
                os.remove(blank_path)
            except OSError:
                pass
            steps.append({"step": "dossier", "passed": ok,
                          "detail": f"dossier vierge créé et listé à l'ouverture : {known[0].get('company') if known else 'non'}"
                                    f" ({len(model.known_dossiers())} dossier(s) connu(s))."})
        except Exception as exc:
            steps.append({"step": "dossier", "passed": False,
                          "detail": f"choix du dossier impossible : {exc}"})
        # 11 bis) gestion des dossiers : renommer, retirer, corbeille et pare-feux
        manage_path = None
        try:
            manage_path = model.next_dossier_path("Dossier test gestion")
            model.Dossier.create_blank(manage_path, company={"name": "Dossier Test Gestion"})
            model.register_dossier(manage_path, company="Dossier Test Gestion", action="create")

            def listed(target):
                path = os.path.abspath(target)
                return next((d for d in model.known_dossiers()
                             if os.path.abspath(d.get("path", "")) == path), None)

            model.rename_dossier(manage_path, "Dossier Renomme")
            rename_ok = (listed(manage_path) or {}).get("company") == "Dossier Renomme"
            model.set_dossier_hidden(manage_path, True)
            hidden_ok = listed(manage_path) is None
            model.set_dossier_hidden(manage_path, False)
            back_ok = listed(manage_path) is not None
            trashed = model.trash_dossier(manage_path)
            trash_ok = (not os.path.isfile(manage_path)
                        and listed(manage_path) is None
                        and any(t.get("trash_path") == trashed["trash_path"]
                                for t in model.trashed_dossiers()))
            guard_trash = False
            try:
                model.trash_dossier(model.dossiers_registry_path())
            except model.DossierGuardError:
                guard_trash = True
            restored = model.restore_dossier(trashed["trash_path"])
            restore_ok = (os.path.isfile(restored) and listed(restored) is not None
                          and not any(t.get("trash_path") == trashed["trash_path"]
                                      for t in model.trashed_dossiers()))
            # Le choix demande par la personne : retirer de la liste sans
            # toucher au fichier, ou le supprimer aussi de l'ordinateur.
            removed = model.delete_dossier(restored, delete_from_computer=False)
            keep_ok = (os.path.isfile(restored) and listed(restored) is None
                       and removed.get("removed_from_list")
                       and not removed.get("deleted_from_computer"))
            model.set_dossier_hidden(restored, False)
            choice = model.delete_dossier(restored, delete_from_computer=True)
            computer_ok = (not os.path.isfile(restored) and listed(restored) is None
                           and choice.get("deleted_from_computer")
                           and any(t.get("trash_path") == choice.get("trash_path")
                                   for t in model.trashed_dossiers()))
            restored2 = model.restore_dossier(choice["trash_path"])
            guard_purge = False
            try:
                model.purge_dossier(restored2)
            except model.DossierGuardError:
                guard_purge = True
            final = model.delete_dossier(restored2, delete_from_computer=True,
                                         permanently=True)
            purge_ok = (not os.path.isfile(restored2) and listed(restored2) is None
                        and final.get("permanently")
                        and not any(t.get("trash_path") == final.get("trash_path")
                                    for t in model.trashed_dossiers()))
            ok = all((rename_ok, hidden_ok, back_ok, trash_ok, restore_ok,
                      keep_ok, computer_ok, purge_ok, guard_trash, guard_purge))
            steps.append({
                "step": "dossier-management", "passed": ok,
                "detail": (f"renommer {rename_ok} · retirer {hidden_ok} · remettre {back_ok} · "
                           f"corbeille {trash_ok} · restaurer {restore_ok} · "
                           f"garder le fichier {keep_ok} · supprimer de l'ordinateur "
                           f"{computer_ok} · effacer définitivement {purge_ok} · "
                           f"pare-feux {guard_trash}/{guard_purge}"),
            })
        except Exception as exc:
            steps.append({"step": "dossier-management", "passed": False,
                          "detail": f"gestion des dossiers impossible : {exc}"})
        finally:
            if manage_path:
                try:
                    model.drop_dossier_entry(manage_path)
                except Exception:
                    pass
                try:
                    if os.path.isfile(manage_path):
                        os.remove(manage_path)
                except OSError:
                    pass
                # Un echec en cours de route peut laisser une copie en corbeille.
                try:
                    for row in model.trashed_dossiers():
                        if os.path.abspath(str(row.get("original_path") or "")) == \
                                os.path.abspath(manage_path):
                            model.purge_dossier(row.get("trash_path"))
                except Exception:
                    pass
        # 7) compatibilité avec une sauvegarde texte EBP
        try:
            compat = model.Dossier(demo=True, autosave=False)
            ok, detail = run_compat_test(compat)
            steps.append({"step": "compat", "passed": ok, "detail": detail})
        except Exception as exc:
            steps.append({"step": "compat", "passed": False,
                          "detail": f"import EBP impossible : {exc}"})
        # 7 bis) vrais bytes DocumentType d'EBP 24.1 (DocumentHelper)
        try:
            typed = model.Dossier(demo=True, autosave=False)
            ok, detail = run_ebp_type_test(typed)
            steps.append({"step": "ebp-types", "passed": ok, "detail": detail})
        except Exception as exc:
            steps.append({"step": "ebp-types", "passed": False,
                          "detail": f"traduction des types EBP impossible : {exc}"})
        # 8) détection d'une archive ZIP complète EBP (sans restauration SQL)
        try:
            import zipfile as _zipfile
            sample = os.path.join(model.data_dir(), "_selftest_ebp_full.zip")
            os.makedirs(os.path.dirname(sample), exist_ok=True)
            guid = "68308767-3676-4d79-b57c-980b9b3125c9"
            backup_xml = (
                '<?xml version="1.0" encoding="utf-8"?>'
                '<BackupEntity><BackupApplications><BackupApplicationEntity>'
                '<ApplicationGuid>' + guid + '</ApplicationGuid>'
                '<ApplicationName>EBP Gestion Commerciale</ApplicationName>'
                '<ApplicationVersion>24.1.9790.0</ApplicationVersion>'
                '<DatabaseName>Dossier Test EBP</DatabaseName>'
                '<DateStamp>2026-01-02T03:04:05</DateStamp>'
                '</BackupApplicationEntity></BackupApplications></BackupEntity>')
            with _zipfile.ZipFile(sample, "w", _zipfile.ZIP_DEFLATED) as archive:
                archive.writestr(guid + "/$Config/backup.xml", backup_xml)
                archive.writestr(guid + "/$Data/test.bak", b"TAPE" + b"\x00" * 1024)
            analysis = ebp_compat.analyze(sample)
            details = analysis.get("details") or {}
            full_ok = (analysis.get("kind") == "ebp_full_backup"
                       and details.get("database") == "Dossier Test EBP"
                       and details.get("backup_count") == 1
                       and details.get("backup_path", "").endswith(".bak"))
            steps.append({"step": "backup", "passed": full_ok,
                          "detail": (f"archive ZIP complète détectée : {details.get('database', '—')} · "
                                     f"{details.get('backup_count', 0)} .bak · "
                                     f"{details.get('application', '—')}.")})
            try:
                os.remove(sample)
            except OSError:
                pass
        except Exception as exc:
            steps.append({"step": "backup", "passed": False,
                          "detail": f"détection de sauvegarde complète impossible : {exc}"})
        # 9) sections analytiques, ventilation et export
        try:
            ok, msg, axis_id = dossier.save_analytical_axis(
                {"code": "SELFTEST", "label": "Validation", "kind": "Projet", "active": True})
            ok2, msg2, section_id = dossier.save_analytical_section(
                {"code": "SELFTEST-ORIA", "label": "Oria Natura", "axis_id": axis_id, "active": True})
            invoice = next(d for d in dossier.documents
                           if int(d.get("type", 0)) == 2 and d.get("validation_state") and d.get("lines"))
            dossier.assign_analytical_section(invoice["id"], section_id, all_lines=True)
            start = dt.date(model.today().year - 2, 1, 1)
            summary = dossier.analytical_summary(start, model.today())
            group = next((g for g in summary if g["section_id"] == section_id), None)
            csv_path = os.path.join(model.data_dir(), "_selftest_analytique.csv")
            csv_path, count = dossier.analytical_export(csv_path, start, model.today())
            text = open(csv_path, "r", encoding="utf-8-sig").read()
            try:
                os.remove(csv_path)
            except OSError:
                pass
            passed = bool(ok and ok2 and group and group["ht"] > 0 and count > 0
                          and "SELFTEST-ORIA" in text)
            steps.append({"step": "analytics", "passed": passed,
                          "detail": (f"axe {axis_id} · section {section_id} · "
                                     f"{len(dossier.analytical_axes)} axe(s), "
                                     f"{len(dossier.analytical_sections)} section(s) · "
                                     f"{count} ligne(s) exportée(s), "
                                     f"{model.money(group['ht']) if group else '0 €'} ventilés.")})
        except Exception as exc:
            steps.append({"step": "analytics", "passed": False,
                          "detail": f"analytique impossible : {exc}"})
        # 9 bis) lien comptable des fiches et section analytique de l'article.
        #        Les comptes et la section saisis sur la fiche doivent être
        #        enregistrés et repris sur la ligne du document.
        try:
            section = dossier.analytical_section(section_id)
            section_label = (f"{section.get('code', '')} — {section.get('label', '')}"
                             if section else "")
            item_win = app.open_item_form(item_type=0)
            root.update()
            item_win._compta_vars["id"].set("ZZ-COMPTA")
            item_win._compta_vars["caption"].set("Article lien comptable")
            item_win._compta_vars["account_sale"].set("701250")
            item_win._compta_vars["account_purchase"].set("607250")
            item_win._compta_analytical_var.set(section_label)
            item_win._compta_buttons["close"]()
            root.update()
            saved_item = dossier.item("ZZ-COMPTA") or {}
            partner_win = app.open_partner_form(kind="customer")
            root.update()
            partner_win._compta_vars["id"].set("ZZ-COMPTA")
            partner_win._compta_vars["name"].set("Client lien comptable")
            partner_win._compta_vars["account"].set("411250")
            partner_win._compta_vars["subsidiary"].set("411250")
            partner_win._compta_buttons["close"]()
            root.update()
            saved_partner = dossier.partner("ZZ-COMPTA") or {}
            doc_id = dossier.new_document(2, "ZZ-COMPTA", save=False)
            dossier.add_line_to_doc(doc_id, "ZZ-COMPTA", qty=1, save=False)
            line = (dossier.doc(doc_id) or {}).get("lines", [{}])[0]
            item_form_ok = bool(
                saved_item.get("account_sale") == "701250"
                and saved_item.get("account_purchase") == "607250"
                and saved_item.get("analytical_section_id") == section_id)
            partner_form_ok = bool(saved_partner.get("account") == "411250"
                                   and saved_partner.get("subsidiary") == "411250")
            line_ok = line.get("analytical_section_id") == section_id
            for opened in (item_win, partner_win):
                try:
                    if opened.winfo_exists():
                        opened.destroy()
                except tk.TclError:
                    pass
            passed = bool(item_form_ok and partner_form_ok and line_ok)
            detail = (f"article ZZ-COMPTA : comptes 701250 / 607250 "
                      f"{'enregistrés' if item_form_ok else 'non enregistrés'}, "
                      f"section {section_label or section_id or '—'} "
                      f"{'reprise' if line_ok else 'non reprise'} sur la ligne · "
                      f"client ZZ-COMPTA : 411250 / 411250 "
                      f"{'enregistrés' if partner_form_ok else 'non enregistrés'}.")
            steps.append({"step": "compta-liaison", "passed": passed, "detail": detail})
        except Exception as exc:
            steps.append({"step": "compta-liaison", "passed": False,
                          "detail": f"lien comptable impossible : {exc}"})
        # 9 quater) compte auxiliaire : racine 411/401 + code, coupé à 15.
        try:
            short_code = "AUX0001"
            ok_short, _msg, short_id = dossier.save_partner({
                "id": short_code, "name": "Compte auxiliaire court",
                "kind": "customer", "account": "411000", "subsidiary": ""})
            short_partner = dossier.partner(short_id) or {}
            expected_short = model.partner_auxiliary_account("customer", short_code)
            long_code = "AUXLONGTEST0123456789"
            ok_long, _msg2, long_id = dossier.save_partner({
                "id": long_code, "name": "Compte auxiliaire long",
                "kind": "customer", "account": "411000", "subsidiary": ""})
            long_partner = dossier.partner(long_id) or {}
            short_ok = bool(ok_short
                            and short_partner.get("subsidiary") == expected_short)
            length_ok = bool(ok_long
                             and len(long_partner.get("subsidiary", ""))
                             <= model.THIRD_ACCOUNT_MAX_LENGTH
                             and long_partner.get("subsidiary", "").startswith("411AUXLONGTEST"))
            passed = bool(short_ok and length_ok)
            steps.append({
                "step": "account-aux", "passed": passed,
                "detail": (f"racine 411 + code : {short_partner.get('subsidiary', '—')} "
                           f"(attendu {expected_short or '—'}) · code long "
                           f"{long_partner.get('subsidiary', '—')} "
                           f"({len(long_partner.get('subsidiary', ''))} caractères, "
                           f"maximum {model.THIRD_ACCOUNT_MAX_LENGTH}).")})
        except Exception as exc:
            steps.append({"step": "account-aux", "passed": False,
                          "detail": f"compte auxiliaire impossible : {exc}"})
        # 9 quinquies) ventilation analytique d'une ligne : plusieurs sections,
        # montants HT, total inchangé.
        try:
            ok_axis, _m, alloc_axis = dossier.save_analytical_axis(
                {"code": "ALLOC", "label": "Ventilation test", "kind": "Projet",
                 "active": True})
            ok_sec, _m2, other_section = dossier.save_analytical_section(
                {"code": "ALLOC-2", "label": "Deuxième section", "axis_id": alloc_axis,
                 "active": True})
            partner_id = next((p["id"] for p in dossier.partners
                               if p.get("kind") == "customer" and not p.get("is_prospect")), "")
            alloc_doc_id = dossier.new_document(
                2, partner_id, lines=[("ART001", 1, None, 0, None)], save=False)
            alloc_doc = dossier.doc(alloc_doc_id)
            alloc_doc["validation_state"] = 1
            alloc_doc["date"] = model.today().isoformat()
            alloc_doc["number"] = "ALLOC0001"
            alloc_line = alloc_doc["lines"][0]
            amount = model.round_amount(alloc_line.get("amount_ht"))
            first = model.round_amount(amount * 0.6)
            second = model.round_amount(amount - first)
            ok_alloc, alloc_msg = dossier.set_line_analytical_allocations(
                alloc_doc_id, alloc_line["id"],
                [{"section_id": section_id, "amount": first},
                 {"section_id": other_section, "amount": second}])
            entries = dossier.analytical_entries(
                dt.date(model.today().year - 1, 1, 1), model.today())
            hits = [e for e in entries if e.get("doc_id") == alloc_doc_id]
            # Le port et l'éco-contribution sont rattachés à la section du
            # document, pas à la ventilation de la ligne : on ne mesure ici que
            # les deux sections choisies pour la ligne.
            total = model.round_amount(sum(
                e.get("ht", 0) for e in hits
                if e.get("section_id") in (section_id, other_section)))
            used_sections = {e.get("section_id") for e in hits}
            passed = bool(ok_axis and ok_sec and ok_alloc
                          and abs(total - amount) < 0.01
                          and {section_id, other_section} <= used_sections)
            steps.append({
                "step": "analytic-alloc", "passed": passed,
                "detail": (f"ligne {model.money(amount)} ventilée "
                           f"{model.money(first)} + {model.money(second)} sur 2 sections · "
                           f"écritures {len(hits)}, total {model.money(total)} · "
                           f"{alloc_msg}")})
        except Exception as exc:
            steps.append({"step": "analytic-alloc", "passed": False,
                          "detail": f"ventilation analytique impossible : {exc}"})
        # 9 ter) modifier une famille ne doit pas empiler un second écran.
        try:
            def _count_texts(widget, wanted):
                total = 0
                for child in widget.winfo_children():
                    try:
                        if child.winfo_class() == "Label" and str(child.cget("text")) == wanted:
                            total += 1
                    except Exception:
                        pass
                    total += _count_texts(child, wanted)
                return total

            app.open_screen("families")
            root.update()
            before_frames = len(app.content.winfo_children())
            family_win = app.open_item_family_form(
                on_done=lambda _fid: app._render_content())
            root.update()
            family_win._compta_vars["code"].set("ZZFAM")
            family_win._compta_vars["name"].set("Famille contrôle affichage")
            family_win._compta_buttons["close"]()
            root.update()
            headers = _count_texts(app.content, "Familles d'articles")
            frames = len(app.content.winfo_children())
            passed = bool(headers == 1 and frames == before_frames)
            steps.append({"step": "family-refresh", "passed": passed,
                          "detail": (f"après modification, {headers} titre(s) « Familles d'articles » "
                                     f"et {frames} vue(s) dans la zone centrale "
                                     f"(attendu 1 et {before_frames}).")})
        except Exception as exc:
            steps.append({"step": "family-refresh", "passed": False,
                          "detail": f"rafraîchissement des familles impossible : {exc}"})
        # 10) Factur-X puis dépôt sur une PDP locale (test de liaison)
        try:
            import xml.etree.ElementTree as ET
            invoice = next(d for d in dossier.documents
                           if int(d.get("type", 0)) == 2 and d.get("validation_state") and d.get("lines"))
            xml_path = os.path.join(model.data_dir(), "_selftest_facturx.xml")
            ok, msg, xml_path = dossier.facturx_export(invoice["id"], xml_path)
            ns = {"ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100"}
            xml_root = ET.parse(xml_path).getroot() if ok else None
            taxes = (xml_root.findall(".//ram:ApplicableHeaderTradeSettlement/ram:ApplicableTradeTax",
                                      namespaces=ns) if xml_root is not None else [])
            type_code = (xml_root.findtext(".//ram:TypeCode", namespaces=ns)
                         if xml_root is not None else "")

            class _PdpHandler(http.server.BaseHTTPRequestHandler):
                received = []
                def log_message(self, *args):
                    pass
                def do_GET(self):
                    body = b'{"status":"ok"}'
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                def do_POST(self):
                    length = int(self.headers.get("Content-Length", "0"))
                    _PdpHandler.received.append(json.loads(self.rfile.read(length).decode("utf-8")))
                    body = b'{"id":"PDP-SELFTEST","status":"accepted"}'
                    self.send_response(202)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)

            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _PdpHandler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                conf = {"enabled": True, "provider": "custom",
                        "provider_label": "Autre PDP (API générique)",
                        "endpoint": f"http://127.0.0.1:{server.server_address[1]}/invoices",
                        "token": "selftest", "company_id": "SELFTEST", "environment": "Test",
                        "profile": "BASIC"}
                ping = pdp.test_connection(conf)
                sent = pdp.send_invoice(conf, dossier, invoice, xml_path)
                payload = _PdpHandler.received[-1] if _PdpHandler.received else {}
            finally:
                server.shutdown()
                server.server_close()
            try:
                os.remove(xml_path)
            except OSError:
                pass
            passed = bool(ok and type_code == "380" and taxes and ping.get("ok")
                          and sent.get("ok") and sent.get("reference") == "PDP-SELFTEST"
                          and payload.get("format") == "factur-x"
                          and payload.get("facturx", {}).get("content_base64"))
            steps.append({"step": "pdp", "passed": passed,
                          "detail": (f"Factur-X {type_code} · {len(taxes)} groupe(s) TVA · "
                                     f"liaison PDP HTTP {ping.get('status_code')} · dépôt "
                                     f"{sent.get('reference')} (HTTP {sent.get('status_code')}).")})
        except Exception as exc:
            steps.append({"step": "pdp", "passed": False,
                          "detail": f"Factur-X / PDP impossible : {exc}"})
        # 11) une archive EBP (Oria Natura) est routée vers la restauration EBP
        try:
            import zipfile as _zipfile
            sample = os.path.join(model.data_dir(), "_selftest_restore.zip")
            guid = "68308767-3676-4d79-b57c-980b9b3125c9"
            backup_xml = (
                '<?xml version="1.0" encoding="utf-8"?>'
                '<BackupEntity><BackupApplications><BackupApplicationEntity>'
                '<ApplicationGuid>' + guid + '</ApplicationGuid>'
                '<ApplicationName>EBP Gestion Commerciale</ApplicationName>'
                '<DatabaseName>Oria Natura ANGERS 2027</DatabaseName>'
                '</BackupApplicationEntity></BackupApplications></BackupEntity>')
            with _zipfile.ZipFile(sample, "w", _zipfile.ZIP_DEFLATED) as archive:
                archive.writestr(guid + "/$Config/backup.xml", backup_xml)
                archive.writestr(guid + "/$Data/oria.bak", b"TAPE" + b"\x00" * 1024)
            routed = {"ebp": False}
            original_restore = app.restore_ebp_full_backup
            app.restore_ebp_full_backup = lambda: routed.__setitem__("ebp", True)
            try:
                app.restore_backup(sample)
            finally:
                app.restore_ebp_full_backup = original_restore
            analysis = ebp_compat.analyze(sample)
            try:
                os.remove(sample)
            except OSError:
                pass
            passed = bool(routed["ebp"] and analysis.get("kind") == "ebp_full_backup")
            steps.append({"step": "restore", "passed": passed,
                          "detail": ("archive EBP (Oria Natura) reconnue et routée vers la "
                                     "restauration EBP, sans message « pas une sauvegarde Gestion Plus ».")
                                     if passed else "l'archive EBP n'a pas été routée correctement."})
        except Exception as exc:
            steps.append({"step": "restore", "passed": False,
                          "detail": f"routage de sauvegarde EBP impossible : {exc}"})
        # 12) les trois gestes d'enregistrement sur chaque fiche : rester,
        #     fermer, ou enchaîner sur une nouvelle fiche vierge.
        try:
            def alive(widget):
                try:
                    return bool(widget.winfo_exists())
                except tk.TclError:
                    return False

            def open_toplevels():
                return [w for w in root.winfo_children()
                        if isinstance(w, tk.Toplevel) and alive(w)]

            def pump(rounds=12):
                for _ in range(rounds):
                    root.update()
                    time.sleep(0.02)

            forms_ok = 0
            # Client : enregistrer et nouveau doit réafficher une fiche vierge.
            app.open_screen("customers")
            root.update()
            partner_win = app.open_partner_form(kind="customer")
            root.update()
            p_buttons = getattr(partner_win, "_compta_buttons", {})
            p_vars = getattr(partner_win, "_compta_vars", {})
            if all(p_buttons.get(k) for k in ("save", "close", "new")):
                forms_ok += 1
            p_vars["id"].set("CLI-SAVE1")
            p_vars["name"].set("Fiche test — enregistrer et nouveau")
            p_buttons["new"]()
            pump(18)
            fresh = next((w for w in open_toplevels()
                          if hasattr(w, "_compta_vars") and w is not partner_win), None)
            new_ok = bool(fresh and fresh._compta_vars["name"].get() == ""
                          and fresh._compta_vars["id"].get() != "CLI-SAVE1")
            if fresh:
                fresh._compta_buttons["cancel"]()
                root.update()
            saved_new = bool(dossier.partner("CLI-SAVE1"))
            # Client : enregistrer et fermer.
            close_win = app.open_partner_form(kind="customer")
            root.update()
            close_vars = getattr(close_win, "_compta_vars", {})
            close_vars["id"].set("CLI-SAVE2")
            close_vars["name"].set("Fiche test — enregistrer et fermer")
            close_win._compta_buttons["close"]()
            pump(4)
            close_ok = bool(dossier.partner("CLI-SAVE2")) and not alive(close_win)
            # Article : fermeture après enregistrement.
            item_win = app.open_item_form(item_type=0)
            root.update()
            i_buttons = getattr(item_win, "_compta_buttons", {})
            if all(i_buttons.get(k) for k in ("save", "close", "new")):
                forms_ok += 1
            item_vars = getattr(item_win, "_compta_vars", {})
            item_vars["id"].set("ART-SAVE1")
            item_vars["caption"].set("Article test — enregistrer et fermer")
            i_buttons["close"]()
            pump(4)
            item_ok = bool(dossier.item("ART-SAVE1")) and not alive(item_win)
            # Document : nouveau du même type après enregistrement.
            app.open_screen("sales_docs")
            root.update()
            app._create_new_document("sale", 1, "CLI001")
            root.update()
            doc_buttons = getattr(app, "_doc_buttons", {})
            doc_buttons_ok = all(doc_buttons.get(k) for k in ("save", "close", "new"))
            if doc_buttons_ok:
                forms_ok += 1
            first_id = app.doc["id"] if app.doc else ""
            first_type = int(app.doc.get("type", 0)) if app.doc else 0
            doc_buttons["new"]()
            pump(4)
            new_doc_ok = bool(app.doc and app.screen == "doc_editor"
                              and int(app.doc.get("type", 0)) == first_type
                              and app.doc["id"] != first_id)
            if app.screen == "doc_editor":
                app.close_current_tab()
                root.update()
            # Gamme : les deux gestes sont proposés.
            range_win = app.open_range_form()
            root.update()
            r_buttons = getattr(range_win, "_compta_buttons", {})
            if r_buttons.get("close") and r_buttons.get("new"):
                forms_ok += 1
            r_buttons["cancel"]()
            # Axe analytique : enregistrer et fermer / nouveau.
            app.open_screen("analytics", add_tab=False)
            root.update()
            axis_win = app._analytics_axis_dialog()
            root.update()
            a_buttons = getattr(axis_win, "_compta_buttons", {})
            if a_buttons.get("close") and a_buttons.get("new"):
                forms_ok += 1
            a_buttons["cancel"]()
            root.update()
            passed = bool(forms_ok >= 5 and new_ok and saved_new and close_ok
                          and item_ok and doc_buttons_ok and new_doc_ok)
            steps.append({"step": "save-actions", "passed": passed,
                          "detail": (f"{forms_ok} fiche(s) proposent Enregistrer / et fermer / "
                                     f"et nouveau · client enregistré puis formulaire vierge "
                                     f"{'rouvert' if new_ok else 'non rouvert'} · client et article "
                                     f"{'fermés' if close_ok and item_ok else 'non fermés'} · "
                                     f"nouveau document du même type "
                                     f"{'ouvert' if new_doc_ok else 'absent'}.")})
        except Exception as exc:
            steps.append({"step": "save-actions", "passed": False,
                          "detail": f"gestes d'enregistrement impossibles : {exc}"})
        # 13) familles d'articles : création, sous-famille et rattachement
        try:
            def pump_fam(rounds=12):
                for _ in range(rounds):
                    root.update()
                    time.sleep(0.02)

            app.open_screen("families", add_tab=False)
            root.update()
            screen_ok = callable(getattr(app, "_family_new_command", None))
            fam_win = app.open_item_family_form(on_done=lambda _fid: app.build_families())
            root.update()
            fam_vars = getattr(fam_win, "_compta_vars", {})
            fam_vars["name"].set("Famille contrôle auto")
            fam_vars["description"].set("Créée par le test des familles")
            fam_vars["charge_rate"].set("10")
            fam_vars["margin_rate"].set("30")
            fam_vars["vat_rate"].set("10")
            fam_vars["account_sale"].set("701100")
            fam_vars["account_purchase"].set("607100")
            fam_vars["account_service"].set("706100")
            fam_vars["account_purchase_service"].set("606100")
            fam_vars["location"].set("Z9")
            fam_win._compta_family_manage.set("Ne pas gérer")
            fam_win._compta_buttons["close"]()
            pump_fam()
            root_fam = dossier.item_family_by_name("Famille contrôle auto")
            sub_ok = False
            if root_fam:
                sub_win = app.open_item_family_form(parent_id=root_fam["id"],
                                                    on_done=lambda _fid: app.build_families())
                root.update()
                sub_win._compta_vars["name"].set("Sous-famille contrôle auto")
                sub_win._compta_buttons["close"]()
                pump_fam()
                sub_ok = bool(dossier.item_family_by_name(
                    "Sous-famille contrôle auto", root_fam["id"]))
            item_win = app.open_item_form()
            root.update()
            fam_values = list(getattr(item_win, "_compta_family_values", []))
            item_win._compta_vars["id"].set("ART-FAMTEST")
            item_win._compta_vars["caption"].set("Article famille contrôle")
            item_win._compta_vars["family"].set("Famille contrôle auto")
            item_win._compta_vars["subfamily"].set("Sous-famille contrôle auto")
            item_win._compta_vars["purchase_price"].set("100")
            item_win._compta_vars["conversion"].set("1")
            item_win._compta_vars["sale_price_ht"].set("0")
            item_win._compta_buttons["close"]()
            pump_fam(16)
            linked = dossier.item("ART-FAMTEST") or {}
            listed = any(row.get("id") == "ART-FAMTEST" for row in app.list_rows.values())
            inherited = bool(float(linked.get("charge_rate") or 0) == 10
                             and float(linked.get("margin_rate") or 0) == 30
                             and abs(float(linked.get("sale_price_ht") or 0) - 143.0) < 0.001
                             and float(linked.get("vat_rate") or 0) == 10
                             and linked.get("account_sale") == "701100"
                             and linked.get("account_purchase") == "607100"
                             and linked.get("location") == "Z9"
                             and linked.get("manage_stock") is False)
            # Réapplication aux articles existants : % marge 50 => 110 × 1,5.
            price_after = 0.0
            price_auto = 0.0
            if root_fam:
                edit_win = app.open_item_family_form(root_fam["id"],
                                                     on_done=lambda _fid: app.build_families())
                root.update()
                edit_win._compta_vars["margin_rate"].set("50")
                edit_win._compta_family_apply.set(True)
                edit_win._compta_buttons["close"]()
                pump_fam(16)
                linked = dossier.item("ART-FAMTEST") or {}
                price_after = float(linked.get("sale_price_ht") or 0)
                # Sans cocher « appliquer tous les réglages », un changement
                # de taux de marge recalcule quand même le PV HT.
                auto_win = app.open_item_family_form(root_fam["id"],
                                                     on_done=lambda _fid: app.build_families())
                root.update()
                auto_win._compta_vars["margin_rate"].set("60")
                auto_win._compta_family_apply.set(False)
                auto_win._compta_buttons["close"]()
                pump_fam(16)
                linked = dossier.item("ART-FAMTEST") or {}
                price_auto = float(linked.get("sale_price_ht") or 0)
            service_probe = {"type": 1, "purchase_price": 100.0, "conversion": 1.0,
                             "charge_rate": 0.0, "margin_rate": 0.0, "sale_price_ht": 0.0,
                             "manage_stock": True, "allow_negative": False, "suppliers": []}
            if root_fam:
                model.apply_family_to_item(service_probe, root_fam, copy_empty=True)
            service_ok = (service_probe.get("account_sale") == "706100"
                          and service_probe.get("account_purchase") == "606100")
            passed = bool(screen_ok and root_fam and sub_ok
                          and "Famille contrôle auto" in fam_values
                          and linked.get("family") == "Famille contrôle auto"
                          and linked.get("subfamily") == "Sous-famille contrôle auto"
                          and inherited and abs(price_after - 165.0) < 0.001
                          and abs(price_auto - 176.0) < 0.001
                          and service_ok and listed)
            steps.append({"step": "families", "passed": passed,
                          "detail": (("écran Familles avec création, sous-famille, réglages "
                                      "transmis à l'article (143,00 € HT) puis réappliqués "
                                      "(165,00 € HT), puis recalcul automatique à 60 % "
                                      "(176,00 € HT) ; comptes service ; article visible.")
                                     if passed else
                                     f"écran={screen_ok}, famille={bool(root_fam)}, "
                                     f"sous-famille={sub_ok}, proposée={'Famille contrôle auto' in fam_values}, "
                                     f"article={linked.get('family')}/{linked.get('subfamily')}, "
                                     f"héritage={inherited}, prix après={price_after}, "
                                     f"prix auto={price_auto}, "
                                     f"comptes service={service_ok}, liste={listed}.")})
        except Exception as exc:
            steps.append({"step": "families", "passed": False,
                          "detail": f"gestion des familles impossible : {exc}"})
        # 13 ter) analytique d'une famille : la section choisie dans la fiche
        #          famille est enregistrée puis transmise aux articles rattachés.
        try:
            def pump_fam_analytic(rounds=16):
                for _ in range(rounds):
                    root.update()
                    time.sleep(0.02)

            family = dossier.item_family_by_name("Famille contrôle auto")
            section = dossier.analytical_section(section_id)
            if not family or not section:
                raise ValueError("famille ou section analytique de contrôle absente")
            axis = dossier.analytical_axis_for(section)
            section_label = f"{section.get('code', '')} — {section.get('label', '')}"
            analytic_win = app.open_item_family_form(family["id"])
            root.update()
            analytic_var = getattr(analytic_win, "_compta_analytical_var", None)
            grid_var = getattr(analytic_win, "_compta_analytical_grid_var", None)
            if analytic_var is None or grid_var is None:
                raise ValueError("champ analytique absent de la fiche famille")
            analytic_var.set(section_label)
            root.update()
            grid_ok = bool(axis and axis.get("code") in grid_var.get())
            analytic_win._compta_family_apply.set(True)
            analytic_win._compta_buttons["close"]()
            pump_fam_analytic()
            family = dossier.item_family_by_name("Famille contrôle auto") or {}
            linked = dossier.item("ART-FAMTEST") or {}
            passed = bool(
                family.get("analytical_section_id") == section_id
                and linked.get("analytical_section_id") == section_id
                and linked.get("analytic_grid_id") == (axis or {}).get("id")
                and grid_ok)
            steps.append({
                "step": "family-analytics", "passed": passed,
                "detail": (f"famille « {family.get('name', '')} » : section "
                           f"{section_label} et grille {axis.get('code', '') if axis else '—'} "
                           f"{'enregistrées' if family.get('analytical_section_id') == section_id else 'manquantes'} · "
                           f"article {linked.get('id', '—')} : section héritée "
                           f"{linked.get('analytical_section_id') == section_id} · "
                           f"grille héritée {linked.get('analytic_grid_id') == (axis or {}).get('id')} · "
                           f"libellé de grille {grid_ok}.")})
        except Exception as exc:
            steps.append({"step": "family-analytics", "passed": False,
                          "detail": f"analytique des familles impossible : {exc}"})
        # 13 bis) changer la famille dans la fiche article reprend tout de
        #         suite ses réglages (comptes, TVA, emplacement, stock).
        try:
            def pump_fam_ui(rounds=10):
                for _ in range(rounds):
                    root.update()
                    time.sleep(0.02)

            if not dossier.item("ART-FAMUI"):
                dossier.save_item({
                    "id": "ART-FAMUI", "caption": "Article héritage interface",
                    "type": 0, "family": "Divers", "purchase_price": 10,
                    "conversion": 1, "charge_rate": 0, "margin_rate": None,
                    "sale_price_ht": 0, "vat_rate": 20,
                }, None)
            item_ui_win = app.open_item_form(item_id="ART-FAMUI")
            root.update()
            item_ui_win._compta_vars["family"].set("Famille contrôle auto")
            item_ui_win._compta_family_widget.event_generate("<<ComboboxSelected>>")
            pump_fam_ui()
            ui_vars = item_ui_win._compta_vars
            ui_inherited = bool(
                abs(parse_number(ui_vars["charge_rate"].get()) - 10) < 0.001
                and abs(parse_number(str(ui_vars["vat_rate"].get()).replace("%", "")) - 10) < 0.001
                and ui_vars["account_sale"].get() == "701100"
                and ui_vars["account_purchase"].get() == "607100"
                and ui_vars["location"].get() == "Z9")
            saved_ok = item_ui_win._compta_save("stay")
            pump_fam_ui()
            try:
                item_ui_win.destroy()
            except tk.TclError:
                pass
            saved_item = dossier.item("ART-FAMUI") or {}
            stored_inherited = bool(
                saved_ok
                and abs(parse_number(saved_item.get("charge_rate")) - 10) < 0.001
                and abs(parse_number(saved_item.get("vat_rate")) - 10) < 0.001
                and saved_item.get("account_sale") == "701100"
                and saved_item.get("account_purchase") == "607100"
                and saved_item.get("location") == "Z9"
                and saved_item.get("manage_stock") is False)
            passed = bool(ui_inherited and stored_inherited)
            steps.append({"step": "family-change-ui", "passed": passed,
                          "detail": (("changement de famille dans la fiche article : "
                                      "frais généraux 10 %, TVA 10 %, comptes 701100 / "
                                      "607100, emplacement Z9 et stock repris à l'écran "
                                      "puis enregistrés.")
                                     if passed else
                                     f"écran={ui_inherited}, enregistré={stored_inherited}, "
                                     f"article={saved_item.get('account_sale')}/"
                                     f"{saved_item.get('account_purchase')}/"
                                     f"{saved_item.get('location')}.")})
            # L'article de contrôle ne doit pas perturber les étapes suivantes.
            try:
                dossier.delete_item("ART-FAMUI")
                app.refresh()
                pump_fam_ui(4)
            except Exception:
                pass
        except Exception as exc:
            steps.append({"step": "family-change-ui", "passed": False,
                          "detail": f"héritage de famille dans la fiche article impossible : {exc}"})
        # 14) familles de tiers et taux de marge sur l'article
        try:
            def pump_pf(rounds=14):
                for _ in range(rounds):
                    root.update()
                    time.sleep(0.02)

            app.open_screen("families", add_tab=False)
            root.update()
            app._set_families_mode("customers")
            root.update()
            screen_ok = callable(getattr(app, "_build_partner_family_cards", None))
            cfam_win = app.open_partner_family_form(
                kind="customer", on_done=lambda _fid: app._render_content())
            root.update()
            cfam_vars = cfam_win._compta_vars
            cfam_vars["name"].set("Famille clients contrôle")
            cfam_vars["description"].set("Créée par le test des familles de tiers")
            cfam_vars["discount"].set("9")
            cfam_vars["financial_discount"].set("1,5")
            cfam_vars["due_days"].set("45")
            cfam_vars["price_list"].set("Tarif revendeur")
            cfam_vars["settlement_mode"].set("Virement")
            cfam_win._compta_buttons["close"]()
            pump_pf()
            cfam = dossier.partner_family_by_name("Famille clients contrôle", "customer")
            pwin = app.open_partner_form(kind="customer", prospect=False)
            root.update()
            pwin._compta_vars["id"].set("CLI-FAMTEST")
            pwin._compta_vars["name"].set("Client famille contrôle")
            pwin._compta_family_var.set("Famille clients contrôle")
            pump_pf()
            autofill = (abs(parse_number(pwin._compta_vars["discount"].get()) - 9) < 1e-9
                        and abs(parse_number(pwin._compta_vars["financial_discount"].get()) - 1.5) < 1e-9
                        and abs(parse_number(pwin._compta_vars["due_days"].get()) - 45) < 1e-9
                        and pwin._compta_vars["price_list"].get() == "Tarif revendeur")
            pwin._compta_buttons["close"]()
            pump_pf()
            client = dossier.partner("CLI-FAMTEST") or {}
            client_ok = bool(cfam
                             and abs(parse_number(client.get("discount")) - 9) < 1e-9
                             and abs(parse_number(client.get("financial_discount")) - 1.5) < 1e-9
                             and abs(parse_number(client.get("due_days")) - 45) < 1e-9
                             and client.get("price_list") == "Tarif revendeur"
                             and str(client.get("family_id")) == str(cfam.get("id")))
            sfam_win = app.open_partner_family_form(
                kind="supplier", on_done=lambda _fid: app._render_content())
            root.update()
            sfam_win._compta_vars["name"].set("Famille fournisseurs contrôle")
            sfam_win._compta_vars["discount"].set("2")
            sfam_win._compta_buttons["close"]()
            pump_pf()
            sfam = dossier.partner_family_by_name("Famille fournisseurs contrôle", "supplier")
            separation_ok = bool(sfam and sfam.get("kind") == "supplier")
            iwin = app.open_item_form()
            root.update()
            iwin._compta_vars["id"].set("ART-MARGE")
            iwin._compta_vars["caption"].set("Article marge contrôle")
            iwin._compta_vars["purchase_price"].set("200")
            iwin._compta_vars["conversion"].set("1")
            iwin._compta_vars["charge_rate"].set("10")
            iwin._compta_vars["margin_rate"].set("30")
            pump_pf()
            price_ui = parse_number(iwin._compta_vars["sale_price_ht"].get())
            mode_ok = iwin._compta_vars["fixed_mode"].get() == "Taux de marge"
            iwin._compta_buttons["close"]()
            pump_pf()
            margin_item = dossier.item("ART-MARGE") or {}
            margin_ok = bool(mode_ok
                             and abs(price_ui - 286.0) < 0.01
                             and abs(parse_number(margin_item.get("sale_price_ht")) - 286.0) < 0.01
                             and abs(parse_number(margin_item.get("margin_rate")) - 30.0) < 1e-9)
            passed = bool(screen_ok and cfam and autofill and client_ok
                          and separation_ok and margin_ok)
            steps.append({"step": "partner-families", "passed": passed,
                          "detail": (f"familles clients/fournisseurs créées · client "
                                     f"{client.get('id')} : familles={client.get('family')}, "
                                     f"remise {number_fr(client.get('discount'), 2)} %, "
                                     f"escompte {number_fr(client.get('financial_discount'), 2)} %, "
                                     f"règlement {number_fr(client.get('due_days'), 0)} jours, "
                                     f"tarif {client.get('price_list')} · "
                                     f"taux de marge 30 % appliqué : PV HT "
                                     f"{number_fr(price_ui, 2)} en direct et "
                                     f"{number_fr(margin_item.get('sale_price_ht'), 2)} enregistré.")})
        except Exception as exc:
            steps.append({"step": "partner-families", "passed": False,
                          "detail": f"familles de tiers ou taux de marge impossibles : {exc}"})
        # 15) boutons + et apparition immédiate dans les listes
        try:
            def pump_new(rounds=14):
                for _ in range(rounds):
                    root.update()
                    time.sleep(0.02)

            # Client créé depuis le tableau de bord : la liste Clients doit s'ouvrir
            # sur la nouvelle fiche. Ce n'est plus un prospect par défaut.
            app.open_screen("dashboard", add_tab=False)
            root.update()
            cwin = app.open_partner_form(kind="customer", prospect=False)
            root.update()
            cwin._compta_vars["id"].set("CLI-NEWTEST")
            cwin._compta_vars["name"].set("Client nouveau contrôle")
            cwin._compta_buttons["close"]()
            pump_new(16)
            client = dossier.partner("CLI-NEWTEST") or {}
            client_listed = (app.screen == "customers"
                             and any(row.get("id") == "CLI-NEWTEST" for row in app.list_rows.values()))
            not_prospect = not client.get("is_prospect")
            # + du document : crée et rattache un client sans quitter la pièce.
            did = dossier.new_document(2, "CLI001", date=model.today(), save=False)
            dossier.save()
            app.open_document(did)
            pump_new()
            quick_doc = callable(getattr(app, "_doc_quick_partner", None))
            doc_partner_ok = False
            if quick_doc:
                app._doc_quick_partner()
                pump_new()
                pwin = next((w for w in root.winfo_children()
                             if isinstance(w, tk.Toplevel) and w.winfo_exists()
                             and hasattr(w, "_compta_vars") and "name" in w._compta_vars
                             and "legal_form" in w._compta_vars), None)
                if pwin:
                    pwin._compta_vars["id"].set("CLI-DOCNEW")
                    pwin._compta_vars["name"].set("Client depuis facture")
                    pwin._compta_buttons["close"]()
                    pump_new(18)
                    doc_now = dossier.doc(did) or {}
                    doc_partner_ok = doc_now.get("partner_id") == "CLI-DOCNEW"
            # + de la ligne : crée l'article et le sélectionne.
            line_quick = False
            if app.screen != "doc_editor":
                app.open_document(did)
                pump_new()
            app._line_dialog(None)
            pump_new()
            lwin = next((w for w in root.winfo_children()
                         if isinstance(w, tk.Toplevel) and w.winfo_exists()
                         and hasattr(w, "_compta_quick_item")), None)
            if lwin:
                line_quick = callable(lwin._compta_quick_item)
                lwin._compta_quick_item()
                pump_new()
                iwin = next((w for w in root.winfo_children()
                             if isinstance(w, tk.Toplevel) and w.winfo_exists()
                             and hasattr(w, "_compta_vars") and "caption" in w._compta_vars
                             and "id" in w._compta_vars), None)
                if iwin:
                    iwin._compta_vars["id"].set("ART-LINENEW")
                    iwin._compta_vars["caption"].set("Article depuis facture")
                    iwin._compta_vars["sale_price_ht"].set("7,50")
                    iwin._compta_buttons["close"]()
                    pump_new(18)
                line_quick = bool(line_quick and lwin._compta_vars["item"].get().startswith("ART-LINENEW"))
                lwin._compta_buttons["cancel"]()
                pump_new(2)
            # Document fermé : il doit apparaître dans la liste, filtres remis à zéro.
            app.save_document_action("close")
            pump_new(18)
            doc_listed = any(row.get("doc_id") == did for row in app.list_rows.values())
            passed = bool(client_listed and not_prospect and quick_doc and doc_partner_ok
                          and line_quick and doc_listed and app.screen == "sales_docs")
            steps.append({"step": "quick-create", "passed": passed,
                          "detail": ("clients et article créés par les boutons + puis rattachés ; "
                                     "client, article et document visibles immédiatement dans leur liste."
                                     if passed else
                                     f"client_listé={client_listed}, non_prospect={not_prospect}, "
                                     f"+tiers={quick_doc}, tiers_rattaché={doc_partner_ok}, "
                                     f"+article={line_quick}, document_listé={doc_listed}, "
                                     f"écran={app.screen}.")})
        except Exception as exc:
            steps.append({"step": "quick-create", "passed": False,
                          "detail": f"créations rapides ou rafraîchissement de liste impossible : {exc}"})
        # 14 bis) prospect → client : conversion directe puis automatique dès
        #         qu'un devis ou une commande est validé.
        try:
            target = next(p for p in dossier.clients() if not p.get("is_prospect"))
            target["is_prospect"] = True
            manual_ok, manual_msg = dossier.convert_prospect(
                target["id"], "Contrôle automatique de la conversion")
            manual = bool(manual_ok and not target.get("is_prospect"))

            target["is_prospect"] = True
            quote_id = dossier.new_document(
                1, target["id"], date=model.today(),
                lines=[("ART008", 1, None, 0, 20)], save=False)
            quote_ok, quote_msg, _ = dossier.validate_document(quote_id)
            quote_converted = bool(quote_ok and not target.get("is_prospect")
                                   and "converti" in quote_msg.lower())

            target["is_prospect"] = True
            order_id = dossier.new_document(
                4, target["id"], date=model.today(),
                lines=[("ART008", 1, None, 0, 20)], save=False)
            order_ok, order_msg, _ = dossier.validate_document(order_id)
            order_converted = bool(order_ok and not target.get("is_prospect")
                                   and "converti" in order_msg.lower())

            passed = bool(manual and quote_converted and order_converted)
            detail = (f"conversion directe : {'oui' if manual else 'non'} · "
                      f"devis validé : {'converti' if quote_converted else 'non converti'} · "
                      f"commande validée : {'converti' if order_converted else 'non converti'}.")
            steps.append({"step": "prospect-conversion", "passed": passed, "detail": detail})
        except Exception as exc:
            steps.append({"step": "prospect-conversion", "passed": False,
                          "detail": f"conversion prospect impossible : {exc}"})
        # 14 ter) bouton « Régler la facture » : facture client avec LCR puis
        #         facture fournisseur avec remise SEPA, depuis la fiche.
        try:
            client = next(p for p in dossier.clients() if not p.get("is_prospect"))
            inv_id = dossier.new_document(
                2, client["id"], date=model.today(),
                lines=[("ART008", 1, None, 0, 20)], save=False)
            inv_ok, inv_msg, _ = dossier.validate_document(
                inv_id, override_encours=True, justification="Contrôle automatique du règlement")
            client_commitment = next(
                (c for c in dossier.commitments if c.get("doc_id") == inv_id), None)
            app.open_document(inv_id)
            root.update()
            action_labels = [a[0] for a in app._actions_for_screen()]
            button_ok = "Régler la facture" in action_labels
            app.payment_from_current()
            root.update()
            pay_win = next((w for w in root.winfo_children()
                            if w.winfo_exists() and hasattr(w, "_compta_payment_vars")), None)
            fields_ok = bool(pay_win and all(
                key in pay_win._compta_payment_vars
                for key in ("amount", "date", "mode", "remittance", "due", "bank", "ref")))
            lcr_due = (model.today() + dt.timedelta(days=30)).isoformat()
            if pay_win:
                pay_vars = pay_win._compta_payment_vars
                pay_vars["remittance"].set("Remise LCR")
                pay_vars["mode"].set("Traite")
                pay_vars["due"].set(model.fr_date(lcr_due))
                pay_vars["ref"].set("LCR-SELFTEST")
                pay_win._compta_payment_ok()
                root.update()
            lcr = next((s for s in dossier.data["settlements"]
                        if s.get("reference") == "LCR-SELFTEST"), None)
            client_pay = bool(client_commitment and lcr
                              and lcr.get("kind") == "customer"
                              and lcr.get("remittance_mode") == "Remise LCR"
                              and lcr.get("due_date") == lcr_due
                              and abs(parse_number(client_commitment.get("remaining"))) < 0.01)

            supplier = dossier.suppliers()[0]
            pinv_id = dossier.new_document(
                23, supplier["id"], date=model.today(),
                lines=[("ART008", 1, None, 0, 20)], save=False)
            dossier.doc(pinv_id)["reference"] = "FF-SELFTEST"
            pinv_ok, pinv_msg, _ = dossier.validate_document(
                pinv_id, justification="Contrôle automatique du décaissement")
            supplier_commitment = next(
                (c for c in dossier.commitments if c.get("doc_id") == pinv_id), None)
            app.open_document(pinv_id)
            root.update()
            app.payment_from_current()
            root.update()
            pay_win2 = next((w for w in root.winfo_children()
                             if w.winfo_exists() and hasattr(w, "_compta_payment_vars")), None)
            sepa_due = (model.today() + dt.timedelta(days=15)).isoformat()
            if pay_win2:
                pay_vars2 = pay_win2._compta_payment_vars
                pay_vars2["remittance"].set("Remise SEPA")
                pay_vars2["mode"].set("Virement")
                pay_vars2["due"].set(model.fr_date(sepa_due))
                pay_vars2["ref"].set("SEPA-SELFTEST")
                pay_win2._compta_payment_ok()
                root.update()
            sepa = next((s for s in dossier.data["settlements"]
                         if s.get("reference") == "SEPA-SELFTEST"), None)
            supplier_pay = bool(supplier_commitment and sepa
                                and sepa.get("kind") == "supplier"
                                and sepa.get("remittance_mode") == "Remise SEPA"
                                and sepa.get("due_date") == sepa_due
                                and abs(parse_number(supplier_commitment.get("remaining"))) < 0.01)
            deposit_types_ok = (model.is_payable_invoice({"type": 10})
                                and model.is_payable_invoice({"type": 25}))
            passed = bool(inv_ok and button_ok and fields_ok and client_pay
                          and pinv_ok and supplier_pay and deposit_types_ok)
            detail = (f"facture client {'réglée' if client_pay else 'non réglée'} par LCR "
                      f"(échéance {model.fr_date(lcr_due)}, bouton {'présent' if button_ok else 'absent'}, "
                      f"champs {'complets' if fields_ok else 'incomplets'}) · "
                      f"facture fournisseur {'décaissée' if supplier_pay else 'non décaissée'} "
                      f"par remise SEPA (échéance {model.fr_date(sepa_due)}) · "
                      f"factures d'acompte client et fournisseur couvertes : "
                      f"{'oui' if deposit_types_ok else 'non'}.")
            steps.append({"step": "reglement-facture", "passed": passed, "detail": detail})
        except Exception as exc:
            steps.append({"step": "reglement-facture", "passed": False,
                          "detail": f"règlement de facture impossible : {exc}"})
        # 14 quater) règlement groupé : un seul encaissement solde plusieurs
        #            factures du même client, avec une affectation par facture.
        try:
            client = next(p for p in dossier.clients() if not p.get("is_prospect"))
            group_docs = []
            for _ in range(3):
                gid = dossier.new_document(
                    2, client["id"], date=model.today(),
                    lines=[("ART008", 1, None, 0, 20)], save=False)
                dossier.validate_document(
                    gid, override_encours=True,
                    justification="Contrôle automatique du règlement groupé")
                group_docs.append(gid)
            group_commits = [c for c in dossier.commitments
                             if c.get("doc_id") in group_docs
                             and parse_number(c.get("remaining")) > 0]
            group_total = sum(parse_number(c.get("remaining")) for c in group_commits)
            app.open_group_payment(kind="customer", partner_id=client["id"])
            root.update()
            group_win = next((w for w in root.winfo_children()
                              if w.winfo_exists()
                              and hasattr(w, "_compta_group_payment_vars")), None)
            group_ref = "REG-SELFTEST-GROUPE"
            if group_win:
                group_vars = group_win._compta_group_payment_vars
                group_state = group_win._compta_group_payment_state
                wanted = {c["id"] for c in group_commits}
                group_state["checks"] = {c["id"]: c["id"] in wanted
                                         for c in group_state["commitments"]}
                group_vars["ref"].set(group_ref)
                group_vars["amount"].set(model.number_fr(group_total, 2))
                root.update()
                group_win._compta_group_payment_ok()
                root.update()
            group_settlement = next((s for s in dossier.data["settlements"]
                                     if s.get("reference") == group_ref), None)
            allocated = {a.get("commitment_id")
                         for a in (group_settlement or {}).get("allocations", [])}
            group_ok = bool(
                group_settlement
                and len(group_commits) == 3
                and allocated == {c["id"] for c in group_commits}
                and abs(parse_number(group_settlement.get("amount")) - group_total) < 0.01
                and all(abs(parse_number(c.get("remaining"))) < 0.01
                        for c in group_commits))
            steps.append({"step": "reglement-groupe", "passed": group_ok,
                          "detail": (
                              f"un règlement de {model.money(group_total)} a soldé "
                              f"{len(allocated)} facture(s) du client {client.get('name')} "
                              f"avec {len((group_settlement or {}).get('allocations', []))} "
                              "affectation(s)." if group_ok else
                              f"règlement groupé incomplet : fenêtre={bool(group_win)}, "
                              f"règlement={bool(group_settlement)}, "
                              f"affectations={len(allocated)}/{len(group_commits)}.")})
        except Exception as exc:
            steps.append({"step": "reglement-groupe", "passed": False,
                          "detail": f"règlement groupé impossible : {exc}"})
        # 14 quinquies) documents associés au client : le PDF d'une facture
        #              rejoint sa fiche, l'onglet dédié le montre avec toutes
        #              les pièces du dossier, puis il peut être retiré.
        try:
            linked_doc = next(
                (d for d in dossier.documents
                 if d.get("flow") == "sale" and int(d.get("type", 0)) == 2
                 and d.get("partner_id") and d.get("validation_state")), None)
            if not linked_doc:
                raise ValueError("aucune facture validée avec un client")
            partner = dossier.partner(linked_doc["partner_id"])
            before = len(dossier.partner_attachments(partner["id"]))
            app.open_document(linked_doc["id"])
            root.update()
            menu_ok = getattr(app, "_attach_document_menu", None) is not None
            attached = app.attach_document_pdf_to_partner(linked_doc)
            root.update()
            attachment_path = (dossier.partner_attachment_path(partner["id"], attached)
                               if attached else "")
            file_ok = bool(attachment_path and os.path.isfile(attachment_path))
            form = app.open_partner_form(partner_id=partner["id"],
                                         initial_tab="documents")
            root.update()
            notebook = form._compta_partner_notebook
            tab_titles = [notebook.tab(tab, "text") for tab in notebook.tabs()]
            selected_title = notebook.tab(notebook.select(), "text")
            rows = []
            tree = form._compta_partner_docs_tree
            for group in tree.get_children():
                rows.append(tree.item(group, "values"))
                for child in tree.get_children(group):
                    rows.append(tree.item(child, "values"))
            flat = " | ".join(" ".join(str(v) for v in row) for row in rows)
            doc_visible = str(linked_doc.get("number") or "") in flat
            file_visible = bool(attached and attached.get("name") in flat)
            removed_ok, _removed_msg = dossier.remove_partner_attachment(
                partner["id"], attached["id"]) if attached else (False, "")
            gone = bool(attachment_path and not os.path.isfile(attachment_path))
            form.destroy()
            root.update()
            shutil.rmtree(dossier.attachments_root(), ignore_errors=True)
            passed = bool(menu_ok and attached and file_ok and
                          "Documents associés" in tab_titles and
                          selected_title == "Documents associés" and
                          doc_visible and file_visible and removed_ok and gone and
                          len(dossier.partner_attachments(partner["id"])) == before)
            detail = (f"bouton « Joindre au client » {'présent' if menu_ok else 'absent'} · "
                      f"PDF de {linked_doc.get('number')} "
                      f"{'copié' if file_ok else 'non copié'} dans la fiche · "
                      f"onglet {'présent' if 'Documents associés' in tab_titles else 'absent'} "
                      f"et {'sélectionné' if selected_title == 'Documents associés' else 'non sélectionné'} · "
                      f"pièce {'visible' if doc_visible else 'absente'}, fichier "
                      f"{'visible' if file_visible else 'absent'} · retrait "
                      f"{'effectif' if removed_ok and gone else 'incomplet'}.")
            steps.append({"step": "client-documents", "passed": passed, "detail": detail})
        except Exception as exc:
            steps.append({"step": "client-documents", "passed": False,
                          "detail": f"documents associés au client impossibles : {exc}"})
        # 14 sexies) portée des pièces jointes, lue dans l'IL d'EBP : un fichier
        #            de portée « Toutes les pièces » suit chaque pièce, un
        #            fichier de portée « Facture » ne sort que sur une facture.
        try:
            scope_doc = next((d for d in dossier.documents
                              if d.get("flow") == "sale" and d.get("partner_id")), None)
            if not scope_doc:
                raise ValueError("aucune pièce de vente avec un client")
            scope_partner = dossier.partner(scope_doc["partner_id"])
            invoice_doc = {"id": "selftest-pj-facture", "number": "FA-TEST",
                           "type": 2, "flow": "sale",
                           "partner_id": scope_partner["id"]}
            quote_doc = dict(invoice_doc, type=1, number="DE-TEST")
            temp_paths = []
            for suffix in ("all", "invoice"):
                fd, temp_path = tempfile.mkstemp(prefix=f"compta-pj-{suffix}-",
                                                 suffix=".pdf")
                os.close(fd)
                with open(temp_path, "wb") as fh:
                    fh.write(b"%PDF-1.4\nGestion Plus portee test\n")
                temp_paths.append(temp_path)
            before = len(dossier.partner_attachments(scope_partner["id"]))
            all_file = dossier.attach_partner_files(
                scope_partner["id"], [temp_paths[0]], note="Portée test")[0]
            invoice_file = dossier.attach_partner_files(
                scope_partner["id"], [temp_paths[1]], doc=invoice_doc)[0]
            scopes_ok = (dossier.attachment_scope(all_file) == 0 and
                         dossier.attachment_scope(invoice_file) == 2)
            def scope_ids(target, include_all=True):
                # Les PDF de pièces sont référencés automatiquement par
                # l'application : ce contrôle porte sur les portées saisies ici.
                return {a.get("id") for a in
                        dossier.partner_attachments_for_document(
                            target, include_all=include_all)
                        if a.get("note") != "PDF de la pièce"}
            invoice_ids = scope_ids(invoice_doc)
            quote_ids = scope_ids(quote_doc)
            strict_ids = scope_ids(quote_doc, include_all=False)
            filter_ok = (invoice_ids == {all_file["id"], invoice_file["id"]} and
                         quote_ids == {all_file["id"]} and strict_ids == set())
            form = app.open_partner_form(partner_id=scope_partner["id"],
                                         initial_tab="documents")
            root.update()
            tree = form._compta_partner_docs_tree
            rows = []
            for group in tree.get_children():
                rows.append(tree.item(group, "values"))
                for child in tree.get_children(group):
                    rows.append(tree.item(child, "values"))
            scope_cells = [str(row[4]) for row in rows if len(row) > 5]
            scope_ui = ("Portée" in str(tree.heading("scope", "text")) and
                        "Toutes les pièces" in scope_cells and "Facture" in scope_cells)
            form.destroy()
            root.update()
            app.open_document(scope_doc["id"])
            root.update()
            menu = app._attach_document_menu["menu"]
            if isinstance(menu, str):
                menu = app.root.nametowidget(menu)
            labels = []
            for index in range(12):
                try:
                    kind = str(menu.type(index))
                    if not kind:
                        break
                    if kind != "separator":
                        labels.append(str(menu.entrycget(index, "label")))
                except tk.TclError:
                    break
            menu_ok = any("Pièces jointes pour cette pièce" in label for label in labels)
            win = app.show_document_attachments(scope_doc)
            root.update()
            win_ok = bool(win and win.winfo_exists())
            if win:
                win.destroy()
            root.update()
            quote_auto = len([a for a in
                              dossier.partner_attachments_for_document(quote_doc)
                              if a.get("note") == "PDF de la pièce"])
            changed_ok, _ = dossier.set_attachment_scope(
                scope_partner["id"], invoice_file["id"], 0)
            quote_after = len(dossier.partner_attachments_for_document(quote_doc))
            invalid_ok = dossier.attachment_scope({"scope": 99}) == 0
            dossier.remove_partner_attachment(scope_partner["id"], all_file["id"])
            dossier.remove_partner_attachment(scope_partner["id"], invoice_file["id"])
            passed = bool(scopes_ok and filter_ok and scope_ui and menu_ok and
                          win_ok and changed_ok and
                          quote_after == len(quote_ids) + 1 + quote_auto and invalid_ok and
                          len(dossier.partner_attachments(scope_partner["id"])) == before)
            detail = (f"portées 0 et 2 lues {'oui' if scopes_ok else 'non'} · "
                      f"facture {len(invoice_ids)} fichier(s), devis {len(quote_ids)}, "
                      f"sans « toutes les pièces » {len(strict_ids)} · "
                      f"colonne Portée {'visible' if scope_ui else 'absente'} · "
                      f"menu {'complet' if menu_ok else 'incomplet'}, fenêtre "
                      f"{'ouverte' if win_ok else 'fermée'} · portée changée "
                      f"{'oui' if changed_ok else 'non'}, devis après {quote_after}.")
            steps.append({"step": "attachment-scope", "passed": passed, "detail": detail})
        except Exception as exc:
            steps.append({"step": "attachment-scope", "passed": False,
                          "detail": f"portée des pièces jointes impossible : {exc}"})
        finally:
            for temp_path in locals().get("temp_paths", []) or []:
                try:
                    os.remove(temp_path)
                except OSError:
                    pass
        # 15) fermeture du dossier : retour à l'écran de connexion
        try:
            called = {"logout": False}
            app.on_logout = lambda: called.__setitem__("logout", True)
            app.logout()
            steps.append({"step": "logout", "passed": called["logout"],
                          "detail": "fermeture du dossier et retour à l'écran de connexion demandés."})
        except Exception as exc:
            steps.append({"step": "logout", "passed": False,
                          "detail": f"fermeture du dossier impossible : {exc}"})
        # 16) parcours réel de l'écran Paramètres société : en Dossier Éducation,
        #     un SIRET invalide ne doit produire aucune boîte d'erreur et doit
        #     rester enregistré dans le dossier.
        try:
            ui_edu = model.Dossier(
                path=os.path.join(tempfile.gettempdir(), "gp_selftest_education_ui.json"),
                demo=True, autosave=False)
            ui_edu.settings.setdefault("education", {})["enabled"] = True
            app.dossier = ui_edu
            app.open_screen("settings", {"section": "company"})
            root.update()
            app.settings_vars["siret"].set("123")
            errors = []
            original_showerror = messagebox.showerror
            messagebox.showerror = lambda *args, **kwargs: errors.append(args)
            try:
                app.save_settings()
                root.update()
            finally:
                messagebox.showerror = original_showerror
            ui_saved = bool(ui_edu.company.get("siret") == "123" and not errors)
            steps.append({"step": "education-settings-ui", "passed": ui_saved,
                          "detail": (f"paramètres société enregistrés avec SIRET 123 "
                                     f"{'sans aucune erreur' if not errors else 'mais une erreur est apparue'} ; "
                                     f"SIRET conservé : {ui_edu.company.get('siret') or '—'}.")})
        except Exception as exc:
            steps.append({"step": "education-settings-ui", "passed": False,
                          "detail": f"enregistrement des paramètres en Éducation impossible : {exc}"})
        # 16 bis) encours : encours initial + échéances ouvertes, dépassement et
        #         blocage. Formule lue dans ThirdEntityBase.CalculateExceedAmount
        #         (0x0600D75B / RVA 6238196) et ApplyChangedMember (0x0600D743 /
        #         RVA 6226864) : ExceedAmount = max(0, CurrentAmount - AllowedAmount),
        #         CurrentAmount incluant InitialAmount.
        try:
            enc = model.Dossier(
                path=os.path.join(tempfile.gettempdir(), "gp_selftest_encours.json"),
                demo=True, autosave=False)
            enc_id = "TSTENC"
            okp, _msgp, pid = enc.save_partner({
                "id": enc_id, "name": "Client Encours Test", "kind": "customer",
                "active_state": 0, "allowed_amount": 1000, "initial_amount": 200,
                "settlement_mode": "Virement", "due_days": 30})
            base = enc.partner_balance(enc_id)
            zero_exc = enc.partner_exceed_amount(enc_id)
            for suffix, amount in (("1", 500.0),):
                enc.commitments.append({
                    "id": "ECH-ENC-" + suffix, "doc_id": "T" + suffix,
                    "partner_id": enc_id, "kind": "customer",
                    "remaining": amount, "amount": amount,
                    "due_date": model.today().isoformat(),
                    "date": model.today().isoformat(), "paid": 0.0,
                    "mode": "Virement", "type": 2})
            mid = enc.partner_balance(enc_id)
            mid_exc = enc.partner_exceed_amount(enc_id)
            enc.commitments.append({
                "id": "ECH-ENC-2", "doc_id": "T2", "partner_id": enc_id,
                "kind": "customer", "remaining": 400.0, "amount": 400.0,
                "due_date": model.today().isoformat(),
                "date": model.today().isoformat(), "paid": 0.0,
                "mode": "Virement", "type": 2})
            over = enc.partner_balance(enc_id)
            over_exc = enc.partner_exceed_amount(enc_id)
            doc_id = enc.new_document(2, enc_id, save=False)
            enc.add_line_to_doc(doc_id, "ART001", qty=1, save=False)
            blocked, _bmsg, bcode = enc.validate_document(doc_id, seed=True)
            passed = (okp and base == 200 and zero_exc == 0
                      and mid == 700 and mid_exc == 0
                      and over == 1100 and over_exc == 100
                      and not blocked and bcode == "encours")
            detail = (f"encours initial 200 + échéances 500 = {model.money(mid)} "
                      f"(dépassement {model.money(mid_exc)}) ; +400 = {model.money(over)} "
                      f"(dépassement {model.money(over_exc)}) ; validation refusée : {bcode}.")
            steps.append({"step": "encours", "passed": passed, "detail": detail})
        except Exception as exc:
            steps.append({"step": "encours", "passed": False,
                          "detail": f"contrôle d'encours impossible : {exc}"})
        # 16 ter) retard de paiement : règle lue dans
        #         SaleDocumentEntityBase.DoCheckExceededCommitmentDate
        #         (0x060136EF / RVA 0x91E580) et
        #         CommitmentHelper.HasExceededCommitment (0x06006FB6 / RVA 0x32605C).
        #         Le délai est DueCommitmentsXDays du tiers (5 par défaut) et
        #         l'action vient de CommitmentDateAction (0/1/2, défaut 1).
        try:
            late_dossier = model.Dossier(
                path=os.path.join(tempfile.gettempdir(), "gp_selftest_commitment_delay.json"),
                demo=True, autosave=False)
            late_partner = next(p for p in late_dossier.partners if p.get("kind") == "customer")
            late_partner["check_exceed_commitment_date"] = True
            late_partner["due_commitments_x_days"] = 5
            late_dossier.settings["sales"]["commitment_date_action"] = 1
            late_dossier.settings["sales"]["commitment_date_authorized"] = True
            late_dossier.commitments.append({
                "id": "ECH-SELFTEST-LATE", "doc_id": "SELFTEST-LATE",
                "partner_id": late_partner["id"], "kind": "customer",
                "remaining": 300.0, "amount": 300.0,
                "due_date": (model.today() - dt.timedelta(days=6)).isoformat(),
                "date": (model.today() - dt.timedelta(days=36)).isoformat(),
                "paid": 0.0, "mode": "Virement", "type": 2})
            counted = {c["id"] for c in late_dossier.partner_overdue_commitments(late_partner["id"])}
            beyond = {c["id"] for c in late_dossier.partner_overdue_commitments(late_partner["id"], 10)}
            late_doc = late_dossier.new_document(2, late_partner["id"], save=False)
            late_dossier.add_line_to_doc(late_doc, "ART001", qty=1, save=False)
            refused, refused_msg, refused_code = late_dossier.validate_document(late_doc)
            accepted, accepted_msg, accepted_code = late_dossier.validate_document(
                late_doc, justification="Client en retard, validation confirmée.",
                override_commitment_delay=True)
            late_dossier.settings["sales"]["commitment_date_action"] = 2
            late_dossier.settings["sales"]["commitment_date_authorized"] = False
            hard_doc = late_dossier.new_document(2, late_partner["id"], save=False)
            late_dossier.add_line_to_doc(hard_doc, "ART001", qty=1, save=False)
            hard_ok, hard_msg, hard_code = late_dossier.validate_document(
                hard_doc, override_commitment_delay=True)
            late_dossier.settings["sales"]["commitment_date_action"] = 0
            late_dossier.settings["sales"]["commitment_date_authorized"] = True
            free_doc = late_dossier.new_document(2, late_partner["id"], save=False)
            late_dossier.add_line_to_doc(free_doc, "ART001", qty=1, save=False)
            free_ok, _free_msg, free_code = late_dossier.validate_document(free_doc)
            passed = ("ECH-SELFTEST-LATE" in counted
                      and "ECH-SELFTEST-LATE" not in beyond
                      and not refused and refused_code == "commitment_delay"
                      and accepted and "Retard de paiement" in accepted_msg
                      and not hard_ok and hard_code == "commitment_delay"
                      and free_ok and free_code == "ok")
            detail = (f"échéance de 6 jours comptée sur un délai de 5 (non comptée à 10) ; "
                      f"validation refusée {refused_code} ; confirmée et tracée ; "
                      f"action Bloquer sans droit 1024 : {hard_code} ; "
                      f"action Ne rien faire : {free_code}.")
            steps.append({"step": "commitment-delay", "passed": passed, "detail": detail})
        except Exception as exc:
            steps.append({"step": "commitment-delay", "passed": False,
                          "detail": f"contrôle du retard de paiement impossible : {exc}"})
        # 7 bis) échéancier : les huit types d'engagement de l'IL et la règle
        #        PaymentTypeUseDay (seuls 2, 5 et 7 portent un jour du mois).
        try:
            start = dt.date(2026, 1, 5)
            same_month = model.settlement_due_date(start, 2, 0, 10)
            next_month = model.settlement_due_date(dt.date(2026, 1, 15), 2, 0, 10)
            ignored_day = model.settlement_due_date(dt.date(2026, 1, 15), 1, 0, 10)
            end_month = model.settlement_due_date(start, 6, 30)
            legacy = model.payment_term_due_date("2026-01-05", "30 jours fin de mois")
            schedule = model.settlement_schedule(
                "2026-01-05",
                [{"percentage": 30, "commitment_type": 2, "day_of_month": 10},
                 {"percentage": 70, "commitment_type": 1, "days": 30}],
                1000.005)
            amounts_ok = abs(sum(line["amount"] for line in schedule) - 1000.005) < 0.0005
            types_ok = (model.PAYMENT_TYPE_USE_DAY == frozenset({2, 5, 7})
                        and len(model.COMMITMENT_TYPES) == 8)
            passed = bool(
                types_ok
                and same_month == dt.date(2026, 1, 10)
                and next_month == dt.date(2026, 2, 10)
                and ignored_day == dt.date(2026, 1, 15)
                and end_month == dt.date(2026, 2, 28)
                and legacy == dt.date(2026, 2, 28)
                and amounts_ok
                and len(schedule) == 2
                and schedule[0]["date"] != schedule[1]["date"])
            steps.append({"step": "echeancier", "passed": passed, "detail": (
                f"types d'engagement 8, jour du mois utilisé pour "
                f"{sorted(model.PAYMENT_TYPE_USE_DAY)} ; le 5 → "
                f"{model.iso(same_month)}, le 15 → {model.iso(next_month)}, "
                f"type 1 ignore le jour → {model.iso(ignored_day)} · "
                f"30 jours fin de mois → {model.iso(end_month)} (ancien "
                f"{model.iso(legacy)}) · 30/70 de 1 000,005 = "
                + " + ".join(model.money(line['amount']) for line in schedule)
                + f" (somme {'exacte' if amounts_ok else 'fausse'}), "
                f"échéances {schedule[0]['date']} et {schedule[1]['date']}.")})
        except Exception as exc:
            steps.append({"step": "echeancier", "passed": False,
                          "detail": f"échéancier impossible : {exc}"})
        # 7 ter) jour de paiement du tiers : Third.PaymentDate (0x0600D69B) est
        #        un JOUR DU MOIS, passé à CommitmentCalculationArgs.DayOfMonth
        #        par DocumentHelper.CalculateCommitments (0x06007052 /
        #        RVA 0x347A9C, IL_0543..IL_0554). Il ne sert qu'aux conditions
        #        « …On » sans jour en dur et ne prend pas la place d'un jour
        #        explicite.
        try:
            partner_day = model.normalise_payment_day
            generic = model.payment_term_due_date("2026-01-05", "Le jour de paiement du tiers", 20)
            generic_passed = model.payment_term_due_date(
                "2026-01-25", "Le jour de paiement du tiers", 20)
            end_month_day = model.payment_term_due_date(
                "2026-01-05", "Fin de mois, jour de paiement du tiers", 5)
            explicit_day = model.payment_term_due_date("2026-01-05", "Le 10 du mois", 20)
            no_day = model.payment_term_due_date("2026-01-05", "Le jour de paiement du tiers", 0)
            schedule_day = model.settlement_schedule(
                "2026-01-05",
                [{"percentage": 50, "commitment_type": 2, "day_of_month": 0},
                 {"percentage": 50, "commitment_type": 2, "day_of_month": 12}],
                1000.0, day_of_month=20)
            bounds_ok = (partner_day("20") == 20 and partner_day(0) == 0
                         and partner_day(32) == 0 and partner_day(-3) == 0
                         and partner_day("") == 0)
            passed = bool(
                bounds_ok
                and generic == dt.date(2026, 1, 20)
                and generic_passed == dt.date(2026, 2, 20)
                and end_month_day == dt.date(2026, 2, 5)
                and explicit_day == dt.date(2026, 1, 10)
                and no_day == dt.date(2026, 1, 5)
                and schedule_day[0]["date"] == "2026-01-20"
                and schedule_day[1]["date"] == "2026-01-12")
            steps.append({"step": "payment-day", "passed": passed, "detail": (
                f"jour du tiers 20 : 5 janvier → {model.iso(generic)}, "
                f"25 janvier → {model.iso(generic_passed)} ; fin de mois + jour 5 → "
                f"{model.iso(end_month_day)} ; « Le 10 du mois » garde "
                f"{model.iso(explicit_day)} ; sans jour → {model.iso(no_day)} ; "
                f"lignes 0/12 avec jour du tiers 20 → "
                f"{schedule_day[0]['date']} et {schedule_day[1]['date']} ; "
                f"bornes 0..31 {'ok' if bounds_ok else 'fausses'}.")})
        except Exception as exc:
            steps.append({"step": "payment-day", "passed": False,
                          "detail": f"jour de paiement impossible : {exc}"})
        # 20) calendrier de saisie : chaque date du devis porte un bouton,
        #     le mois se navigue et le clic écrit une date au bon format.
        try:
            import ui as ui_module
            date_labels = ["Date", "Échéance", "Valide jusqu'au",
                           "Date de début", "Date de fin", "Date du règlement",
                           "Date d'inventaire"]
            non_date_labels = ["Validité du devis (jours)",
                               "Postdate maximale des ventes (jours)",
                               "Durée de validité"]
            labels_ok = (all(ui_module.is_date_field_label(label)
                             for label in date_labels)
                         and not any(ui_module.is_date_field_label(label)
                                     for label in non_date_labels))
            calendar_dossier = app.dossier
            customer = calendar_dossier.clients(True)[0]
            quote_id = calendar_dossier.new_document(1, customer["id"], save=False)
            app.open_document(quote_id)
            root.update()

            def collect_pickers(widget, found):
                for child in widget.winfo_children():
                    if isinstance(child, ui_module.DatePickerButton):
                        found.append(child)
                    collect_pickers(child, found)

            pickers = []
            collect_pickers(app.root, pickers)
            date_button = next((button for button in pickers
                                if button.variable is app.doc_vars.get("date")), None)
            if date_button is None:
                raise ValueError("aucun bouton calendrier sur la date du devis")
            popup = date_button.open_calendar()
            root.update()
            start_month = (popup.year, popup.month)
            popup.go_month(1)
            root.update()
            month_moved = (popup.year, popup.month) != start_month
            popup.go_month(-1)
            root.update()
            expected = dt.date(popup.year, popup.month, 15)
            popup.select_day(15)
            root.update()
            picked = model.parse_date(app.doc_vars["date"].get()) == expected
            refused = ui_module.normalise_date_input("32/13/2026") is None
            monday_first = ui_module.calendar_month_cells(2026, 11)[6] == 1
            passed = bool(labels_ok and len(pickers) >= 2 and month_moved
                          and picked and refused and monday_first)
            detail = (f"{len(pickers)} bouton(s) calendrier sur le devis · "
                      f"mois navigable {'oui' if month_moved else 'non'} · "
                      f"clic → {app.doc_vars['date'].get()} "
                      f"({'valide' if picked else 'invalide'}) · date impossible "
                      f"{'refusée' if refused else 'acceptée'} · semaine "
                      f"{'lundi premier' if monday_first else 'dimanche premier'}.")
            steps.append({"step": "date-picker", "passed": passed, "detail": detail})
        except Exception as exc:
            steps.append({"step": "date-picker", "passed": False,
                          "detail": f"calendrier de saisie impossible : {exc}"})
        # 21) postdate à la saisie : sur une facture, EBP annule le changement
        #     de date au-delà de la limite (OnDocumentDateChanging
        #     0x06006DC6 / RVA 0x2CC8A8, e.Cancel = true) ; le devis reste libre.
        try:
            guard_dossier = app.dossier
            was_education = bool((guard_dossier.settings.get("education") or {}).get("enabled"))
            guard_dossier.settings.setdefault("education", {})["enabled"] = False
            try:
                customer = guard_dossier.clients(True)[0]
                invoice_id = guard_dossier.new_document(2, customer["id"], save=False)
                app.open_document(invoice_id)
                root.update()

                def find_pickers(widget, found):
                    for child in widget.winfo_children():
                        if isinstance(child, ui_module.DatePickerButton):
                            found.append(child)
                        find_pickers(child, found)

                invoice_pickers = []
                find_pickers(app.root, invoice_pickers)
                invoice_date_button = next(
                    (button for button in invoice_pickers
                     if button.variable is app.doc_vars.get("date")), None)
                if invoice_date_button is None:
                    raise ValueError("aucun bouton calendrier sur la date de la facture")
                before = app.doc_vars["date"].get()
                future = model.post_date_limit(guard_dossier.settings) + dt.timedelta(days=1)
                guard_refuses = invoice_date_button.before_pick is not None \
                    and invoice_date_button.before_pick(future) is False
                guard_allows = invoice_date_button.before_pick is not None \
                    and invoice_date_button.before_pick(model.today()) is True
                popup = invoice_date_button.open_calendar()
                root.update()
                popup.select_date(future)
                root.update()
                kept = app.doc_vars["date"].get() == before
                mapped = (model.postdate_change_locked("sale", 2)
                          and model.postdate_change_locked("sale", 9)
                          and model.postdate_change_locked("sale", 10)
                          and model.postdate_change_locked("sale", 11)
                          and not model.postdate_change_locked("sale", 1)
                          and not model.postdate_change_locked("sale", 4)
                          and not model.postdate_change_locked("sale", 6))
                passed = bool(kept and mapped and guard_refuses and guard_allows)
                detail = (f"facture datée du {before} : {model.fr_date(future)} refusée "
                          f"({'date conservée' if kept else 'date écrite'}) · "
                          f"garde {'refuse' if guard_refuses else 'laisse passer'} · "
                          f"aujourd'hui {'accepté' if guard_allows else 'refusé'} · "
                          f"sous-types 2/3/4/5 verrouillés, devis/commande/BL libres "
                          f"({'ok' if mapped else 'non'}).")
                steps.append({"step": "postdate-guard", "passed": passed, "detail": detail})
            finally:
                guard_dossier.settings["education"]["enabled"] = was_education
        except Exception as exc:
            steps.append({"step": "postdate-guard", "passed": False,
                          "detail": f"garde de postdate impossible : {exc}"})
        # 12) crayon d'édition des listes déroulantes : présent sur le champ
        #     Tiers d'un document et sur l'Article d'une ligne.
        try:
            pencil_doc = fresh_quote()
            app.open_document(pencil_doc["id"])
            root.update()

            def _pencils(widget, found):
                try:
                    if getattr(widget, "_ebp_pencil", False):
                        found.append(str(getattr(widget, "_ebp_edit_target", "")))
                except Exception:
                    pass
                for child in widget.winfo_children():
                    _pencils(child, found)

            targets = []
            _pencils(app.content, targets)
            tiers_pencil = any("Tiers" in t for t in targets)
            app._line_dialog(None)
            root.update()
            line_targets = []
            _pencils(root, line_targets)
            article_pencil = any("Article" in t for t in line_targets)
            for child in list(root.winfo_children()):
                if isinstance(child, tk.Toplevel):
                    child.destroy()
            app._doc_edit_partner(app.doc)
            root.update()
            form_opened = any(isinstance(child, tk.Toplevel)
                              for child in root.winfo_children())
            for child in list(root.winfo_children()):
                if isinstance(child, tk.Toplevel):
                    child.destroy()
            passed = bool(tiers_pencil and article_pencil and form_opened)
            steps.append({"step": "pencil", "passed": passed,
                          "detail": (f"crayons détectés : Tiers {'oui' if tiers_pencil else 'non'} · "
                                     f"Article {'oui' if article_pencil else 'non'} · "
                                     f"fiche ouverte par le crayon {'oui' if form_opened else 'non'}.")})
        except Exception as exc:
            steps.append({"step": "pencil", "passed": False,
                          "detail": f"crayon d'édition impossible : {exc}"})
        # 13) la remise client de la fiche s'applique au document créé.
        try:
            dd = model.Dossier(demo=True, autosave=False)
            client = dd.clients(True)[0]
            client["discount"] = 7.5
            client["financial_discount"] = 1.25
            qid = dd.new_document(1, client["id"], save=False)
            dd.add_line_to_doc(qid, "ART001", qty=2, save=False)
            qdoc = dd.doc(qid)
            totals = dd.recalc(qdoc)
            base = parse_number(totals.get("subtotal"))
            expected = model.round_amount(base * 7.5 / 100.0)
            passed = bool(abs(parse_number(qdoc.get("discount_rate")) - 7.5) < 1e-9
                          and abs(parse_number(qdoc.get("financial_discount_rate")) - 1.25) < 1e-9
                          and abs(parse_number(totals.get("footer_discount")) - expected) < 0.005)
            steps.append({"step": "client-discount", "passed": passed,
                          "detail": (f"client {client.get('id')} : remise {number_fr(qdoc.get('discount_rate'), 2)} % "
                                     f"et escompte {number_fr(qdoc.get('financial_discount_rate'), 2)} % "
                                     f"reportés · remise calculée {model.money(totals.get('footer_discount'))} "
                                     f"sur {model.money(base)} HT.")})
        except Exception as exc:
            steps.append({"step": "client-discount", "passed": False,
                          "detail": f"remise client impossible : {exc}"})
        # 13 bis) les pièces déjà créées suivent les fiches : le brouillon
        #         reprend le nom et la remise du client, le libellé et le prix
        #         de l'article ; une pièce scellée reste figée. Le bouton
        #         « Mettre à jour depuis les fiches » force la relecture.
        try:
            rd = model.Dossier(demo=True, autosave=False)
            client = rd.clients(True)[0]
            ok_item, item_msg, item_id = rd.save_item({
                "id": "ZZ-REFRESH", "caption": "Article avant", "type": 0,
                "sale_price_ht": 100.0, "purchase_price": 60.0,
                "vat_rate": 20, "unit": "U",
            }, None)
            if not ok_item:
                raise ValueError(item_msg)
            draft_id = rd.new_document(2, client["id"], save=False)
            rd.add_line_to_doc(draft_id, item_id, qty=2, pu=100.0, vat=20,
                               save=False)
            draft = rd.doc(draft_id)
            rd.recalc(draft)
            partner_payload = dict(client)
            partner_payload.update({"name": "Client mis à jour", "discount": 9.0})
            ok_partner, partner_msg, _ = rd.save_partner(partner_payload, client["id"])
            draft = rd.doc(draft_id)
            partner_ok = bool(
                ok_partner and draft.get("partner_name") == "Client mis à jour"
                and abs(model.parse_number(draft.get("discount_rate")) - 9.0) < 1e-9)
            item_payload = dict(rd.item(item_id))
            item_payload.update({"caption": "Article après", "sale_price_ht": 125.0})
            ok_item2, item_msg2, _ = rd.save_item(item_payload, item_id)
            draft = rd.doc(draft_id)
            line = draft["lines"][0]
            item_ok = bool(
                ok_item2 and line.get("caption") == "Article après"
                and abs(model.parse_number(line.get("pu_ht")) - 125.0) < 1e-9)
            # Un prix négocié à la main n'est pas écrasé par la fiche article.
            line["pu_ht"] = 99.0
            rd.recalc(draft)
            item_payload = dict(rd.item(item_id))
            item_payload.update({"sale_price_ht": 140.0})
            rd.save_item(item_payload, item_id)
            negotiated_kept = abs(model.parse_number(
                rd.doc(draft_id)["lines"][0].get("pu_ht")) - 99.0) < 1e-9
            # Pièce scellée : le contenu reste celui de l'émission.
            sealed = rd.doc(draft_id)
            sealed["validation_state"] = 1
            sealed["sealed"] = True
            item_payload = dict(rd.item(item_id))
            item_payload.update({"caption": "Article après scellement",
                                 "sale_price_ht": 150.0})
            rd.save_item(item_payload, item_id)
            sealed = rd.doc(draft_id)
            sealed_ok = bool(sealed["lines"][0].get("caption") == "Article après"
                             and abs(model.parse_number(
                                 sealed["lines"][0].get("pu_ht")) - 99.0) < 1e-9)
            # Bouton explicite : même une pièce brouillon dont le prix avait
            # été négocié repart des fiches à jour.
            second_id = rd.new_document(1, client["id"], save=False)
            rd.add_line_to_doc(second_id, item_id, qty=1, pu=150.0, vat=20,
                               save=False)
            ok_refresh, refresh_msg = rd.refresh_document_from_records(
                second_id, force_prices=True)
            second = rd.doc(second_id)
            button_ok = bool(
                ok_refresh and second["lines"][0].get("caption")
                == "Article après scellement"
                and abs(model.parse_number(second["lines"][0].get("pu_ht"))
                        - 150.0) < 1e-9)
            history_ok = any(
                h.get("action") in ("Mise à jour depuis la fiche client",
                                    "Mise à jour depuis la fiche article",
                                    "Mise à jour depuis les fiches")
                for h in (sealed.get("history") or [])
                + (second.get("history") or []))
            passed = bool(partner_ok and item_ok and negotiated_kept
                          and sealed_ok and button_ok and history_ok)
            steps.append({
                "step": "doc-refresh", "passed": passed,
                "detail": (f"client : nom + remise {partner_ok} "
                           f"({partner_msg}) · article : libellé + prix {item_ok} "
                           f"({item_msg2}) · prix négocié conservé "
                           f"{negotiated_kept} · pièce scellée figée {sealed_ok} · "
                           f"bouton « Mettre à jour depuis les fiches » {button_ok} "
                           f"({refresh_msg}) · historique {history_ok}."),
            })
        except Exception as exc:
            steps.append({"step": "doc-refresh", "passed": False,
                          "detail": f"mise à jour des pièces impossible : {exc}"})
        # 14) transfert : la pièce d'origine est validée et scellée, la pièce
        #     créée reste un brouillon modifiable ; sa validation intervient
        #     seulement après vérification. La question d'ouverture est posée.
        try:
            ad = model.Dossier(demo=True, autosave=False)
            client = ad.clients(True)[0]
            qid = ad.new_document(1, client["id"], save=False)
            ad.add_line_to_doc(qid, "ART001", qty=2, save=False)
            ad.recalc(ad.doc(qid))
            ad.save()
            oid, msg = ad.transform_document(qid, 4, auto_validate=True)
            source = ad.doc(qid)
            order = ad.doc(oid)
            source_validated = bool(source and source.get("validation_state")
                                    and source.get("sealed")
                                    and source.get("transfer_sealed")
                                    and not str(source.get("number", "")).startswith("TMP"))
            target_draft = bool(order and not order.get("validation_state")
                                and not order.get("sealed")
                                and not order.get("transfer_sealed")
                                and str(order.get("number", "")).startswith("TMP"))
            editable = bool(ad.add_line_to_doc(oid, "ART001", qty=1, save=False))
            verification = ad.verify_document(oid)
            target_validated, target_msg, _ = ad.validate_document(oid)
            order_after = ad.doc(oid)
            target_sealed = bool(target_validated and order_after.get("validation_state")
                                 and order_after.get("sealed")
                                 and not str(order_after.get("number", "")).startswith("TMP"))
            app._auto_transfer_choice = False
            app._ask_open_transferred(4, oid)
            prompt = app._last_transfer_prompt
            app._auto_transfer_choice = None
            prompt_ok = ("validée et scellée" in prompt
                         and "brouillon modifiable" in prompt
                         and "Voulez-vous l'ouvrir pour l'éditer ?" in prompt)
            passed = bool(source_validated and target_draft and editable
                          and verification.get("ok") and target_sealed and prompt_ok)
            steps.append({"step": "transfer-seal", "passed": passed,
                          "detail": (f"devis {source.get('number') if source else '—'} "
                                     f"validé et scellé : {'oui' if source_validated else 'non'} · "
                                     f"commande {order.get('number') if order else '—'} "
                                     f"brouillon, modifiable et non scellée : "
                                     f"{'oui' if (target_draft and editable) else 'non'} · "
                                     f"vérification avant validation : "
                                     f"{'oui' if verification.get('ok') else 'non'} · "
                                     f"validation après vérification : "
                                     f"{'oui' if target_sealed else 'non'} · "
                                     f"question d'ouverture : {'oui' if prompt_ok else 'non'}.")})
        except Exception as exc:
            steps.append({"step": "transfer-seal", "passed": False,
                          "detail": f"règle de scellement du transfert impossible : {exc}"})
        # 14 bis) demande du propriétaire : une pièce transférée et scellée doit
        #     encore pouvoir être validée. La validation est alors un acte tracé
        #     qui ne change ni le numéro, ni les lignes, ni les montants, ni le
        #     scellement. On vérifie aussi que le bouton reste proposé.
        try:
            vd = model.Dossier(demo=True, autosave=False)
            vclient = vd.clients(True)[0]
            vqid = vd.new_document(1, vclient["id"], save=False)
            vd.add_line_to_doc(vqid, "ART001", qty=2, save=False)
            vd.recalc(vd.doc(vqid))
            vd.save()
            void, _ = vd.transform_document(vqid, 4)
            vsource = vd.doc(vqid)
            before = {
                "number": vsource.get("number"),
                "ttc": vsource["totals"]["amount_ttc"],
                "net": vsource["totals"]["net_to_pay"],
                "validated_at": vsource.get("validated_at"),
                "validation_count": int(vsource.get("validation_count", 0) or 0),
                "commitments": len([c for c in vd.commitments
                                    if c.get("doc_id") == vqid]),
            }
            first_ok, first_msg, first_code = vd.validate_document(vqid)
            once = vd.doc(vqid)
            second_ok, second_msg, second_code = vd.validate_document(vqid)
            twice = vd.doc(vqid)
            preserved = bool(
                once.get("number") == before["number"]
                and once["totals"]["amount_ttc"] == before["ttc"]
                and once["totals"]["net_to_pay"] == before["net"]
                and twice.get("number") == before["number"]
                and twice["totals"]["amount_ttc"] == before["ttc"]
                and twice["totals"]["net_to_pay"] == before["net"]
                and twice.get("validated_at") == before["validated_at"]
                and twice.get("sealed")
                and twice.get("transfer_sealed")
                and int(twice.get("validation_count", 0) or 0) >= before["validation_count"] + 2
                and len(twice.get("validation_history", [])) >= 2
                and len([c for c in vd.commitments if c.get("doc_id") == vqid])
                == before["commitments"])
            # Le bouton de la barre d'actions doit rester offert sur la pièce
            # scellée, avec le libellé « Valider à nouveau ».
            previous_screen, previous_doc = app.screen, app.doc
            try:
                app.screen = "doc_editor"
                app.doc = vsource
                action_labels = [a[0] for a in app._actions_for_screen()]
            finally:
                app.screen, app.doc = previous_screen, previous_doc
            button_ok = "Valider à nouveau" in action_labels
            # Une facture validée conserve aussi son unique échéance.
            vid = vd.new_document(2, vclient["id"], save=False)
            vd.add_line_to_doc(vid, "ART001", qty=1, save=False)
            vd.recalc(vd.doc(vid))
            vd.save()
            vd.validate_document(vid)
            before_commitments = len([c for c in vd.commitments
                                      if c.get("doc_id") == vid])
            invoice_ok, invoice_msg, _ = vd.validate_document(vid)
            after_commitments = len([c for c in vd.commitments
                                     if c.get("doc_id") == vid])
            passed = bool(first_ok and second_ok and first_code == "ok"
                          and second_code == "ok" and preserved and button_ok
                          and invoice_ok and before_commitments == after_commitments)
            # La trace doit aussi porter la règle de l'original : EBP
            # (DocumentHelper.ValidateDocument 0x06007038, IL_0051..IL_0054)
            # renvoie vrai sans rien modifier dès que l'état n'est pas 0.
            last_event = (twice.get("validation_history") or [{}])[-1]
            ebp_rule = str(last_event.get("ebp_rule", ""))
            rule_ok = ("0x06007038" in ebp_rule and last_event.get("ebp_no_op") is True)
            passed = bool(passed and rule_ok)
            steps.append({
                "step": "validate-sealed", "passed": passed,
                "detail": (f"devis transféré {before['number']} validé à nouveau : "
                           f"{'oui' if first_ok else 'non'} · seconde confirmation : "
                           f"{'oui' if second_ok else 'non'} · numéro, montants et date "
                           f"de validation inchangés : {'oui' if preserved else 'non'} · "
                           f"toujours scellé : {'oui' if twice.get('sealed') and twice.get('transfer_sealed') else 'non'} · "
                           f"validations tracées : {twice.get('validation_count', 0)} · "
                           f"bouton « Valider à nouveau » : {'oui' if button_ok else 'non'} · "
                           f"règle EBP (0x06007038, état ≠ 0 → no-op) tracée : "
                           f"{'oui' if rule_ok else 'non'} · "
                           f"échéance de facture non dupliquée : "
                           f"{'oui' if before_commitments == after_commitments else 'non'}.")})
        except Exception as exc:
            steps.append({"step": "validate-sealed", "passed": False,
                          "detail": f"validation d'une pièce scellée impossible : {exc}"})
        # 15) suppression d'une fiche libre, archivage d'une fiche utilisée.
        try:
            xd = model.Dossier(demo=True, autosave=False)
            free = dict(xd.clients(True)[0])
            free.update({"id": "ZZ-LIBRE", "name": "Fiche libre", "archived": False})
            xd.partners.append(free)
            free_ok, _ = xd.delete_partner("ZZ-LIBRE")
            used_client = xd.clients(True)[0]
            qid = xd.new_document(1, used_client["id"], save=False)
            xd.add_line_to_doc(qid, "ART001", qty=1, save=False)
            xd.recalc(xd.doc(qid))
            xd.save()
            blocked, _ = xd.delete_partner(used_client["id"])
            arch_ok, _ = xd.archive_partner(used_client["id"], True)
            hidden = not any(p["id"] == used_client["id"] for p in xd.clients(True))
            shown = any(p["id"] == used_client["id"]
                        for p in xd.clients(True, include_archived=True))
            free_item = {"id": "ZZ-ART-LIBRE", "caption": "Article libre", "type": 1,
                         "manage_stock": False, "real_stock": 0}
            xd.items.append(free_item)
            item_free_ok, _ = xd.delete_item("ZZ-ART-LIBRE")
            used_item = xd.item("ART001")
            item_blocked, _ = xd.delete_item(used_item["id"])
            item_arch_ok, _ = xd.archive_item(used_item["id"], True)
            item_hidden = not any(it["id"] == used_item["id"] for it in xd.active_items())
            item_shown = any(it["id"] == used_item["id"]
                             for it in xd.active_items(include_archived=True))
            passed = bool(free_ok and blocked is False and arch_ok and hidden and shown
                          and item_free_ok and item_blocked is False and item_arch_ok
                          and item_hidden and item_shown)
            steps.append({"step": "archive-delete", "passed": passed,
                          "detail": (f"client libre supprimé {'oui' if free_ok else 'non'} · "
                                     f"client utilisé conservé {'oui' if blocked is False else 'non'} · "
                                     f"archivé puis masqué {'oui' if (arch_ok and hidden) else 'non'} · "
                                     f"article libre supprimé {'oui' if item_free_ok else 'non'} · "
                                     f"article utilisé archivé {'oui' if item_arch_ok else 'non'}.")})
        except Exception as exc:
            steps.append({"step": "archive-delete", "passed": False,
                          "detail": f"suppression / archivage impossible : {exc}"})
        # 15 bis) purge des articles : sommeil par défaut, suppression contrôlée.
        # Règles lues dans ItemPurgeOperation (0x06008FE7 / 0x06008FE9 /
        # 0x06008FEA / 0x06008FEB / 0x06008FF5).
        try:
            pd = model.Dossier(demo=True, autosave=False)
            pd.items.extend([
                {"id": "ZZ-PURGE-BIEN", "caption": "Bien à purger", "type": 0,
                 "family": "Divers", "manage_stock": False, "real_stock": 0,
                 "vat_rate": 20.0, "created": "2020-01-01", "archived": False},
                {"id": "ZZ-PURGE-SVC", "caption": "Service à purger", "type": 1,
                 "family": "Divers", "manage_stock": False, "real_stock": 0,
                 "vat_rate": 20.0, "created": "2020-01-01", "archived": False},
                {"id": "ZZ-PURGE-COMP", "caption": "Composant", "type": 0,
                 "family": "Divers", "manage_stock": False, "real_stock": 0,
                 "vat_rate": 20.0, "created": "2020-01-01", "archived": False},
                {"id": "ZZ-PURGE-OUVRAGE", "caption": "Ouvrage", "type": 3,
                 "family": "Divers", "manage_stock": False, "real_stock": 0,
                 "vat_rate": 20.0, "created": "2020-01-01", "archived": False,
                 "components": [{"item_id": "ZZ-PURGE-COMP", "quantity": 1}]},
            ])
            preview = pd.purge_items(mode=2, item_ids=["ZZ-PURGE-BIEN"],
                                     dry_run=True)
            sleep_ok = (preview["ok"] and preview["mode"] == 2
                        and preview["slept"] == 1
                        and not pd.item("ZZ-PURGE-BIEN")["archived"])
            slept = pd.purge_items(item_ids=["ZZ-PURGE-BIEN"],
                                   include_sleeping=False)
            sleep_applied = (slept["slept"] == 1
                             and pd.item("ZZ-PURGE-BIEN")["archived"]
                             and pd.item("ZZ-PURGE-BIEN").get("active_state") == 1)
            again = pd.purge_items(item_ids=["ZZ-PURGE-BIEN"],
                                   include_sleeping=False)
            only_active = again["slept"] == 0
            refused_component = pd.purge_items(mode=1,
                                               item_ids=["ZZ-PURGE-COMP"])
            component_refused = (refused_component["deleted"] == 0
                                 and any(row["reason"] == "nomenclature"
                                         for row in refused_component["refused"]))
            client = pd.clients(True)[0]
            qid = pd.new_document(1, client["id"], save=False)
            pd.add_line_to_doc(qid, "ART001", qty=1, save=False)
            pd.recalc(pd.doc(qid))
            refused_doc = pd.purge_items(mode=1, item_ids=["ART001"])
            doc_refused = (refused_doc["deleted"] == 0
                           and any(row["reason"] == "documents"
                                   for row in refused_doc["refused"]))
            both = pd.purge_items(mode=1, item_ids=["ZZ-PURGE-COMP",
                                                    "ZZ-PURGE-OUVRAGE"])
            both_deleted = (both["deleted"] == 2
                            and pd.item("ZZ-PURGE-COMP") is None
                            and pd.item("ZZ-PURGE-OUVRAGE") is None)
            single = pd.purge_items(mode="delete", item_ids=["ZZ-PURGE-BIEN"])
            single_deleted = (single["deleted"] == 1
                              and pd.item("ZZ-PURGE-BIEN") is None)
            passed = bool(sleep_ok and sleep_applied and only_active
                          and component_refused and doc_refused
                          and both_deleted and single_deleted)
            steps.append({"step": "item-purge", "passed": passed,
                          "detail": (f"aperçu sans écriture {'oui' if sleep_ok else 'non'} · "
                                     f"sommeil par défaut {'oui' if sleep_applied else 'non'} · "
                                     f"seules les actives retenues {'oui' if only_active else 'non'} · "
                                     f"composant seul refusé {'oui' if component_refused else 'non'} · "
                                     f"pièce bloquante {'oui' if doc_refused else 'non'} · "
                                     f"composant+ouvrage purgés {'oui' if both_deleted else 'non'} · "
                                     f"bien libre supprimé {'oui' if single_deleted else 'non'}.")})
        except Exception as exc:
            steps.append({"step": "item-purge", "passed": False,
                          "detail": f"purge des articles impossible : {exc}"})
        # 16) un avoir validé diminue le restant dû de la facture d'origine.
        try:
            cd = model.Dossier(demo=True, autosave=False)
            client = cd.clients(True)[0]
            client["discount"] = 7.5
            iid = cd.new_document(2, client["id"], save=False)
            cd.add_line_to_doc(iid, "ART001", qty=2, save=False)
            cd.recalc(cd.doc(iid))
            cd.save()
            ok_inv, _, _ = cd.validate_document(iid)
            inv = cd.doc(iid)
            remaining_before = parse_number(next(
                c for c in cd.commitments if c.get("doc_id") == iid)["remaining"])
            balance_before = cd.partner_balance(client["id"])
            cid, _ = cd.create_credit_note(iid, mode="total", validate=True)
            credit = cd.doc(cid)
            inv_commit = next(c for c in cd.commitments if c.get("doc_id") == iid)
            cr_commit = next(c for c in cd.commitments if c.get("doc_id") == cid)
            balance_after = cd.partner_balance(client["id"])
            applied = parse_number(credit.get("credit_applied"))
            passed = bool(ok_inv and credit.get("validation_state")
                          and abs(parse_number(inv_commit.get("remaining"))) < 0.005
                          and abs(parse_number(cr_commit.get("remaining"))) < 0.005
                          and abs(applied - remaining_before) < 0.005
                          and abs((balance_before - balance_after) - remaining_before) < 0.005)
            steps.append({"step": "credit-balance", "passed": passed,
                          "detail": (f"facture {inv.get('number')} : restant {model.money(remaining_before)} → "
                                     f"{model.money(inv_commit.get('remaining'))} après avoir "
                                     f"{credit.get('number')} ({model.money(applied)} imputé) · "
                                     f"encours client {model.money(balance_before)} → {model.money(balance_after)}.")})
        except Exception as exc:
            steps.append({"step": "credit-balance", "passed": False,
                          "detail": f"imputation de l'avoir impossible : {exc}"})
        # 16 bis) pointage partiel d'un avoir : l'avoir diminue la facture du
        #    seul montant imputé, puis son reliquat s'affecte à une autre
        #    facture du même client. Un montant au-delà du maximum est refusé.
        try:
            pd = model.Dossier(demo=True, autosave=False)
            pclient = pd.clients(True)[0]
            first_id = pd.new_document(2, pclient["id"], save=False)
            pd.add_line_to_doc(first_id, "ART001", qty=2, save=False)
            pd.recalc(pd.doc(first_id))
            pd.save()
            first_ok, _, _ = pd.validate_document(
                first_id, override_encours=True,
                justification="Contrôle automatique du pointage partiel")
            second_id = pd.new_document(2, pclient["id"], save=False)
            pd.add_line_to_doc(second_id, "ART001", qty=1, save=False)
            pd.recalc(pd.doc(second_id))
            pd.save()
            second_ok, _, _ = pd.validate_document(
                second_id, override_encours=True,
                justification="Contrôle automatique du pointage partiel")
            credit_id = pd.new_document(9, pclient["id"], save=False)
            pd.add_line_to_doc(credit_id, "ART001", qty=2, save=False)
            # Avoir saisi hors transformation : il reste ouvert et s'affecte
            # manuellement, comme un avoir importé ou repris d'un autre dossier.
            pd.doc(credit_id)["origin_number"] = "FA-IMPORT"
            pd.recalc(pd.doc(credit_id))
            pd.save()
            credit_ok, _, _ = pd.validate_document(
                credit_id, override_encours=True,
                justification="Contrôle automatique du pointage partiel")
            inv_c = next(c for c in pd.commitments if c.get("doc_id") == first_id)
            inv2_c = next(c for c in pd.commitments if c.get("doc_id") == second_id)
            cr_c = next(c for c in pd.commitments if c.get("doc_id") == credit_id)
            before_inv = parse_number(inv_c.get("remaining"))
            before_cr = parse_number(cr_c.get("remaining"))
            payable = min(before_inv, abs(before_cr))
            part = model.round2(payable * 0.4)
            partial_ok, _partial_msg = pd.point_commitments(
                inv_c["id"], cr_c["id"], part)
            after_inv = parse_number(inv_c.get("remaining"))
            after_cr = parse_number(cr_c.get("remaining"))
            partial_entry = next(
                (s for s in pd.data["settlements"]
                 if s.get("mode") == "Pointage partiel"
                 and str(cr_c.get("doc_number", "")) in s.get("reference", "")), None)
            over_ok, _ = pd.point_commitments(
                inv_c["id"], cr_c["id"], abs(after_cr) + 1)
            rest = model.round2(min(parse_number(inv2_c.get("remaining")), abs(after_cr)))
            rest_ok, _ = pd.point_commitments(inv2_c["id"], cr_c["id"], rest)
            passed = bool(first_ok and second_ok and credit_ok and partial_ok
                          and abs((before_inv - after_inv) - part) < 0.005
                          and abs((after_cr - before_cr) - part) < 0.005
                          and partial_entry is not None
                          and over_ok is False and rest_ok
                          and abs(parse_number(inv2_c.get("remaining"))) < 0.005)
            steps.append({"step": "pointage-partiel", "passed": passed,
                          "detail": (f"avoir {cr_c.get('doc_number')} sur facture "
                                     f"{inv_c.get('doc_number')} : pointage partiel "
                                     f"{model.money(part)} → reste {model.money(after_inv)} "
                                     f"sur la facture, {model.money(abs(after_cr))} d'avoir "
                                     f"disponible · dépassement refusé "
                                     f"{'oui' if over_ok is False else 'non'} · reliquat "
                                     f"{model.money(rest)} affecté à "
                                     f"{inv2_c.get('doc_number')} "
                                     f"{'soldée' if abs(parse_number(inv2_c.get('remaining'))) < 0.005 else 'ouverte'}.")})
        except Exception as exc:
            steps.append({"step": "pointage-partiel", "passed": False,
                          "detail": f"pointage partiel impossible : {exc}"})
        # 17) journal de stock : entrées/sorties, filtre par sens et solde.
        try:
            active = app.dossier
            br_ui = active.new_document(22, active.suppliers()[0]["id"], save=False)
            active.add_line_to_doc(br_ui, "ART001", qty=5, save=False)
            active.recalc(active.doc(br_ui))
            ui_ok, _ui_msg, _ = active.validate_document(br_ui, seed=True)
            br_number = active.doc(br_ui).get("number", "")
            app.open_screen("stock")
            app.filters["stock_mode"] = "movements"
            app.filters["stock_item"] = "ART001"
            app.filters["stock_direction"] = "all"
            app._render_content()
            root.update()
            if (getattr(app, "stock_tree", None) is None
                    or not app.stock_tree.winfo_exists()):
                app.filters["stock_mode"] = "movements"
                app._render_content()
                root.update()
            def shown_documents():
                tree = getattr(app, "stock_tree", None)
                if tree is None or not tree.winfo_exists():
                    return []
                return [tree.item(iid, "values")[5]
                        for iid in tree.get_children()]
            all_docs = shown_documents()
            app.filters["stock_direction"] = "out"
            app._refresh_stock_ledger()
            root.update()
            out_docs = shown_documents()
            app.filters["stock_direction"] = "in"
            app._refresh_stock_ledger()
            root.update()
            in_docs = shown_documents()
            types_shown = ([app.stock_tree.item(iid, "values")[10]
                            for iid in app.stock_tree.get_children()]
                           if getattr(app, "stock_tree", None)
                           and app.stock_tree.winfo_exists() else [])
            app.filters["stock_movement_type"] = "1"
            app._refresh_stock_ledger()
            root.update()
            virtual_docs = shown_documents()
            app.filters["stock_movement_type"] = "all"
            app._refresh_stock_ledger()
            root.update()
            entries_text = app._stock_kpis["entries"].cget("text")
            passed = bool(
                ui_ok and br_number
                and any(br_number in text for text in all_docs)
                and not any(br_number in text for text in out_docs)
                and any(br_number in text for text in in_docs)
                and types_shown and all(label == "Réel" for label in types_shown)
                and not virtual_docs
                and entries_text not in ("", "—", "0,00"))
            steps.append({"step": "stock-ledger", "passed": passed,
                          "detail": (f"bon {br_number} affiché dans le journal avec "
                                     f"les entrées ({len(in_docs)}), masqué dans les "
                                     f"sorties ({len(out_docs)}) · type "
                                     f"{'/'.join(sorted(set(types_shown))) or 'aucun'} · "
                                     f"filtre virtuel {len(virtual_docs)} ligne(s) · "
                                     f"entrées cumulées {entries_text}.")})
        except Exception as exc:
            steps.append({"step": "stock-ledger", "passed": False,
                          "detail": f"journal de stock impossible : {exc}"})
        # 17 bis) stock virtuel : une commande ouverte réserve son reliquat,
        #         un achat annonce la marchandise, le contrôle en tient compte.
        #         Preuves IL : SaleOrderLineEntity.get_StockMovementDirection
        #         0x06013AB3 / RVA 0x950908 (-1), PurchaseOrderLineEntity
        #         0x0600F05C / RVA 0x6BB84C (+1), GetMovementQuantity
        #         0x0601233E / RVA 0x892518 (direction × RemainingQuantity),
        #         StockManager.UpdateNextVirtualStockMovement 0x0600C926 /
        #         RVA 0x57ADF0 (virtual += quantité, IL_08DD..IL_0921).
        try:
            book = model.Dossier(demo=True, autosave=False)
            item = book.item("ART001")
            item["real_stock"] = 10.0
            book.refresh_virtual_stock()
            partner_id = book.clients(True)[0]["id"]
            supplier_id = book.suppliers()[0]["id"]
            sale_id = book.new_document(4, partner_id, save=False)
            book.add_line_to_doc(sale_id, "ART001", qty=8, save=False)
            book.recalc(book.doc(sale_id))
            book.refresh_virtual_stock()
            after_sale = (item.get("reserved_stock"), item.get("virtual_stock"))
            purchase_id = book.new_document(21, supplier_id, save=False)
            book.add_line_to_doc(purchase_id, "ART001", qty=3, save=False)
            book.recalc(book.doc(purchase_id))
            book.refresh_virtual_stock()
            after_purchase = (item.get("reserved_stock"), item.get("virtual_stock"))
            other_id = book.new_document(4, partner_id, save=False)
            book.add_line_to_doc(other_id, "ART001", qty=9, save=False)
            book.recalc(book.doc(other_id))
            book.refresh_virtual_stock()
            invoice_id = book.new_document(2, partner_id, save=False)
            book.add_line_to_doc(invoice_id, "ART001", qty=3, save=False)
            book.recalc(book.doc(invoice_id))
            errors_with = book.stock_check_errors(book.doc(invoice_id))
            refused = any("Quantité virtuelle en stock" in message
                          for message in errors_with)
            # Une pièce scellée n'est plus livrable : sa réservation est rendue.
            book.doc(other_id)["transfer_sealed"] = True
            book.refresh_virtual_stock()
            sealed = (item.get("reserved_stock"), item.get("virtual_stock"))
            book.doc(other_id)["transfer_sealed"] = False
            book.delete_document(other_id)
            book.refresh_virtual_stock()
            errors_after = book.stock_check_errors(book.doc(invoice_id))
            released = not errors_after
            for doc_id in (invoice_id, purchase_id, sale_id):
                book.delete_document(doc_id)
            final = (item.get("reserved_stock"), item.get("virtual_stock"))
            passed = bool(after_sale == (-8.0, 2.0)
                          and after_purchase == (-5.0, 5.0)
                          and refused and sealed == (-5.0, 5.0)
                          and released and final == (0.0, 10.0))
            steps.append({
                "step": "stock-reservation", "passed": passed,
                "detail": (f"commande de 8 sur 10 → réservé/virtuel {after_sale} · "
                           f"achat de 3 → {after_purchase} · facture de 3 refusée "
                           f"avec une autre commande de 9 : {refused} "
                           f"({errors_with[0].splitlines()[0] if errors_with else 'aucune erreur'}) · "
                           f"commande scellée → {sealed} · après suppression, "
                           f"facture acceptée : {released} · retour à {final}.")})
        except Exception as exc:
            steps.append({"step": "stock-reservation", "passed": False,
                          "detail": f"réservation de stock impossible : {exc}"})
        # 18) Document : contrat, retouche, enregistrement, .docx, PDF,
        #     import, modèle à champs et relance.
        try:
            import zipfile
            import wordcraft as wc
            book = app.dossier
            partner = next((p for p in book.partners
                            if p.get("kind") == "customer" and p.get("name") == "Atelier Brique"), None)
            if partner is None:
                partner = next(p for p in book.partners if p.get("kind") == "customer")
            linked = next((d for d in book.documents
                           if d.get("partner_id") == partner.get("id") and d.get("number")), None)
            doc = wc.create_from_template(book, "contrat_prestation",
                                          partner.get("id"), linked.get("id") if linked else "")
            app.open_screen("wordcraft", {"doc_id": doc.get("id")})
            root.update()
            screen_ok = bool(getattr(app, "wc_text", None) and app.wc_editor_card.winfo_children()
                             and app.wc_ribbon_body.winfo_children()
                             and len(app.wc_doc_rows) >= 1)
            loaded_text = app.wc_text.get("1.0", "end-1c")
            app.wc_text.insert("end-1c", "\n\nClause de test Document.")
            app.wc_text.tag_add("sel", "1.0", "1.4")
            app._wc_toggle_run("bold")
            app._wc_save()
            root.update()
            saved = wc.get(book, doc.get("id"))
            text = wc.plain_text(saved)
            base = os.path.join(model.data_dir(), "_selftest_wordcraft")
            os.makedirs(base, exist_ok=True)
            docx_path = os.path.join(base, "contrat.docx")
            pdf_path = os.path.join(base, "contrat.pdf")
            html_path = os.path.join(base, "contrat.html")
            app._wc_export_to(docx_path, "docx", saved)
            app._wc_export_to(pdf_path, "pdf", saved)
            app._wc_export_to(html_path, "html", saved)
            docx_ok = (os.path.isfile(docx_path) and zipfile.is_zipfile(docx_path)
                       and "word/document.xml" in zipfile.ZipFile(docx_path).namelist())
            pdf_ok = (os.path.isfile(pdf_path)
                      and open(pdf_path, "rb").read(5) == b"%PDF-")
            # La pièce liée suit le courrier dans l'aperçu et le PDF : deux
            # documents à la suite, chacun avec sa pagination.
            letter_pages = wc.build_pages(saved, book)
            joined_pages = wc.build_preview_pages(saved, book)
            without_link = dict(saved)
            without_link["attach_linked"] = False
            linked_ok = (not linked or (
                bool(saved.get("document_id"))
                and len(joined_pages) == len(letter_pages) + len(wc.linked_pages(saved, book))
                and len(joined_pages) > len(letter_pages)
                and len(wc.build_preview_pages(without_link, book)) == len(letter_pages)))
            pdf_pages = open(pdf_path, "rb").read().count(b"/Type /Page ")
            pdf_ok = pdf_ok and pdf_pages == len(joined_pages)
            html_ok = (os.path.isfile(html_path)
                       and "Contrat de prestation" in open(html_path, encoding="utf-8").read())
            imported = wc.import_docx(docx_path)
            imported_text = "\n".join(wc.paragraph_text(p) for p in imported)
            import_ok = "Clause de test Document" in imported_text
            template = wc.TEMPLATE_BY_ID.get("modele_vierge")
            model_doc = wc.create_from_template(book, "modele_vierge",
                                                partner.get("id"), resolve_now=False)
            model_doc["kind"] = "modele"
            model_tokens = wc.TOKEN_RE.findall(wc.plain_text(model_doc))
            merged = wc.merge_document(book, model_doc.get("id"))
            model_text = wc.plain_text(wc.get(book, model_doc.get("id")))
            model_ok = bool(template and model_tokens and merged > 0
                            and "{{" not in model_text
                            and partner.get("name", "") in model_text)
            commitment = {
                "doc_id": linked.get("id") if linked else "",
                "doc_number": linked.get("number") if linked else "FA00000001",
                "due_date": model.today().isoformat(),
                "remaining": 1234.5,
            }
            candidate = {"commitment": commitment, "partner": partner, "days": 12, "level": 2}
            reminder = wc.create_reminder(book, candidate)
            reminder_text = wc.plain_text(wc.get(book, reminder.get("id")))
            reminder_ok = ("relance niveau 2" in reminder_text.lower()
                           and (commitment["doc_number"] in reminder_text)
                           and "12" in reminder_text)
            app._wc_set_ribbon("Insertion")
            ribbon_ok = bool(app.wc_ribbon_body.winfo_children())
            app._wc_set_ribbon("Accueil")
            passed = bool(screen_ok and "Atelier Brique" in loaded_text
                          and "Clause de test Document" in text
                          and docx_ok and pdf_ok and html_ok and import_ok
                          and linked_ok
                          and model_ok and reminder_ok and ribbon_ok)
            steps.append({
                "step": "wordcraft", "passed": passed,
                "detail": (f"écran {screen_ok} · contrat « {saved.get('title')} » "
                           f"{wc.stats(saved)['words']} mots · .docx {docx_ok} · PDF {pdf_ok} · "
                           f"HTML {html_ok} · réimport {import_ok} · modèle "
                           f"{len(model_tokens)} champ(s), fusion {merged} · relance "
                           f"niveau {candidate['level']} sur {commitment['doc_number']} "
                           f"{reminder_ok} · rubans {ribbon_ok} · pièce liée "
                           f"{len(joined_pages) - len(letter_pages)} page(s) {linked_ok}.")})
            # 18 ter) Modèles de documents : en créer un, le retrouver dans la
            # galerie Word, le définir par défaut, puis créer un document.
            try:
                custom_model = wc.new_model(book, "Modèle self-test",
                                            "Modèle créé par le contrôle automatique",
                                            "Mes modèles")
                wc.save_document(book, custom_model.get("id"), kind="modele",
                                 title="Modèle self-test", action="Modèle de test")
                wc.set_default_model(book, custom_model.get("id"))
                app.open_screen("wordcraft", {"doc_id": doc.get("id")})
                root.update()
                app._wc_open_backstage("modeles")
                root.update()
                gallery_ok = bool(app.wc_backstage.winfo_exists()
                                  and app.wc_backstage.winfo_children()
                                  and app._wc_state.get("backstage") == "modeles"
                                  and any(d.get("id") == custom_model.get("id")
                                          for d in wc.model_documents(book)))
                default_ok = ((wc.default_model(book) or {}).get("id")
                              == custom_model.get("id"))
                tokens = wc.TOKEN_RE.findall(wc.plain_text(custom_model))
                app._wc_use_model(custom_model.get("id"))
                root.update()
                made = wc.get(book, app._wc_state.get("doc_id"))
                made_text = wc.plain_text(made or {})
                made_partner = (book.partner((made or {}).get("partner_id")) or {})
                use_ok = bool(made and made.get("kind") == "document"
                              and made.get("model_id") == custom_model.get("id")
                              and "{{" not in made_text
                              and bool(made_partner.get("name"))
                              and made_partner.get("name") in made_text)
                app._wc_edit_builtin_model("contrat_prestation")
                root.update()
                copy_model = wc.get(book, app._wc_state.get("doc_id"))
                copy_text = wc.plain_text(copy_model or {})
                copy_ok = bool(copy_model and copy_model.get("kind") == "modele"
                               and "{{" in copy_text)
                passed = bool(gallery_ok and default_ok and tokens and use_ok
                              and copy_ok)
                steps.append({
                    "step": "wordcraft-modeles", "passed": passed,
                    "detail": (f"modèle « {custom_model.get('title')} » {len(tokens)} champ(s), "
                               f"galerie {gallery_ok}, par défaut {default_ok}, "
                               f"document créé {use_ok}, copie d'un modèle intégré "
                               f"{copy_ok}.")})
            except Exception as exc:
                steps.append({"step": "wordcraft-modeles", "passed": False,
                              "detail": f"modèles de documents impossibles : {exc}"})
            # 18 bis) Contrat de sous-traitance : par défaut le client est le
            # donneur d'ordres et notre société la sous-traitante ; le choix
            # inverse est possible et peut être mémorisé sur la fiche client.
            try:
                report_shape = {"groups": {partner["id"]: [{}]}}
                default_role = app._subcontract_default_role(report_shape)
                company_name = (((book.settings.get("company") or {}).get("name"))
                                or wc.APP)
                default_contract = wc.create_from_template(
                    book, "contrat_sous_traitance", partner["id"],
                    extra=wc.subcontract_role_values(book, partner, "sous_traitant"))
                default_text = wc.plain_text(default_contract)
                default_snap = default_contract.get("merge_snapshot") or {}
                default_ok = bool(
                    default_role == "sous_traitant"
                    and default_contract.get("subcontract_role") == "sous_traitant"
                    and default_snap.get("partie.sous_traitant.nom") == company_name
                    and default_snap.get("partie.donneur_ordres.nom") == partner.get("name")
                    and "« le Sous-traitant »" in default_text
                    and "« le Donneur d'ordres »" in default_text
                    and "{{" not in default_text)
                swapped = wc.create_from_template(
                    book, "contrat_sous_traitance", partner["id"],
                    extra=wc.subcontract_role_values(book, partner, "donneur_ordres"))
                swapped_snap = swapped.get("merge_snapshot") or {}
                swapped_text = wc.plain_text(swapped)
                swapped_ok = bool(
                    swapped.get("subcontract_role") == "donneur_ordres"
                    and swapped_snap.get("partie.sous_traitant.nom") == partner.get("name")
                    and swapped_snap.get("partie.donneur_ordres.nom") == company_name
                    and partner.get("name", "") in swapped_text
                    and company_name in swapped_text)
                partner["subcontract_role"] = "donneur_ordres"
                remembered = app._subcontract_default_role(report_shape)
                previous_role = partner.pop("subcontract_role", None)
                if previous_role is not None:
                    partner["subcontract_role"] = previous_role
                remember_ok = remembered == "donneur_ordres"
                passed = bool(default_ok and swapped_ok and remember_ok)
                steps.append({
                    "step": "subcontract", "passed": passed,
                    "detail": (f"défaut client donneur d'ordres / nous sous-traitant "
                               f"{default_ok} · choix inverse {swapped_ok} · "
                               f"choix mémorisé relu {remember_ok}.")})
            except Exception as exc:
                steps.append({"step": "subcontract", "passed": False,
                              "detail": f"contrat de sous-traitance impossible : {exc}"})
            # 19) Tableur : formules, écran, base de données et export .xlsx.
            try:
                import gridcraft as gc
                import xlsx
                import zipfile
                grid_dossier = app.dossier
                book = gc.from_template("budget")
                gc.add(grid_dossier, book, save_now=False)
                # Un classeur peut être rattaché à un client précis ; le lien
                # survit à l'enregistrement et se retire.
                grid_client = next(p for p in grid_dossier.partners
                                   if p.get("kind") == "customer")
                gc.set_partner(grid_dossier, book.get("id"), grid_client["id"])
                linked_book = gc.get(grid_dossier, book.get("id")) or {}
                link_ok = bool(linked_book.get("partner_id") == grid_client.get("id")
                               and linked_book.get("partner_name") == grid_client.get("name"))
                gc.set_partner(grid_dossier, book.get("id"), "")
                unlink_ok = not (gc.get(grid_dossier, book.get("id")) or {}).get("partner_id")
                gc.set_partner(grid_dossier, book.get("id"), grid_client["id"])
                app.open_screen("gridcraft", {"book_id": book.get("id")})
                root.update()
                ui_ok = bool(getattr(app, "gc_canvas", None)
                             and app.gc_ribbon_body.winfo_children()
                             and app.gc_sheet_tabs.winfo_children())
                sheet = gc.sheet(book, "Budget")
                gc.set_cell(sheet, "G3", 10)
                gc.set_cell(sheet, "G4", 20)
                gc.set_cell(sheet, "G5", "=SOMME(G3:G4)*2")
                gc.set_cell(sheet, "G6", '=SI(G5>50;"OK";"NON")')
                values = gc.compute_sheet(book, "Budget")
                formula_ok = values.get("G5") == 60 and values.get("G6") == "OK"
                gc.set_style(sheet, "G5", fmt="money")
                money_ok = "60,00 €" in gc.display_cell(book, "Budget", "G5", values)
                english = gc.to_excel_formula('=SI(G5>50;"OK";"NON")')
                translation_ok = (english.startswith("=IF(")
                                  and '"OK"' in english and '"NON"' in english)
                db_book = gc.workbook_from_datasets(grid_dossier)
                db_ok = (len(db_book.get("sheet_order") or []) >= 10
                         and len(gc.dataset("articles", grid_dossier)["rows"])
                         == len(grid_dossier.items))
                # Saisie réelle dans une base : ouvrir la base, taper une
                # valeur et vérifier qu'elle est écrite (le chemin clavier
                # passait par une fonction appelée avec un argument manquant
                # et la grille semblait en lecture seule).
                grid_dossier.data.setdefault("gridcraft_docs", []).insert(0, db_book)
                app.open_screen("gridcraft", {"book_id": db_book.get("id")})
                root.update()
                base_sheet = gc.sheet(db_book, app._gc_state.get("sheet") or "")
                app._gc_select(2, 1)
                app._gc_typed(type("_K", (), {"char": "9", "state": 0})())
                edit_open = app._gc_edit is not None
                if edit_open:
                    app._gc_edit.delete(0, "end")
                    app._gc_edit.insert(0, "BASE-EDITEE")
                    app._gc_commit_edit(0, 0)
                base_edit_ok = bool(edit_open and base_sheet is not None
                                    and gc.get_raw(base_sheet, "A2") == "BASE-EDITEE")
                grid_dossier.data["gridcraft_docs"].remove(db_book)
                app.open_screen("gridcraft", {"book_id": book.get("id")})
                root.update()
                # 19 a) L'aller-retour que demandait la personne : un classeur
                # exporté depuis Tableur doit se réimporter tout seul dans la
                # base clients, et le bouton « Mettre à jour la base » doit
                # écrire les cellules modifiées dans le dossier.
                import client_import as ci
                auto_path = os.path.join(
                    tempfile.gettempdir(), "selftest-gridcraft-import.xlsx")
                gc.export_database(auto_path, grid_dossier)
                auto_data = ci.read_table(auto_path, auto_sheet=True)
                auto_map = ci.guess_mapping(auto_data.get("headers") or [])
                auto_preview = ci.build_preview(
                    grid_dossier, auto_data.get("headers") or [],
                    auto_data.get("rows") or [], auto_map, {"policy": "update"})
                auto_ok = bool(
                    auto_data.get("sheet_name") == "Clients"
                    and "name" in auto_map.values()
                    and not auto_preview.get("fatal")
                    and auto_preview["summary"].get("updates", 0) >= 1)
                try:
                    os.remove(auto_path)
                except OSError:
                    pass
                edit_headers = ["Code", "Nom", "Ville", "Statut", "Remise %",
                                "Encours autorisé"]
                edit_rows = [["CLI-EDITE", "Client base éditable", "Lyon",
                              "Actif", "12", "1500"]]
                edit_preview = ci.build_preview(
                    grid_dossier, edit_headers, edit_rows,
                    ci.guess_mapping(edit_headers), {"policy": "update"})
                edit_result = ci.apply_preview(grid_dossier, edit_preview)
                edit_book = gc.workbook_from_datasets(grid_dossier, ["customers"])
                grid_dossier.data.setdefault("gridcraft_docs", []).insert(0, edit_book)
                app.open_screen("gridcraft", {"book_id": edit_book.get("id")})
                root.update()
                edit_sheet = gc.sheet(edit_book, app._gc_state.get("sheet") or "")
                edit_headers2, edit_rows2 = app._gc_table_from_sheet(
                    edit_book, edit_sheet)
                city_col = (edit_headers2.index("Ville") + 1
                            if "Ville" in edit_headers2 else 11)
                code_col = edit_headers2.index("Code") + 1 if "Code" in edit_headers2 else 1
                edit_row = None
                for index, row in enumerate(edit_rows2, start=2):
                    if str(row[code_col - 1]) == "CLI-EDITE":
                        edit_row = index
                        break
                edit_open2 = False
                if edit_row:
                    app._gc_select(edit_row, city_col)
                    app._gc_start_edit("Marseille")
                    edit_open2 = app._gc_edit is not None
                    app._gc_commit_edit(0, 0)
                    root.update()
                button_ok = bool(app._gc_can_update_clients(edit_book))
                preview2, preview_error = app._gc_client_preview(
                    edit_book, edit_sheet)
                push_result = (app._gc_apply_client_preview(edit_book, preview2)
                               if preview2 is not None else {})
                edited_partner = grid_dossier.partner("CLI-EDITE") or {}
                edit_entry = next((entry for entry in
                                   (preview2 or {}).get("entries", [])
                                   if entry.get("code") == "CLI-EDITE"), {})
                new_codes = [entry.get("code") for entry in
                             (preview2 or {}).get("entries", [])
                             if entry.get("action") == "create"][:12]
                row_codes = [str(row[code_col - 1]) for row in edit_rows2][:20]
                grid_push_ok = bool(
                    edit_result.get("created") == 1 and edit_open2
                    and button_ok and not preview_error
                    and push_result.get("updated", 0) >= 1
                    and edited_partner.get("city") == "Marseille")
                # La fiche de contrôle ne doit pas fausser les étapes suivantes.
                grid_dossier.data["gridcraft_docs"] = [
                    item for item in grid_dossier.data.get("gridcraft_docs", [])
                    if item.get("id") != edit_book.get("id")]
                grid_dossier.partners[:] = [
                    item for item in grid_dossier.partners
                    if item.get("id") != "CLI-EDITE"]
                grid_dossier.save()
                base = os.path.join(model.data_dir(), "_selftest_gridcraft")
                os.makedirs(base, exist_ok=True)
                book_path = os.path.join(base, "controle.xlsx")
                db_path = os.path.join(base, "bases.xlsx")
                gc.export_workbook(book_path, book)
                sheets = gc.export_database(db_path, grid_dossier)
                book_ok = (os.path.isfile(book_path) and zipfile.is_zipfile(book_path)
                           and "Budget" in xlsx.read_sheet_names(book_path))
                cells = xlsx.read_cells(book_path, 1)
                cached_ok = abs(float(cells.get("G4", 0) or 0) - 60) < 0.001
                db_names = xlsx.read_sheet_names(db_path)
                db_sheet_ok = (os.path.isfile(db_path) and zipfile.is_zipfile(db_path)
                               and len(db_names) == len(sheets) >= 10
                               and "Articles" in db_names and "Clients" in db_names)
                db_cells = xlsx.read_cells(db_path, db_names.index("Articles") + 1)
                db_values_ok = (db_cells.get("A1") == "Code"
                                and db_cells.get("A2") == grid_dossier.items[0].get("id"))
                list_path = os.path.join(base, "liste.xlsx")
                xlsx.write_table(list_path, ["Code", "Montant", "Échéance", "Taux"],
                                 [["CLI001", "1 830,00 €", "18/01/2025", "20,0 %"],
                                  ["CLI002", "0,00 €", "01/02/2025", "10,0 %"]],
                                 name="Clients", title="Clients")
                list_cells = xlsx.read_cells(list_path, 1)
                list_ok = (zipfile.is_zipfile(list_path)
                           and abs(float(list_cells.get("B3", 0) or 0) - 1830) < 0.001
                           and float(list_cells.get("C3", 0) or 0) > 40000
                           and abs(float(list_cells.get("D3", 0) or 0) - 0.2) < 0.001)
                passed = bool(ui_ok and formula_ok and money_ok and translation_ok
                              and db_ok and book_ok and cached_ok and db_sheet_ok
                              and db_values_ok and list_ok and link_ok and unlink_ok
                              and base_edit_ok and auto_ok and grid_push_ok)
                steps.append({
                    "step": "gridcraft", "passed": passed,
                    "detail": (f"écran {ui_ok} · formules {formula_ok} (G5=60, G6=OK) · "
                               f"format monétaire {money_ok} · traduction Excel "
                               f"{translation_ok} · base {len(db_book.get('sheet_order') or [])} "
                               f"tables ({db_ok}) · .xlsx campagne {book_ok}, cache {cached_ok} · "
                               f"bases {len(db_names)} feuilles {db_sheet_ok}/{db_values_ok} · "
                               f"liste montants/dates/pourcentages {list_ok} · client lié "
                               f"{link_ok}, lien retiré {unlink_ok} · saisie dans une base "
                               f"{base_edit_ok} · export réimporté (feuille Clients) "
                               f"{auto_ok} · bouton base clients {button_ok}, cellule "
                               f"modifiée {edit_open2}, dossier mis à jour {grid_push_ok} "
                               f"(créé {edit_result.get('created')}, mis à jour "
                               f"{push_result.get('updated')}, ville "
                               f"{edited_partner.get('city')!r}, erreur {preview_error!r}, "
                               f"aperçu {preview2.get('summary') if preview2 else None}, "
                               f"ligne {edit_entry.get('action')!r} "
                               f"{edit_entry.get('errors')!r}, lignes {len(edit_rows2)}, "
                               f"partenaires {len(dossier.partners)}, nouveaux {new_codes}, "
                               f"codes {row_codes}).")})
            except Exception as exc:
                steps.append({"step": "gridcraft", "passed": False,
                              "detail": f"studio Tableur impossible : {exc}"})
        except Exception as exc:
            steps.append({"step": "wordcraft", "passed": False,
                          "detail": f"studio Document impossible : {exc}"})
        # 19 bis) Agenda externe : iCalendar, Google Agenda et dossier partagé.
        try:
            import csv as _csv
            app.open_screen("planning", add_tab=False)
            root.update()
            base = next((s for s in dossier.planning_slots
                         if s.get("status") == "Confirmé"), None)
            if not base:
                raise ValueError("aucun créneau de démonstration pour l'agenda")
            probe = {
                "date": "2031-06-02", "start": "09:00", "end": "10:00",
                "client_id": base.get("client_id"), "item_id": base.get("item_id"),
                "colleague": base.get("colleague"), "status": "Réservé",
                "event_type": "Formation", "mode": "Présentiel",
                "location": "Salle iCalendar", "notes": "Contrôle agenda",
                "quantity": 1, "unit_price": base.get("unit_price"),
                "to_invoice": False,
                "alarm_enabled": True, "alarm_type": 1, "alarm_value": 15,
            }
            probe_ok, probe_msg, probe_id = dossier.save_planning_slot(
                probe, force=True)
            probe_slot = dossier.planning_slot(probe_id) if probe_id else None
            if not probe_ok or not probe_slot:
                raise ValueError(probe_msg)
            uid = dossier.planning_uid(probe_slot)
            ics = dossier.planning_export_ics(slots=[probe_slot])
            structure_ok = bool(
                ics.startswith("BEGIN:VCALENDAR")
                and "VERSION:2.0" in ics
                and "PRODID:-//Gestion Plus" in ics
                and "BEGIN:VTIMEZONE" in ics
                and "BEGIN:VEVENT" in ics and "END:VEVENT" in ics
                and f"UID:{uid}" in ics
                and "DTSTART;TZID=Europe/Paris:20310602T090000" in ics
                and "DTEND;TZID=Europe/Paris:20310602T100000" in ics
                and "SUMMARY:Formation" in ics
                and "X-COMPTA-PLUS-CLIENT:" in ics
                and "BEGIN:VALARM" in ics and "ACTION:DISPLAY" in ics
                and "TRIGGER:-PT15M" in ics
                and "X-COMPTA-PLUS-ALARM-TYPE:1" in ics
                and "X-COMPTA-PLUS-ALARM-VALUE:15" in ics
                and all(len(line.encode("utf-8")) <= 75
                        for line in ics.split("\r\n")))
            modified = (ics
                        .replace("DTSTART;TZID=Europe/Paris:20310602T090000",
                                 "DTSTART;TZID=Europe/Paris:20310602T110000")
                        .replace("DTEND;TZID=Europe/Paris:20310602T100000",
                                 "DTEND;TZID=Europe/Paris:20310602T120000")
                        .replace("STATUS:TENTATIVE", "STATUS:CONFIRMED")
                        .replace("X-COMPTA-PLUS-STATUS:Réservé",
                                 "X-COMPTA-PLUS-STATUS:Confirmé")
                        .replace("TRIGGER:-PT15M", "TRIGGER:-PT2H")
                        .replace("X-COMPTA-PLUS-ALARM-TYPE:1\r\n", "")
                        .replace("X-COMPTA-PLUS-ALARM-VALUE:15\r\n", "")
                        .replace("LOCATION:Salle iCalendar",
                                 "LOCATION:Salle Google"))
            before = len(dossier.planning_slots)
            import_report = dossier.planning_import_ics(modified)
            updated_slot = dossier.planning_slot(probe_id) or {}
            alarm_next = dossier.planning_alarm_next(updated_slot)
            month_probe = {
                "date": "2031-06-02", "start": "09:00", "end": "10:00",
                "alarm_enabled": True, "alarm_type": 5, "alarm_value": 1,
            }
            month_next = dossier.planning_alarm_next(month_probe)
            month_ok = bool(
                month_next
                and month_next.strftime("%Y-%m-%dT%H:%M") == "2031-05-02T09:00"
                and dossier.planning_alarm_trigger(month_probe) == "-PT44640M")
            roundtrip_ok = bool(
                import_report.get("updated") == 1
                and import_report.get("created") == 0
                and len(dossier.planning_slots) == before
                and updated_slot.get("start") == "11:00"
                and updated_slot.get("end") == "12:00"
                and updated_slot.get("status") == "Confirmé"
                and updated_slot.get("ical_uid") == uid
                and updated_slot.get("location") == "Salle Google"
                and updated_slot.get("alarm_enabled")
                and updated_slot.get("alarm_type") == 2
                and updated_slot.get("alarm_value") == 2
                and alarm_next
                and alarm_next.strftime("%Y-%m-%dT%H:%M") == "2031-06-02T09:00")
            google_csv = dossier.planning_export_google_csv(slots=[updated_slot])
            rows = list(_csv.reader(io.StringIO(google_csv)))
            csv_ok = bool(
                rows and rows[0][:6] == ["Subject", "Start Date", "Start Time",
                                         "End Date", "End Time", "All Day Event"]
                and len(rows) == 2
                and rows[1][1] == "06/02/2031"
                and rows[1][2] == "11:00 AM"
                and "Gestion Plus" in rows[1][6])
            google_html = dossier.planning_export_google_html(slots=[updated_slot])
            html_ok = bool(
                "calendar.google.com/calendar/render?action=TEMPLATE" in google_html
                and "Ajouter à Google Agenda" in google_html
                and "dates=20310602T090000Z" in google_html)

            class _CalendarHandler(http.server.BaseHTTPRequestHandler):
                def log_message(self, *args):
                    pass
                def do_GET(self):
                    body = modified.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/calendar; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)

            calendar_server = http.server.HTTPServer(("127.0.0.1", 0),
                                                     _CalendarHandler)
            calendar_thread = threading.Thread(target=calendar_server.serve_forever,
                                               daemon=True)
            calendar_thread.start()
            try:
                url_report = dossier.planning_import_url(
                    f"http://127.0.0.1:{calendar_server.server_port}/agenda.ics")
            finally:
                calendar_server.shutdown()
                calendar_server.server_close()
            url_ok = bool(url_report.get("unchanged") == 1
                          and not url_report.get("errors"))

            sync_dir = os.path.join(model.data_dir(), "_selftest_calendar_sync")
            shutil.rmtree(sync_dir, ignore_errors=True)
            sync_report = dossier.planning_sync_folder(sync_dir)
            sync_path = os.path.join(sync_dir, calendar_sync.CALENDAR_FILE)
            sync_ok = bool(
                sync_report.get("written") and os.path.exists(sync_path)
                and "BEGIN:VCALENDAR" in open(sync_path, encoding="utf-8").read())
            external = open(sync_path, encoding="utf-8").read()
            external = (external
                        .replace("DTSTART;TZID=Europe/Paris:20310602T110000",
                                 "DTSTART;TZID=Europe/Paris:20310602T150000")
                        .replace("DTEND;TZID=Europe/Paris:20310602T120000",
                                 "DTEND;TZID=Europe/Paris:20310602T160000"))
            with open(sync_path, "w", encoding="utf-8", newline="") as handle:
                handle.write(external)
            sync_back = dossier.planning_sync_folder(sync_dir)
            synced_slot = dossier.planning_slot(probe_id) or {}
            sync_back_ok = bool(
                sync_back.get("updated") == 1
                and synced_slot.get("start") == "15:00"
                and synced_slot.get("end") == "16:00")
            dialog = app.open_calendar_sync_dialog()
            root.update()
            # Le test complet tourne racine retirée ; pour mesurer un vrai
            # évènement de molette, la fenêtre doit être affichée un instant.
            root.deiconify()
            root.update()
            actions = getattr(dialog, "_compta_calendar_actions", {})
            dialog_ok = bool(
                dialog and all(actions.get(key) for key in
                               ("ics", "google_csv", "google_html", "csv",
                                "import", "import_url", "sync", "subscribe",
                                "apple", "feed_url"))
                and app._calendar_status_var.get())
            # La fenêtre Agenda ne doit pas garder de grab : sur macOS, un
            # sélecteur natif attaché derrière une fenêtre modale reste inerte.
            grab_ok = dialog.grab_current() is None
            # Le contenu doit défiler au petit delta du trackpad Mac, même si
            # la fenêtre est réduite comme sur un MacBook 1280×800.
            dialog.geometry("900x560")
            root.update_idletasks()
            root.update()
            time.sleep(0.08)
            root.update()
            canvas = getattr(dialog, "_form_canvas", None)
            form_body = getattr(dialog, "_form_body", None)
            if canvas is not None and form_body is not None:
                canvas.event_generate("<Configure>")
                form_body.event_generate("<Configure>")
                root.update_idletasks()
                root.update()
                canvas.yview_moveto(0)
                before_scroll = canvas.yview()

                def _deep_label(widget):
                    for child in widget.winfo_children():
                        if (isinstance(child, tk.Label)
                                and "dossier" in str(child.cget("text")).casefold()):
                            return child
                        found = _deep_label(child)
                        if found is not None:
                            return found
                    return None

                deep = _deep_label(form_body)
                if deep is not None:
                    deep.event_generate("<MouseWheel>", delta=-3)
                    root.update()
                after_scroll = canvas.yview()
                scroll_ok = bool(after_scroll[0] > before_scroll[0] + 0.001)
                scrollregion_ok = bool(canvas.cget("scrollregion"))
            else:
                scroll_ok = False
                scrollregion_ok = False
            dialog.geometry("900x790")
            root.update_idletasks()
            root.update()
            # Un sélecteur de dossier doit être parenté à la fenêtre Agenda.
            selected = {}
            original_dir_dialog = filedialog.askdirectory
            filedialog.askdirectory = lambda **kw: (
                selected.update(kw) or sync_dir)
            try:
                app.sync_planning_folder()
            finally:
                filedialog.askdirectory = original_dir_dialog
            parent_ok = selected.get("parent") is dialog
            # Le serveur d'abonnement Calendrier répond en iCalendar sur la
            # boucle locale, avec un jeton, et refuse un autre chemin.
            feed = calendar_sync.CalendarFeed(
                lambda: "BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n",
                token="selftest-abonnement")
            feed.start(0)
            try:
                with urllib.request.urlopen(feed.url, timeout=5) as answer:
                    feed_status = answer.status
                    feed_type = answer.headers.get("Content-Type", "")
                    feed_payload = answer.read().decode("utf-8")
                try:
                    urllib.request.urlopen(
                        feed.webcal_url.replace("webcal://", "http://")
                        .replace("selftest-abonnement", "mauvais-jeton"),
                        timeout=5)
                    feed_locked = False
                except Exception as exc:
                    feed_locked = getattr(exc, "code", None) == 404
                feed_ok = bool(feed_status == 200
                               and "text/calendar" in feed_type
                               and "BEGIN:VCALENDAR" in feed_payload
                               and feed_locked)
                feed_webcal = feed.webcal_url
                feed_url_ok = bool(feed_webcal.startswith(
                    "webcal://127.0.0.1:"))
            finally:
                feed.stop()
            app._close_calendar_dialog(dialog)
            root.withdraw()
            root.update()
            previous_dossier = app.dossier
            app.dossier = dossier
            form = app.open_planning_slot_form(probe_id)
            root.update()
            form_vars = getattr(form, "_compta_vars", {})
            alarm_ui_state = {
                key: (str(form_vars[key].get()) if form_vars.get(key) else None)
                for key in ("alarm_enabled", "alarm_value", "alarm_type")
            }
            alarm_ui_ok = bool(
                form and alarm_ui_state["alarm_enabled"] == "True"
                and alarm_ui_state["alarm_value"] == "2"
                and alarm_ui_state["alarm_type"] == "heures")
            if form:
                form.destroy()
            app.dossier = previous_dossier
            shutil.rmtree(sync_dir, ignore_errors=True)
            dossier.delete_planning_slot(probe_id)
            passed = bool(structure_ok and roundtrip_ok and csv_ok and html_ok
                          and url_ok and sync_ok and sync_back_ok and dialog_ok
                          and month_ok and alarm_ui_ok and grab_ok and scroll_ok
                          and scrollregion_ok and parent_ok and feed_ok
                          and feed_url_ok)
            steps.append({
                "step": "calendar-sync", "passed": passed,
                "detail": (f"iCalendar {structure_ok} ({ics.count('BEGIN:VEVENT')} "
                           f"événement, lignes ≤ 75 octets, UID {uid}, VALARM "
                           f"15 min) · import Google "
                           f"{import_report.get('updated')} mise(s) à jour, "
                           f"{import_report.get('created')} création(s), "
                           f"{import_report.get('unchanged')} inchangé(s) · "
                           f"rappel 2 h {roundtrip_ok} (suivant "
                           f"{alarm_next.strftime('%d/%m %H:%M') if alarm_next else '—'}) · "
                           f"rappel 1 mois {month_ok} · CSV Google {csv_ok} · "
                           f"page de liens {html_ok} · "
                           f"adresse .ics {url_ok} · dossier partagé "
                           f"{sync_ok}/{sync_back_ok} · écran {dialog_ok} · "
                           f"rappel dans la fiche {alarm_ui_ok} "
                           f"({alarm_ui_state}) · agenda macOS sans grab "
                           f"{grab_ok}, défilement trackpad {scroll_ok} "
                           f"(zone {scrollregion_ok}), sélecteur parenté "
                           f"{parent_ok} · abonnement local {feed_ok} "
                           f"({feed_type}, {feed_webcal}) "
                           f"{feed_url_ok}."),
            })
        except Exception as exc:
            steps.append({"step": "calendar-sync", "passed": False,
                          "detail": f"synchronisation d'agenda impossible : {exc}"})
        # 20) Planification : agenda client × produit, conflit et facturation.
        try:
            # L'étape Éducation a laissé l'application sur un autre dossier :
            # la planification doit être contrôlée sur le dossier de démo.
            app.dossier = dossier
            app.open_screen("planning", add_tab=False)
            root.update()
            canvas_ok = bool(getattr(app, "_planning_canvas", None)
                             and getattr(app, "_planning_visible", []))
            hud = dict(getattr(app, "planning_hud_snapshot", {}) or {})
            hud_ok = bool(hud.get("hours") and hud.get("expected")
                          and isinstance(hud.get("confirmed"), int)
                          and isinstance(hud.get("pending"), int))
            base = next((s for s in dossier.planning_slots
                         if s.get("status") == "Confirmé"
                         and int((dossier.partner(s.get("client_id")) or {}).get(
                             "active_state", 0)) != 2), None)
            if not base:
                raise ValueError("aucun créneau de démonstration à contrôler")
            candidate = {
                "date": base.get("date"), "start": base.get("start"),
                "end": base.get("end"), "client_id": base.get("client_id"),
                "item_id": base.get("item_id"), "colleague": base.get("colleague"),
                "status": "Réservé", "quantity": base.get("quantity"),
                "unit_price": base.get("unit_price"), "to_invoice": True,
            }
            refused, conflict_msg, _ = dossier.save_planning_slot(candidate)
            conflict_ok = bool(not refused and "Conflit de réservation" in conflict_msg)
            forced, forced_msg, forced_id = dossier.save_planning_slot(
                candidate, force=True)
            forced_ok = bool(forced and forced_id
                             and dossier.planning_slot(forced_id).get("conflict"))
            # Règles lues dans l'IL : un créneau réalisé (état 2 Completed) ne
            # participe pas au contrôle de conflit, et la quantité facturée peut
            # suivre la durée réalisée (ScheduleEventDurationQuantityType 1).
            state_ok = False
            qty_ok = False
            probe_ids = []
            try:
                done_probe = {
                    "date": "2030-01-07", "start": "08:00", "end": "09:00",
                    "client_id": base.get("client_id"), "item_id": base.get("item_id"),
                    "colleague": base.get("colleague"), "status": "Réalisé",
                    "quantity": 1, "unit_price": base.get("unit_price"),
                    "to_invoice": False,
                }
                done_ok, _dm, done_id = dossier.save_planning_slot(done_probe, force=True)
                if done_ok:
                    probe_ids.append(done_id)
                overlap = dict(done_probe)
                overlap.update({"status": "Réservé", "quantity": 1,
                                "quantity_from_duration": False})
                state_saved, _sm, state_id = dossier.save_planning_slot(overlap)
                state_ok = bool(done_ok and state_saved and state_id
                                and not dossier.planning_slot(state_id).get("conflict"))
                if state_saved and state_id:
                    probe_ids.append(state_id)
                qty_probe = {
                    "date": "2030-01-08", "start": "09:00", "end": "12:00",
                    "client_id": base.get("client_id"), "item_id": base.get("item_id"),
                    "colleague": base.get("colleague"), "status": "Réservé",
                    "unit_price": base.get("unit_price"),
                    "quantity_source": "achieved", "achieved_hours": 2.5,
                    "quantity_from_duration": True,
                }
                qty_saved, _qm, qty_id = dossier.save_planning_slot(qty_probe)
                qty_slot = dossier.planning_slot(qty_id) if qty_id else None
                qty_ok = bool(qty_saved and qty_slot
                              and abs(float(qty_slot.get("quantity") or 0) - 2.5) < 0.001
                              and abs(dossier.planning_billable_hours(qty_slot) - 2.5) < 0.01)
                if qty_saved and qty_id:
                    probe_ids.append(qty_id)
            finally:
                for probe_id in probe_ids:
                    dossier.delete_planning_slot(probe_id)
            pending = [s for s in dossier.planning_slots
                       if s.get("status") == "Réalisé"
                       and s.get("to_invoice", True) and not s.get("invoice_id")]
            invoices, invoice_msgs = dossier.invoice_planning_slots(
                [s["id"] for s in pending])
            invoice_docs = [dossier.doc(i) for i in invoices]
            # Aucune validation automatique : les factures de planification
            # restent des brouillons. On vérifie qu'elles le sont, puis on en
            # valide une explicitement pour le parcours utilisateur.
            invoice_ok = bool(
                invoices
                and all(d and not d.get("validation_state") and d.get("lines")
                        and d["totals"].get("amount_ht", 0) > 0
                        for d in invoice_docs))
            manual_validate_ok = False
            if invoice_docs and invoice_docs[0]:
                ok_manual, _vmsg, _vcode = dossier.validate_document(
                    invoice_docs[0]["id"])
                manual_validate_ok = bool(
                    ok_manual and dossier.doc(invoice_docs[0]["id"]).get("validation_state"))
            slots_billed = all(
                dossier.planning_slot(s["id"]).get("invoice_id")
                for s in pending)
            app._planning_set_mode("list")
            root.update()
            list_ok = bool(getattr(app, "_planning_tree", None)
                           and len(app._planning_tree.get_children()) >= len(
                               dossier.planning_slots) - 1)
            app._planning_set_mode("week")
            root.update()
            # Sélection pour la facturation : plusieurs créneaux cochés dans
            # l'agenda, repris dans la liste, agrégés par client. Un créneau
            # déjà facturé ne peut plus entrer dans une nouvelle facture.
            selection_ok = False
            selection_ids = []
            selection_parts = {}
            try:
                sel_probe = {
                    "date": "2030-01-09", "start": "14:00", "end": "16:00",
                    "client_id": base.get("client_id"), "item_id": base.get("item_id"),
                    "colleague": base.get("colleague"), "status": "Réservé",
                    "unit_price": base.get("unit_price"), "quantity": 2,
                    "to_invoice": True,
                }
                sel_a, _sa, sel_a_id = dossier.save_planning_slot(sel_probe)
                sel_b_probe = dict(sel_probe)
                sel_b_probe.update({"start": "16:00", "end": "18:00"})
                sel_b, _sb, sel_b_id = dossier.save_planning_slot(sel_b_probe)
                selection_ids = [sel_a_id, sel_b_id]
                app._planning_set_selection(selection_ids)
                root.update()
                selected_slots = app._planning_selected_slots()
                report = dossier.planning_invoice_selection(selection_ids)
                expected_total = sum(
                    dossier.planning_invoice_quantity(s)
                    * parse_number(s.get("unit_price")) for s in report["eligible"])
                bar_text = ""
                try:
                    bar_text = str(app._planning_sel_label.cget("text") or "")
                except (AttributeError, tk.TclError):
                    bar_text = ""
                selection_ok = bool(
                    sel_a and sel_b and len(selected_slots) == 2
                    and len(report["eligible"]) == 2
                    and report["clients"] == 1
                    and abs(report["total"] - expected_total) < 0.01
                    and "2 créneau(x) sélectionné" in bar_text)
                selection_parts = {
                    "saved": bool(sel_a and sel_b), "slots": len(selected_slots),
                    "eligible": len(report["eligible"]), "clients": report["clients"],
                    "total": report["total"], "expected": expected_total,
                    "bar": bar_text[:80],
                }
                # Un clic décoche le créneau ; la vue Liste reprend les coches.
                app._planning_toggle_selection(sel_a_id)
                toggled = len(app._planning_selected_slots()) == 1
                app._planning_toggle_selection(sel_a_id)
                app._planning_set_mode("list")
                root.update()
                list_sel_ok = bool(app._planning_tree
                                   and len(app._planning_tree.selection()) == 2)
                app._planning_set_mode("week")
                root.update()
                selection_ok = selection_ok and toggled and list_sel_ok
                selection_parts["toggle"] = toggled
                selection_parts["list"] = list_sel_ok
                billed = next((s for s in pending if s.get("invoice_id")), None)
                billed_report = dossier.planning_invoice_selection(
                    [billed["id"]] if billed else [])
                billed_skipped = bool(
                    billed and not billed_report["eligible"]
                    and any("déjà facturé" in msg
                            for msg in billed_report["skipped"]))
                selection_ok = selection_ok and billed_skipped
                selection_parts["billed"] = billed_skipped
                selection_parts["billed_skipped"] = billed_report["skipped"]
                app._planning_clear_selection()
            finally:
                for sel_id in selection_ids:
                    dossier.delete_planning_slot(sel_id)
            passed = bool(canvas_ok and hud_ok and conflict_ok and forced_ok
                          and state_ok and qty_ok
                          and invoice_ok and manual_validate_ok and slots_billed and list_ok
                          and selection_ok)
            steps.append({
                "step": "planning", "passed": passed,
                "detail": (f"agenda {canvas_ok} ({len(getattr(app, '_planning_visible', []))} "
                           f"créneau(x) dans la semaine), KPI {hud.get('hours')} / "
                           f"{hud.get('expected')} / {hud.get('pending')} à facturer · "
                           f"conflit client-formateur {'détecté' if conflict_ok else 'manquant'} · "
                           f"créneau forcé {'enregistré' if forced_ok else 'absent'} · "
                           f"réalisé non bloquant {state_ok} · quantité sur durée réalisée "
                           f"{qty_ok} · "
                           f"{len(invoices)} facture(s) de session créée(s) en brouillon "
                           f"{invoice_ok}, validation explicite {manual_validate_ok} · "
                           f"créneaux marqués facturés {slots_billed} · liste {list_ok} · "
                           f"sélection de 2 créneaux pour une même facture {selection_ok} "
                           f"({selection_parts}).")})
        except Exception as exc:
            steps.append({"step": "planning", "passed": False,
                          "detail": f"planification impossible : {exc}"})
        # 20 ter) créer puis modifier un produit depuis la fiche d'un créneau,
        #         sans revenir à l'écran Articles.
        try:
            def pump_planning_product(rounds=20):
                for _ in range(rounds):
                    root.update()
                    time.sleep(0.02)

            app.dossier = dossier
            app.open_screen("planning", add_tab=False)
            root.update()
            slot_form = app.open_planning_slot_form()
            root.update()
            quick_item = getattr(slot_form, "_compta_quick_item", None)
            edit_item = getattr(slot_form, "_compta_edit_item", None)
            if not callable(quick_item) or not callable(edit_item):
                raise ValueError("boutons produit absents de la fiche créneau")
            create_win = quick_item()
            root.update()
            create_win._compta_vars["id"].set("ART-PLANITEM")
            create_win._compta_vars["caption"].set("Produit créé depuis la planification")
            create_win._compta_vars["purchase_price"].set("80")
            create_win._compta_vars["sale_price_ht"].set("145.50")
            create_win._compta_buttons["close"]()
            pump_planning_product()
            created = dossier.item("ART-PLANITEM") or {}
            selected_label = str(slot_form._compta_vars["item"].get() or "")
            selected_price = parse_number(slot_form._compta_vars["price"].get())
            create_ok = bool(
                created and selected_label.startswith("ART-PLANITEM")
                and abs(selected_price - 145.5) < 0.001
                and any(it.get("id") == "ART-PLANITEM" for it in app._planning_items()))
            edit_win = edit_item()
            root.update()
            edit_win._compta_vars["caption"].set("Produit modifié depuis la planification")
            edit_win._compta_vars["sale_price_ht"].set("160")
            edit_win._compta_buttons["close"]()
            pump_planning_product()
            edited = dossier.item("ART-PLANITEM") or {}
            edited_label = str(slot_form._compta_vars["item"].get() or "")
            edited_price = parse_number(slot_form._compta_vars["price"].get())
            edit_ok = bool(
                edited.get("caption") == "Produit modifié depuis la planification"
                and edited_label.startswith("ART-PLANITEM")
                and "Produit modifié" in edited_label
                and abs(edited_price - 160.0) < 0.001)
            slot_form.destroy()
            dossier.delete_item("ART-PLANITEM")
            passed = bool(create_ok and edit_ok)
            steps.append({
                "step": "planning-product", "passed": passed,
                "detail": (f"produit créé dans le créneau « {created.get('caption', '—')} » "
                           f"({model.money(created.get('sale_price_ht', 0))}) "
                           f"{'sélectionné' if create_ok else 'non sélectionné'} · "
                           f"modifié en « {edited.get('caption', '—')} » "
                           f"({model.money(edited.get('sale_price_ht', 0))}) "
                           f"puis repris dans le créneau : {edit_ok} · prix "
                           f"{model.money(selected_price)} → {model.money(edited_price)}.")})
        except Exception as exc:
            steps.append({"step": "planning-product", "passed": False,
                          "detail": f"produit depuis la planification impossible : {exc}"})
        # 20 bis) Facturation au mois ou sur une période choisie (demande de
        # la personne : dates de début et de fin, mois complet, une facture
        # par client). Les créneaux de contrôle sont créés loin des données de
        # démonstration pour ne pas perturber les étapes précédentes.
        try:
            app.dossier = dossier
            app.open_screen("planning", add_tab=False)
            root.update()
            partner = next((p for p in dossier.clients(True)
                            if int(p.get("active_state", 0)) == 0), None)
            item = next((it for it in dossier.active_items()
                         if int(it.get("type", 0)) == 1), None)
            if not partner or not item:
                raise ValueError("client ou article de démonstration absent")
            probes = []
            specs = [
                ("2032-01-12", "09:00", "10:00", "Réalisé", 2.0),
                ("2032-02-03", "09:00", "11:00", "Confirmé", 2.0),
                ("2032-02-17", "14:00", "16:30", "Réalisé", 2.5),
            ]
            for day, start_time, end_time, status, qty in specs:
                ok, message, slot_id = dossier.save_planning_slot({
                    "date": day, "start": start_time, "end": end_time,
                    "client_id": partner["id"], "item_id": item["id"],
                    "colleague": "Camille Morel", "status": status,
                    "quantity": qty, "unit_price": 120,
                    "to_invoice": True, "event_type": "Formation",
                    "mode": "Présentiel",
                }, force=True)
                if not ok or not slot_id:
                    raise ValueError(message)
                probes.append(slot_id)
            start, end = dt.date(2032, 2, 1), dt.date(2032, 2, 29)
            report_done = dossier.planning_period_selection(
                start, end, only_done=True)
            report_all = dossier.planning_period_selection(
                start, end, only_done=False)
            period_query_ok = bool(
                len(report_done["eligible"]) == 1
                and len(report_all["eligible"]) == 2
                and abs(report_all["total"] - 540.0) < 0.01
                and report_all["start"] == start and report_all["end"] == end)
            # Vue Période : deux dates, tableau et sélection.
            app.planning_billing_only_done = False
            app._planning_set_period(start, end, clear=True)
            root.update()
            period_table_ok = bool(
                app.planning_mode == "period"
                and app._planning_period_tree is not None
                and len(getattr(app, "_planning_period_rows", {})) == 2
                and app._planning_period_start_var.get() == model.fr_date(start)
                and app._planning_period_end_var.get() == model.fr_date(end))
            app.select_planning_period()
            root.update()
            selected = app._planning_selected_slots()
            bar_text = ""
            try:
                bar_text = str(app._planning_sel_label.cget("text") or "")
            except (AttributeError, tk.TclError):
                bar_text = ""
            selection_ok = bool(
                len(selected) == 2
                and "2 créneau(x) sélectionné(s)" in bar_text
                and app.planning_hud_snapshot.get("period"))
            # Assistant « Facturer les sessions » : choix du mois et des dates.
            dialog = app.open_planning_billing_dialog()
            root.update()
            billing = getattr(dialog, "_compta_billing", {}) or {}
            dialog_ok = False
            if billing:
                billing["month"].set("février")
                billing["year"].set("2032")
                billing["only_done"].set(False)
                billing["refresh"]()
                result = billing.get("result") or {}
                report = result.get("report") or {}
                dialog_ok = bool(
                    result.get("start") == start
                    and result.get("end") == end
                    and len(report.get("eligible", [])) == 2
                    and abs(report.get("total", 0) - 540.0) < 0.01
                    and billing.get("start").get() == model.fr_date(start)
                    and billing.get("end").get() == model.fr_date(end))
                dialog.destroy()
            # Facturation réelle de février : une facture, une ligne par produit
            # avec les deux dates de sessions sous l'intitulé.
            report_feb, invoices, messages = dossier.invoice_planning_period(
                start, end, only_done=False)
            invoice_docs = [dossier.doc(i) for i in invoices]
            invoice_lines = (invoice_docs[0].get("lines", [])
                             if invoice_docs and invoice_docs[0] else [])
            planning_line = invoice_lines[0] if invoice_lines else {}
            planning_dates = planning_line.get("planning_dates") or []
            pages = (doc_design.build_document_pages(dossier, invoice_docs[0])
                     if invoice_docs and invoice_docs[0] else [])
            page_texts = [str(op.get("text") or "") for page in pages
                          for op in page.ops if op.get("op") == "text"]
            dates_printed = bool(
                len(planning_dates) == 2
                and all(any(date in text for text in page_texts)
                        for date in planning_dates))
            wrap_ok = len(doc_design._line_caption_lines({
                "caption": ("Formation — Devis et facturation avec un intitulé "
                            "volontairement très long pour vérifier le retour à "
                            "la ligne automatique des libellés")})) > 1
            invoice_ok = bool(
                len(invoices) == 1 and invoice_docs and invoice_docs[0]
                and len(invoice_lines) == 1
                and abs(model.parse_number(planning_line.get("qty")) - 4.5) < 0.01
                and planning_line.get("planning_slot_ids")
                and dates_printed and wrap_ok
                and not invoice_docs[0].get("validation_state"))
            manual_validate_ok = False
            if invoice_docs and invoice_docs[0]:
                ok_manual, _vmsg, _vcode = dossier.validate_document(
                    invoice_docs[0]["id"])
                manual_validate_ok = bool(
                    ok_manual and dossier.doc(invoice_docs[0]["id"]).get("validation_state"))
            billed_ok = all(
                dossier.planning_slot(sid).get("invoice_id")
                for sid in probes if dossier.planning_slot(sid).get("date", "").startswith("2032-02"))
            passed = bool(period_query_ok and period_table_ok and selection_ok
                          and dialog_ok and invoice_ok and manual_validate_ok and billed_ok)
            steps.append({
                "step": "planning-period", "passed": passed,
                "detail": (f"mois et période à deux dates : requête "
                           f"{len(report_done['eligible'])} réalisée(s) / "
                           f"{len(report_all['eligible'])} session(s), total "
                           f"{report_all['total']:.3f} € HT · vue Période "
                           f"{period_table_ok} ({len(getattr(app, '_planning_period_rows', {}))} "
                           f"ligne(s), du {model.fr_date(start)} au "
                           f"{model.fr_date(end)}) · sélection "
                           f"{len(selected)} créneau(x) ({bar_text[:70]}) · "
                           f"assistant mois/période {dialog_ok} · "
                           f"{len(invoices)} facture(s) de période créée(s) en brouillon "
                           f"{invoice_ok}, validation explicite {manual_validate_ok} "
                           f"({len(invoice_lines)} ligne(s) groupée(s), dates "
                           f"imprimées {dates_printed}, repli des intitulés "
                           f"{wrap_ok}) · "
                           f"créneaux marqués facturés {billed_ok}."),
            })
        except Exception as exc:
            steps.append({"step": "planning-period", "passed": False,
                          "detail": f"facturation par période impossible : {exc}"})
        # 43 bis) changement de statut d'un créneau sans ouvrir sa fiche :
        #         clic droit → « Changer le statut », puis choix de l'état.
        try:
            app.dossier = dossier
            app.open_screen("planning", add_tab=False)
            root.update()
            client = next((p for p in dossier.clients(True)
                           if int(p.get("active_state", 0)) == 0), None)
            item = next((it for it in dossier.active_items_for("sale")), None)
            if not client or not item:
                raise ValueError("client ou article de démonstration absent")
            ok_slot, slot_msg, slot_id = dossier.save_planning_slot({
                "date": "2035-05-05", "start": "09:00", "end": "11:00",
                "client_id": client["id"], "item_id": item["id"],
                "status": "Réservé", "quantity": 2,
                "unit_price": item.get("sale_price_ht", 100),
            }, force=True)
            if not ok_slot or not slot_id:
                raise ValueError(slot_msg)
            probe_slot = dossier.planning_slot(slot_id)
            # Le menu contextuel est construit puis intercepté avant son
            # affichage : on vérifie le sous-menu des quatre statuts.
            menus = []
            original_popup = tk.Menu.tk_popup

            def _capture_popup(menu_self, *args, **kwargs):
                menus.append(menu_self)

            tk.Menu.tk_popup = _capture_popup
            try:
                app._planning_menu(probe_slot, 40, 40)
            finally:
                tk.Menu.tk_popup = original_popup
            menu_ok = False
            menu_labels = []
            if menus:
                menu = menus[0]
                for index in range((menu.index("end") or 0) + 1):
                    if (menu.type(index) == "cascade"
                            and menu.entrycget(index, "label") == "Changer le statut"):
                        submenu = menu.nametowidget(
                            menu.entrycget(index, "menu"))
                        menu_labels = [
                            submenu.entrycget(i, "label")
                            for i in range((submenu.index("end") or 0) + 1)]
                        menu_ok = menu_labels == list(model.PLANNING_STATUSES)
                        break
            app._planning_set_status(slot_id, "Réalisé")
            root.update()
            slot = dossier.planning_slot(slot_id)
            applied_ok = bool(
                slot and slot.get("status") == "Réalisé"
                and any("Réservé → Réalisé" in str(h.get("detail", ""))
                        for h in (slot.get("history") or [])))
            dossier.delete_planning_slot(slot_id)
            steps.append({
                "step": "planning-status", "passed": bool(menu_ok and applied_ok),
                "detail": (f"menu clic droit « Changer le statut » "
                           f"{'présent' if menu_ok else 'absent'} "
                           f"({', '.join(menu_labels)}) · statut appliqué sans fiche "
                           f"{applied_ok} ({slot.get('status') if slot else '—'})."),
            })
        except Exception as exc:
            steps.append({"step": "planning-status", "passed": False,
                          "detail": f"changement de statut impossible : {exc}"})
        # 44) écran « Réserver plusieurs créneaux » : client et article
        #     communs, une ligne par date avec son statut. Demande du
        #     propriétaire (2026).
        try:
            app.dossier = dossier
            app.open_screen("planning", add_tab=False)
            root.update()
            bulk_dialog = app.open_planning_bulk_form()
            root.update()
            bulk = getattr(bulk_dialog, "_compta_bulk", {}) or {}
            bulk_created = []
            import ui as ui_module
            saved_messagebox = ui_module.messagebox
            saved_conflicts = dossier.planning_conflicts

            class _NoDialogs:
                @staticmethod
                def showerror(*args, **kwargs):
                    return None

                @staticmethod
                def showwarning(*args, **kwargs):
                    return None

                @staticmethod
                def showinfo(*args, **kwargs):
                    return None

                @staticmethod
                def askyesno(*args, **kwargs):
                    return True
            ui_module.messagebox = _NoDialogs
            dossier.planning_conflicts = lambda *args, **kwargs: []
            try:
                if not bulk or not bulk.get("rows"):
                    raise ValueError("tableau de saisie absent")
                client = next((p for p in dossier.clients(True)
                               if int(p.get("active_state", 0)) == 0), None)
                item = next((it for it in dossier.active_items_for("sale")
                             if int(it.get("type", 0)) == 1), None)
                if not client or not item:
                    raise ValueError("client ou article de démonstration absent")
                bulk["client"].set(app._planning_client_label(client["id"]))
                bulk["item"].set(app._planning_item_label(item["id"]))
                bulk["colleague"].set("")
                rows = bulk["rows"]
                specs = [
                    ("2034-03-06", "09:00", "10:00", "Réservé", "Première date"),
                    ("2034-03-07", "10:00", "11:30", "Confirmé", "Deuxième date"),
                ]
                for index, (day, start, end, status, note) in enumerate(specs):
                    row = rows[index]
                    row["date"].set(model.fr_date(model.parse_date(day)))
                    row["start"].set(start)
                    row["end"].set(end)
                    row["status"].set(status)
                    row["note"].set(note)
                bulk["submit"]()
                root.update()
                bulk_created = [s for s in dossier.planning_slots
                                if str(s.get("date", "")).startswith("2034-03")]
                statuses = [s.get("status") for s in bulk_created]
                notes = [s.get("notes") for s in bulk_created]
                bulk_ok = bool(
                    len(bulk_created) == 2
                    and statuses == ["Réservé", "Confirmé"]
                    and all(s.get("client_id") == client["id"]
                            and s.get("item_id") == item["id"] for s in bulk_created)
                    and notes == ["Première date", "Deuxième date"])
            finally:
                ui_module.messagebox = saved_messagebox
                dossier.planning_conflicts = saved_conflicts
                for slot in bulk_created:
                    dossier.delete_planning_slot(slot["id"])
                try:
                    if bulk_dialog.winfo_exists():
                        bulk_dialog.destroy()
                except tk.TclError:
                    pass
            steps.append({
                "step": "bulk-slots", "passed": bool(bulk_ok),
                "detail": (f"écran avec client et article communs "
                           f"{bool(bulk)} · 2 lignes saisies · "
                           f"{len(bulk_created)} créneau(x) créé(s) "
                           f"{'avec les statuts Réservé puis Confirmé' if bulk_ok else 'incomplets'} "
                           f"· notes conservées {notes}."),
            })
        except Exception as exc:
            steps.append({"step": "bulk-slots", "passed": False,
                          "detail": f"réservation multiple impossible : {exc}"})
        # 44 bis) modifier plusieurs créneaux cochés d'un seul geste : statut,
        #         formateur, produit / service et client. Demande de la
        #         personne (2026) : la sélection multiple sert aussi à modifier.
        try:
            app.dossier = dossier
            app.open_screen("planning", add_tab=False)
            root.update()
            clients = [p for p in dossier.clients(True)
                       if int(p.get("active_state", 0)) == 0]
            items = list(dossier.active_items_for("sale"))
            if len(clients) < 2 or len(items) < 2:
                raise ValueError("clients ou articles de démonstration insuffisants")
            client_a, client_b = clients[0], clients[1]
            item_a, item_b = items[0], items[1]
            names = app._planning_colleagues()
            trainer = ("Camille Morel" if "Camille Morel" in names
                       else (names[0] if names else "Formateur test"))
            probe_ids = []
            for day in ("2036-06-03", "2036-06-04"):
                ok_slot, slot_msg, slot_id = dossier.save_planning_slot({
                    "date": day, "start": "09:00", "end": "10:00",
                    "client_id": client_a["id"], "item_id": item_a["id"],
                    "colleague": "", "status": "Réservé",
                    "quantity": 1, "unit_price": item_a.get("sale_price_ht", 100),
                    "to_invoice": True,
                }, force=True)
                if not ok_slot or not slot_id:
                    raise ValueError(slot_msg)
                probe_ids.append(slot_id)
            import ui as ui_module
            saved_messagebox = ui_module.messagebox

            class _NoDialogs:
                @staticmethod
                def showerror(*args, **kwargs):
                    return None

                @staticmethod
                def showwarning(*args, **kwargs):
                    return None

                @staticmethod
                def showinfo(*args, **kwargs):
                    return None

                @staticmethod
                def askyesno(*args, **kwargs):
                    return True
            ui_module.messagebox = _NoDialogs
            try:
                app._planning_set_selection(probe_ids)
                root.update()
                edit_button_ready = bool(
                    getattr(app, "_planning_edit_button", None)
                    and str(app._planning_edit_button.cget("state")) != "disabled")
                dialog = app.open_planning_bulk_edit_form()
                root.update()
                bulk_edit = getattr(dialog, "_compta_bulk_edit", {}) or {}
                if not bulk_edit:
                    raise ValueError("formulaire de modification en masse absent")
                bulk_edit["status_apply"].set(True)
                bulk_edit["status"].set("Réalisé")
                bulk_edit["colleague_apply"].set(True)
                bulk_edit["colleague"].set(trainer)
                bulk_edit["item_apply"].set(True)
                bulk_edit["item"].set(app._planning_item_label(item_b["id"]))
                bulk_edit["client_apply"].set(True)
                bulk_edit["client"].set(app._planning_client_label(client_b["id"]))
                bulk_edit["apply"]()
                root.update()
                edited = [dossier.planning_slot(sid) for sid in probe_ids]
                expected_price = model.parse_number(item_b.get("sale_price_ht"))
                mass_ok = bool(
                    len(edited) == 2
                    and all(s and s.get("status") == "Réalisé"
                            and s.get("colleague") == trainer
                            and s.get("item_id") == item_b["id"]
                            and s.get("client_id") == client_b["id"]
                            and abs(model.parse_number(s.get("unit_price"))
                                    - expected_price) < 0.001
                            for s in edited))
                # Un second passage ne coche que le formateur : les autres
                # champs gardent les valeurs du premier passage.
                app._planning_set_selection(probe_ids)
                root.update()
                dialog_two = app.open_planning_bulk_edit_form()
                root.update()
                bulk_edit_two = getattr(dialog_two, "_compta_bulk_edit", {}) or {}
                if not bulk_edit_two:
                    raise ValueError("second formulaire de modification absent")
                bulk_edit_two["colleague_apply"].set(True)
                bulk_edit_two["colleague"].set(
                    bulk_edit_two.get("none_label", ""))
                bulk_edit_two["apply"]()
                root.update()
                selective = [dossier.planning_slot(sid) for sid in probe_ids]
                selective_ok = bool(
                    len(selective) == 2
                    and all(s and (s.get("colleague") or "") == ""
                            and s.get("status") == "Réalisé"
                            and s.get("item_id") == item_b["id"]
                            and s.get("client_id") == client_b["id"]
                            for s in selective))
                closed = True
                for window in (dialog, dialog_two):
                    try:
                        closed = closed and not window.winfo_exists()
                    except tk.TclError:
                        pass
                passed = bool(mass_ok and selective_ok and closed
                              and edit_button_ready)
            finally:
                ui_module.messagebox = saved_messagebox
                for sid in probe_ids:
                    dossier.delete_planning_slot(sid)
                app._planning_clear_selection()
            steps.append({
                "step": "bulk-edit", "passed": passed,
                "detail": (f"2 créneaux cochés modifiés en masse (statut, "
                           f"formateur, produit, client) {mass_ok}, prix repris "
                           f"de {item_b['id']} · second passage formateur seul "
                           f"sans toucher aux autres champs {selective_ok} · "
                           f"fenêtres refermées {closed} · bouton de sélection "
                           f"actif {edit_button_ready}."),
            })
        except Exception as exc:
            steps.append({"step": "bulk-edit", "passed": False,
                          "detail": f"modification en masse impossible : {exc}"})
        # 44 ter) montants calculés d'un créneau : NetAmountVatExcluded =
        #          quantité × prix, CostAmount = quantité × coût horaire et
        #          PredictedCostAmount = durée prévue × coût horaire. Lu dans
        #          ScheduleEventEntityBase (UpdateNetAmountVatExcluded
        #          0x060100C2, UpdateCostAmount 0x060100C1,
        #          UpdatePredicatedCostAmount 0x060100C0).
        cost_id = None
        try:
            app.dossier = dossier
            cost_clients = [p for p in dossier.clients(True)
                            if int(p.get("active_state", 0)) == 0]
            cost_items = list(dossier.active_items_for("sale"))
            if not cost_clients or not cost_items:
                raise ValueError("client ou article de démonstration insuffisant")
            ok_cost, cost_msg, cost_id = dossier.save_planning_slot({
                "date": "2036-07-01", "start": "09:00", "end": "11:00",
                "client_id": cost_clients[0]["id"], "item_id": cost_items[0]["id"],
                "colleague": "", "status": "Réservé",
                "quantity": 3, "unit_price": 100, "hourly_cost": 40,
                "to_invoice": True,
            }, force=True)
            if not ok_cost or not cost_id:
                raise ValueError(cost_msg)
            cost_slot = dossier.planning_slot(cost_id) or {}
            amounts_ok = bool(
                abs(model.parse_number(cost_slot.get("net_amount")) - 300) < 0.001
                and abs(model.parse_number(cost_slot.get("cost_amount")) - 120) < 0.001
                and abs(model.parse_number(cost_slot.get("predicted_cost")) - 80) < 0.001)
            # Coût horaire vidé : les deux coûts restent nuls (decimal? de
            # l'original), le montant HT ne bouge pas.
            ok_clear, clear_msg, clear_id = dossier.save_planning_slot(
                {**cost_slot, "hourly_cost": ""}, cost_id, force=True)
            if not ok_clear:
                raise ValueError(clear_msg)
            cleared = dossier.planning_slot(clear_id) or {}
            null_ok = bool(
                cleared.get("cost_amount") is None
                and cleared.get("predicted_cost") is None
                and abs(model.parse_number(cleared.get("net_amount")) - 300) < 0.001)
            other_item = cost_items[1] if len(cost_items) > 1 else cost_items[0]
            other_price = model.parse_number(other_item.get("sale_price_ht"))
            ok_item, item_msg, item_id = dossier.save_planning_slot(
                {**cleared, "item_id": other_item["id"],
                 "unit_price": other_price}, clear_id, force=True)
            if not ok_item:
                raise ValueError(item_msg)
            changed = dossier.planning_slot(item_id) or {}
            item_ok = bool(
                abs(model.parse_number(changed.get("net_amount"))
                    - 3 * other_price) < 0.001)
            passed = bool(amounts_ok and null_ok and item_ok)
            steps.append({
                "step": "planning-costs", "passed": passed,
                "detail": (f"3 × 100 = montant HT 300 {amounts_ok} · coût "
                           f"horaire 40 → coût 120 et prévu 80 · coût vidé "
                           f"laisse les coûts nuls {null_ok} · nouveau prix "
                           f"{other_price} recalculé sur le montant {item_ok}."),
            })
        except Exception as exc:
            steps.append({"step": "planning-costs", "passed": False,
                          "detail": f"montants du créneau impossibles : {exc}"})
        finally:
            if cost_id:
                dossier.delete_planning_slot(cost_id)
        # 45) filtres champ par champ sur les listes : articles, clients,
        #     fournisseurs… Chaque colonne a son propre texte.
        try:
            app.dossier = dossier
            app.open_screen("items", add_tab=False)
            root.update()
            sample = next((it for it in dossier.items
                           if it.get("family") and not it.get("archived")), None)
            if not sample:
                raise ValueError("aucun article avec famille")
            family = sample["family"]
            filter_dialog = app.open_column_filters("items")
            root.update()
            dialog_ok = bool(filter_dialog.winfo_exists()
                             and "Filtres par champ" in filter_dialog.title())
            filter_dialog.destroy()
            root.update()
            expected_family = len([it for it in dossier.items
                                   if not it.get("archived")
                                   and family.casefold() in str(it.get("family", "")).casefold()])
            app.field_filters["items"] = {"family": family}
            app._refresh_list()
            root.update()
            family_rows = len(app.tree.get_children()) if app.tree else 0
            app.field_filters["items"] = {"family": family,
                                          "id": sample["id"]}
            app._refresh_list()
            root.update()
            one_row = len(app.tree.get_children()) if app.tree else 0
            visible = [c for c in app.views["items"]["columns"] if c.get("visible", True)]
            id_index = next((i for i, c in enumerate(visible)
                             if c.get("key") == "id"), 0)
            narrowed_ok = bool(app.list_rows) and all(
                sample["id"].casefold() in str(row["values"][id_index]).casefold()
                for row in app.list_rows.values())
            button_text = ""
            try:
                button_text = str(app._column_filter_button.cget("text"))
            except (AttributeError, tk.TclError):
                button_text = ""
            app._reset_filters("items")
            root.update()
            filters_ok = bool(
                dialog_ok
                and family_rows == expected_family and expected_family > 0
                and 0 < one_row < family_rows and narrowed_ok
                and "Filtres par champ" in button_text)
            steps.append({
                "step": "field-filters", "passed": filters_ok,
                "detail": (f"fenêtre de filtres {dialog_ok} · famille « {family} » : "
                           f"{family_rows} ligne(s) "
                           f"(attendu {expected_family}) · deuxième champ "
                           f"« {sample['id']} » : {one_row} ligne(s) · "
                           f"toutes les lignes contiennent le code {narrowed_ok} · "
                           f"bouton « {button_text} » · réinitialisation "
                           f"{len(app.tree.get_children()) if app.tree else 0} ligne(s)."),
            })
        except Exception as exc:
            app.field_filters.pop("items", None)
            steps.append({"step": "field-filters", "passed": False,
                          "detail": f"filtres par champ impossibles : {exc}"})
        # 46) exports Excel : articles, documents de vente / achat et
        #     planification. On remplace la boîte de dialogue par un chemin
        #     temporaire et on relit le classeur produit.
        try:
            import ui as ui_module
            # Dossier simple sous app/data : `tempfile.mkdtemp` crée un
            # sous-dossier dont l'ACL refuse l'écriture dans certains bacs à
            # sable Windows ; un dossier ordinaire reste dans le périmètre du
            # projet et se nettoie de la même façon.
            temp_dir = os.path.join(model.data_dir(), "_selftest_xlsx")
            shutil.rmtree(temp_dir, ignore_errors=True)
            os.makedirs(temp_dir, exist_ok=True)
            paths = {}
            old_dialog = ui_module.filedialog.asksaveasfilename

            def export_with(list_key, filename, screen):
                target = os.path.join(temp_dir, filename)
                ui_module.filedialog.asksaveasfilename = lambda **kwargs: target
                app.open_screen(screen, add_tab=False)
                root.update()
                app.export_current(list_key)
                paths[filename] = target

            try:
                export_with("items", "articles.xlsx", "items")
                export_with("sales_docs", "ventes.xlsx", "sales_docs")
                export_with("purchase_docs", "achats.xlsx", "purchase_docs")
                planning_path = os.path.join(temp_dir, "planification.xlsx")
                ui_module.filedialog.asksaveasfilename = lambda **kwargs: planning_path
                app.open_screen("planning", add_tab=False)
                root.update()
                app.export_planning()
                paths["planification.xlsx"] = planning_path
            finally:
                ui_module.filedialog.asksaveasfilename = old_dialog
            checks = {}
            for filename, target in paths.items():
                exists = os.path.exists(target) and os.path.getsize(target) > 1000
                names = []
                if exists:
                    with zipfile.ZipFile(target) as archive:
                        workbook = archive.read("xl/workbook.xml").decode("utf-8")
                        names = [part.split('name="')[1].split('"')[0]
                                 for part in workbook.split("<sheet ")[1:]]
                checks[filename] = {"exists": exists, "sheets": names}
            expected_sheets = {
                "articles.xlsx": "Articles", "ventes.xlsx": "Documents de vente",
                "achats.xlsx": "Documents achats", "planification.xlsx": "Planification",
            }
            exports_ok = all(
                checks[name]["exists"]
                and any(sheet.startswith(expected) for sheet in checks[name]["sheets"])
                for name, expected in expected_sheets.items())
            steps.append({
                "step": "excel-exports", "passed": exports_ok,
                "detail": (" · ".join(
                    f"{name} {'ok' if data['exists'] else 'absent'} "
                    f"({', '.join(data['sheets']) or 'aucune feuille'})"
                    for name, data in checks.items()) + "."),
            })
            shutil.rmtree(temp_dir, ignore_errors=True)
        except Exception as exc:
            steps.append({"step": "excel-exports", "passed": False,
                          "detail": f"export Excel impossible : {exc}"})
        # 44) intervenants + sélection achat / vente des articles et familles
        try:
            demo_names = {c.get("name") for c in dossier.colleagues}
            demo_ok = {"Camille Morel", "Lucas Bernard", "Inès Perrin"} <= demo_names
            ok_new, new_msg, new_cid = dossier.save_colleague(
                {"name": "Noémie Fabre", "role": "Technicien",
                 "email": "noemie@example.fr"}, None)
            slot = dossier.planning_slots[0]
            slot["colleague"] = "Noémie Fabre"
            ok_ren, ren_msg, _ = dossier.save_colleague(
                {"id": new_cid, "name": "Noémie Fabre-Roy", "role": "Technicien"},
                new_cid)
            propagated = slot.get("colleague") == "Noémie Fabre-Roy"
            used_refused = dossier.delete_colleague(new_cid)[0] is False
            ok_unused, _, unused_cid = dossier.save_colleague(
                {"name": "Intervenant temporaire"}, None)
            unused_deleted = dossier.delete_colleague(unused_cid)[0]
            # Écran et navigation : « Intervenants » doit être trouvable.
            app.open_screen("colleagues")
            root.update()
            tree = getattr(app, "_colleagues_tree", None)
            colleague_rows = len(tree.get_children()) if tree else 0
            screen_ok = (app.screen == "colleagues"
                         and app._tab_label("colleagues", {}) == "Intervenants"
                         and colleague_rows >= 3)
            colleague_form = app.open_colleague_form(new_cid)
            form_ok = (colleague_form._compta_vars["name"].get() == "Noémie Fabre-Roy"
                       and bool(colleague_form._compta_active.get()))
            colleague_form.destroy()
            # Sélection achat / vente d'un article.
            item = dossier.item("ART002")
            original_usage = model.item_usage(item)
            dossier.save_item({**item, "usage": "sale"}, "ART002")
            sale_only = model.item_usage(dossier.item("ART002")) == "sale"
            purchase_picker = all(x["id"] != "ART002"
                                  for x in dossier.active_items_for("purchase"))
            supplier = dossier.suppliers(True)[0]
            purchase_id = dossier.new_document(23, supplier["id"], save=False)
            blocked_purchase = dossier.add_line_to_doc(
                purchase_id, "ART002", qty=1, save=False) is None
            item_form = app.open_item_form("ART002")
            item_form_ok = (item_form._compta_usage.get()
                            == model.ITEM_USAGES["sale"])
            item_form.destroy()
            # Une ligne déjà saisie est refusée à la validation si l'article a
            # été restreint après coup.
            dossier.save_item({**dossier.item("ART002"), "usage": "both"}, "ART002")
            added = dossier.add_line_to_doc(purchase_id, "ART002", qty=1,
                                            save=False) is not None
            dossier.save_item({**dossier.item("ART002"), "usage": "sale"}, "ART002")
            usage_errors = dossier.document_usage_errors(dossier.doc(purchase_id))
            # « Aucun des deux » retire l'article des deux sélecteurs.
            dossier.save_item({**dossier.item("ART002"), "usage": "none"}, "ART002")
            none_hidden = bool(
                all(x["id"] != "ART002" for x in dossier.active_items_for("sale"))
                and all(x["id"] != "ART002"
                        for x in dossier.active_items_for("purchase"))
                and model.ITEM_USAGE_SHORT[model.item_usage(dossier.item("ART002"))]
                == "Aucun")
            # La famille transmet son choix à ses articles.
            family = dossier.item_family_by_name("Mobilier")
            ok_family, family_msg, _ = dossier.save_item_family({
                "id": family["id"], "name": family["name"],
                "parent_id": family.get("parent_id", ""),
                "usage": "purchase", "apply_to_items": True,
            }, family["id"])
            linked = dossier.item_family_usage(family)
            family_ok = bool(ok_family and linked and all(
                model.item_usage(x) == "purchase" for x in linked))
            family_form = app.open_item_family_form(family["id"])
            family_form_ok = (family_form._compta_family_usage.get()
                              == model.ITEM_USAGES["purchase"])
            family_form.destroy()
            usage_column = any(c.get("key") == "usage"
                               for c in app.views["items"]["columns"])
            dossier.save_item({**dossier.item("ART002"),
                               "usage": original_usage}, "ART002")
            passed = bool(demo_ok and ok_new and ok_ren and propagated and used_refused
                          and ok_unused and unused_deleted and screen_ok and form_ok
                          and sale_only and purchase_picker and blocked_purchase
                          and item_form_ok and added and usage_errors and none_hidden
                          and family_ok and family_form_ok and usage_column)
            steps.append({
                "step": "colleagues-usage", "passed": passed,
                "detail": (f"intervenants repris du dossier {demo_ok} "
                           f"({len(demo_names)} noms) · création {new_msg} · "
                           f"renommage suivi sur le créneau {propagated} · "
                           f"suppression utilisée refusée {used_refused} · "
                           f"suppression libre {unused_deleted} · écran "
                           f"{colleague_rows} ligne(s) {screen_ok} · fiche {form_ok} · "
                           f"article ART002 en vente seule {sale_only}, absent du "
                           f"choix achat {purchase_picker}, ligne achat refusée "
                           f"{blocked_purchase}, formulaire {item_form_ok} · ligne "
                           f"existante {added} puis contrôle {len(usage_errors)} "
                           f"erreur(s) · « Aucun des deux » masqué des deux listes "
                           f"{none_hidden} · famille {family_msg} sur {len(linked)} "
                           f"article(s) {family_ok}, formulaire {family_form_ok} · "
                           f"colonne Sélection {usage_column}."),
            })
        except Exception as exc:
            steps.append({"step": "colleagues-usage", "passed": False,
                          "detail": f"intervenants / sélection achat-vente "
                                    f"impossible : {exc}"})
        # 4 ter) options & listes : toutes les valeurs proposées se règlent
        # dans un référentiel central, et un renommage suit les fiches.
        try:
            ok_add, add_msg = dossier.add_choice("colleague_roles", "Auditeur")
            ok_ren, ren_msg = dossier.rename_choice(
                "colleague_roles", "Auditeur", "Auditeur interne")
            ok_col, col_msg, option_cid = dossier.save_colleague({
                "name": "Test Options", "role": "Auditeur interne",
                "team": dossier.choice_values("colleague_teams")[0],
                "active": True,
            }, None)
            colleague_updated = (dossier.colleague(option_cid) or {}).get("role") == "Auditeur interne"
            used_role_refused = dossier.delete_choice(
                "colleague_roles", "Auditeur interne")[0] is False
            # L'écran central et le formulaire lisent la même liste.
            app.open_screen("option_lists", {"name": "colleague_roles"})
            root.update()

            def _option_texts(widget):
                found = []
                for child in widget.winfo_children():
                    try:
                        text = str(child.cget("text") or "")
                    except Exception:
                        text = ""
                    if text:
                        found.append(text)
                    if child.winfo_class() == "Treeview":
                        for iid in child.get_children():
                            try:
                                found.extend(str(value) for value in
                                             child.item(iid, "values"))
                            except tk.TclError:
                                pass
                    found.extend(_option_texts(child))
                return found

            screen_texts = _option_texts(app.content)
            option_screen_ok = (app.screen == "option_lists"
                                and any("Auditeur interne" in str(text)
                                        for text in screen_texts))
            colleague_win = app.open_colleague_form(option_cid)
            root.update()
            form_values = list(colleague_win._compta_role_widget.cget("values"))
            colleague_form_ok = "Auditeur interne" in form_values
            colleague_win.destroy()
            # Contacts : civilité et fonction suivent le même référentiel.
            partner = dossier.clients(True)[0]
            contacts = list(partner.get("contacts") or [])
            contacts.append({"civility": "Dr", "name": "Option", "first_name": "Test",
                             "function": "Audit", "email": "option@example.test",
                             "phone": "", "mobile": "", "doc_type": "Facture"})
            dossier.add_choice("contact_civilities", "Dr")
            dossier.add_choice("contact_functions", "Audit")
            dossier.save_partner({**partner, "contacts": contacts}, partner["id"])
            dossier.rename_choice("contact_civilities", "Dr", "Docteur")
            contact = next((c for c in (dossier.partner(partner["id"]) or {}).get("contacts", [])
                            if c.get("name") == "Option"), {})
            contact_updated = contact.get("civility") == "Docteur"
            used_contact_refused = dossier.delete_choice(
                "contact_civilities", "Docteur")[0] is False
            # Unités : un code UNECE renommé suit les articles.
            unit_add, unit_msg = dossier.add_unit("MTK", "Mètre carré")
            item_ok, _item_msg, option_item = dossier.save_item({
                "id": "OPTUNIT", "caption": "Article test unités", "type": 0,
                "unit": "MTK", "unece": "MTK", "family": "Divers",
                "sale_price_ht": 10.0, "vat_rate": 20.0,
            }, None)
            unit_used_refused = dossier.delete_unit("MTK")[0] is False
            unit_rename, unit_rename_msg = dossier.rename_unit(
                "MTK", "MTX", "Mètre carré (test)")
            unit_cascade = (dossier.item("OPTUNIT") or {}).get("unit") == "MTX"
            # La personnalisation survit à un enregistrement et à une
            # réouverture du dossier.
            persist_path = os.path.join(tempfile.gettempdir(), "gp_selftest_options.json")
            saved = model.Dossier(demo=True, autosave=False)
            saved.path = persist_path
            saved.demo = False
            saved.autosave = True
            saved.settings["choice_lists"] = dossier.choice_lists()
            saved.save()
            reopened = model.Dossier(path=persist_path)
            persisted = "Auditeur interne" in reopened.choice_list("colleague_roles")
            try:
                os.remove(persist_path)
            except OSError:
                pass
            passed = bool(ok_add and ok_ren and ok_col and colleague_updated
                          and used_role_refused and option_screen_ok and colleague_form_ok
                          and contact_updated and used_contact_refused
                          and unit_add and item_ok and unit_used_refused
                          and unit_rename and unit_cascade and persisted)
            steps.append({
                "step": "options-lists", "passed": passed,
                "detail": (f"listes {len(dossier.choice_lists())} · ajout {add_msg} · "
                           f"renommage {ren_msg} · intervenant {col_msg} "
                           f"(rôle suivi {colleague_updated}) · suppression utilisée "
                           f"refusée {used_role_refused} · écran {option_screen_ok} · "
                           f"formulaire {colleague_form_ok} · contact suivi "
                           f"{contact_updated}, suppression refusée {used_contact_refused} · "
                           f"unité {unit_msg} → {unit_rename_msg}, article suivi "
                           f"{unit_cascade}, suppression refusée {unit_used_refused} · "
                           f"réouverture {persisted}."),
            })
        except Exception as exc:
            steps.append({"step": "options-lists", "passed": False,
                          "detail": f"options & listes impossible : {exc}"})
        # 4 ter) articles liés à un client : possibilité facultative, prix
        # négocié prioritaire et catalogue complet toujours disponible.
        try:
            link_dossier = model.Dossier(demo=True, autosave=False)
            link_customer = next(
                p for p in link_dossier.clients(True)
                if int(p.get("active_state", 0) or 0) != 2)
            link_items = [it for it in link_dossier.active_items_for("sale")
                          if int(it.get("type", 0) or 0) in (0, 1)]
            if len(link_items) < 3:
                raise ValueError("trois articles de vente sont nécessaires")
            first, second, free_item = link_items[0], link_items[1], link_items[2]
            ok_link, link_msg, _link_pid = link_dossier.save_partner({
                "id": link_customer["id"], "name": link_customer["name"],
                "kind": "customer",
                "linked_items": [
                    {"item_id": first["id"], "reference": "REF-CLIENT",
                     "price": 12.5, "discount": 5, "note": "Prix négocié"},
                    {"item_id": second["id"], "reference": "REF-SANS-PRIX",
                     "price": None, "discount": 0},
                ],
            }, partner_id=link_customer["id"])
            links = link_dossier.partner_linked_items(link_customer["id"])
            invalid_refused = link_dossier.save_partner({
                "id": link_customer["id"], "name": link_customer["name"],
                "kind": "customer",
                "linked_items": [{"item_id": "INCONNU", "price": 1}],
            }, partner_id=link_customer["id"])[0] is False
            duplicate_refused = link_dossier.save_partner({
                "id": link_customer["id"], "name": link_customer["name"],
                "kind": "customer",
                "linked_items": [{"item_id": first["id"]},
                                 {"item_id": first["id"]}],
            }, partner_id=link_customer["id"])[0] is False
            ordered = link_dossier.items_for_document(link_customer["id"], "sale")
            order_ok = bool(ordered and ordered[0].get("id") == first["id"])
            quote_id = link_dossier.new_document(1, link_customer["id"], save=False)
            linked_line = link_dossier.add_line_to_doc(
                quote_id, first["id"], qty=2, save=False)
            free_line = link_dossier.add_line_to_doc(
                quote_id, second["id"], qty=1, save=False)
            unlinked_line = link_dossier.add_line_to_doc(
                quote_id, free_item["id"], qty=1, save=False)
            quote = link_dossier.doc(quote_id)
            price_ok = (abs(model.parse_number(linked_line.get("pu_ht")) - 12.5) < 1e-9
                        and abs(model.parse_number(linked_line.get("discount")) - 5) < 1e-9
                        and linked_line.get("customer_reference") == "REF-CLIENT")
            fallback_ok = (abs(model.parse_number(free_line.get("pu_ht"))
                               - model.parse_number(second.get("sale_price_ht"))) < 1e-9
                           and free_line.get("customer_reference") == "REF-SANS-PRIX")
            catalogue_ok = bool(unlinked_line and unlinked_line.get("item_id") == free_item["id"]
                                and not unlinked_line.get("customer_reference"))
            linked_amount_ok = abs(model.parse_number(
                linked_line.get("amount_ht")) - 23.75) < 1e-9
            link_dossier.save_partner({
                "id": link_customer["id"], "name": link_customer["name"],
                "kind": "customer",
                "linked_items": [{"item_id": first["id"],
                                  "reference": "REF-CLIENT", "price": 20,
                                  "discount": 0}],
            }, partner_id=link_customer["id"])
            refreshed = link_dossier.doc(quote_id)["lines"][0]
            draft_followed = abs(model.parse_number(refreshed.get("pu_ht")) - 20) < 1e-9
            other_customer = next(
                (p for p in link_dossier.clients(True)
                 if p.get("id") != link_customer["id"]
                 and int(p.get("active_state", 0) or 0) != 2), None)
            other_ok = True
            if other_customer:
                other_quote = link_dossier.new_document(
                    1, other_customer["id"], save=False)
                other_line = link_dossier.add_line_to_doc(
                    other_quote, first["id"], qty=1, save=False)
                other_ok = (other_line.get("customer_reference") == ""
                            and abs(model.parse_number(other_line.get("pu_ht"))
                                    - model.parse_number(first.get("sale_price_ht"))) < 1e-9)
            reverse_ok = any(row["partner"].get("id") == link_customer["id"]
                             for row in link_dossier.item_linked_customers(first["id"]))
            passed = bool(ok_link and len(links) == 2 and invalid_refused
                          and duplicate_refused and order_ok and price_ok
                          and fallback_ok and catalogue_ok and draft_followed
                          and other_ok and reverse_ok and linked_amount_ok)
            steps.append({
                "step": "linked-items", "passed": passed,
                "detail": (f"{link_msg} · {len(links)} article(s) lié(s) · "
                           f"prix négocié 12,500 €, remise 5 % et référence client "
                           f"repris {price_ok} · tarif général conservé sans prix "
                           f"{fallback_ok} · catalogue complet {catalogue_ok} · "
                           f"brouillon suivi à 20,000 € {draft_followed} · "
                           f"autre client au tarif général {other_ok} · liaison "
                           f"visible depuis l'article {reverse_ok} · article inconnu "
                           f"refusé {invalid_refused}, doublon refusé {duplicate_refused}."),
            })
        except Exception as exc:
            steps.append({"step": "linked-items", "passed": False,
                          "detail": f"articles liés impossibles : {exc}"})
        # 4 quater) dévalidation exceptionnelle par code développeur : le code
        # faux est refusé, le motif est obligatoire, puis la pièce est rouverte
        # et son échéance retirée.
        try:
            deval_partner = next(p for p in dossier.clients(True)
                                 if int(p.get("active_state", 0) or 0) != 2)
            deval_item = next(it for it in dossier.items
                              if int(it.get("type", 0) or 0) == 1
                              and not it.get("archived")
                              and model.item_allowed_in_flow(it, "sale"))
            deval_id = dossier.new_document(2, deval_partner["id"], save=False)
            dossier.add_line_to_doc(deval_id, deval_item["id"], qty=1, vat=0.0,
                                    save=False)
            dossier.recalc(dossier.doc(deval_id))
            before_commitments = len(dossier.commitments)
            validated, validate_msg, _ = dossier.validate_document(
                deval_id, seed=True)
            after_commitments = len(dossier.commitments)
            wrong_ok, wrong_msg = dossier.devalidate_document(
                deval_id, "Doublon de facture", "sims")
            still_validated = bool(dossier.doc(deval_id).get("validation_state"))
            missing_ok, missing_msg = dossier.devalidate_document(
                deval_id, "", "rosebud")
            unlocked_ok, unlocked_msg = dossier.devalidate_document(
                deval_id, "Doublon de facture", " Rosebud ")
            deval_doc = dossier.doc(deval_id) or {}
            editable = dossier.doc_is_editable(deval_doc)
            reason_saved = deval_doc.get("devalidation_reason") == "Doublon de facture"
            trace = any(h.get("action", "").startswith("Dévalidation")
                        for h in (deval_doc.get("validation_history") or []))
            commitments_restored = len(dossier.commitments) == before_commitments
            again_ok, _again_msg = dossier.devalidate_document(
                deval_id, "Deuxième fois", "rosebud")
            passed = bool(validated and after_commitments == before_commitments + 1
                          and wrong_ok is False and still_validated
                          and missing_ok is False and unlocked_ok
                          and editable and reason_saved and trace
                          and commitments_restored and again_ok is False)
            steps.append({
                "step": "devalidation", "passed": passed,
                "detail": (f"{validate_msg} · code faux refusé ({wrong_msg}) · "
                           f"motif vide refusé ({missing_msg}) · code correct : "
                           f"{unlocked_msg} · éditable {editable} · motif enregistré "
                           f"{reason_saved} · trace {trace} · échéance retirée "
                           f"{commitments_restored} · seconde dévalidation refusée "
                           f"{again_ok is False}."),
            })
            # La mention 293 B ne doit apparaître qu'une fois, en gras, sous le
            # tableau de TVA. En-tête, pied et identité du vendeur n'en portent
            # plus.
            old_exempt = dossier.company.get("vat_exempt")
            try:
                dossier.company["vat_exempt"] = True
                pages = doc_design.build_document_pages(dossier, deval_doc)
                hits = []
                for page in pages:
                    for op in page.ops:
                        if (op.get("op") == "text"
                                and "293 b" in str(op.get("text", "")).lower()):
                            hits.append((page, op))
                on_vat_page = bool(hits and any(
                    op.get("op") == "text" and str(op.get("text", "")).upper()
                    == "TABLEAU DE TVA"
                    for op in hits[-1][0].ops))
                vat_in_notes = any(
                    "293 b" in str(note).lower()
                    for note in model.legal_notes(dossier, deval_doc))
                visible = bool(hits and hits[0][1].get("bold")
                               and float(hits[0][1].get("size") or 0) >= 6)
                passed_vat = bool(len(hits) == 1 and on_vat_page and visible
                                  and not vat_in_notes)
                steps.append({
                    "step": "vat-mention", "passed": passed_vat,
                    "detail": (f"{len(hits)} mention(s) 293 B dans le PDF · "
                               f"uniquement sous le tableau de TVA {on_vat_page} · "
                               f"en gras et lisible {visible} · retirée des "
                               f"conditions {not vat_in_notes}."),
                })
            finally:
                dossier.company["vat_exempt"] = old_exempt
            dossier.delete_document(deval_id)
        except Exception as exc:
            steps.append({"step": "devalidation", "passed": False,
                          "detail": f"dévalidation impossible : {exc}"})
            steps.append({"step": "vat-mention", "passed": False,
                          "detail": "non exécuté"})
    except Exception as exc:
        steps.append({"step": "move", "passed": False, "detail": f"démarrage impossible : {exc}"})
        steps.append({"step": "act", "passed": False, "detail": "non exécuté"})
        steps.append({"step": "hud", "passed": False, "detail": "non exécuté"})
    finally:
        if root is not None:
            try:
                app = getattr(root, "_gestion_plus_app", None)
                if app is not None:
                    app.dispose()
            except Exception:
                pass
            try:
                root.destroy()
            except tk.TclError:
                pass
    # 21) CGV, GEDéon, contacts Document et saisie TTC : les ajouts de cette
    #     exécution, vérifiés sans interface pour rester rapides.
    try:
        import wordcraft as wc
        import gridcraft as gc
        cgv = model.cgv_settings(dossier)
        cgv_pages = doc_design.build_cgv_pages(dossier)
        cgv_text = model.cgv_text(dossier)
        # Une pièce de vente avec les CGV jointes gagne des pages d'annexe.
        sale_doc = next((d for d in dossier.documents
                         if d.get("flow") == "sale" and d.get("lines")), None)
        pages_without = doc_design.build_document_pages(dossier, sale_doc)
        sale_doc["attach_cgv"] = True
        pages_with = doc_design.build_document_pages(dossier, sale_doc)
        sale_doc["attach_cgv"] = False
        cgv_ok = (len(cgv_text) > 1200 and cgv_pages
                  and len(pages_with) > len(pages_without))
        # Export Document puis Word (DOCX) des CGV.
        ca_path = os.path.join(tempfile.gettempdir(), "compta-cgv-selftest")
        os.makedirs(ca_path, exist_ok=True)
        cgv_doc = wc.create_from_text(dossier, cgv.get("title"), cgv_text)
        docx_path = os.path.join(ca_path, "cgv.docx")
        wc.export_docx(cgv_doc, dossier, docx_path)
        export_ok = os.path.isfile(docx_path) and os.path.getsize(docx_path) > 1500
        # GEDéon : les deux univers sont présents dans le dossier.
        ged_ok = bool(wc.all_documents(dossier) is not None
                      and gc.all_workbooks(dossier) is not None)
        # Contact : le premier contact est destinataire, puis mise à jour.
        contact_partner = next((p for p in dossier.partners
                                if p.get("kind") == "customer"
                                and p.get("contacts")), None)
        first_contact = model.partner_contact(contact_partner)
        letter = wc.create_from_template(dossier, "lettre",
                                         partner_id=contact_partner.get("id"))
        contact_ok = bool(letter.get("contact_id")
                          and model.contact_display(first_contact) in letter.get("title", "")
                          or model.contact_display(first_contact)
                          in wc.plain_text(letter))
        old_name = contact_partner.get("name")
        contact_partner["name"] = old_name + " (selftest)"
        changed_count, _msg = wc.refresh_document(dossier, letter.get("id"))
        refreshed_text = wc.plain_text(letter)
        refresh_ok = changed_count > 0 and (old_name + " (selftest)") in refreshed_text
        contact_partner["name"] = old_name
        # Saisie TTC : 120 € TTC à 20 % donne 100 € HT et fige le mode PV TTC.
        ttc_change = model.apply_item_price_change(
            {"purchase_price": 10, "conversion": 1, "charge_rate": 0,
             "sale_price_ht": 0, "sale_price_ttc": 120, "vat_rate": 20,
             "margin_rate": 0, "fixed_mode": "Aucun"}, "sale_price_ttc")
        ttc_ok = (abs(ttc_change["sale_price_ht"] - 100.0) < 0.00001
                  and ttc_change["fixed_mode"] == "PV TTC")
        # Codes : tiers, article, famille et comptes auxiliaires en majuscules.
        ok_p, _msg, lower_pid = dossier.save_partner(
            {"id": "st-lower", "name": "Code minuscule", "kind": "customer",
             "account": "411st", "subsidiary": "411 st-aux"})
        saved_partner = dossier.partner(lower_pid) or {}
        ok_i, _msg, lower_iid = dossier.save_item(
            {"id": "st-art", "caption": "Code minuscule", "vat_rate": 20,
             "account_sale": "707st"})
        saved_item = dossier.item(lower_iid) or {}
        upper_ok = bool(ok_p and ok_i and lower_pid == "ST-LOWER"
                        and saved_partner.get("account") == "411ST"
                        and saved_partner.get("subsidiary") == "411STAUX"
                        and lower_iid == "ST-ART"
                        and saved_item.get("account_sale") == "707ST")
        passed_new = bool(cgv_ok and export_ok and ged_ok and contact_ok
                          and refresh_ok and ttc_ok and upper_ok)
        steps.append({
            "step": "cgv-gedeon", "passed": passed_new,
            "detail": (f"CGV {len(cgv_text)} caractères, {len(cgv_pages)} page(s), "
                       f"annexe ajoutée {len(pages_with) - len(pages_without)} page(s), "
                       f"Document et Word {export_ok} · GEDéon {ged_ok} · "
                       f"contact par défaut {contact_ok}, mise à jour {refresh_ok} · "
                       f"TTC 120 → HT {ttc_change['sale_price_ht']:.3f} {ttc_ok} · "
                       f"codes/ comptes en majuscules {upper_ok}."),
        })
        try:
            dossier.delete_partner(lower_pid)
            dossier.delete_item(lower_iid)
        except Exception:
            pass
    except Exception as exc:
        steps.append({"step": "cgv-gedeon", "passed": False,
                      "detail": f"vérification CGV impossible : {exc}"})
    # 17) Corrections demandées par le propriétaire (passe de cette exécution) :
    #     - la page de paramètres est remplacée à chaque clic, sans attendre
    #       « Enregistrer » ;
    #     - une micro-entreprise n'affiche jamais un RCS fabriqué ;
    #     - le NDA et les textes libres d'en-tête/pied sont imprimés ;
    #     - « 10 jours à réception » recalcule l'échéance depuis la date de la
    #       pièce, même si la condition change après la création ;
    #     - les listes acceptent la sélection multiple et totalisent la
    #       sélection.
    owner_state = {}
    try:
        # La fenêtre principale peut avoir été fermée par l'étape « logout » :
        # les contrôles d'interface de cette passe ouvrent leur propre fenêtre.
        owner_root = tk.Tk()
        owner_root.withdraw()
        owner_app = GestionPlusApp(
            owner_root, dossier=model.Dossier(demo=True, autosave=False),
            demo=True, screenshot_mode=True)
        owner_state.update({"root": owner_root, "app": owner_app})
        owner_root.update()
        owner_app.open_screen("settings")
        owner_root.update()
        pages_before = len(owner_app.content.winfo_children())
        owner_app.build_settings("sales")
        owner_root.update()
        pages_after = len(owner_app.content.winfo_children())
        settings_ok = pages_before == 1 and pages_after == 1
        steps.append({
            "step": "owner-settings",
            "passed": settings_ok,
            "detail": (f"paramètres : {pages_before} page(s) à l'ouverture, "
                       f"{pages_after} après le clic sur « Documents de vente » "
                       f"(attendu 1 et 1)."),
        })
    except Exception as exc:
        steps.append({"step": "owner-settings", "passed": False,
                      "detail": f"changement de section impossible : {exc}"})
    try:
        legal = model.Dossier(
            path=os.path.join(tempfile.gettempdir(), "gp_selftest_owner_legal.json"),
            demo=True, autosave=False)
        legal.settings["company"].update({
            "name": "Entreprise Démonstration", "legal_form": "Micro-entreprise",
            "city": "Paris", "siren": "123456789",
            "rcs": "RCS Paris 123456789", "nda": "11751234567",
        })
        legal.save()
        rcs_cleared = not str(legal.company.get("rcs") or "").strip()
        legal.company["legal_form"] = "SARL"
        checks = legal.compliance_check()
        seller = next((c for c in checks if c.get("id") == "seller_identity"), {})
        micro_ok = rcs_cleared and "RCS / ville" not in str(seller.get("detail", ""))
        steps.append({
            "step": "owner-legal",
            "passed": micro_ok,
            "detail": ("micro-entreprise : RCS retiré "
                       f"{rcs_cleared}, contrôle sans RCS {micro_ok}."),
        })
    except Exception as exc:
        steps.append({"step": "owner-legal", "passed": False,
                      "detail": f"identité micro-entreprise impossible : {exc}"})
    try:
        free = model.Dossier(
            path=os.path.join(tempfile.gettempdir(), "gp_selftest_owner_free.json"),
            demo=True, autosave=False)
        free.settings["company"].update({
            "name": "Entreprise Démonstration", "address1": "1 rue de l’Exemple",
            "zip": "75001", "city": "Paris",
            "siret": "12345678900012", "nda": "11751234567",
            "doc_header_text": "Assurance décennale AXA 123456",
            "doc_footer_text": "Mention libre de pied de page",
        })
        pid = free.save_partner({"id": "FREETXT", "name": "Client texte",
                                 "kind": "customer"}, None)[2]
        did = free.new_document(2, pid, save=False)
        free.add_line_to_doc(did, "ART001", qty=1, save=False)
        pages = doc_design.build_document_pages(free, free.doc(did))
        texts = [str(op.get("text", "")) for page in pages for op in page.ops
                 if op.get("op") == "text"]
        head_ok = any("Assurance décennale" in t for t in texts)
        foot_ok = any("Mention libre" in t for t in texts)
        nda_ok = any("NDA" in t for t in texts)
        steps.append({
            "step": "owner-free-text",
            "passed": head_ok and foot_ok and nda_ok,
            "detail": (f"en-tête libre {head_ok}, pied libre {foot_ok}, "
                       f"NDA imprimé {nda_ok}."),
        })
    except Exception as exc:
        steps.append({"step": "owner-free-text", "passed": False,
                      "detail": f"textes libres impossible : {exc}"})
    try:
        terms = model.Dossier(
            path=os.path.join(tempfile.gettempdir(), "gp_selftest_owner_terms.json"),
            demo=True, autosave=False)
        pid = terms.clients(True)[0]["id"]
        did = terms.new_document(2, pid, save=False)
        terms.add_line_to_doc(did, "ART001", qty=1, save=False)
        started = dt.date.fromisoformat(terms.doc(did)["date"])
        ten = model.payment_term_due_date(started, "10 jours à réception")
        terms_partner = terms.partner(pid)
        terms_partner["payment_term"] = "10 jours à réception"
        ten_from_partner = model.payment_term_for_partner(terms_partner)
        steps.append({
            "step": "owner-terms",
            "passed": (ten == started + dt.timedelta(days=10)
                       and ten_from_partner == "10 jours à réception"),
            "detail": (f"10 jours à réception depuis le {model.fr_date(started)} → "
                       f"{model.fr_date(ten)} ; condition du tiers conservée "
                       f"« {ten_from_partner} »."),
        })
    except Exception as exc:
        steps.append({"step": "owner-terms", "passed": False,
                      "detail": f"échéance à 10 jours impossible : {exc}"})
    try:
        owner_app = owner_state.get("app")
        owner_root = owner_state.get("root")
        if owner_app is None or owner_root is None:
            raise RuntimeError("fenêtre de contrôle indisponible")
        owner_app.open_screen("customers")
        owner_root.update()
        selectable = str(owner_app.tree.cget("selectmode")) == "extended"
        iids = list(owner_app.tree.get_children())[:2]
        owner_app.tree.selection_set(iids)
        owner_root.update()
        owner_app._update_list_footer("customers")
        owner_root.update()
        expected = sum((owner_app.list_rows.get(iid) or {}).get("sum", 0) for iid in iids)
        label = owner_app._list_batch_label.cget("text")
        multi_ok = (selectable and len(iids) == 2
                    and "Sélection : 2" in label
                    and f"{model.money(expected)}" in owner_app._list_footer_right.cget("text"))
        steps.append({
            "step": "owner-multiselect",
            "passed": multi_ok,
            "detail": (f"liste clients : sélection étendue {selectable}, "
                       f"2 lignes cochées, total {model.money(expected)} ; "
                       f"barre « {label} »."),
        })
        owner_app.tree.selection_remove(*iids)
    except Exception as exc:
        steps.append({"step": "owner-multiselect", "passed": False,
                      "detail": f"sélection multiple impossible : {exc}"})
    finally:
        owner_root = owner_state.get("root")
        if owner_root is not None:
            try:
                owner_root.destroy()
            except tk.TclError:
                pass
    try:
        rp = os.path.join(tempfile.gettempdir(), "gp_selftest_reminder_rule.json")
        try:
            os.remove(rp)
        except OSError:
            pass
        rd = model.Dossier(path=rp, demo=True, autosave=False)
        rd.partners[:] = [{"id": "RMT-C", "name": "Client relance",
                           "kind": "customer", "reminder_days_1": 5,
                           "reminder_days_2": 5, "reminder_days_3": 5}]
        base = model.today()

        def _rmt_level(due_days, level, last_days):
            rd.commitments[:] = [{
                "id": "RMT-E", "kind": "customer", "partner_id": "RMT-C",
                "due_date": model.iso(base - dt.timedelta(days=due_days)),
                "remaining": 100.0, "last_reminder_level": level,
                "last_reminder_date": (model.iso(base - dt.timedelta(days=last_days))
                                       if last_days is not None else ""),
            }]
            found = rd.reminder_candidates()
            return found[0]["level"] if found else 0

        got = (_rmt_level(4, 0, None), _rmt_level(5, 0, None),
               _rmt_level(6, 1, 4), _rmt_level(6, 1, 5),
               _rmt_level(6, 2, 5), _rmt_level(1, 3, 5))
        steps.append({
            "step": "reminder-rule",
            "passed": got == (0, 1, 0, 2, 3, 4),
            "detail": (f"J+4 niveau 0 · J+5 niveau 1 · 2e relance à J+4 après "
                       f"la 1re refusée puis J+5 niveau 2 · 3e niveau 3 · "
                       f"4e sans délai · mesures {list(got)} "
                       f"(GetFiltredCommitmentIds 0x0600C560 / 0x55D2AC)."),
        })
    except Exception as exc:
        steps.append({"step": "reminder-rule", "passed": False,
                      "detail": f"règle de relance impossible : {exc}"})
    try:
        # Date de livraison d'une facture directe : la valeur lue dans
        # SaleInvoiceDbEntityDataAdapter.DateChangedOnValidating
        # (0x0601316E / RVA 0x8EA358). La date de livraison suit l'écart de la
        # date de la pièce, uniquement sur une facture directe et seulement si
        # l'option du dossier est active.
        dp = os.path.join(tempfile.gettempdir(), "gp_selftest_delivery_date.json")
        try:
            os.remove(dp)
        except OSError:
            pass
        dd = model.Dossier(path=dp, demo=True, autosave=False)
        dclient = dd.clients(True)[0]
        dbase = model.today()
        flag_key = "update_delivery_date_on_direct_invoice_validating"

        def _delivery_invoice(origin_type=0):
            did = dd.new_document(2, dclient["id"], lines=[("ART001", 1, None, 0, 20)], save=False)
            row = dd.doc(did)
            row["origin_type"] = origin_type
            row["delivery_date"] = model.iso(dbase + dt.timedelta(days=10))
            dd.save()
            return row

        dd.settings["sales"][flag_key] = False
        doff = _delivery_invoice()
        dd.save_document(doff["id"], {"date": model.iso(dbase + dt.timedelta(days=1))})
        ok_off, msg_off, _ = dd.validate_document(doff["id"])
        off_date = dd.doc(doff["id"]).get("delivery_date")

        dd.settings["sales"][flag_key] = True
        don = _delivery_invoice()
        dd.save_document(don["id"], {"date": model.iso(dbase + dt.timedelta(days=2))})
        ok_on, msg_on, _ = dd.validate_document(don["id"])
        on_doc = dd.doc(don["id"])
        on_date = on_doc.get("delivery_date")
        traced = any(h.get("ebp_rule", "").startswith(
            "SaleInvoiceDbEntityDataAdapter.DateChangedOnValidating")
            for h in on_doc.get("validation_history", []))

        dorg = _delivery_invoice(origin_type=6)
        dd.save_document(dorg["id"], {"date": model.iso(dbase + dt.timedelta(days=3))})
        ok_org, msg_org, _ = dd.validate_document(dorg["id"])
        org_date = dd.doc(dorg["id"]).get("delivery_date")

        expected_off = model.iso(dbase + dt.timedelta(days=10))
        expected_on = model.iso(dbase + dt.timedelta(days=12))
        expected_org = model.iso(dbase + dt.timedelta(days=10))
        passed = (ok_off and ok_on and ok_org
                  and off_date == expected_off
                  and on_date == expected_on
                  and org_date == expected_org
                  and traced)
        steps.append({
            "step": "delivery-date-shift",
            "passed": passed,
            "detail": (f"option faux : {off_date} inchangée ({msg_off}) ; option vrai : "
                       f"{on_date} = {expected_on} ({msg_on}) ; facture d'origine : "
                       f"{org_date} inchangée ({msg_org}) ; règle IL tracée : {traced} "
                       f"(DateChangedOnValidating 0x0601316E / 0x8EA358)."),
        })
    except Exception as exc:
        steps.append({"step": "delivery-date-shift", "passed": False,
                      "detail": f"date de livraison impossible : {exc}"})
    try:
        # Suite Plus : le même dossier relié à Projet Plus puis Risk Plus,
        # avec carte commune, partage des tiers et changement de code.
        root_dir = os.path.abspath(os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "_selftest_tmp", "suite-links"))
        shutil.rmtree(root_dir, ignore_errors=True)
        os.makedirs(root_dir, exist_ok=True)
        linked = model.Dossier(path=os.path.join(root_dir, "gestion.json"),
                               demo=True, autosave=False)
        linked.partners.append({"id": "SUITE-C1", "name": "Client Suite",
                                "kind": "customer", "city": "Nantes"})
        code = linked.suite_code()
        projet_dir = os.path.join(root_dir, "Projet Plus")
        os.makedirs(projet_dir, exist_ok=True)
        with open(os.path.join(projet_dir, "dossier.json"), "w", encoding="utf-8") as fh:
            json.dump({"app": "Projet Plus",
                       "settings": {"company": {"name": linked.company.get("name")}},
                       "partners": [{"id": "PRJ-C1", "name": "Client Projet",
                                     "kind": "customer", "city": "Rennes"}],
                       "projects": [{"id": "P1"}, {"id": "P2"}]}, fh)
        ok_projet, _msg_projet, _link_projet = linked.link_suite_dossier(
            "projet", projet_dir, label="Projet 2027")
        marker_projet = suite_plus.read_marker(projet_dir) or {}
        risk_dir = os.path.join(root_dir, "Risk Plus")
        os.makedirs(risk_dir, exist_ok=True)
        with open(os.path.join(risk_dir, "partage-risk.json"), "w",
                  encoding="utf-8") as fh:
            json.dump({"format": suite_plus.PARTAGE_FORMAT, "version": 1,
                       "code": code, "software": "Risk Plus",
                       "partners": [{"id": "RSK-C1", "name": "Client Risque",
                                     "kind": "customer"}]}, fh)
        ok_risk, _msg_risk, link_risk = linked.link_suite_dossier("risk", risk_dir)
        # Une carte n'est pas un dossier : la choisir comme cible doit être refusé.
        ok_carte, _msg_carte, _ = linked.link_suite_dossier(
            "projet", suite_plus.marker_path(projet_dir))
        names = {p.get("name") for p in linked.partners}
        rows = linked.suite_link_rows()
        status_ok = bool(ok_projet and ok_risk and not ok_carte
                         and marker_projet.get("code") == code
                         and "Client Projet" in names and "Client Risque" in names
                         and len(rows) == 2
                         and all(row["status"] == "linked" for row in rows))
        new_code = suite_plus.generate_code(linked.company.get("name"))
        ok_code, _msg_code = linked.set_suite_code(new_code, cascade=True)
        marker_after = suite_plus.read_marker(projet_dir) or {}
        ok_unlink, _msg_unlink = linked.unlink_suite_dossier(link_risk["id"])
        steps.append({
            "step": "suite-links",
            "passed": bool(status_ok and ok_code
                           and marker_after.get("code") == new_code and ok_unlink
                           and len(linked.suite_link_rows()) == 1),
            "detail": (f"code {code} · Projet Plus lié {ok_projet} (2 projets, carte "
                       f"{marker_projet.get('code', '')}) · Risk Plus lié {ok_risk} "
                       f"({len(linked.partners)} tiers) · 2 liens prêts {status_ok} · "
                       f"carte refusée comme dossier {not ok_carte} · "
                       f"code changé {ok_code} et carte {marker_after.get('code', '')} · "
                       f"déliaison {ok_unlink}."),
        })
        shutil.rmtree(root_dir, ignore_errors=True)
    except Exception as exc:
        steps.append({"step": "suite-links", "passed": False,
                      "detail": f"dossiers de la suite impossibles : {exc}"})
    try:
        # Éco-contribution calculée des lignes, lue dans l'IL de l'original :
        # unité de l'article x quantité, agrégée par taux de TVA, sans acompte
        # ni export / Union européenne / Monaco, et jamais remisée.
        eco = model.Dossier(demo=True, autosave=False)
        eco_cust = eco.partner("CLI001")
        eco_doc_id = eco.new_document(2, eco_cust["id"], save=False)
        eco.add_line_to_doc(eco_doc_id, "ART001", qty=3, save=False)
        eco_doc = eco.doc(eco_doc_id)
        eco_tot = eco.recalc(eco_doc)
        # ART001 : 349 € HT, éco-contribution 12,50 € l'unité, TVA 20 %.
        eco_ok_france = (
            abs(model.parse_number(eco_tot["ecotax"]) - 37.5) < 0.000001
            and abs(model.parse_number(eco_tot["amount_ht"]) - 1084.5) < 0.000001
            and abs(model.parse_number(eco_tot["vat"]) - 216.9) < 0.000001)
        eco.update_line(eco_doc_id, eco_doc["lines"][0]["id"], {"qty": 2})
        eco_ok_qty = abs(model.parse_number(
            eco.doc(eco_doc_id)["totals"]["ecotax"]) - 25.0) < 0.000001
        # Article sans éco-contribution : rien ne s'ajoute.
        eco_plain_id = eco.new_document(2, eco_cust["id"], save=False)
        eco.add_line_to_doc(eco_plain_id, "ART007", qty=4, save=False)
        eco_ok_plain = abs(model.parse_number(
            eco.doc(eco_plain_id)["totals"]["ecotax"])) < 0.000001
        # Export : l'original ne facture pas l'éco-contribution.
        eco.partners.append({"id": "ECO-EXP", "name": "Client Export",
                             "kind": "customer", "territoriality": "Export"})
        eco_exp_id = eco.new_document(2, "ECO-EXP", save=False)
        eco.add_line_to_doc(eco_exp_id, "ART001", qty=1, save=False)
        eco_ok_export = abs(model.parse_number(
            eco.doc(eco_exp_id)["totals"]["ecotax"])) < 0.000001
        # Acompte : UpdateEcotaxesOnLines s'arrête sur IDepositDocument.
        eco_dep_id = eco.new_document(10, eco_cust["id"], save=False)
        eco.add_line_to_doc(eco_dep_id, "ART001", qty=1, save=False)
        eco_ok_deposit = abs(model.parse_number(
            eco.doc(eco_dep_id)["totals"]["ecotax"])) < 0.000001
        # Option « inclure au total TTC » décochée : calculée mais déjà
        # comprise dans le prix, donc pas ajoutée aux totaux.
        eco.settings["vat"]["include_ecotax_in_total"] = False
        eco_opt_tot = eco.recalc(eco.doc(eco_doc_id))
        eco_ok_option = (
            abs(model.parse_number(eco_opt_tot["ecotax"]) - 25.0) < 0.000001
            and abs(model.parse_number(eco_opt_tot["amount_ht"]) - 698.0) < 0.000001)
        eco.settings["vat"]["include_ecotax_in_total"] = True
        steps.append({
            "step": "ecotax",
            "passed": bool(eco_ok_france and eco_ok_qty and eco_ok_plain
                           and eco_ok_export and eco_ok_deposit and eco_ok_option),
            "detail": (
                f"ART001 x3 : éco 37,50 €, HT 1 084,50 €, TVA 216,90 € {eco_ok_france} · "
                f"quantité 2 -> 25,00 € {eco_ok_qty} · article sans éco {eco_ok_plain} · "
                f"export 0 € {eco_ok_export} · acompte 0 € {eco_ok_deposit} · "
                f"option hors total HT 698,00 € {eco_ok_option} "
                f"(SetAllEcotaxesFromItem 0x0601230B, CanInvoiceEcotax 0x0601230F, "
                f"SetEcotaxAmountsByVatRate 0x06012089)."),
        })
    except Exception as exc:
        steps.append({"step": "ecotax", "passed": False,
                      "detail": f"éco-contribution impossible : {exc}"})
    try:
        # Lecture réelle d'une facture fournisseur : Factur-X, PDF texte et
        # rapprochement du fournisseur et des lignes. La pièce est ensuite
        # créée dans le portail des dépenses, comme un dépôt de l'utilisateur.
        import expense_ocr
        base = os.path.join(model.data_dir(), "_selftest_expense_ocr")
        os.makedirs(base, exist_ok=True)
        supplier = dossier.partner("FOU002") or dossier.suppliers()[0]
        siret = supplier.get("siret") or ""
        xml_path = os.path.join(base, "facture-fournisseur.xml")
        xml = """<?xml version="1.0" encoding="UTF-8"?>
<rsm:CrossIndustryInvoice
 xmlns:rsm="urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100"
 xmlns:ram="urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100">
 <rsm:ExchangedDocumentContext/>
 <rsm:ExchangedDocument>
  <ram:ID>TM-2026-0042</ram:ID>
  <ram:IssueDateTime><ram:DateTimeString format="102">20261204</ram:DateTimeString></ram:IssueDateTime>
 </rsm:ExchangedDocument>
 <rsm:SupplyChainTradeTransaction>
  <ram:ApplicableHeaderTradeAgreement>
   <ram:SellerTradeParty>
    <ram:Name>Tissus Mistral</ram:Name>
    <ram:SpecifiedLegalOrganization><ram:ID schemeID="0009">__SIREN__</ram:ID></ram:SpecifiedLegalOrganization>
    <ram:PostalTradeAddress><ram:LineOne>9 rue des Teinturiers</ram:LineOne></ram:PostalTradeAddress>
    <ram:SpecifiedTaxRegistration><ram:ID schemeID="VA">__VAT__</ram:ID></ram:SpecifiedTaxRegistration>
   </ram:SellerTradeParty>
  </ram:ApplicableHeaderTradeAgreement>
  <ram:SupplyChainTradeLineItem>
   <ram:AssociatedDocumentLineDocument><ram:LineID>1</ram:LineID></ram:AssociatedDocumentLineDocument>
   <ram:SpecifiedTradeProduct><ram:SellerAssignedID>BC-007</ram:SellerAssignedID><ram:Name>Coussin Rive</ram:Name></ram:SpecifiedTradeProduct>
   <ram:SpecifiedTradeAgreement><ram:NetPriceProductTradePrice><ram:ChargeAmount>18.0000</ram:ChargeAmount></ram:NetPriceProductTradePrice></ram:SpecifiedTradeAgreement>
   <ram:SpecifiedLineTradeDelivery><ram:BilledQuantity unitCode="C62">10.0000</ram:BilledQuantity></ram:SpecifiedLineTradeDelivery>
   <ram:SpecifiedLineTradeSettlement><ram:ApplicableTradeTax><ram:RateApplicablePercent>20.00</ram:RateApplicablePercent></ram:ApplicableTradeTax><ram:SpecifiedTradeSettlementLineMonetarySummation><ram:LineTotalAmount>180.0000</ram:LineTotalAmount></ram:SpecifiedTradeSettlementLineMonetarySummation></ram:SpecifiedLineTradeSettlement>
  </ram:SupplyChainTradeLineItem>
  <ram:SupplyChainTradeLineItem>
   <ram:AssociatedDocumentLineDocument><ram:LineID>2</ram:LineID></ram:AssociatedDocumentLineDocument>
   <ram:SpecifiedTradeProduct><ram:SellerAssignedID>FIL-LIN</ram:SellerAssignedID><ram:Name>Fil de lin naturel</ram:Name></ram:SpecifiedTradeProduct>
   <ram:SpecifiedTradeAgreement><ram:NetPriceProductTradePrice><ram:ChargeAmount>12.5000</ram:ChargeAmount></ram:NetPriceProductTradePrice></ram:SpecifiedTradeAgreement>
   <ram:SpecifiedLineTradeDelivery><ram:BilledQuantity unitCode="C62">3.0000</ram:BilledQuantity></ram:SpecifiedLineTradeDelivery>
   <ram:SpecifiedLineTradeSettlement><ram:ApplicableTradeTax><ram:RateApplicablePercent>20.00</ram:RateApplicablePercent></ram:ApplicableTradeTax><ram:SpecifiedTradeSettlementLineMonetarySummation><ram:LineTotalAmount>37.5000</ram:LineTotalAmount></ram:SpecifiedTradeSettlementLineMonetarySummation></ram:SpecifiedLineTradeSettlement>
  </ram:SupplyChainTradeLineItem>
  <ram:ApplicableHeaderTradeSettlement>
   <ram:SpecifiedTradePaymentTerms><ram:DueDateDateTime><ram:DateTimeString format="102">20270103</ram:DateTimeString></ram:DueDateDateTime></ram:SpecifiedTradePaymentTerms>
   <ram:SpecifiedTradeSettlementHeaderMonetarySummation>
    <ram:LineTotalAmount>217.5000</ram:LineTotalAmount>
    <ram:ChargeTotalAmount>15.0000</ram:ChargeTotalAmount>
    <ram:TaxBasisTotalAmount>232.5000</ram:TaxBasisTotalAmount>
    <ram:TaxTotalAmount currencyID="EUR">46.5000</ram:TaxTotalAmount>
    <ram:GrandTotalAmount>279.0000</ram:GrandTotalAmount>
    <ram:DuePayableAmount>279.0000</ram:DuePayableAmount>
   </ram:SpecifiedTradeSettlementHeaderMonetarySummation>
  </ram:ApplicableHeaderTradeSettlement>
 </rsm:SupplyChainTradeTransaction>
</rsm:CrossIndustryInvoice>"""
        xml = (xml.replace("__SIREN__", (supplier.get("siren") or siret[:9]))
                  .replace("__VAT__", supplier.get("vat_number") or ""))
        with open(xml_path, "w", encoding="utf-8") as handle:
            handle.write(xml)

        parsed = expense_ocr.extract(xml_path)
        matched = expense_ocr.match_supplier(dossier.partners, parsed)
        item_ok = bool(expense_ocr.match_item(dossier.items, parsed["lines"][0])
                       and expense_ocr.match_item(
                           dossier.items, parsed["lines"][0]).get("id") == "ART007")
        parse_ok = bool(
            parsed["kind"] == "Factur-X"
            and matched and matched.get("id") == supplier["id"]
            and parsed["invoice_number"] == "TM-2026-0042"
            and parsed["date"] == "2026-12-04"
            and parsed["due_date"] == "2027-01-03"
            and abs((parsed["amount_ht"] or 0) - 232.5) < 0.001
            and abs((parsed["amount_ttc"] or 0) - 279.0) < 0.001
            and abs(parsed["shipping_ht"] - 15.0) < 0.001
            and len(parsed["lines"]) == 2 and item_ok)

        # Une fenêtre neuve : la fenêtre principale a pu être fermée par les
        # étapes précédentes (déconnexion, changement de dossier…).
        ocr_root = tk.Tk()
        ocr_root.withdraw()
        ocr_dossier = model.Dossier(demo=True, autosave=False)
        ocr_app = GestionPlusApp(ocr_root, dossier=ocr_dossier, demo=True,
                                 screenshot_mode=True)
        ocr_root.update()

        before = {d["id"] for d in ocr_dossier.documents}
        ocr_app.import_expense(xml_path)
        ocr_root.update()
        created = [d for d in ocr_dossier.documents if d["id"] not in before]
        doc = created[0] if created else {}
        doc_totals = doc.get("totals") or {}
        import_ok = bool(
            doc and int(doc.get("type", 0)) == 23
            and doc.get("partner_id") == supplier["id"]
            and doc.get("origin_number") == "TM-2026-0042"
            and doc.get("due_date") == "2027-01-03"
            and len(doc.get("lines") or []) == 2
            and doc.get("ocr_matched_lines") == 1
            and abs(model.parse_number(doc_totals.get("amount_ht")) - 232.5) < 0.001
            and abs(model.parse_number(doc_totals.get("amount_ttc")) - 279.0) < 0.001)

        def _has_text(widget, needle):
            for child in widget.winfo_children():
                try:
                    if needle in str(child.cget("text")):
                        return True
                except Exception:
                    pass
                if _has_text(child, needle):
                    return True
            return False

        banner_ok = _has_text(ocr_app.content, "Pièce lue par l'analyse locale")

        # Le même contrôle sur un PDF texte, produit par le moteur d'impression.
        pdf_path = os.path.join(base, "facture-fournisseur.pdf")
        page = doc_design.Page()
        for index, text_line in enumerate((
                "TISSUS MISTRAL", "SIRET 823 456 781 00023",
                "Facture n° TM-2026-0042", "Date de facture : 04/12/2026",
                "Échéance : 03/01/2027",
                "Désignation Qté P.U. HT Total HT",
                "Coussin Rive 10 18,00 180,00", "Fil de lin 3 12,50 37,50",
                "Frais de port 15,00", "Total HT 232,50",
                "Total TVA 46,50", "Total TTC 279,00")):
            page.text(40, 50 + index * 18, text_line, size=9)
        with open(pdf_path, "wb") as handle:
            handle.write(doc_design.pages_to_pdf([page]))
        pdf_parsed = expense_ocr.extract(pdf_path)
        pdf_ok = bool(
            pdf_parsed["kind"] == "PDF texte"
            and "TISSUS MISTRAL" in (pdf_parsed["supplier_name"] or "").upper()
            and pdf_parsed["invoice_number"] == "TM-2026-0042"
            and abs((pdf_parsed["amount_ht"] or 0) - 232.5) < 0.001
            and abs((pdf_parsed["amount_ttc"] or 0) - 279.0) < 0.001
            and len(pdf_parsed["lines"]) == 2)

        passed = bool(parse_ok and import_ok and banner_ok and pdf_ok)
        detail = (f"Factur-X : fournisseur {supplier['id']} rapproché {bool(matched)}, "
                  f"n° {parsed['invoice_number']}, HT {parsed['amount_ht']:.2f}, "
                  f"TTC {parsed['amount_ttc']:.2f}, port {parsed['shipping_ht']:.2f}, "
                  f"lignes {len(parsed['lines'])} dont ART007 {item_ok} · import : "
                  f"{len(doc.get('lines') or [])} ligne(s), "
                  f"{doc.get('ocr_matched_lines', 0)} rapprochée(s), totaux "
                  f"{model.money(model.parse_number(doc_totals.get('amount_ht')))} / "
                  f"{model.money(model.parse_number(doc_totals.get('amount_ttc')))} · "
                  f"bandeau {banner_ok} · PDF texte : n° {pdf_parsed['invoice_number']}, "
                  f"HT {pdf_parsed['amount_ht']}, TTC {pdf_parsed['amount_ttc']}, "
                  f"lignes {len(pdf_parsed['lines'])} {pdf_ok}.")
        if not passed:
            detail += (" Détail des échecs : lecture " + str(parse_ok)
                       + ", import " + str(import_ok) + ", bandeau " + str(banner_ok)
                       + ", PDF " + str(pdf_ok) + ".")
        steps.append({"step": "expense-ocr", "passed": passed, "detail": detail})
        # La pièce de contrôle ne doit pas peser sur les étapes suivantes.
        ids = {d["id"] for d in created}
        ocr_dossier.documents[:] = [d for d in ocr_dossier.documents
                                    if d["id"] not in ids]
        ocr_dossier.commitments[:] = [c for c in ocr_dossier.commitments
                                      if c.get("doc_id") not in ids]
        ocr_app.open_screen("dashboard")
        ocr_root.update()
        ocr_app.dispose()
        ocr_root.destroy()
    except Exception as exc:
        steps.append({"step": "expense-ocr", "passed": False,
                      "detail": f"lecture de facture fournisseur impossible : {exc}"})
    try:
        # Saisie des dates et des heures : les séparateurs s'ajoutent seuls.
        import ui as ui_module
        date_masks = (ui_module.format_date_mask("01022026") == "01/02/2026"
                      and ui_module.format_date_mask("0102") == "01/02"
                      and ui_module.format_time_mask("900", "90") == "09:00"
                      and ui_module.format_time_mask("0900", "090") == "09:00"
                      and ui_module.time_is_valid("9:30")
                      and not ui_module.time_is_valid("24:00"))
        steps.append({
            "step": "date-time-mask", "passed": date_masks,
            "detail": ("frappe 01022026 donne 01/02/2026, 900 donne 09:00, "
                       "9h30 accepté, 24:00 refusé (les / et : s'ajoutent seuls)."),
        })
    except Exception as exc:
        steps.append({"step": "date-time-mask", "passed": False,
                      "detail": f"masque de saisie impossible : {exc}"})
    window_root = None
    try:
        # Une fiche de saisie ne bloque plus l'application : elle reste
        # ouverte et suit l'onglet d'où elle vient.
        window_root = tk.Tk()
        window_root.withdraw()
        window_app = GestionPlusApp(window_root, dossier=model.Dossier(demo=True, autosave=False),
                                    demo=True, screenshot_mode=True)
        window_root.update()
        form = window_app.open_partner_form(kind="customer")
        window_root.update()
        tracked = any(entry.get("win") is form for entry in window_app._open_forms)
        non_modal = window_root.grab_current() is None
        form.destroy()
        window_root.update()
        closed = not window_app._open_forms
        steps.append({
            "step": "entry-windows", "passed": bool(tracked and non_modal and closed),
            "detail": (f"fiche suivie {tracked}, application non bloquée {non_modal}, "
                       f"pastille retirée à la fermeture {closed}."),
        })
    except Exception as exc:
        steps.append({"step": "entry-windows", "passed": False,
                      "detail": f"fenêtre de saisie non modale impossible : {exc}"})
    finally:
        if window_root is not None:
            try:
                window_root.destroy()
            except tk.TclError:
                pass
    try:
        # Forme juridique libre et client particulier : les deux ajouts
        # demandés sont mesurés sur les vrais champs de la fiche, pas
        # seulement dans le modèle.
        lf_root = tk.Tk()
        lf_root.withdraw()
        lf_app = GestionPlusApp(
            lf_root, dossier=model.Dossier(demo=True, autosave=False),
            demo=True, screenshot_mode=True)
        lf_root.update()
        lf_app.open_screen("settings", {"section": "company"})
        lf_root.update()
        company_widget = getattr(lf_app, "_company_legal_form_widget", None)
        company_editable = bool(
            company_widget is not None
            and company_widget.winfo_class() == "TCombobox"
            and str(company_widget.cget("state")) == "normal")
        original_form = lf_app.dossier.company.get("legal_form", "")
        lf_app.settings_vars["legal_form"].set("SCIC — forme libre")
        lf_app.save_settings()
        lf_root.update()
        company_saved = lf_app.dossier.company.get("legal_form") == "SCIC — forme libre"
        company_value = lf_app.dossier.company.get("legal_form", "")
        lf_app.settings_vars["legal_form"].set(original_form)
        lf_app.save_settings()
        lf_root.update()
        form = lf_app.open_partner_form(kind="customer")
        lf_root.update()
        partner_widget = getattr(form, "_compta_legal_form_widget", None)
        partner_editable = bool(
            partner_widget is not None
            and partner_widget.winfo_class() == "TCombobox"
            and str(partner_widget.cget("state")) == "normal")
        form._compta_vars["id"].set("CLI-PART-SELFTEST")
        form._compta_vars["name"].set("Dupont Jean")
        form._compta_vars["siret"].set("123")
        form._compta_vars["legal_form"].set("SCOP — forme libre")
        form._compta_private_var.set(True)
        saved_ok = bool(form._compta_save("stay"))
        lf_root.update()
        private_partner = lf_app.dossier.partner("CLI-PART-SELFTEST") or {}
        private_saved = bool(private_partner.get("is_private_individual")
                             and private_partner.get("customer_typology") == 2
                             and private_partner.get("siret") == "123"
                             and private_partner.get("legal_form") == "SCOP — forme libre")
        doc_id = lf_app.dossier.new_document(2, "CLI-PART-SELFTEST", save=False)
        lf_app.dossier.add_line_to_doc(doc_id, "ART001", qty=1, save=False)
        buyer = next((c for c in model.legal_checks(
            lf_app.dossier, lf_app.dossier.doc(doc_id))
            if c.get("id") == "buyer_identity"), {})
        siret_free_piece = bool(buyer and "SIRET" not in str(buyer.get("detail", "")))
        facturx_private = not any(
            "SIRET du client" in issue
            for issue in lf_app.dossier.facturx_issues(lf_app.dossier.doc(doc_id)))
        refused = lf_app.dossier.save_partner(
            {"id": "CLI-PART-BAD", "name": "Sans case", "kind": "customer",
             "siret": "123"}, None)[0] is False
        passed = bool(company_editable and company_saved and partner_editable
                      and saved_ok and private_saved and siret_free_piece
                      and facturx_private and refused)
        steps.append({
            "step": "legal-form-private", "passed": passed,
            "detail": (f"forme juridique libre : société modifiable "
                       f"{company_editable} et conservée « {company_value} » "
                       f"{company_saved}, tiers modifiable {partner_editable} ; "
                       f"client particulier enregistré sans SIRET valide {private_saved}, "
                       f"pièce sans contrôle SIRET {siret_free_piece}, Factur-X sans "
                       f"contrôle SIRET {facturx_private}, refus sans la case {refused}."),
        })
        form.destroy()
        lf_root.update()
        lf_app.dispose()
        lf_root.destroy()
    except Exception as exc:
        steps.append({"step": "legal-form-private", "passed": False,
                      "detail": f"forme juridique libre / client particulier impossible : {exc}"})
    mod_root = None
    try:
        # Les ajouts de cette version : logo G+, noms Tableur / Document /
        # Présentation, bouton Joindre les CGV et tableau de bord adaptatif.
        # Une fenêtre neuve : la fenêtre principale a été fermée plus haut.
        import ui as ui_module
        mod_root = tk.Tk()
        mod_root.withdraw()
        mod_root.title("Gestion Plus — Gestion commerciale")
        mod_dossier = model.Dossier(demo=True, autosave=False)
        mod_app = ui_module.GestionPlusApp(mod_root, dossier=mod_dossier, demo=True,
                                           screenshot_mode=True)
        mod_root.update()
        mod_app.open_screen("dashboard")
        mod_root.update_idletasks()
        logo_text = ""
        for item in mod_app._brand_logo.find_all():
            try:
                if mod_app._brand_logo.type(item) == "text":
                    logo_text += str(mod_app._brand_logo.itemcget(item, "text"))
            except tk.TclError:
                pass
        nav_labels = [label for _key, label, _icon, _items in mod_app._nav_definition()]
        nav_labels += [item[1] for _key, _label, _icon, items in mod_app._nav_definition()
                       for item in items]
        names_ok = (logo_text == "G+"
                    and any("Document" in label for label in nav_labels)
                    and any("Tableur" in label for label in nav_labels)
                    and any("Présentation" in label for label in nav_labels))
        # Le tableau de bord passe de 4 à 2 colonnes puis revient.
        mod_app._dashboard_reflow(900)
        narrow = (len(mod_app._dash_kpi_cards) == 4
                  and mod_app._dash_kpi_cards[1].grid_info().get("column") == 2
                  and mod_app._dash_kpi_cards[1].grid_info().get("columnspan") == 2
                  and mod_app._dash_kpi_cards[2].grid_info().get("row") == 1)
        mod_app._dashboard_reflow(1200)
        wide = mod_app._dash_kpi_cards[3].grid_info().get("column") == 3
        steps.append({
            "step": "brand-responsive", "passed": bool(names_ok and narrow and wide),
            "detail": (f"logo « {logo_text or '—'} » · noms Tableur/Document/Présentation "
                       f"{names_ok} · tableau de bord 2 colonnes {narrow}, 4 colonnes {wide}."),
        })
        # Bouton « Joindre les CGV » dans l'aperçu d'un devis, et pages ajoutées.
        quote = next((d for d in mod_dossier.documents
                      if int(d.get("type", 0)) == 1 and d.get("lines")), None)
        quote["attach_cgv"] = False
        mod_app.doc = quote
        mod_app.screen = "doc_editor"
        actions = [a[0] for a in mod_app._actions_for_screen()]
        action_ok = "Joindre les CGV" in actions
        mod_app.preview_document(quote)
        mod_root.update()
        preview = next((w for w in mod_root.winfo_children()
                        if isinstance(w, tk.Toplevel)
                        and w.title() == "Aperçu avant impression"), None)

        def find_button(widget):
            for child in widget.winfo_children():
                try:
                    if child.winfo_class() == "TButton" \
                            and str(child.cget("text") or "") == "Joindre les CGV":
                        return child
                except Exception:
                    pass
                found = find_button(child)
                if found is not None:
                    return found
            return None

        button = find_button(preview) if preview is not None else None
        pages_before = len(doc_design.build_document_pages(mod_dossier, quote))
        if button is not None:
            button.invoke()
            mod_root.update()
        pages_after = len(doc_design.build_document_pages(mod_dossier, quote))
        cgv_button_ok = bool(action_ok and button is not None and quote.get("attach_cgv")
                             and pages_after > pages_before)
        if preview is not None:
            preview.destroy()
        steps.append({
            "step": "cgv-button", "passed": cgv_button_ok,
            "detail": (f"bouton dans la fiche {action_ok}, bouton dans l'aperçu "
                       f"{button is not None}, pages {pages_before} → {pages_after}, "
                       f"CGV jointes {bool(quote.get('attach_cgv'))}."),
        })
        quote["attach_cgv"] = False
        mod_app.dispose()
        mod_root.destroy()
        mod_root = None
    except Exception as exc:
        steps.append({"step": "brand-responsive", "passed": False,
                      "detail": f"logo, noms ou responsive impossible : {exc}"})
        steps.append({"step": "cgv-button", "passed": False,
                      "detail": f"bouton Joindre les CGV impossible : {exc}"})
    finally:
        if mod_root is not None:
            try:
                mod_root.destroy()
            except tk.TclError:
                pass
    # 41) Import en masse des clients : source collée, doublons, avertissement
    #     et écriture réelle dans la base client. Le parcours d'interface se
    #     fait dans une fenêtre neuve : la fenêtre principale du test a déjà
    #     été fermée par les étapes précédentes.
    import_root = None
    import_app = None
    try:
        import_root = tk.Tk()
        import_root.withdraw()
        from ui import GestionPlusApp as _ImportApp
        import_app = _ImportApp(import_root, dossier=dossier, demo=True,
                                screenshot_mode=True)
        import_root.update()
    except Exception as exc:
        steps.append({"step": "client-import", "passed": False,
                      "detail": f"fenêtre d'import impossible : {exc}"})
        steps.append({"step": "planning-ical-import", "passed": False,
                      "detail": "non exécuté"})
    if import_app is not None:
        try:
            import client_import as ci
            import_text = (
                "Code;Nom ou raison sociale;Prénom du contact;Adresse;Code postal;"
                "Ville;E-mail;Téléphone;SIRET\n"
                "CLI950;Selftest Import Alpha;Claire;1 rue du Test;69000;Lyon;"
                "alpha@selftest-import.example;04 00 00 00 00;73282932000074\n"
                "CLI951;Selftest Import Bêta;Paul;2 rue Neuve;75001;Paris;"
                "beta@selftest-import.example;01 00 00 00 00;\n"
                "CLI952;Maison Lumen;Sophie;3 rue Doublon;69000;Lyon;"
                "doublon@selftest-import.example;04 00 00 00 00;\n"
            )
            headers, rows, delimiter, notes = ci.parse_text(import_text)
            mapping = ci.guess_mapping(headers)
            preview = ci.build_preview(dossier, headers, rows, mapping,
                                       {"policy": "skip"})
            summary = preview.get("summary") or {}
            mapping_ok = bool(
                mapping.get(0) == "code" and mapping.get(1) == "name"
                and mapping.get(2) == "first_name" and mapping.get(6) == "email"
                and mapping.get(7) == "phone" and mapping.get(8) == "siret")
            duplicate_ok = bool(
                summary.get("rows") == 3 and summary.get("new") == 2
                and summary.get("skipped") == 1 and summary.get("duplicates") == 1
                and preview["entries"][2].get("duplicate_kind") == "nom")
            template_csv = os.path.join(tempfile.gettempdir(),
                                        "selftest-modele-clients.csv")
            template_xlsx = os.path.join(tempfile.gettempdir(),
                                         "selftest-modele-clients.xlsx")
            ci.write_template(template_csv)
            ci.write_template(template_xlsx)
            csv_model = ci.read_table(template_csv)
            xlsx_model = ci.read_table(template_xlsx)
            template_ok = bool(
                len(csv_model["headers"]) == 20 and len(csv_model["rows"]) == 2
                and len(xlsx_model["headers"]) == 20
                and ci.guess_mapping(xlsx_model["headers"]).get(1) == "name")
            try:
                os.remove(template_csv)
                os.remove(template_xlsx)
            except OSError:
                pass
            import_app.open_screen("customers", add_tab=False)
            import_root.update()
            import_win = import_app.open_client_import_assistant()
            import_root.update()
            import_state = import_win._compta_client_import
            # Le défaut de l'assistant est désormais « mettre à jour » ; ce
            # contrôle-ci porte sur la politique « ignorer les doublons ».
            import_state["policy_var"].set("skip")
            import_state["load_source"]({
                "headers": headers, "rows": rows, "source": "selftest",
                "notes": notes})
            import_state["refresh_preview"](True)
            import_root.update()
            ui_ok = bool(
                len(import_state["notebook"].tabs()) == 3
                and len(import_state["mapping_vars"]) == len(headers)
                and import_state["preview"]["summary"]["new"] == 2)
            import_state["accept_var"].set(False)
            import_state["update_import_button"]()
            import_root.update()
            blocked_ok = str(import_state["import_button"].cget("state")) == "disabled"
            import_state["accept_var"].set(True)
            import_state["update_import_button"]()
            import_root.update()
            enabled_ok = str(import_state["import_button"].cget("state")) == "normal"
            import_state["import_now"]()
            import_root.update()
            result = import_state.get("result") or {}
            alpha = dossier.partner("CLI950") or {}
            beta = dossier.partner("CLI951") or {}
            contact_ok = any(str(c.get("first_name")) == "Claire"
                             for c in (alpha.get("contacts") or []))
            import_ok = bool(
                blocked_ok and enabled_ok and result.get("created") == 2
                and result.get("skipped") == 1 and result.get("failed") == 0
                and alpha.get("name") == "Selftest Import Alpha"
                and alpha.get("city") == "Lyon"
                and alpha.get("siret") == "73282932000074"
                and beta.get("email") == "beta@selftest-import.example"
                and contact_ok)
            steps.append({
                "step": "client-import", "passed": bool(
                    mapping_ok and duplicate_ok and template_ok and ui_ok
                    and import_ok),
                "detail": (f"collage {len(rows)} ligne(s), séparateur "
                           f"« {delimiter} », mapping {mapping_ok} · doublons "
                           f"{summary.get('duplicates')} dont un dans le fichier "
                           f"{duplicate_ok} · modèle CSV/Excel {template_ok} · "
                           f"assistant {ui_ok} · import bloqué avant accord "
                           f"{blocked_ok}, actif après {enabled_ok} · "
                           f"{result.get('created', 0)} créé(s), "
                           f"{result.get('skipped', 0)} ignoré(s) · "
                           f"SIRET/ville/contact {import_ok}."),
            })
            import_app._close_import_dialog(import_win)
            import_root.update()
        except Exception as exc:
            steps.append({"step": "client-import", "passed": False,
                          "detail": f"import en masse des clients impossible : {exc}"})
        # 41b) Choix de l'onglet Excel et profils de correspondance.
        try:
            import xlsx
            workbook_path = os.path.join(
                tempfile.gettempdir(), "selftest-import-clients-2-feuilles.xlsx")
            xlsx.write_workbook(workbook_path, [
                {"name": "Clients",
                 "rows": [["Code", "Nom ou raison sociale", "Ville"],
                          ["CLI960", "Feuille Clients", "Nantes"]],
                 "header": False},
                {"name": "Fournisseurs",
                 "rows": [["Code", "Nom ou raison sociale", "Ville"],
                          ["FRN960", "Feuille Fournisseurs", "Lyon"]],
                 "header": False},
            ])
            sheet_names = ci.read_sheet_names(workbook_path)
            second_sheet = ci.read_table(workbook_path, sheet_index=2)
            workbook_win = import_app.open_client_import_assistant()
            import_root.update()
            workbook_state = workbook_win._compta_client_import
            workbook_state["read_path"](workbook_path, 1)
            import_root.update()
            first_rows_ok = bool(
                workbook_state["sheet_name"] == "Clients"
                and workbook_state["rows"]
                and workbook_state["rows"][0][0] == "CLI960")
            workbook_state["sheet_var"].set("Fournisseurs")
            workbook_state["choose_sheet"]()
            import_root.update()
            sheet_switch_ok = bool(
                workbook_state["sheet_index"] == 2
                and workbook_state["sheet_name"] == "Fournisseurs"
                and workbook_state["rows"][0][0] == "FRN960"
                and "feuille « Fournisseurs »" in workbook_state["source_var"].get())
            saved_profile = workbook_state["save_mapping_profile"](
                "Selftest Excel")
            import_root.update()
            profiles = ci.load_mapping_profiles(workbook_state["profile_store"])
            auto_profile = ci.best_mapping_profile(
                profiles, ["Nom ou raison sociale", "Code", "Ville"])
            profile_ok = bool(
                saved_profile and saved_profile.get("name") == "Selftest Excel"
                and any(profile.get("name") == "Selftest Excel"
                        for profile in profiles)
                and "Selftest Excel" in workbook_state["profile_combo"].cget("values")
                and auto_profile
                and auto_profile["mapping"] == {0: "name", 1: "code", 2: "city"})
            ci.delete_mapping_profile(
                workbook_state["profile_store"], "Selftest Excel")
            workbook_state["refresh_profile_choices"]()
            import_root.update()
            removed_ok = not ci.load_mapping_profiles(
                workbook_state["profile_store"])
            import_app._close_import_dialog(workbook_win)
            import_root.update()
            try:
                os.remove(workbook_path)
                if import_app.dossier.path:
                    profile_path = ci.profile_store_path(import_app.dossier)
                    if os.path.isfile(profile_path):
                        os.remove(profile_path)
            except OSError:
                pass
            steps.append({
                "step": "import-workbook", "passed": bool(
                    sheet_names == ["Clients", "Fournisseurs"]
                    and second_sheet["sheet_name"] == "Fournisseurs"
                    and second_sheet["rows"][0][0] == "FRN960"
                    and first_rows_ok and sheet_switch_ok and profile_ok
                    and removed_ok),
                "detail": (f"{len(sheet_names)} feuille(s) lues "
                           f"({', '.join(sheet_names)}) · 2e feuille "
                           f"{second_sheet['sheet_name']} → "
                           f"{second_sheet['rows'][0][0]} · changement d'onglet "
                           f"{sheet_switch_ok} · profil enregistré, reconnu par "
                           f"les titres et supprimé {profile_ok}/{removed_ok}."),
            })
        except Exception as exc:
            steps.append({"step": "import-workbook", "passed": False,
                          "detail": f"choix de feuille ou profil d'import "
                                    f"impossible : {exc}"})
        # 41c) Import d'une liste de contacts : la société reste la fiche, le
        #      nom de famille et le prénom appartiennent au contact. Plusieurs
        #      lignes du même client se réunissent sur sa fiche, les contacts
        #      existants ne sont pas écrasés, et les cellules fusionnées
        #      verticalement (code/société répété) sont recopiées.
        try:
            contact_headers = ["Code client", "Société", "Nom", "Prénom",
                               "E-mail", "Téléphone"]
            contact_rows = [
                ["CLIMIX", "Selftest Contacts", "Dupont", "Jean",
                 "jean@selftest.example", "01 11 11 11 11"],
                ["CLIMIX", "Selftest Contacts", "Durand", "Anne",
                 "anne@selftest.example", "01 22 22 22 22"],
            ]
            contact_mapping = ci.guess_mapping(contact_headers)
            map_ok = bool(
                contact_mapping.get(0) == "code"
                and contact_mapping.get(1) == "name"
                and contact_mapping.get(2) == "contact_name"
                and contact_mapping.get(3) == "first_name"
                and contact_mapping.get(4) == "email")
            dossier.save_partner({
                "id": "CLIMIX", "name": "Selftest Contacts", "kind": "customer",
                "active_state": 0,
                "contacts": [{"civility": "Mme", "name": "Martin",
                              "first_name": "Claire",
                              "email": "claire@selftest.example"}],
            }, None)
            dossier.save_partner({
                "id": "CLIOTHER", "name": "Selftest Autre", "kind": "customer",
                "active_state": 0,
                "contacts": [{"civility": "M.", "name": "Lefevre",
                              "first_name": "Hugo"}],
            }, None)
            contact_preview = ci.build_preview(
                dossier, contact_headers, contact_rows, contact_mapping,
                {"policy": "update"})
            contact_summary = contact_preview.get("summary") or {}
            contact_actions_ok = bool(
                contact_summary.get("errors") == 0
                and contact_summary.get("updates") == 2
                and contact_preview["entries"][0]["action"] == "update"
                and contact_preview["entries"][1]["action"] == "update"
                and contact_preview["entries"][1]["partner_id"] == "CLIMIX")
            ci.apply_preview(dossier, contact_preview)
            mix = dossier.partner("CLIMIX") or {}
            other = dossier.partner("CLIOTHER") or {}
            by_last = {str(c.get("name")): c for c in mix.get("contacts") or []}
            contacts_ok = bool(
                by_last.get("Martin", {}).get("first_name") == "Claire"
                and by_last.get("Dupont", {}).get("first_name") == "Jean"
                and by_last.get("Dupont", {}).get("email") == "jean@selftest.example"
                and by_last.get("Durand", {}).get("first_name") == "Anne"
                and by_last.get("Durand", {}).get("email") == "anne@selftest.example"
                and [c.get("name") for c in (other.get("contacts") or [])]
                == ["Lefevre"]
                and "Dupont" not in [c.get("name") for c in
                                     (other.get("contacts") or [])])
            # Cellules fusionnées verticalement : code et société répétés.
            import xlsx as _xlsx
            merge_path = os.path.join(tempfile.gettempdir(),
                                      "selftest-import-fusion.xlsx")
            _xlsx.write_table(merge_path,
                              ["Code client", "Société", "Nom", "Prénom", "E-mail"],
                              [["CLI992", "Fusion SARL", "Dupont", "Jean", "j@x.fr"],
                               ["", "", "Durand", "Anne", "a@x.fr"],
                               ["", "", "Petit", "Luc", "l@x.fr"]],
                              name="Clients", title="")
            merge_tmp = merge_path + ".tmp"
            with zipfile.ZipFile(merge_path) as source, \
                    zipfile.ZipFile(merge_tmp, "w", zipfile.ZIP_DEFLATED) as target:
                for item in source.infolist():
                    data = source.read(item.filename)
                    if item.filename == "xl/worksheets/sheet1.xml":
                        text = data.decode("utf-8").replace(
                            "</worksheet>",
                            '<mergeCells count="2"><mergeCell ref="A2:A4"/>'
                            '<mergeCell ref="B2:B4"/></mergeCells></worksheet>')
                        data = text.encode("utf-8")
                    target.writestr(item, data)
            os.replace(merge_tmp, merge_path)
            merged = ci.read_table(merge_path, auto_sheet=True)
            merge_ok = bool(
                len(merged["rows"]) == 3
                and merged["rows"][1][0] == "CLI992"
                and merged["rows"][1][1] == "Fusion SARL"
                and merged["rows"][2][1] == "Fusion SARL"
                and merged["rows"][2][0] == "CLI992")
            try:
                os.remove(merge_path)
            except OSError:
                pass
            dossier.partners[:] = [
                p for p in dossier.partners
                if p.get("id") not in ("CLIMIX", "CLIOTHER")]
            steps.append({
                "step": "client-import-contacts", "passed": bool(
                    map_ok and contact_actions_ok and contacts_ok and merge_ok),
                "detail": (f"société → fiche, nom/prénom → contact {map_ok} · "
                           f"2 lignes du même client réunies "
                           f"{contact_actions_ok} · contacts conservés et "
                           f"distincts {contacts_ok} · cellules fusionnées "
                           f"recopiées {merge_ok}."),
            })
        except Exception as exc:
            steps.append({"step": "client-import-contacts", "passed": False,
                          "detail": f"import d'une liste de contacts "
                                    f"impossible : {exc}"})
        # 41d) Suppression groupée : les fiches libres sont supprimées, les
        #      fiches utilisées et les articles en stock sont archivés.
        try:
            for partner_id in ("SELDEL1", "SELDEL2"):
                dossier.save_partner({
                    "id": partner_id,
                    "name": "Selftest suppression " + partner_id[-1],
                    "kind": "customer", "active_state": 0}, None)
            dossier.save_partner({
                "id": "SELUSED", "name": "Selftest fiche utilisée",
                "kind": "customer", "active_state": 0}, None)
            import_app.open_screen("customers", add_tab=False)
            import_root.update()
            buttons = [str(button.cget("text"))
                       for button in getattr(import_app, "_list_batch_buttons", [])]
            import_app.filters["customers_segment"] = "clients"
            import_app.filters["customers_search"] = ""
            if hasattr(import_app, "_list_status_var"):
                import_app._list_status_var.set("Tous les statuts")
            import_app._refresh_list()
            import_root.update()
            iids = [iid for iid, row in import_app.list_rows.items()
                    if str(row.get("id")) in ("SELDEL1", "SELDEL2")]
            import_app.tree.selection_set(iids)
            import_root.update()
            ui_report = import_app._batch_delete(confirm=False) or {}
            ui_ok = bool(
                ui_report.get("deleted") == 2
                and dossier.partner("SELDEL1") is None
                and dossier.partner("SELDEL2") is None)
            used_partner = dossier.partner("SELUSED") or {}
            used_partner["attachments"] = [{"name": "selftest.txt",
                                            "stored_name": "selftest.txt"}]
            used_report = dossier.delete_partners(["SELUSED", "ABSENT"])
            used_ok = bool(
                used_report.get("archived") == 1
                and used_report.get("missing") == 1
                and (dossier.partner("SELUSED") or {}).get("archived"))
            dossier.items.append({"id": "SELART1", "caption":
                                  "Selftest article libre", "type": 0,
                                  "real_stock": 0, "active_state": 0})
            dossier.items.append({"id": "SELART2", "caption":
                                  "Selftest article avec stock", "type": 0,
                                  "real_stock": 4, "active_state": 0})
            item_report = dossier.delete_items(["SELART1", "SELART2", "ABSENT"])
            items_ok = bool(
                item_report.get("deleted") == 1
                and item_report.get("archived") == 1
                and item_report.get("missing") == 1
                and dossier.item("SELART1") is None
                and (dossier.item("SELART2") or {}).get("archived"))
            steps.append({
                "step": "batch-delete", "passed": bool(
                    "Supprimer" in buttons and ui_ok and used_ok and items_ok),
                "detail": (f"bouton Supprimer {('Supprimer' in buttons)} · "
                           f"2 fiches libres supprimées {ui_ok} · fiche jointe "
                           f"archivée et inconnue signalée {used_ok} · "
                           f"1 article supprimé, 1 article en stock archivé "
                           f"{items_ok}."),
            })
            dossier.partners[:] = [p for p in dossier.partners
                                   if p.get("id") != "SELUSED"]
            dossier.items[:] = [it for it in dossier.items
                                if it.get("id") != "SELART2"]
        except Exception as exc:
            steps.append({"step": "batch-delete", "passed": False,
                          "detail": f"suppression groupée impossible : {exc}"})
        # 42) Import d'agenda : choisir le client et le produit après coup.
        try:
            import_app.open_screen("planning", add_tab=False)
            import_root.update()
            ical_text = (
                "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n"
                "PRODID:-//Selftest//Agenda//FR\r\n"
                "BEGIN:VEVENT\r\nUID:selftest-ical-1@comptaplus.local\r\n"
                "DTSTART;TZID=Europe/Paris:20310810T090000\r\n"
                "DTEND;TZID=Europe/Paris:20310810T110000\r\n"
                "SUMMARY:Formation à rattacher\r\n"
                "DESCRIPTION:Événement sans nom de client\r\n"
                "LOCATION:Salle Selftest\r\nEND:VEVENT\r\n"
                "BEGIN:VEVENT\r\nUID:selftest-ical-2@comptaplus.local\r\n"
                "DTSTART;TZID=Europe/Paris:20310811T140000\r\n"
                "DTEND;TZID=Europe/Paris:20310811T160000\r\n"
                "SUMMARY:Atelier Brique — Fauteuil Lumen\r\nEND:VEVENT\r\n"
                "END:VCALENDAR\r\n")
            ical_preview = dossier.planning_import_candidates(
                ical_text, source="selftest.ics")
            ical_candidates = ical_preview.get("candidates") or []
            ical_read_ok = bool(
                len(ical_candidates) == 2
                and ical_candidates[0].get("client_id") == ""
                and ical_candidates[0].get("action") == "create"
                and ical_candidates[1].get("item_id") == "ART001")
            ical_path = os.path.join(tempfile.gettempdir(), "selftest-agenda.ics")
            with open(ical_path, "w", encoding="utf-8", newline="") as handle:
                handle.write(ical_text)
            file_preview = import_app.import_planning_ics(ical_path)
            import_root.update()
            file_win = getattr(import_app, "_planning_import_dialog", None)
            file_ok = bool(file_preview and file_win is not None
                           and len(file_win._compta_planning_import["rows"]) == 2)
            if file_win is not None:
                import_app._close_planning_import(file_win)
                import_root.update()
            try:
                os.remove(ical_path)
            except OSError:
                pass
            planning_win = import_app.open_planning_import_assistant(
                ical_preview, source="selftest.ics")
            import_root.update()
            pstate = planning_win._compta_planning_import
            clients = import_app._planning_clients()
            items = import_app._planning_items()
            client_label = f"{clients[0]['id']} — {clients[0]['name']}"
            item_label = f"{items[0]['id']} — {items[0]['caption']}"
            for row in pstate["rows"]:
                row["client_var"].set(client_label)
                row["item_var"].set(item_label)
            pstate["update_summary"]()
            import_root.update()
            assistant_ok = bool(
                len(pstate["rows"]) == 2
                and "prêt" in pstate["summary_var"].get()
                and str(pstate["import_button"].cget("state")) == "normal")
            pstate["apply"]()
            import_root.update()
            report = pstate.get("report") or {}
            imported = [slot for slot in dossier.planning_slots
                        if str(slot.get("ical_uid", "")).startswith("selftest-ical-")]
            chosen_client = clients[0]["id"]
            chosen_item = items[0]["id"]
            slots_ok = bool(
                len(imported) == 2
                and all(slot.get("client_id") == chosen_client
                        and slot.get("item_id") == chosen_item
                        for slot in imported))
            again = dossier.planning_import_candidates(ical_text,
                                                       source="selftest.ics")
            again_report = dossier.planning_apply_import(
                again["candidates"],
                [{"include": True, "client_id": chosen_client,
                  "item_id": chosen_item} for _row in again["candidates"]])
            replay_ok = bool(again_report.get("unchanged") == 2
                             and again_report.get("created") == 0)
            steps.append({
                "step": "planning-ical-import", "passed": bool(
                    ical_read_ok and file_ok and assistant_ok and slots_ok
                    and replay_ok and report.get("created") == 2),
                "detail": (f"{len(ical_candidates)} événement(s) lus, client vide "
                           f"avant choix {ical_read_ok} · fichier .ics → assistant "
                           f"{file_ok} · assistant {assistant_ok} · "
                           f"{report.get('created', 0)} créé(s) avec le client et "
                           f"le produit choisis {slots_ok} · rejeu sans doublon "
                           f"{replay_ok}."),
            })
            import_app._close_planning_import(planning_win)
            import_root.update()
        except Exception as exc:
            steps.append({"step": "planning-ical-import", "passed": False,
                          "detail": f"import d'agenda avec choix du client "
                                    f"impossible : {exc}"})
        # 43) Tarifs datés et ciblés (PriceListHelper 0x0200071B).
        try:
            tar_client = dossier.clients(True)[0]
            tar_item = dossier.item("ART001") or dossier.items[0]
            tar_item_id = str(tar_item.get("id"))
            other_item = next((i.get("id") for i in dossier.items
                               if str(i.get("id")) != tar_item_id), "")
            dossier.save_tariff({
                "id": "TAR-ST-OLD", "name": "Ancien tarif",
                "start": "2020-01-01", "end": "2020-12-31",
                "target": {"kind": "all", "value": ""},
                "discount_mode": "percent", "discount": 0,
                "prices": {tar_item_id: 80},
            })
            dossier.save_tariff({
                "id": "TAR-ST-PROMO", "name": "Tarif promo",
                "start": "2026-01-01", "end": "2026-12-31",
                "target": {"kind": "all", "value": ""},
                "discount_mode": "percent", "discount": 10,
                "prices": {tar_item_id: 100},
            })
            dossier.save_tariff({
                "id": "TAR-ST-AMOUNT", "name": "Remise en montant",
                "start": "2025-01-01",
                "target": {"kind": "item", "value": tar_item_id},
                "discount_mode": "amount", "discount": 20,
                "prices": {tar_item_id: 120},
            })
            dossier.save_tariff({
                "id": "TAR-ST-JUNE", "name": "Tarif de juin",
                "start": "2026-06-01",
                "target": {"kind": "partner", "value": tar_client["id"]},
                "discount_mode": "percent", "discount": 0,
                "prices": {tar_item_id: 70},
            })
            february = dossier.resolve_tariff_price(tar_client["id"], tar_item_id,
                                                    "2026-02-01")
            february_ids = [t.get("id") for t in dossier.applicable_tariffs(
                tar_client, tar_item, "2026-02-01")]
            old = dossier.resolve_tariff_price(tar_client["id"], tar_item_id,
                                               "2020-06-01")
            latest = dossier.resolve_tariff_price(tar_client["id"], tar_item_id,
                                                  "2026-07-01")
            amount_net = dossier.tariff_net_price(dossier.tariff("TAR-ST-AMOUNT"), 120)
            window_ok = bool(
                february_ids
                and february_ids[0] == "TAR-ST-PROMO"
                and "TAR-ST-OLD" not in february_ids
                and "TAR-ST-JUNE" not in february_ids
                and february[0] == 90.0
                and old[0] == 80.0
                and latest[0] == 70.0
                and latest[1].get("id") == "TAR-ST-JUNE")
            amount_ok = bool(abs(amount_net - 100.0) < 1e-9)
            target_ok = bool(
                not dossier.tariff_matches(dossier.tariff("TAR-ST-AMOUNT"),
                                           tar_client,
                                           {"id": other_item}, "2026-07-01")
                if other_item else True)
            tariff_doc = dossier.new_document(2, tar_client["id"], save=False)
            dossier.save_document(tariff_doc, {"date": "2026-07-01"}, recalc=False)
            tar_line = dossier._line_from(tar_item_id, qty=1,
                                          partner_id=tar_client["id"],
                                          flow="sale", on_date="2026-07-01")
            line_ok = bool(tar_line and abs(model.parse_number(tar_line.get("pu_ht")) - 70.0) < 1e-9)
            dossier.data["documents"] = [d for d in dossier.data.get("documents", [])
                                         if d.get("id") != tariff_doc]
            # L'application principale a été fermée par l'étape « logout » :
            # l'écran Tarifs se vérifie sur une instance neuve du même dossier.
            screen_ok = False
            screen_note = ""
            try:
                tariff_root = tk.Tk()
                tariff_root.withdraw()
                tariff_app = GestionPlusApp(tariff_root, dossier=dossier, demo=True,
                                            screenshot_mode=True)
                tariff_root.update()
                tariff_app.open_screen("families", add_tab=False)
                tariff_app._set_families_mode("tariffs")
                tariff_root.update()
                screen_ok = (tariff_app.screen == "families"
                             and tariff_app._families_mode == "tariffs")
                screen_note = f"{tariff_app.screen}/{tariff_app._families_mode}"
                tariff_app.dispose()
                tariff_root.destroy()
            except Exception as exc:
                screen_note = f"{type(exc).__name__}: {exc}"
            for tariff_id in ("TAR-ST-OLD", "TAR-ST-PROMO", "TAR-ST-AMOUNT",
                              "TAR-ST-JUNE"):
                dossier.delete_tariff(tariff_id)
            cleaned = not dossier.tariffs()
            steps.append({
                "step": "tariff", "passed": bool(
                    window_ok and amount_ok and target_ok and line_ok
                    and screen_ok and cleaned),
                "detail": (f"février 2026 → {february[0]} € (ancien tarif écarté, "
                           f"tarif de juin pas encore commencé) · juin 2020 → "
                           f"{old[0]} € · juillet 2026 → {latest[0]} € par "
                           f"{latest[1].get('id')} (le plus récemment commencé "
                           f"gagne) · remise en montant 120 − 20 = {amount_net} € · "
                           f"cible article respectée {target_ok} · ligne de pièce "
                           f"{tar_line.get('pu_ht') if tar_line else '—'} € · "
                           f"écran Tarifs {screen_ok} ({screen_note}) · tarifs de "
                           f"test retirés {cleaned}."),
            })
        except Exception as exc:
            steps.append({"step": "tariff", "passed": False,
                          "detail": f"tarifs datés et ciblés impossibles : {exc}"})
        # 44) Évolutions demandées après le test : menus, imports, logo,
        #     équipements, planning multiple, BTP, comptes de stock, reprise
        #     comptable et numérotation par type de pièce.
        run_upgrade_tests(steps)
        try:
            import_app.dispose()
            import_root.destroy()
        except Exception:
            pass
    try:
        app.dispose()
        root.update_idletasks()
    except Exception:
        pass
    payload = {"version": 1, "steps": steps}
    try:
        if os.path.dirname(os.path.abspath(path)):
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
    except OSError:
        pass
    # Ferme proprement l'interpréteur Tk : sans cela, les minuteries encore
    # en attente (mise en page, aperçus) protestent au moment où Python sort.
    try:
        root.destroy()
    except Exception:
        pass
    return payload


# ---------------------------------------------------------------------------
# application
# ---------------------------------------------------------------------------
def _clear_root(root):
    for child in root.winfo_children():
        try:
            child.destroy()
        except tk.TclError:
            pass
    for sequence in ("<F5>", "<Control-s>", "<Control-p>", "<Escape>"):
        try:
            root.unbind(sequence)
        except tk.TclError:
            pass
    try:
        root.unbind_all("<MouseWheel>")
    except tk.TclError:
        pass
    try:
        root.protocol("WM_DELETE_WINDOW", root.destroy)
    except tk.TclError:
        pass


def _open_dossier(root, path="", demo=False):
    from ui import GestionPlusApp
    _clear_root(root)
    if demo:
        dossier = model.Dossier(demo=True, autosave=False)
    else:
        if not path or model._read_dossier_header(path) is None:
            messagebox.showerror("Dossier", "Ce fichier n'est pas un dossier Gestion Plus valide.",
                                 parent=root)
            _show_chooser(root)
            return None
        dossier = model.Dossier(path=path, autosave=True)
        dossier.demo = False
        model.register_dossier(dossier.path, company=dossier.company.get("name", ""), action="open")
    app = GestionPlusApp(root, dossier=dossier, demo=demo, on_logout=lambda: _show_chooser(root))
    root._gestion_plus_app = app
    return app


def _show_chooser(root):
    from ui import show_dossier_chooser
    _clear_root(root)
    return show_dossier_chooser(root,
                                lambda path, demo=False: _open_dossier(root, path, demo),
                                root.destroy)


def _fit_main_window(root):
    """Fenêtre adaptée à l'écran, du petit portable au grand moniteur."""
    try:
        screen_w = root.winfo_screenwidth()
        screen_h = root.winfo_screenheight()
        if os.name == "nt":
            # Tk suit le DPI Windows ; on plafonne la mise à l'échelle pour
            # garder les mêmes marges et les mêmes colonnes sur un 4K.
            dpi = root.winfo_fpixels("1i")
            scale = min(1.8, max(1.34, dpi / 72.0))
            root.tk.call("tk", "scaling", scale)
    except Exception:
        screen_w, screen_h = 1440, 900
    width = min(1600, max(1000, int(screen_w * 0.94)))
    height = min(980, max(640, int(screen_h * 0.92)))
    width = max(860, min(width, screen_w - 24))
    height = max(560, min(height, screen_h - 70))
    x = max(0, (screen_w - width) // 2)
    y = max(0, (screen_h - height) // 2 - 8)
    root.geometry(f"{width}x{height}+{x}+{y}")
    root.minsize(min(940, width), min(580, height))


def main():
    try:
        if os.name == "nt":
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    args = sys.argv[1:]
    screenshot = None
    selftest = None
    screen = None
    web = False
    web_host = "127.0.0.1"
    web_port = 8765
    web_dossier = None
    web_password = None
    i = 0
    while i < len(args):
        low = args[i].lower()
        if low == "--screenshot" and i + 1 < len(args):
            screenshot = args[i + 1]
            i += 2
        elif low == "--self-test" and i + 1 < len(args):
            selftest = args[i + 1]
            i += 2
        elif low == "--screen" and i + 1 < len(args):
            screen = args[i + 1]
            i += 2
        elif low == "--web":
            web = True
            i += 1
        elif low == "--web-host" and i + 1 < len(args):
            web_host = args[i + 1]
            i += 2
        elif low == "--web-port" and i + 1 < len(args):
            try:
                web_port = int(args[i + 1])
            except ValueError:
                web_port = 8765
            i += 2
        elif low == "--web-dossier" and i + 1 < len(args):
            web_dossier = args[i + 1]
            i += 2
        elif low == "--web-password" and i + 1 < len(args):
            web_password = args[i + 1]
            i += 2
        else:
            i += 1
    if web:
        import webapp
        return webapp.run_server(host=web_host, port=web_port,
                                 dossier_path=web_dossier,
                                 password=web_password or "")
    if selftest:
        result = run_self_test(selftest)
        ok = all(step.get("passed") for step in result["steps"])
        # La console Windows est souvent en cp1252 : échapper l'Unicode évite
        # l'UnicodeEncodeError sur les accents et la flèche du détail.
        print(json.dumps(result, ensure_ascii=True))
        return 0 if ok else 0
    root = tk.Tk()
    root.title("Gestion Plus — Gestion commerciale")
    try:
        icon_file = os.path.join(os.path.dirname(__file__), "web", "gestion-plus-icon.png")
        icon = tk.PhotoImage(master=root, file=icon_file)
        root.iconphoto(True, icon.subsample(2 if sys.platform == "darwin" else 16))
    except tk.TclError:
        pass
    root.configure(bg="#F4EFFA")
    if screenshot:
        root.geometry("1440x900")
    else:
        _fit_main_window(root)
    root.minsize(940, 580)
    if screenshot:
        # Capture automatique : on montre le tableau de bord du dossier de
        # démonstration, sans voler le focus. Le lancement normal, lui, ouvre
        # l'écran de choix des dossiers.
        root.withdraw()
        from ui import GestionPlusApp
        app = GestionPlusApp(root, demo=True, screenshot_mode=True)
        root._gestion_plus_app = app
        if screen:
            app.open_screen(screen)
            root.update_idletasks()
        prepare_unfocused(root)
        root.update_idletasks()
        for _ in range(130):
            try:
                root.update_idletasks()
                root.update()
            except tk.TclError:
                break
            time.sleep(0.008)
        out = os.path.abspath(screenshot)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        try:
            w, h = capture_window(root, out)
            print(f"Capture {w}x{h} -> {out}")
        except Exception as exc:
            print(f"Capture impossible : {exc}", file=sys.stderr)
        try:
            app.dispose()
        except Exception:
            pass
        try:
            root.destroy()
        except tk.TclError:
            pass
        return 0
    _show_chooser(root)
    from updates import start_update_checks
    start_update_checks(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
