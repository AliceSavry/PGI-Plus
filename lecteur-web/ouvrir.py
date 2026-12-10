#!/usr/bin/env python3
"""Démarre le lecteur sur cette machine, dans un répertoire local explicite."""
import argparse, sys
from pathlib import Path
from subprocess import call
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("dossier_local", type=Path)
parser.add_argument("--port", type=int, default=8795)
args=parser.parse_args()
racine=Path(__file__).resolve().parents[1]
raise SystemExit(call([sys.executable,str(racine/"solution_plus.py"),"monoposte",
                       "--dossier-donnees",str(args.dossier_local),"--port",str(args.port)]))
