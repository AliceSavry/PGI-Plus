"""Modèles de démarrage paramétrables, fondés sur le plan fourni par Compta Plus."""

MODELES = {
    "standard": ("Standard", "Standard · base Compta Plus"),
    "association": ("Association", "Association · base ANC 2018-06"),
    "simplifie": ("Simplifié", "Simplifié · sélection de comptes courants"),
    "liberal": ("Libéral", "Libéral · modèle de démarrage"),
    "vierge": ("Personnalisé", "Personnalisé"),
}

# Base livrée dans compta-plus/native/src/demo.rs, hors comptes associatifs.
STANDARD = """101|Capital social
106|Réserves
110|Report à nouveau
120|Résultat de l'exercice
1511|Provisions pour litiges
164|Emprunts auprès des établissements de crédit
2135|Installations générales, agencements
2181|Installations générales, aménagements divers
2182|Matériel de transport
2183|Matériel de bureau et informatique
2815|Amortissements des installations
28182|Amortissements du matériel de transport
28183|Amortissements du matériel de bureau
3700|Stocks de marchandises
401|Fournisseurs
408|Fournisseurs — factures non parvenues
411|Clients
416|Clients douteux
4181|Clients — factures à établir
421|Personnel — rémunérations dues
431|Sécurité sociale
44551|TVA à décaisser
44566|TVA déductible sur autres biens et services
44567|Crédit de TVA à reporter
44571|TVA collectée
447|Autres impôts, taxes et versements assimilés
471|Comptes d'attente
486|Charges constatées d'avance
487|Produits constatés d'avance
512|Banque
530|Caisse
580|Virements internes
6037|Variation des stocks de marchandises
606|Achats non stockés de matières et fournitures
607|Achats de marchandises
613|Locations
615|Entretien et réparations
616|Assurances
622|Rémunérations d'intermédiaires et honoraires
625|Déplacements, missions
626|Frais postaux et télécommunications
627|Services bancaires
641|Rémunérations du personnel
645|Charges de sécurité sociale
661|Charges d'intérêts
6811|Dotations aux amortissements
6815|Dotations aux provisions d'exploitation
706|Prestations de services
707|Ventes de marchandises
708|Produits des activités annexes
713|Variation des stocks
74|Subventions d'exploitation
75|Autres produits
758|Produits divers de gestion courante"""

# Subdivisions utilisées dans les propositions de Gestion Plus.
GESTION = """401000|Fournisseurs
409100|Fournisseurs - avances et acomptes
411000|Clients
419100|Clients - avances et acomptes
445660|TVA déductible
445710|TVA collectée
512000|Banque
604000|Achats d’études et de prestations
606000|Achats non stockés
607000|Achats de marchandises
611000|Sous-traitance générale
701000|Ventes de produits finis
706000|Prestations de services
707000|Ventes de marchandises"""

ASSOCIATION = """102|Fonds propres sans droit de reprise
1021|Première situation nette établie
103|Fonds propres avec droit de reprise
1068|Réserves pour projet de l’entité
194|Fonds dédiés sur subventions d’exploitation
741|Subventions d’exploitation
7541|Dons manuels
7542|Mécénats
756|Cotisations
864|Personnel bénévole
875|Bénévolat"""

LIBERAL = """108|Compte de l’exploitant
646|Cotisations sociales personnelles de l’exploitant
706000|Honoraires et prestations"""

SIMPLIFIE = set("101 106 110 120 164 2183 28183 401 411 44551 44566 44571 471 512 530 606 607 613 616 625 626 627 6811 706 707".split())
LIBERAL_BASE = set("110 120 164 2183 28183 401 411 44551 44566 44571 471 512 530 606 613 615 616 622 625 626 627 661 6811 706".split())


