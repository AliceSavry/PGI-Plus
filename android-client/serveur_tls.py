#!/usr/bin/env python3
"""Démarre Solution Plus avec TLS et authentification, sur un réseau de confiance."""
import argparse
import getpass
import ipaddress
import os
from pathlib import Path
import re
import ssl
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", type=Path, default=Path(__file__).resolve().parents[1],
                        help="Racine des sources/install de Solution Plus V2")
    parser.add_argument("--adresse", required=True, type=ipaddress.IPv4Address,
                        help="IPv4 privée du poste sur le réseau maîtrisé ou VPN")
    parser.add_argument("--nom-hote", required=True, help="Nom DNS figurant dans le certificat")
    parser.add_argument("--port", type=int, default=8443)
    parser.add_argument("--certificat", required=True, type=Path, help="Chaîne publique PEM")
    parser.add_argument("--cle", required=True, type=Path, help="Clé privée PEM, ne pas partager")
    parser.add_argument("--dossier-donnees", required=True, type=Path, help="Répertoire local des données")
    args = parser.parse_args()
    address = args.adresse
    name = args.nom_hote.lower()
    private_networks = tuple(map(ipaddress.IPv4Network, (
        "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "127.0.0.0/8"
    )))
    if not any(address in network for network in private_networks):
        parser.error("Une adresse privée précise est requise, pas une adresse publique ni 0.0.0.0.")
    if not (1 <= args.port <= 65535):
        parser.error("Port invalide.")
    labels = name.split(".")
    if len(labels) < 2 or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                                  for label in labels) or len(name) > 253:
        parser.error("Utilisez le nom DNS complet du certificat, sans schéma ni port.")
    suite = args.suite.resolve()
    if not (suite/"solution_plus.py").is_file():
        parser.error("Répertoire Solution Plus introuvable ; renseignez --suite.")
    for p in (args.certificat, args.cle):
        if not p.is_file():
            parser.error("Certificat ou clé privée introuvable.")
    password = os.environ.get("SOLUTION_PLUS_PASSWORD") or getpass.getpass("Mot de passe serveur Solution Plus : ")
    if len(password.strip()) < 16:
        parser.error("Choisissez une phrase secrète de 16 caractères minimum.")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(args.certificat, args.cle)

    sys.path.insert(0, str(suite))
    from solution_plus import Server

    class TLSServer(Server):
        def process_request_thread(self, request, client_address):
            # La négociation se fait dans le fil du client, pas dans la boucle serveur.
            request.settimeout(8)
            wrapped = None
            try:
                wrapped = context.wrap_socket(request, server_side=True)
                wrapped.settimeout(60)
            except (OSError, ssl.SSLError):
                self.shutdown_request(wrapped or request)
                return
            super().process_request_thread(wrapped, client_address)

    data = args.dossier_donnees.expanduser().resolve()
    os.environ["GESTION_PLUS_DATA"] = str(data/"gestion")
    with TLSServer((str(address), args.port), data, password) as server:
        server.local_hosts = {f"{name}:{args.port}"}
        if args.port == 443:
            server.local_hosts.add(name)
        url = f"https://{name}" + (f":{args.port}" if args.port != 443 else "") + "/"
        print(f"Solution Plus · {url}\nDonnées : {data}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
