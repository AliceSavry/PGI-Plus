#!/usr/bin/env python3
"""Risk Plus — desktop quality & risk self-assessment.

Usage:
    python main.py
    python main.py --screenshot output.png
"""

from __future__ import annotations

import os
import sys

import runtime_paths

sys.path.insert(0, runtime_paths.BUNDLE_DIR)
runtime_paths.ensure_ready()


def _report_crash(exc_type, exc_value, exc_tb):
    """In the windowed executable, show a readable message instead of dying silently."""
    import traceback

    text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    try:
        folder = runtime_paths.home_directory()
        with open(os.path.join(folder, "risk_plus_erreur.txt"), "w", encoding="utf-8") as handle:
            handle.write(text)
    except OSError:
        folder = ""
    try:
        import ctypes

        message = (
            "Risk Plus n'a pas pu démarrer.\n\n"
            + str(exc_value)
            + "\n\nDétail enregistré"
            + (f" dans : {folder}" if folder else "")
        )
        ctypes.windll.user32.MessageBoxW(None, message, "Risk Plus", 0x10)
    except Exception:
        pass


def main():
    screenshot = None
    start_page = None
    duerp_tab = None
    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--screenshot":
            if i + 1 >= len(args):
                print("Usage: python main.py --screenshot <fichier.png>", file=sys.stderr)
                return 2
            screenshot = args[i + 1]
            i += 1
        elif args[i] == "--page":
            if i + 1 >= len(args):
                print("Usage: python main.py --page <dashboard|dossiers|duerp|...>", file=sys.stderr)
                return 2
            start_page = args[i + 1]
            i += 1
        elif args[i] == "--duerp-tab":
            if i + 1 >= len(args):
                print("Usage: python main.py --duerp-tab <overview|evaluation|actions|compliance>", file=sys.stderr)
                return 2
            duerp_tab = args[i + 1]
            i += 1
        elif args[i] in ("-h", "--help"):
            print("Risk Plus — diagnostic qualité, risques et DUERP")
            print("Usage: python main.py [--screenshot <fichier.png>] [--page <écran>]")
            return 0
        i += 1

    import ui

    ui.run(screenshot, start_page, duerp_tab)
    return 0


if __name__ == "__main__":
    if runtime_paths.IS_INSTALLED or runtime_paths.IS_FROZEN:
        sys.excepthook = _report_crash
    raise SystemExit(main())