# Sous-comptes du modèle Standard, pas une détermination du régime de TVA du dossier.
# Les comptes génériques de Gestion restent disponibles et gardent leurs codes.
TAUX_STANDARD = (("20", 2000, "20"), ("10", 1000, "10"), ("55", 550, "5,50"))
VENTES_STANDARD = {
    "701": "Ventes de produits finis",
    "702": "Ventes de produits intermédiaires",
    "703": "Ventes de produits résiduels",
    "704": "Travaux",
    "705": "Études",
    "706": "Prestations de services",
    "707": "Ventes de marchandises",
}
ACHATS_STANDARD = {
    "601": "Achats stockés de matières premières",
    "602": "Achats stockés d’autres approvisionnements",
    "604": "Achats d’études et de prestations",
    "605": "Achats de matériel, équipements et travaux",
    "606": "Achats non stockés de matières et fournitures",
    "607": "Achats de marchandises",
    "608": "Frais accessoires d’achat",
    "611": "Sous-traitance générale",
    "612": "Redevances de crédit-bail",
    "613": "Locations",
    "614": "Charges locatives et de copropriété",
    "615": "Entretien et réparations",
    "617": "Études et recherches",
    "618": "Divers services extérieurs",
    "621": "Personnel extérieur à l’entreprise",
    "622": "Rémunérations d’intermédiaires et honoraires",
    "623": "Publicité, publications, relations publiques",
    "624": "Transports de biens et transports collectifs du personnel",
    "625": "Déplacements, missions et réceptions",
    "626": "Frais postaux et télécommunications",
    "627": "Services bancaires et assimilés",
    "628": "Divers autres services extérieurs",
}
RACINES_STANDARD = {
    "60": "Achats",
    "61": "Services extérieurs",
    "62": "Autres services extérieurs",
    "63": "Impôts, taxes et versements assimilés",
    "64": "Charges de personnel",
    "65": "Autres charges de gestion courante",
    "66": "Charges financières",
    "67": "Charges exceptionnelles",
    "68": "Dotations aux amortissements, aux dépréciations et aux provisions",
    "69": "Participation des salariés, impôts sur les bénéfices et assimilés",
    "70": "Ventes de produits, prestations de services, marchandises",
}


def _ventilation_standard():
    comptes, profils = {}, {}
    for suffixe, taux, texte in TAUX_STANDARD:
        compte_achat, compte_vente = "44566"+suffixe, "44571"+suffixe
        comptes[compte_achat] = f"TVA déductible à {texte} %"
        comptes[compte_vente] = f"TVA collectée à {texte} %"
        for racines, contrepartie in ((ACHATS_STANDARD, compte_achat), (VENTES_STANDARD, compte_vente)):
            for racine, libelle in racines.items():
                comptes[racine] = libelle
                code = racine + "0" + suffixe
                comptes[code] = f"{libelle} · {texte} %"
                profils[code] = (code, "taxe", taux, contrepartie)
    return comptes, profils


def profils_tva_modele(modele, comptes):
    if modele != "standard":
        return {}
    _, profils = _ventilation_standard()
    # Comptes de regroupement et comptes génériques : aucun taux présumé.
    # Sur la pièce, utiliser une subdivision ou choisir explicitement un traitement.
    for compte in comptes:
        if compte in profils or not compte.startswith(("6", "7")):
            continue
        sans_tva = compte.startswith(("63","64","65","66","67","68","69")) or compte == "616"
        profils[compte] = (compte, "sans-tva" if sans_tva else "sans-taux", 0, "")
    return profils


def comptes_modele(modele):
    if modele not in MODELES:
        raise ValueError("Choisissez un modèle de plan comptable.")
    if modele == "vierge":
        return {}
    comptes = dict(row.split("|", 1) for row in STANDARD.splitlines())
    if modele in ("simplifie", "liberal"):
        base = SIMPLIFIE if modele == "simplifie" else LIBERAL_BASE
        comptes = {num: label for num, label in comptes.items() if num in base}
    if modele == "association":
        comptes.pop("101", None)
        comptes.update(row.split("|", 1) for row in ASSOCIATION.splitlines())
    comptes.update(row.split("|", 1) for row in GESTION.splitlines())
    if modele == "liberal":
        comptes.update(row.split("|", 1) for row in LIBERAL.splitlines())
    if modele == "standard":
        comptes.update(RACINES_STANDARD)
        comptes.update(_ventilation_standard()[0])
    return comptes
