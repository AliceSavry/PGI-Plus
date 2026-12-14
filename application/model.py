# -*- coding: utf-8 -*-
"""Gestion Plus - modele metier du dossier.

Ce fichier ne depend que de la bibliotheque standard Python. Il reprend les
regles de gestion decrites dans l'etude EBP Gestion Commerciale OpenLine 24.1 :
numerotation, calcul des totaux, validation anti-fraude, chaine documentaire,
stocks au PUMP, echeanciers, lettrage, inventaire et export FEC.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import itertools
import json
import math
import mimetypes
import os
import random
import re
import shutil
import ssl
import tempfile
import unicodedata
import urllib.error
import urllib.request
import uuid
from calendar import monthrange
from decimal import Decimal, ROUND_HALF_EVEN, ROUND_HALF_UP

import calendar_sync
import suite_plus

APP_NAME = "Gestion Plus"
DATA_VERSION = 1
# Devis et devis d'étude : pièces pour lesquelles on suit une date de validité
# commerciale, distincte de l'échéance de règlement des factures.
QUOTE_TYPES = (1, 3)

SALE_TYPES = {
    1: "Devis", 2: "Facture", 3: "Devis d'etude", 4: "Commande",
    5: "Avenant", 6: "Bon de livraison", 7: "Facture d'avancement",
    8: "Bon de retour", 9: "Avoir", 10: "Facture d'acompte",
    11: "Avoir d'acompte",
}
PURCHASE_TYPES = {
    20: "Demande de prix", 21: "Commande fournisseur", 22: "Bon de reception",
    23: "Facture d'achat", 24: "Avoir d'achat", 25: "Facture d'acompte fournisseur",
    26: "Avoir d'acompte fournisseur",
}
ALL_TYPES = {**SALE_TYPES, **PURCHASE_TYPES}

# Types réels du byte DocumentType d'EBP Gestion Commerciale 24.1.9790.
# Preuves IL dans EBP.Invoicing.Module.dll :
#   DocumentHelper.IsInvoice   0x06006FF9 / RVA 0x3308F0  -> 2
#   DocumentHelper.IsCreditMemo 0x06006FFA / RVA 0x330990 -> 3
#   DocumentHelper.IsReturnOrder 0x06006FF8 / RVA 0x330850 -> 7
#   DocumentHelper.IsReturningDocumentTransfert 0x06006FFC / RVA 0x330BE8 -> 9
# et jeu de démonstration : DE00000001 (1), FA00000001 (2), AV00000001 (3),
# FD00000001 (4), BL00000001 (6), BR00000001 (7), CM00000001 (8),
# DEM00000001 (1 achat), FF00000001 (2 achat), AF00000001 (3 achat),
# BRF00000001 (6 achat), BRA00000002 (7 achat), CF00000001 (8 achat).
EBP_DOCUMENT_TYPES = {
    "sale": {
        1: "Devis", 2: "Facture", 3: "Avoir", 4: "Facture d'acompte",
        5: "Avoir d'acompte", 6: "Bon de livraison", 7: "Bon de retour",
        8: "Commande", 9: "Facture rectificative",
    },
    "purchase": {
        1: "Demande de prix", 2: "Facture d'achat", 3: "Avoir d'achat",
        4: "Facture d'acompte fournisseur", 5: "Avoir d'acompte fournisseur",
        6: "Bon de réception", 7: "Bon de retour fournisseur",
        8: "Commande fournisseur", 9: "Facture rectificative fournisseur",
    },
}
# Gestion Plus garde ses identifiants internes (1-11 vente, 20-26 achat) pour
# ne pas migrer les dossiers existants. La traduction se fait uniquement aux
# frontières EBP (import/export). Les sous-types vente 10 (devis d'exécution),
# 11 (avenant) et 12 (situation) ont désormais leur identifiant local exact
# (3, 5 et 7), lus dans SaleDocumentSubTypes (type 0x02000102) et recoupés par
# DocumentHelper.EnsureDocumentTypeIsAllowedForTransfer 0x06006FE7 : la
# situation ne se transforme qu'en facture, l'avenant jamais. Restent sans
# équivalent local exact le sous-type vente 9 (facture rectificative) et les
# sous-types achat 7 (retour) et 9 (rectificative), ramenés au type métier le
# plus proche et signalés à l'import.
EBP_TO_INTERNAL = {
    "sale": {1: 1, 2: 2, 3: 9, 4: 10, 5: 11, 6: 6, 7: 8, 8: 4, 9: 2, 10: 3, 11: 5, 12: 7},
    "purchase": {1: 20, 2: 23, 3: 24, 4: 25, 5: 26, 6: 22, 7: 24, 8: 21, 9: 23},
}
INTERNAL_TO_EBP = {
    "sale": {1: 1, 2: 2, 3: 10, 4: 8, 5: 11, 6: 6, 7: 12, 8: 7, 9: 3, 10: 4, 11: 5},
    "purchase": {20: 1, 21: 8, 22: 6, 23: 2, 24: 3, 25: 4, 26: 5},
}
EBP_LOSSY_TYPES = {("sale", 9), ("purchase", 7), ("purchase", 9)}
# Portée d'un fichier joint, lue dans AttachmentTypes (type 0x0200005D) :
# All = 0, puis les sous-types de vente 1..12, puis MaintenanceContract = 13.
# AttachmentFileEntity (0x02000617) porte un AttachmentType nullable : sa
# valeur vide vaut 0 après GetValueOrDefault, donc « toutes les pièces ».
# InvoicingOptionsEntity/<GetAttachmentsForDocumentType>d__340::MoveNext
# (0x0601652A / RVA 0xAADB6C) ne traduit que documentType 1..12 (identité) ;
# toute autre valeur laisse le type demandé à 0.
ATTACHMENT_SCOPES = {
    0: "Toutes les pièces",
    1: "Devis",
    2: "Facture",
    3: "Avoir",
    4: "Facture d'acompte",
    5: "Avoir d'acompte",
    6: "Bon de livraison",
    7: "Bon de retour",
    8: "Commande",
    9: "Facture rectificative",
    10: "Devis d'exécution",
    11: "Avenant",
    12: "Situation",
    13: "Contrat de maintenance",
}
ATTACHMENT_SCOPE_ALL = 0
# Préfixes français par défaut, lus dans InvoicingOptionsHelper.GetDefaultPrefix
# (0x060065E1 / RVA 0x251A90, cas pays != ES). Le numéro est le préfixe suivi
# d'un compteur sur 8 chiffres (documents de démonstration de l'éditeur :
# FA00000002, FA00000003, DE00000004).
SERIES = {
    1: "DE", 2: "FA", 3: "DEX", 4: "CM", 5: "AVE", 6: "BL", 7: "SIT",
    8: "BR", 9: "AV", 10: "FD", 11: "AD",
    20: "DEM", 21: "CF", 22: "BRF", 23: "FF", 24: "AF", 25: "FFD", 26: "FAD",
}
NUMBER_DIGITS = 8
TEMP_PREFIX = "TMP"  # DefaultPrefixType.TemporaryPrefix, GetDefaultPrefix IL_025D
# Formats de numérotation par type de pièce. Les jetons disponibles sont
# {prefix}, {year}, {yy}, {counter}, {suffix}. Le compteur accepte la syntaxe
# Python {counter:04d} pour choisir sa longueur : DEV-2027-0001 ou RDV001.
NUMBERING_DEFAULT_FORMAT = "{prefix}{counter:0" + str(NUMBER_DIGITS) + "d}"
NUMBERING_DOC_TYPES = [
    ("DE", "Devis"), ("DEX", "Devis d'étude"), ("FA", "Facture"),
    ("CM", "Commande"), ("BL", "Bon de livraison"), ("BR", "Bon de retour"),
    ("AV", "Avoir"), ("FD", "Facture d'acompte"), ("AD", "Avoir d'acompte"),
    ("SIT", "Situation / avancement"), ("AVE", "Avenant"),
    ("FF", "Facture d'achat"), ("CF", "Commande fournisseur"),
    ("DEM", "Demande de prix"), ("BRF", "Bon de réception"),
    ("AF", "Avoir fournisseur"), ("FFD", "Facture d'acompte fournisseur"),
    ("FAD", "Avoir d'acompte fournisseur"), ("EVE", "Rendez-vous / créneau"),
]
DEFAULT_NUMBERING_FORMATS = {series: NUMBERING_DEFAULT_FORMAT
                             for series, _label in NUMBERING_DOC_TYPES}
DEFAULT_NUMBERING_FORMATS["EVE"] = "EVE{counter:05d}"
# Régimes de TVA portés par la pièce, et non plus seulement par le dossier.
# « Autoliquidation BTP » couvre l'article 283-2 du CGI : le vendeur ne
# facture pas la TVA, le preneur l'autoliquide. « Franchise 293 B » est la
# franchise en base ; elle ne doit jamais être imprimée sur une pièce BTP.
VAT_REGIME_FORMATION = "Exonération formation professionnelle continue"
VAT_REGIMES = ["Normal", "Autoliquidation BTP", "Franchise en base 293 B", VAT_REGIME_FORMATION]
VAT_SALES_DEFAULTS = ["Normal", "Franchise en base 293 B", VAT_REGIME_FORMATION]
FORMATION_VAT_MENTION = "Formation professionnelle continue exonérée de TVA — article 261, 4, 4° a du CGI."


def sale_vat_default(dossier):
    configured = dossier.settings.get("vat", {}).get("sale_regime_default")
    if configured in VAT_SALES_DEFAULTS:
        return configured
    return "Franchise en base 293 B" if dossier.company.get("vat_exempt") else "Normal"


def formation_vat(doc):
    return doc.get("flow", "sale") == "sale" and doc.get("vat_regime") == VAT_REGIME_FORMATION
VAT_REGIME_DEFAULT = "Normal"
BTP_VAT_MENTION = "Autoliquidation de la TVA par le preneur — article 283-2 du CGI."
FRANCHISE_293B_MENTION = "TVA non applicable — article 293 B du CGI."
# Facture d'avancement : la « situation » de l'étude (DocumentType = 7). Elle a
# sa propre série SIT et suit le même schéma que les autres pièces : préfixe +
# compteur sur 8 chiffres, numéro définitif attribué à la validation.
PROGRESS_TYPE = 7
# Tranches proposées dans l'assistant de facturation d'avancement. Le solde est
# calculé à partir du pourcentage déjà facturé : la somme ne peut pas dépasser
# 100 % du document d'origine.
PROGRESS_TRANCHE_PRESETS = [10, 20, 25, 30, 40, 50]
# Une gamme (Range) comporte jusqu'à 5 axes d'options. Le gabarit de l'original
# RangeTemplatePivotGridTemplate.xml déclare RangeTypeElementCaptions0 à 4.
RANGE_MAX_OPTIONS = 5
INVENTORY_KINDS = ("Initial", "Périodique")
DOC_STATE = {0: "En cours", 1: "A relancer", 2: "Valide", 3: "Transfere", 4: "Annule"}
# Catégorie d'opérations RFE. Lue dans l'IL :
#   EBP.BusinessFramework.BusinessLogic.Entities.CategoryOperationEntityMember
#   (TypeDef 0x02000451) ; CompleteProperties 0x0600310A / RVA 0x5E458.
# C'est un ByteEntityMember nullable (IL_000C : ldc.i4.1 -> set_Nullable) qui
# déclare exactement deux valeurs : 1 = Resources.GoodDelivery (IL_0018-001E)
# et 2 = Resources.Services (IL_002E-0034). Sa valeur par défaut est null
# (IL_003F-0048 : initobj byte?), donc l'original ne présélectionne aucune
# catégorie. « Mixte » (3) n'existe pas dans ce membre : c'est une extension
# locale, utile à une pièce qui mélange biens et services.
OPERATION_CATEGORY_CODES = {
    1: "Livraisons de biens",
    2: "Prestations de services",
}
OPERATION_CATEGORY_LOCAL_CODES = {3: "Mixte"}
OPERATION_CATEGORY_LABELS = list(OPERATION_CATEGORY_CODES.values()) + \
    list(OPERATION_CATEGORY_LOCAL_CODES.values())
OPERATION_CATEGORY_DEFAULT = ""   # DefaultExpression null dans l'IL
PAYMENT_MODES = ["Virement", "Prélèvement SEPA", "Carte bancaire", "Chèque", "Espèces", "Traite"]
# Planification : le module d'agenda de l'original (ScheduleEvent) réserve un
# créneau pour un client et un article, avec un intervenant, une durée et un
# montant à facturer. Les libellés ci-dessous sont ceux de Gestion Plus ; les
# noms de champs conservés dans le dossier suivent ceux de l'export EBP.
# « À confirmer » est une demande de réservation qui n'engage pas encore
# l'intervenant ; « Réservé » est le créneau confirmé par le client. Les deux
# bloquent l'agenda, mais l'écran les compte et les colore séparément.
PLANNING_STATUSES = ["À confirmer", "Réservé", "Confirmé", "Réalisé", "Annulé"]
PLANNING_MODES = ["Présentiel", "Visio", "Téléphone", "Chez le client"]
PLANNING_EVENT_TYPES = ["Formation", "Coaching", "Réunion", "Intervention", "Autre"]
PLANNING_START_HOUR = 8
PLANNING_END_HOUR = 20

# États EBP pris en compte par le contrôle de conflit. Lu dans
# ScheduleEventConflictsHelper.IsEventStateValidForConflict (0x0601473A /
# RVA 0x9B19BC) : les états 2 Completed, 3 Canceled, 4 ToSchedule et
# 5 UnderStudy sont exclus ; 0 Todo, 1 InProgress, 6 Validated, 7 ToValidate
# et 8 Refused sont contrôlés. Gestion Plus n'expose que quatre libellés :
# « Réalisé » correspond à Completed et « Annulé » à Canceled, donc seuls
# « Réservé » et « Confirmé » bloquent un autre créneau.
PLANNING_CONFLICT_STATUSES = ["À confirmer", "Réservé", "Confirmé"]
PLANNING_STATUS_TO_EBP_STATE = {"À confirmer": 7, "Réservé": 0, "Confirmé": 6,
                                "Réalisé": 2, "Annulé": 3}
# EventConflictType (0x02000066) est un masque de drapeaux. Les valeurs sont
# celles testées par ScheduleEventConflictsHelper (HasFlag 1/2/4/8/16/32/64/128).
PLANNING_CONFLICT_TYPES = {
    1: "Événement déplacé",
    2: "Quantité planifiée",
    4: "Durée planifiée",
    8: "Rien de planifié",
    16: "Intervenant déjà occupé",
    32: "Matériel déjà occupé",
    64: "Taux d'occupation dépassé",
    128: "Durée réalisée non mise à jour",
}
# EventConflictIndicatorType (0x02000065) : 0 NoConflict, 1 Warning, 2 Error.
# ScheduleEventConflictsHelper.GetConflictIndicator (0x06014746 / 0x9B3D74)
# renvoie 2 pour les drapeaux 8, 16 et 32, et 1 pour les autres drapeaux.
PLANNING_CONFLICT_INDICATORS = {0: "Aucun", 1: "Avertissement", 2: "Erreur"}
# Le conflit client n'existe pas dans EventConflictType : c'est l'extension
# demandée par la personne, signalée comme une erreur.
PLANNING_CLIENT_CONFLICT_TYPE = 0
PLANNING_CLIENT_CONFLICT_INDICATOR = 2
# Rappel d'un créneau. ScheduleEventEntity porte Reminder (Int16, jeton
# 0x0400540E), ReminderType (byte, 0x0400540F) et ReminderEnabled (bool,
# 0x04005410). UpdateNextReminder (0x0600FFAA / RVA 0x73A2F8) retire au début
# du créneau la valeur dans l'unité choisie : switch du type 1..5 avec
# AddMinutes (IL_0081), AddHours (IL_00C7), AddDays (IL_010D),
# AddDays(7 x valeur) (IL_0153) puis AddMonths (IL_0198). Le rappel se calcule
# donc toujours depuis StartDateTime, jamais depuis la fin.
PLANNING_ALARM_TYPES = {
    1: "minutes",
    2: "heures",
    3: "jours",
    4: "semaines",
    5: "mois",
}
# Reminder est un Int16 dans l'IL (short?), donc borné à 32767.
PLANNING_ALARM_MAX_VALUE = 32767
# Modes de remise bancaire : ils décrivent le support déposé en banque (LCR,
# chèques, SEPA…), indépendamment du mode de règlement de la facture. Le mode
# de remise et l'échéance de l'effet sont enregistrés avec le règlement, ce qui
# permet de préparer une remise LCR sans modifier le mode contractuel.
REMITTANCE_MODES = [
    "Aucun",
    "Remise de chèques",
    "Remise LCR",
    "Remise SEPA",
    "Remise carte bancaire",
    "Remise espèces",
    "Remise virements",
]
# Conditions / échéances de règlement proposées sur les pièces. Un devis porte
# une condition (30 jours fin de mois, 30 jours à réception, comptant…) et non
# une date de règlement : la date n'est calculée que sur les pièces qui créent
# une échéance (commande, BL, facture, acompte). Les libellés reprennent les
# usages français et les conditions de règlement du dossier de démonstration
# EBP (SettlementMode : CB au comptant, chèque à 30 jours, prélèvement à 25
# jours, etc.).
PAYMENT_TERMS = [
    "Comptant",
    "Net",
    "Fin de mois",
    "Comptant à réception",
    "À réception de facture",
    "10 jours à réception",
    "15 jours à réception",
    "30 jours à réception",
    "30 jours fin de mois",
    "30 jours date de facture",
    "45 jours à réception",
    "45 jours fin de mois",
    "Fin de mois + 30 jours",
    "Fin de mois + 45 jours",
    "60 jours à réception",
    "60 jours fin de mois",
    "90 jours fin de mois",
    "Prélèvement SEPA à 30 jours",
    "Chèque à 30 jours",
    "Le 10 du mois",
    "Le 15 du mois",
    "30 jours fin de mois le 10",
    "Le jour de paiement du tiers",
    "Fin de mois, jour de paiement du tiers",
]
# Third.PaymentDate (membre 0x0600D69B, court nullable) est le JOUR DU MOIS
# du tiers, pas un délai en jours. DocumentHelper.CalculateCommitments
# (0x06007052 / RVA 0x347A9C, IL_0543..IL_0554) le passe dans
# CommitmentCalculationArgs.DayOfMonth ; la ligne du mode de règlement garde
# son propre DayOfMonth et le jour du tiers n'est que le repli quand la ligne
# n'en porte pas. Les deux conditions ci-dessus n'ont donc pas de jour en
# dur : elles prennent celui de la fiche.
PAYMENT_DAY_MAX = 31


def normalise_payment_day(value) -> int:
    """Jour du mois 1..31 d'une fiche tiers, ou 0 si non défini."""
    day = int(parse_number(value, 0))
    return day if 1 <= day <= PAYMENT_DAY_MAX else 0
# Contrat d'une ligne d'échéancier, lu dans l'IL de l'original :
#   EBP.BusinessFramework.BusinessLogic.CommitmentType (TypeDef 0x02000003)
# a exactement huit valeurs, dans cet ordre. Les variantes « …On » (2, 5, 7)
# sont celles qui portent un jour du mois : SettlementModeLineEntityBase.
# PaymentTypeUseDay (token 0x06003810) renvoie vrai pour 2, 5 et 7 et faux
# pour les autres. Les autres champs de la ligne sont PercentageDistribution
# (0x040013A6), AccountingMonth (0x040013A7), PaymentTypeId (0x040013A8),
# DaysNumber (0x040013A9), CommitmentType (0x040013AA) et DayOfMonth
# (0x040013AB).
COMMITMENT_TYPES = {
    "Cash": 0,
    "Net": 1,
    "NetOn": 2,
    "TenDays": 3,
    "EndMonth": 4,
    "EndMonthOn": 5,
    "EndMonthAndDays": 6,
    "EndMonthAndDaysOn": 7,
}
# PaymentTypeUseDay, lu dans l'IL : seuls 2, 5 et 7 utilisent DayOfMonth.
PAYMENT_TYPE_USE_DAY = frozenset({2, 5, 7})
# (type d'échéance, jours, jour du mois, fin de mois) pour chaque condition.
# Les six conditions historiques gardent exactement la même date qu'avant :
# « 30 jours fin de mois » reste date + 30 jours ramenée au dernier jour du
# mois obtenu. Les trois nouvelles conditions utilisent DayOfMonth, que la
# reconstruction ignorait jusqu'ici (types 2 et 7).
PAYMENT_TERM_SCHEDULE = {
    "Comptant": (0, 0, 0, False),
    "Net": (1, 0, 0, False),
    "Fin de mois": (4, 0, 0, False),
    "Comptant à réception": (0, 0, 0, False),
    "À réception de facture": (1, 0, 0, False),
    "10 jours à réception": (1, 10, 0, False),
    "15 jours à réception": (1, 15, 0, False),
    "30 jours à réception": (1, 30, 0, False),
    "30 jours fin de mois": (6, 30, 0, False),
    "30 jours date de facture": (1, 30, 0, False),
    "45 jours à réception": (1, 45, 0, False),
    "45 jours fin de mois": (6, 45, 0, False),
    "60 jours à réception": (1, 60, 0, False),
    "60 jours fin de mois": (6, 60, 0, False),
    "90 jours fin de mois": (6, 90, 0, False),
    "Prélèvement SEPA à 30 jours": (1, 30, 0, False),
    "Chèque à 30 jours": (1, 30, 0, False),
    "Le 10 du mois": (2, 0, 10, False),
    "Le 15 du mois": (2, 0, 15, False),
    "30 jours fin de mois le 10": (7, 30, 10, False),
    # Jour du mois laissé à la fiche tiers (Third.PaymentDate) : le jour 0
    # ci-dessous est remplacé par normalise_payment_day(partner.payment_day).
    "Le jour de paiement du tiers": (2, 0, 0, False),
    "Fin de mois, jour de paiement du tiers": (5, 0, 0, False),
}
# Ancienne table (jours, fin de mois), conservée pour les appelants existants.
PAYMENT_TERM_RULES = {
    term: (days, bool(end_of_month))
    for term, (_kind, days, _dom, end_of_month) in PAYMENT_TERM_SCHEDULE.items()
}
# Ligne d'échéancier par défaut : 100 % à l'échéance de la pièce.
DEFAULT_SETTLEMENT_LINES = [{"percentage": 100.0, "commitment_type": 6,
                             "days": 30, "day_of_month": 0,
                             "accounting_month": False}]
DEFAULT_PAYMENT_TERM = "30 jours fin de mois"
COMMERCIAL_DUE_RULES = {
    "cash": "Au comptant",
    "net": "Net, en jours calendaires",
    "month_end": "Fin du mois de référence",
    "days_then_month_end": "Ajouter les jours, puis aller en fin de mois",
    "month_end_then_days": "Partir de la fin de mois, puis ajouter les jours",
    "fixed_day": "Jour fixe du mois",
}
DUE_RULES_WITH_DAYS = {"net", "days_then_month_end", "month_end_then_days"}
# Taux du dossier France livrés avec l'application (Data\fr\EBP.BusinessFramework.Vats.xml,
# territorialité f35ad689-…). 20,60 % existe mais est inactif.
VAT_RATES = [20.0, 19.6, 10.0, 7.0, 5.5, 2.1, 0.0]
# EBP calcule en 8 décimales (PricesCalculateHelper.CalculatePriceAmount,
# 0x06006F08 / RVA 0x306DBC : DecimalNumber = 8) et n'arrondit qu'à l'affichage
# ou via le paramètre d'arrondi de la ligne. On reproduit cette précision.
CALC_DECIMALS = 8
# Réglages d'affichage du dossier, lus dans SettingsOptionsComplexEntityMember.CreateMembers
# (0x060062D1 / RVA 0x23ADE4) : montant = 3 décimales (IL_096F), quantité et prix =
# MaxShownDecimalsInInvoicing = 5 (InvoicingOptionsEntity..cctor 0x060065BB / RVA 0x24F600).
AMOUNT_DECIMALS = 3
PRICE_DECIMALS = 5
QTY_DECIMALS = 5
# Le propriétaire du dossier peut choisir le nombre de décimales affiché et
# publié (montants, prix unitaires, quantités). L'original expose ses membres
# AmountDecimalNumber / PriceDecimalNumber / QuantityDecimalNumber ; Compta
# Plus en fait un réglage de dossier « Paramètres > Format des nombres ».
# Les calculs internes restent en 8 décimales ; seules la publication et
# l'arrondi des montants suivent ce choix.
DISPLAY_DECIMALS_BOUNDS = {
    # InitializeDecimalNumberMember (0x060062D2 / RVA 0x23BD00) remplit la
    # liste de 0 à maxDecimals : 3 pour les montants (IL_096F), 5 pour les
    # prix et les quantités (IL_0BC6 / IL_0BA2, MaxShownDecimalsInInvoicing).
    "amount_decimals": (0, 3),
    "price_decimals": (0, 5),
    "quantity_decimals": (0, 5),
}


def _ebp_decimal_default(low, high):
    """Défaut posé par InitializeDecimalNumberMember (0x060062D2 / 0x23BD00).

    L'IL écrit ``DefaultExpression = maxDecimals`` quand celui-ci dépasse 2
    (IL_00ef..IL_013b), sinon 2 (IL_00cf : ``ldc.i4.2``). Les trois membres de
    SettingsOptionsComplexEntityMember.CreateMembers passent 3 pour les
    montants (IL_096F), puis MaxShownDecimalsInInvoicing = 5 pour les prix et
    les quantités (IL_0bc6 / IL_0ba2).
    """
    return high if high > 2 else 2


DISPLAY_DECIMALS_DEFAULT = {
    key: _ebp_decimal_default(*bounds)
    for key, bounds in DISPLAY_DECIMALS_BOUNDS.items()
}


def default_display_settings():
    return dict(DISPLAY_DECIMALS_DEFAULT)


def display_settings(settings=None):
    """Réglages de décimales du dossier, bornés et complétés par les défauts.

    ``settings`` peut être le dictionnaire complet du dossier ou son seul
    bloc ``display`` ; un dossier antérieur n'ayant pas ce bloc reprend les
    trois valeurs de l'original (3 / 5 / 5).
    """
    raw = {}
    if isinstance(settings, dict):
        raw = settings.get("display")
        if not isinstance(raw, dict):
            raw = settings
    values = {}
    for key, default in DISPLAY_DECIMALS_DEFAULT.items():
        low, high = DISPLAY_DECIMALS_BOUNDS[key]
        try:
            number = int(round(float(raw.get(key, default))))
        except (TypeError, ValueError, AttributeError):
            number = default
        values[key] = max(low, min(high, number))
    return values


def apply_display_settings(settings=None):
    """Applique au module les décimales choisies dans le dossier ouvert."""
    global AMOUNT_DECIMALS, PRICE_DECIMALS, QTY_DECIMALS
    values = display_settings(settings)
    AMOUNT_DECIMALS = values["amount_decimals"]
    PRICE_DECIMALS = values["price_decimals"]
    QTY_DECIMALS = values["quantity_decimals"]
    return values
# PUMP : StockManager/ItemToUpdate.get_PumpDecimalNumber (0x06016DA8 /
# RVA 0xAD5174) renvoie 8 si le réglage UseMaxPrecisionForPump est vrai, sinon
# PricesDecimalNumber, c'est-à-dire MaxShownDecimalsInInvoicing = 5. Le réglage
# est faux par défaut (SettingsOptionsComplexEntityMember.CreateMembers
# 0x060062D1 / RVA 0x23ADE4, IL_08E9 -> ldc.i4.0).
PUMP_DECIMALS_MAX = 8
USE_MAX_PRECISION_FOR_PUMP = False
# Bornes lues dans SaleDocumentOptionComplexEntityMember.CreateMembers
# (0x060062A4 / RVA 0x239098) pour QuoteValidityDayNumber : défaut 30 (IL_0449),
# minimum 0 (IL_123F), maximum 900 (IL_0DEF).
QUOTE_VALIDITY_DEFAULT_DAYS = 30
QUOTE_VALIDITY_MAX_DAYS = 900
# SaleDocumentValidationComplexEntityMember.CreateMembers
# (0x06005DEA / RVA 0x212B44) : PostDateMaxAuthorizedDays vaut 10 par défaut
# (IL_0733), avec un minimum de 0 (IL_0201) et un maximum de 365 (IL_04BD).
POST_DATE_MAX_DAYS_DEFAULT = 10
POST_DATE_MAX_DAYS_LIMIT = 365
# SaleDocumentValidationComplexEntityMember.CreateMembers
# (0x06005DEA / RVA 0x212B44) : UpdateDeliveryDateOnDirectInvoiceValidating vaut
# faux par défaut (IL_0709..IL_0724). Le consommateur est
# SaleInvoiceDbEntityDataAdapter.DateChangedOnValidating
# (0x0601316E / RVA 0x8EA358) : sur une facture directe, la date de livraison
# est décalée du même nombre de jours que la date de la pièce.
UPDATE_DELIVERY_DATE_ON_DIRECT_INVOICE_DEFAULT = False
# Contrôle du retard de paiement, lu dans l'IL de EBP.Invoicing.Module.dll :
#  - CustomerEntity porte CheckExceedCommitmentDate (champ 0x0400691F, bool?)
#    et DueCommitmentsXDays (champ 0x04006920, int?) ; le schéma du dossier
#    installé donne « Contrôler le retard de paiement » = False par défaut et
#    « Dont à moins de x jour(s) » = 5 par défaut ;
#  - CommitmentHelper.HasExceededCommitment (0x06006FB6 / RVA 0x32605C)
#    compare DueDate <= Today - délai et ne retient que les échéances non
#    liquidées, non acomptes, de solde positif ;
#  - SaleDocumentEntityBase.DoCheckExceededCommitmentDate (0x060136EF /
#    RVA 0x91E580, IL_0043..IL_0164) sort tôt quand le contrôle du tiers est
#    faux, puis applique l'action de dossier ActionOnCommitmentDateExceeded
#    (0 = rien, 1 = avertir, 2 = bloquer ; défaut 1 lu dans
#    ExceedAmountOptionsComplexEntityMemberBase.CreateMembers 0x06005DB5 /
#    RVA 0x21127C, octet IL 0x17 à l'offset 0x09FB) et le droit
#    AuthorizeExceededAmount (1024) qui laisse l'utilisateur confirmer.
COMMITMENT_DATE_ACTIONS = {0: "Ne rien faire", 1: "Avertir", 2: "Bloquer"}
COMMITMENT_DATE_ACTION_DEFAULT = 1
COMMITMENT_DATE_AUTHORIZED_DEFAULT = True
DUE_COMMITMENTS_X_DAYS_DEFAULT = 5
DUE_COMMITMENTS_X_DAYS_LIMIT = 3650
# Relances : SettlementReminderLetterOptionsComplexEntityMember.CreateMembers
# (jeton 0x06005E90 / RVA 0x217B78). Les trois délais clients valent 5 par
# défaut (local 0 posé à IL_090F..IL_0910 puis recopié aux IL_0287, IL_033A et
# IL_03E2), avec un minimum de 0 (IL_0847, IL_0800, IL_011A) et sans valeur
# nulle. Le niveau critique vaut 2 (IL_01A3), borné à 1..4
# (IL_07A8 / IL_04A7) : quatre niveaux de relance. Le taux de pénalités vaut 0
# (IL_0250..IL_0263), borné à 0..100 (IL_0611 / IL_05BB) et affiché sur 2
# décimales (IL_0769) ; l'indemnité forfaitaire vaut 40 € (IL_0571..IL_0582),
# minimum 0 (IL_05E5). L'envoi par courrier est coché par défaut
# (IL_06AD..IL_06B8), l'incrémentation auto reste active (IL_08AA..IL_08B5) et
# les avoirs ne sont pas joints (IL_0925..IL_0930).
REMINDER_LEVEL_MIN = 1
REMINDER_LEVEL_MAX = 4
REMINDER_CRITICAL_LEVEL_DEFAULT = 2
REMINDER_DAY_NUMBERS_DEFAULT = (5, 5, 5)
REMINDER_LATE_PENALTIES_RATE_DEFAULT = 0.0
REMINDER_LATE_PENALTIES_RATE_MAX = 100.0
REMINDER_LUMP_SUM_RECOVERY_DEFAULT = 40.0
REMINDER_MUST_BE_SENT_BY_MAIL_DEFAULT = True
REMINDER_NOT_INCREMENT_LEVEL_DEFAULT = False
REMINDER_SHOW_CREDIT_MEMO_DEFAULT = False
# ReminderLetterEntity.CreateMembers (0x0600C695 / RVA 0x564C90) ajoute les
# modes d'envoi 0 « AllPhone », 1 « Email », 2 « Letter », 3 « Fax »
# (IL_027B..IL_0296, IL_034A..IL_0360, IL_0808..IL_081E, IL_0797..IL_07AD).
REMINDER_SENDING_MODES = {0: "Téléphone", 1: "E-mail", 2: "Courrier", 3: "Fax"}
# DocumentValidationState (jeton de type 0x020000EB) : Temporary, Validated,
# SentToAccounting, TransferedToAccounting. DocumentHelper.ValidateDocument
# (0x06007038 / RVA 0x34395C) ne traite que l'état Temporary (0) : dès que
# l'état vaut 1, 2 ou 3, il renvoie vrai sans rien modifier (IL_0051..IL_0054),
# et le seul refus « DocumentAlreadyValidated » est une relecture défensive
# (IL_01C8..IL_01FF). Gestion Plus reprend 0/1 et traite 2/3 comme déjà validés.
VALIDATION_STATE_TEMPORARY = 0
VALIDATION_STATE_VALIDATED = 1
VALIDATION_STATES = {
    0: "Temporary",
    1: "Validated",
    2: "SentToAccounting",
    3: "TransferedToAccounting",
}
# Contrôle du stock à la validation, lu dans
# SaleDocumentOptionComplexEntityMember.CreateMembers (0x060062A4 / RVA
# 0x239098) : CheckItemStock est vrai par défaut (IL_0AB0 -> ldc.i4.1) et
# RoundNetPriceVatExcluded aussi (IL_1695 -> ldc.i4.1). Le type de contrôle
# vient de ItemOptionsComplexEntityMember.CreateMembers (0x06006422 / RVA
# 0x243140) : StockControlType = 1 (stock virtuel) par défaut IL_0C62,
# DeliveryStockControlType = 0 (stock réel) IL_0363. L'énumération
# StockControlTypes (jetons 0x04000D14..0x04000D17) vaut 0 réel, 1 virtuel,
# 2 disponible, 3 seuil de réapprovisionnement.
CHECK_ITEM_STOCK_DEFAULT = True
# RoundNetPriceVatExcluded : vrai par défaut (SaleDocumentOptionComplexEntityMember.
# CreateMembers 0x060062A4 / RVA 0x239098, IL_169A -> ldc.i4.1). Quand il est vrai,
# le prix net unitaire HT d'une ligne est arrondi à la précision du prix (5
# décimales, MaxShownDecimalsInInvoicing) ; quand il est faux, il garde la
# précision de calcul (8 décimales). Preuve du branchement :
# TradeDocumentLineEntityBase.PriceMemberNeedToBeWithFullDecimals
# 0x060122D7 / RVA 0x87EAA8 (IL_01c8..IL_01d9 et IL_00cd..IL_00e5).
ROUND_NET_PRICE_VAT_EXCLUDED_DEFAULT = True
NET_PRICE_FULL_DECIMALS = CALC_DECIMALS
# Options de transfert, lues dans SettingsOptionsComplexEntityMember.CreateMembers
# 0x060062D1 / RVA 0x23ADE4 : OpenTransferedDocument = false (IL_085F),
# CloseTransferedDocument = false (IL_0700) et
# PartialProcessCopyNotDeliveredLines = false (IL_0C5C). Ce sont des options
# « par utilisateur » dans l'original (ByUserMembers, IL_08A2 / IL_02CC).
OPEN_TRANSFERED_DOCUMENT_DEFAULT = False
CLOSE_TRANSFERED_DOCUMENT_DEFAULT = False
PARTIAL_PROCESS_COPY_NOT_DELIVERED_LINES_DEFAULT = False
STOCK_CONTROL_DEFAULT = 1
# Stock virtuel : l'original enregistre un mouvement de stock de type 1
# (MovementTypes.Virtual) pour chaque ligne de commande ouverte, avec un
# quantitÃ© signÃ©e. Preuves IL :
# - SaleOrderLineEntity.get_StockMovementDirection 0x06013AB3 / RVA 0x950908
#   renvoie decimal.MinusOne ;
# - PurchaseOrderLineEntity.get_StockMovementDirection 0x0600F05C / RVA 0x6BB84C
#   renvoie decimal.One ;
# - TradeDocumentLineEntityBase.GetMovementQuantity 0x0601233E / RVA 0x892518
#   multiplie cette direction par RemainingQuantity (IL_03C4 / IL_03D7) ;
# - StockManager.UpdateNextVirtualStockMovement 0x0600C926 / RVA 0x57ADF0
#   ajoute la quantitÃ© du mouvement au stock virtuel prÃ©cÃ©dent
#   (IL_08DD..IL_0921).
# Le jeu de dÃ©monstration installÃ© le confirme : 9 mouvements virtuels sur
# 209, et pour les 9 couples article/dÃ©pÃ´t concernÃ©s,
# VirtualStock = RealStock + somme des quantitÃ©s virtuelles.
ORDER_STOCK_TYPES = {4: -1, 21: 1}   # vente : rÃ©serve ; achat : annonce
STOCK_MOVEMENT_VIRTUAL = 1
STOCK_CONTROL_LABELS = {
    0: "Stock réel",
    1: "Stock virtuel",
    2: "Stock disponible",
    3: "Seuil de réapprovisionnement",
}
TERRITORIALITIES = ["France", "Union européenne", "Export", "DOM-TOM", "Monaco"]
UNITS = [("U", "Unité"), ("KGM", "Kilogramme"), ("HUR", "Heure"), ("LTR", "Litre"),
         ("MTR", "Mètre"), ("MTQ", "Mètre cube"), ("DAY", "Jour"), ("ANN", "Année")]
# Ancien code UNECE « C62 » de l'unité pièce : les dossiers qui le portent
# encore sont repris en « U — Unité » au chargement. Le code « U » reste
# accepté bien qu'il soit plus court que les trois caractères UNECE.
LEGACY_UNIT_CODES = {"C62": "U"}
UNIT_CODE_MAX_LENGTH = 3
ITEM_TYPES = {0: "Bien", 1: "Service", 2: "Nomenclature commerciale", 3: "Ouvrage / assemblage"}
# Purge des articles, valeurs lues dans ItemPurgeOperationEntity.CreateMembers
# (0x06008FF5 / RVA 0x41C3A4) : membre byte non nullable, 1 = suppression,
# 2 = mise en sommeil, et DefaultExpression = 2 (la mise en sommeil est le
# choix par défaut, la suppression définitive doit être demandée).
ITEM_PURGE_DELETE = 1
ITEM_PURGE_SLEEP = 2
ITEM_PURGE_TYPES = {ITEM_PURGE_DELETE: "Suppression définitive",
                    ITEM_PURGE_SLEEP: "Mise en sommeil"}


def item_purge_mode(value):
    """Traduit une valeur de purge en 1 (suppression) ou 2 (sommeil)."""
    if isinstance(value, bool):
        return ITEM_PURGE_SLEEP
    if isinstance(value, (int, float)):
        code = int(value)
        return code if code in ITEM_PURGE_TYPES else None
    text = str(value or "").strip().lower()
    if text in ("1", "delete", "suppression", "supprimer", "delete_item"):
        return ITEM_PURGE_DELETE
    if text in ("", "2", "sleep", "sleeping", "archive", "archiver", "sommeil",
                "mise en sommeil"):
        return ITEM_PURGE_SLEEP
    return None


def item_usage_group(item):
    """Groupe d'usage d'un article pour les filtres de purge."""
    kind = int(parse_number((item or {}).get("type")))
    if kind == 0:
        return "goods"
    if kind == 1:
        return "service"
    return "nomenclature"


def _purge_number_text(numbers):
    numbers = [str(number) for number in numbers if number]
    if not numbers:
        return "aucune pièce"
    if len(numbers) == 1:
        return f"la pièce {numbers[0]}"
    shown = ", ".join(numbers[:3])
    return (f"{len(numbers)} pièces ({shown}"
            + (", …" if len(numbers) > 3 else "") + ")")
# Sélection achat / vente d'un article et d'une famille. L'original porte des
# membres IsSale / IsPurchase (EBP.Invoicing.Module : get_IsSale, get_IsPurchase,
# get_SaleAndPurchase, get_SalesAndPurchases) : un article peut être réservé aux
# ventes, aux achats, ou proposé dans les deux. `usage` reprend ces trois cas.
ITEM_USAGES = {
    "both": "Achats et ventes",
    "sale": "Ventes uniquement",
    "purchase": "Achats uniquement",
    "none": "Aucun des deux",
}
ITEM_USAGE_KEYS = tuple(ITEM_USAGES)
ITEM_USAGE_SHORT = {"both": "Les deux", "sale": "Vente", "purchase": "Achat",
                    "none": "Aucun"}
# Intervenants : l'original désigne le commercial d'un tiers et l'intervenant
# d'un créneau d'agenda par un Third de type collaborateur (ColleagueId), et
# l'article porte un MainIntervenerId. Gestion Plus tient ici ce référentiel.
COLLEAGUE_ROLES = ["Formateur", "Commercial", "Technicien", "Consultant", "Autre"]
COLLEAGUE_TEAMS = ["Direction", "Formation", "Technique", "Commercial"]
LABOR_MODES = ["Taux horaire", "Forfait"]
ANALYTICAL_AXIS_TYPES = ["Activité", "Site", "Projet", "Client", "Produit", "Autre"]
# Valeurs proposées dans les fiches. Elles sont toutes modifiables dans
# « Paramètres > Options & listes » : la personne peut ajouter, renommer,
# réordonner ou retirer une option sans toucher au code. Les listes qui
# déclenchent un calcul (statuts de pièce, conditions de règlement, taux de
# TVA) restent, elles, fixées par la règle métier et ne figurent pas ici.
DEFAULT_CONTACT_CIVILITIES = ["M.", "Mme", "Mlle"]
DEFAULT_CONTACT_FUNCTIONS = [
    "Direction", "Achats", "Comptabilité", "Commercial", "Technique",
    "Facturation", "Assistant(e)", "Autre",
]
DEFAULT_LEGAL_FORMS = [
    "SARL", "SAS", "SASU", "SA", "EURL", "SCI", "SELARL", "Association",
    "Auto-entrepreneur", "Micro-entreprise", "Entreprise individuelle",
    "Profession libérale (BNC)", "Particulier", "Autre",
]
# Formes juridiques sans immatriculation au RCS : une micro-entreprise, une
# entreprise individuelle ou une profession libérale (BNC) ne doit jamais
# afficher un « RCS ville + SIREN » fabriqué. La liste sert aussi à ne pas
# exiger le RCS ni le capital social dans le contrôle des mentions.
LEGAL_FORMS_WITHOUT_RCS = (
    "Auto-entrepreneur", "Micro-entreprise", "Micro-entrepreneur",
    "Entreprise individuelle", "EI", "Profession libérale (BNC)",
    "Profession libérale", "BNC", "Association", "",
)


def legal_form_without_rcs(legal_form) -> bool:
    """Vrai quand la forme juridique n'a pas de registre du commerce."""
    return str(legal_form or "").strip() in LEGAL_FORMS_WITHOUT_RCS


def is_private_individual(partner) -> bool:
    """Vrai quand le client est un particulier, dispensé de SIRET.

    La case « Client particulier » est prioritaire. Les fiches plus anciennes
    qui portent seulement la forme juridique « Particulier » restent
    reconnues : la dispense ne doit pas disparaître à la réouverture du
    dossier. Une valeur explicitement fausse sur la fiche garde la priorité.
    """
    if not isinstance(partner, dict):
        return False
    # La dispense ne concerne que les clients : un fournisseur reste soumis
    # aux mêmes contrôles d'identité, même si une ancienne fiche porte le
    # drapeau par erreur.
    if _text(partner.get("kind")) == "supplier":
        return False
    if "is_private_individual" in partner:
        return as_bool(partner.get("is_private_individual"))
    # CustomerTypology d'EBP 24.1 : 2 = NaturalPerson, 0 = Company,
    # 1 = PublicEntity (ThirdHelper.GetThirdTypology, 0x06006F35).
    if str(partner.get("customer_typology") or "").strip() == "2":
        return True
    return str(partner.get("legal_form") or "").strip().casefold() == "particulier"


# Contrôle du SIRET dans EBP 24.1, lu dans
# EBP.BusinessFramework.BusinessLogic.dll :
#   Utils.CheckSiret(string, string, Guid?, Errors) 0x06000038 / RVA 0x2660
#     - numéro vide : accepté ;
#     - pays courant MA ou CI : aucun contrôle ;
#     - pays ES (ou pays courant ES) : 9 chiffres ;
#     - pays vide, FR, ou territorialité nationale : 14 chiffres ;
#     - tout autre pays : aucun contrôle.
#   Utils.CheckSiret(string, int, string, Errors) 0x06000039 / RVA 0x2710
#     retire les espaces, exige la longueur, vérifie le SIREN de 9 chiffres
#     (Utils.CheckSiren 0x06000036 / RVA 0x2530 : FR = 9 + Luhn, BE = 10 avec
#     97 - (7 premiers chiffres % 97)), puis le SIRET complet par Luhn
#     (Utils.VerifyNumberWithLuhnMethod 0x06000059).
# La reconstruction appliquait la règle française à tous les pays : un client
# belge ou espagnol était bloqué à tort. Ces constantes portent la règle lue.
SIRET_CHECKED_LENGTHS = {"FR": 14, "ES": 9}
SIRET_UNCHECKED_COUNTRIES = ("MA", "CI")
SIRET_NATIONAL_TERRITORIALITIES = ("", "france", "dom-tom", "métropole", "metropole")
SIRET_COUNTRY_ALIASES = {
    "FRANCE": "FR", "BELGIQUE": "BE", "BELGIUM": "BE",
    "ESPAGNE": "ES", "SPAIN": "ES", "MAROC": "MA", "MOROCCO": "MA",
    "COTE D'IVOIRE": "CI", "CÔTE D'IVOIRE": "CI", "IVORY COAST": "CI",
    "MONACO": "MC", "SUISSE": "CH", "SWITZERLAND": "CH",
    "LUXEMBOURG": "LU", "ALLEMAGNE": "DE", "GERMANY": "DE",
    "ITALIE": "IT", "ITALY": "IT", "PORTUGAL": "PT",
    "ROYAUME-UNI": "GB", "UNITED KINGDOM": "GB",
}


def siret_country(record) -> str:
    """Pays ISO qui décide du contrôle du SIRET, '' si aucun ne s'applique.

    EBP se sert du pays du tiers ; à défaut, la territorialité nationale
    (France, DOM-TOM) vaut France. Une territorialité étrangère sans pays
    laisse le contrôle inactif, comme CheckSiret 0x06000038.
    """
    record = record or {}
    country = _text(record.get("country")).strip().upper()
    if country:
        return SIRET_COUNTRY_ALIASES.get(country, country[:2])
    territoriality = _text(record.get("territoriality")).strip()
    if territoriality.casefold() in SIRET_NATIONAL_TERRITORIALITIES:
        return "FR"
    if territoriality.casefold() == "monaco":
        return "MC"
    return ""


def siret_problem(siret, record=None):
    """Message d'erreur du contrôle SIRET d'EBP, ou None si acceptable.

    Un SIRET vide n'est pas signalé ici : la présence est contrôlée par les
    règles qui l'exigent (société émettrice, entreprise). Un pays hors du
    périmètre FR/ES n'est jamais bloqué, comme dans l'original.
    """
    digits = "".join(ch for ch in str(siret or "") if ch.isdigit())
    if not digits:
        return None
    if is_private_individual(record):
        # La case « Client particulier » dispense la fiche de tout contrôle
        # SIRET, même si un numéro a été saisi.
        return None
    country = siret_country(record)
    if country in SIRET_UNCHECKED_COUNTRIES:
        return None
    expected = SIRET_CHECKED_LENGTHS.get(country)
    if expected is None:
        return None
    if len(digits) != expected:
        return f"Le SIRET doit comporter {expected} chiffres pour ce pays."
    # EBP vérifie en plus le SIREN de 9 chiffres (Utils.CheckSiren) avant la
    # clé du SIRET complet. Le dossier de démonstration porte des SIRET
    # synthétiques dont le SIREN n'est pas une clé Luhn : la reconstruction
    # garde donc le contrôle du SIRET complet (14 chiffres) sans ajouter ce
    # second contrôle, pour ne pas bloquer des fiches existantes.
    if not luhn_ok(digits):
        return "La clé du SIRET est invalide (contrôle de Luhn)."
    return None


def siret_is_checked(record=None) -> bool:
    """Vrai quand EBP contrôle réellement le SIRET de ce pays."""
    country = siret_country(record)
    return country in SIRET_CHECKED_LENGTHS


DEFAULT_PRICE_LISTS = [
    "Tarif général", "Tarif revendeur", "Tarif grand compte", "Tarif export",
]
DEFAULT_STOREHOUSES = ["Dépôt principal", "Dépôt atelier", "Dépôt expédition"]
DEFAULT_STOCK_DESTINATIONS = [
    "Marchandise", "Produit fini", "Matière première", "Emballage",
    "Produit intermédiaire",
]
DEFAULT_STOCK_REASONS = [
    "Ajustement manuel", "Casse", "Perte", "Correction d'inventaire",
    "Retour atelier", "Autre",
]
DEFAULT_UNITS = [{"code": code, "label": label} for code, label in UNITS]

# Chaque liste dit où elle est proposée, quels champs elle alimente et
# comment suivre un renommage. Les chemins de `cascade` désignent une ou
# plusieurs fiches du dossier : la modification d'un libellé met à jour les
# fiches déjà saisies au lieu de laisser une valeur orpheline.
CHOICE_LIST_GROUPS = [
    ("intervenants", "Intervenants", "Fonctions, équipes et disponibilité"),
    ("contacts", "Contacts & tiers", "Civilités, fonctions et catégories de tiers"),
    ("planning", "Planification", "Types de séance et modes d'exécution"),
    ("articles", "Articles & stocks", "Dépôts, destinations et unités"),
    ("reglements", "Règlements", "Modes de règlement et de remise"),
    ("general", "Général", "Formes juridiques, axes et main d'œuvre"),
]
CHOICE_LIST_SPECS = {
    "colleague_roles": {
        "label": "Fonctions d'intervenant",
        "group": "intervenants",
        "description": ("Les fonctions proposées dans la fiche d'un intervenant "
                        "(formateur, commercial, technicien…)."),
        "usage": "Fiche intervenant > Fonction",
        "defaults": list(COLLEAGUE_ROLES),
        "cascade": [("colleagues", "role")],
    },
    "colleague_teams": {
        "label": "Équipes d'intervenant",
        "group": "intervenants",
        "description": ("Les équipes ou pôles auxquels un intervenant peut être "
                        "rattaché ; ce champ sert aux filtres de l'agenda."),
        "usage": "Fiche intervenant > Équipe",
        "defaults": list(COLLEAGUE_TEAMS),
        "cascade": [("colleagues", "team")],
    },
    "contact_civilities": {
        "label": "Civilités",
        "group": "contacts",
        "description": "Les civilités proposées sur les contacts d'un tiers.",
        "usage": "Fiche tiers > Adresses & Contacts",
        "defaults": list(DEFAULT_CONTACT_CIVILITIES),
        "cascade": [("partners", "contacts", "civility")],
    },
    "contact_functions": {
        "label": "Fonctions de contact",
        "group": "contacts",
        "description": ("Les fonctions proposées pour les contacts illimités "
                        "d'un client ou d'un fournisseur."),
        "usage": "Fiche tiers > Adresses & Contacts",
        "defaults": list(DEFAULT_CONTACT_FUNCTIONS),
        "cascade": [("partners", "contacts", "function")],
    },
    "price_lists": {
        "label": "Catégories tarifaires",
        "group": "contacts",
        "description": ("Les tarifs dans lesquels un client peut être classé. "
                        "Une fiche conserve son tarif après un renommage."),
        "usage": "Fiche tiers et fiche famille de tiers",
        "defaults": list(DEFAULT_PRICE_LISTS),
        "cascade": [("partners", "price_list"),
                    ("partner_families", "price_list"),
                    ("documents", "price_list")],
    },
    "legal_forms": {
        "label": "Formes juridiques",
        "group": "contacts",
        "description": ("Formes juridiques de la société et des tiers. "
                        "Elles figurent dans les mentions imprimées."),
        "usage": "Paramètres société et fiche tiers",
        "defaults": list(DEFAULT_LEGAL_FORMS),
        "cascade": [("settings", "company", "legal_form"),
                    ("partners", "legal_form")],
    },
    "planning_event_types": {
        "label": "Types de séance",
        "group": "planning",
        "description": ("Types proposés lors de la réservation d'un créneau "
                        "(formation, coaching, réunion…)."),
        "usage": "Planification > Fiche d'un créneau",
        "defaults": list(PLANNING_EVENT_TYPES),
        "cascade": [("planning_slots", "event_type")],
    },
    "planning_modes": {
        "label": "Modes de séance",
        "group": "planning",
        "description": "Modes d'exécution proposés pour un créneau.",
        "usage": "Planification > Fiche d'un créneau",
        "defaults": list(PLANNING_MODES),
        "cascade": [("planning_slots", "mode")],
    },
    "storehouses": {
        "label": "Dépôts",
        "group": "articles",
        "description": ("Dépôts proposés sur les articles, les mouvements et "
                        "les inventaires."),
        "usage": "Fiche article, stock et inventaire",
        "defaults": list(DEFAULT_STOREHOUSES),
        "cascade": [("items", "storehouse"),
                    ("inventories", "storehouse"),
                    ("stock_movements", "storehouse")],
    },
    "stock_destinations": {
        "label": "Destinations de stock",
        "group": "articles",
        "description": ("Destination comptable d'un article : marchandise, "
                        "produit fini, matière première…"),
        "usage": "Fiche article > Comptabilité & paramètres",
        "defaults": list(DEFAULT_STOCK_DESTINATIONS),
        "cascade": [("items", "stock_destination")],
    },
    "stock_reasons": {
        "label": "Motifs de mouvement de stock",
        "group": "articles",
        "description": ("Motifs proposés lors d'un ajustement manuel du stock "
                        "(casse, perte, correction d'inventaire…)."),
        "usage": "Fiche article > Mouvement de stock",
        "defaults": list(DEFAULT_STOCK_REASONS),
        "cascade": [],
    },
    "payment_modes": {
        "label": "Modes de règlement",
        "group": "reglements",
        "description": ("Modes de règlement proposés sur les tiers et les "
                        "pièces (virement, chèque, carte…)."),
        "usage": "Fiche tiers, pièce et saisie d'un règlement",
        "defaults": list(PAYMENT_MODES),
        "cascade": [("partners", "settlement_mode"),
                    ("partner_families", "settlement_mode"),
                    ("documents", "payment_mode"),
                    ("settlements", "mode"),
                    ("commitments", "mode")],
    },
    "remittance_modes": {
        "label": "Modes de remise",
        "group": "reglements",
        "description": ("Supports déposés en banque lors d'une remise "
                        "(chèques, LCR, SEPA…)."),
        "usage": "Saisie d'un règlement et remises en banque",
        "defaults": list(REMITTANCE_MODES),
        "cascade": [("settlements", "remittance_mode"),
                    ("commitments", "remittance_mode"),
                    ("documents", "remittance_mode")],
    },
    "analytical_axis_kinds": {
        "label": "Types d'axe analytique",
        "group": "general",
        "description": "Types proposés lors de la création d'un axe analytique.",
        "usage": "Sections analytiques",
        "defaults": list(ANALYTICAL_AXIS_TYPES),
        "cascade": [("analytical_axes", "kind")],
    },
    "labor_modes": {
        "label": "Modes de main d'œuvre",
        "group": "general",
        "description": ("Modes de calcul de la main d'œuvre d'un ouvrage : "
                        "taux horaire ou forfait."),
        "usage": "Fiche article > Ouvrage & assemblage",
        "defaults": list(LABOR_MODES),
        "cascade": [("items", "labor_mode")],
    },
    "units": {
        "label": "Unités de vente et d'achat",
        "group": "articles",
        "description": ("Unités de vente et d'achat proposées sur les articles. "
                        "Le code d'unité fait 1 à 3 caractères (U, KGM, HUR…)."),
        "usage": "Fiche article et lignes de pièce",
        "defaults": [dict(unit) for unit in DEFAULT_UNITS],
        "cascade": [],
        "units": True,
    },
}


def choice_list_spec(name):
    return CHOICE_LIST_SPECS.get(name)


def default_choice_lists():
    """Copie neuve des listes, pour qu'un dossier ne partage pas leur état."""
    return {name: [dict(value) if isinstance(value, dict) else value
                   for value in spec["defaults"]]
            for name, spec in CHOICE_LIST_SPECS.items()}
# Familles d'articles : l'original EBP possède ItemFamily et ItemSubFamily.
# Gestion Plus conserve le nom de la famille sur l'article (compatibilité avec
# les dossiers existants) et tient en plus un référentiel créable depuis
# l'écran « Familles & tarifs ». Une sous-famille pointe vers sa famille mère.
DEFAULT_ITEM_FAMILY_NAMES = [
    "Mobilier", "Lumière", "Textile", "Matières premières", "Services", "Divers",
]

# Paramètres qu'une famille transmet à ses articles. Lus dans l'IL de
# ItemEntityBase.LoadFamilyInfos / DoLoadFamilyInfos (voir MECHANICS.md).
# None ou "" = « non défini » : l'article garde sa valeur.
ITEM_FAMILY_SETTINGS = {
    "charge_rate": None,          # % frais généraux   -> Item.Prices.ChargeRate
    "margin_rate": None,          # % marge            -> Item.Prices.InterestRate
    "vat_rate": None,             # taux de TVA        -> Item.Prices.VatId
    "account_sale": "701000",     # compte vente       -> Item.Accounts.Account
    "account_purchase": "607000",  # compte achat      -> Item.Accounts.PurchaseAccount
    "account_service": "706000",  # vente service      -> ItemFamilyAccount.ServiceAccount
    "account_purchase_service": "606000",  # achat service -> PurchaseServiceAccount
    # Compte de stock et compte de variation propres à la famille. Vides, ils
    # laissent la fiche article utiliser ses propres comptes puis le compte
    # par destination (marchandise, matière première…).
    "stock_account": "",
    "stock_variation_account": "",
    "location": "",               # emplacement stock  -> Item.LocationId
    "manage_stock": None,         # bool               -> Item.ManageStock
    "allow_negative": None,       # bool               -> Item.AllowNegativeStock
    "supplier_id": "",            # fournisseur principal
    "ecotax": None,               # éco-contribution unitaire
    "usage": None,                # sélection achat / vente (None = hériter)
    # Section analytique par défaut -> Item.AnalyticAccounting.GridId.
    # Une chaîne vide ne transmet rien : l'article garde sa ventilation.
    "analytical_section_id": "",
}


def default_item_family_settings():
    return dict(ITEM_FAMILY_SETTINGS)


def default_item_families():
    return [
        {"id": f"FAM{index:03d}", "name": name, "parent_id": "", "description": "",
         "active": True, "created": dt.date.today().isoformat(),
         **default_item_family_settings()}
        for index, name in enumerate(DEFAULT_ITEM_FAMILY_NAMES, 1)
    ]


# Familles de tiers (clients / fournisseurs). L'original EBP tient une
# ThirdFamilyEntityBase par ThirdType et ThirdEntityBase.LoadFamilyInfos
# (0x0600D74C / RVA 6211404) recopie, quand la famille change :
# territorialité, remise, second taux de remise, mode d'expédition, tarif,
# escompte, mode et délai de règlement, commercial, souche de document,
# taxes, frais de facturation et couleur d'agenda. Gestion Plus reprend les
# réglages qu'il possède déjà sur la fiche tiers ; les autres restent des
# réglages de dossier.
PARTNER_FAMILY_KINDS = {"customer": "Client", "supplier": "Fournisseur"}
PARTNER_FAMILY_SETTINGS = {
    "price_list": "Tarif général",   # -> Third.PriceListCategoryId
    "discount": 0.0,                 # -> Third.DiscountRate
    "financial_discount": 0.0,       # -> Third.FinancialDiscountRate
    "settlement_mode": "Virement",   # -> Third.SettlementModeId
    "due_days": 30,                  # -> Third.PaymentDate
    "colleague": "",                 # -> Third.ColleagueId
}
PARTNER_FAMILY_NUMERIC = ("discount", "financial_discount", "due_days")


def default_partner_family_settings():
    return dict(PARTNER_FAMILY_SETTINGS)


def default_partner_families():
    """Référentiel vide : une famille de tiers est un choix explicite.

    Les dossiers importés qui portent déjà un libellé de famille sur un tiers
    sont repris par Dossier.ensure_partner_families().
    """
    return []


def partner_family_value(family, key):
    """Valeur d'un réglage de famille de tiers, ou None s'il n'est pas défini."""
    if not family:
        return None
    value = family.get(key)
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    return value


def apply_partner_family_to_partner(partner, family):
    """Recopie les réglages de la famille de tiers sur la fiche du tiers.

    Reproduit ThirdEntityBase.LoadFamilyInfos (0x0600D74C) : remise,
    escompte, tarif, mode et délai de règlement, commercial. La condition de
    règlement explicite est effacée pour que le délai hérité s'applique, comme
    PaymentDate dans l'original. Renvoie la liste des réglages appliqués.
    """
    applied = []
    if not partner or not family:
        return applied
    for key in PARTNER_FAMILY_SETTINGS:
        value = partner_family_value(family, key)
        if value is None:
            continue
        if key in PARTNER_FAMILY_NUMERIC:
            partner[key] = round(float(parse_number(value)), 4)
        else:
            partner[key] = str(value).strip()
        applied.append(key)
    partner["family"] = str(family.get("name", "")).strip()
    partner["family_id"] = str(family.get("id", "")).strip()
    # Le délai hérité doit primer sur une ancienne condition libre saisie.
    partner["payment_term"] = ""
    return applied


# ---------------------------------------------------------------------------
# Comptes : clés de l'énumération DefaultAccountType de l'original et
# construction du compte auxiliaire. Preuves IL dans MECHANICS.md §19.
# EBP ne code pas les numéros en dur : le dossier range les comptes par défaut
# sous ces clés. Les valeurs ci-dessous sont le jeu français livré avec la
# reconstruction ; seules les clés et les formules viennent de l'original.
# ---------------------------------------------------------------------------
THIRD_ACCOUNT_MAX_LENGTH = 15   # AccountsMaxLengthEntityMember.Initialize IL_0001
THIRD_ACCOUNT_MIN_LENGTH = 6    # même méthode, IL_000f
THIRD_ACCOUNT_RIGHT_PADDED = False  # IsAccountRightPaddedEntityMember.Initialize IL_0000

DEFAULT_ACCOUNTS = {
    # DefaultAccountType 0x04000afa..0x04000b50
    "customer_root": "411000",          # CustomerRootAccount
    "customer_aux_root": "411",         # CustomerAuxiliaryRootAccount
    "supplier_root": "401000",          # SupplierRootAccount
    "supplier_aux_root": "401",         # SupplierAuxiliaryRootAccount
    "sale_goods": "701000",             # SellingGoodsAccount
    "sale_services": "706000",          # SellingServicesAccount
    "purchase_goods": "607000",         # PurchaseGoodsAccount
    "purchase_services": "606000",      # PurchaseServicesAccount
    "subcontractor_goods": "604000",    # SubContractorGoodsAccount
    "subcontractor_services": "611000", # SubContractorServicesAccount
}

# ItemStockDestinationType 0x020000f4 : 1 Marchandise, 2 Produit fini,
# 3 Matière première, 4 Emballage, 5 Produit intermédiaire.
STOCK_ACCOUNT_KEYS = {
    "Marchandise": ("MerchandiseCurrentStockAccount", "MerchandiseStockVariationAccount"),
    "Produit fini": ("ManufacturedProductCurrentStockAccount",
                     "ManufacturedProductStockVariationAccount"),
    "Matière première": ("RawMaterialCurrentStockAccount", "RawMaterialStockVariationAccount"),
    "Emballage": ("PackingCurrentStockAccount", "PackingStockVariationAccount"),
    "Produit intermédiaire": ("IntermediateProductCurrentStockAccount",
                              "IntermediateProductStockVariationAccount"),
}
DEFAULT_STOCK_ACCOUNTS = {
    "Marchandise": ("37", "6037"),
    "Produit fini": ("355", "6035"),
    "Matière première": ("31", "6031"),
    "Emballage": ("32", "6032"),
    "Produit intermédiaire": ("33", "6033"),
}


def _account_text(value) -> str:
    """Normalise comme AccountNumberHelper.GetAccountNumber : A-Z et 0-9."""
    return "".join(ch for ch in str(value or "").upper()
                   if ch.isascii() and ch.isalnum())


def format_account_number(root, code, max_length=THIRD_ACCOUNT_MAX_LENGTH,
                          right_padded=THIRD_ACCOUNT_RIGHT_PADDED,
                          min_length=THIRD_ACCOUNT_MIN_LENGTH) -> str:
    """Compte racine + code, format {0}{1} de AccountNumberHelper.GetFormat.

    AccountNumberHelper.GetAccountNumber IL_001e..IL_0027 met en majuscules,
    retire les caractères hors du jeu autorisé puis coupe à AccountsMaxLength.
    Si l'option « compléter par des zéros » est active, IL_00a5..IL_00cf
    supprime les zéros de fin puis complète à droite avec des zéros jusqu'à
    la longueur minimale. L'option est fausse par défaut.
    """
    text = _account_text(root) + _account_text(code)
    if not text:
        return ""
    if len(text) > max_length:
        text = text[:max_length]
    if right_padded:
        text = text.rstrip("0")
        if len(text) < min_length:
            text = text.ljust(min_length, "0")
    return text


def partner_auxiliary_account(kind, code, root=None) -> str:
    root = root or ("411" if kind == "customer" else "401")
    return format_account_number(root, code)


def partner_contacts(partner, ensure_ids=True) -> list:
    """Contacts d'un tiers, avec un identifiant stable pour les courriers."""
    contacts = [c for c in ((partner or {}).get("contacts") or [])
                if isinstance(c, dict)]
    if ensure_ids:
        for contact in contacts:
            if not str(contact.get("id") or "").strip():
                contact["id"] = "C" + uuid.uuid4().hex[:8].upper()
    return contacts


def partner_contact(partner, contact_id=None):
    """Contact choisi, ou premier contact du tiers (règle des courriers)."""
    contacts = partner_contacts(partner)
    if not contacts:
        return None
    wanted = str(contact_id or "").strip()
    if wanted:
        for contact in contacts:
            if str(contact.get("id") or "") == wanted:
                return contact
    return contacts[0]


def contact_display(contact) -> str:
    """Nom lisible d'un contact : civilité, prénom puis nom."""
    if not isinstance(contact, dict):
        return ""
    return " ".join(part for part in (
        str(contact.get("civility") or "").strip(),
        str(contact.get("first_name") or "").strip(),
        str(contact.get("name") or "").strip()) if part)


def item_is_service(item) -> bool:
    return int((item or {}).get("type", 0) or 0) == 1


def item_sale_account(item) -> str:
    """Colonne de TVA choisie par ItemAccountEntity.OnInsertedIntoParentCollection.

    Vente bien : Vat.SellingGoodsAccount ; vente service : Vat.SellingServicesAccount
    (IL_0072..IL_007f de OnInsertedIntoParentCollection 0x06015088). L'article
    stocke le compte de la ligne de TVA qui le concerne.
    """
    item = item or {}
    if item_is_service(item):
        return str(item.get("account_service") or item.get("account_sale") or "")
    return str(item.get("account_sale") or "")


def item_purchase_account(item) -> str:
    item = item or {}
    if item_is_service(item):
        return str(item.get("account_purchase_service")
                   or item.get("account_purchase") or "")
    return str(item.get("account_purchase") or "")


# Nature d'une ligne d'achat qui n'est ni une matière première ni une
# marchandise : une immobilisation (compte 218…) ou une consommation
# (compte 606…). Une ligne sans nature reste une matière/marchandise et garde
# le compte d'achat de l'article.
PURCHASE_LINE_NATURES = ("", "Immobilisation", "Consommation")
PURCHASE_NATURE_ACCOUNTS = {
    "Immobilisation": "218000",
    "Consommation": "606000",
}


def line_purchase_nature(line) -> str:
    nature = str((line or {}).get("purchase_nature") or "").strip()
    return nature if nature in PURCHASE_LINE_NATURES else ""


def line_purchase_account(line, item=None) -> str:
    """Compte d'achat d'une ligne, nature d'achat comprise."""
    nature = line_purchase_nature(line)
    if nature:
        explicit = str((line or {}).get("purchase_account") or "").strip()
        return explicit or PURCHASE_NATURE_ACCOUNTS.get(nature, "")
    return item_purchase_account(item)


def comptes_tva_ligne(item,flow,rate):
    """Instantané du taux et des comptes de la ligne, jamais des autres taux."""
    profiles=(item or {}).get("vat_accounts_by_rate") or {}
    code=str(round(parse_number(rate)*100))
    if not isinstance(profiles,dict) or not any(isinstance(v,dict) and v.get(flow) for v in profiles.values()) or code=="0":
        return {}
    mapping=profiles.get(code) or {}
    choice=mapping.get(flow) if isinstance(mapping,dict) else None
    return {"taux":code,"sens":flow,**(choice if isinstance(choice,dict) else {})}


def imputation_base_ligne(line,flow,item):
    fallback=item_sale_account(item) if flow=="sale" else line_purchase_account(line,item)
    if flow=="purchase" and line_purchase_nature(line):
        return fallback
    tax=line.get("vat_profile_snapshot")
    if not tax:
        return fallback
    return tax.get("base","") if tax.get("sens")==flow and tax.get("taux")==str(round(parse_number(line.get("vat_rate"))*100)) else ""


def stock_account_keys(destination) -> tuple:
    return STOCK_ACCOUNT_KEYS.get(destination or "", ("", ""))


def stock_account_numbers(destination) -> tuple:
    return DEFAULT_STOCK_ACCOUNTS.get(destination or "", ("", ""))


def item_stock_accounts(dossier, item) -> tuple:
    """Compte de stock et de variation réellement utilisés par un article.

    Priorité : compte de l'article, puis compte de sa famille, puis compte
    par destination. Une famille peut ainsi porter 311100 « Matières
    premières » et un article précis 311200 « Bois », sans compte commun.
    """
    item = item or {}
    destination = item.get("stock_destination") or "Marchandise"
    default_stock, default_variation = stock_account_numbers(destination)
    family = None
    if dossier is not None:
        family = (dossier.item_family(item.get("family_id"))
                  if item.get("family_id") else None)
        if family is None and item.get("family"):
            family = dossier.item_family_by_name(item.get("family"))
    account = str(item.get("stock_account") or "").strip()
    variation = str(item.get("stock_variation_account") or "").strip()
    if not account and family:
        account = str(family.get("stock_account") or "").strip()
    if not variation and family:
        variation = str(family.get("stock_variation_account") or "").strip()
    return (account or default_stock, variation or default_variation)
# Un ouvrage (ou assemblage de fabrication) rassemble des matières premières et
# de la main d'œuvre. Il se facture en une seule ligne ; sa main d'œuvre est
# reprise à part dans le récapitulatif du document (« dont main d'œuvre »).
ASSEMBLY_TYPE = 3
# FixedPriceType (EBP.Invoicing.Module.Types.FixedPriceType, type 0x020000B1) :
# le membre Item.Prices.IsFixedPrice est un octet nullable ; l'absence de valeur
# (null) est le mode « Aucun ». Les cinq constantes suivent l'ordre de l'énumération.
FIXED_PRICE_TYPES = {
    "Prix de revient": 0,
    "Taux de marge": 1,
    "Marge HT": 2,
    "PV HT": 3,
    "PV TTC": 4,
}
FIXED_PRICE_MODE_BY_TYPE = {value: name for name, value in FIXED_PRICE_TYPES.items()}
FIXED_PRICE_MODE_DEFAULT = "Aucun"
FIXED_PRICE_MODES = (FIXED_PRICE_MODE_DEFAULT,) + tuple(FIXED_PRICE_TYPES)
ASSEMBLY_STOCK_DEPTH = 6
STATUS_LABELS = {0: "Actif", 1: "En sommeil", 2: "Bloqué"}
# Sections analytiques : un axe regroupe des sections (activité, site, projet…).
# Les écritures analytiques restent exportables séparément du FEC, qui doit
# conserver exactement ses 18 colonnes légales.


# ---------------------------------------------------------------------------
# petits utilitaires partages par l'interface
# ---------------------------------------------------------------------------
def today() -> dt.date:
    return dt.date.today()


def iso(d) -> str:
    if isinstance(d, str):
        return d
    return d.isoformat() if d else ""


def parse_date(value, default=None):
    if isinstance(value, dt.date):
        return value
    if not value:
        return default
    txt = str(value).strip()
    if "T" in txt:
        try:
            return dt.datetime.fromisoformat(txt.replace("Z", "+00:00")).date()
        except ValueError:
            pass
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return dt.datetime.strptime(txt[:10] if len(txt) >= 10 and fmt == "%Y-%m-%d" else txt, fmt).date()
        except ValueError:
            pass
    return default


def fr_date(value, short=False):
    d = parse_date(value)
    if not d:
        return ""
    return d.strftime("%d/%m/%Y") if not short else d.strftime("%d/%m/%y")


def money(value, symbol="€") -> str:
    """Montant affiché avec le réglage du dossier (3 décimales par défaut).

    SettingsOptionsComplexEntityMember.CreateMembers (0x060062D1) initialise
    AmountDecimalNumber avec 3 (IL_096F..IL_0975). Le dossier peut choisir
    de 0 à 3 décimales ; ``apply_display_settings`` met à jour le module.
    """
    try:
        value = float(value or 0)
    except (TypeError, ValueError):
        txt = f"{0:,.{AMOUNT_DECIMALS}f}".replace(",", " ").replace(".", ",")
        return f"{txt} {symbol}".strip()
    txt = f"{value:,.{AMOUNT_DECIMALS}f}".replace(",", " ").replace(".", ",")
    return f"{txt} {symbol}".strip()


def qty_text(value) -> str:
    """Quantité avec MaxShownDecimalsInInvoicing = 5 (InvoicingOptionsEntity..cctor)."""
    return number_fr(value, QTY_DECIMALS)


def price_text(value) -> str:
    """Prix unitaire avec MaxShownDecimalsInInvoicing = 5 (0x060065BB)."""
    return number_fr(value, PRICE_DECIMALS)


def number_fr(value, decimals=None) -> str:
    if decimals is None:
        decimals = AMOUNT_DECIMALS
    try:
        value = float(value or 0)
    except (TypeError, ValueError):
        return "0"
    txt = f"{value:,.{int(decimals)}f}".replace(",", " ").replace(".", ",")
    return txt


def pct_text(value) -> str:
    """Taux lisible : 8,00 devient 8, 5,50 devient 5,5, 2,10 reste 2,1."""
    text = number_fr(value, 2).rstrip("0").rstrip(",")
    return text or "0"


def parse_number(value, default=0.0) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    if value is None:
        return default
    txt = str(value).strip().replace("€", "").replace(" ", "").replace("\u00a0", "")
    txt = txt.replace(",", ".")
    try:
        return float(txt)
    except ValueError:
        return default


def normalise_linked_items(rows) -> list:
    """Liste optionnelle d'articles liés à un client.

    Chaque ligne garde la référence du client, un prix négocié facultatif et
    une remise facultative. Un prix vide signifie « tarif général » : la
    liaison ne force donc jamais un prix. Les doublons sont ignorés ici ; la
    validation de la fiche les refuse explicitement.
    """
    if isinstance(rows, str):
        try:
            rows = json.loads(rows)
        except (TypeError, ValueError):
            rows = []
    if isinstance(rows, dict):
        rows = list(rows.values())
    if not isinstance(rows, list):
        return []
    out = []
    for raw in rows:
        if not isinstance(raw, dict):
            continue
        item_id = str(raw.get("item_id") or raw.get("id") or "").strip().upper()
        if not item_id:
            continue
        price_raw = raw.get("price", raw.get("pu_ht"))
        price = None if price_raw in (None, "") else max(0.0, parse_number(price_raw))
        discount = min(100.0, max(0.0, parse_number(
            raw.get("discount", raw.get("discount_rate")))))
        out.append({
            "item_id": item_id,
            "reference": str(raw.get("reference") or raw.get("customer_reference") or "").strip(),
            "price": price,
            "discount": round(discount, 4),
            "note": str(raw.get("note") or "").strip(),
        })
    return out


def round2(value) -> float:
    return round(float(value or 0) + 1e-9, 2)


def round_amount(value) -> float:
    """Arrondi de publication d'un montant à la précision du dossier.

    Preuve IL : SettingsOptionsComplexEntityMember.CreateMembers
    (0x060062D1 / RVA 0x23ADE4) appelle InitializeDecimalNumberMember sur
    AmountDecimalNumber avec ldc.i4.3 (IL_096F..IL_0975), soit la liste 0..3
    et un défaut de 3. Les calculs gardent 8 décimales
    (PricesCalculateHelper.CalculateAmounts 0x06006F03 fixe
    DecimalNumber = 8 le temps du calcul) puis le montant est ramené à la
    précision du membre, choisie par le propriétaire du dossier.
    """
    return round(float(value or 0) + 1e-9, AMOUNT_DECIMALS)


def round8(value) -> float:
    """Précision interne de l'original : 8 décimales."""
    return round(float(value or 0) + 1e-12, CALC_DECIMALS)


def round_half_away(value, digits: int) -> float:
    """Arrondi de l'original : Math.Round(..., MidpointRounding.AwayFromZero).

    Les appels IL de StockManager.UpdateNextStockMovement (0x0600C920 /
    RVA 0x577C18) passent toujours `ldc.i4.1` comme MidpointRounding, soit
    AwayFromZero. Le `round()` de Python arrondit les .5 au pair : on utilise
    donc Decimal pour reproduire exactement le demi-arrondi supérieur.
    """
    quantum = Decimal(1).scaleb(-int(digits))
    return float(Decimal(str(float(value or 0))).quantize(quantum, rounding=ROUND_HALF_UP))


def round_half_even(value, digits: int) -> float:
    """Arrondi de `Math.Round(decimal, int)` : au plus proche, égalité au pair.

    L'IL de `PricesCalculateHelper.UpdatePriceAmountWithDiscount`
    (0x06006F0F / RVA 0x30CB00, IL_088E–IL_0893) appelle la surcharge à deux
    arguments, qui vaut `MidpointRounding.ToEven`. C'est la précision du
    membre prix (`DecimalEntityMember.DecimalNumber`) qui est passée en second
    argument ; le prix net HT suit donc cet arrondi.
    """
    quantum = Decimal(1).scaleb(-int(digits))
    return float(Decimal(str(float(value or 0))).quantize(quantum, rounding=ROUND_HALF_EVEN))


def pump_decimal_count(use_max_precision=None) -> int:
    """Nombre de décimales du PUMP, lu dans ItemToUpdate.get_PumpDecimalNumber."""
    if use_max_precision is None:
        use_max_precision = USE_MAX_PRECISION_FOR_PUMP
    return PUMP_DECIMALS_MAX if use_max_precision else PRICE_DECIMALS


def _sales_settings(settings) -> dict:
    """Accepte soit le dictionnaire du dossier, soit son bloc ``sales``."""
    if isinstance(settings, dict) and isinstance(settings.get("sales"), dict):
        return settings["sales"]
    return settings if isinstance(settings, dict) else {}


def analytic_accounting_enabled(settings) -> bool:
    """Option InvoicingModuleOptions.IsAnalyticAccountingEnabled (0x060006BF)."""
    return bool(_sales_settings(settings).get("analytic_accounting", True))


def analytic_on_document_line_enabled(settings) -> bool:
    """Option IsAnalyticOnDocumentLineEnabled (0x060006C9), qui rend la table
    TradeDocumentLineAnalyticAffectation visible et alimentée."""
    return bool(_sales_settings(settings).get("analytic_on_document_line", True))


def round_net_price_enabled(settings) -> bool:
    """Réglage RoundNetPriceVatExcluded (vrai par défaut, IL_169A)."""
    sales = _sales_settings(settings)
    return bool(sales.get("round_net_price_vat_excluded",
                          ROUND_NET_PRICE_VAT_EXCLUDED_DEFAULT))


def net_price_decimals(settings) -> int:
    """Précision du prix net unitaire HT.

    5 décimales quand RoundNetPriceVatExcluded est vrai (le prix est arrondi),
    8 décimales quand il est faux : c'est le sens de
    ``PriceMemberNeedToBeWithFullDecimals`` (0x060122D7) qui rend vrai pour le
    membre ``BaseNetPriceVatExcluded`` seulement si le réglage est faux.
    """
    return PRICE_DECIMALS if round_net_price_enabled(settings) else NET_PRICE_FULL_DECIMALS


def net_unit_price(pu_ht, discount=0.0, decimals=None) -> float:
    """Prix net unitaire HT après remise de ligne, à la précision du membre.

    L'original calcule ``prix de base x (1 - remise ligne / 100)`` puis arrondit
    ce membre à ``DecimalNumber`` décimales : 5 par défaut, 8 si
    ``RoundNetPriceVatExcluded`` est faux. La quantité multiplie ensuite ce prix
    net déjà arrondi (et non le prix brut).
    """
    if decimals is None:
        decimals = PRICE_DECIMALS
    return round_half_even(parse_number(pu_ht) * (1 - parse_number(discount) / 100.0),
                           int(decimals))


# ---------------------------------------------------------------------------
# Tarifs : fenêtre de validité, ciblage, ordre de priorité et remise
#
# Règles lues dans EBP.Invoicing.Module.Helpers.PriceListHelper
# (TypeDef 0x0200071B, 68 méthodes) sur l'IL archivé du module 24.1.9790.0 :
#   - IsInFromToInterval      0x06006EDD / RVA 0x2FCE34 : la valeur doit tomber
#     dans [From, To] ; chaque borne est nullable, une borne vide ne limite
#     rien (IL_00D3..IL_0101, IL_0115, IL_0141..IL_0180).
#   - ComparePriceListByDate  0x06006EDC / RVA 0x2FCAE8 : StartValidityDate
#     décroissante (le tarif commencé le plus récemment d'abord), les tarifs
#     sans date après, égalité tranchée par Id (IL_0071..IL_0134).
#   - GetPriceListIdsFor*     0x06006EBE..0x06006ED2 : les cibles d'un tarif
#     (client, famille, sous-famille, catégorie, commercial, article, famille
#     d'article, sous-famille d'article, gamme, client+article).
#   - GetResultAmounts        0x06006EE8 / RVA 0x2FECC4 : remise en montant
#     `prix - remise` (IL_0345..IL_0377) ou en pourcentage
#     `1 - remise/100` puis `prix x facteur x quantité` (IL_041C..IL_0493).
# ---------------------------------------------------------------------------
TARIFF_INCLUSION_KINDS = (
    ("all", "Tous les clients", "aucune restriction"),
    ("partner", "Un client", "GetPriceListIdsForThird 0x06006EBE / 0x2F9784"),
    ("partner_family", "Une famille de clients",
     "GetPriceListIdsForThirdFamily 0x06006EC0 / 0x2F9940"),
    ("partner_category", "Une catégorie tarifaire de clients",
     "GetPriceListIdsForThirdPriceListCategory 0x06006EC4 / 0x2F9C54"),
    ("colleague", "Un commercial",
     "GetPriceListIdsForColleague 0x06006EC6 / 0x2F9DB4"),
    ("item", "Un article", "GetPriceListIdsForItem 0x06006ECA / 0x2FA228"),
    ("item_family", "Une famille d'articles",
     "GetPriceListIdsForItemFamily 0x06006ECC / 0x2FA648"),
    ("item_subfamily", "Une sous-famille d'articles",
     "GetPriceListIdsForItemSubFamily 0x06006ECE / 0x2FA7A8"),
    ("partner_item", "Un client et un article",
     "GetPriceListIdsForThirdAndItem 0x06006ED2 / 0x2FAB2C"),
)
TARIFF_INCLUSION_LABELS = {key: label for key, label, _why in TARIFF_INCLUSION_KINDS}
TARIFF_DISCOUNT_MODES = {"percent": "Pourcentage", "amount": "Montant"}


def tariff_window_ok(tariff, on_date=None) -> bool:
    """Le tarif couvre-t-il cette date ?

    ``IsInFromToInterval`` (0x06006EDD) compare la valeur à ``From`` puis à
    ``To`` en ignorant une borne vide : début et fin sont inclusifs.
    """
    day = on_date if isinstance(on_date, dt.date) else parse_date(on_date, today())
    if day is None:
        day = today()
    start = parse_date(tariff.get("start"))
    end = parse_date(tariff.get("end"))
    if start is not None and day < start:
        return False
    if end is not None and day > end:
        return False
    return True


def tariff_sort_key(tariff):
    """Ordre de ``ComparePriceListByDate`` (0x06006EDC).

    Date de début décroissante, les tarifs sans date après ceux qui en ont
    une, puis l'identifiant pour départager deux dates égales.
    """
    start = parse_date(tariff.get("start"))
    return (0 if start is not None else 1,
            -start.toordinal() if start is not None else 0,
            str(tariff.get("id") or ""))


def normalise_tariff(raw) -> dict:
    """Nettoie une définition de tarif avant de la ranger dans le dossier."""
    raw = raw if isinstance(raw, dict) else {}
    prices = {}
    for item_id, value in (raw.get("prices") or {}).items():
        key = str(item_id or "").strip().upper()
        if not key:
            continue
        amount = parse_number(value, None)
        if amount is None:
            continue
        prices[key] = round_half_away(amount, PRICE_DECIMALS)
    target = raw.get("target") if isinstance(raw.get("target"), dict) else {}
    kind = str(target.get("kind") or "all").strip()
    if kind not in TARIFF_INCLUSION_LABELS:
        kind = "all"
    mode = str(raw.get("discount_mode") or "percent").strip()
    if mode not in TARIFF_DISCOUNT_MODES:
        mode = "percent"
    return {
        "id": str(raw.get("id") or "").strip() or uid("TAR"),
        "name": str(raw.get("name") or "").strip() or "Tarif sans nom",
        "start": str(raw.get("start") or "").strip(),
        "end": str(raw.get("end") or "").strip(),
        "target": {"kind": kind,
                   "value": str(target.get("value") or "").strip()},
        "discount_mode": mode,
        "discount": max(0.0, parse_number(raw.get("discount"))),
        "prices": prices,
        "active": bool(raw.get("active", True)),
    }


def pump_after_stock_entry(old_qty, old_pump, qty, unit_cost,
                           stock_charge_amount=0.0, use_max_precision=None) -> float:
    """PUMP après une entrée, avec la formule exacte de l'IL d'EBP 24.1.

    Preuves dans StockManager.UpdateNextStockMovement (0x0600C920 /
    RVA 0x577C18) :
      - Cost = round(UnitCost * Quantity, PricesDecimalNumber)  IL_1437..IL_14A6
      - StockValue = LastStockValue + Cost + StockChargeAmount   IL_15F1..IL_1674
      - RealStock = LastRealStock + Quantity                     IL_16CB..IL_170E
      - Pump = round(StockValue / RealStock, PumpDecimalNumber)  IL_137B..IL_13C4
      - si LastRealStock < 0 :
        Pump = UnitCost + round(abs(StockChargeAmount / Quantity)) IL_1759..IL_17D4
    Les arrondis utilisent MidpointRounding.AwayFromZero (ldc.i4.1).
    """
    pump_decimals = pump_decimal_count(use_max_precision)
    old_qty = parse_number(old_qty)
    old_pump = parse_number(old_pump)
    qty = parse_number(qty)
    unit_cost = parse_number(unit_cost)
    charge = parse_number(stock_charge_amount)
    if qty == 0:
        return round_half_away(old_pump, pump_decimals)
    new_qty = old_qty + qty
    if old_qty >= 0 and new_qty > 0:
        # L'original part de la valeur de stock précédente, y ajoute le coût
        # d'entrée arrondi puis les frais d'approche, et divise par le stock réel.
        cost = round_half_away(unit_cost * qty, PRICE_DECIMALS)
        last_stock_value = old_qty * old_pump
        stock_value = last_stock_value + cost + charge
        return round_half_away(stock_value / new_qty, pump_decimals)
    if old_qty < 0 and qty > 0:
        # Stock négatif avant l'entrée : le PUMP devient le coût unitaire de
        # l'entrée, plus la part de frais d'approche par unité.
        per_unit_charge = round_half_away(abs(charge / qty), pump_decimals)
        return unit_cost + per_unit_charge
    return round_half_away(old_pump, pump_decimals)


# ---------------------------------------------------------------------------
# Ouvrages / assemblages : matières premières + main d'œuvre
# ---------------------------------------------------------------------------
def normalise_components(components) -> list:
    """Nettoie la liste des matières premières d'un ouvrage.

    Chaque composant retient son article, sa quantité et son prix unitaire
    (coût matière). Un prix à zéro laisse le modèle utiliser le prix d'achat
    ou le PUMP de l'article au moment du calcul.
    """
    out = []
    for raw in components or []:
        if not isinstance(raw, dict):
            continue
        item_id = str(raw.get("item_id") or raw.get("id") or "").strip().upper()
        if not item_id:
            continue
        qty = parse_number(raw.get("qty"), 1.0)
        if abs(qty) < 1e-9:
            continue
        out.append({
            "item_id": item_id,
            "qty": round(qty, QTY_DECIMALS),
            "price": round2(raw.get("price")),
            # Équivalent local de `FixedQuantity && ExcludeFixedQuantityForPrice`
            # (PricesCalculateHelper.CalculatePricesWithComponents, IL_005D–IL_007B) :
            # la matière reste dans l'ouvrage mais n'entre pas dans son prix.
            "exclude_price": bool(raw.get("exclude_price")),
        })
    return out


def item_is_assembly(item) -> bool:
    return bool(item) and int(item.get("type", 0) or 0) == ASSEMBLY_TYPE


def item_materials_cost(item) -> float:
    """Somme d'achat des matières premières d'une unité d'ouvrage.

    C'est le `ComponentsPurchasePrice` de l'original :
    `Σ (ItemPurchasePrice × Quantity)` pour les composants qui participent au
    prix (`PricesCalculateHelper.CalculatePricesWithComponents`, IL_00DE–IL_013E).
    Les matières marquées « exclues du prix » sont ignorées.
    """
    if not item:
        return 0.0
    total = 0.0
    for comp in normalise_components(item.get("components")):
        if comp.get("exclude_price"):
            continue
        total += parse_number(comp.get("qty")) * parse_number(comp.get("price"))
    return round2(total)


def item_overhead_amount(item) -> float:
    """Frais généraux de l'ouvrage : `matières × taux / 100`.

    Lu dans `PricesCalculateHelper.CalculatePrices` (`0x06006F01`) :
    `ChargeAmount = PurchasePrice × ChargeRate / 100` (IL_0472–IL_04B6), puis
    `CostPrice = PurchasePrice + ChargeAmount` (IL_05D6–IL_062B).
    """
    if not item:
        return 0.0
    materials = item_materials_cost(item)
    rate = parse_number(item.get("charge_rate"))
    return round2(materials * rate / 100.0)


def item_labor_amount(item) -> float:
    """Main d'œuvre HT d'une unité d'ouvrage (taux horaire ou forfait)."""
    if not item:
        return 0.0
    stored = parse_number(item.get("labor_amount"))
    if stored:
        return round2(stored)
    if str(item.get("labor_mode") or "Taux horaire") == "Forfait":
        return round2(item.get("labor_forfait"))
    return round2(parse_number(item.get("labor_hours")) * parse_number(item.get("labor_rate")))


def item_assembly_cost(item) -> float:
    """Prix de revient de l'ouvrage.

    L'original calcule `PurchasePrice` (somme des matières), puis
    `CostPrice = PurchasePrice + ChargeAmount` ; la main d'œuvre est l'ajout
    local de Gestion Plus, après les frais généraux.
    """
    return round2(item_materials_cost(item) + item_overhead_amount(item)
                  + item_labor_amount(item))


def item_usage(item) -> str:
    """Sélection achat / vente d'un article : both, sale ou purchase.

    Les dossiers antérieurs n'ont pas la clé : l'article reste proposé dans
    les deux flux, comme avant. Une valeur inconnue est également ramenée à
    « both » pour ne jamais rendre une fiche article invisible.
    """
    usage = str((item or {}).get("usage") or "both").strip().lower()
    return usage if usage in ITEM_USAGES else "both"


def item_usage_label(item) -> str:
    return ITEM_USAGES[item_usage(item)]


def item_allowed_in_flow(item, flow) -> bool:
    """Vrai si l'article est sélectionnable dans le flux achat ou vente."""
    if not item:
        return True
    usage = item_usage(item)
    if str(flow or "") == "purchase":
        return usage in ("both", "purchase")
    if str(flow or "") == "sale":
        return usage in ("both", "sale")
    return True


def item_unit_cost(item) -> float:
    """Coût unitaire réel : matières + main d'œuvre pour un ouvrage."""
    if not item:
        return 0.0
    if item_is_assembly(item):
        cost = item_assembly_cost(item)
        if cost:
            return cost
    return parse_number(item.get("pump") or item.get("purchase_price"))


def item_fixed_price_type(item):
    """Code `FixedPriceType` d'un article, ou None pour « Aucun ».

    Lu dans `EBP.Invoicing.Module.Types.FixedPriceType` (`0x020000B1`) et dans
    `ItemPriceComplexEntityMemberBase.IsFixedPrice` (champ `0x04006661`, octet
    nullable). L'ordre de l'énumération est CostPrice 0, InterestRate 1,
    InterestAmount 2, SalePriceVatExcluded 3, SalePriceVatIncluded 4.
    """
    if not item:
        return None
    mode = str(item.get("fixed_mode") or "Aucun").strip()
    return FIXED_PRICE_TYPES.get(mode)


def item_price_values(item) -> dict:
    """Prix de revient, PV HT/TTC et marge d'une unité d'article.

    Formules de `PricesCalculateHelper.CalculatePrices` (`0x06006F01` /
    RVA `0x304888`) et de `ItemPriceComplexEntityMember.InternalCalculatePrices`
    (`0x060152D7` / RVA `0xA13C10`) :
      - `ChargeAmount = PurchasePrice × ChargeRate / 100` (IL_0472)
      - `CostPrice = PurchasePrice + ChargeAmount` (IL_05D6)
      - `SalePriceVatIncluded = SalePriceVatExcluded × (1 + TVA/100)`
      - `InterestAmount = SalePriceVatExcluded − CostPrice`
      - `InterestRate = InterestAmount / CostPrice × 100`
    La conversion achat/vente divise le prix d'achat avant les frais généraux.
    """
    purchase = parse_number((item or {}).get("purchase_price"))
    conversion = parse_number((item or {}).get("conversion"), 1) or 1
    charge = parse_number((item or {}).get("charge_rate"))
    labor = item_labor_amount(item) if item_is_assembly(item) else 0.0
    cost = (purchase / conversion) * (1 + charge / 100.0) + labor
    sale = parse_number((item or {}).get("sale_price_ht"))
    vat = parse_number((item or {}).get("vat_rate"))
    margin_amount = sale - cost
    return {
        "purchase_price": purchase,
        "conversion": conversion,
        "charge_rate": charge,
        "labor": labor,
        "cost": cost,
        "sale_price_ht": sale,
        "vat_rate": vat,
        "sale_price_ttc": sale * (1 + vat / 100.0),
        "margin_amount": margin_amount,
        "margin_rate": (margin_amount / cost * 100.0) if cost else 0.0,
    }


def apply_item_price_change(item, changed, previous=None):
    """Recalcule un article selon le mode « Fixer » et le champ modifié.

    Reproduit la branche de `ItemPriceComplexEntityMember.InternalCalculatePrices`
    (`0x060152D7` / RVA `0xA13C10`) :

    | Code | Mode | Règle quand le prix d'achat ou les frais changent |
    |---:|---|---|
    | 0 | Prix de revient | le prix de revient est tenu : `ChargeAmount = CostPrice − PurchasePrice` (IL_04C8), `ChargeRate = ChargeAmount / PurchasePrice × 100` (IL_0542) |
    | 1 | Taux de marge | le taux est tenu : `InterestAmount = CostPrice × InterestRate / 100` (IL_062B) |
    | 2 | Marge HT | la marge est tenue : `SalePriceVatExcluded = CostPrice + InterestAmount` (IL_0EC6) |
    | 3 | PV HT | le PV HT est tenu ; marge et taux sont recalculés |
    | 4 | PV TTC | le PV TTC est tenu ; `SalePriceVatExcluded = TTC / (1 + TVA/100)` |

    Aucun mode (`None`) laisse le PV HT saisi inchangé. Le prix de vente net est
    arrondi à la précision du membre prix (5 décimales, `PriceDecimalNumber`).
    Renvoie les valeurs à réécrire dans la fiche, sans modifier `item`.
    """
    current = item_price_values(item)
    before = previous if previous else current
    mode = item_fixed_price_type(item)
    new_mode = mode
    charge = current["charge_rate"]
    sale = current["sale_price_ht"]
    changed = str(changed or "")

    cost_fields = {
        "purchase_price", "conversion", "charge_rate", "type",
        "labor_mode", "labor_hours", "labor_rate", "labor_forfait",
    }
    if changed in cost_fields:
        if mode == 0 and changed in ("purchase_price", "conversion"):
            # Prix de revient tenu : les frais absorbent la variation d'achat.
            base = current["purchase_price"] / current["conversion"]
            if base > 0:
                charge = ((before["cost"] - current["labor"]) / base - 1.0) * 100.0
        charge = round_half_away(charge, PRICE_DECIMALS)
        cost = ((current["purchase_price"] / current["conversion"])
                * (1 + charge / 100.0) + current["labor"])
        if mode == 1:
            # Taux de marge tenu.
            sale = cost * (1 + before["margin_rate"] / 100.0)
        elif mode == 2:
            # Marge HT tenue.
            sale = cost + before["margin_amount"]
        elif mode == 4:
            # PV TTC tenu.
            if current["vat_rate"] != -100:
                sale = before["sale_price_ttc"] / (1 + current["vat_rate"] / 100.0)
    elif changed == "sale_price_ttc":
        # Saisie directe du prix TTC : le HT se déduit du taux de TVA et le
        # mode « Fixer » passe sur PV TTC, comme InternalCalculatePrices.
        new_mode = 4
        ttc = parse_number(item.get("sale_price_ttc"))
        vat = current["vat_rate"]
        sale = ttc / (1 + vat / 100.0) if vat != -100 else ttc
    elif changed == "sale_price_ht":
        sale = current["sale_price_ht"]
        if mode in (1, 2, 4):
            # Saisir le PV HT reprend la main : le mode devient « PV HT ».
            new_mode = 3
    elif changed == "vat_rate":
        if mode == 4 and current["vat_rate"] != -100:
            sale = before["sale_price_ttc"] / (1 + current["vat_rate"] / 100.0)
    elif changed == "margin_rate":
        new_mode = 1
        rate = parse_number(item.get("margin_rate"))
        sale = current["cost"] * (1 + rate / 100.0)
    elif changed == "margin_amount":
        new_mode = 2
        amount = parse_number(item.get("margin_amount"))
        sale = current["cost"] + amount
    elif changed == "fixed_mode":
        new_mode = mode
        if mode == 1:
            sale = current["cost"] * (1 + before["margin_rate"] / 100.0)
        elif mode == 2:
            sale = current["cost"] + before["margin_amount"]
        elif mode == 4 and current["vat_rate"] != -100:
            sale = before["sale_price_ttc"] / (1 + current["vat_rate"] / 100.0)

    sale = round_half_away(max(0.0, sale), PRICE_DECIMALS)
    cost = ((current["purchase_price"] / current["conversion"])
            * (1 + charge / 100.0) + current["labor"])
    margin_amount = round_half_away(sale - cost, PRICE_DECIMALS)
    margin_rate = (round_half_away(margin_amount / cost * 100.0, PRICE_DECIMALS)
                   if cost else 0.0)
    return {
        "fixed_mode": FIXED_PRICE_MODE_BY_TYPE.get(new_mode, FIXED_PRICE_MODE_DEFAULT),
        "charge_rate": charge,
        "sale_price_ht": sale,
        "margin_amount": margin_amount,
        "margin_rate": margin_rate,
    }


def item_main_supplier_id(item) -> str:
    """Fournisseur principal d'un article, à défaut son premier fournisseur."""
    suppliers = [s for s in (item or {}).get("suppliers", []) if s.get("supplier_id")]
    main = next((s for s in suppliers if s.get("main")), suppliers[0] if suppliers else None)
    return str(main.get("supplier_id")) if main else ""


def item_cost_with_fallback(dossier, item) -> float:
    """Coût d'un ouvrage avec le prix d'achat des composants si non saisi."""
    if not item:
        return 0.0
    if not item_is_assembly(item):
        return item_unit_cost(item)
    total = 0.0
    for comp in normalise_components(item.get("components")):
        if comp.get("exclude_price"):
            continue
        price = parse_number(comp.get("price"))
        if not price:
            component = dossier.item(comp.get("item_id")) if dossier else None
            price = parse_number((component or {}).get("pump") or
                                 (component or {}).get("purchase_price"))
        total += parse_number(comp.get("qty")) * price
    rate = parse_number(item.get("charge_rate"))
    return round2(total * (1 + rate / 100.0) + item_labor_amount(item))


def item_family_value(family, key):
    """Valeur d'un réglage de famille, ou None s'il n'est pas défini."""
    if not family:
        return None
    value = family.get(key)
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    return value


def apply_family_to_item(item, family, copy_empty=True):
    """Recopie les réglages définis de la famille sur l'article.

    Reproduit `ItemEntityBase.LoadFamilyInfos` (jeton 0x06014D8D / RVA
    0x9E3BC0) et `DoLoadFamilyInfos` (0x06014D90 / RVA 0x9E4EBC) :
      - % frais généraux puis % marge, avec recalcul du prix de vente ;
      - comptes comptables choisis selon le type (service ou marchandise) ;
      - TVA, éco-contribution, emplacement, gestion du stock et stock négatif ;
      - fournisseur principal ;
      - section analytique par défaut (Item.AnalyticAccounting.GridId).
    Une valeur absente de la famille laisse l'article inchangé. Pour les
    comptes, une valeur vide efface le compte de l'article quand le dossier
    accepte `copy_empty_values_from_family` (défaut vrai, lu dans
    ItemOptionsComplexEntityMember.CreateMembers 0x060063D2 / RVA 0x23Bxxx).
    """
    applied = []
    if not item or not family:
        return applied
    itype = int(item.get("type", 0) or 0)
    service = itype == 1

    charge = item_family_value(family, "charge_rate")
    margin = item_family_value(family, "margin_rate")
    if charge is not None:
        item["charge_rate"] = round(float(parse_number(charge)), PRICE_DECIMALS)
        applied.append("frais généraux")
    if margin is not None:
        item["margin_rate"] = round(float(parse_number(margin)), PRICE_DECIMALS)
        applied.append("taux de marge")
    if charge is not None or margin is not None:
        # Prix de revient = PA / conversion x (1 + frais généraux / 100)
        # PV HT = prix de revient x (1 + taux de marge / 100). Un taux de
        # marge à 0 est une valeur fixée : le PV HT devient le prix de revient.
        conversion = parse_number(item.get("conversion"), 1) or 1
        cost = parse_number(item.get("purchase_price")) / conversion
        cost = cost * (1 + parse_number(item.get("charge_rate")) / 100.0)
        if margin is not None:
            rate = parse_number(item.get("margin_rate"))
            item["sale_price_ht"] = round_half_away(cost * (1 + rate / 100.0),
                                                     PRICE_DECIMALS)
        elif item.get("margin_rate") not in (None, ""):
            rate = parse_number(item.get("margin_rate"))
            item["sale_price_ht"] = round_half_away(cost * (1 + rate / 100.0),
                                                     PRICE_DECIMALS)

    vat = item_family_value(family, "vat_rate")
    if vat is not None:
        item["vat_rate"] = round(float(parse_number(vat)), 2)
        applied.append("TVA")

    # Sélection achat / vente : la famille ne transmet que si elle a choisi
    # explicitement l'un des trois cas (une famille neuve reste « hériter »).
    family_usage = item_family_value(family, "usage")
    if family_usage in ITEM_USAGES:
        item["usage"] = family_usage
        applied.append("sélection achat / vente")

    # La famille porte la grille analytique de l'article : la section choisie
    # sur la famille devient la section par défaut de l'article. Une famille
    # sans section ne retire pas celle que l'article a déjà.
    section_id = item_family_value(family, "analytical_section_id")
    if section_id:
        item["analytical_section_id"] = str(section_id).strip()
        applied.append("section analytique")

    account_pairs = (("account_service", "account_sale"),
                     ("account_purchase_service", "account_purchase")) if service else (
                         ("account_sale", "account_sale"),
                         ("account_purchase", "account_purchase"))
    for key, target in account_pairs:
        value = item_family_value(family, key)
        if value is not None:
            item[target] = str(value).strip()
            applied.append("comptes")
        elif copy_empty:
            item[target] = ""
            applied.append("comptes")

    # Comptes de stock de la famille : une valeur renseignée prime sur le
    # compte par destination ; vide, l'article garde son compte propre.
    for key in ("stock_account", "stock_variation_account"):
        value = str(family.get(key) or "").strip()
        if value:
            item[key] = value
            applied.append("comptes de stock")

    location = item_family_value(family, "location")
    if location is not None:
        item["location"] = str(location).strip()
        applied.append("emplacement")

    if itype in (0, ASSEMBLY_TYPE):
        manage = family.get("manage_stock")
        if manage is not None:
            item["manage_stock"] = bool(manage)
            applied.append("gestion du stock")
        allow = family.get("allow_negative")
        if allow is not None and item.get("manage_stock"):
            item["allow_negative"] = bool(allow)
            applied.append("stock négatif")
        if not item.get("manage_stock"):
            item["allow_negative"] = False

    ecotax = item_family_value(family, "ecotax")
    if ecotax is not None:
        item["ecotax"] = round2(ecotax)
        applied.append("éco-contribution")

    supplier_id = item_family_value(family, "supplier_id")
    if supplier_id:
        suppliers = list(item.get("suppliers") or [])
        found = False
        for supplier in suppliers:
            if str(supplier.get("supplier_id")) == str(supplier_id):
                supplier["main"] = True
                found = True
            else:
                supplier["main"] = False
        if not found:
            suppliers.append({"supplier_id": str(supplier_id), "ref": "",
                              "price": parse_number(item.get("purchase_price")),
                              "main": True})
        item["suppliers"] = suppliers
        applied.append("fournisseur")
    return applied



def fec_amount(value) -> str:
    """Montant FEC comme `decimal.ToString()` en culture française.

    L'IL de FecExportOperation.CreateEntryLine écrit directement le décimal
    (pas de format à deux décimales) : zéro devient "0", 12,50 devient "12,5".
    """
    amount = round(float(value or 0), 2)
    if abs(amount) < 0.005:
        return "0"
    text = f"{amount:.2f}".rstrip("0").rstrip(".")
    return text.replace(".", ",")


def uid(prefix="ID") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10].upper()}"


def luhn_check_digit(base: str) -> str:
    total = 0
    for i, ch in enumerate(reversed(base)):
        if not ch.isdigit():
            return ""
        n = int(ch)
        if i % 2 == 0:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return str((10 - total % 10) % 10)


def luhn_ok(value: str) -> bool:
    value = "".join(ch for ch in str(value or "") if ch.isdigit())
    if len(value) < 2:
        return False
    total = 0
    for i, ch in enumerate(reversed(value)):
        n = int(ch)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def make_siret(siren: str) -> str:
    base = (siren + "0001")[:13]
    return base + luhn_check_digit(base)


def vat_from_siren(siren: str) -> str:
    try:
        key = (12 + 3 * (int(siren) % 97)) % 97
        return f"FR{key:02d}{siren}"
    except ValueError:
        return ""


def add_months(d: dt.date, months: int) -> dt.date:
    y = d.year + (d.month - 1 + months) // 12
    m = (d.month - 1 + months) % 12 + 1
    day = min(d.day, monthrange(y, m)[1])
    return dt.date(y, m, day)


def month_end(d: dt.date) -> dt.date:
    return dt.date(d.year, d.month, monthrange(d.year, d.month)[1])


def _migrate_legacy_data_dir(old_path, new_path):
    """Reprend l'ancien dossier ComptaPlus au premier lancement de Gestion Plus.

    On ne remplace jamais un fichier déjà présent dans le nouvel emplacement :
    un dossier Gestion Plus vivant reste prioritaire, et l'ancien dossier sert
    seulement de source pour les fichiers manquants (dossier.json, sauvegardes).
    """
    if not old_path or not os.path.isdir(old_path) or os.path.abspath(old_path) == os.path.abspath(new_path):
        return
    try:
        os.makedirs(new_path, exist_ok=True)
        for name in os.listdir(old_path):
            src = os.path.join(old_path, name)
            dst = os.path.join(new_path, name)
            if os.path.exists(dst):
                continue
            if os.path.isdir(src):
                shutil.copytree(src, dst)
            else:
                shutil.copy2(src, dst)
    except OSError:
        pass


def data_dir() -> str:
    override = (os.environ.get("GESTION_PLUS_DATA")
                or os.environ.get("COMPTA_PLUS_DATA"))
    if override:
        path = override
    elif os.name == "nt":
        home = os.environ.get("APPDATA", os.path.expanduser("~"))
        path = os.path.join(home, "GestionPlus")
        _migrate_legacy_data_dir(os.path.join(home, "ComptaPlus"), path)
    elif sys_platform() == "darwin":
        home = os.path.join(os.path.expanduser("~"), "Library", "Application Support")
        path = os.path.join(home, "GestionPlus")
        _migrate_legacy_data_dir(os.path.join(home, "ComptaPlus"), path)
    else:
        base = os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share"))
        path = os.path.join(base, "gestionplus")
        _migrate_legacy_data_dir(os.path.join(base, "comptaplus"), path)
    try:
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, ".write-test")
        with open(probe, "w", encoding="utf-8") as fh:
            fh.write("ok")
        os.remove(probe)
        return path
    except OSError:
        # dossier portable : utile quand l'application est lancee depuis une
        # cle USB ou dans un environnement ou AppData est en lecture seule.
        portable = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
        os.makedirs(portable, exist_ok=True)
        return portable


def sys_platform():
    import sys
    return sys.platform


def data_path() -> str:
    return os.path.join(data_dir(), "dossier.json")


# ---------------------------------------------------------------------------
# Registre des dossiers (ecran d'ouverture, deconnexion)
# ---------------------------------------------------------------------------
class DossierGuardError(Exception):
    """Refus d'une operation destructive demandee sur un dossier (pare-feu)."""


def dossiers_registry_path() -> str:
    return os.path.join(data_dir(), "dossiers.json")


def dossier_trash_dir() -> str:
    """Corbeille des dossiers : un fichier deplace ici reste recuperable."""
    return os.path.join(data_dir(), "_corbeille")


def dossier_trash_index_path() -> str:
    return os.path.join(dossier_trash_dir(), "index.json")


def _read_registry():
    try:
        with open(dossiers_registry_path(), "r", encoding="utf-8") as fh:
            saved = json.load(fh)
    except (OSError, ValueError):
        return []
    if isinstance(saved, dict):
        saved = saved.get("dossiers", [])
    rows = []
    for item in saved or []:
        if isinstance(item, dict) and _text(item.get("path")):
            rows.append(dict(item))
    return rows


def _write_registry(entries):
    try:
        os.makedirs(data_dir(), exist_ok=True)
        tmp = dossiers_registry_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"version": 1, "dossiers": entries}, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, dossiers_registry_path())
    except OSError:
        pass


def _read_trash_index():
    try:
        with open(dossier_trash_index_path(), "r", encoding="utf-8") as fh:
            saved = json.load(fh)
    except (OSError, ValueError):
        return []
    rows = saved.get("dossiers", []) if isinstance(saved, dict) else []
    return [dict(row) for row in rows or [] if isinstance(row, dict)]


def _write_trash_index(rows):
    try:
        os.makedirs(dossier_trash_dir(), exist_ok=True)
        tmp = dossier_trash_index_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"version": 1, "dossiers": rows}, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, dossier_trash_index_path())
        return True
    except OSError:
        return False


def _read_dossier_header(path):
    """Lit seulement l'identite d'un dossier pour l'ecran de choix."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or "settings" not in data:
        return None
    settings = data.get("settings") or {}
    company = settings.get("company") or {}
    start = _text(settings.get("exercise_start", ""))
    try:
        exercise = int(start[:4])
    except (ValueError, TypeError):
        exercise = today().year
    return {
        "path": os.path.abspath(path),
        "company": _text(company.get("name")) or "Dossier sans nom",
        "legal_form": _text(company.get("legal_form")),
        "city": _text(company.get("city")),
        "exercise": exercise,
        "documents": len(data.get("documents") or []),
        "partners": len(data.get("partners") or []),
        "modified": dt.datetime.fromtimestamp(os.path.getmtime(path)).isoformat(timespec="seconds"),
    }


def known_dossiers():
    """Liste les dossiers connus, registre + fichiers du dossier de donnees.

    Un dossier « retire » (hidden) reste sur le disque mais n'apparait plus :
    c'est le pare-feu qui evite qu'un fichier du dossier de donnees revienne
    sans arret dans la liste. Un fichier deplace a la corbeille n'est plus la.
    """
    entries = {}
    hidden = set()
    for item in _read_registry():
        path = os.path.abspath(item["path"])
        if item.get("hidden"):
            hidden.add(path)
            continue
        entries[path] = dict(item)
    # Le dossier principal et tous les dossiers JSON du dossier de donnees.
    candidates = {os.path.abspath(data_path())}
    try:
        for name in os.listdir(data_dir()):
            if name.lower().endswith(".json") and name.lower() not in ("dossiers.json",):
                candidates.add(os.path.abspath(os.path.join(data_dir(), name)))
    except OSError:
        pass
    for path in candidates:
        if path in hidden:
            continue
        if os.path.isfile(path):
            entries.setdefault(os.path.abspath(path), {"path": os.path.abspath(path)})
    result = []
    for path, entry in entries.items():
        header = _read_dossier_header(path)
        merged = dict(entry)
        if header:
            merged.update({k: v for k, v in header.items() if v not in (None, "")})
        else:
            # Entree du registre dont le fichier a ete deplace ou efface a la
            # main : on la garde visible pour que la personne puisse la retirer.
            merged.setdefault("company", _text(entry.get("company")) or "Dossier introuvable")
            merged["missing"] = True
        merged["path"] = os.path.abspath(path)
        merged["is_default"] = os.path.abspath(path) == os.path.abspath(data_path())
        merged["exists"] = os.path.isfile(path)
        if not merged["exists"]:
            merged["missing"] = True
        result.append(merged)

    def order(item):
        if item.get("exists"):
            return (0, str(item.get("last_opened") or item.get("modified") or ""))
        return (1, str(item.get("company") or ""))

    result.sort(key=order)
    return result


def register_dossier(path, company="", action="open"):
    path = os.path.abspath(path)
    entries = _read_registry()
    existing = next((e for e in entries if os.path.abspath(e.get("path", "")) == path), None)
    stamp = dt.datetime.now().isoformat(timespec="seconds")
    if existing is None:
        existing = {"path": path, "created": stamp}
        entries.append(existing)
    # Rouvrir un dossier retire le fait reapparaitre : c'est un geste explicite.
    existing.pop("hidden", None)
    if company:
        existing["company"] = company
    if action == "open":
        existing["last_opened"] = stamp
    else:
        existing.setdefault("last_opened", stamp)
    _write_registry(entries)
    return existing


def forget_dossier(path):
    """Retire un dossier de la liste sans toucher au fichier (reversible)."""
    return set_dossier_hidden(path, True)


def delete_dossier(path, delete_from_computer=True, permanently=False, reason=""):
    """Supprime un dossier de la liste, et si demande, de l'ordinateur.

    Sans ``delete_from_computer``, seul le fichier est retire de la liste : il
    reste intact a son emplacement. Avec, il part dans la corbeille de Gestion
    Plus (restaurable depuis l'ecran d'accueil) ; ``permanently`` l'efface
    ensuite de la corbeille, donc de l'ordinateur. Le retour dit exactement ce
    qui a ete fait, pour que l'ecran puisse l'annoncer sans supposer.
    """
    path = os.path.abspath(path)
    company = dossier_display_name(path)
    result = {
        "path": path,
        "company": company,
        "removed_from_list": False,
        "deleted_from_computer": False,
        "permanently": False,
        "trash_path": "",
    }
    if not delete_from_computer:
        set_dossier_hidden(path, True)
        result["removed_from_list"] = True
        return result
    row = trash_dossier(path, reason=reason)
    result.update({
        "company": _text(row.get("company")) or company,
        "removed_from_list": True,
        "deleted_from_computer": True,
        "trash_path": row.get("trash_path") or "",
    })
    if permanently:
        purge_dossier(result["trash_path"])
        result["permanently"] = True
    return result


def set_dossier_hidden(path, hidden=True):
    path = os.path.abspath(path)
    entries = _read_registry()
    existing = next((e for e in entries if os.path.abspath(e.get("path", "")) == path), None)
    if existing is None:
        existing = {"path": path, "created": dt.datetime.now().isoformat(timespec="seconds")}
        entries.append(existing)
    if hidden:
        existing["hidden"] = True
    else:
        existing.pop("hidden", None)
    _write_registry(entries)
    return existing


def drop_dossier_entry(path):
    """Oublie completement une entree du registre (nettoyage, tests)."""
    path = os.path.abspath(path)
    entries = [e for e in _read_registry()
               if os.path.abspath(e.get("path", "")) != path]
    _write_registry(entries)


def dossier_display_name(path):
    header = _read_dossier_header(path) or {}
    return (_text(header.get("company"))
            or _text(os.path.splitext(os.path.basename(str(path or "")))[0])
            or "Dossier")


def _atomic_write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def rename_dossier(path, name):
    """Renomme la societe du dossier (le nom figure sur les documents)."""
    path = os.path.abspath(path)
    name = _text(name).strip()
    if not name:
        raise DossierGuardError("Le nom du dossier ne peut pas etre vide.")
    if len(name) > 120:
        raise DossierGuardError("Le nom du dossier est trop long (120 caracteres au maximum).")
    if not os.path.isfile(path) or _read_dossier_header(path) is None:
        raise DossierGuardError("Ce dossier est introuvable ou n'est pas un dossier Gestion Plus valide.")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        settings = data.setdefault("settings", {})
        company = settings.setdefault("company", {})
        company["name"] = name
        _atomic_write_json(path, data)
    except (OSError, ValueError, AttributeError, TypeError) as exc:
        raise DossierGuardError(f"Le dossier n'a pas pu etre renomme : {exc}")
    entries = _read_registry()
    existing = next((e for e in entries if os.path.abspath(e.get("path", "")) == path), None)
    if existing is not None:
        existing["company"] = name
        _write_registry(entries)
    return name


def trashed_dossiers():
    """Dossiers presents dans la corbeille, du plus recent au plus ancien."""
    result = []
    for row in _read_trash_index():
        path = row.get("trash_path")
        if not path or not os.path.isfile(path):
            continue
        merged = dict(row)
        merged["trash_path"] = os.path.abspath(path)
        try:
            merged["size"] = os.path.getsize(path)
        except OSError:
            pass
        result.append(merged)
    result.sort(key=lambda r: str(r.get("deleted_at") or ""), reverse=True)
    return result


def trash_dossier(path, reason=""):
    """Deplace un dossier dans la corbeille (aucune suppression definitive).

    Pare-feux : le fichier doit exister, etre un dossier Gestion Plus valide,
    ne pas deja etre dans la corbeille. Le fichier est deplace, pas efface :
    il reste restaurable depuis la corbeille de l'ecran d'accueil.
    """
    path = os.path.abspath(path)
    trash = os.path.abspath(dossier_trash_dir())
    parent = os.path.abspath(os.path.dirname(path))
    if not path.lower().endswith(".json"):
        raise DossierGuardError("Seul un fichier de dossier Gestion Plus (.json) peut etre mis a la corbeille.")
    if parent == trash or parent.startswith(trash + os.sep):
        raise DossierGuardError("Ce dossier est deja dans la corbeille.")
    if not os.path.isfile(path):
        raise DossierGuardError("Ce dossier n'existe plus sur le disque.")
    header = _read_dossier_header(path)
    if header is None:
        raise DossierGuardError(
            "Ce fichier n'est pas un dossier Gestion Plus valide : suppression refusee.")
    company = _text(header.get("company")) or dossier_display_name(path)
    try:
        os.makedirs(trash, exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        safe = "".join(c for c in company if c.isalnum() or c in "-_ ").strip().replace(" ", "-")
        safe = safe[:60] or "dossier"
        dest = os.path.join(trash, f"{safe}-{stamp}.json")
        index = 2
        while os.path.exists(dest):
            dest = os.path.join(trash, f"{safe}-{stamp}-{index}.json")
            index += 1
        shutil.move(path, dest)
    except OSError as exc:
        raise DossierGuardError(f"Le dossier n'a pas pu etre deplace dans la corbeille : {exc}")
    entries = [e for e in _read_registry()
               if os.path.abspath(e.get("path", "")) != path]
    _write_registry(entries)
    row = {
        "id": uuid.uuid4().hex,
        "original_path": path,
        "trash_path": os.path.abspath(dest),
        "company": company,
        "deleted_at": dt.datetime.now().isoformat(timespec="seconds"),
        "documents": int(header.get("documents") or 0),
        "partners": int(header.get("partners") or 0),
        "reason": _text(reason),
    }
    rows = _read_trash_index()
    rows.append(row)
    if not _write_trash_index(rows):
        # Sans index la corbeille serait invisible : on remet le fichier en place.
        try:
            shutil.move(dest, path)
        except OSError:
            pass
        raise DossierGuardError(
            "La corbeille de Gestion Plus n'a pas pu etre mise a jour : suppression annulee.")
    return row


def restore_dossier(trash_path):
    """Remet un dossier de la corbeille a son emplacement d'origine."""
    trash_path = os.path.abspath(trash_path)
    rows = _read_trash_index()
    row = next((r for r in rows
                if os.path.abspath(str(r.get("trash_path") or "")) == trash_path), None)
    if row is None:
        raise DossierGuardError("Ce dossier n'est pas (ou plus) dans la corbeille.")
    if not os.path.isfile(trash_path):
        raise DossierGuardError("Le fichier de la corbeille est introuvable.")
    dest = os.path.abspath(str(row.get("original_path") or ""))
    if not dest:
        raise DossierGuardError("L'emplacement d'origine de ce dossier est inconnu.")
    try:
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        if os.path.exists(dest):
            base, ext = os.path.splitext(dest)
            stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
            dest = f"{base}-restaure-{stamp}{ext}"
        shutil.move(trash_path, dest)
    except OSError as exc:
        raise DossierGuardError(f"Le dossier n'a pas pu etre restaure : {exc}")
    rows = [r for r in rows
            if os.path.abspath(str(r.get("trash_path") or "")) != trash_path]
    _write_trash_index(rows)
    register_dossier(dest, company=str(row.get("company") or ""), action="create")
    return dest


def purge_dossier(trash_path):
    """Efface definitivement un dossier DEJA dans la corbeille."""
    trash_path = os.path.abspath(trash_path)
    trash = os.path.abspath(dossier_trash_dir())
    parent = os.path.abspath(os.path.dirname(trash_path))
    if not (parent == trash or parent.startswith(trash + os.sep)):
        raise DossierGuardError(
            "Seul un dossier deja place dans la corbeille peut etre efface definitivement.")
    if not os.path.isfile(trash_path):
        raise DossierGuardError("Ce dossier n'est plus dans la corbeille.")
    rows = _read_trash_index()
    row = next((r for r in rows
                if os.path.abspath(str(r.get("trash_path") or "")) == trash_path), None)
    try:
        os.remove(trash_path)
    except OSError as exc:
        raise DossierGuardError(f"Le dossier n'a pas pu etre efface : {exc}")
    rows = [r for r in rows
            if os.path.abspath(str(r.get("trash_path") or "")) != trash_path]
    _write_trash_index(rows)
    original = os.path.abspath(str((row or {}).get("original_path") or ""))
    if original and not os.path.isfile(original):
        entries = [e for e in _read_registry()
                   if os.path.abspath(str(e.get("path") or "")) != original]
        _write_registry(entries)
    return True



def next_dossier_path(name):
    safe = "".join(c for c in (name or "") if c.isalnum() or c in "-_ ").strip().replace(" ", "-")
    safe = safe or "dossier"
    base = os.path.join(data_dir(), safe + ".json")
    if not os.path.exists(base):
        return base
    index = 2
    while os.path.exists(os.path.join(data_dir(), f"{safe}-{index}.json")):
        index += 1
    return os.path.join(data_dir(), f"{safe}-{index}.json")


def doc_kind(doc) -> str:
    return "purchase" if int(doc.get("type", 1)) >= 20 else "sale"


def internal_document_type(flow, ebp_type):
    """Traduit le byte DocumentType d'EBP vers l'identifiant interne.

    EBP 24.1 utilise 1 devis, 2 facture, 3 avoir, 4 facture d'acompte,
    5 avoir d'acompte, 6 BL, 7 bon de retour, 8 commande, 9 facture
    rectificative (DocumentHelper.IsInvoice/IsCreditMemo/IsReturnOrder).
    Une valeur inconnue est conservée telle quelle : elle sera visible dans
    l'avertissement d'import plutôt que transformée en un autre type.
    """
    flow = "purchase" if flow == "purchase" else "sale"
    try:
        raw = int(ebp_type)
    except (TypeError, ValueError):
        raw = 1
    return EBP_TO_INTERNAL[flow].get(raw, raw)


def ebp_document_type(flow, internal_type):
    """Traduit l'identifiant interne vers le byte DocumentType d'EBP."""
    flow = "purchase" if flow == "purchase" else "sale"
    try:
        typ = int(internal_type)
    except (TypeError, ValueError):
        typ = 1
    return INTERNAL_TO_EBP[flow].get(typ, typ)


def ebp_type_warning(flow, ebp_type):
    """Message d'import pour un sous-type EBP sans équivalent local exact."""
    flow = "purchase" if flow == "purchase" else "sale"
    try:
        raw = int(ebp_type)
    except (TypeError, ValueError):
        return ""
    if (flow, raw) not in EBP_LOSSY_TYPES:
        return ""
    real = EBP_DOCUMENT_TYPES[flow].get(raw, str(raw))
    local = doc_type_label(internal_document_type(flow, raw))
    return f"Type EBP {raw} ({real}) importé comme {local} : sous-type non modélisé localement."


def doc_type_label(doc_type) -> str:
    return ALL_TYPES.get(int(doc_type or 0), "Document")


def is_invoice(doc_type) -> bool:
    return int(doc_type or 0) in (2, 7, 9, 10, 11, 23, 24, 25, 26)


def is_credit(doc_type) -> bool:
    return int(doc_type or 0) in (9, 11, 24, 26)


def is_order(doc_type) -> bool:
    return int(doc_type or 0) in (4, 21)


def is_delivery(doc_type) -> bool:
    return int(doc_type or 0) in (6, 8, 22)


PRICE_REQUEST_TYPE = 20


def is_price_request(doc) -> bool:
    """Vrai pour une demande de prix fournisseur (type 20)."""
    return bool(doc) and int((doc or {}).get("type") or 0) == PRICE_REQUEST_TYPE


def price_request_with_prices(doc) -> bool:
    """Demande de prix « avec tarif » (nos prix) ou « sans tarif ».

    Sans tarif, la pièce imprimée ne montre aucun montant : le fournisseur
    chiffre lui-même les lignes. Le réglage est propre à chaque demande.
    """
    return bool((doc or {}).get("price_request_prices", True))


def price_request_recipients(doc):
    """Fournisseurs destinataires d'une demande de prix, dans l'ordre."""
    doc = doc or {}
    ids = [str(value) for value in (doc.get("supplier_ids") or []) if value]
    partner_id = str(doc.get("partner_id") or "")
    if partner_id and partner_id not in ids:
        ids.insert(0, partner_id)
    return ids


# Règle de mouvement de stock demandée par le propriétaire du dossier : seuls
# les bons mouvementent le stock. Une facture, une commande ou un avoir ne
# touche jamais au stock : il suit la marchandise, pas la pièce financière.
#   vente    : 6 bon de livraison (sortie), 8 bon de retour (entrée)
#   achat    : 22 bon de réception (entrée)
# C'est aussi ce qui évite le double comptage constaté : un bon de réception
# de 50 puis sa facture d'achat de 50 ne donnent plus 100 en stock.
STOCK_MOVEMENT_TYPES = {"sale": (6, 8), "purchase": (22,)}
# Énumérations lues dans EBP.Invoicing.Module.dll (métadonnées + IL) :
#   MovementTypes 0x020000E0          : Real=0, Virtual=1, Booking=2, Gap=3
#   StockMovementDocumentSubTypes 0x02000107 (le 15 n'existe pas)
MOVEMENT_TYPES = {0: "Réel", 1: "Virtuel", 2: "Réservation", 3: "Écart"}
STOCK_MOVEMENT_DOCUMENT_SUBTYPES = {
    0: "Aucun", 1: "Préparation", 2: "Rangement", 3: "Inventaire",
    4: "Facture de vente", 5: "Avoir de vente", 6: "Bon de livraison",
    7: "Bon de retour", 8: "Facture d'achat", 9: "Avoir d'achat",
    10: "Bon de réception", 11: "Bon de retour fournisseur", 12: "Assemblage",
    13: "Demande de transfert", 14: "Ordre de transfert",
    16: "Déassemblage", 17: "Demande d'assemblage",
    18: "Demande de déassemblage", 19: "Facture rectificative de vente",
    20: "Facture rectificative d'achat", 21: "Commande de vente",
    22: "Commande d'achat", 23: "Devis d'exécution",
}
# Correspondance pièce locale -> sous-type de mouvement EBP.
STOCK_MOVEMENT_SUBTYPE_BY_DOC = {
    ("sale", 6): 6, ("sale", 8): 7, ("purchase", 22): 10,
}
STOCK_MOVEMENT_RULE = (
    "Seuls les bons de livraison, de retour et de réception créent un "
    "mouvement de stock. Les factures, commandes et avoirs ne modifient pas "
    "le stock."
)
STOCK_MOVEMENT_SOURCE_LABELS = {
    "sale": "Bon de livraison",
    "return": "Bon de retour",
    "purchase": "Bon de réception",
    "manual": "Ajustement manuel",
    "inventory": "Inventaire",
    "import": "Import EBP",
    "legacy": "Mouvement antérieur",
}


def document_moves_stock(doc) -> bool:
    """Vrai si la pièce est un bon qui doit mouvementer le stock."""
    if not doc:
        return False
    flow = "purchase" if doc.get("flow") == "purchase" else "sale"
    try:
        typ = int(doc.get("type", 0) or 0)
    except (TypeError, ValueError):
        return False
    return typ in STOCK_MOVEMENT_TYPES[flow]


def document_stock_sign(doc) -> int:
    """Sens du mouvement : -1 sortie, +1 entrée, 0 aucun mouvement."""
    if not document_moves_stock(doc):
        return 0
    flow = "purchase" if doc.get("flow") == "purchase" else "sale"
    try:
        typ = int(doc.get("type", 0) or 0)
    except (TypeError, ValueError):
        return 0
    if flow == "sale":
        return 1 if typ == 8 else -1
    return 1


def stock_movement_source(doc) -> str:
    """Origine lisible d'un mouvement de document."""
    if not doc:
        return "legacy"
    flow = "purchase" if doc.get("flow") == "purchase" else "sale"
    try:
        typ = int(doc.get("type", 0) or 0)
    except (TypeError, ValueError):
        return "legacy"
    if flow == "sale" and typ == 6:
        return "sale"
    if flow == "sale" and typ == 8:
        return "return"
    if flow == "purchase" and typ == 22:
        return "purchase"
    return "legacy"


def stock_movement_subtype(doc, source=""):
    """Sous-type de mouvement EBP (StockMovementDocumentSubTypes) d'une pièce.

    La valeur vient de l'énumération 0x02000107 : 6 bon de livraison,
    7 bon de retour, 10 bon de réception, 3 inventaire. Les pièces qui ne
    mouvementent pas le stock (factures, commandes, avoirs) ne reçoivent aucun
    sous-type, même si EBP sait les nommer (4, 8, 21, 22…).
    """
    if doc:
        flow = "purchase" if doc.get("flow") == "purchase" else "sale"
        try:
            typ = int(doc.get("type", 0) or 0)
        except (TypeError, ValueError):
            typ = 0
        code = STOCK_MOVEMENT_SUBTYPE_BY_DOC.get((flow, typ))
        if code is not None:
            return code
    if source == "inventory":
        return 3
    return None


def stock_movement_subtype_label(code):
    if code is None:
        return ""
    return STOCK_MOVEMENT_DOCUMENT_SUBTYPES.get(int(code), f"Sous-type {code}")


def movement_type_label(code):
    try:
        return MOVEMENT_TYPES.get(int(code), f"Type {code}")
    except (TypeError, ValueError):
        return "Réel"


def is_progress(doc_type) -> bool:
    return int(doc_type or 0) == PROGRESS_TYPE


# Factures et factures d'acompte, clients comme fournisseurs : ce sont les
# pièces qui portent un bouton « Régler la facture ». Une facture
# d'avancement (type 7) est aussi une facture client.
PAYABLE_INVOICE_TYPES = (2, 7, 10, 23, 25)


def is_payable_invoice(doc) -> bool:
    if not doc:
        return False
    try:
        return int(doc.get("type", 0)) in PAYABLE_INVOICE_TYPES
    except (TypeError, ValueError):
        return False


# Cible d'avoir d'une facture. C'est la seule transformation qui reste
# ouverte sur une pièce déjà transformée, et uniquement tant que la facture
# n'est pas intégralement créditée : on parle alors d'un avoir complémentaire.
# L'acompte fournisseur 25 n'y figure pas : EBP l'annule par un avoir
# d'acompte 26 (DepositInvoice -> DepositCreditMemo), pas par un avoir d'achat
# ordinaire, et le modèle local ne suit pas de reliquat de crédit sur 25.
CREDIT_TARGETS = {2: 9, 7: 9, 10: 11, 23: 24}

# Un acompte est une pièce financière rattachée à un devis, une commande ou une
# facture, pas une transformation de celle-ci. Il ne doit ni sceller la pièce
# porteuse ni apparaître comme sa pièce fille dans le parcours.
NON_TRANSFORM_CHILD_TYPES = (10, 11, 25, 26)


def transform_targets(doc, dossier=None) -> list:
    """Cibles de transformation proposées pour une pièce.

    La chaîne commerciale est volontairement directe et fluide : un devis peut
    devenir commande, bon de livraison ou facture ; une commande peut devenir
    bon de livraison ou facture ; un bon de livraison devient une facture. Une
    facture ne se transforme pas en une autre facture mais en avoir (total ou
    partiel), et un acompte en avoir d'acompte.

    Une pièce transformée est scellée : elle ne propose plus aucune cible. La
    seule exception est la facture dont l'avoir précédent n'était que partiel :
    elle accepte encore un avoir complémentaire, pour le reliquat exact.

    `dossier` permet de vérifier l'état réel, pas seulement le drapeau : une
    commande déjà livrée ou facturée ne propose plus de bon de livraison, même
    si son scellement a été perdu lors d'un import ou d'une ancienne version.
    """
    typ = int((doc or {}).get("type", 0) or 0)
    if (doc or {}).get("flow") == "purchase" or typ >= 20:
        mapping = {
            # IL Quote(1) -> Invoice(2), DeliveryOrder(6), Order(8).
            20: [21, 22, 23],
            # IL Order(8) -> Invoice(2), DeliveryOrder(6), ExecutionQuote(10).
            21: [22, 23],
            # IL DeliveryOrder(6) -> Invoice(2), CreditMemo(3), ReturnOrder(7).
            22: [23],
            # IL Invoice(2) -> CreditMemo(3), ReturnOrder(7),
            # CorrectiveInvoice(9).
            23: [24],
            # IL DepositInvoice(4) -> DepositCreditMemo(5) : l'acompte
            # fournisseur s'annule par un avoir d'acompte, pas par un avoir
            # d'achat ordinaire.
            25: [26],
        }
    else:
        mapping = {
            # IL Quote(1) -> Invoice(2), DeliveryOrder(6), Order(8),
            # ExecutionQuote(10).
            1: [4, 6, 2],
            # IL ExecutionQuote(10) -> Invoice(2), DeliveryOrder(6),
            # ProgressState(12). Le devis d'étude ne passe pas par la commande ;
            # la situation garde son assistant dédié.
            3: [6, 2],
            # IL Order(8) -> Invoice(2), DeliveryOrder(6), ExecutionQuote(10),
            # ProgressState(12).
            4: [6, 2],
            # IL DeliveryOrder(6) -> Invoice(2), CreditMemo(3), ReturnOrder(7).
            6: [2],
            # IL Invoice(2) -> CreditMemo(3), ReturnOrder(7),
            # CorrectiveInvoice(9).
            2: [9],
            # IL ProgressState(12) -> Invoice(2) : la facture finale d'une
            # situation est produite par l'assistant « Facturer le solde », pas
            # par cette flèche générique ; l'avoir reste la correction possible.
            7: [9],
            # IL DepositInvoice(4) -> DepositCreditMemo(5).
            10: [11],
            # IL Amendment(11) -> aucune cible : un avenant ne se transforme
            # jamais (les deux surcharges de
            # EnsureDocumentTypeIsAllowedForTransfer renvoient false).
        }
    targets = list(mapping.get(typ, []))
    if not doc:
        return []
    if doc.get("transfer_sealed"):
        # Facture partiellement créditée : un avoir complémentaire reste
        # possible. Dès que le reliquat est nul (credited), plus rien.
        credit_target = CREDIT_TARGETS.get(typ)
        if credit_target and not doc.get("credited"):
            return [credit_target] if credit_target in targets else []
        return []
    # Une facture intégralement créditée ne peut plus recevoir d'avoir, même
    # si elle n'a pas encore été marquée scellée (dossiers antérieurs).
    if typ in CREDIT_TARGETS and doc.get("credited") and doc.get("credited_ids"):
        return []
    # Une commande déjà livrée ou facturée se poursuit par « Livrer la
    # commande » pour son seul reliquat, jamais par une transformation
    # générique qui recréerait un BL pour des quantités déjà traitées.
    if typ in (4, 21):
        if any(parse_number(l.get("delivered_qty")) > 0 for l in doc.get("lines", [])):
            return []
        if dossier is not None:
            try:
                state = dossier.order_delivery_state(doc)
            except Exception:
                state = {}
            if state.get("fully_delivered") or state.get("has_bl") or state.get("has_invoice"):
                return []
    # Un BL déjà facturé ne doit plus pouvoir l'être une seconde fois.
    if typ in (6, 22) and dossier is not None:
        try:
            if any(int(child.get("type", 0) or 0) in (2, 7, 23)
                   for child in dossier.document_children(doc.get("id"))):
                return []
        except Exception:
            pass
    if typ in (1, 3, 4, 5) and doc.get("progress_ids") and not doc.get("fully_progressed"):
        return []
    return targets


def type_options(flow="sale"):
    return SALE_TYPES if flow == "sale" else PURCHASE_TYPES


def is_quote(doc_type) -> bool:
    return int(doc_type or 0) in QUOTE_TYPES


def quote_validity_date(doc):
    """Date de validité d'un devis (l'échéance de règlement ne s'y applique pas)."""
    if not doc or not is_quote(doc.get("type")):
        return None
    return parse_date(doc.get("validity_date")) or parse_date(doc.get("due_date"))


def clamp_quote_validity_days(value, default=QUOTE_VALIDITY_DEFAULT_DAYS) -> int:
    """Borne la durée de validité d'un devis à 0..900 jours.

    Preuve IL : SaleDocumentOptionComplexEntityMember.CreateMembers
    (0x060062A4 / RVA 0x239098) fixe QuoteValidityDayNumber à 30 par défaut
    (IL_0449), avec MinValue 0 (IL_123F) et MaxValue 900 (IL_0DEF).
    """
    days = int(parse_number(value, default))
    return max(0, min(QUOTE_VALIDITY_MAX_DAYS, days))


def quote_validity_days(doc, default=QUOTE_VALIDITY_DEFAULT_DAYS):
    if not doc or not is_quote(doc.get("type")):
        return clamp_quote_validity_days(default)
    if doc.get("validity_days") not in (None, ""):
        return clamp_quote_validity_days(doc.get("validity_days"), default)
    d0 = parse_date(doc.get("date"))
    d1 = quote_validity_date(doc)
    if d0 and d1:
        return clamp_quote_validity_days((d1 - d0).days)
    return clamp_quote_validity_days(default)


# ---------------------------------------------------------------------------
# relances : niveau et délais (lus dans l'IL de la version 24.1)
# ---------------------------------------------------------------------------
def clamp_reminder_level(value, default=REMINDER_LEVEL_MIN) -> int:
    """Borne un niveau de relance à 1..4.

    Preuve IL : SettlementReminderLetterOptionsComplexEntityMember.CreateMembers
    (0x06005E90 / RVA 0x217B78) fixe ReminderCriticalLevel entre 1 (IL_07A8)
    et 4 (IL_04A7), et ReminderLetterEntity.ModifyReminderLevel
    (0x0600C6A5 / RVA 0x566848) refuse un niveau hors de ces bornes
    (IL_0000..IL_0089, message CantLetNewLevelNotInMinAndMaxLevel).
    """
    level = int(parse_number(value, default))
    return max(REMINDER_LEVEL_MIN, min(REMINDER_LEVEL_MAX, level))


def reminder_next_level(last_level, not_increment=False,
                        max_level=REMINDER_LEVEL_MAX) -> int:
    """Niveau à porter sur la prochaine lettre de relance.

    ReminderLetterEntity.ApplyChangedMember (0x0600C696 / RVA 0x56555C) part
    du LastReminderLevel de chaque échéance. Si NotIncrementReminderLevel est
    faux et que le niveau est inférieur au maximum, il ajoute 1
    (IL_00C6..IL_0137) ; si l'option est vraie, le nouveau niveau reprend le
    dernier niveau, ou le minimum (IL_0019..IL_0044, IL_01BB..IL_01C3).
    """
    last = max(0, int(parse_number(last_level, 0)))
    ceiling = max(REMINDER_LEVEL_MIN,
                  min(REMINDER_LEVEL_MAX,
                      int(parse_number(max_level, REMINDER_LEVEL_MAX))))
    if not_increment:
        return max(REMINDER_LEVEL_MIN, min(ceiling, last or REMINDER_LEVEL_MIN))
    return max(REMINDER_LEVEL_MIN, min(ceiling, last + 1))


def reminder_is_due(due_date, day_numbers=REMINDER_DAY_NUMBERS_DEFAULT,
                    last_level=0, last_reminder_date=None,
                    reference_date=None) -> bool:
    """Une échéance est-elle éligible à sa prochaine relance ?

    ReminderLetterDbEntityDataAdapter.GetFiltredCommitmentIds
    (0x0600C560 / RVA 0x55D2AC) décide ligne par ligne selon
    LastReminderLevel (switch IL_026a) :
      - 0 : DueDate + DayNumberToFirstReminder <= CommitmentExpired
            (IL_0286..IL_02b6) ;
      - 1 : LastReminderDate + DayNumberToSecondReminder <= CommitmentExpired
            et DueDate <= CommitmentExpired (IL_02bb..IL_031d) ;
      - 2 : LastReminderDate + DayNumberToThirdReminder <= CommitmentExpired
            et DueDate <= CommitmentExpired (IL_0322..IL_0381) ;
      - 3 : DueDate <= CommitmentExpired seulement (IL_0383..IL_039e) ;
      - au-delà : éligible (IL_03a0).
    Sans LastReminderDate, les niveaux 1 et 2 retombent sur DueDate seule
    (IL_02fd..IL_0318 et IL_0364..IL_037f). Le deuxième et le troisième délai
    sont donc comptés depuis la dernière relance, et non cumulés depuis
    l'échéance : une première relance partie en retard décale les suivantes.
    """
    due = parse_date(due_date)
    if not due:
        return False
    ref = parse_date(reference_date, today()) or today()
    numbers = [max(0, int(parse_number(v, 0)))
               for v in list(day_numbers or ())[:3]]
    while len(numbers) < 3:
        numbers.append(0)
    level = max(0, int(parse_number(last_level, 0)))
    if level <= 0:
        return due + dt.timedelta(days=numbers[0]) <= ref
    if level in (1, 2):
        last = parse_date(last_reminder_date)
        if last:
            return (last + dt.timedelta(days=numbers[level]) <= ref
                    and due <= ref)
        return due <= ref
    return due <= ref



# ---------------------------------------------------------------------------
# catégorie d'opérations RFE (livraisons de biens / prestations de services)
# ---------------------------------------------------------------------------
def operation_category_code(value) -> int:
    """Code 1, 2 (EBP) ou 3 (« Mixte », extension locale), sinon 0.

    L'original stocke un octet nullable ; les dossiers et imports de Compta
    Plus contiennent le libellé. On accepte donc les deux formes, sans jamais
    transformer un libellé inconnu en catégorie valide.
    """
    if isinstance(value, bool) or value is None:
        return 0
    if isinstance(value, (int, float)):
        code = int(value)
        return code if code in OPERATION_CATEGORY_CODES or \
            code in OPERATION_CATEGORY_LOCAL_CODES else 0
    text = " ".join(str(value).replace("  ", " ").split())
    if not text:
        return 0
    if text.isdigit():
        return operation_category_code(int(text))
    low = text.casefold()
    aliases = {
        "livraisons de biens": 1, "livraison de biens": 1, "biens": 1,
        "prestations de services": 2, "prestation de services": 2,
        "services": 2, "prestations": 2,
        "mixte": 3, "mixte (extension locale)": 3,
    }
    return aliases.get(low, 0)


def normalise_operation_category(value) -> str:
    """Libellé canonique d'une catégorie, ou chaîne vide si elle est inconnue."""
    code = operation_category_code(value)
    return OPERATION_CATEGORY_CODES.get(code) or \
        OPERATION_CATEGORY_LOCAL_CODES.get(code) or ""


def operation_category_label(value) -> str:
    return normalise_operation_category(value)


# ---------------------------------------------------------------------------
# conditions / échéances de règlement (devis et pièces)
# ---------------------------------------------------------------------------
def normalise_payment_term(value) -> str:
    """Ramène un libellé saisi ou importé vers une condition connue.

    Les anciens dossiers et les imports EBP ne connaissent que « Virement »,
    « 30 jours » ou « CB au comptant ». On les rattache aux conditions
    proposées sans jamais inventer une date.
    """
    text = " ".join(str(value or "").replace("  ", " ").split())
    if not text:
        return ""
    if text in PAYMENT_TERMS:
        return text
    low = text.lower()
    if low in ("net", "fin de mois"):
        return low.capitalize()
    reverse = re.fullmatch(r"fin de mois\s*(?:\+|plus)?\s*(\d{1,5})\s*jours?", low)
    if reverse:
        return f"Fin de mois + {int(reverse[1])} jours"
    if low in ("à réception","a reception","à réception de facture","a reception de facture"):
        return "À réception de facture"
    if "comptant" in low:
        return "Comptant"
    if "fin de mois" in low and " le " in low:
        head, _, tail = low.partition(" le ")
        days_digits = "".join(ch for ch in head.split("jour")[0] if ch.isdigit())
        day_digits = "".join(ch for ch in tail if ch.isdigit())
        if days_digits and day_digits:
            candidate = f"{int(days_digits)} jours fin de mois le {int(day_digits)}"
            # DayOfMonth est un Int16 libre dans SettlementModeLineEntityBase
            # (0x040013AB) : tout jour 1..31 est valide, pas seulement 10.
            if 1 <= int(day_digits) <= 31:
                return candidate
    if "du mois" in low and "fin de mois" not in low:
        digits = "".join(ch for ch in low.split("du mois")[0] if ch.isdigit())
        if digits and 1 <= int(digits) <= 31:
            return f"Le {int(digits)} du mois"
        return ""
    if "fin de mois" in low:
        digits = "".join(ch for ch in low.split("jour")[0] if ch.isdigit())
        # Tout délai saisi sur la fiche tiers est conservé, même hors des
        # valeurs courantes (25, 35, 40 jours…). Auparavant un délai inconnu
        # retombait silencieusement sur 30 jours, d'où une échéance qui ne
        # suivait pas la fiche client.
        return f"{int(digits)} jours fin de mois" if digits else "30 jours fin de mois"
    if "réception" in low or "reception" in low:
        digits = "".join(ch for ch in low.split("jour")[0] if ch.isdigit())
        return f"{int(digits)} jours à réception" if digits else "30 jours à réception"
    if "prélèvement" in low or "prelevement" in low:
        return "Prélèvement SEPA à 30 jours"
    if "chèque" in low or "cheque" in low:
        return "Chèque à 30 jours"
    digits = "".join(ch for ch in low if ch.isdigit())
    if low.startswith("à réception"):
        return "À réception de facture"
    if digits:
        return f"{int(digits)} jours date de facture"
    return ""


def payment_term_for_partner(partner, default=DEFAULT_PAYMENT_TERM) -> str:
    """Condition de règlement par défaut d'un tiers, sans date."""
    if not partner:
        return default
    explicit = normalise_payment_term(partner.get("payment_term"))
    if explicit:
        return explicit
    days = int(parse_number(partner.get("due_days"), 30))
    mode = str(partner.get("settlement_mode", "") or "")
    if days <= 0:
        return "Comptant"
    low = mode.lower()
    if "réception" in low or "reception" in low:
        return f"{days} jours à réception"
    if "facture" in low:
        return f"{days} jours date de facture"
    # Le délai de la fiche reste la référence, même s'il sort des valeurs
    # courantes : 25, 35 ou 40 jours ne doivent pas devenir 30.
    return f"{days} jours fin de mois"


def payment_term_for_document(doc, partner=None, default=DEFAULT_PAYMENT_TERM) -> str:
    """Condition portée par la pièce, sinon celle du tiers, sinon le défaut."""
    if not doc:
        return default
    term = doc.get("payment_term")
    rule = doc.get("payment_condition")
    if isinstance(rule, dict) and rule.get("name") == term:
        return term
    explicit = normalise_payment_term(term)
    if explicit:
        return explicit
    return payment_term_for_partner(partner, default)


def payment_term_schedule_rule(term):
    """Ligne d'échéancier (type, jours, jour du mois, fin de mois) d'une condition.

    Les conditions courantes sont dans la table ; un délai saisi sur la fiche
    d'un tiers (« 25 jours fin de mois », « 40 jours à réception »…) est
    interprété avec la même arithmétique au lieu de retomber sur 30 jours.
    """
    label = normalise_payment_term(term)
    rule = PAYMENT_TERM_SCHEDULE.get(label)
    if rule:
        return rule
    low = str(label or "").lower()
    if not low:
        return None
    digits = "".join(ch for ch in low.split("jour")[0].split("le ")[0] if ch.isdigit())
    # DaysNumber est un Int16 (0x040013A9) : on borne comme la colonne.
    days = max(0, min(32767, int(digits))) if digits else 0
    if "comptant" in low:
        return (0, 0, 0, False)
    if "fin de mois" in low:
        if " le " in low:
            tail = low.partition(" le ")[2]
            dom = "".join(ch for ch in tail if ch.isdigit())
            if dom and 1 <= int(dom) <= 31:
                return (7, days, int(dom), False)
        return (6, days, 0, False)
    if "du mois" in low:
        dom = "".join(ch for ch in low.split("du mois")[0] if ch.isdigit())
        if dom and 1 <= int(dom) <= 31:
            return (2, 0, int(dom), False)
    if "réception" in low or "reception" in low:
        return (1, days, 0, False)
    if "date de facture" in low:
        return (1, days, 0, False)
    if "prélèvement" in low or "prelevement" in low or "chèque" in low or "cheque" in low:
        return (1, days or 30, 0, False)
    if low.startswith("à réception") or low.startswith("a reception"):
        return (1, 0, 0, False)
    return None


def payment_term_reason(term):
    """Raison d'échéance lisible (sert aux fiches et aux diagnostics)."""
    after_month = days_after_month_end(term)
    if after_month is not None:
        return f"Fin du mois de référence, puis {after_month} jour(s)."
    rule = payment_term_schedule_rule(term)
    if not rule:
        return "Condition non reconnue : la date du document est utilisée."
    kind, days, day_of_month, _accounting = rule
    if kind == 0:
        return "Échéance le jour du document (comptant)."
    if kind == 3:
        return "Échéance à 10 jours."
    if kind in (2, 5, 7) and day_of_month:
        return f"Échéance le {day_of_month} du mois."
    if kind == 6:
        return f"Échéance en fin de mois après {days} jour(s)."
    return f"Échéance à {days} jour(s)."


def payment_term_days(term, default=30) -> int:
    after_month = days_after_month_end(term)
    if after_month is not None:
        return after_month
    rule = payment_term_schedule_rule(term)
    return int(rule[1]) if rule else int(parse_number(default, 30))


def _end_of_month(value):
    return dt.date(value.year, value.month, monthrange(value.year, value.month)[1])


def _day_in_month(value, day, allow_same=True):
    """Le jour demandé du mois de `value`, ou du mois suivant s'il est passé."""
    day = max(1, min(31, int(day)))
    year, month = value.year, value.month
    if not allow_same:
        candidate = dt.date(year, month, min(day, monthrange(year, month)[1]))
        if candidate <= value:
            year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return dt.date(year, month, min(day, monthrange(year, month)[1]))


def settlement_due_date(start, commitment_type=1, days=0, day_of_month=0,
                        accounting_month=False):
    """Date d'une ligne d'échéancier, selon le type d'engagement EBP.

    Lu dans l'IL de l'original : les huit valeurs de `CommitmentType`
    (TypeDef 0x02000003) et `SettlementModeLineEntityBase.PaymentTypeUseDay`
    (token 0x06003810), qui n'utilise `DayOfMonth` que pour les types 2, 5
    et 7. L'arithmétique de mois est l'interprétation usuelle des libellés :
    « fin de mois » = dernier jour du mois obtenu ; les variantes « …On »
    placent ensuite le jour demandé dans le mois suivant, borné au dernier
    jour. Les types 2 et 5 n'ont pas de jours à ajouter (DaysNumber = 0).
    """
    start = parse_date(start) or today()
    kind = int(commitment_type) if commitment_type is not None else 1
    step = max(0, int(parse_number(days, 0)))
    dom = int(parse_number(day_of_month, 0))
    use_day = kind in PAYMENT_TYPE_USE_DAY and dom > 0
    if kind == 0:
        value = start
    elif kind == 3:
        value = start + dt.timedelta(days=10)
    elif kind in (1, 2):
        value = start + dt.timedelta(days=step)
        if kind == 2 and use_day:
            value = _day_in_month(value, dom, allow_same=False)
    else:  # 4 à 7 : fin de mois, avec ou sans jours et jour du mois
        value = _end_of_month(start + dt.timedelta(days=step))
        if kind in (5, 7) and use_day:
            value = _day_in_month(value + dt.timedelta(days=1), dom, allow_same=True)
    if accounting_month and kind not in (2, 5, 7):
        value = _end_of_month(value)
    return value


def payment_term_due_date(start, term, day_of_month=0):
    """Date d'échéance calculée depuis une condition de règlement.

    « Comptant » échoit le jour de la pièce ; « 30 jours fin de mois » ajoute
    30 jours puis se place au dernier jour du mois obtenu ; « Le 10 du mois »
    place l'échéance au 10 du mois suivant si le 10 est déjà passé. Le devis,
    lui, n'appelle pas cette fonction : il affiche la condition sans date.

    ``day_of_month`` est le Third.PaymentDate de la fiche (DocumentHelper.
    CalculateCommitments 0x06007052 / RVA 0x347A9C, IL_0543..IL_0554). Il ne
    sert que pour les conditions « …On » qui n'ont pas de jour en dur, comme
    la ligne EBP dont DayOfMonth est vide.
    """
    start = parse_date(start) or today()
    after_month = days_after_month_end(term)
    if after_month is not None:
        return _end_of_month(start) + dt.timedelta(days=after_month)
    rule = payment_term_schedule_rule(term)
    if not rule:
        return start
    kind, days, dom, end_of_month = rule
    if not dom and kind in PAYMENT_TYPE_USE_DAY:
        dom = normalise_payment_day(day_of_month)
    return settlement_due_date(start, kind, days, dom, end_of_month)


def days_after_month_end(term):
    match = re.fullmatch(r"Fin de mois \+ (\d{1,5}) jours", normalise_payment_term(term))
    return min(32767, int(match[1])) if match else None


def document_calculated_due_date(doc, partner):
    issue = parse_date(doc.get("date")) or today()
    term = payment_term_for_document(doc, partner)
    received = parse_date(doc.get("payment_received_date"))
    rule = doc.get("payment_condition")
    if isinstance(rule, dict) and rule.get("name") == term:
        base = received if received and rule.get("base") == "receipt" else issue
        return commercial_rule_due_date(base, rule)
    base = received if received and "réception" in term.casefold() else issue
    return payment_term_due_date(base, term, (partner or {}).get("payment_day"))


def commercial_rule_due_date(day, rule):
    kind, days = rule["kind"], rule.get("days", 0)
    if kind == "month_end_then_days":
        return _end_of_month(day) + dt.timedelta(days=days)
    if kind == "fixed_day":
        due = _day_in_month(day, rule["day"])
        if due < day:
            due = _day_in_month(_end_of_month(day) + dt.timedelta(days=1), rule["day"])
        return due
    native = {"cash": 0, "net": 1, "month_end": 4, "days_then_month_end": 6}
    return settlement_due_date(day, native[kind], days)



def settlement_schedule(start, lines=None, total=None, day_of_month=0):
    """Découpe un montant en échéances selon les lignes du mode de règlement.

    Chaque ligne porte son pourcentage, son type d'engagement, ses jours et
    son jour du mois, comme `SettlementModeLineEntity`. La dernière ligne
    absorbe l'écart d'arrondi pour que la somme des échéances égale le total
    au centime près (arrondi de document à trois décimales, cf. §3.2).

    ``day_of_month`` est le Third.PaymentDate de la fiche : il remplace un
    DayOfMonth vide sur une ligne « …On », comme le repli du calcul EBP
    (DocumentHelper.CalculateCommitments 0x06007052 / RVA 0x347A9C).
    """
    lines = [line for line in (lines or DEFAULT_SETTLEMENT_LINES)
             if isinstance(line, dict)]
    if not lines:
        lines = DEFAULT_SETTLEMENT_LINES
    partner_day = normalise_payment_day(day_of_month)
    out = []
    remaining = round_amount(parse_number(total, 0)) if total is not None else None
    for index, line in enumerate(lines):
        percentage = round_half_away(parse_number(line.get("percentage"), 0), 3)
        if index == len(lines) - 1 and remaining is not None:
            amount = remaining
        elif total is not None:
            amount = round_amount(parse_number(total, 0) * percentage / 100.0)
            if remaining is not None:
                remaining = round_amount(remaining - amount)
        else:
            amount = 0.0
        kind = int(parse_number(line.get("commitment_type"), 1))
        dom = int(parse_number(line.get("day_of_month"), 0))
        if not dom and kind in PAYMENT_TYPE_USE_DAY:
            dom = partner_day
        out.append({
            "percentage": percentage,
            "amount": amount,
            "commitment_type": kind,
            "days": int(parse_number(line.get("days"), 0)),
            "day_of_month": dom,
            "accounting_month": bool(line.get("accounting_month")),
            "date": iso(settlement_due_date(
                start,
                kind,
                line.get("days", 0),
                dom,
                line.get("accounting_month", False))),
        })
    return out



def post_date_max_days(settings=None) -> int:
    """Nombre de jours de postdate autorisé (10 par défaut, 0..365).

    Preuve IL : SaleDocumentValidationComplexEntityMember.CreateMembers
    (0x06005DEA / RVA 0x212B44) initialise PostDateMaxAuthorizedDays à 10
    (IL_0733), entre 0 (IL_0201) et 365 (IL_04BD).
    """
    sales = (settings or {}).get("sales", {}) if settings else {}
    return max(0, min(POST_DATE_MAX_DAYS_LIMIT,
                      int(parse_number(sales.get("post_date_max_days"), POST_DATE_MAX_DAYS_DEFAULT))))


def post_date_limit(settings=None, base=None):
    """Date maximale d'une pièce de vente : aujourd'hui + PostDateMaxAuthorizedDays.

    CheckPostDateLimit (SaleDocumentHelper, 0x06006DC4 / RVA 0x2CC3B4) compare
    la date de la pièce à DateTime.Now.AddDays(PostDateMaxAuthorizedDays) et
    refuse au-delà (IL_01E6-IL_022F).
    """
    start = base or today()
    return start + dt.timedelta(days=post_date_max_days(settings))


def update_delivery_date_on_validation(settings=None) -> bool:
    """Option « mettre à jour la date de livraison des factures directes ».

    Lue dans SaleDocumentValidationComplexEntityMember.CreateMembers
    (0x06005DEA / RVA 0x212B44) et consommée par
    SaleInvoiceDbEntityDataAdapter.DateChangedOnValidating
    (0x0601316E / RVA 0x8EA358). Défaut faux.
    """
    sales = (settings or {}).get("sales", {}) if settings else {}
    return as_bool(sales.get("update_delivery_date_on_direct_invoice_validating"),
                   UPDATE_DELIVERY_DATE_ON_DIRECT_INVOICE_DEFAULT)


def note_document_date_change(doc, new_date, previous_date=None) -> int:
    """Mémorise l'écart de date, comme NewInvoiceDateInterval.

    DateChangedOnValidating calcule
    NewInvoiceDateInterval = DocumentDate.Value - DocumentDate.PreviousValue.Value
    (IL_0118..IL_0149). PreviousValue est la date enregistrée avant la
    modification : l'écart ne se cumule donc pas d'un enregistrement à l'autre,
    il est remplacé à chaque sauvegarde (zéro si la date n'a pas bougé).
    """
    old = parse_date(previous_date) if previous_date is not None else parse_date(doc.get("date"))
    new = parse_date(new_date)
    doc["pending_date_shift_days"] = (new - old).days if (old and new) else 0
    if new:
        doc["date"] = new.isoformat()
    return int(doc["pending_date_shift_days"])


def as_bool(value, default=False) -> bool:
    """Lit un booléen venant du formulaire, du JSON ou d'un CSV EBP."""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    text = str(value).strip().lower()
    if not text:
        return default
    return text not in ("0", "false", "non", "no", "off")


def commitment_date_action(settings=None) -> int:
    """Action du dossier quand une échéance est en retard (0, 1 ou 2).

    Valeurs lues dans ExceedAmountOptionsComplexEntityMemberBase.CreateMembers
    (0x06005DB5 / RVA 0x21127C) : la liste des valeurs reçoit « Afficher un
    avertissement » (1) puis « Bloquer la création du document » (2) ; la
    valeur par défaut est 1 (octet IL 0x17 à l'offset 0x09FB). Le test IL
    0x060136EF compare l'option à 1 puis à 2 : 0 ne fait rien.
    """
    sales = (settings or {}).get("sales", {}) if settings else {}
    try:
        value = int(parse_number(sales.get("commitment_date_action"),
                                 COMMITMENT_DATE_ACTION_DEFAULT))
    except (TypeError, ValueError):
        value = COMMITMENT_DATE_ACTION_DEFAULT
    return value if value in COMMITMENT_DATE_ACTIONS else COMMITMENT_DATE_ACTION_DEFAULT


def commitment_date_authorized(settings=None) -> bool:
    """Droit AuthorizeExceededAmount (1024) : l'utilisateur peut confirmer.

    Dans l'IL (0x060136EF, IL_009C..IL_00C6), le droit n'est consulté que si
    la gestion des utilisateurs est active ; sans droit, l'action 1 ou 2
    bloque. Gestion Plus n'a pas de comptes utilisateurs : ce réglage de
    dossier tient lieu du droit, actif par défaut (poste mono-utilisateur).
    """
    sales = (settings or {}).get("sales", {}) if settings else {}
    return as_bool(sales.get("commitment_date_authorized"),
                   COMMITMENT_DATE_AUTHORIZED_DEFAULT)


def clamp_due_commitments_x_days(value, default=DUE_COMMITMENTS_X_DAYS_DEFAULT) -> int:
    """Délai du tiers avant qu'une échéance ne compte comme en retard."""
    try:
        days = int(parse_number(value, default))
    except (TypeError, ValueError):
        days = default
    return max(0, min(DUE_COMMITMENTS_X_DAYS_LIMIT, days))


# Sous-types de vente dont le changement de date est verrouillé par la
# postdate. SaleDocumentHelper.GetIsValidatableDocumentSubType
# (0x06006DC8 / RVA 0x2CCC80) ne répond vrai que pour 2, 3, 4 et 5, et c'est
# seulement dans ce cas que OnDocumentDateChanging (0x06006DC6 / RVA 0x2CC8A8)
# annule la modification (e.Cancel = true) lorsque CheckPostDateLimit échoue.
POSTDATE_CHANGE_SUBTYPES = (2, 3, 4, 5)


def postdate_change_locked(flow, internal_type) -> bool:
    """Vrai si EBP refuse la saisie d'une date au-delà de la postdate.

    Facture (2), avoir (3), acompte (4) et avoir d'acompte (5) seulement : un
    devis, une commande ou un BL changent librement de date, la validation
    restant contrôlée par CheckPostDateLimit via ValidateDocument.
    """
    flow = "purchase" if flow == "purchase" else "sale"
    if flow != "sale":
        return False
    return ebp_document_type(flow, internal_type) in POSTDATE_CHANGE_SUBTYPES


def check_item_stock_enabled(settings=None) -> bool:
    """Réglage CheckItemStock (vrai par défaut, IL_0AB0 de 0x060062A4).

    SaleDocumentOptionComplexEntityMember.CreateMembers pose
    `CheckItemStock.DefaultExpression = true` (IL_0AB0..IL_0AB6) et
    `Nullable = false` (IL_06A1..IL_06A7).
    """
    sales = (settings or {}).get("sales", {}) if settings else {}
    value = sales.get("check_item_stock", CHECK_ITEM_STOCK_DEFAULT)
    if value is None:
        return CHECK_ITEM_STOCK_DEFAULT
    if isinstance(value, str):
        return value.strip().lower() not in ("0", "false", "non", "off", "")
    return bool(value)


def stock_control_type(settings=None) -> int:
    """Type de contrôle du stock : 0 réel, 1 virtuel, 2 disponible, 3 seuil.

    Preuve IL : ItemOptionsComplexEntityMember.CreateMembers
    (0x06006422 / RVA 0x243140), `StockControlType` non nullable
    (IL_0D0F..IL_0D16) et valeur par défaut 1 (IL_0C62..IL_0C6E). Les libellés
    viennent de `UpdateStockControlTypeValues` et de l'énumération
    `StockControlTypes` (0x04000D14..0x04000D17).
    """
    sales = (settings or {}).get("sales", {}) if settings else {}
    try:
        value = int(parse_number(sales.get("stock_control_type"), STOCK_CONTROL_DEFAULT))
    except (TypeError, ValueError):
        value = STOCK_CONTROL_DEFAULT
    return value if value in STOCK_CONTROL_LABELS else STOCK_CONTROL_DEFAULT


def item_available_stock(item, control_type=None, reserved=None) -> float:
    """Stock opposable à une quantité demandée, selon StockControlTypes.

    Preuve IL : DocumentLineEntityBase.ExecuteCheckStock
    (0x0601596A / RVA 0xA4BEDC), branches IL_0303..IL_0418 :
    - 0 (RealStock)      : StockItem.RealStock
    - 1 (VirtualStock)   : StockItem.VirtualStock, ou le stock virtuel à date
                           quand les mouvements virtuels sont activés
    - 2 (AvailableStock) : RealStock - quantités en préparation clients
                           + retours fournisseurs en préparation
    - 3 (ReplenishmentTreshold) : VirtualStock - StockToOrderThreshold

    Le stock virtuel = stock réel + quantités réservées par les commandes
    ouvertes (vente négative, achat positive), voir ORDER_STOCK_TYPES.
    `reserved` permet au contrôle d'une pièce d'exclure sa propre réservation ;
    sans valeur, on reprend l'écart déjà calculé entre stock virtuel et réel.

    Gestion Plus ne tient pas de quantités « en préparation » distinctes :
    le stock disponible (type 2) local vaut donc le stock réel.
    """
    item = item or {}
    kind = stock_control_type() if control_type is None else int(control_type)
    real = parse_number(item.get("real_stock"))
    if reserved is None:
        reserved = parse_number(item.get("virtual_stock"), real) - real
    virtual = real + parse_number(reserved)
    if kind == 0:
        return real
    if kind == 1:
        return virtual
    if kind == 3:
        return virtual - parse_number(item.get("reorder_level"))
    return real


def stock_check_quantity_part(total_quantity, available_stock, control_type,
                              reorder_level=0.0) -> str:
    """Message de quantité de GetCheckStockQuantityMessagePart.

    Preuve IL : DocumentLineEntityBase.GetCheckStockQuantityMessagePart
    (0x0601596F / RVA 0xA4D0EC). Le total est formaté avec
    QuantityDecimalNumber (5 décimales), puis :
    - type 3 : `Seuil de réapprovisionnement : {0}` (IL_00B0)
    - type 1 : `Quantité virtuelle en stock : {0}` (IL_00D8)
    - type 2 : `Quantité disponible : {0}` (IL_00D1)
    - type 0 : `Quantité en stock : {0}` (IL_00DF)
    Les libellés sont les ressources Resources.TotalWantedQuantity,
    ReplenishmentTreshold, VirtualStockQuantity, AvailableStockQuantity et
    StockQuantity, retrouvées dans l'assembly.
    """
    part = f"Quantité totale demandée : {qty_text(total_quantity)}."
    if int(control_type) == 3:
        return part + "\n" + f"Seuil de réapprovisionnement : {qty_text(reorder_level)}"
    if int(control_type) == 1:
        label = "Quantité virtuelle en stock"
    elif int(control_type) == 2:
        label = "Quantité disponible"
    else:
        label = "Quantité en stock"
    return part + "\n" + f"{label} : {qty_text(available_stock)}"


def stock_out_message(item, total_quantity, available_stock, control_type=None,
                      with_storehouse=True) -> str:
    """Message d'une ligne refusée par le contrôle de stock.

    Preuve IL : DocumentLineEntityBase.ExecuteCheckStock
    (0x0601596A / RVA 0xA4BEDC), IL_0B5E..IL_0BD8 :
      Resources.ItemIsOutOfStockInStorehouse ({0} = article, {1} = dépôt)
      ou Resources.ItemIsOutOfStock ({0} = article), puis un saut de ligne et
      GetCheckStockQuantityMessagePart. Les valeurs françaises retrouvées dans
      l'assembly sont `Stock insuffisant pour l'article [{0}] dans le dépôt
      [{1}]` et `Stock insuffisant pour l'article {0}`.
    """
    item = item or {}
    kind = stock_control_type() if control_type is None else int(control_type)
    caption = item.get("caption") or item.get("id") or "article"
    if with_storehouse:
        header = (f"Stock insuffisant pour l'article [{caption}] "
                  f"dans le dépôt [{item.get('storehouse') or 'Dépôt principal'}]")
    else:
        header = f"Stock insuffisant pour l'article {caption}"
    return header + "\n" + stock_check_quantity_part(
        total_quantity, available_stock, kind,
        parse_number(item.get("reorder_level")))


def _option_slug(value, length=4) -> str:
    text = unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode("ascii")
    text = "".join(ch for ch in text.upper() if ch.isalnum())
    return (text[:length] or "OPT").ljust(2, "X")


def range_combinations(options):
    """Toutes les combinaisons d'options d'une gamme, dans l'ordre des axes."""
    axes = []
    for option in options or []:
        values = [str(v).strip() for v in option.get("values", []) if str(v).strip()]
        if not values:
            return []
        axes.append(values)
    if not axes:
        return []
    return [tuple(combo) for combo in itertools.product(*axes)]


def range_combo_label(options, combo) -> str:
    parts = []
    for idx, value in enumerate(combo):
        name = options[idx].get("name", f"Option {idx + 1}") if idx < len(options) else ""
        parts.append(f"{name} {value}".strip())
    return " / ".join(parts)


def default_deposit_config():
    """Réglage par défaut d'une facture d'acompte (pourcentage et/ou montant)."""
    return {"mode": "percent", "percent": 30.0, "amount": 0.0, "base": "TTC",
            "vat_rate": 20.0, "due_days": 0, "label": ""}


# ---------------------------------------------------------------------------
# Modeles de documents commerciaux
# ---------------------------------------------------------------------------
# Quatre presentations, choisissables document par document ou par defaut dans
# les parametres. Toutes affichent le meme bloc legal obligatoire : seule la
# mise en page change, jamais les mentions (voir legal_blocks).
DOCUMENT_TEMPLATES = [
    {
        "id": "classique", "name": "Classique", "badge": "Marine & orange",
        "description": "Bandeau marine, logo à gauche, bloc client à gauche et mentions en pied.",
        "accent": "#14263D", "accent2": "#F5821F", "table": "band", "header": "band",
        "density": 1.0, "footer": "columns",
    },
    {
        "id": "moderne", "name": "Moderne", "badge": "Orange",
        "description": "Bandeau orange, client encadré à droite et totaux mis en avant.",
        "accent": "#E87516", "accent2": "#14263D", "table": "accent", "header": "band",
        "density": 1.0, "footer": "box",
    },
    {
        "id": "epure", "name": "Épuré", "badge": "Noir & blanc",
        "description": "Aucun aplat, filets fins et typographie sobre ; idéal pour les prestations.",
        "accent": "#2B3440", "accent2": "#2B3440", "table": "line", "header": "minimal",
        "density": 0.95, "footer": "plain",
    },
    {
        "id": "compact", "name": "Compact", "badge": "Vert",
        "description": "Dense et lisible, pensé pour les documents à nombreuses lignes.",
        "accent": "#1F6B5C", "accent2": "#C9A227", "table": "accent", "header": "band",
        "density": 0.82, "footer": "columns",
    },
]
DOCUMENT_TEMPLATE_IDS = [t["id"] for t in DOCUMENT_TEMPLATES]

# Valeurs communes aux modeles integres et personnalises. Un modele
# personnalise n'est qu'un dictionnaire de ces options, enregistre dans
# settings["documents"]["custom_templates"] : les documents deja valides
# gardent leur identifiant et leur rendu.
DOCUMENT_TEMPLATE_DEFAULTS = {
    "footer": "columns",
    # Le surtitre est facultatif. Il n'y a plus de mention générique
    # « document commercial » : seuls les textes saisis par l'utilisateur
    # sont imprimés.
    "tagline": "",
    "footer_note": "",
    "show_logo": True,
    "show_bank": True,
    "show_payment_card": True,
    "signature": False,
    "signature_label": "Signature et cachet",
    "builtin": True,
}
TEMPLATE_HEADERS = ("band", "minimal", "split")
TEMPLATE_TABLES = ("band", "accent", "line")
TEMPLATE_FOOTERS = ("columns", "box", "plain")
TEMPLATE_DENSITY_MIN = 0.70
TEMPLATE_DENSITY_MAX = 1.20


def _valid_template_colour(value, fallback):
    value = str(value or "").strip()
    if len(value) == 7 and value.startswith("#") and all(
            char in "0123456789abcdefABCDEF" for char in value[1:]):
        return value.upper()
    return fallback


def normalise_template(template, builtin=None):
    """Complete un modele sans jamais modifier le dictionnaire d'origine."""
    item = dict(template or {})
    for key, value in DOCUMENT_TEMPLATE_DEFAULTS.items():
        item.setdefault(key, value)
    item["accent"] = _valid_template_colour(item.get("accent"), "#14263D")
    item["accent2"] = _valid_template_colour(item.get("accent2"), "#F5821F")
    item["header"] = (item.get("header") if item.get("header") in TEMPLATE_HEADERS else "band")
    item["table"] = (item.get("table") if item.get("table") in TEMPLATE_TABLES else "band")
    item["footer"] = (item.get("footer") if item.get("footer") in TEMPLATE_FOOTERS else "columns")
    try:
        item["density"] = max(TEMPLATE_DENSITY_MIN,
                              min(TEMPLATE_DENSITY_MAX, float(item.get("density", 1.0))))
    except (TypeError, ValueError):
        item["density"] = 1.0
    item["name"] = str(item.get("name") or "").strip() or "Modèle sans nom"
    item["description"] = str(item.get("description") or "").strip()
    tagline = str(item.get("tagline") or "").strip()
    if tagline.upper() == "DOCUMENT COMMERCIAL":
        # Anciens modèles enregistrés : la mention générique est retirée.
        tagline = ""
    item["tagline"] = tagline.upper()[:48]
    item["footer_note"] = str(item.get("footer_note") or "").strip()[:160]
    item["signature_label"] = str(item.get("signature_label") or "Signature et cachet").strip()[:64]
    for key in ("show_logo", "show_bank", "show_payment_card", "signature"):
        item[key] = bool(item.get(key))
    item["builtin"] = bool(item.get("builtin") if builtin is None else builtin)
    return item


def custom_templates(settings):
    """Modeles personnalises du dossier, dans l'ordre de creation."""
    documents = (settings or {}).get("documents") or {}
    found = documents.get("custom_templates") or []
    return [normalise_template(item, False) for item in found if isinstance(item, dict)]


def document_templates(settings=None):
    """Tous les modeles disponibles : integres puis personnalises."""
    templates = [normalise_template(item, True) for item in DOCUMENT_TEMPLATES]
    seen = {item["id"] for item in templates}
    for item in custom_templates(settings):
        if not item.get("id") or item["id"] in seen:
            continue
        seen.add(item["id"])
        templates.append(item)
    return templates


def template_by_id(template_id, settings=None):
    for template in document_templates(settings):
        if template["id"] == template_id:
            return template
    return document_templates(settings)[0]


def template_name(template_id, settings=None):
    return template_by_id(template_id, settings)["name"]


def document_template(doc, settings):
    """Modele applique a une piece : choix de la piece, sinon defaut du flux."""
    templates = document_templates(settings)
    chosen = (doc or {}).get("template")
    for template in templates:
        if template["id"] == chosen:
            return template
    documents = (settings or {}).get("documents") or {}
    flow = (doc or {}).get("flow") or ("purchase" if int((doc or {}).get("type", 1)) >= 20 else "sale")
    key = "purchase_template" if flow == "purchase" else "sales_template"
    choice = documents.get(key)
    for template in templates:
        if template["id"] == choice:
            return template
    return templates[0]


def new_custom_template(base=None, name="Mon modèle"):
    """Copie editable d'un modele, avec un identifiant stable et propre."""
    item = normalise_template(base or DOCUMENT_TEMPLATES[0], False)
    item["id"] = "custom-" + uuid.uuid4().hex[:10]
    item["name"] = str(name or "Mon modèle").strip() or "Mon modèle"
    item["description"] = item.get("description") or "Modèle personnalisé du dossier."
    item["badge"] = "Personnalisé"
    item["builtin"] = False
    item.pop("created_at", None)
    return item


def save_custom_template(settings, template):
    """Cree ou met a jour un modele personnalise et renvoie sa copie enregistree.

    Les modeles integres ne sont jamais ecrases : les enregistrer cree une
    copie portant un identifiant `custom-...`. Les noms restent uniques, car
    l'interface les utilise aussi comme libelles de selection.
    """
    if settings is None:
        raise ValueError("Le dossier doit etre ouvert pour enregistrer un modèle.")
    item = normalise_template(template, False)
    if item.get("id") in DOCUMENT_TEMPLATE_IDS or not str(item.get("id", "")).startswith("custom-"):
        item["id"] = "custom-" + uuid.uuid4().hex[:10]
    documents = settings.setdefault("documents", {})
    custom = documents.setdefault("custom_templates", [])
    others = [t for t in document_templates(settings) if t["id"] != item["id"]]
    wanted = item["name"]
    used = {str(t.get("name", "")).strip().lower() for t in others}
    if wanted.lower() in used:
        counter = 2
        while f"{wanted} ({counter})".lower() in used:
            counter += 1
        wanted = f"{wanted} ({counter})"
    item["name"] = wanted
    item["badge"] = "Personnalisé"
    item["builtin"] = False
    previous = next((t for t in custom if t.get("id") == item["id"]), None)
    item["created_at"] = ((previous or {}).get("created_at")
                          or dt.datetime.now().isoformat(timespec="seconds"))
    item["updated_at"] = dt.datetime.now().isoformat(timespec="seconds")
    for index, existing in enumerate(custom):
        if existing.get("id") == item["id"]:
            custom[index] = item
            break
    else:
        custom.append(item)
    return normalise_template(item, False)


def delete_custom_template(settings, template_id):
    """Supprime un modele personnalise et remet les defauts sur Classique."""
    if not isinstance(settings, dict):
        return False
    documents = settings.setdefault("documents", {})
    custom = documents.get("custom_templates") or []
    kept = [item for item in custom if item.get("id") != template_id]
    removed = len(kept) != len(custom)
    documents["custom_templates"] = kept
    for key in ("sales_template", "purchase_template"):
        if documents.get(key) == template_id:
            documents[key] = DOCUMENT_TEMPLATES[0]["id"]
    return removed


# ---------------------------------------------------------------------------
# Mentions obligatoires des documents commerciaux (France, B2B/B2C)
# ---------------------------------------------------------------------------
def _text(value) -> str:
    return str(value or "").strip()


def _inline(*parts) -> str:
    return " · ".join(p for p in (_text(x) for x in parts) if p)


def is_vat_exemption_mention(value) -> bool:
    """Reconnaît la mention de franchise en base, quelle que soit sa graphie.

    Le dossier peut la porter avec un tiret, un cadratin, « art. » ou
    « article » : toutes ces variantes désignent la même mention légale. Elle
    n'est imprimée qu'une fois, sous le tableau de TVA (voir doc_design).
    """
    text = _text(value).lower().replace("—", "-").replace("–", "-")
    text = text.replace("’", "'").replace("º", "°")
    text = " ".join(text.split())
    if "261" in text and "formation" in text and "exon" in text:
        return True
    return (("293 b" in text or "293b" in text)
            and any(word in text for word in
                    ("non applicable", "franchise", "exon")))


def company_legal_identity(dossier, doc=None):
    """Identite complete du vendeur, telle qu'elle doit figurer sur la piece."""
    company = dossier.company
    legal_form = _text(company.get("legal_form"))
    capital = _text(company.get("capital"))
    first = _text(company.get("name"))
    if legal_form:
        first += " — " + legal_form
    if capital and legal_form not in ("Auto-entrepreneur", "Micro-entreprise", "Association"):
        first += " au capital de " + capital
    lines = [first]
    address = _text(company.get("address1"))
    if _text(company.get("address2")):
        address += (" — " if address else "") + _text(company.get("address2"))
    if address:
        lines.append(address)
    locality = _inline(company.get("zip"), company.get("city"))
    if locality:
        lines.append(locality)
    if _text(company.get("country")) and _text(company.get("country")).upper() != "FR":
        lines.append("Pays : " + _text(company.get("country")).upper())
    ids = []
    if _text(company.get("siret")):
        ids.append("SIRET " + _text(company.get("siret")))
    if _text(company.get("rcs")):
        ids.append(_text(company.get("rcs")))
    if ids:
        lines.append(_inline(*ids))
    # La mention de franchise en base (293 B) n'est plus répétée dans
    # l'identité du vendeur : elle est imprimée une seule fois, en clair,
    # directement sous le tableau de TVA.
    if _text(company.get("vat_number")) and not company.get("vat_exempt"):
        lines.append("TVA intracommunautaire " + _text(company.get("vat_number")))
    contact = _inline(company.get("phone"), company.get("email"), company.get("website"))
    if contact:
        lines.append(contact)
    if _text(company.get("naf")):
        lines.append("Code APE " + _text(company.get("naf")))
    return lines


def partner_legal_identity(partner):
    if not partner:
        return []
    lines = [_text(partner.get("name"))]
    address = _text(partner.get("address1"))
    if _text(partner.get("address2")):
        address += (" — " if address else "") + _text(partner.get("address2"))
    if address:
        lines.append(address)
    locality = _inline(partner.get("zip"), partner.get("city"))
    if locality:
        lines.append(locality)
    country = _text(partner.get("country"))
    if country and country.upper() != "FR":
        lines.append("Pays : " + country.upper())
    ids = []
    if _text(partner.get("siret")):
        ids.append("SIRET " + _text(partner.get("siret")))
    if _text(partner.get("vat_number")):
        ids.append("TVA " + _text(partner.get("vat_number")))
    if ids:
        lines.append(_inline(*ids))
    return [line for line in lines if line]


def _mentions(dossier):
    return [_text(m) for m in dossier.settings.get("legal_mentions", []) if _text(m)]


def education_enabled(dossier) -> bool:
    """Le mode Education desactive les blocages de conformite du dossier."""
    try:
        return bool((dossier.settings.get("education") or {}).get("enabled"))
    except AttributeError:
        return False


def education_label(settings) -> str:
    return _text(((settings or {}).get("education") or {}).get("label")) or "Éducation"


def document_origin_entry(doc) -> dict:
    """Instantane d'une piece dans la chaine d'anteriorite."""
    totals = (doc or {}).get("totals") or {}
    return {"id": (doc or {}).get("id", ""), "type": int((doc or {}).get("type", 0) or 0),
            "number": (doc or {}).get("number", ""), "date": (doc or {}).get("date", ""),
            "amount_ht": parse_number(totals.get("amount_ht")),
            "amount_ttc": parse_number(totals.get("amount_ttc")),
            "state": int((doc or {}).get("state", 0) or 0)}


def document_origin_chain(dossier, doc) -> list:
    """Ancetres d'une piece, du plus ancien au plus recent.

    La chaine est enregistree a la transformation ; a defaut (dossiers
    anterieurs), elle est reconstruite en remontant les liens origin_id. On
    garde la liste la plus complete des deux, pour ne jamais tronquer une
    anteriorite ancienne dont le lien direct aurait ete perdu.
    """
    stored = [dict(entry) for entry in ((doc or {}).get("origin_chain") or [])
              if isinstance(entry, dict)]
    walked, seen, current = [], set(), doc or {}
    while True:
        origin_id = current.get("origin_id")
        if not origin_id or origin_id in seen:
            break
        seen.add(origin_id)
        source = dossier.doc(origin_id) if hasattr(dossier, "doc") else None
        if not source:
            break
        walked.append(document_origin_entry(source))
        current = source
    walked.reverse()
    chain = stored if len(stored) >= len(walked) else walked
    if not chain:
        # Import EBP ou piece ancienne : le lien est parfois porte par le seul
        # couple origin_type / origin_number, sans identifiant local.
        origin_number = _text((doc or {}).get("origin_number"))
        origin_type = int((doc or {}).get("origin_type", 0) or 0)
        if origin_number and origin_type:
            chain.append({"id": "", "type": origin_type, "number": origin_number, "date": ""})
    return chain


def document_origin_trace(dossier, doc) -> list:
    """Toute l'anteriorite d'une piece, du plus ancien au plus recent.

    Chaque entree reunit ce qui identifie la piece d'origine (type, numero,
    date) et ce qui la rend verifiable (montants HT/TTC, etat). Les valeurs
    sont relues sur la piece quand elle existe encore ; les dossiers importes
    ou les pieces supprimees gardent l'instantane enregistre au transfert.
    """
    trace = []
    seen = set()
    for entry in document_origin_chain(dossier, doc):
        if not isinstance(entry, dict):
            continue
        item = dict(entry)
        doc_id = _text(item.get("id"))
        source = dossier.doc(doc_id) if doc_id and hasattr(dossier, "doc") else None
        if source:
            totals = dossier.recalc(source)
            item.update({
                "type": int(source.get("type", item.get("type", 0)) or 0),
                "number": _text(source.get("number")) or item.get("number", ""),
                "date": source.get("date") or item.get("date", ""),
                "amount_ht": parse_number(totals.get("amount_ht")),
                "amount_ttc": parse_number(totals.get("amount_ttc")),
                "state": int(source.get("state", 0) or 0),
                "sealed": bool(source.get("sealed")),
                "amount_known": True,
            })
        else:
            amounts_known = "amount_ttc" in item or "amount_ht" in item
            item["amount_ht"] = parse_number(item.get("amount_ht"))
            item["amount_ttc"] = parse_number(item.get("amount_ttc"))
            item["state"] = int(item.get("state", 0) or 0)
            item["sealed"] = bool(item.get("sealed"))
            item["amount_known"] = amounts_known
        key = doc_id or f"{item.get('type')}:{item.get('number')}"
        if key in seen:
            continue
        seen.add(key)
        item["label"] = doc_type_label(item.get("type"))
        trace.append(item)
    return trace


def origin_chain_mention(doc) -> str:
    """Mention « Transfere de ... » avec toute l'anteriorite de la chaine."""
    labels = []
    for entry in (doc or {}).get("origin_chain") or []:
        if not isinstance(entry, dict):
            continue
        label = doc_type_label(entry.get("type")).lower()
        number = _text(entry.get("number"))
        if number:
            labels.append(f"{label} n°{number}")
        else:
            labels.append(f"{label} (brouillon)")
    if not labels:
        # Compatibilite avec une piece transformee avant l'ajout de la chaine.
        number = _text((doc or {}).get("origin_number"))
        if number and (doc or {}).get("origin_id"):
            labels.append(f"{doc_type_label((doc or {}).get('origin_type')).lower()} n°{number}")
    if not labels:
        return ""
    if len(labels) == 1:
        return "Transféré de " + labels[0] + "."
    return ("Transféré de " + labels[-1] + " · chaîne : " + " → ".join(labels) + ".")


def _exemption_reason(dossier, doc):
    """Motif d'exonération retenu pour une pièce, selon la territorialité."""
    totals = doc.get("totals") or dossier.recalc(doc)
    if parse_number(totals.get("vat")) > 0.004:
        return ""
    reasons = [_text(r) for r in (dossier.settings.get("exemption_reasons") or [])
               if _text(r)]
    partner = dossier.partner(doc.get("partner_id")) or {}
    territory = _text(partner.get("territoriality"))
    preferred = []
    if territory == "Export":
        preferred = [r for r in reasons if "262" in r]
    elif territory == "Union européenne":
        preferred = [r for r in reasons if "283" in r or "autoliq" in r.lower()]
    elif territory in ("France", "DOM-TOM", "Monaco", ""):
        preferred = [r for r in reasons if "293" in r]
    return (preferred or reasons or ["TVA non applicable — article 293 B du CGI"])[0]


def vat_exemption_note(dossier, doc):
    """Mention de TVA à imprimer une seule fois, sous le tableau de TVA.

    Elle couvre la franchise en base (293 B) du vendeur et, à défaut, le motif
    d'exonération 293 B sélectionné pour la pièce. Les autres motifs (262,
    283-2…) restent dans les conditions, comme avant.
    """
    company = dossier.company or {}
    totals = doc.get("totals") or dossier.recalc(doc)
    regime = str(doc.get("vat_regime") or VAT_REGIME_DEFAULT)
    if regime == "Autoliquidation BTP":
        # Une pièce BTP ne porte jamais la franchise 293 B : la TVA est due
        # par le preneur et la mention 283-2 la remplace.
        return ""
    if formation_vat(doc):
        return FORMATION_VAT_MENTION
    if regime == "Franchise en base 293 B":
        return FRANCHISE_293B_MENTION
    if parse_number(totals.get("vat")) > 0.004:
        return ""
    if company.get("vat_exempt"):
        return FRANCHISE_293B_MENTION
    reason = _exemption_reason(dossier, doc)
    return reason if is_vat_exemption_mention(reason) else ""


def legal_notes(dossier, doc):
    """Conditions et mentions qui doivent etre imprimees sur la piece."""
    typ = int(doc.get("type", 0))
    flow = doc.get("flow") or ("purchase" if typ >= 20 else "sale")
    regime = str(doc.get("vat_regime") or VAT_REGIME_DEFAULT)
    notes = []
    if regime == "Autoliquidation BTP":
        notes.append(BTP_VAT_MENTION)
        if flow == "purchase":
            totals = doc.get("totals") or dossier.recalc(doc)
            notes.append(
                "Montant à payer au fournisseur : "
                + money(totals.get("payable_supplier", totals.get("amount_ttc")))
                + " HT — TVA à autoliquider : "
                + money(totals.get("reverse_charge_vat"))
                + " (aucune TVA payée au fournisseur).")
    elif regime == "Franchise en base 293 B":
        notes.append(FRANCHISE_293B_MENTION)
    # L'antériorité n'est plus noyée dans les conditions de pied de page :
    # elle est présentée dans le bloc « Transféré de » juste avant le détail
    # des lignes (voir document_origin_trace).
    if is_quote(typ):
        validity = quote_validity_date(doc)
        notes.append(f"Devis gratuit valable jusqu'au {fr_date(validity)} "
                     f"({quote_validity_days(doc)} jours) — document non contractuel.")
        term = payment_term_for_document(doc, dossier.partner(doc.get("partner_id")))
        notes.append("Échéance de règlement : " + term +
                     " (condition sans date ; l'échéance sera datée sur la facture).")
        if _text(doc.get("payment_mode")):
            notes.append("Mode de règlement : " + _text(doc.get("payment_mode")))
    elif typ in (4, 21):
        notes.append("Bon de commande — toute livraison doit rappeler la référence de cette commande.")
    elif typ in (6, 22):
        notes.append("Bon de livraison — document non facturé. Marchandises reçues sous réserve de contrôle.")
    elif typ in (8,):
        notes.append("Bon de retour — la marchandise réintègre le stock et compense le bon de livraison d'origine.")
    elif typ in (9, 11, 24):
        origin = _text(doc.get("origin_number")) or _text(doc.get("reference"))
        notes.append("Avoir sur facture d'origine n° " + (origin or "à préciser") +
                     " — ce document annule et remplace la pièce d'origine à due concurrence.")
    elif typ in (10, 25):
        notes.append("Facture d'acompte — le montant sera déduit de la facture finale.")
    elif flow == "purchase" and typ in (23, 24):
        origin = _text(doc.get("origin_number")) or _text(doc.get("reference"))
        notes.append("Facture fournisseur — pièce interne de contrôle" +
                     (f" ; n° d'origine {origin}" if origin else " ; n° d'origine à préciser") + ".")
    if not is_quote(typ):
        due = parse_date(doc.get("due_date"))
        if due:
            notes.append("Date d'échéance de paiement : " + fr_date(due))
        if is_invoice(typ):
            term = payment_term_for_document(doc, dossier.partner(doc.get("partner_id")))
            notes.append("Échéance de règlement : " + term)
        if _text(doc.get("payment_mode")):
            notes.append("Mode de règlement : " + _text(doc.get("payment_mode")))
    # Les trois mentions legales structurees figurent sur toute piece commerciale
    # (factures, avoirs, acomptes, devis, commandes et bons de livraison).
    # La mention de franchise en base (293 B) est retirée de ce bloc : elle est
    # imprimée une seule fois, sous le tableau de TVA, par doc_design.
    notes.extend(m for m in _mentions(dossier)
                 if not is_vat_exemption_mention(m))
    totals = doc.get("totals") or {}
    if parse_number(totals.get("vat")) <= 0.004 and regime not in (
            "Autoliquidation BTP", "Franchise en base 293 B", VAT_REGIME_FORMATION):
        reason = _exemption_reason(dossier, doc)
        # Une mention 293 B est déjà portée par le tableau de TVA ; les autres
        # motifs (export 262, autoliquidation 283-2, motif libre) restent dans
        # les conditions imprimées.
        if reason and not is_vat_exemption_mention(reason):
            notes.append(reason)
    elif not formation_vat(doc) and _text(doc.get("vat_payment_mode")) == "Encaissements":
        notes.append("TVA exigible sur les encaissements.")
    if parse_number(totals.get("ecotax")) > 0:
        notes.append("Éco-contribution incluse dans le total, conformément à la filière REP.")
    if flow == "purchase" and doc.get("reverse_charge"):
        notes.append("Autoliquidation de la TVA par le preneur — article 283-2 du CGI.")
    if _text(doc.get("notes")):
        notes.append("Mentions particulières : " + _text(doc.get("notes")))
    seen, unique = set(), []
    for note in notes:
        if note and note not in seen:
            seen.add(note)
            unique.append(note)
    return unique


def legal_blocks(dossier, doc):
    """Blocs prets a imprimer : vendeur, client/fournisseur, conditions."""
    typ = int(doc.get("type", 0))
    flow = doc.get("flow") or ("purchase" if typ >= 20 else "sale")
    partner = dossier.partner(doc.get("partner_id")) or {}
    if flow == "purchase":
        seller_title = "ACHETEUR"
        buyer_title = "FOURNISSEUR"
    else:
        seller_title = "VENDEUR"
        buyer_title = "CLIENT"
    return [
        (seller_title, company_legal_identity(dossier, doc)),
        (buyer_title, partner_legal_identity(partner)),
        ("CONDITIONS & MENTIONS OBLIGATOIRES", legal_notes(dossier, doc)),
    ]


def legal_checks(dossier, doc):
    """Controles de conformite d'une piece commerciale.

    Chaque controle indique s'il est bloquant : une facture, un avoir ou un
    acompte ne peut pas etre valide tant qu'un controle bloquant echoue.
    """
    checks = []
    typ = int(doc.get("type", 0))
    flow = doc.get("flow") or ("purchase" if typ >= 20 else "sale")
    is_invoice_doc = typ in (2, 7, 9, 10, 11, 23, 24, 25)
    partner = dossier.partner(doc.get("partner_id")) or {}
    company = dossier.company
    totals = doc.get("totals") or dossier.recalc(doc)

    def add(check_id, label, ok, detail="", blocking=False, group="Identité", fix=None):
        # `fix` indique l'écran où corriger le contrôle : il alimente le bouton
        # « Corriger » de la vérification de la pièce et de la fenêtre des
        # mentions obligatoires. Une cible absente signifie « rien à ouvrir ».
        checks.append({"id": check_id, "label": label, "ok": bool(ok),
                       "detail": "" if ok else detail, "blocking": bool(blocking),
                       "group": group, "fix": dict(fix or {})})

    # 1. identite de l'entreprise qui emet la piece
    missing = []
    for key, label in (("name", "raison sociale"), ("legal_form", "forme juridique"),
                       ("address1", "adresse"), ("zip", "code postal"), ("city", "ville"),
                       ("siret", "SIRET")):
        if not _text(company.get(key)):
            missing.append(label)
    if _text(company.get("siret")) and siret_problem(company.get("siret"), company):
        missing.append("SIRET valide (clé de contrôle)")
    if not (company.get("vat_exempt") or formation_vat(doc) or doc.get("vat_regime") == "Franchise en base 293 B") and not _text(company.get("vat_number")):
        missing.append("numéro de TVA intracommunautaire")
    no_rcs = legal_form_without_rcs(company.get("legal_form"))
    if not no_rcs:
        if not _text(company.get("rcs")):
            missing.append("RCS / ville d'immatriculation")
        if not _text(company.get("capital")):
            missing.append("capital social")
    identity_label = ("Identité complète du vendeur (raison sociale, adresse, SIRET, TVA)"
                      if no_rcs else
                      "Identité complète du vendeur (raison sociale, adresse, SIRET, TVA, RCS, capital)")
    add("seller_identity", identity_label,
        not missing, "À compléter dans Paramètres société : " + ", ".join(missing) + ".",
        blocking=True, group="Identité",
        fix={"target": "settings", "section": "company"})

    # 2. identite de l'acheteur ou du fournisseur
    missing = []
    for key, label in (("name", "nom"), ("address1", "adresse"), ("zip", "code postal"),
                       ("city", "ville")):
        if not _text(partner.get(key)):
            missing.append(label)
    private_individual = is_private_individual(partner)
    is_company = (not private_individual) and partner.get(
        "is_company",
        partner.get("legal_form") not in ("Particulier", "Auto-entrepreneur"))
    if is_company and not _text(partner.get("siret")):
        missing.append("SIRET")
    if is_company and _text(partner.get("siret")) and siret_problem(partner.get("siret"), partner):
        missing.append("SIRET valide (clé de contrôle)")
    need_vat = _text(partner.get("territoriality")) not in ("", "France", "DOM-TOM", "Monaco")
    if need_vat and is_company and not _text(partner.get("vat_number")):
        missing.append("numéro de TVA intracommunautaire")
    add("buyer_identity",
        "Identité complète du client" if flow == "sale" else "Identité complète du fournisseur",
        not missing, "À compléter dans la fiche du tiers : " + ", ".join(missing) + ".",
        blocking=True, group="Identité",
        fix={"target": "partner", "partner_id": partner.get("id", "")})

    # 3. numero et date
    missing = []
    if not _text(doc.get("number")) and doc.get("validation_state"):
        missing.append("numéro")
    if not parse_date(doc.get("date")):
        missing.append("date")
    add("number_date", "Numéro et date du document", not missing,
        "Complétez : " + ", ".join(missing) + ".", blocking=True, group="Pièce",
        fix={"target": "doc"})

    # 4. lignes detaillées
    lines = doc.get("lines", [])
    problems = []
    if not lines:
        problems.append("aucune ligne")
    for idx, line in enumerate(lines, 1):
        if not _text(line.get("caption")):
            problems.append(f"ligne {idx} sans désignation")
        if abs(parse_number(line.get("qty"))) < 0.000001:
            problems.append(f"ligne {idx} à quantité nulle")
        if is_invoice_doc and not _text(line.get("unit")):
            problems.append(f"ligne {idx} sans unité")
    add("lines", "Désignation, quantité et unité de chaque ligne", not problems,
        "Corrigez : " + " ; ".join(problems[:4]) + ".", blocking=True, group="Pièce",
        fix={"target": "doc"})

    # 5. ventilation et coherence des totaux
    mismatch = abs(parse_number(totals.get("amount_ht")) + parse_number(totals.get("vat"))
                   - parse_number(totals.get("amount_ttc"))) > 0.02
    groups = totals.get("vat_groups") or []
    groups_sum = abs(sum(parse_number(g.get("vat")) for g in groups)
                     - parse_number(totals.get("vat"))) > 0.02
    add("totals", "Total HT + TVA = total TTC, ventilation par taux de TVA",
        not (mismatch or groups_sum), "Les totaux ou la ventilation TVA ne se recoupent pas.",
        blocking=True, group="TVA", fix={"target": "doc"})

    # 6. reglement ou validite
    if is_quote(typ):
        add("terms", "Date de validité commerciale du devis",
            bool(quote_validity_date(doc))
            and 0 <= quote_validity_days(doc) <= QUOTE_VALIDITY_MAX_DAYS,
            f"Renseignez une durée de validité entre 0 et {QUOTE_VALIDITY_MAX_DAYS} jours.",
            blocking=False, group="Règlement")
        term = payment_term_for_document(doc, partner)
        add("quote_payment_term", "Échéance de règlement du devis (comptant, 30 jours fin de mois, 30 jours à réception…)",
            bool(term), "Choisissez une condition de règlement : comptant, 30 jours fin de mois, "
                        "30 jours à réception, etc. Aucune date n'est portée sur le devis.",
            blocking=True, group="Règlement",
            fix={"target": "doc", "tab": "payment"})
    elif is_invoice_doc:
        missing = []
        if not parse_date(doc.get("due_date")):
            missing.append("échéance")
        if not _text(doc.get("payment_mode")):
            missing.append("mode de règlement")
        add("terms", "Conditions et date de règlement", not missing,
            "Complétez : " + ", ".join(missing) + ".", blocking=True, group="Règlement",
            fix={"target": "doc", "tab": "payment"})

    # 7. trois mentions legales structurees
    mentions = _mentions(dossier)
    joined = " ".join(mentions).lower()
    has_penalty = "pénalité" in joined or "penalite" in joined
    has_indemnity = "40" in joined and ("indemnité" in joined or "recouvrement" in joined)
    has_discount = "escompte" in joined
    add("legal_mentions",
        "Pénalités de retard, indemnité forfaitaire de 40 € et escompte",
        has_penalty and has_indemnity and has_discount and len(mentions) >= 3,
        "Renseignez les trois mentions légales dans Paramètres → Mentions légales.",
        blocking=is_invoice_doc, group="Mentions",
        fix={"target": "settings", "section": "legal"})

    # 8. exoneration de TVA : motif obligatoire si aucune TVA
    zero_vat = parse_number(totals.get("vat")) <= 0.004 and any(
        parse_number(line.get("vat_rate")) == 0 for line in lines)
    reasons = [r for r in dossier.settings.get("exemption_reasons", []) if _text(r)]
    add("vat_exemption", "Motif d'exonération de TVA", (not zero_vat) or bool(reasons) or formation_vat(doc),
        "Ajoutez un motif d'exonération (article 262, 293 B du CGI…).",
        blocking=bool(zero_vat) and is_invoice_doc, group="Mentions",
        fix={"target": "settings", "section": "legal"})
    if company.get("vat_exempt"):
        add("vat_franchise", "Cohérence de la franchise en base (aucune TVA facturée)",
            parse_number(totals.get("vat")) <= 0.004,
            "La société est déclarée en franchise en base : passez les lignes à 0 % de TVA.",
            blocking=is_invoice_doc, group="TVA",
            fix={"target": "settings", "section": "company"})

    # 9. reference a la facture d'origine
    if typ in (9, 11, 24):
        origin = _text(doc.get("origin_number")) or _text(doc.get("reference"))
        add("origin", "Référence à la facture d'origine (avoir)",
            bool(origin), "Indiquez le numéro de la facture annulée.",
            blocking=True, group="Pièce", fix={"target": "doc"})
    if flow == "purchase" and typ in (23, 24):
        add("supplier_invoice", "Numéro de facture du fournisseur",
            bool(_text(doc.get("origin_number")) or _text(doc.get("reference"))),
            "Saisissez le numéro de la facture fournisseur (ou importez-la).",
            blocking=True, group="Pièce", fix={"target": "doc"})

    # 10. categorie d'operations et codes UNECE (Factur-X)
    if is_invoice_doc:
        add("operation_category", "Catégorie d'opérations (livraisons / prestations / mixte)",
            bool(normalise_operation_category(doc.get("operation_category"))),
            "Choisissez la catégorie d'opérations dans l'onglet Facture électronique.",
            blocking=False, group="Facturation électronique",
            fix={"target": "doc", "tab": "einvoice"})
        bad_units = [line.get("unit") for line in lines
                     if _text(line.get("unit"))
                     and not 1 <= len(_text(line.get("unit"))) <= UNIT_CODE_MAX_LENGTH]
        add("unece", "Codes d'unité (1 à 3 caractères)", not bad_units,
            "Corrigez les unités : " + ", ".join(str(u) for u in bad_units[:4]) + ".",
            blocking=False, group="Facturation électronique",
            fix={"target": "option_lists", "name": "units"})

    # 11. adresse de livraison
    if typ in (6, 8, 22):
        add("delivery_address", "Adresse de livraison", bool(_text(partner.get("address1"))),
            "Renseignez l'adresse de livraison du tiers.", blocking=True, group="Livraison",
            fix={"target": "partner", "partner_id": partner.get("id", "")})
    return checks


def legal_blocking_issues(dossier, doc):
    if education_enabled(dossier):
        return []
    return [c for c in legal_checks(dossier, doc) if not c["ok"] and c["blocking"]]


def legal_status(dossier, doc):
    checks = legal_checks(dossier, doc)
    missing = [c for c in checks if not c["ok"]]
    education = education_enabled(dossier)
    return {"ok": not missing, "checks": checks, "missing": missing,
            "blocking": [] if education else [c for c in missing if c["blocking"]],
            "education": education,
            "score": int(round(100 * (len(checks) - len(missing)) / max(1, len(checks))))}


def status_label(value) -> str:
    return STATUS_LABELS.get(int(value or 0), "Actif")


CGV_DEFAULT_TEXT = """CONDITIONS GÉNÉRALES DE VENTE

Article 1 — Objet et champ d'application
Les présentes conditions générales de vente (ci-après « les CGV ») régissent l'ensemble des ventes de produits et des prestations de services réalisées par {{societe.nom}}, dont le siège est situé {{societe.adresse}}, {{societe.cpville}}, immatriculée sous le numéro SIRET {{societe.siret}} et sous le numéro {{societe.rcs}}. Elles s'appliquent à toute commande, devis ou contrat accepté par le client et prévalent sur les conditions d'achat du client, sauf accord écrit contraire.

Article 2 — Devis et commande
Les devis sont établis gratuitement et restent valables trente (30) jours à compter de leur date, sauf mention contraire. La commande n'est définitive qu'après acceptation écrite du devis, bon de commande signé ou validation du devis par le client. Toute modification demandée après acceptation peut entraîner un nouveau devis et un nouveau délai.

Article 3 — Prix
Les prix sont exprimés en euros hors taxes et sont ceux en vigueur à la date de la commande. La TVA au taux en vigueur est ajoutée aux prix hors taxes. Les frais de port, de déplacement, d'emballage ou de mise en service sont facturés en supplément lorsqu'ils ne sont pas inclus dans le devis.

Article 4 — Modalités de règlement
Sauf conditions particulières écrites, les factures sont payables à trente (30) jours date de facture, par virement bancaire sur le compte indiqué sur la facture. Aucun escompte n'est accordé pour paiement anticipé. Les acomptes éventuellement demandés sont dus à la commande et imputés sur la facture finale.

Article 5 — Retard de paiement
Tout retard de paiement entraîne de plein droit l'application d'intérêts de retard au taux de trois (3) fois le taux d'intérêt légal en vigueur, ainsi que l'indemnité forfaitaire pour frais de recouvrement de quarante (40) euros prévue par l'article D. 441-5 du code de commerce. Ces sommes sont dues sans mise en demeure préalable.

Article 6 — Livraison et transfert des risques
Les délais de livraison ou d'exécution sont indiqués à titre prévisionnel et courent à compter de la réception de la commande et, le cas échéant, de l'acompte. Les risques sont transférés au client à la remise des marchandises au transporteur ou à la mise à disposition. Le client doit vérifier les marchandises à la livraison et signaler toute réserve au transporteur et au vendeur.

Article 7 — Réclamations et garanties
Les réclamations relatives à une livraison doivent être formulées par écrit dans les huit (8) jours suivant la réception. Les produits sont garantis contre les défauts de conformité et les vices cachés dans les conditions légales. La garantie ne couvre pas l'usure normale, le défaut d'entretien, la mauvaise utilisation ou une intervention non autorisée.

Article 8 — Réserve de propriété et droit de rétention
Les marchandises vendues restent la propriété du vendeur jusqu'au paiement intégral de leur prix. Le vendeur peut conserver les biens ou documents en sa possession jusqu'au règlement complet des sommes dues, sans préjudice de toute autre action.

Article 9 — Annulation et résiliation
Toute annulation d'une commande déjà acceptée ou d'une prestation planifiée peut donner lieu à facturation des travaux réalisés, des frais engagés et des créneaux réservés, dans la limite du préjudice subi. En cas de manquement grave d'une partie, l'autre partie peut résoudre la commande après mise en demeure restée sans effet pendant quinze (15) jours.

Article 10 — Force majeure
Aucune partie ne peut être tenue responsable d'un retard ou d'une inexécution résultant d'un événement de force majeure au sens de l'article 1218 du code civil. La partie concernée informe l'autre par écrit dans les meilleurs délais et les obligations sont suspendues pendant la durée de l'événement.

Article 11 — Propriété intellectuelle et confidentialité
Les études, plans, documents, logiciels et créations remis au client restent la propriété de leur auteur et ne peuvent être reproduits ou diffusés sans autorisation écrite. Chaque partie conserve la confidentialité des informations échangées à l'occasion de la commande.

Article 12 — Données personnelles
Les données personnelles collectées sont nécessaires à la gestion de la relation commerciale, à la facturation et au recouvrement. Elles sont conservées pendant la durée légale et traitées conformément au règlement (UE) 2016/679. Le client dispose d'un droit d'accès, de rectification, d'effacement et d'opposition auprès de {{societe.email}}.

Article 13 — Droit applicable et litiges
Les présentes CGV sont soumises au droit français. En cas de difficulté, les parties s'efforcent de trouver une solution amiable avant toute action. À défaut, tout litige relatif à leur interprétation ou à leur exécution relève de la compétence exclusive du tribunal de commerce de {{societe.ville}}.
"""


def cgv_settings(dossier):
    """Réglages des CGV, créés à la volée pour les dossiers antérieurs."""
    if dossier is None:
        return default_cgv_settings()
    settings = dossier.settings
    cgv = settings.get("cgv")
    if not isinstance(cgv, dict):
        cgv = default_cgv_settings()
        settings["cgv"] = cgv
    cgv.setdefault("title", "Conditions générales de vente")
    if not str(cgv.get("text") or "").strip():
        cgv["text"] = CGV_DEFAULT_TEXT
    cgv.setdefault("version", 1)
    cgv.setdefault("updated", "")
    cgv.setdefault("attach_by_default", False)
    return cgv


def cgv_company_values(dossier):
    company = (dossier.company if dossier is not None else {}) or {}
    address = " ".join(part for part in (
        str(company.get("address1") or "").strip(),
        str(company.get("address2") or "").strip()) if part)
    return {
        "societe.nom": str(company.get("name") or "").strip(),
        "societe.adresse": address,
        "societe.cpville": " ".join(part for part in (
            str(company.get("zip") or "").strip(),
            str(company.get("city") or "").strip()) if part),
        "societe.siret": str(company.get("siret") or "").strip(),
        "societe.rcs": str(company.get("rcs") or "").strip(),
        "societe.tva": str(company.get("vat_number") or "").strip(),
        "societe.ville": str(company.get("city") or "").strip(),
        "societe.email": str(company.get("email") or "").strip(),
        "societe.telephone": str(company.get("phone") or "").strip(),
    }


def cgv_text(dossier, resolve=True):
    """Texte des CGV, jetons société remplacés pour l'impression."""
    text = str(cgv_settings(dossier).get("text") or "").strip()
    if not resolve or dossier is None:
        return text
    values = cgv_company_values(dossier)
    for key, value in values.items():
        text = text.replace("{{%s}}" % key, value or "—")
    return text


def save_cgv(dossier, text, title=None, attach_by_default=None):
    cgv = cgv_settings(dossier)
    cgv["text"] = str(text or "").strip() or CGV_DEFAULT_TEXT
    if title is not None:
        cgv["title"] = str(title or "").strip() or "Conditions générales de vente"
    if attach_by_default is not None:
        cgv["attach_by_default"] = bool(attach_by_default)
    cgv["updated"] = dt.datetime.now().isoformat(timespec="seconds")
    cgv["version"] = int(cgv.get("version") or 0) + 1
    dossier.log("CGV enregistrées",
                "%s · version %s" % (cgv.get("title"), cgv["version"]))
    dossier.save()
    return cgv


def default_cgv_settings():
    return {
        "title": "Conditions générales de vente",
        "text": CGV_DEFAULT_TEXT,
        "version": 1,
        "updated": "",
        "attach_by_default": False,
    }


# Couvertures d'une garantie d'équipement, dans l'ordre où
# CustomerProductEntity.InitializeGuaranteeStartDates (0x0601480B / RVA
# 0x198D370) les initialise : pièces, main d'œuvre, déplacement.
GUARANTEE_COVERAGES = (("parts", "Pièces"), ("labour", "Main d'œuvre"),
                       ("travel", "Déplacement"))


def default_guarantee_types():
    """Types de garantie livrés avec le dossier.

    Valeurs lues dans le jeu de démonstration EBP 24.1 (GuaranteeType.csv) :
    « Extension de garantie 1 an » et « Extension de garantie 2 ans » n'ont
    aucune durée producteur et 12 / 24 mois commerciaux sur les trois
    couvertures. La durée totale suit GuaranteeTypeEntity.get_TotalPartsDuration
    (0x06014ADC) : maximum producteur/commercial quand la couverture est
    incluse dans la garantie producteur, addition sinon.
    """
    return [
        {"caption": "Extension de garantie 1 an",
         "producer": {"parts": 0.0, "labour": 0.0, "travel": 0.0},
         "commercial": {"parts": 12.0, "labour": 12.0, "travel": 12.0},
         "parts_in_producer": False, "labour_in_producer": False,
         "travel_in_producer": False,
         "standard_exchange": True, "standard_exchange_duration": 12.0},
        {"caption": "Extension de garantie 2 ans",
         "producer": {"parts": 0.0, "labour": 0.0, "travel": 0.0},
         "commercial": {"parts": 24.0, "labour": 24.0, "travel": 24.0},
         "parts_in_producer": False, "labour_in_producer": False,
         "travel_in_producer": False,
         "standard_exchange": True, "standard_exchange_duration": 24.0},
    ]


def default_settings():
    siren = "812345678"
    siret = make_siret(siren)
    return {
        "company": {
            "name": "Atelier Horizon",
            "legal_form": "SARL",
            "siret": siret,
            "siren": siren,
            "vat_number": vat_from_siren(siren),
            "naf": "3102Z",
            "country": "FR",
            "address1": "24 rue des Ateliers",
            "address2": "Bâtiment B",
            "zip": "69007",
            "city": "Lyon",
            "phone": "04 72 18 44 20",
            "email": "contact@atelier-horizon.fr",
            "website": "www.atelier-horizon.fr",
            "capital": "25 000 €",
            "manager": "Camille Morel",
            "nova": "",
            "nda": "",
            "rcs": f"RCS Lyon {siren}",
            "ape": "3102Z",
            "vat_exempt": False,
            # Zones de texte libre imprimées sur les pièces : elles servent
            # aux informations qui ne tiennent pas dans les champs légaux
            # (assurance décennale d'un artisan, mentions particulières…).
            "doc_header_text": "",
            "doc_footer_text": "",
            "logo_path": "",
            "iban": "FR7630006000011234567890189",
            "bic": "AGRIFRPP",
            "bank": "Crédit Agricole - Lyon Gerland",
        },
        # Décimales publiées, réglables dans Paramètres > Format des nombres.
        "display": default_display_settings(),
        "sales": {
            "validation_mode": "temp",
            "allow_postdated_tmp": True,
            "default_due_days": 30,
            "quote_validity_days": QUOTE_VALIDITY_DEFAULT_DAYS,
            "quote_payment_term": DEFAULT_PAYMENT_TERM,
            "post_date_max_days": POST_DATE_MAX_DAYS_DEFAULT,
            # UpdateDeliveryDateOnDirectInvoiceValidating : faux par défaut.
            "update_delivery_date_on_direct_invoice_validating":
                UPDATE_DELIVERY_DATE_ON_DIRECT_INVOICE_DEFAULT,
            # CheckItemStock et StockControlType viennent de
            # SaleDocumentOptionComplexEntityMember / ItemOptionsComplexEntityMember.
            "check_item_stock": CHECK_ITEM_STOCK_DEFAULT,
            "stock_control_type": STOCK_CONTROL_DEFAULT,
            "round_net_price_vat_excluded": ROUND_NET_PRICE_VAT_EXCLUDED_DEFAULT,
            # UseBestPriceListForCustomer : faux par défaut dans
            # PriceListOptionsComplexEntityMember, le tarif le plus récemment
            # commencé l'emporte alors sur le moins cher.
            "use_best_price_list": False,
            "open_transfered_document": OPEN_TRANSFERED_DOCUMENT_DEFAULT,
            "close_transfered_document": CLOSE_TRANSFERED_DOCUMENT_DEFAULT,
            "partial_process_copy_not_delivered_lines":
                PARTIAL_PROCESS_COPY_NOT_DELIVERED_LINES_DEFAULT,
            # Options du module lues dans InvoicingModuleOptions :
            # IsAnalyticAccountingEnabled (0x060006BF) et
            # IsAnalyticOnDocumentLineEnabled (0x060006C9). Le dossier local
            # active les deux, car son jeu de démonstration est déjà ventilé.
            "analytic_accounting": True,
            "analytic_on_document_line": True,
            "deposit_percent": 30.0,
            "deposit_base": "TTC",
            "deposit_vat_rate": 20.0,
            "deposit_due_days": 0,
            "shipping_vat_rate": 20.0,
            # DefaultExpression null dans CategoryOperationEntityMember
            # (IL_003F-0048) : aucune catégorie n'est présélectionnée. Le champ
            # reste facultatif à la saisie et bloquant au contrôle RFE.
            "operation_category": OPERATION_CATEGORY_DEFAULT,
        },
        "vat": {
            "payment_mode": "Débits",
            "reverse_charge": True,
            "ecotax_on_export": False,
            "include_ecotax_in_total": True,
            "rates": list(VAT_RATES),
        },
        "legal_mentions": [
            "Pénalités de retard : 3 fois le taux d'intérêt légal.",
            "Indemnité forfaitaire pour frais de recouvrement : 40 €.",
            "Escompte pour paiement anticipé : néant.",
        ],
        "cgv": default_cgv_settings(),
        "documents": {
            "sales_template": "classique",
            "purchase_template": "classique",
            "show_logo": True,
            "show_bank_details": True,
        },
        # Dossier Education : les controles de conformite restent affiches mais
        # ne bloquent plus la validation, et les documents portent un filigrane.
        "education": {
            "enabled": False,
            "label": "Éducation",
            "trainer_name": "",
            "trainer_email": "",
        },
        "exemption_reasons": [
            "Exonération de TVA - article 262 du CGI (exportation)",
            "Autoliquidation par le preneur - article 283-2 du CGI",
            "TVA non applicable - article 293 B du CGI",
        ],
        "numbering": {
            "FA": 0, "DE": 0, "DEX": 0, "CM": 0, "AVE": 0, "BL": 0, "SIT": 0,
            "BR": 0, "AV": 0, "FD": 0, "AD": 0,
            "FF": 0, "CF": 0, "BRF": 0, "AF": 0, "DEM": 0, "FFD": 0, "FAD": 0,
            "EVE": 0,
        },
        # Un format par type de pièce : année, séparateurs et longueur du
        # compteur. Le format vide reprend le préfixe et 8 chiffres.
        "numbering_formats": dict(DEFAULT_NUMBERING_FORMATS),
        "marketplace": {
            "yousign": False,
            "payplug": False,
            "urssaf": False,
            "pa_address": "",
            "pa_enabled": False,
        },
        # Facturation électronique : le dossier choisit sa plateforme PDP. Le
        # connecteur générique transmet le XML Factur-X et ses métadonnées à
        # l'URL API fournie par la plateforme (aucune adresse n'est imposée).
        "e_invoicing": {
            "enabled": False,
            "provider": "shine",
            "provider_label": "PA Shine",
            "endpoint": "",
            "token": "",
            "company_id": "",
            "environment": "Test",
            "profile": "BASIC",
            "auto_send": False,
            "verified_at": "",
            "last_status": "",
            "last_reference": "",
        },
        "email": {
            "smtp": "smtp.atelier-horizon.fr",
            "port": 587,
            "sender": "facturation@atelier-horizon.fr",
            "user": "",
            "password": "",
            "oauth2": True,
        },
        "users": ["Administrateur", "Camille Morel"],
        # Coordonnées reprises par défaut dans les documents qualité
        # (rapport d'étonnement et note d'opportunité).
        "quality": {
            "author": "", "author_role": "", "recipient": "", "recipient_role": "",
            "place": "",
        },
        # Réglages des articles : héritage des familles. Le défaut vrai vient
        # d'ItemOptionsComplexEntityMember.CreateMembers (0x060063D2) :
        # CopyEmptyValuesFromFamily a pour expression par défaut true.
        "items": {
            "copy_empty_values_from_family": True,
        },
        # Types de garantie des équipements clients, hérités de
        # GuaranteeTypeEntity (0x02001424) : durée producteur et durée
        # commerciale par couverture, inclusion producteur et échange standard.
        "guarantee_types": default_guarantee_types(),
        # Toutes les valeurs proposées dans les fiches. Modifiables dans
        # « Paramètres > Options & listes » ; un dossier existant reçoit les
        # listes manquantes à l'ouverture.
        "choice_lists": default_choice_lists(),
        "exercise_start": f"{today().year}-01-01",
        "exercise_end": f"{today().year}-12-31",
    }


# ---------------------------------------------------------------------------
# Dossier : chargement, sauvegarde, mutations
# ---------------------------------------------------------------------------
class Dossier:
    def __init__(self, path=None, demo=False, autosave=True):
        self.path = path or data_path()
        self.demo = demo
        self.autosave = autosave
        self._seeding = False
        if not demo and os.path.isfile(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as fh:
                    self.data = json.load(fh)
                self._upgrade()
                apply_display_settings(self.data["settings"])
                self.refresh_virtual_stock()
                self._apply_net_breakdown_migration()
                return
            except (OSError, ValueError):
                pass
        self.data = self._seed()
        apply_display_settings(self.data.get("settings"))
        self.refresh_virtual_stock()
        self._apply_net_breakdown_migration()
        if not demo:
            self.save()

    @classmethod
    def create_blank(cls, path, company=None, exercise_year=None, persist=True):
        """Cree un dossier vierge, pret a recevoir la vraie societe."""
        obj = cls.__new__(cls)
        obj.path = path
        obj.demo = False
        obj.autosave = True
        obj._seeding = False
        obj.data = obj._empty()
        apply_display_settings(obj.data["settings"])
        company = dict(company or {})
        has_company = bool(company)
        name = _text(company.pop("name", "")) or "Nouveau dossier"
        values = obj.data["settings"]["company"]
        if has_company:
            # Un dossier neuf ne doit pas heriter de l'adresse ni du SIRET de
            # la societe de demonstration : ces mentions sont juridiques.
            for key in ("siren", "siret", "vat_number", "rcs", "address1", "address2",
                        "zip", "city", "phone", "email", "website", "naf", "ape",
                        "capital", "manager", "iban", "bic", "bank"):
                values[key] = ""
        values["name"] = name
        for key, value in company.items():
            if value is not None:
                values[key] = value
        year = int(exercise_year or today().year)
        obj.data["settings"]["exercise_start"] = f"{year}-01-01"
        obj.data["settings"]["exercise_end"] = f"{year}-12-31"
        obj.data["settings"]["numbering"] = {key: 0 for key in
                                             ("FA", "DE", "DEX", "CM", "AVE", "BL", "SIT",
                                              "BR", "AV", "FD", "AD", "FF", "CF", "BRF",
                                              "AF", "DEM", "FFD", "FAD")}
        obj.refresh_virtual_stock()
        if persist:
            obj.save()
            register_dossier(path, company=name, action="create")
        return obj

    # -- structure ---------------------------------------------------------
    def _empty(self):
        return {
            "version": DATA_VERSION,
            "created": dt.datetime.now().isoformat(timespec="seconds"),
            "settings": default_settings(),
            "partners": [],
            "items": [],
            "colleagues": [],
            "item_families": default_item_families(),
            "partner_families": default_partner_families(),
            "documents": [],
            "commitments": [],
            "settlements": [],
            "remittances": [],
            "stock_movements": [],
            "inventories": [],
            "ranges": [],
            "analytical_axes": [],
            "analytical_sections": [],
            "quality_docs": [],
            "planning_slots": [],
            # Fiches d'équipement du client (n° de série, site, contrat) et
            # historique des interventions, relié aux créneaux planifiés.
            "equipments": [],
            # Reprise comptable : balance d'ouverture et échéances de l'année
            # précédente, lettrables sans recréer les factures.
            "opening_balance": [],
            "opening_commitments": [],
            "opening_lettering": [],
            "wordcraft_docs": [],
            "wordcraft_meta": {"version": 1},
            "gridcraft_docs": [],
            "gridcraft_meta": {"version": 1},
            "deckcraft_decks": [],
            "deckcraft_meta": {"version": 1},
            # Suite Plus : identité commune du dossier et liens vers les
            # dossiers des autres logiciels (Projet Plus, Risk Plus, etc.).
            "suite": {"code": "", "linked": [], "custom_softwares": []},
            "events": [],
            "counters": {},
        }

    def _migrate_units(self):
        """Remplace l'ancien code « C62 » par « U — Unité ».

        Le code C62 (pièce, norme UNECE) ne parlait pas au propriétaire du
        dossier : l'unité s'appelle désormais simplement U — Unité. La reprise
        touche la liste des unités, les fiches article et les lignes déjà
        saisies, sans perdre les autres unités personnalisées.
        """
        settings = self.data.setdefault("settings", {})
        units = settings.setdefault("choice_lists", {}).get("units")
        if isinstance(units, list):
            migrated = []
            has_u = any(str(u.get("code", "")).upper() == "U"
                        for u in units if isinstance(u, dict))
            for unit in units:
                if not isinstance(unit, dict):
                    continue
                code = str(unit.get("code", "")).upper()
                if code in LEGACY_UNIT_CODES:
                    new_code = LEGACY_UNIT_CODES[code]
                    unit = dict(unit, code=new_code)
                    if new_code == "U":
                        unit["label"] = "Unité"
                    if has_u and new_code == "U":
                        continue
                    has_u = has_u or new_code == "U"
                migrated.append(unit)
            settings["choice_lists"]["units"] = migrated

        def convert(record):
            changed = False
            for key in ("unit", "unece"):
                code = str(record.get(key, "") or "").upper()
                if code in LEGACY_UNIT_CODES:
                    record[key] = LEGACY_UNIT_CODES[code]
                    changed = True
            return changed

        for item in self.data.get("items", []):
            convert(item)
        for doc in self.data.get("documents", []):
            for line in doc.get("lines", []):
                convert(line)

    def _apply_net_breakdown_migration(self):
        """Recalcule une fois les pièces d'un dossier antérieur.

        La règle de l'escompte a été corrigée (il est déduit du net à payer,
        comme dans RecalculDueAmount 0x0601209A). Les totaux enregistrés par
        une version antérieure seraient sinon faux dans les listes et au
        tableau de bord, alors que la fiche les recalcule déjà. La migration
        est marquée pour ne pas s'exécuter à chaque ouverture. Les pièces
        scellées sont recalculées aussi : leur ancien total avait été produit
        par la règle erronée, et le détail affiché doit rester cohérent avec
        le net à payer.
        """
        if int(self.data.get("net_breakdown_version") or 0) >= 1:
            return
        for doc in self.data.get("documents", []):
            try:
                self.recalc(doc)
            except Exception:
                continue
        self.data["net_breakdown_version"] = 1

    def _upgrade(self):
        self.data.setdefault("settings", default_settings())
        # Tarifs datés et ciblés : les dossiers antérieurs n'en ont pas, et
        # une définition incomplète est complétée sans perdre son identifiant.
        self.data["tariffs"] = [normalise_tariff(t)
                                for t in (self.data.get("tariffs") or [])
                                if isinstance(t, dict)]
        self._migrate_units()
        self.data["settings"].setdefault("cgv", default_cgv_settings())
        # Comptes et comptes auxiliaires déjà saisis : mêmes règles qu'à
        # l'enregistrement (A-Z, 0-9, 15 caractères), sans toucher aux codes.
        for partner in self.data.get("partners", []):
            for account_key in ("account", "subsidiary"):
                if str(partner.get(account_key) or "").strip():
                    partner[account_key] = _account_text(partner.get(account_key))[
                        :THIRD_ACCOUNT_MAX_LENGTH]
            # Liaison optionnelle article ↔ client : les dossiers antérieurs
            # n'en ont pas. On initialise sans jamais restreindre le catalogue.
            linked = partner.get("linked_items")
            partner["linked_items"] = normalise_linked_items(
                linked if isinstance(linked, list) else [])
        for item in self.data.get("items", []):
            for account_key in ("account_sale", "account_purchase",
                                "account_service", "account_purchase_service"):
                if str(item.get(account_key) or "").strip():
                    item[account_key] = _account_text(item.get(account_key))[:15]
        for key in ("partners", "items", "documents", "commitments", "settlements",
                    "remittances", "stock_movements", "inventories", "ranges",
                    "analytical_axes", "analytical_sections", "quality_docs",
                    "planning_slots", "wordcraft_docs", "gridcraft_docs", "events",
                    "deckcraft_decks", "equipments", "opening_balance",
                    "opening_commitments", "opening_lettering",
                    "counters", "colleagues"):
            self.data.setdefault(key, [] if key != "counters" else {})
        settings = self.data.setdefault("settings", default_settings())
        settings.setdefault("numbering", {})
        settings["numbering"].setdefault("EVE", 0)
        formats = settings.setdefault("numbering_formats", {})
        for series, default_format in DEFAULT_NUMBERING_FORMATS.items():
            if not str(formats.get(series) or "").strip():
                formats[series] = default_format
        for slot in self.data.get("planning_slots", []):
            slot.setdefault("number", "")
            slot.setdefault("event_type", "Formation")
            slot.setdefault("status", "Réservé")
            slot.setdefault("mode", "Présentiel")
            slot.setdefault("location", "")
            slot.setdefault("notes", "")
            slot.setdefault("quantity", 0.0)
            slot.setdefault("unit_price", 0.0)
            # Plusieurs intervenants et plusieurs articles par rendez-vous.
            # Les champs historiques restent le premier de chaque liste pour
            # que les dossiers antérieurs et les agendas externes continuent
            # de fonctionner sans migration destructive.
            if not isinstance(slot.get("colleagues"), list):
                slot["colleagues"] = ([str(slot.get("colleague"))]
                                      if str(slot.get("colleague") or "").strip() else [])
            if not isinstance(slot.get("items"), list):
                slot["items"] = []
            slot.setdefault("equipment_id", "")
            slot.setdefault("travel_billable", False)
            slot.setdefault("travel_amount", 0.0)
            slot.setdefault("travel_blocked", True)
            slot.setdefault("travel_note", "")
            slot.setdefault("vat_rate", 20.0)
            slot.setdefault("to_invoice", True)
            slot.setdefault("invoice_id", "")
            slot.setdefault("invoice_number", "")
            slot.setdefault("conflict", False)
            slot.setdefault("conflict_note", "")
            slot.setdefault("history", [])
        for equipment in self.data.setdefault("equipments", []):
            equipment.setdefault("active", True)
            equipment.setdefault("history", [])
            equipment.setdefault("contract_end", "")
            equipment.setdefault("serial", "")
            equipment.setdefault("site", "")
            # Garanties séparées pièces / main d'œuvre / déplacement, comme
            # CustomerProductEntity (champs 0x040063E1 à 0x040063E7). Un
            # dossier antérieur n'avait qu'une date « garantie jusqu'au » :
            # elle devient la fin des garanties pièces et main d'œuvre, sans
            # toucher aux nouvelles fiches déjà renseignées.
            equipment.setdefault("guarantee_type", "")
            equipment.setdefault("extension_guarantee_type", "")
            for coverage, _label in GUARANTEE_COVERAGES:
                equipment.setdefault(f"{coverage}_start", "")
                equipment.setdefault(f"{coverage}_end", "")
            legacy_end = str(equipment.get("warranty_end") or "").strip()
            if legacy_end:
                if not equipment.get("parts_end"):
                    equipment["parts_end"] = legacy_end
                if not equipment.get("labour_end"):
                    equipment["labour_end"] = legacy_end
        for row in self.data.setdefault("opening_commitments", []):
            row.setdefault("lettered", False)
            row.setdefault("letter_ref", "")
            row.setdefault("remaining", row.get("amount", 0))
        for item in self.data.get("items", []):
            item.setdefault("stock_account", "")
            item.setdefault("stock_variation_account", "")
        self.data.setdefault("wordcraft_meta", {"version": 1})
        self.data.setdefault("gridcraft_meta", {"version": 1})
        self.data.setdefault("deckcraft_meta", {"version": 1})
        # Suite Plus : un dossier antérieur n'a pas encore de code commun ni
        # de liens. On initialise sans inventer de code : il sera créé à la
        # première ouverture de l'écran ou au premier lien.
        suite = self.data.setdefault("suite", {})
        if not isinstance(suite, dict):
            suite = self.data["suite"] = {}
        suite.setdefault("code", "")
        if not isinstance(suite.get("linked"), list):
            suite["linked"] = []
        if not isinstance(suite.get("custom_softwares"), list):
            suite["custom_softwares"] = []
        # Référentiel des familles d'articles : les dossiers antérieurs n'en
        # avaient pas. On crée les familles standard puis on reprend chaque nom
        # déjà présent sur un article, sans jamais changer son classement.
        if "item_families" not in self.data:
            self.data["item_families"] = default_item_families()
        self.ensure_item_families()
        self.ensure_item_usage()
        # Familles de tiers : les dossiers antérieurs n'en avaient pas. On
        # reprend les libellés déjà portés par des fiches, sans changer les
        # conditions qui y sont saisies.
        self.data.setdefault("partner_families", default_partner_families())
        self.ensure_partner_families()
        # Référentiel des intervenants : les dossiers antérieurs ne portaient
        # que des noms en texte libre sur les tiers, les pièces et l'agenda.
        # On les reprend sans perdre aucun nom.
        self.ensure_colleagues()
        # Pièces jointes des tiers : chaque fiche garde ses fichiers dans un
        # dossier voisin du dossier comptable, jamais dans la base. Un dossier
        # antérieur n'en a pas : on initialise une liste vide sans toucher aux
        # autres champs de la fiche.
        for partner in self.data.get("partners", []):
            attachments = partner.get("attachments")
            partner["attachments"] = attachments if isinstance(attachments, list) else []
        base = default_settings()
        for section, values in base.items():
            if isinstance(values, dict):
                current = self.data["settings"].setdefault(section, {})
                for k, v in values.items():
                    current.setdefault(k, v)
        # Options & listes : un dossier antérieur n'en avait pas, et une
        # nouvelle version peut ajouter une liste. On complète sans jamais
        # écraser les personnalisations déjà saisies.
        current_lists = self.data["settings"].setdefault("choice_lists", {})
        for name, spec in CHOICE_LIST_SPECS.items():
            values = current_lists.get(name)
            if not isinstance(values, list) or not values:
                current_lists[name] = [dict(v) if isinstance(v, dict) else v
                                       for v in spec["defaults"]]
        # Bloc des décimales : normalise les dossiers antérieurs et bornes.
        self.data["settings"]["display"] = display_settings(self.data["settings"])
        # Ancien jeu de taux par défaut : on le remplace par la liste France
        # livrée avec l'original, sans toucher à une liste personnalisée.
        vat = self.data["settings"].setdefault("vat", {})
        if vat.get("rates") in ([20.0, 10.0, 5.5, 2.1, 0.0], [20, 10, 5.5, 2.1, 0]):
            vat["rates"] = list(VAT_RATES)
        # Identité légale : le RCS n'est jamais fabriqué. Une micro-entreprise,
        # une entreprise individuelle ou une profession libérale (BNC) n'est pas
        # immatriculée au registre du commerce : un ancien dossier importé peut
        # porter un « RCS ville + SIREN » déduit de l'adresse, qui est retiré ici.
        company = self.data["settings"].setdefault("company", {})
        company.setdefault("nda", "")
        company.setdefault("doc_header_text", "")
        company.setdefault("doc_footer_text", "")
        if legal_form_without_rcs(company.get("legal_form")):
            company["rcs"] = ""
        if not _text(company.get("ape")):
            company["ape"] = _text(company.get("naf"))
        company.setdefault("vat_exempt", False)
        # Reprise de l'ancienne option « PA Shine » vers la configuration PDP.
        marketplace = self.data["settings"].setdefault("marketplace", {})
        e_invoicing = self.data["settings"].setdefault("e_invoicing", {})
        if marketplace.get("pa_enabled") and not e_invoicing.get("enabled"):
            e_invoicing["enabled"] = True
        if marketplace.get("pa_address") and not e_invoicing.get("endpoint"):
            e_invoicing["endpoint"] = marketplace.get("pa_address", "")
        # Ouvrages / assemblages : les dossiers antérieurs n'ont pas les champs
        # de main d'œuvre. On les complète sans toucher aux prix existants.
        for item in self.data.get("items", []):
            item.setdefault("components", [])
            item.setdefault("labor_mode", "Taux horaire")
            item.setdefault("labor_hours", 0.0)
            item.setdefault("labor_rate", 0.0)
            item.setdefault("labor_forfait", 0.0)
            if item_is_assembly(item):
                item.setdefault("labor_amount", item_labor_amount(item))
                item.setdefault("materials_cost", item_materials_cost(item))
                item.setdefault("overhead_amount", item_overhead_amount(item))
                item.setdefault("assembly_cost", item_assembly_cost(item))
        # Renommage de l'application et nouvelles pièces : on migre les dossiers
        # existants sans perdre les devis ni les acomptes déjà saisis.
        sales_options = self.data["settings"]["sales"]
        sales_options.setdefault("post_date_max_days", POST_DATE_MAX_DAYS_DEFAULT)
        sales_options.setdefault("update_delivery_date_on_direct_invoice_validating",
                                 UPDATE_DELIVERY_DATE_ON_DIRECT_INVOICE_DEFAULT)
        sales_options.setdefault("quote_payment_term", DEFAULT_PAYMENT_TERM)
        default_days = clamp_quote_validity_days(
            sales_options.get("quote_validity_days", QUOTE_VALIDITY_DEFAULT_DAYS))
        for doc in self.data.get("documents", []):
            doc.setdefault("validity_date", "")
            doc.setdefault("delivery_date", "")
            doc.setdefault("pending_date_shift_days", 0)
            doc.setdefault("validity_days", 0)
            doc.setdefault("payment_term", "")
            doc.setdefault("remittance_mode", "")
            doc.setdefault("template", "")
            doc.setdefault("origin_chain", [])
            doc.setdefault("analytical_section_id", "")
            doc.setdefault("transfer_sealed", False)
            doc.setdefault("transformed_to_id", "")
            doc.setdefault("transformed_to_type", 0)
            doc.setdefault("transformed_to_number", "")
            doc.setdefault("transformed_at", "")
            doc.setdefault("transformed_by", "")
            doc.setdefault("transformed_to_ids", [])
            for line in doc.get("lines", []):
                line.setdefault("analytical_section_id", "")
                line.setdefault("purchase_nature", "")
                line.setdefault("purchase_account", "")
                # Éco-contribution : les pièces déjà enregistrées gardent leur
                # montant d'en-tête (import EBP, dossiers antérieurs). Seules
                # les pièces créées après cette version le recalculent des
                # lignes, ce qui évite tout double comptage à la relecture.
                line.setdefault("ecotax_unit", 0.0)
                line.setdefault("ecotax_ht", 0.0)
            doc.setdefault("ecotax_from_lines", False)
            doc.setdefault("deposit_config", default_deposit_config())
            if not isinstance(doc.get("deposit_config"), dict):
                doc["deposit_config"] = default_deposit_config()
            # La condition de règlement est désormais portée par chaque pièce.
            # Les dossiers antérieurs n'en avaient pas : on la déduit du tiers,
            # jamais d'une date inventée.
            partner = self.partner(doc.get("partner_id"))
            fields = self.commercial_payment_fields(doc, partner)
            doc.update(fields)
            if is_quote(doc.get("type")):
                if not doc.get("validity_date"):
                    doc["validity_date"] = doc.get("due_date") or ""
                if not doc.get("validity_date"):
                    start = parse_date(doc.get("date"), today())
                    doc["validity_days"] = clamp_quote_validity_days(default_days)
                    doc["validity_date"] = (start + dt.timedelta(days=max(0, default_days))).isoformat()
                if not doc.get("validity_days"):
                    start = parse_date(doc.get("date"), today())
                    end = parse_date(doc.get("validity_date"), start)
                    doc["validity_days"] = clamp_quote_validity_days((end - start).days)
                # Un devis porte la condition sans date de règlement.
                doc["due_date"] = ""
            elif not doc.get("due_date"):
                doc["due_date"] = document_calculated_due_date(doc, partner).isoformat()
        # Reprise des dossiers antérieurs et des dossiers importés d'EBP :
        # les liens d'origine sont reconstitués par identifiant, puis par
        # type + numéro lorsque l'import n'a pas conservé l'identifiant local.
        # Une commande n'est scellée que si elle est réellement terminée
        # (entièrement livrée ou facturée) : une livraison partielle reste
        # ouverte pour son reliquat.
        self.repair_document_links()
        # Reprise du double mouvement historique : un bon de réception puis sa
        # facture d'achat ajoutaient chacun la quantité. Corrigé une seule fois.
        repaired = self.repair_stock_double_movements()
        if repaired:
            self.save()
        # Règlements : les dossiers antérieurs n'avaient ni mode de remise ni
        # échéance d'effet. On complète sans toucher aux montants déjà lettrés.
        for commitment in self.data.get("commitments", []):
            commitment.setdefault("remittance_mode", "")
            commitment.setdefault("kind", "customer")
        for settlement in self.data.get("settlements", []):
            settlement.setdefault("remittance_mode", "Aucun")
            settlement.setdefault("due_date", settlement.get("date", ""))
            settlement.setdefault("kind", "customer")

    def save(self):
        # Une forme juridique sans registre du commerce ne conserve jamais un
        # RCS : il pourrait avoir été déduit de la ville par un ancien import.
        company = self.settings.get("company") or {}
        if legal_form_without_rcs(company.get("legal_form")):
            company["rcs"] = ""
        # Le stock virtuel est dérivé : on le remet à jour avant chaque
        # enregistrement, y compris pour un dossier de démonstration ou un
        # test sans autosave, afin que le contrôle de stock voie la même
        # valeur que celle qui sera écrite.
        if not self._seeding:
            try:
                self.refresh_virtual_stock()
            except (AttributeError, KeyError, TypeError):
                pass
        if self.demo or self._seeding or not self.autosave:
            return
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(self.data, fh, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)
        except OSError:
            pass

    def log(self, action, detail="", ref=""):
        self.data["events"].insert(0, {
            "date": dt.datetime.now().isoformat(timespec="seconds"),
            "user": "Administrateur", "action": action, "detail": detail, "ref": ref,
        })
        self.data["events"] = self.data["events"][:500]

    # -- raccourcis --------------------------------------------------------
    @property
    def settings(self):
        return self.data["settings"]

    @property
    def company(self):
        return self.settings["company"]

    @property
    def partners(self):
        return self.data["partners"]

    @property
    def items(self):
        return self.data["items"]

    @property
    def item_families(self):
        return self.data.setdefault("item_families", [])

    @property
    def colleagues(self):
        """Référentiel des intervenants (formateurs, commerciaux, techniciens)."""
        return self.data.setdefault("colleagues", [])

    @property
    def partner_families(self):
        return self.data.setdefault("partner_families", [])

    @property
    def documents(self):
        return self.data["documents"]

    @property
    def inventories(self):
        return self.data.setdefault("inventories", [])

    @property
    def ranges(self):
        return self.data.setdefault("ranges", [])

    @property
    def analytical_axes(self):
        return self.data.setdefault("analytical_axes", [])

    @property
    def analytical_sections(self):
        return self.data.setdefault("analytical_sections", [])

    def analytical_axis(self, axis_id):
        return next((a for a in self.analytical_axes if a.get("id") == axis_id), None)

    def analytical_section(self, section_id):
        return next((s for s in self.analytical_sections if s.get("id") == section_id), None)

    def analytical_section_by_code(self, code):
        code = _text(code).upper()
        return next((s for s in self.analytical_sections
                     if _text(s.get("code")).upper() == code), None)

    def analytical_axis_for(self, section):
        return self.analytical_axis((section or {}).get("axis_id")) or {}

    def analytical_label(self, section_id):
        section = self.analytical_section(section_id)
        if not section:
            return "Non ventilé"
        return f"{section.get('code', '')} — {section.get('label', '')}".strip(" —")

    def document_analytical_section(self, doc, line=None):
        """Section effective d'une ligne : ligne, sinon section du document."""
        sid = (line or {}).get("analytical_section_id") or (doc or {}).get("analytical_section_id")
        return self.analytical_section(sid) if sid else None

    def save_analytical_axis(self, values, axis_id=None):
        code = _text(values.get("code")).upper().replace(" ", "-")
        label = _text(values.get("label"))
        if not code:
            return False, "Le code de l'axe est obligatoire.", axis_id
        if not label:
            return False, "Le libellé de l'axe est obligatoire.", axis_id
        existing = self.analytical_axis(axis_id)
        if any(_text(a.get("code")).upper() == code and a is not existing
               for a in self.analytical_axes):
            return False, "Ce code d'axe existe déjà.", axis_id
        if existing is None:
            existing = {"id": uid("AXE"), "code": code, "label": label,
                        "kind": _text(values.get("kind")) or "Activité",
                        "active": True, "created": dt.datetime.now().isoformat(timespec="seconds")}
            self.analytical_axes.append(existing)
        existing.update({
            "code": code, "label": label,
            "kind": _text(values.get("kind")) or existing.get("kind", "Activité"),
            "active": bool(values.get("active", True)),
        })
        self.log("Axe analytique", f"{code} — {label}", existing["id"])
        self.save()
        return True, "Axe analytique enregistré.", existing["id"]

    def delete_analytical_axis(self, axis_id, force=False):
        axis = self.analytical_axis(axis_id)
        if not axis:
            return False, "Axe introuvable."
        used = [s for s in self.analytical_sections if s.get("axis_id") == axis_id]
        if used and not force:
            return False, (f"Cet axe contient {len(used)} section(s). "
                           "Supprimez-les ou confirmez la suppression avec leurs sections.")
        for section in used:
            self.delete_analytical_section(section["id"])
        self.analytical_axes.remove(axis)
        self.log("Axe analytique supprimé", axis.get("code", ""), axis_id)
        self.save()
        return True, "Axe analytique supprimé."

    def save_analytical_section(self, values, section_id=None):
        code = _text(values.get("code")).upper().replace(" ", "-")
        label = _text(values.get("label"))
        axis_id = _text(values.get("axis_id"))
        if not code:
            return False, "Le code de la section est obligatoire.", section_id
        if not label:
            return False, "Le libellé de la section est obligatoire.", section_id
        axis = self.analytical_axis(axis_id)
        if not axis:
            return False, "Choisissez d'abord un axe analytique.", section_id
        existing = self.analytical_section(section_id)
        if any(_text(s.get("code")).upper() == code and s is not existing
               for s in self.analytical_sections):
            return False, "Ce code de section existe déjà.", section_id
        parent_id = _text(values.get("parent_id"))
        if parent_id == section_id and section_id:
            return False, "Une section ne peut pas être son propre parent.", section_id
        parent = self.analytical_section(parent_id) if parent_id else None
        if parent_id and (not parent or parent.get("axis_id") != axis_id):
            return False, "La section parente doit appartenir au même axe.", section_id
        cursor = parent
        while cursor and section_id:
            if cursor.get("id") == section_id:
                return False, "Une section ne peut pas être rattachée à sa propre descendance.", section_id
            cursor = self.analytical_section(cursor.get("parent_id"))
        if existing is None:
            existing = {"id": uid("SEC"), "created": dt.datetime.now().isoformat(timespec="seconds")}
            self.analytical_sections.append(existing)
        existing.update({
            "code": code, "label": label, "axis_id": axis_id,
            "parent_id": parent_id, "active": bool(values.get("active", True)),
            "notes": _text(values.get("notes")),
        })
        self.log("Section analytique", f"{code} — {label}", existing["id"])
        self.save()
        return True, "Section analytique enregistrée.", existing["id"]

    def delete_analytical_section(self, section_id):
        section = self.analytical_section(section_id)
        if not section:
            return False, "Section introuvable."
        for other in self.analytical_sections:
            if other.get("parent_id") == section_id:
                other["parent_id"] = ""
        for doc in self.documents:
            if doc.get("analytical_section_id") == section_id:
                doc["analytical_section_id"] = ""
            for line in doc.get("lines", []):
                if line.get("analytical_section_id") == section_id:
                    line["analytical_section_id"] = ""
        # Une famille ou un article ne doit jamais pointer une section
        # supprimée : la ventilation par défaut retombe sur « non ventilé ».
        for family in self.item_families:
            if family.get("analytical_section_id") == section_id:
                family["analytical_section_id"] = ""
        for item in self.items:
            if item.get("analytical_section_id") == section_id:
                item["analytical_section_id"] = ""
                item["analytic_grid_id"] = ""
        self.analytical_sections.remove(section)
        self.log("Section analytique supprimée", section.get("code", ""), section_id)
        self.save()
        return True, "Section analytique supprimée."

    def assign_analytical_section(self, doc_id, section_id, all_lines=True):
        doc = self.doc(doc_id)
        if not doc:
            return False, "Document introuvable."
        if section_id and not self.analytical_section(section_id):
            return False, "Section analytique introuvable."
        doc["analytical_section_id"] = section_id or ""
        if all_lines:
            for line in doc.get("lines", []):
                line["analytical_section_id"] = section_id or ""
                line["analytical_allocations"] = (
                    [{"section_id": section_id,
                      "amount": round_amount(line.get("amount_ht")), "auto": True}]
                    if section_id else [])
        self.save()
        return True, "Section analytique affectée."

    # -- ventilation analytique des lignes --------------------------------
    def line_analytical_allocations(self, doc, line):
        """Ventilation effective d'une ligne.

        EBP porte la ventilation dans TradeDocumentLineAnalyticAffectation
        (DocumentLineId + Amount, plus la ligne de plan analytique de la table
        de base) et non dans un champ de la ligne. Gestion Plus conserve donc
        une liste de lignes d'affectation ; à défaut, la section unique de la
        ligne (ou du document) vaut pour la totalité du montant HT.
        """
        rows = []
        for row in line.get("analytical_allocations") or []:
            section_id = str(row.get("section_id") or "")
            if not section_id or not self.analytical_section(section_id):
                continue
            rows.append({"section_id": section_id,
                         "amount": round_amount(row.get("amount", 0)),
                         "auto": bool(row.get("auto"))})
        if rows:
            return rows
        section_id = (str(line.get("analytical_section_id") or "")
                      or str((doc or {}).get("analytical_section_id") or ""))
        if section_id and self.analytical_section(section_id):
            return [{"section_id": section_id,
                     "amount": round_amount(line.get("amount_ht")), "auto": True}]
        return []

    def sync_line_analytical_allocations(self, line):
        """Une affectation automatique suit le montant HT de la ligne.

        Le montant saisi à la main (auto = faux) reste tel quel : c'est le
        Amount de la table d'affectation, qui peut ne pas couvrir toute la
        ligne. La part non ventilée est rattachée à la section du document.
        """
        rows = [dict(row) for row in (line.get("analytical_allocations") or [])]
        section_id = str(line.get("analytical_section_id") or "")
        if section_id:
            if not rows:
                rows = [{"section_id": section_id,
                         "amount": round_amount(line.get("amount_ht")), "auto": True}]
            elif len(rows) == 1 and rows[0].get("auto"):
                rows[0]["section_id"] = section_id
                rows[0]["amount"] = round_amount(line.get("amount_ht"))
        elif len(rows) == 1 and rows[0].get("auto"):
            rows = []
        line["analytical_allocations"] = rows
        return rows

    def set_line_analytical_allocations(self, doc_id, line_id, allocations):
        """Remplace la ventilation d'une ligne (montants HT, hors remise de pied)."""
        doc = self.doc(doc_id)
        if not doc or doc.get("sealed") or doc.get("transfer_sealed"):
            return False, "Document introuvable ou scellé."
        line = next((l for l in doc.get("lines", []) if l.get("id") == line_id), None)
        if not line:
            return False, "Ligne introuvable."
        rows = []
        for row in allocations or []:
            section_id = str(row.get("section_id") or "")
            if not section_id or not self.analytical_section(section_id):
                return False, "Section analytique introuvable."
            amount = round_amount(row.get("amount", 0))
            if amount < 0:
                return False, "Un montant ventilé ne peut pas être négatif."
            rows.append({"section_id": section_id, "amount": amount, "auto": False})
        if not rows:
            return False, "Indiquez au moins une section et un montant."
        total = sum(row["amount"] for row in rows)
        if total > round_amount(line.get("amount_ht")) + 0.001:
            return False, ("Le total ventilé dépasse le montant HT de la ligne "
                           f"({money(line.get('amount_ht'))}).")
        line["analytical_allocations"] = rows
        doc["analytical_section_id"] = doc.get("analytical_section_id", "")
        self.save()
        return True, "Ventilation analytique enregistrée."

    def analytical_entries(self, start=None, end=None):
        """Écritures analytiques des pièces validées, ligne par ligne.

        La section de la ligne prime ; à défaut, celle du document s'applique.
        Les avoirs sont négatifs. Le FEC reste inchangé (18 colonnes légales) :
        cette vue alimente l'export analytique séparé et le projet comptable.
        """
        start = parse_date(start, dt.date(today().year, 1, 1))
        end = parse_date(end, today())
        entries = []
        for doc in sorted(self.documents, key=lambda d: d.get("date", "")):
            if not doc.get("validation_state"):
                continue
            typ = int(doc.get("type", 0))
            if typ not in (2, 7, 9, 10, 11, 23, 24, 25):
                continue
            ddate = parse_date(doc.get("date"), today())
            if ddate < start or ddate > end:
                continue
            sign = -1 if typ in (9, 11, 24) else 1
            footer = 1.0 - parse_number(doc.get("discount_rate")) / 100.0
            for line in doc.get("lines", []):
                footer_factor = 1.0 if line.get("exclude_footer") else footer
                line_amount = round_amount(parse_number(line.get("amount_ht")))
                rows = self.line_analytical_allocations(doc, line)
                allocated = sum(row["amount"] for row in rows)
                if not rows:
                    rows = [{"section_id": "", "amount": line_amount}]
                    allocated = line_amount
                # Si la ventilation est partielle, le solde reste rattaché à la
                # section du document (ou « Non ventilé »), pour que le total
                # analytique égale toujours le total HT de la pièce.
                remainder = round_amount(line_amount - allocated)
                if remainder > 0.0005:
                    fallback = str(doc.get("analytical_section_id") or "")
                    rows = rows + [{"section_id": fallback, "amount": remainder}]
                if allocated > line_amount > 0:
                    scale = line_amount / allocated if allocated else 1.0
                else:
                    scale = 1.0
                rate = parse_number(line.get("vat_rate"))
                for row in rows:
                    section = self.analytical_section(row.get("section_id"))
                    amount = round_amount(parse_number(row.get("amount")) * scale
                                          * footer_factor * sign)
                    if not amount:
                        continue
                    vat = round_amount(amount * rate / 100.0)
                    entries.append({
                        "date": ddate.isoformat(), "doc_id": doc.get("id", ""),
                        "number": doc.get("number", ""), "type": typ,
                        "type_label": doc_type_label(typ),
                        "partner_id": doc.get("partner_id", ""),
                        "partner_name": doc.get("partner_name", ""),
                        "flow": doc.get("flow", ""),
                        "section_id": section.get("id", "") if section else "",
                        "section_code": section.get("code", "") if section else "",
                        "section_label": section.get("label", "") if section else "Non ventilé",
                        "axis_code": (self.analytical_axis_for(section) or {}).get("code", ""),
                        "axis_label": (self.analytical_axis_for(section) or {}).get("label", ""),
                        "caption": line.get("caption", ""),
                        "account": imputation_base_ligne(line,doc.get("flow"),self.item(line.get("item_id"))),
                        "ht": amount, "vat": vat, "ttc": round_amount(amount + vat),
                        "sign": sign,
                    })
            # Port et éco-contribution : rattachés à la section du document,
            # puisqu'ils ne portent pas de section de ligne.
            document_section = self.analytical_section(doc.get("analytical_section_id"))
            for key, caption, rate_key in (
                    ("shipping_ht", "Port", "shipping_vat_rate"),
                    ("ecotax_ht", "Éco-contribution", "ecotax_vat_rate")):
                amount = round_amount(parse_number(doc.get(key)) * sign)
                if not amount:
                    continue
                rate = parse_number(doc.get(rate_key, 20))
                vat = round_amount(amount * rate / 100.0)
                axis = self.analytical_axis_for(document_section)
                entries.append({
                    "date": ddate.isoformat(), "doc_id": doc.get("id", ""),
                    "number": doc.get("number", ""), "type": typ,
                    "type_label": doc_type_label(typ),
                    "partner_id": doc.get("partner_id", ""),
                    "partner_name": doc.get("partner_name", ""),
                    "flow": doc.get("flow", ""),
                    "section_id": document_section.get("id", "") if document_section else "",
                    "section_code": document_section.get("code", "") if document_section else "",
                    "section_label": document_section.get("label", "") if document_section else "Non ventilé",
                    "axis_code": axis.get("code", ""), "axis_label": axis.get("label", ""),
                    "caption": caption, "account": "", "ht": amount, "vat": vat,
                    "ttc": round_amount(amount + vat), "sign": sign,
                })
        return entries

    def analytical_summary(self, start=None, end=None):
        entries = self.analytical_entries(start, end)
        groups = {}
        for entry in entries:
            key = entry.get("section_id") or "__none__"
            group = groups.setdefault(key, {
                "section_id": entry.get("section_id", ""),
                "code": entry.get("section_code", ""),
                "label": entry.get("section_label", "Non ventilé"),
                "axis": entry.get("axis_label", ""),
                "documents": set(), "lines": 0,
                "ht": 0.0, "vat": 0.0, "ttc": 0.0,
            })
            group["documents"].add(entry.get("doc_id"))
            group["lines"] += 1
            group["ht"] += entry["ht"]
            group["vat"] += entry["vat"]
            group["ttc"] += entry["ttc"]
        result = []
        for group in groups.values():
            group["documents"] = len(group["documents"])
            group["ht"] = round_amount(group["ht"])
            group["vat"] = round_amount(group["vat"])
            group["ttc"] = round_amount(group["ttc"])
            result.append(group)
        result.sort(key=lambda g: (g["axis"], g["code"]))
        return result

    def analytical_usage(self, section_id):
        docs = 0
        lines = 0
        for doc in self.documents:
            used = doc.get("analytical_section_id") == section_id
            for line in doc.get("lines", []):
                for row in self.line_analytical_allocations(doc, line):
                    if row.get("section_id") == section_id:
                        used = True
                        lines += 1
            if used:
                docs += 1
        return docs, lines

    def analytical_export(self, path, start=None, end=None):
        entries = self.analytical_entries(start, end)
        header = ["Date", "Piece", "Type", "Tiers", "Axe", "CodeSection", "Section",
                  "Compte", "Libelle", "Debit", "Credit", "HT", "TVA", "TTC"]
        rows = []
        for entry in entries:
            debit = entry["ttc"] if entry["ttc"] > 0 else 0.0
            credit = -entry["ttc"] if entry["ttc"] < 0 else 0.0
            rows.append([
                parse_date(entry["date"], today()).strftime("%d/%m/%Y"), entry["number"],
                entry["type_label"], entry["partner_name"], entry["axis_label"],
                entry["section_code"], entry["section_label"], entry["account"],
                entry["caption"], number_fr(debit, 2), number_fr(credit, 2),
                number_fr(entry["ht"], 2), number_fr(entry["vat"], 2), number_fr(entry["ttc"], 2),
            ])
        self.export_csv(path, header, rows)
        self.log("Export analytique", f"{len(rows)} ligne(s) - {path}", path)
        self.save()
        return path, len(rows)

    @property
    def commitments(self):
        return self.data["commitments"]

    def partner(self, pid):
        for p in self.partners:
            if p["id"] == pid:
                return p
        return None

    # -- articles liés à un client (possibilité, jamais obligation) --------
    def validated_linked_items(self, rows):
        """Nettoie une liste d'articles liés et vérifie chaque article.

        La liaison est une commodité commerciale : elle ne restreint jamais le
        catalogue du client. On refuse seulement un article inconnu, un
        doublon ou un article qui n'est pas proposé à la vente.
        """
        clean = []
        seen = set()
        for row in normalise_linked_items(rows):
            item = self.item(row["item_id"])
            if not item:
                return None, (f"L'article {row['item_id']} est introuvable : "
                              "il ne peut pas être lié à ce client.")
            if not item_allowed_in_flow(item, "sale"):
                return None, (f"L'article {item.get('id', '')} — "
                              f"{item.get('caption', '')} n'est pas proposé à la vente : "
                              "il ne peut pas être lié à ce client.")
            if item["id"] in seen:
                return None, (f"L'article {item.get('id', '')} est déjà lié à ce client.")
            seen.add(item["id"])
            row["item_id"] = item["id"]
            clean.append(row)
        return clean, ""

    def partner_linked_items(self, partner_id, include_archived=False):
        """Articles liés d'un client, enrichis du libellé et du tarif général."""
        partner = self.partner(partner_id)
        if not partner or partner.get("kind") != "customer":
            return []
        out = []
        for row in normalise_linked_items(partner.get("linked_items") or []):
            item = self.item(row["item_id"])
            if not item:
                continue
            if item.get("archived") and not include_archived:
                continue
            out.append({
                **row,
                "caption": item.get("caption", ""),
                "sale_price_ht": parse_number(item.get("sale_price_ht")),
                "vat_rate": parse_number(item.get("vat_rate"), 20),
                "unit": item.get("unit", "U"),
                "archived": bool(item.get("archived")),
            })
        return out

    def partner_linked_item(self, partner_id, item_id):
        """La ligne de liaison d'un article pour un client, ou None."""
        if not partner_id or not item_id:
            return None
        for row in self.partner_linked_items(partner_id, include_archived=True):
            if row.get("item_id") == item_id:
                return row
        return None

    def linked_item_price(self, partner_id, item_id):
        """Prix négocié applicable, ou None si la liaison laisse le tarif général."""
        row = self.partner_linked_item(partner_id, item_id)
        if row and row.get("price") is not None:
            return row.get("price")
        return None

    def item_linked_customers(self, item_id):
        """Clients auxquels cet article est lié, avec leur référence et leur prix."""
        out = []
        for partner in self.partners:
            if partner.get("kind") != "customer":
                continue
            link = self.partner_linked_item(partner.get("id"), item_id)
            if link:
                out.append({"partner": partner, "link": link})
        return sorted(out, key=lambda row: (
            str(row["partner"].get("name") or "").lower(), row["partner"].get("id", "")))

    def items_for_document(self, partner_id, flow):
        """Articles proposés dans une pièce, les articles liés du client d'abord."""
        items = self.active_items_for(flow)
        if flow != "sale":
            return items
        order = {row["item_id"]: index for index, row in enumerate(
            self.partner_linked_items(partner_id))}
        return sorted(items, key=lambda item: (
            0 if item.get("id") in order else 1,
            order.get(item.get("id"), 9999),
            str(item.get("caption") or "").lower()))

    # -- documents et pieces jointes des tiers -----------------------------
    def partner_documents(self, partner_id):
        """Toutes les pièces du dossier rattachées à ce tiers, récentes d'abord."""
        docs = [d for d in self.documents if d.get("partner_id") == partner_id]
        return sorted(docs, key=lambda d: (
            str(d.get("date") or ""), str(d.get("number") or "")), reverse=True)

    def partner_attachments(self, partner_id):
        """Fichiers joints à une fiche tiers (jamais stockés dans le JSON)."""
        partner = self.partner(partner_id)
        if not partner:
            return []
        attachments = partner.get("attachments")
        if not isinstance(attachments, list):
            attachments = []
            partner["attachments"] = attachments
        return attachments

    def attachment_scope(self, attachment):
        """Portée d'un fichier joint (AttachmentTypes), 0 si vide ou inconnue.

        L'original stocke un byte nullable ; une valeur absente est lue 0 par
        GetValueOrDefault, donc le fichier vaut pour toutes les pièces.
        """
        try:
            scope = int((attachment or {}).get("scope"))
        except (TypeError, ValueError):
            scope = ATTACHMENT_SCOPE_ALL
        return scope if scope in ATTACHMENT_SCOPES else ATTACHMENT_SCOPE_ALL

    def attachment_scope_label(self, attachment):
        return ATTACHMENT_SCOPES[self.attachment_scope(attachment)]

    def partner_attachments_for_document(self, doc, include_all=True):
        """Fichiers du tiers proposés pour une pièce, comme l'original.

        L'IL de GetAttachmentsForDocumentType (itérateur 0x020015DD,
        MoveNext 0x0601652A / RVA 0xAADB6C) garde un fichier quand son
        AttachmentType vaut le sous-type de la pièce, ou quand includeAll est
        vrai et que son type vaut 0 (All). L'ordre de la collection est
        conservé et le sous-type comparé est le byte EBP, pas l'identifiant
        interne de Gestion Plus.
        """
        if not doc:
            return []
        partner_id = str(doc.get("partner_id") or "")
        if not partner_id:
            return []
        wanted = ebp_document_type(doc.get("flow"), doc.get("type"))
        found = []
        for attachment in self.partner_attachments(partner_id):
            scope = self.attachment_scope(attachment)
            if scope == wanted or (include_all and scope == ATTACHMENT_SCOPE_ALL):
                found.append(attachment)
        return found

    def set_attachment_scope(self, partner_id, attachment_id, scope):
        """Change la portée d'un fichier joint (0 = toutes les pièces)."""
        partner = self.partner(partner_id)
        if not partner:
            return False, "Tiers introuvable."
        try:
            scope = int(scope)
        except (TypeError, ValueError):
            return False, "Portée inconnue."
        if scope not in ATTACHMENT_SCOPES:
            return False, "Portée inconnue."
        attachment = next((a for a in self.partner_attachments(partner_id)
                           if a.get("id") == attachment_id), None)
        if not attachment:
            return False, "Pièce jointe introuvable."
        attachment["scope"] = scope
        self.log("Portée de la pièce jointe modifiée",
                 f"{attachment.get('name', '')} · {ATTACHMENT_SCOPES[scope]} · "
                 f"{partner.get('name', '')}", partner_id)
        self.save()
        return True, f"Portée : {ATTACHMENT_SCOPES[scope]}."

    def attachments_root(self):
        """Dossier des pièces jointes, à côté du fichier du dossier.

        Le dossier de démonstration utilise un dossier temporaire : un test ou
        une capture ne doit jamais écrire dans les données réelles.
        """
        if self.demo:
            root = getattr(self, "_demo_attachments_root", None)
            if not root:
                # Le dossier de démonstration vit dans un sous-dossier du
                # projet : les tests restent ainsi dans un espace inscriptible
                # et ne touchent jamais aux données réelles du poste.
                base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
                os.makedirs(base, exist_ok=True)
                root = os.path.join(base, "_demo_pj_" + uuid.uuid4().hex[:12])
                os.makedirs(root, exist_ok=True)
                self._demo_attachments_root = root
            return root
        base = os.path.splitext(os.path.abspath(self.path))[0]
        return base + ".attachments"

    def partner_attachments_folder(self, partner_id):
        safe = "".join(ch if (ch.isalnum() or ch in "-_") else "_"
                       for ch in str(partner_id or ""))[:64] or "tiers"
        return os.path.join(self.attachments_root(), safe)

    def partner_attachment_path(self, partner_id, attachment):
        stored = os.path.basename(str((attachment or {}).get("stored_name") or ""))
        if not stored:
            return ""
        return os.path.join(self.partner_attachments_folder(partner_id), stored)

    def _move_partner_attachments_folder(self, old_partner_id, new_partner_id):
        """Suit le code du tiers lorsque celui-ci est renommé."""
        if str(old_partner_id) == str(new_partner_id):
            return
        old = self.partner_attachments_folder(old_partner_id)
        new = self.partner_attachments_folder(new_partner_id)
        if not os.path.isdir(old) or os.path.abspath(old) == os.path.abspath(new):
            return
        try:
            os.makedirs(os.path.dirname(new), exist_ok=True)
            if not os.path.exists(new):
                shutil.move(old, new)
                return
            for name in os.listdir(old):
                src = os.path.join(old, name)
                dst = os.path.join(new, name)
                if os.path.isfile(src) and not os.path.exists(dst):
                    shutil.move(src, dst)
            shutil.rmtree(old, ignore_errors=True)
        except OSError:
            pass

    @staticmethod
    def _file_digest(path):
        digest = hashlib.sha256()
        try:
            with open(path, "rb") as fh:
                for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                    digest.update(chunk)
        except OSError:
            return ""
        return digest.hexdigest()

    def attach_partner_files(self, partner_id, paths, doc=None, note="", scope=None):
        """Copie des fichiers dans le dossier du tiers et les indexe.

        Le nom d'origine reste affiché ; le fichier stocké porte un identifiant
        unique, ce qui évite les collisions et toute traversée de chemin. La
        copie rend la fiche autonome : déplacer le dossier ne casse pas les
        pièces jointes.

        ``scope`` suit AttachmentTypes : 0 pour toutes les pièces, 1..12 pour
        un sous-type de vente. Sans valeur explicite, un fichier joint depuis
        une pièce prend le sous-type EBP de cette pièce (un avoir interne 9
        devient 3, une situation 7 devient 12), comme
        GetAttachmentsForDocumentType le relit ensuite.
        """
        partner = self.partner(partner_id)
        if not partner:
            return []
        doc_type = int((doc or {}).get("type") or 0)
        if scope is None:
            scope = (ebp_document_type((doc or {}).get("flow"), doc_type)
                     if doc else ATTACHMENT_SCOPE_ALL)
        try:
            scope = int(scope)
        except (TypeError, ValueError):
            scope = ATTACHMENT_SCOPE_ALL
        if scope not in ATTACHMENT_SCOPES:
            scope = ATTACHMENT_SCOPE_ALL
        folder = self.partner_attachments_folder(partner_id)
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError:
            return []
        attachments = self.partner_attachments(partner_id)
        added = []
        for raw in list(paths or []):
            try:
                source = os.path.abspath(os.fspath(raw))
            except TypeError:
                continue
            if not os.path.isfile(source):
                continue
            extension = os.path.splitext(source)[1].lower()
            if len(extension) > 12 or not extension[1:].isalnum():
                extension = ""
            stored_name = uuid.uuid4().hex + extension
            destination = os.path.join(folder, stored_name)
            try:
                shutil.copy2(source, destination)
                size = os.path.getsize(destination)
            except OSError:
                continue
            attachment = {
                "id": uuid.uuid4().hex,
                "name": os.path.basename(source),
                "stored_name": stored_name,
                "size": size,
                "mime": mimetypes.guess_type(source)[0] or "application/octet-stream",
                "sha256": self._file_digest(destination),
                "added": dt.datetime.now().isoformat(timespec="seconds"),
                "note": str(note or ""),
                "scope": scope,
                "doc_id": str((doc or {}).get("id") or ""),
                "doc_number": str((doc or {}).get("number") or ""),
                "doc_type": doc_type,
            }
            attachments.append(attachment)
            added.append(attachment)
        if added:
            self.log("Pièces jointes ajoutées",
                     f"{len(added)} fichier(s) · {partner.get('name', '')} "
                     f"({partner_id})", partner_id)
            self.save()
        return added

    def attachment_files(self):
        """Inventaire (chemin relatif, chemin absolu) des fichiers joints."""
        root = self.attachments_root()
        if not os.path.isdir(root):
            return []
        found = []
        for base, _dirs, files in os.walk(root):
            for name in files:
                path = os.path.join(base, name)
                if os.path.isfile(path):
                    rel = os.path.relpath(path, root).replace(os.sep, "/")
                    found.append((rel, path))
        return sorted(found)

    def export_attachments_to_folder(self, destination):
        """Copie l'arborescence des pièces jointes dans un dossier de sauvegarde."""
        source = self.attachments_root()
        if not os.path.isdir(source):
            return 0
        count = 0
        for rel, path in self.attachment_files():
            target = os.path.join(destination, *rel.split("/"))
            try:
                os.makedirs(os.path.dirname(target), exist_ok=True)
                shutil.copy2(path, target)
                count += 1
            except OSError:
                continue
        return count

    def restore_attachments_from_folder(self, source):
        """Recopie des pièces jointes depuis une sauvegarde locale."""
        if not os.path.isdir(source):
            return 0
        count = 0
        for base, _dirs, files in os.walk(source):
            for name in files:
                path = os.path.join(base, name)
                rel = os.path.relpath(path, source)
                target = os.path.join(self.attachments_root(), rel)
                try:
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    shutil.copy2(path, target)
                    count += 1
                except OSError:
                    continue
        return count

    def add_attachments_to_zip(self, archive, prefix="attachments"):
        """Ajoute les pièces jointes à une archive ZIP de sauvegarde."""
        count = 0
        for rel, path in self.attachment_files():
            try:
                archive.write(path, f"{prefix}/{rel}")
                count += 1
            except OSError:
                continue
        return count

    def import_attachments_from_zip(self, archive, prefix="attachments"):
        """Restaure les pièces jointes d'une archive, sans traversée de chemin."""
        prefix = prefix.strip("/") + "/"
        count = 0
        for info in archive.infolist():
            if info.is_dir() or not info.filename.startswith(prefix):
                continue
            relative = info.filename[len(prefix):].replace("\\", "/")
            parts = [part for part in relative.split("/")
                     if part not in ("", ".", "..")]
            if not parts:
                continue
            target = os.path.join(self.attachments_root(), *parts)
            try:
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with archive.open(info) as source, open(target, "wb") as destination:
                    shutil.copyfileobj(source, destination)
                count += 1
            except OSError:
                continue
        return count

    def remove_partner_attachment(self, partner_id, attachment_id):
        partner = self.partner(partner_id)
        if not partner:
            return False, "Tiers introuvable."
        attachments = self.partner_attachments(partner_id)
        attachment = next((a for a in attachments if a.get("id") == attachment_id), None)
        if not attachment:
            return False, "Pièce jointe introuvable."
        path = self.partner_attachment_path(partner_id, attachment)
        if path and os.path.isfile(path):
            try:
                os.remove(path)
            except OSError as exc:
                return False, f"Le fichier n'a pas pu être retiré : {exc}"
        attachments.remove(attachment)
        self.log("Pièce jointe retirée",
                 f"{attachment.get('name', '')} · {partner.get('name', '')}", partner_id)
        self.save()
        return True, f"« {attachment.get('name', '')} » a été retiré de la fiche."

    def rename_partner_attachment(self, partner_id, attachment_id, new_name):
        partner = self.partner(partner_id)
        if not partner:
            return False, "Tiers introuvable."
        name = os.path.basename(str(new_name or "").strip())
        if not name:
            return False, "Le nom ne peut pas être vide."
        attachment = next((a for a in self.partner_attachments(partner_id)
                           if a.get("id") == attachment_id), None)
        if not attachment:
            return False, "Pièce jointe introuvable."
        attachment["name"] = name
        self.log("Pièce jointe renommée", f"{name} · {partner.get('name', '')}", partner_id)
        self.save()
        return True, "Nom de la pièce jointe modifié."

    def item(self, item_id):
        for it in self.items:
            if it["id"] == item_id:
                return it
        return None

    # -- stock virtuel : réservations des commandes ouvertes ----------------
    def order_reservations(self, exclude_ids=None):
        """Quantités réservées par les commandes ouvertes, par article.

        Règle lue dans l'IL et vérifiée sur le jeu de démonstration EBP :
        chaque ligne de commande ouverte porte un mouvement virtuel signé
        (vente -1, achat +1) égal à sa quantité restante à livrer/recevoir.
        Seules les commandes (types 4 et 21) réservent ; un bon de livraison,
        une facture ou un avoir ne crée pas de réservation supplémentaire.

        Sont exclues les commandes scellées (plus jamais livrables), closes
        (état 3), annulées, ou marquées « ne pas créer de mouvement ».
        `exclude_ids` sert au contrôle d'une pièce : sa propre réservation ne
        doit pas être comptée deux fois.
        """
        excluded = {str(value) for value in (exclude_ids or ()) if value}
        reserved = {}
        item_index = {item.get("id"): item for item in self.items}
        for doc in self.documents:
            if str(doc.get("id", "")) in excluded:
                continue
            sign = ORDER_STOCK_TYPES.get(int(doc.get("type", 0) or 0))
            if not sign:
                continue
            if (doc.get("transfer_sealed") or doc.get("cancelled") or doc.get("archived")
                    or int(doc.get("state", 0) or 0) == 3
                    or doc.get("do_not_create_movement")):
                continue
            for line in doc.get("lines", []):
                if line.get("do_not_create_movement"):
                    continue
                item = item_index.get(line.get("item_id"))
                if not item or not item.get("manage_stock"):
                    continue
                if int(item.get("type", 0) or 0) != 0:
                    continue
                remaining = max(0.0, parse_number(line.get("qty"))
                                - parse_number(line.get("delivered_qty")))
                if remaining <= 0.000001:
                    continue
                reserved[item["id"]] = reserved.get(item["id"], 0.0) + sign * remaining
        return reserved

    def refresh_virtual_stock(self):
        """Recalcule le stock virtuel = stock réel + réservations.

        L'original stocke ce résultat dans StockItem.VirtualStock et dans
        chaque mouvement virtuel. Gestion Plus le dérive des commandes
        ouvertes à chaque enregistrement : aucun mouvement virtuel n'est
        dupliqué dans le journal, qui reste le journal des mouvements réels.
        `virtual_adjustment` conserve l'écart d'un dossier importé d'EBP dont
        les transferts ou assemblages ne sont pas rejoués localement.
        """
        reserved = self.order_reservations()
        for item in self.items:
            quantity = reserved.get(item.get("id"), 0.0) if (
                item.get("manage_stock") and int(item.get("type", 0) or 0) == 0) else 0.0
            real = parse_number(item.get("real_stock"))
            # Un dossier importé d'EBP arrive avec le VirtualStock calculé par
            # l'original. On fige une fois l'écart dû aux transferts et
            # assemblages que Gestion Plus ne rejoue pas, puis on ne recalcule
            # que la part des commandes.
            imported = item.pop("ebp_virtual_stock", None)
            if imported is not None and "virtual_adjustment" not in item:
                item["virtual_adjustment"] = round(
                    parse_number(imported) - real - quantity, 6)
            adjustment = parse_number(item.get("virtual_adjustment"))
            item["reserved_stock"] = round(quantity, 3)
            item["virtual_stock"] = round(real + quantity + adjustment, 3)

    # -- sélection achat / vente des articles ------------------------------
    def ensure_item_usage(self):
        """Complète la sélection achat / vente des articles et familles.

        Un dossier antérieur ou importé n'a pas cette notion : l'article est
        proposé dans les deux flux (comportement historique). Une famille sans
        choix explicite reste « hériter » et ne transmet rien.
        """
        for item in self.items:
            if str(item.get("usage") or "") not in ITEM_USAGES:
                item["usage"] = "both"
        for family in self.item_families:
            if str(family.get("usage") or "") not in ITEM_USAGES:
                family["usage"] = None

    def active_items_for(self, flow, include_archived=False):
        """Articles proposés dans un document de vente ou d'achat."""
        return [it for it in self.active_items(include_archived)
                if item_allowed_in_flow(it, flow)]

    def document_usage_errors(self, doc):
        """Lignes dont l'article n'est pas sélectionnable dans ce flux.

        La sélection achat / vente est une règle de saisie ; on la revérifie à
        la validation pour qu'une restriction posée après coup ne laisse pas
        passer une pièce incohérente.
        """
        if not doc:
            return []
        flow = doc.get("flow")
        seen = set()
        errors = []
        for line in doc.get("lines", []):
            item = self.item(line.get("item_id"))
            if not item or item_allowed_in_flow(item, flow) or item.get("id") in seen:
                continue
            seen.add(item.get("id"))
            usage = item_usage(item)
            if usage == "none":
                errors.append(
                    f"L'article {item.get('id', '')} — {item.get('caption', '')} n'est "
                    "sélectionnable ni dans les achats ni dans les ventes.")
                continue
            where = "les achats" if flow == "purchase" else "les ventes"
            errors.append(
                f"L'article {item.get('id', '')} — {item.get('caption', '')} est réservé "
                f"aux {'ventes' if usage == 'sale' else 'achats'} : "
                f"il n'est pas sélectionnable dans {where}.")
        return errors

    # -- options & listes de choix -----------------------------------------
    def choice_lists(self):
        """Référentiel des valeurs proposées, complété à l'ouverture."""
        current = self.settings.setdefault("choice_lists", {})
        for name, spec in CHOICE_LIST_SPECS.items():
            values = current.get(name)
            if not isinstance(values, list) or not values:
                current[name] = [dict(v) if isinstance(v, dict) else v
                                 for v in spec["defaults"]]
        return current

    def choice_list(self, name):
        spec = choice_list_spec(name)
        if not spec:
            return []
        return self.choice_lists().get(name) or []

    def choice_defaults(self, name):
        spec = choice_list_spec(name)
        return [dict(v) if isinstance(v, dict) else v
                for v in (spec or {}).get("defaults", [])]

    def choice_values(self, name, current=""):
        """Libellés proposés dans une liste déroulante simple."""
        values = [str(value) for value in self.choice_list(name)
                  if not isinstance(value, dict) and str(value).strip()]
        current = str(current or "").strip()
        if current and current not in values:
            values.append(current)
        return values

    def choice_group(self, name):
        spec = choice_list_spec(name) or {}
        group = spec.get("group", "")
        return next(((key, label, subtitle)
                     for key, label, subtitle in CHOICE_LIST_GROUPS
                     if key == group), (group, group, ""))

    def _records_at(self, path):
        current = [self.data]
        for key in path:
            found = []
            for container in current:
                value = container.get(key) if isinstance(container, dict) else None
                if isinstance(value, dict):
                    found.append(value)
                elif isinstance(value, list):
                    found.extend(row for row in value if isinstance(row, dict))
            current = found
        return current

    def _choice_cascade_targets(self, name):
        spec = choice_list_spec(name) or {}
        for entry in spec.get("cascade", []):
            if not entry:
                continue
            for record in self._records_at(entry[:-1]):
                yield record, entry[-1]

    def choice_usage(self, name, value):
        """Nombre de fiches qui portent cette valeur (bloque une suppression)."""
        value = str(value or "")
        if not value:
            return 0
        if name == "units":
            return self.unit_usage(value)
        if name == "stock_reasons":
            return sum(1 for movement in self.data.get("stock_movements", [])
                       if movement.get("source") == "manual"
                       and movement.get("document") == value)
        return sum(1 for record, field in self._choice_cascade_targets(name)
                   if str(record.get(field, "")) == value)

    def choice_usage_label(self, name, value):
        count = self.choice_usage(name, value)
        if not count:
            return "disponible"
        return f"utilisée sur {count} fiche(s)"

    def add_choice(self, name, value, index=None):
        value = str(value or "").strip()
        if choice_list_spec(name) is None:
            return False, "Cette liste n'existe pas."
        if name == "units":
            return self.add_unit(value, "")
        if not value:
            return False, "Le libellé de l'option est obligatoire."
        if len(value) > 80:
            return False, "Le libellé ne peut pas dépasser 80 caractères."
        values = [str(item) for item in self.choice_list(name)]
        if any(item.casefold() == value.casefold() for item in values):
            return False, "Cette option existe déjà."
        if index is None or not (0 <= int(index) <= len(values)):
            values.append(value)
        else:
            values.insert(int(index), value)
        self.choice_lists()[name] = values
        self.log("Option ajoutée", f"{choice_list_spec(name)['label']} — {value}", name)
        self.save()
        return True, f"Option « {value} » ajoutée."

    def rename_choice(self, name, old, new):
        old = str(old or "").strip()
        new = str(new or "").strip()
        if name == "units":
            return False, "Utilisez les actions de la liste des unités."
        spec = choice_list_spec(name)
        if not spec:
            return False, "Cette liste n'existe pas."
        if not new:
            return False, "Le nouveau libellé est obligatoire."
        if new == old:
            return True, "Aucun changement."
        values = [str(item) for item in self.choice_list(name)]
        if old not in values:
            return False, "Cette option n'existe plus."
        if any(item.casefold() == new.casefold() for item in values if item != old):
            return False, "Une autre option porte déjà ce libellé."
        values[values.index(old)] = new
        self.choice_lists()[name] = values
        changed = 0
        for record, field in self._choice_cascade_targets(name):
            if str(record.get(field, "")) == old:
                record[field] = new
                changed += 1
        if name == "stock_reasons":
            for movement in self.data.get("stock_movements", []):
                if (movement.get("source") == "manual"
                        and movement.get("document") == old):
                    movement["document"] = new
                    changed += 1
        self.log("Option renommée",
                 f"{spec['label']} — {old} → {new}" +
                 (f" ({changed} fiche(s))" if changed else ""), name)
        self.save()
        message = f"Option « {new} » enregistrée."
        if changed:
            message += f" {changed} fiche(s) reprise(s)."
        return True, message

    def delete_choice(self, name, value):
        value = str(value or "")
        spec = choice_list_spec(name)
        if not spec:
            return False, "Cette liste n'existe pas."
        if name == "units":
            return self.delete_unit(value)
        values = [str(item) for item in self.choice_list(name)]
        if value not in values:
            return False, "Cette option n'existe plus."
        if len(values) <= 1:
            return False, "Une liste doit conserver au moins une option."
        used = self.choice_usage(name, value)
        if used:
            return False, (f"Cette option est utilisée sur {used} fiche(s). "
                           "Renommez-la pour reprendre ces fiches, ou désactivez-la "
                           "en la laissant dans la liste.")
        values.remove(value)
        self.choice_lists()[name] = values
        self.log("Option supprimée", f"{spec['label']} — {value}", name)
        self.save()
        return True, f"Option « {value} » supprimée."

    def move_choice(self, name, value, direction):
        if name == "units":
            return False, "Utilisez les actions de la liste des unités."
        values = [str(item) for item in self.choice_list(name)]
        if value not in values:
            return False, "Cette option n'existe plus."
        index = values.index(value)
        target = index + (1 if direction > 0 else -1)
        if not (0 <= target < len(values)):
            return True, "Aucun déplacement."
        values[index], values[target] = values[target], values[index]
        self.choice_lists()[name] = values
        self.save()
        return True, f"Option « {value} » déplacée."

    def reset_choice_list(self, name):
        spec = choice_list_spec(name)
        if not spec:
            return False, "Cette liste n'existe pas."
        if name == "units":
            return self.reset_units()
        defaults = [str(item) for item in self.choice_defaults(name)]
        current = [str(item) for item in self.choice_list(name)]
        kept = [value for value in current
                if value not in defaults and self.choice_usage(name, value)]
        self.choice_lists()[name] = defaults + [value for value in kept
                                                if value not in defaults]
        self.log("Options réinitialisées", spec["label"], name)
        self.save()
        message = f"« {spec['label']} » rétablie."
        if kept:
            message += f" {len(kept)} option(s) encore utilisée(s) conservée(s)."
        return True, message

    def choice_list_modified(self, name):
        current = self.choice_list(name)
        defaults = self.choice_defaults(name)
        if name == "units":
            current = [(u.get("code"), u.get("label")) for u in current
                       if isinstance(u, dict)]
            defaults = [(u.get("code"), u.get("label")) for u in defaults
                        if isinstance(u, dict)]
        return current != defaults

    # -- unités ------------------------------------------------------------
    def unit_choices(self):
        units = [unit for unit in self.choice_list("units")
                 if isinstance(unit, dict) and unit.get("code")]
        return units or [dict(unit) for unit in DEFAULT_UNITS]

    def unit_label(self, code):
        code = str(code or "").upper()
        return next((str(unit.get("label", "")) for unit in self.unit_choices()
                     if str(unit.get("code", "")).upper() == code), code)

    def unit_option_labels(self):
        return [f"{unit.get('code')} — {unit.get('label')}" for unit in self.unit_choices()]

    def unit_display(self, code):
        code = str(code or "").upper()
        label = self.unit_label(code)
        return f"{code} — {label}" if label and label != code else code

    def unit_usage(self, code):
        code = str(code or "").upper()
        count = sum(1 for item in self.items
                    if str(item.get("unit", "")).upper() == code
                    or str(item.get("unece", "")).upper() == code)
        for doc in self.documents:
            count += sum(1 for line in doc.get("lines", [])
                         if str(line.get("unit", "")).upper() == code)
        return count

    def add_unit(self, code, label):
        code = str(code or "").strip().upper()
        label = str(label or "").strip()
        if not 1 <= len(code) <= UNIT_CODE_MAX_LENGTH or not code.isalnum():
            return False, ("Le code d'unité doit comporter 1 à "
                           f"{UNIT_CODE_MAX_LENGTH} lettres ou chiffres (ex. U, KGM).")
        if not label:
            return False, "Le libellé de l'unité est obligatoire."
        units = self.unit_choices()
        if any(str(unit.get("code", "")).upper() == code for unit in units):
            return False, "Cette unité existe déjà."
        units.append({"code": code, "label": label})
        self.choice_lists()["units"] = units
        self.log("Unité ajoutée", f"{code} — {label}", "units")
        self.save()
        return True, f"Unité « {label} » ({code}) ajoutée."

    def rename_unit(self, code, new_code, new_label):
        old_code = str(code or "").strip().upper()
        new_code = str(new_code or "").strip().upper()
        new_label = str(new_label or "").strip()
        if not 1 <= len(new_code) <= UNIT_CODE_MAX_LENGTH or not new_code.isalnum():
            return False, ("Le code d'unité doit comporter 1 à "
                           f"{UNIT_CODE_MAX_LENGTH} lettres ou chiffres (ex. U, KGM).")
        if not new_label:
            return False, "Le libellé de l'unité est obligatoire."
        units = self.unit_choices()
        current = next((unit for unit in units
                        if str(unit.get("code", "")).upper() == old_code), None)
        if not current:
            return False, "Cette unité n'existe plus."
        if any(str(unit.get("code", "")).upper() == new_code
               and str(unit.get("code", "")).upper() != old_code
               for unit in units):
            return False, "Une autre unité porte déjà ce code."
        current["code"] = new_code
        current["label"] = new_label
        self.choice_lists()["units"] = units
        changed = 0
        for item in self.items:
            if str(item.get("unit", "")).upper() == old_code:
                item["unit"] = new_code
                changed += 1
            if str(item.get("unece", "")).upper() == old_code:
                item["unece"] = new_code
                changed += 1
        for doc in self.documents:
            for line in doc.get("lines", []):
                if str(line.get("unit", "")).upper() == old_code:
                    line["unit"] = new_code
                    changed += 1
        self.log("Unité renommée", f"{old_code} → {new_code} — {new_label}", "units")
        self.save()
        return True, (f"Unité « {new_label} » enregistrée." +
                      (f" {changed} référence(s) mise(s) à jour." if changed else ""))

    def delete_unit(self, code):
        code = str(code or "").strip().upper()
        units = self.unit_choices()
        current = next((unit for unit in units
                        if str(unit.get("code", "")).upper() == code), None)
        if not current:
            return False, "Cette unité n'existe plus."
        if len(units) <= 1:
            return False, "Une liste doit conserver au moins une unité."
        used = self.unit_usage(code)
        if used:
            return False, (f"Cette unité est utilisée sur {used} référence(s). "
                           "Renommez-la pour reprendre ces fiches.")
        units.remove(current)
        self.choice_lists()["units"] = units
        self.log("Unité supprimée", f"{code} — {current.get('label', '')}", "units")
        self.save()
        return True, f"Unité « {current.get('label', code)} » supprimée."

    def reset_units(self):
        defaults = [dict(unit) for unit in DEFAULT_UNITS]
        current = self.unit_choices()
        kept = [unit for unit in current
                if unit.get("code") not in {d.get("code") for d in defaults}
                and self.unit_usage(unit.get("code"))]
        self.choice_lists()["units"] = defaults + kept
        self.log("Unités réinitialisées", "Liste des unités", "units")
        self.save()
        message = "Liste des unités rétablie."
        if kept:
            message += f" {len(kept)} unité(s) encore utilisée(s) conservée(s)."
        return True, message

    # -- intervenants ------------------------------------------------------
    def colleague(self, colleague_id):
        for colleague in self.colleagues:
            if colleague.get("id") == colleague_id:
                return colleague
        return None

    def colleague_by_name(self, name):
        wanted = str(name or "").strip().casefold()
        if not wanted:
            return None
        return next((c for c in self.colleagues
                     if str(c.get("name", "")).strip().casefold() == wanted), None)

    def active_colleagues(self):
        return sorted((c for c in self.colleagues if c.get("active", True)),
                      key=lambda c: str(c.get("name", "")).casefold())

    def colleague_names(self):
        """Noms proposés dans les fiches : actifs, plus ceux encore utilisés.

        Un intervenant désactivé reste proposé s'il figure déjà sur une pièce,
        un tiers ou un créneau : le désactiver ne doit pas vider un champ.
        """
        names = {str(c.get("name", "")).strip() for c in self.active_colleagues()
                 if str(c.get("name", "")).strip()}
        for partner in self.partners:
            if partner.get("colleague"):
                names.add(str(partner["colleague"]).strip())
        for doc in self.documents:
            if doc.get("colleague"):
                names.add(str(doc["colleague"]).strip())
        for slot in self.planning_slots:
            if slot.get("colleague"):
                names.add(str(slot["colleague"]).strip())
        return sorted(names, key=str.casefold)

    def _next_colleague_code(self):
        used = {str(c.get("id", "")) for c in self.colleagues}
        numbers = [int(c["id"][3:]) for c in self.colleagues
                   if str(c.get("id", "")).startswith("INT") and str(c["id"])[3:].isdigit()]
        counter = max(numbers) if numbers else 0
        while True:
            counter += 1
            code = f"INT{counter:03d}"
            if code not in used:
                return code

    def ensure_colleagues(self):
        """Crée une fiche pour chaque nom d'intervenant déjà saisi.

        Les dossiers EBP et les dossiers enregistrés par une version antérieure
        ne portent que le libellé (Third.ColleagueId, ScheduleEvent.ColleagueId,
        document). On reprend ces libellés sans en renommer ni en perdre aucun.
        """
        names = []
        for colleague in self.colleagues:
            if not str(colleague.get("id") or "").strip():
                colleague["id"] = self._next_colleague_code()
            colleague.setdefault("role", "Formateur")
            colleague.setdefault("team", "Formation")
            colleague.setdefault("email", "")
            colleague.setdefault("phone", "")
            colleague.setdefault("mobile", "")
            colleague.setdefault("active", True)
            colleague.setdefault("notes", "")
        for partner in self.partners:
            names.append(partner.get("colleague"))
        for doc in self.documents:
            names.append(doc.get("colleague"))
        for slot in self.planning_slots:
            names.append(slot.get("colleague"))
        for family in self.partner_families:
            names.append(family.get("colleague"))
        for name in names:
            clean = str(name or "").strip()
            if not clean or self.colleague_by_name(clean):
                continue
            self.colleagues.append({
                "id": self._next_colleague_code(), "name": clean,
                "role": "Formateur", "team": "Formation", "email": "", "phone": "",
                "mobile": "", "active": True, "notes": "",
                "created": dt.datetime.now().isoformat(timespec="seconds"),
                "updated": "",
            })

    def colleague_usage(self, colleague):
        """Où un intervenant est utilisé : tiers, pièces, créneaux."""
        name = str((colleague or {}).get("name", "")).strip().casefold()
        if not name:
            return {"partners": 0, "documents": 0, "planning": 0, "total": 0}
        partners = sum(1 for p in self.partners
                       if str(p.get("colleague", "")).strip().casefold() == name)
        documents = sum(1 for d in self.documents
                        if str(d.get("colleague", "")).strip().casefold() == name)
        planning = sum(1 for s in self.planning_slots
                       if any(n.casefold() == name for n in self.planning_colleagues_for(s)))
        return {"partners": partners, "documents": documents,
                "planning": planning, "total": partners + documents + planning}

    def save_colleague(self, payload, colleague_id=None):
        """Crée ou modifie un intervenant, et suit son renommage partout."""
        existing = self.colleague(colleague_id) if colleague_id else None
        code = str(payload.get("id", "") or "").strip().upper()
        name = str(payload.get("name", "")).strip()
        if not name:
            return False, "Le nom de l'intervenant est obligatoire.", colleague_id
        if not code:
            code = (existing or {}).get("id") or self._next_colleague_code()
        for colleague in self.colleagues:
            if colleague.get("id") == code and colleague is not existing:
                return False, "Ce code intervenant existe déjà.", colleague_id
            if (colleague is not existing
                    and str(colleague.get("name", "")).strip().casefold() == name.casefold()):
                return False, "Un intervenant porte déjà ce nom.", colleague_id
        old_name = str((existing or {}).get("name", "")).strip()
        roles = self.choice_values("colleague_roles")
        teams = self.choice_values("colleague_teams")
        values = {
            "id": code, "name": name,
            "role": str(payload.get("role") or (roles[0] if roles else "Formateur")).strip(),
            "team": str(payload.get("team") or (teams[0] if teams else "Formation")).strip(),
            "email": str(payload.get("email", "") or "").strip(),
            "phone": str(payload.get("phone", "") or "").strip(),
            "mobile": str(payload.get("mobile", "") or "").strip(),
            "active": bool(payload.get("active", True)),
            "notes": str(payload.get("notes", "") or "").strip(),
            "updated": dt.datetime.now().isoformat(timespec="seconds"),
        }
        if existing is None:
            existing = {"created": dt.datetime.now().isoformat(timespec="seconds"),
                        **values}
            self.colleagues.append(existing)
        else:
            existing.update(values)
        renamed = 0
        if old_name and old_name.casefold() != name.casefold():
            # Le renommage suit l'intervenant : aucun champ ne doit garder
            # l'ancien libellé et devenir orphelin.
            for partner in self.partners:
                if str(partner.get("colleague", "")).strip().casefold() == old_name.casefold():
                    partner["colleague"] = name
                    renamed += 1
            for doc in self.documents:
                if str(doc.get("colleague", "")).strip().casefold() == old_name.casefold():
                    doc["colleague"] = name
                    renamed += 1
            for slot in self.planning_slots:
                names = self.planning_colleagues_for(slot)
                if any(n.casefold() == old_name.casefold() for n in names):
                    slot["colleagues"] = [name if n.casefold() == old_name.casefold() else n for n in names]
                    if str(slot.get("colleague", "")).strip().casefold() == old_name.casefold():
                        slot["colleague"] = name
                    renamed += 1
            for family in self.partner_families:
                if str(family.get("colleague", "")).strip().casefold() == old_name.casefold():
                    family["colleague"] = name
        self.log("Intervenant enregistré", f"{code} - {name}", code)
        self.save()
        message = "Intervenant enregistré."
        if renamed:
            message += f" {renamed} fiche(s) reprise(s)."
        return True, message, code

    def delete_colleague(self, colleague_id):
        colleague = self.colleague(colleague_id)
        if not colleague:
            return False, "Intervenant introuvable."
        usage = self.colleague_usage(colleague)
        if usage["total"]:
            return False, ("Cet intervenant est utilisé sur "
                           f"{usage['planning']} créneau(x), {usage['documents']} pièce(s) "
                           f"et {usage['partners']} tiers : désactivez-le plutôt que de "
                           "le supprimer.")
        name = colleague.get("name", "")
        self.colleagues.remove(colleague)
        self.log("Intervenant supprimé", f"{colleague_id} - {name}", colleague_id)
        self.save()
        return True, "Intervenant supprimé."

    # -- familles d'articles ----------------------------------------------
    def item_family(self, family_id):
        for family in self.item_families:
            if family.get("id") == family_id:
                return family
        return None

    def item_family_by_name(self, name, parent_id=None):
        """Retrouve une famille par son nom, éventuellement sous un parent."""
        wanted = str(name or "").strip().casefold()
        if not wanted:
            return None
        for family in self.item_families:
            if str(family.get("name", "")).strip().casefold() != wanted:
                continue
            if parent_id is not None and str(family.get("parent_id") or "") != str(parent_id):
                continue
            return family
        return None

    def root_item_families(self):
        return sorted((f for f in self.item_families if not f.get("parent_id")),
                      key=lambda f: str(f.get("name", "")).lower())

    def child_item_families(self, parent_id):
        return sorted((f for f in self.item_families if f.get("parent_id") == parent_id),
                      key=lambda f: str(f.get("name", "")).lower())

    def _next_item_family_code(self):
        used = {str(f.get("id", "")) for f in self.item_families}
        numbers = []
        for family in self.item_families:
            code = str(family.get("id", ""))
            if code.startswith("FAM") and code[3:].isdigit():
                numbers.append(int(code[3:]))
        counter = max(numbers) if numbers else 0
        while True:
            counter += 1
            code = f"FAM{counter:03d}"
            if code not in used:
                return code

    def ensure_item_families(self):
        """Normalise le référentiel et reprend les noms déjà saisis.

        Les dossiers EBP importés ou les dossiers enregistrés par une version
        antérieure ne contiennent que le libellé de famille sur chaque article. On crée les
        entrées manquantes pour que la fiche article propose immédiatement ces
        familles, sans déplacer aucun article.
        """
        families = self.item_families
        for family in families:
            if not family.get("id"):
                family["id"] = self._next_item_family_code()
            family.setdefault("parent_id", "")
            family.setdefault("description", "")
            family.setdefault("active", True)
            for key, value in default_item_family_settings().items():
                family.setdefault(key, value)
            # Une section analytique supprimée ne doit pas rester accrochée à
            # la famille : la fiche retombe sur « non ventilé ».
            if (family.get("analytical_section_id")
                    and not self.analytical_section(family["analytical_section_id"])):
                family["analytical_section_id"] = ""
            for key in ("charge_rate", "margin_rate", "vat_rate", "ecotax"):
                if family.get(key) not in (None, ""):
                    family[key] = round(float(parse_number(family.get(key))), PRICE_DECIMALS)
        known_roots = {str(f.get("name", "")).strip().casefold(): f
                       for f in families if not f.get("parent_id")}
        for item in self.items:
            name = str(item.get("family") or "Divers").strip()
            if not name:
                name = "Divers"
                item["family"] = name
            root = known_roots.get(name.casefold())
            if root is None:
                root = {
                    "id": self._next_item_family_code(), "name": name, "parent_id": "",
                    "description": "", "active": True, "created": today().isoformat(),
                }
                families.append(root)
                known_roots[name.casefold()] = root
            sub_name = str(item.get("subfamily") or "").strip()
            if sub_name:
                child = self.item_family_by_name(sub_name, root["id"])
                if child is None:
                    child = {
                        "id": self._next_item_family_code(), "name": sub_name,
                        "parent_id": root["id"], "description": "", "active": True,
                        "created": today().isoformat(),
                    }
                    families.append(child)
        for item in self.items:
            family = self.item_family_by_name(item.get("family"))
            item["family_id"] = family["id"] if family else ""
            parent_id = family["id"] if family else ""
            sub = self.item_family_by_name(item.get("subfamily"), parent_id) if parent_id else None
            item["subfamily_id"] = sub["id"] if sub else ""

    def save_item_family(self, payload, family_id=None):
        """Crée ou modifie une famille / sous-famille d'articles."""
        existing = self.item_family(family_id) if family_id else None
        code = str(payload.get("id", "")).strip().upper()
        if not code:
            code = self._next_item_family_code() if existing is None else existing.get("id", "")
        name = str(payload.get("name", "")).strip()
        if not code:
            return False, "Le code de la famille est obligatoire.", family_id
        if not name:
            return False, "Le nom de la famille est obligatoire.", family_id
        for family in self.item_families:
            if family.get("id") == code and (existing is None or family is not existing):
                return False, "Ce code de famille existe déjà.", family_id
        parent_id = str(payload.get("parent_id") or "")
        parent = self.item_family(parent_id) if parent_id else None
        if parent_id and parent is None:
            return False, "La famille mère est introuvable.", family_id
        if parent is not None and parent.get("parent_id"):
            return False, "Une sous-famille ne peut pas contenir d'autre sous-famille.", family_id
        if existing is not None and parent_id == existing.get("id"):
            return False, "Une famille ne peut pas être sa propre famille mère.", family_id
        for family in self.item_families:
            if family is existing:
                continue
            if str(family.get("parent_id") or "") != parent_id:
                continue
            if str(family.get("name", "")).strip().casefold() == name.casefold():
                return False, "Une famille porte déjà ce nom à ce niveau.", family_id
        if existing is not None and parent_id != str(existing.get("parent_id") or ""):
            if self.child_item_families(existing["id"]):
                return False, ("Cette famille contient des sous-familles : "
                               "elle ne peut pas devenir une sous-famille.", family_id)
        old_name = str(existing.get("name", "")) if existing else ""
        old_parent_id = str(existing.get("parent_id") or "") if existing else ""
        old_margin = existing.get("margin_rate") if existing else None
        old_charge = existing.get("charge_rate") if existing else None
        old_parent = self.item_family(old_parent_id) if old_parent_id else None
        new_parent = parent
        if existing is None:
            existing = {
                "id": code, "name": name, "parent_id": parent_id, "description": "",
                "active": True, "created": today().isoformat(),
            }
            self.item_families.append(existing)
        else:
            existing["id"] = code
            existing["name"] = name
            existing["parent_id"] = parent_id
        existing["description"] = str(payload.get("description", existing.get("description", "")) or "")
        existing["active"] = bool(payload.get("active", existing.get("active", True)))
        if parent_id:
            # ItemSubFamilyEntity ne porte ni taux ni compte : seule la famille
            # principale transmet des réglages.
            for key, value in default_item_family_settings().items():
                existing[key] = value
        else:
            for key in ("charge_rate", "margin_rate", "vat_rate", "ecotax"):
                raw = payload.get(key, existing.get(key))
                if raw is None or (isinstance(raw, str) and not raw.strip()) or raw == "Hériter":
                    existing[key] = None
                else:
                    existing[key] = round(float(parse_number(raw)), PRICE_DECIMALS)
            for key in ("account_sale", "account_purchase", "account_service",
                        "account_purchase_service", "stock_account",
                        "stock_variation_account", "location", "supplier_id",
                        "analytical_section_id"):
                raw = payload.get(key, existing.get(key, ""))
                existing[key] = _account_text(raw)[:15] if "account" in key else str(raw or "").strip()
            if (existing.get("analytical_section_id")
                    and not self.analytical_section(existing["analytical_section_id"])):
                return False, "La section analytique choisie est introuvable.", family_id
            raw_usage = str(payload.get("usage", existing.get("usage")) or "").strip()
            existing["usage"] = raw_usage if raw_usage in ITEM_USAGES else None
            for key in ("manage_stock", "allow_negative"):
                if key in payload:
                    raw = payload.get(key)
                    existing[key] = None if raw in (None, "", "Hériter") else bool(raw)
                else:
                    existing.setdefault(key, None)
        existing["updated"] = today().isoformat()
        # Les articles gardent leurs libellés de famille / sous-famille : on les
        # renomme ou les déplace avec la famille, pour ne jamais les perdre.
        moved = bool(existing) and (old_name != name or old_parent_id != parent_id)
        if moved:
            for item in self.items:
                item_root = item.get("family") or "Divers"
                item_sub = item.get("subfamily") or ""
                if old_parent_id:
                    if item_root == (old_parent.get("name") if old_parent else "") and item_sub == old_name:
                        if parent_id:
                            item["family"] = new_parent.get("name", item_root) if new_parent else item_root
                            item["subfamily"] = name
                        else:
                            item["family"] = name
                            item["subfamily"] = ""
                else:
                    if item_root == old_name:
                        if parent_id:
                            item["family"] = new_parent.get("name", item_root) if new_parent else item_root
                            item["subfamily"] = name
                        else:
                            item["family"] = name
        self.ensure_item_families()
        applied = 0
        rates_changed = bool(
            not existing.get("parent_id")
            and (old_margin != existing.get("margin_rate")
                 or old_charge != existing.get("charge_rate")))
        if payload.get("apply_to_items") and not existing.get("parent_id"):
            applied = self.apply_family_to_items(existing["id"], save=False)
        elif rates_changed and not existing.get("parent_id"):
            # Le taux de marge (ou les frais généraux) de la famille vient de
            # changer : on recalcule le PV HT des articles rattachés même si
            # la case « appliquer tous les réglages » n'est pas cochée.
            applied = self.apply_family_prices_to_items(existing["id"])
        self.log("Famille d'articles enregistrée",
                 f"{code} - {name}" + (f" (sous-famille de {parent.get('name')})" if parent else "")
                 + (f" ; {applied} article(s) mis à jour" if applied else ""),
                 code)
        self.save()
        return True, ("Famille enregistrée." if not applied
                      else f"Famille enregistrée, {applied} article(s) mis à jour."), code

    def apply_family_prices_to_items(self, family_id):
        """Recalcule le PV HT des articles quand les taux de la famille changent.

        N'applique que les frais généraux et le taux de marge : les autres
        réglages de la famille restent soumis à la case « appliquer ».
        """
        family = self.item_family(family_id)
        if not family or family.get("parent_id"):
            return 0
        rates = {key: family.get(key) for key in ("charge_rate", "margin_rate")}
        if all(value is None for value in rates.values()):
            return 0
        changed = 0
        for item in self.item_family_usage(family):
            if apply_family_to_item(item, rates, copy_empty=False):
                item["updated"] = today().isoformat()
                changed += 1
        return changed

    def apply_family_to_items(self, family_id, save=True):
        """Applique les réglages de la famille à tous ses articles.

        C'est l'action « Appliquer les modifications sur les articles
        rattachés à la famille {0} ? » de l'original (ressource
        Resources.ApplyFamilyChangesToItems). Une sous-famille n'a pas de
        réglages propres dans l'IL : seule une famille principale transmet.
        """
        family = self.item_family(family_id)
        if not family or family.get("parent_id"):
            return 0
        items_cfg = (self.data.get("settings") or {}).get("items") or {}
        copy_empty = bool(items_cfg.get("copy_empty_values_from_family", True))
        changed = 0
        for item in self.item_family_usage(family):
            if apply_family_to_item(item, family, copy_empty=copy_empty):
                section = self.analytical_section(item.get("analytical_section_id"))
                item["analytic_grid_id"] = (
                    (self.analytical_axis_for(section) or {}).get("id", "")
                    if section else "")
                item["updated"] = today().isoformat()
                changed += 1
        if changed:
            self.log("Réglages de famille appliqués",
                     f"{family.get('name', '')} : {changed} article(s)", family_id)
            if save:
                self.save()
        return changed

    def item_family_usage(self, family):
        """Articles rattachés à une famille ou à une sous-famille."""
        if family is None:
            return []
        if family.get("parent_id"):
            parent = self.item_family(family["parent_id"])
            parent_name = parent.get("name", "") if parent else ""
            return [it for it in self.items
                    if it.get("family") == parent_name and it.get("subfamily") == family.get("name")]
        return [it for it in self.items if it.get("family") == family.get("name")]

    def delete_item_family(self, family_id):
        family = self.item_family(family_id)
        if not family:
            return False, "Famille introuvable."
        targets = [family]
        if not family.get("parent_id"):
            targets.extend(self.child_item_families(family_id))
        used = sum(len(self.item_family_usage(target)) for target in targets)
        if used:
            return False, (f"Cette famille contient {used} article(s) : "
                           "déplacez-les avant de la supprimer.")
        for target in targets:
            self.item_families.remove(target)
        self.log("Suppression famille d'articles", family.get("name", ""), family_id)
        self.save()
        return True, "Famille supprimée."

    # -- familles de tiers (clients / fournisseurs) ------------------------
    def partner_family(self, family_id):
        for family in self.partner_families:
            if str(family.get("id", "")) == str(family_id or ""):
                return family
        return None

    def partner_family_by_name(self, name, kind=None):
        wanted = str(name or "").strip().casefold()
        if not wanted:
            return None
        for family in self.partner_families:
            if str(family.get("name", "")).strip().casefold() != wanted:
                continue
            if kind is not None and str(family.get("kind", "")) != str(kind):
                continue
            return family
        return None

    def partner_families_for(self, kind=None, include_inactive=False):
        return sorted((f for f in self.partner_families
                       if (kind is None or str(f.get("kind", "")) == str(kind))
                       and (include_inactive or f.get("active", True))),
                      key=lambda f: str(f.get("name", "")).lower())

    def _next_partner_family_code(self, kind="customer"):
        prefix = "CLF" if str(kind) == "customer" else "FOF"
        used = {str(f.get("id", "")) for f in self.partner_families}
        numbers = []
        for family in self.partner_families:
            code = str(family.get("id", ""))
            if code.startswith(prefix) and code[len(prefix):].isdigit():
                numbers.append(int(code[len(prefix):]))
        counter = max(numbers) if numbers else 0
        while True:
            counter += 1
            code = f"{prefix}{counter:03d}"
            if code not in used:
                return code

    def ensure_partner_families(self):
        """Normalise le référentiel et reprend les libellés déjà saisis.

        Un dossier EBP importé peut porter le libellé de la famille sur le
        tiers sans que le référentiel local existe. On crée alors l'entrée
        manquante pour que la fiche propose la famille, sans réécrire les
        conditions du tiers.
        """
        families = self.partner_families
        for family in families:
            if not family.get("id"):
                family["id"] = self._next_partner_family_code(family.get("kind", "customer"))
            family.setdefault("kind", "customer")
            family.setdefault("description", "")
            family.setdefault("active", True)
            for key, value in default_partner_family_settings().items():
                family.setdefault(key, value)
            for key in PARTNER_FAMILY_NUMERIC:
                if family.get(key) not in (None, ""):
                    family[key] = round(float(parse_number(family.get(key))), 4)
        for partner in self.partners:
            name = str(partner.get("family") or "").strip()
            if not name:
                continue
            kind = str(partner.get("kind") or "customer")
            family = self.partner_family_by_name(name, kind)
            if family is None:
                family = {
                    "id": self._next_partner_family_code(kind), "kind": kind,
                    "name": name, "description": "", "active": True,
                    "created": today().isoformat(),
                    **default_partner_family_settings(),
                }
                families.append(family)
            partner["family_id"] = family["id"]

    def save_partner_family(self, payload, family_id=None):
        """Crée ou modifie une famille de clients ou de fournisseurs."""
        existing = self.partner_family(family_id) if family_id else None
        kind = str(payload.get("kind") or (existing or {}).get("kind") or "customer")
        if kind not in PARTNER_FAMILY_KINDS:
            return False, "Type de famille de tiers inconnu.", family_id
        name = str(payload.get("name", "")).strip()
        if not name:
            return False, "Le nom de la famille est obligatoire.", family_id
        code = str(payload.get("id", "")).strip().upper()
        if not code:
            code = self._next_partner_family_code(kind)
        for family in self.partner_families:
            if str(family.get("id", "")).upper() == code and family is not existing:
                return False, "Ce code de famille existe déjà.", family_id
        for family in self.partner_families:
            if (family is not existing
                    and str(family.get("kind", "")) == kind
                    and str(family.get("name", "")).strip().casefold() == name.casefold()):
                return False, "Une famille de tiers porte déjà ce nom.", family_id
        if existing is not None and str(existing.get("kind", "")) != kind:
            if self.partner_family_usage(existing):
                return False, ("Cette famille contient des tiers : son type "
                               "(client / fournisseur) ne peut pas changer."), family_id
        if existing is None:
            existing = {
                "id": code, "kind": kind, "name": name, "description": "",
                "active": True, "created": today().isoformat(),
            }
            self.partner_families.append(existing)
        old_code = str(existing.get("id", ""))
        existing.update({
            "id": code, "kind": kind, "name": name,
            "description": str(payload.get("description", "") or "").strip(),
            "active": bool(payload.get("active", True)),
            "updated": today().isoformat(),
        })
        for key, default in default_partner_family_settings().items():
            value = payload.get(key, existing.get(key, default))
            if key in PARTNER_FAMILY_NUMERIC:
                existing[key] = round(float(parse_number(value, default)), 4)
            else:
                existing[key] = str(value if value is not None else default).strip()
        if old_code != code:
            for partner in self.partners:
                if str(partner.get("family_id")) == old_code:
                    partner["family_id"] = code
        if payload.get("apply_to_partners"):
            self.apply_partner_family_to_partners(code, save=False)
        self.log("Famille de tiers enregistrée",
                 f"{kind} · {code} - {name}", code)
        self.save()
        return True, "Famille de tiers enregistrée.", code

    def apply_partner_family_to_partners(self, family_id, save=True):
        """Applique la famille aux fiches déjà rattachées (choix explicite)."""
        family = self.partner_family(family_id)
        if not family:
            return 0
        changed = 0
        for partner in self.partner_family_usage(family):
            if apply_partner_family_to_partner(partner, family):
                partner["updated"] = today().isoformat()
                changed += 1
        if changed:
            self.log("Réglages de famille appliqués",
                     f"{family.get('name', '')} : {changed} tiers", family_id)
            if save:
                self.save()
        return changed

    def partner_family_usage(self, family):
        """Clients ou fournisseurs rattachés à la famille."""
        if not family:
            return []
        family_id = str(family.get("id", ""))
        name = str(family.get("name", "")).strip().casefold()
        kind = str(family.get("kind", ""))
        out = []
        for partner in self.partners:
            if str(partner.get("kind", "")) != kind:
                continue
            if (str(partner.get("family_id") or "") == family_id
                    or (not partner.get("family_id")
                        and str(partner.get("family") or "").strip().casefold() == name)):
                out.append(partner)
        return out

    def delete_partner_family(self, family_id):
        family = self.partner_family(family_id)
        if not family:
            return False, "Famille de tiers introuvable."
        used = len(self.partner_family_usage(family))
        if used:
            return False, (f"Cette famille contient {used} tiers : "
                           "déplacez-les avant de la supprimer.")
        self.partner_families.remove(family)
        self.log("Suppression famille de tiers", family.get("name", ""), family_id)
        self.save()
        return True, "Famille de tiers supprimée."

    def doc(self, doc_id):
        for d in self.documents:
            if d["id"] == doc_id:
                return d
        return None

    # -- chaines de documents et etat reel de livraison --------------------
    def resolve_origin(self, doc):
        """Piece d'origine d'un document, par identifiant ou par numero.

        Les dossiers importes d'EBP (sauvegarde texte ou restauration SQL)
        portent le couple `OriginDocumentType` / `OriginDocumentNumber` mais
        pas forcement l'identifiant local. Sans ce repli, une commande deja
        livree et facturee paraissait neuve et pouvait produire un second bon
        de livraison. Le repli ne s'applique qu'a un type ET un numero non
        vides, et jamais a la piece elle-meme.
        """
        if not doc:
            return None
        origin_id = _text(doc.get("origin_id"))
        if origin_id:
            parent = self.doc(origin_id)
            if parent and parent is not doc:
                return parent
        number = _text(doc.get("origin_number"))
        origin_type = int(doc.get("origin_type", 0) or 0)
        if not number or not origin_type:
            return None
        for other in self.documents:
            if other is doc:
                continue
            if int(other.get("type", 0) or 0) != origin_type:
                continue
            if _text(other.get("number")) == number:
                return other
        return None

    def _children_index(self):
        """Index parent -> enfants, par identifiant puis par type + numero."""
        by_id = {}
        by_number = {}
        for doc in self.documents:
            doc_id = doc.get("id")
            if doc_id:
                by_id[doc_id] = doc
            number = _text(doc.get("number"))
            if number:
                key = (int(doc.get("type", 0) or 0), number)
                by_number.setdefault(key, doc)
        index = {}
        for doc in self.documents:
            if int(doc.get("type", 0) or 0) in NON_TRANSFORM_CHILD_TYPES:
                continue
            parent = None
            origin_id = _text(doc.get("origin_id"))
            if origin_id:
                parent = by_id.get(origin_id)
            if parent is None:
                number = _text(doc.get("origin_number"))
                origin_type = int(doc.get("origin_type", 0) or 0)
                if number and origin_type:
                    parent = by_number.get((origin_type, number))
            if parent is None or parent is doc:
                continue
            index.setdefault(parent.get("id"), []).append(doc)
        return index

    def document_children(self, doc_id):
        parent = doc_id if isinstance(doc_id, dict) else self.doc(doc_id)
        if not parent:
            return []
        return list(self._children_index().get(parent.get("id"), []))

    def _allocate_order_quantities(self, order, sources):
        """Repartit les quantites de BL/factures sur les lignes de la commande.

        Les lignes de l'original sont rapprochees par code article, puis par
        libelle ; une ligne ne recoit jamais plus que sa quantite commandee.
        Sert uniquement a reconstituer un etat perdu (import EBP, ancien
        dossier), jamais a modifier un document valide.
        """
        lines = [line for line in (order or {}).get("lines", [])
                 if parse_number(line.get("qty")) > 0]
        capacity = {line.get("id"): parse_number(line.get("qty")) for line in lines}
        allocated = {line.get("id"): 0.0 for line in lines}
        if not lines:
            return allocated

        def pick(source_line):
            candidates = [line for line in lines
                          if capacity.get(line.get("id"), 0.0) > 0.000001]
            if not candidates:
                return None
            item_id = _text(source_line.get("item_id"))
            if item_id:
                for line in candidates:
                    if _text(line.get("item_id")) == item_id:
                        return line
            caption = _text(source_line.get("caption")).casefold()
            if caption:
                for line in candidates:
                    if _text(line.get("caption")).casefold() == caption:
                        return line
            return candidates[0]

        for source in sources or []:
            if not source:
                continue
            for source_line in source.get("lines", []):
                remaining = max(0.0, parse_number(source_line.get("qty")))
                while remaining > 0.000001:
                    target = pick(source_line)
                    if not target:
                        break
                    take = min(remaining, capacity[target.get("id")])
                    if take <= 0.000001:
                        break
                    allocated[target.get("id")] += take
                    capacity[target.get("id")] -= take
                    remaining -= take
        return allocated

    def order_delivery_state(self, doc):
        """Etat reel d'une commande : commande, livree, facturee.

        Le drapeau `transfer_sealed` reste la trace historique, mais il n'est
        plus la seule preuve : on relit les quantites deja livrees et les BL /
        factures rattaches, y compris par type + numero pour les dossiers
        importes. C'est ce qui interdit de recreer un BL pour une commande
        deja livree et facturee.
        """
        state = {
            "ordered": 0.0, "delivered": 0.0, "invoiced": 0.0,
            "remaining_total": 0.0, "fully_delivered": False,
            "fully_invoiced": False, "has_bl": False, "has_invoice": False,
            "has_direct_invoice": False, "delivered_by_line": {},
            "invoiced_by_line": {},
        }
        if not doc or int(doc.get("type", 0) or 0) not in (4, 21):
            return state
        lines = [line for line in doc.get("lines", [])
                 if parse_number(line.get("qty")) > 0]
        if not lines:
            return state
        descendants = self.document_descendants(doc.get("id"))
        bls = [d for d in descendants if int(d.get("type", 0) or 0) in (6, 22)]
        invoices = [d for d in descendants if int(d.get("type", 0) or 0) in (2, 7, 23)]
        direct_invoices = [d for d in invoices if self.resolve_origin(d) is doc]
        state["has_bl"] = bool(bls)
        state["has_invoice"] = bool(invoices)
        state["has_direct_invoice"] = bool(direct_invoices)

        delivered_sources = bls or direct_invoices
        computed_delivered = self._allocate_order_quantities(doc, delivered_sources)
        computed_invoiced = self._allocate_order_quantities(doc, invoices)
        tracked_delivered = any(parse_number(line.get("delivered_qty")) > 0
                                for line in doc.get("lines", []))
        tracked_invoiced = any(parse_number(line.get("invoiced_qty")) > 0
                               for line in doc.get("lines", []))
        delivered_by_line = {}
        invoiced_by_line = {}
        for line in lines:
            line_id = line.get("id")
            qty = parse_number(line.get("qty"))
            tracked = min(qty, max(0.0, parse_number(line.get("delivered_qty"))))
            delivered = tracked if tracked_delivered else computed_delivered.get(line_id, 0.0)
            delivered_by_line[line_id] = min(qty, max(0.0, delivered))
            tracked_inv = min(qty, max(0.0, parse_number(line.get("invoiced_qty"))))
            invoiced = tracked_inv if tracked_invoiced else computed_invoiced.get(line_id, 0.0)
            invoiced_by_line[line_id] = min(qty, max(0.0, invoiced))
        ordered = sum(parse_number(line.get("qty")) for line in lines)
        state["ordered"] = ordered
        state["delivered_by_line"] = delivered_by_line
        state["invoiced_by_line"] = invoiced_by_line
        state["delivered"] = round8(sum(delivered_by_line.values()))
        state["invoiced"] = round8(sum(invoiced_by_line.values()))
        state["remaining_total"] = round8(max(0.0, ordered - state["delivered"]))
        state["fully_delivered"] = bool(
            ordered > 0 and all(delivered_by_line.get(line.get("id"), 0.0)
                                + 0.000001 >= parse_number(line.get("qty"))
                                for line in lines))
        state["fully_invoiced"] = bool(
            state["has_invoice"] and ordered > 0
            and all(invoiced_by_line.get(line.get("id"), 0.0) + 0.000001
                    >= parse_number(line.get("qty")) for line in lines))
        return state

    def repair_document_links(self):
        """Reconstitue les liens et scellements des dossiers anciens/importes.

        Appelee au chargement. Elle ne supprime rien et ne modifie ni les
        quantites commandees ni les montants : elle complete les identifiants
        d'origine manquants, remplit les quantites deja livrees/facturees
        lorsqu'elles sont vides, puis scelle les commandes reellement terminees.
        """
        changed = False
        index = self._children_index()
        for doc in self.documents:
            parent = self.resolve_origin(doc)
            if parent and not doc.get("origin_id"):
                doc["origin_id"] = parent.get("id", "")
                changed = True
            if parent and int(doc.get("type", 0) or 0) not in NON_TRANSFORM_CHILD_TYPES:
                links = parent.setdefault("transformed_to_ids", [])
                if doc.get("id") and doc.get("id") not in links:
                    links.append(doc.get("id"))
                    changed = True
                if not parent.get("transformed_to_id"):
                    parent["transformed_to_id"] = doc.get("id", "")
                    parent["transformed_to_type"] = int(doc.get("type", 0) or 0)
                    parent["transformed_to_number"] = doc.get("number", "")
                    changed = True
        for doc in self.documents:
            typ = int(doc.get("type", 0) or 0)
            children = index.get(doc.get("id"), [])
            if typ in (4, 21):
                state = self.order_delivery_state(doc)
                if not any(parse_number(line.get("delivered_qty")) > 0
                           for line in doc.get("lines", [])):
                    for line in doc.get("lines", []):
                        delivered = state["delivered_by_line"].get(line.get("id"), 0.0)
                        if delivered > 0:
                            line["delivered_qty"] = round8(delivered)
                            changed = True
                if not any(parse_number(line.get("invoiced_qty")) > 0
                           for line in doc.get("lines", [])):
                    for line in doc.get("lines", []):
                        invoiced = state["invoiced_by_line"].get(line.get("id"), 0.0)
                        if invoiced > 0:
                            line["invoiced_qty"] = round8(invoiced)
                            changed = True
                progress_invoice = any(int(child.get("type", 0) or 0) == 7
                                       for child in children)
                should_seal = bool(
                    state["fully_delivered"]
                    or (progress_invoice and doc.get("fully_progressed"))
                    # Liens dont la pièce a disparu : on garde le scellement
                    # historique. Un BL ou une facture partielle encore
                    # présente ne suffit pas : la commande doit rester ouverte
                    # à son reliquat.
                    or (doc.get("transformed_to_ids") and not children))
                if should_seal and not doc.get("transfer_sealed"):
                    doc["transfer_sealed"] = True
                    changed = True
                if doc.get("transfer_sealed"):
                    if int(doc.get("state", 0) or 0) == 0:
                        doc["state"] = 3
                    if not doc.get("partially_delivered") and not state["fully_delivered"]:
                        doc["partially_delivered"] = True
                        changed = True
            elif typ in (1, 3, 5, 10, 20):
                if children and not doc.get("transfer_sealed"):
                    doc["transfer_sealed"] = True
                    changed = True
                if doc.get("transfer_sealed") and int(doc.get("state", 0) or 0) == 0:
                    doc["state"] = 3
            elif typ in (6, 22):
                if children or doc.get("invoiced"):
                    doc["invoiced"] = True
                    if not doc.get("transfer_sealed"):
                        doc["transfer_sealed"] = True
                        changed = True
                    if int(doc.get("state", 0) or 0) == 0:
                        doc["state"] = 3
            elif typ in (2, 7, 23, 25):
                if any(int(child.get("type", 0) or 0) in (9, 11, 24, 26)
                       for child in children):
                    if not doc.get("transfer_sealed"):
                        doc["transfer_sealed"] = True
                        changed = True
        return changed

    # -- documents qualite -------------------------------------------------
    def quality_docs(self, kind=None):
        """Rapports d'étonnement et notes d'opportunité, du plus récent au plus ancien."""
        docs = [d for d in self.data.get("quality_docs", [])
                if isinstance(d, dict) and (not kind or d.get("kind") == kind)]
        return sorted(docs, key=lambda d: (d.get("updated") or "",
                                           d.get("created") or ""), reverse=True)

    def quality_doc(self, doc_id):
        for d in self.data.get("quality_docs", []):
            if d.get("id") == doc_id:
                return d
        return None

    def _next_quality_id(self, kind):
        prefix = "QRAP" if kind == "rapport" else "QNOTE"
        best = 0
        for d in self.data.get("quality_docs", []):
            qid = str(d.get("id") or "")
            if qid.startswith(prefix) and qid[len(prefix):].isdigit():
                best = max(best, int(qid[len(prefix):]))
        return f"{prefix}{best + 1:03d}"

    def save_quality_doc(self, doc):
        """Enregistre un rapport ou une note et retient les coordonnées saisies."""
        import qualite
        clean = qualite.normalise_document(doc)
        if not clean.get("id"):
            clean["id"] = self._next_quality_id(clean["kind"])
        clean["updated"] = dt.datetime.now().isoformat(timespec="seconds")
        existing = self.quality_doc(clean["id"])
        if existing is None:
            self.data.setdefault("quality_docs", []).insert(0, clean)
        else:
            existing.clear()
            existing.update(clean)
            clean = existing
        quality = self.settings.setdefault("quality", {})
        for key in ("author", "author_role", "recipient", "recipient_role", "place"):
            if clean["fields"].get(key):
                quality[key] = clean["fields"][key]
        self.log("Document qualité enregistré",
                 f"{qualite.LABELS[clean['kind']]} — {clean['fields'].get('object', '')}",
                 clean["id"])
        self.save()
        return clean

    def delete_quality_doc(self, doc_id):
        doc = self.quality_doc(doc_id)
        if not doc:
            return False, "Document introuvable."
        self.data["quality_docs"].remove(doc)
        self.log("Document qualité supprimé", doc.get("fields", {}).get("object", ""), doc_id)
        self.save()
        return True, "Document supprimé."

    def clients(self, include_sleeping=False, prospects=True, include_archived=False):
        out = []
        for p in self.partners:
            if p.get("kind") != "customer":
                continue
            if p.get("archived") and not include_archived:
                continue
            if p.get("is_prospect") and not prospects:
                continue
            if int(p.get("active_state", 0)) != 0 and not include_sleeping:
                continue
            out.append(p)
        return sorted(out, key=lambda p: p.get("name", "").lower())

    def suppliers(self, include_sleeping=False, include_archived=False):
        out = [p for p in self.partners if p.get("kind") == "supplier"]
        if not include_archived:
            out = [p for p in out if not p.get("archived")]
        if not include_sleeping:
            out = [p for p in out if int(p.get("active_state", 0)) == 0]
        return sorted(out, key=lambda p: p.get("name", "").lower())

    def active_items(self, include_archived=False):
        """Articles proposés à la saisie : les fiches archivées en sont exclues."""
        return [it for it in self.items
                if include_archived or not it.get("archived")]

    def vat_rates(self):
        """Taux de TVA du dossier.

        Dans l'original les taux sont des données du dossier (entités Tax/Vat,
        EBP.Invoicing.Module.Entities.Tax.VatEntity 0x02001221 et VatHelper
        0x02000701), pas des constantes du programme. On garde les taux
        français usuels comme valeurs initiales, surchargeables dans les
        paramètres du dossier.
        """
        configured = self.settings.get("sales", {}).get("vat_rates")
        if configured:
            return [parse_number(rate) for rate in configured]
        return list(VAT_RATES)

    # -- numerotation ------------------------------------------------------
    def number_format(self, series: str) -> str:
        """Format du compteur d'une série, réglable dans les paramètres."""
        formats = (self.settings.get("numbering_formats") or {})
        fmt = str(formats.get(series) or "").strip()
        return fmt or NUMBERING_DEFAULT_FORMAT

    def format_number(self, series: str, counter: int, date=None,
                      prefix=None, suffix="") -> str:
        """Applique un format à jetons, sans jamais perdre le compteur.

        Jetons : ``{prefix}``, ``{year}``, ``{yy}``, ``{counter}`` et
        ``{suffix}``. ``{counter:04d}`` impose la longueur du compteur. Un
        format qui oublierait le compteur est complété par celui-ci, pour
        qu'aucun numéro ne puisse être dupliqué.
        """
        day = parse_date(date) or today()
        fmt = self.number_format(series)
        if "{counter" not in fmt:
            fmt = fmt.rstrip("-_. /") + "-{counter:04d}"
        values = {
            "prefix": str(prefix if prefix is not None else series),
            "suffix": str(suffix or ""),
            "year": f"{day.year:04d}",
            "yy": f"{day.year % 100:02d}",
            "counter": int(counter),
        }
        try:
            number = fmt.format(**values)
        except (KeyError, ValueError, IndexError):
            # Format incomplet ou jeton inconnu : on revient au format
            # historique, jamais à un numéro vide.
            number = f"{values['prefix']}{int(counter):0{NUMBER_DIGITS}d}"
        number = "".join(ch for ch in str(number) if ch not in "\r\n\t").strip()
        return number or f"{values['prefix']}{int(counter):0{NUMBER_DIGITS}d}"

    def preview_number(self, series: str, counter=None, date=None) -> str:
        index = (self._series_counter(series) + 1 if counter in (None, "")
                 else int(parse_number(counter)))
        return self.format_number(series, index, date=date)

    def _series_counter(self, series: str) -> int:
        """Compteur courant d'une série, sans remise à zéro annuelle.

        L'original stocke un NextId par type de document (DocumentNumbering*
        get_InvoiceNextId 0x06005EA3). Gestion Plus accepte en plus un format
        par type de pièce : le compteur est alors le dernier nombre du numéro
        (DEV-2027-0001 → 1, RDV001 → 1), quel que soit le séparateur.
        """
        best = 0
        for key, value in self.data.get("counters", {}).items():
            if key == series or key.startswith(series + "-"):
                try:
                    best = max(best, int(value or 0))
                except (TypeError, ValueError):
                    pass
        format_prefix = str(self.number_format(series).split("{")[0])
        for doc in self.data.get("documents", []):
            num = str(doc.get("number") or "")
            if not num:
                continue
            if num.startswith(series) and num[len(series):].isdigit():
                best = max(best, int(num[len(series):]))
                continue
            # Format personnalisé : on ne lit que les numéros qui commencent
            # par le texte fixe du format, puis on prend le dernier groupe de
            # chiffres. Cela évite de compter un numéro d'une autre série.
            probe = format_prefix.strip("-_. /")
            if probe and (num.startswith(probe) or num.startswith(series)):
                digits = re.findall(r"\d+", num)
                if digits:
                    best = max(best, int(digits[-1]))
        return best

    def next_temp_number(self, doc_type):
        # Numérotation temporaire globale : deux brouillons de types différents
        # ne doivent jamais porter le même numéro provisoire. Le numéro
        # définitif, lui, reste propre à la série (FA, BL, SIT…).
        counter = self._series_counter(TEMP_PREFIX) + 1
        self.data.setdefault("counters", {})[TEMP_PREFIX] = counter
        return f"{TEMP_PREFIX}{counter:0{NUMBER_DIGITS}d}"

    def assign_number(self, doc, final=True):
        doc_type = int(doc.get("type", 1))
        series = doc.get("series") or SERIES.get(doc_type, "XX")
        if final:
            counter = self._series_counter(series) + 1
            self.data["counters"][series] = counter
            number = self.format_number(series, counter, date=doc.get("date"),
                                        prefix=series,
                                        suffix=str(doc.get("number_suffix") or ""))
        else:
            counter = self._series_counter(TEMP_PREFIX) + 1
            self.data.setdefault("counters", {})[TEMP_PREFIX] = counter
            number = f"{TEMP_PREFIX}{counter:0{NUMBER_DIGITS}d}"
        if final:
            self.settings["numbering"][series] = max(int(self.settings["numbering"].get(series, 0)), counter)
        doc["series"] = series
        doc["number"] = number
        return number

    # -- totaux ------------------------------------------------------------
    def _line_ecotax_amount(self, doc, line, qty):
        """Éco-contribution d'une ligne : unité de l'article x quantité.

        Règles lues dans l'IL de l'original (EBP.Invoicing.Module 24.1) :
        - TradeDocumentLineEntityBase.SetEcotaxIdFromItem 0x0601230A copie
          l'éco-contribution unitaire de l'article sur la ligne ;
        - l'éco-contribution n'est pas facturée sur un acompte
          (TradeDocumentEntityBase.UpdateEcotaxesOnLines 0x06011FBD s'arrête
          sur IDepositDocument) ni pour une territorialité Export (2),
          Union européenne (3) ou Monaco (CanInvoiceEcotax 0x0601230F) ;
        - une ligne dont l'article n'a pas d'éco-contribution est mise à zéro
          (SetAllEcotaxesFromItem 0x0601230B).
        """
        if not doc:
            return 0.0
        if int(doc.get("type", 0) or 0) in (10, 11):
            return 0.0
        partner = self.partner(doc.get("partner_id"))
        if not partner:
            return 0.0
        if _text(partner.get("territoriality")) in (
                "Union européenne", "Export", "Monaco"):
            return 0.0
        unit = round_amount(line.get("ecotax_unit"))
        if not unit:
            return 0.0
        return round_amount(unit * parse_number(qty))

    def recalc(self, doc):
        """Recalcule les totaux selon les règles relevées dans l'original.

        Preuves IL (EBP.Invoicing.Module.dll 24.1.9790.0) :
        - PricesCalculateHelper.CalculateAmounts 0x06006F03 / RVA 0x305518 :
          prix net = prix de base x (1 - remise ligne/100), puis les taux
          parents et la remise de pied s'appliquent chacun en facteur
          (1 - taux/100) : les remises se cumulent en cascade, pas en somme.
          La remise financière est un facteur distinct.
        - PricesCalculateHelper.GetDocumentLineDiscountRates 0x06006F02 /
          RVA 0x3052B8 : trois taux (remise de pied de document, remise
          totale du parent, remise unitaire du parent), le taux de pied étant
          ignoré si la ligne est ExcludedFromFooterDiscount.
        - PricesCalculateHelper.DoCalculateBaseNetAmountVatExcluded
          0x06006F06 / RVA 0x306A9C : montant HT = quantité x prix net HT.
        - CalculatePriceAmount 0x06006F08 : conversion HT/TTC avec
          (1 + taux TVA/100) et précision interne de 8 décimales.
        Le prix net unitaire est arrondi à la précision du membre prix (5, ou 8
        si RoundNetPriceVatExcluded est faux) avant d'être multiplié par la
        quantité ; le reste du calcul va jusqu'aux groupes de TVA et aux totaux,
        arrondis à la précision du dossier (3 décimales).
        """
        lines = doc.get("lines", [])
        # RoundNetPriceVatExcluded (défaut vrai, 0x060062A4 IL_169A) : le prix
        # net unitaire HT est arrondi à 5 décimales avant d'être multiplié par
        # la quantité ; s'il est faux, il garde 8 décimales
        # (PriceMemberNeedToBeWithFullDecimals 0x060122D7).
        net_decimals = net_price_decimals(self.settings)
        subtotal_raw = 0.0
        footer_base_raw = 0.0
        gross_base_raw = 0.0
        cost = 0.0
        # Les valeurs nécessaires au détail du pied sont conservées ensemble :
        # le calcul des totaux reste celui d'EBP, le détail ne fait que lire
        # les mêmes nombres (CalculateDiscountsDetail 0x06006F0C / RVA 0x30A270).
        prepared = []
        for line in lines:
            qty = parse_number(line.get("qty"))
            pu = parse_number(line.get("pu_ht"))
            discount = parse_number(line.get("discount"))
            # 1) prix net de ligne : remise ligne en cascade (facteur), puis
            #    arrondi du prix net unitaire à la précision du membre (5 ou 8
            #    décimales selon RoundNetPriceVatExcluded). Le montant de ligne
            #    est ensuite quantité x prix net, arrondi à 3 décimales.
            base_amount = round_amount(round8(qty * pu))
            net_price = net_unit_price(pu, discount, net_decimals)
            line["net_price_ht"] = net_price
            amount_raw = round8(qty * net_price)
            line_amount = round_amount(amount_raw)
            line["base_amount_ht"] = base_amount
            line["amount_ht"] = line_amount
            line["line_discount_amount"] = round_amount(max(0.0, base_amount - line_amount))
            # La ventilation analytique automatique suit le nouveau montant.
            self.sync_line_analytical_allocations(line)
            # Part « main d'œuvre » de la ligne, plafonnée au montant facturé.
            # Elle suit la remise de ligne, puis la remise de pied ci-dessous.
            labor_unit = parse_number(line.get("labor_unit"))
            line_labor_raw = min(line_amount, max(0.0, round8(
                qty * labor_unit * (1 - discount / 100.0))))
            line["labor_ht"] = round_amount(line_labor_raw)
            subtotal_raw += line_amount
            gross_base_raw += base_amount
            if not line.get("exclude_footer"):
                footer_base_raw += line_amount
            item = self.item(line.get("item_id"))
            unit_cost = parse_number(line.get("cost"))
            if not unit_cost and item:
                unit_cost = item_unit_cost(item)
            cost += qty * unit_cost
            prepared.append({
                "line": line,
                "qty": qty,
                "pu": pu,
                "discount": discount,
                "base_amount": base_amount,
                "amount": line_amount,
                "amount_raw": amount_raw,
                "exclude_footer": bool(line.get("exclude_footer")),
                "exclude_finance": bool(line.get("exclude_finance")),
                "vat_rate": 0.0 if formation_vat(doc) else parse_number(line.get("vat_rate")),
                "labor_ht": parse_number(line.get("labor_ht")),
            })

        # 2) remise de pied de document : un taux appliqué à chaque ligne
        #    non exclue (équivalent à une répartition au prorata, mais sans
        #    arrondi intermédiaire).
        footer_rate = parse_number(doc.get("discount_rate"))
        footer_discount = round_amount(round8(footer_base_raw * footer_rate / 100.0))
        net_after_footer_raw = round_amount(subtotal_raw - footer_discount)

        # 3) escompte financier : calculé sur le net après remise de pied,
        #    ligne par ligne (une ligne exclue du pied ne supporte pas cette
        #    remise). Règle IL : RecalculDueAmount(bool,bool) 0x0601209A /
        #    RVA 0x86006C déduit BaseFinancialDiscountAmount de la base HT
        #    (IL_0E8D–0x0F65), puis assoit la TVA sur ce net financier. Il est
        #    donc déduit du net à payer, contrairement à l'ancienne lecture.
        financial_rate = parse_number(doc.get("financial_discount_rate"))
        finance_after_footer_raw = 0.0

        shipping = round_amount(doc.get("shipping_ht"))
        # Éco-contribution : deux régimes cohabitent.
        # - pièces créées par cette version : la ligne porte l'unité reprise de
        #   l'article et le montant est unité x quantité, agrégé par taux de TVA
        #   (TradeDocumentEntityBase.SetEcotaxAmountsByVatRate 0x06012089) ;
        # - pièces antérieures ou importées : le montant d'en-tête déjà
        #   enregistré est seul utilisé, sans recalcul (drapeau à faux).
        use_ecotax_lines = bool(doc.get("ecotax_from_lines"))
        ecotax_in_total = bool(
            self.settings.get("vat", {}).get("include_ecotax_in_total", True))
        manual_ecotax = round_amount(doc.get("ecotax_ht"))
        line_ecotax_raw = 0.0

        # 4) TVA par taux sur des bases non arrondies ; le taux est une
        #    donnée du dossier (Tax/Vat), jamais une constante du programme.
        #    Chaque groupe porte aussi sa base avant remise de pied et la
        #    quote-part de remise, pour le tableau de TVA du pied.
        vat_groups = {}
        labor_net_raw = 0.0
        discount_lines = []
        for index, info in enumerate(prepared, 1):
            line = info["line"]
            amount_raw = info["amount_raw"]
            net_raw = info["amount"]
            line_labor = info["labor_ht"]
            if not info["exclude_footer"]:
                net_raw = round_amount(round8(amount_raw * (1 - footer_rate / 100.0)))
                line_labor = round_amount(round8(line_labor * (1 - footer_rate / 100.0)))
            net_raw = max(0.0, net_raw)
            line["net_ht"] = net_raw
            labor_net_raw += line_labor
            if not info["exclude_finance"]:
                finance_after_footer_raw += net_raw
            # Taux total réellement appliqué à la ligne : remise ligne puis
            # remise de pied, en facteurs (jamais en somme).
            total_rate = (1.0 - (1.0 - info["discount"] / 100.0)
                          * (1.0 - (footer_rate / 100.0
                                    if not info["exclude_footer"] else 0.0))) * 100.0
            total_discount = round_amount(max(0.0, info["base_amount"] - net_raw))
            line_finance_raw = (net_raw * financial_rate / 100.0
                                if not info["exclude_finance"] else 0.0)
            line_finance = (round_amount(round8(line_finance_raw))
                            if not info["exclude_finance"] else 0.0)
            line["net_financial_ht"] = round_amount(max(0.0, net_raw - line_finance))
            line["total_discount_rate"] = round(total_rate, 4)
            line["total_discount_amount"] = total_discount
            line["financial_discount_amount"] = line_finance
            discount_lines.append({
                "index": index,
                "line_id": line.get("id", ""),
                "item_id": line.get("item_id", ""),
                "caption": line.get("caption", ""),
                "qty": info["qty"],
                "unit": line.get("unit", ""),
                "pu_ht": info["pu"],
                "base_amount_ht": info["base_amount"],
                "discount_rate": info["discount"],
                "line_discount_amount": line.get("line_discount_amount", 0.0),
                "footer_rate": footer_rate if not info["exclude_footer"] else 0.0,
                "total_discount_rate": line["total_discount_rate"],
                "total_discount_amount": total_discount,
                "financial_discount_amount": line_finance,
                "net_ht": net_raw,
                "net_financial_ht": line["net_financial_ht"],
                "vat_rate": info["vat_rate"],
                "exclude_footer": info["exclude_footer"],
                "exclude_finance": info["exclude_finance"],
            })
            rate = info["vat_rate"]
            key = f"{rate:.1f}"
            vat_groups.setdefault(key, {
                "rate": rate, "base_raw": 0.0, "base_before_raw": 0.0,
                "footer_discount_raw": 0.0, "line_discount_raw": 0.0,
                "financial_raw": 0.0, "base": 0.0, "vat": 0.0,
            })
            group = vat_groups[key]
            # La TVA est assise sur le net financier, comme
            # BaseAmountWithFinancialDiscount dans RecalculDueAmount : la
            # ligne non exclue porte son escompte dans le groupe de son taux.
            group["base_raw"] += net_raw - line_finance_raw
            group["base_before_raw"] += info["amount"]
            group["footer_discount_raw"] += info["amount"] - net_raw
            group["line_discount_raw"] += line.get("line_discount_amount", 0.0)
            group["financial_raw"] += line_finance_raw
            # Éco-contribution de la ligne : unité x quantité, jamais remisée,
            # portée dans le groupe de TVA de son propre taux.
            line_ecotax = (self._line_ecotax_amount(doc, line, info["qty"])
                           if use_ecotax_lines else 0.0)
            line["ecotax_ht"] = line_ecotax
            line_ecotax_raw += line_ecotax
            if line_ecotax and ecotax_in_total:
                group["base_raw"] += line_ecotax
                group["base_before_raw"] += line_ecotax

        # 3 bis) escompte financier : il est déduit du net commercial, donc du
        # net à payer. Preuve IL : RecalculDueAmount(bool,bool) 0x0601209A /
        # RVA 0x86006C pose BaseAmountWithFinancialDiscount =
        # BaseAmountVatExcludedWithDiscountAndShippingWithoutEcotax −
        # BaseFinancialDiscountAmount (IL_0F11–0F65), puis BaseAmountVatIncluded
        # à partir de ce net financier (IL_1A81–1A91) et enfin TotalDueAmount =
        # AmountVatIncluded − acomptes (IL_203D–2158). Il ne porte que sur les
        # lignes non exclues de l'escompte ; le port et l'éco-contribution ne
        # sont pas remisés par ce taux dans la reconstruction.
        financial_discount = round_amount(
            max(0.0, finance_after_footer_raw * financial_rate / 100.0))

        ship_rate = parse_number(doc.get("shipping_vat_rate",
                                         self.settings["sales"].get("shipping_vat_rate", 20)))
        if formation_vat(doc):
            ship_rate = 0.0
        if shipping:
            key = f"{ship_rate:.1f}"
            vat_groups.setdefault(key, {
                "rate": ship_rate, "base_raw": 0.0, "base_before_raw": 0.0,
                "footer_discount_raw": 0.0, "line_discount_raw": 0.0,
                "financial_raw": 0.0, "base": 0.0, "vat": 0.0,
            })
            vat_groups[key]["base_raw"] += shipping
            vat_groups[key]["base_before_raw"] += shipping
        if use_ecotax_lines:
            ecotax = round_amount(line_ecotax_raw)
            # Le champ d'en-tête reste le montant de la pièce, comme
            # SaleDocument.EcotaxAmountVatExcluded ; il suit les lignes.
            doc["ecotax_ht"] = ecotax
        else:
            ecotax = manual_ecotax
        # Éco-contribution d'en-tête (pièce importée) : un seul taux, comme
        # avant. Les pièces calculées ligne à ligne passent par leur groupe.
        if ecotax and not use_ecotax_lines and ecotax_in_total:
            eco_rate = 0.0 if formation_vat(doc) else parse_number(doc.get("ecotax_vat_rate", 20.0))
            key = f"{eco_rate:.1f}"
            vat_groups.setdefault(key, {
                "rate": eco_rate, "base_raw": 0.0, "base_before_raw": 0.0,
                "footer_discount_raw": 0.0, "line_discount_raw": 0.0,
                "financial_raw": 0.0, "base": 0.0, "vat": 0.0,
            })
            vat_groups[key]["base_raw"] += ecotax
            vat_groups[key]["base_before_raw"] += ecotax

        # Chaîne du net à payer, dans l'ordre de l'original :
        # net commercial = net après remises ligne et remise de pied ;
        # net financier = net commercial moins l'escompte ;
        # frais accessoires = port HT et éco-contribution incluse au total ;
        # total HT = net financier + frais accessoires.
        net_commercial = round_amount(net_after_footer_raw)
        net_financier = round_amount(net_commercial - financial_discount)
        ecotax_in_due = ecotax if ecotax_in_total else 0.0
        accessories_ht = round_amount(shipping + ecotax_in_due)
        amount_ht = round_amount(net_financier + accessories_ht)

        for group in vat_groups.values():
            group["base"] = round_amount(group["base_raw"])
            group["footer_discount"] = round_amount(group.pop("footer_discount_raw", 0.0))
            group["line_discount"] = round_amount(group.pop("line_discount_raw", 0.0))
            group["financial_discount"] = round_amount(group.pop("financial_raw", 0.0))
            group["base_before_discount"] = round_amount(
                group["base"] + group["footer_discount"] + group["financial_discount"])
            group["vat"] = round_amount(group["base"] * group["rate"] / 100.0)
            group["ttc"] = round_amount(group["base"] + group["vat"])
            group.pop("base_raw", None)
            group.pop("base_before_raw", None)
        # Le total HT publié fait foi : la somme des bases de TVA doit lui être
        # égale au centime près. L'écart d'arrondi éventuel va au taux le plus
        # fort, qui est aussi celui dont la base absorbe le plus de montant.
        if vat_groups:
            total_bases = round_amount(sum(g["base"] for g in vat_groups.values()))
            residual = round_amount(amount_ht - total_bases)
            if abs(residual) >= 0.0005:
                target = max(vat_groups.values(), key=lambda g: abs(g.get("base", 0.0)))
                target["base"] = round_amount(target["base"] + residual)
                target["base_before_discount"] = round_amount(
                    target["base_before_discount"] + residual)
                target["vat"] = round_amount(target["base"] * target["rate"] / 100.0)
                target["ttc"] = round_amount(target["base"] + target["vat"])
        vat = round_amount(sum(g["vat"] for g in vat_groups.values()))
        # Régime de TVA porté par la pièce. En autoliquidation BTP (283-2 du
        # CGI), le vendeur ne facture aucune TVA : le total dû est le HT et la
        # TVA, calculée pour information, est autoliquidée par le preneur. En
        # franchise 293 B, aucune TVA n'est facturée non plus. La mention 293 B
        # ne doit jamais être imprimée sur une pièce BTP.
        vat_regime = str(doc.get("vat_regime") or VAT_REGIME_DEFAULT).strip()
        if vat_regime not in VAT_REGIMES:
            vat_regime = VAT_REGIME_DEFAULT
        reverse_charge_vat = 0.0
        if vat_regime in ("Autoliquidation BTP", "Franchise en base 293 B"):
            # Seul le BTP est autoliquidé par le preneur. La franchise 293 B
            # n'ouvre aucune TVA à autoliquider.
            reverse_charge_vat = vat if vat_regime == "Autoliquidation BTP" else 0.0
            for group in vat_groups.values():
                group["vat_before_regime"] = group.get("vat", 0.0)
                group["vat"] = 0.0
                group["ttc"] = group.get("base", 0.0)
            vat = 0.0
        amount_ttc = round_amount(amount_ht + vat)
        line_discount_total = round_amount(max(0.0, gross_base_raw - subtotal_raw))
        total_discount = round_amount(line_discount_total + footer_discount)

        deposit = 0.0
        for dep_id in doc.get("deposit_ids", []):
            dep = self.doc(dep_id)
            if dep and dep.get("validation_state"):
                dep_tot = self.recalc(dep)
                deposit += dep_tot["net_to_pay"]
        if doc.get("deposit_amount") and not doc.get("deposit_ids"):
            deposit = parse_number(doc.get("deposit_amount"))
        deposit = round_amount(deposit)
        net = round_amount(amount_ttc - deposit)
        margin = round_amount(net_financier - cost)

        # Détail conditionnel du net à payer : seules les étapes réellement
        # présentes sont ajoutées. Une pièce sans remise ni escompte n'affiche
        # donc que Total HT, TVA, Total TTC et Net à payer ; une pièce avec
        # escompte montre net commercial puis net financier ; le port et
        # l'éco-contribution forment le bloc « Frais accessoires ».
        breakdown = []

        def _breakdown_row(key, label, value, kind="line", level=0):
            breakdown.append({
                "key": key,
                "label": label,
                "value": round_amount(value) if value is not None else None,
                "kind": kind,
                "level": level,
            })

        has_commercial_discount = (line_discount_total > 0.0005
                                   or footer_discount > 0.0005)
        if has_commercial_discount:
            _breakdown_row("base_before_discount", "Base HT avant remises",
                           gross_base_raw, "base")
            if line_discount_total > 0.0005:
                _breakdown_row(
                    "line_discount_total",
                    f"Remises ligne ({int(sum(1 for row in discount_lines if parse_number(row.get('line_discount_amount')) > 0.0005))})",
                    -line_discount_total, "deduction")
            if line_discount_total > 0.0005 and footer_discount > 0.0005:
                _breakdown_row("net_commercial_before_footer",
                               "Net commercial avant remise en pied",
                               subtotal_raw, "subtotal")
            if footer_discount > 0.0005:
                _breakdown_row(
                    "footer_discount",
                    "Remise en pied " + pct_text(footer_rate) + " %",
                    -footer_discount, "deduction")
            _breakdown_row("net_commercial", "Net commercial HT",
                           net_commercial, "subtotal")
        elif financial_discount > 0.0005:
            # Pas de remise commerciale, mais un escompte : le net commercial
            # reste le point de départ explicite du net financier.
            _breakdown_row("net_commercial", "Net commercial HT",
                           net_commercial, "subtotal")

        if financial_discount > 0.0005:
            _breakdown_row(
                "financial_discount",
                "Escompte financier " + pct_text(financial_rate) + " %",
                -financial_discount, "deduction")
            _breakdown_row("net_financier", "Net financier HT",
                           net_financier, "subtotal")

        accessories = []
        if shipping > 0.0005:
            accessories.append(("shipping", "Port HT", shipping))
        if ecotax_in_due > 0.0005:
            accessories.append(("ecotax", "Éco-contribution HT", ecotax_in_due))
        if accessories:
            breakdown.append({
                "key": "accessories", "label": "Frais accessoires",
                "value": None, "kind": "section", "level": 0,
            })
            for key, label, value in accessories:
                _breakdown_row(key, label, value, "addition", 1)

        _breakdown_row("amount_ht", "Total HT", amount_ht, "subtotal")
        if vat_groups:
            _breakdown_row("vat", "TVA", vat, "addition")
        _breakdown_row("amount_ttc", "Total TTC", amount_ttc, "subtotal")
        if vat_regime == "Autoliquidation BTP":
            _breakdown_row("reverse_charge_vat",
                           "TVA à autoliquider par le preneur (information)",
                           reverse_charge_vat, "addition")
            if (doc.get("flow") or ("purchase" if int(doc.get("type", 0)) >= 20
                                    else "sale")) == "purchase":
                _breakdown_row("payable_supplier",
                               "Montant à payer au fournisseur",
                               amount_ttc, "total")
        if deposit > 0.0005:
            _breakdown_row("deposit", "Acomptes déduits", -deposit, "deduction")
        _breakdown_row("net_to_pay", "Net à payer", net, "total")

        doc["totals"] = {
            "subtotal": round_amount(subtotal_raw),
            # Détail du pied de document : la base brute, la somme des remises
            # de ligne, la remise de pied, l'escompte déduit et le total
            # réellement déduit. Les totaux ci-dessus gardent exactement leur
            # valeur d'origine.
            "base_before_discount": round_amount(gross_base_raw),
            "line_discount_total": line_discount_total,
            "line_discount_count": sum(
                1 for row in discount_lines
                if parse_number(row.get("line_discount_amount")) > 0.0005),
            "total_discount": total_discount,
            "discount_lines": discount_lines,
            "footer_discount": footer_discount,
            "financial_discount": financial_discount,
            "net_commercial": net_commercial,
            "net_financier": net_financier,
            "accessories_ht": accessories_ht,
            "shipping": shipping,
            "ecotax": ecotax,
            "amount_ht": amount_ht,
            "breakdown": breakdown,
            "labor_ht": round_amount(labor_net_raw),
            "vat": vat,
            "vat_regime": vat_regime,
            "reverse_charge_vat": round_amount(reverse_charge_vat),
            "payable_supplier": round_amount(amount_ttc),
            "amount_ttc": amount_ttc,
            "deposit": deposit,
            "net_to_pay": net,
            "cost": round_amount(cost),
            "margin": margin,
            "vat_groups": sorted(vat_groups.values(), key=lambda g: -g["rate"]),
        }

        remaining = 0.0
        for line in lines:
            if is_order(doc.get("type")):
                rem_qty = max(0.0, parse_number(line.get("qty")) - parse_number(line.get("delivered_qty")))
                net_price = parse_number(line.get("net_price_ht"))
                if not net_price:
                    net_price = net_unit_price(line.get("pu_ht"), line.get("discount"),
                                               net_decimals)
                remaining += rem_qty * net_price
        # Reste à livrer exprimé TTC, avec le taux moyen réel du document.
        vat_ratio = (amount_ttc / amount_ht) if amount_ht else 1.0
        doc["remaining_to_deliver"] = round_amount(remaining * vat_ratio)
        return doc["totals"]

    def document_total(self, doc):
        return doc.get("totals") or self.recalc(doc)

    # -- partenaires -------------------------------------------------------
    def save_partner(self, payload, partner_id=None):
        code = str(payload.get("id", "")).strip().upper()
        name = str(payload.get("name", "")).strip()
        kind = payload.get("kind", "customer")
        if not code:
            return False, "Le code tiers est obligatoire.", partner_id
        if not name:
            return False, "Le nom ou la raison sociale est obligatoire.", partner_id
        existing = self.partner(partner_id or code)
        created = existing is None
        previous_family_id = str((existing or {}).get("family_id") or "")
        previous_family_name = str((existing or {}).get("family") or "")
        was_prospect = bool(existing.get("is_prospect")) if existing else False
        for p in self.partners:
            if p["id"] == code and (existing is None or p["id"] != existing["id"]):
                return False, "Ce code tiers existe déjà.", partner_id
        siret = "".join(ch for ch in str(payload.get("siret", "")) if ch.isdigit())
        # « Client particulier » : la fiche est dispensée des contrôles SIRET
        # (longueur et clé de Luhn), car un particulier n'en possède pas. Le
        # numéro éventuellement saisi reste conservé tel quel, sans blocage.
        private_individual = (
            as_bool(payload.get("is_private_individual"))
            if "is_private_individual" in payload
            else is_private_individual(existing or {}))
        private_individual = bool(private_individual and kind == "customer")
        # Dossier Éducation : le SIRET reste affiché et contrôlé à titre
        # pédagogique, mais il ne doit jamais empêcher d'enregistrer une fiche.
        if siret and not education_enabled(self) and not private_individual:
            # Le pays de la fiche décide du contrôle, comme Utils.CheckSiret
            # 0x06000038 : FR 14 chiffres, ES 9, MA/CI et pays hors périmètre
            # sans contrôle. Le pays saisi dans le formulaire prime.
            siret_context = dict(existing or {})
            for key in ("country", "territoriality"):
                if key in payload:
                    siret_context[key] = payload.get(key)
            problem = siret_problem(siret, siret_context)
            if problem:
                return False, problem, partner_id
        linked_clean = None
        if "linked_items" in payload:
            if kind == "customer":
                linked_clean, linked_error = self.validated_linked_items(
                    payload.get("linked_items") or [])
                if linked_error:
                    return False, linked_error, partner_id
            else:
                linked_clean = []
        if existing is None:
            existing = {
                "id": code, "kind": kind, "is_prospect": bool(payload.get("is_prospect", False)),
                "active_state": 0, "contacts": [], "delivery_addresses": [],
                "linked_items": [], "created": today().isoformat(),
                "check_exceed_commitment_date": False,
                "due_commitments_x_days": DUE_COMMITMENTS_X_DAYS_DEFAULT,
            }
            self.partners.append(existing)
        old_code = existing["id"]
        previous_partner = dict(existing)
        existing.update(payload)
        existing["id"] = code
        existing["kind"] = kind
        existing["name"] = name
        existing["siret"] = siret
        existing["is_private_individual"] = bool(private_individual)
        # Jour du mois (Third.PaymentDate) : stocké en entier 1..31, 0 sinon.
        existing["payment_day"] = normalise_payment_day(existing.get("payment_day"))
        # Reprend la typologie d'EBP : 2 = personne physique, 0 = société.
        existing["customer_typology"] = 2 if private_individual else 0
        # Articles liés : possibilité offerte sur une fiche client, jamais une
        # obligation. Une liste absente du formulaire conserve la liaison
        # existante ; une fiche fournisseur n'en porte pas.
        if linked_clean is not None:
            existing["linked_items"] = linked_clean
        else:
            existing.setdefault("linked_items", [])
        existing["siren"] = siret[:9] if len(siret) >= 9 else str(payload.get("siren", ""))
        if not existing.get("vat_number") and len(siret) >= 9:
            existing["vat_number"] = vat_from_siren(siret[:9])
        existing["updated"] = today().isoformat()
        # Famille de tiers : comme ThirdEntityBase.LoadFamilyInfos, les
        # réglages de la famille remplacent ceux de la fiche quand la famille
        # est choisie ou change. Choisir « Aucune famille » détache la fiche
        # sans toucher à ses conditions.
        requested_family_id = str(payload.get("family_id") or "").strip()
        requested_family_name = str(payload.get("family") or "").strip()
        family_specified = "family" in payload or "family_id" in payload
        if family_specified:
            family = (self.partner_family(requested_family_id) if requested_family_id
                      else self.partner_family_by_name(requested_family_name, kind))
        else:
            family = (self.partner_family(previous_family_id) if previous_family_id
                      else self.partner_family_by_name(previous_family_name, kind))
        if family and str(family.get("kind", "")) != str(kind):
            family = None
        family_changed = bool(
            family and family_specified
            and (created
                 or previous_family_id != str(family.get("id", ""))
                 or previous_family_name != str(family.get("name", ""))))
        if family:
            existing["family"] = str(family.get("name", "")).strip()
            existing["family_id"] = str(family.get("id", "")).strip()
            if family_changed and not payload.get("skip_family_apply"):
                apply_partner_family_to_partner(existing, family)
                self.log("Famille de tiers appliquée",
                         f"{existing['family']} · {code} - {name}", code)
        elif family_specified:
            existing["family"] = ""
            existing["family_id"] = ""
        # Compte auxiliaire : racine 411/401 + code du tiers (format {0}{1} de
        # AccountNumberHelper.GetFormat), 15 caractères par défaut. Il n'est
        # généré que si la fiche n'en porte pas déjà un : un compte repris de
        # la comptabilité n'est jamais écrasé.
        if not str(existing.get("account") or "").strip():
            existing["account"] = (DEFAULT_ACCOUNTS["customer_root"] if kind == "customer"
                                    else DEFAULT_ACCOUNTS["supplier_root"])
        if not str(existing.get("subsidiary") or "").strip():
            root = (DEFAULT_ACCOUNTS["customer_aux_root"] if kind == "customer"
                    else DEFAULT_ACCOUNTS["supplier_aux_root"])
            existing["subsidiary"] = partner_auxiliary_account(kind, code, root=root)
        # Codes de compte et compte auxiliaire toujours en majuscules (A-Z, 0-9),
        # comme AccountNumberHelper.GetAccountNumber de l'original.
        for account_key in ("account", "subsidiary"):
            existing[account_key] = _account_text(existing.get(account_key))[
                :THIRD_ACCOUNT_MAX_LENGTH]
        # Identifiants stables des contacts : les courriers Document désignent
        # le destinataire par cet identifiant, pas par sa position dans la liste.
        partner_contacts(existing)
        # Une condition de règlement explicite n'est conservée que si elle est
        # saisie sur la fiche. Sinon elle suit le délai et le mode du tiers.
        # Le délai (due_days) est la donnée que la personne renseigne : quand
        # il change, la condition doit être recalculée, même si la fiche
        # portait auparavant « 30 jours fin de mois ». Sans cela, passer de 30
        # à 45 jours laissait la condition à 30 et l'échéance des pièces ne
        # suivait pas la fiche client.
        explicit_term = str(payload.get("payment_term") or "").strip()
        if explicit_term:
            existing["payment_term"] = (explicit_term if explicit_term in self.configured_payment_terms()
                                        else normalise_payment_term(explicit_term) or explicit_term)
            existing.pop("payment_term_mode", None)
        elif ("payment_term" in payload and not explicit_term
              and payload.get("due_days") in ("", None)
              and (created or "due_days" in payload or existing.get("payment_term_mode")=="dossier")):
            existing["payment_term"] = ""
            existing["payment_term_mode"] = "dossier"
        else:
            if "due_days" in payload and payload["due_days"] not in ("",None):
                existing.pop("payment_term_mode", None)
            previous_days = int(parse_number(previous_partner.get("due_days"), 30))
            current_days = int(parse_number(existing.get("due_days"), 30))
            previous_mode = str(previous_partner.get("settlement_mode") or "")
            current_mode = str(existing.get("settlement_mode") or "")
            if (created or not existing.get("payment_term")
                    or current_days != previous_days
                    or current_mode != previous_mode):
                previous_term = existing.get("payment_term", "")
                existing["payment_term"] = ""
                existing["payment_term"] = payment_term_for_partner(existing)
                if not existing.get("payment_term"):
                    existing["payment_term"] = previous_term
        converted = False
        if was_prospect and not existing.get("is_prospect"):
            existing["converted_at"] = dt.datetime.now().isoformat(timespec="seconds")
            existing["conversion_reason"] = "Conversion depuis la fiche tiers"
            self.log("Prospect converti en client", f"{code} - {name}", code)
            converted = True
        if old_code != code:
            for d in self.documents:
                if d.get("partner_id") == old_code:
                    d["partner_id"] = code
            for c in self.commitments:
                if c.get("partner_id") == old_code:
                    c["partner_id"] = code
            self._move_partner_attachments_folder(old_code, code)
        # Les pièces déjà créées suivent la fiche : les brouillons reprennent
        # ses conditions, toutes les pièces gardent son nom à jour.
        updated_docs = 0
        if not created:
            updated_docs = self._refresh_documents_from_partner(
                code, previous_partner)
        self.log("Tiers enregistré", f"{code} - {name}", code)
        self.save()
        message = (f"{name} est maintenant un client." if converted
                   else "Fiche enregistrée.")
        if updated_docs:
            message += f" {updated_docs} document(s) mis à jour."
        return True, message, code

    def convert_prospect(self, partner_id, reason="Conversion manuelle"):
        """Passe un prospect en client sans changer son code ni son historique."""
        p = self.partner(partner_id)
        if not p:
            return False, "Tiers introuvable."
        if p.get("kind") != "customer":
            return False, "Seul un prospect client peut être converti en client."
        if not p.get("is_prospect"):
            return False, f"{p.get('name', 'Ce tiers')} est déjà un client."
        p["is_prospect"] = False
        p["converted_at"] = dt.datetime.now().isoformat(timespec="seconds")
        p["conversion_reason"] = reason
        self.log("Prospect converti en client",
                 f"{p.get('id', '')} - {p.get('name', '')} · {reason}", p.get("id", ""))
        self.save()
        return True, f"Prospect converti en client : {p.get('name', '')}."

    def set_partner_status(self, partner_id, state):
        p = self.partner(partner_id)
        if not p:
            return False
        p["active_state"] = int(state)
        self.log("Changement de statut", f"{p['id']} → {status_label(state)}", p["id"])
        self.save()
        return True

    def partner_is_used(self, partner_id):
        """Vrai dès qu'une pièce, une échéance, un règlement ou un fichier cite le tiers."""
        if any(d.get("partner_id") == partner_id for d in self.documents):
            return True
        if any(c.get("partner_id") == partner_id for c in self.commitments):
            return True
        if any(s.get("partner_id") == partner_id for s in self.data.get("settlements", [])):
            return True
        # Une fiche qui porte des documents joints ne se supprime pas : elle
        # s'archive, sinon les fichiers deviendraient orphelins.
        if self.partner_attachments(partner_id):
            return True
        return False

    def archive_partner(self, partner_id, archived=True):
        """Archive une fiche sans toucher à son historique.

        L'archivage remplace la suppression dès que la fiche est mouvementée :
        elle sort des listes et des sélecteurs, mais reste consultable via
        « Afficher les archives » et peut être réactivée.
        """
        p = self.partner(partner_id)
        if not p:
            return False, "Tiers introuvable."
        p["archived"] = bool(archived)
        p["archived_at"] = (dt.datetime.now().isoformat(timespec="seconds")
                            if archived else "")
        self.log("Archivage tiers" if archived else "Désarchivage tiers",
                 f"{p.get('id', '')} - {p.get('name', '')}", p.get("id", ""))
        self.save()
        return True, (f"Fiche {p.get('name', '')} archivée." if archived
                      else f"Fiche {p.get('name', '')} réactivée.")

    def delete_partner(self, partner_id):
        p = self.partner(partner_id)
        if not p:
            return False, "Tiers introuvable."
        if self.partner_is_used(partner_id):
            return False, ("Ce tiers a des mouvements : sa suppression est refusée. "
                           "Archivez la fiche pour la retirer des listes sans perdre "
                           "son historique.")
        self.partners.remove(p)
        shutil.rmtree(self.partner_attachments_folder(p["id"]), ignore_errors=True)
        self.log("Suppression tiers", f"{p['id']} - {p['name']}", p["id"])
        self.save()
        return True, "Tiers supprimé."

    def delete_partners(self, partner_ids):
        """Supprime plusieurs tiers en un seul geste.

        Une fiche sans mouvement est supprimée ; une fiche utilisée par une
        pièce, une échéance, un règlement ou un fichier joint est archivée
        (la même règle que la suppression à l'unité), pour ne jamais perdre
        d'historique. Les identifiants sont traités une seule fois, dans
        l'ordre reçu.
        """
        ids = []
        for partner_id in partner_ids or []:
            text = str(partner_id or "").strip()
            if text and text not in ids:
                ids.append(text)
        deleted, archived, missing = [], [], []
        for partner_id in ids:
            partner = self.partner(partner_id)
            if partner is None:
                missing.append(partner_id)
                continue
            if self.partner_is_used(partner_id):
                partner["archived"] = True
                partner["archived_at"] = dt.datetime.now().isoformat(
                    timespec="seconds")
                archived.append(partner["id"])
                continue
            self.partners.remove(partner)
            shutil.rmtree(self.partner_attachments_folder(partner["id"]),
                          ignore_errors=True)
            deleted.append(partner["id"])
        if deleted or archived:
            self.log(
                "Suppression groupée de tiers",
                f"{len(deleted)} supprimé(s), {len(archived)} archivé(s) : "
                + ", ".join(deleted + archived))
            self.save()
        return {
            "deleted": len(deleted), "archived": len(archived),
            "missing": len(missing), "deleted_ids": deleted,
            "archived_ids": archived, "missing_ids": missing,
        }

    # -- planification -----------------------------------------------------
    @property
    def planning_slots(self):
        return self.data.setdefault("planning_slots", [])

    def planning_slot(self, slot_id):
        return next((s for s in self.planning_slots if s.get("id") == slot_id), None)

    # -- équipements des clients ------------------------------------------
    def equipment(self, equipment_id):
        return next((e for e in self.data.setdefault("equipments", [])
                     if str(e.get("id")) == str(equipment_id or "")), None)

    def client_equipments(self, client_id, include_inactive=True):
        rows = [e for e in self.data.setdefault("equipments", [])
                if str(e.get("client_id")) == str(client_id or "")]
        if not include_inactive:
            rows = [e for e in rows if e.get("active", True)]
        return sorted(rows, key=lambda e: (str(e.get("name") or "").lower(),
                                           str(e.get("serial") or "")))

    # -- garanties des équipements (EBP CustomerProductEntity) -------------
    def guarantee_types(self):
        """Types de garantie du dossier, avec les durées producteur/commercial."""
        settings = self.data.setdefault("settings", {})
        rows = settings.get("guarantee_types")
        if not isinstance(rows, list):
            rows = settings["guarantee_types"] = default_guarantee_types()
        return rows

    def guarantee_type(self, caption):
        key = str(caption or "").strip().casefold()
        if not key:
            return None
        return next((row for row in self.guarantee_types()
                     if str(row.get("caption") or "").strip().casefold() == key), None)

    def guarantee_type_duration(self, caption, coverage):
        """Durée d'une couverture pour un type de garantie.

        GuaranteeTypeEntity.get_TotalPartsDuration (0x06014ADC) : si la
        couverture est incluse dans la garantie producteur, la durée retenue
        est le maximum des durées producteur et commerciale ; sinon les deux
        durées s'additionnent.
        """
        row = self.guarantee_type(caption)
        if not row:
            return 0.0
        producer = parse_number((row.get("producer") or {}).get(coverage))
        commercial = parse_number((row.get("commercial") or {}).get(coverage))
        if row.get(f"{coverage}_in_producer"):
            return max(producer, commercial)
        return producer + commercial

    def equipment_guarantee_durations(self, equipment):
        """Durées cumulées du type de garantie et de son extension.

        CustomerProductEntity.get_TotalPartsDuration (0x060147D7) additionne le
        type principal et le type d'extension, chacun valant zéro s'il est vide.
        """
        equipment = equipment or {}
        result = {}
        for coverage, _label in GUARANTEE_COVERAGES:
            result[coverage] = round(
                self.guarantee_type_duration(
                    equipment.get("guarantee_type"), coverage)
                + self.guarantee_type_duration(
                    equipment.get("extension_guarantee_type"), coverage), 6)
        return result

    def add_decimal_months(self, day, months):
        """InvoicingHelper.AddDecimalMonth (0x0600752A / RVA 0x1430F00).

        Mois entiers par AddMonths, puis la fraction du mois est convertie en
        jours sur la longueur du mois d'arrivée, arrondie vers le bas.
        """
        day = parse_date(day) or today()
        months = parse_number(months)
        whole = int(math.floor(months))
        shifted = add_months(day, whole)
        days = int(math.floor(monthrange(shifted.year, shifted.month)[1]
                             * (months - whole)))
        return shifted + dt.timedelta(days=days)

    def initialize_equipment_guarantees(self, equipment, start_date=None):
        """Renseigne les débuts de garantie vides depuis les durées du type.

        CustomerProductEntity.InitializeGuaranteeStartDates (0x0601480B /
        RVA 0x198D370) : sans type ni extension, rien n'est fait ; sinon, pour
        pièces puis main d'œuvre puis déplacement, un début vide reçoit la date
        quand la durée totale de la couverture est supérieure à zéro. Les fins
        restent saisies par la personne : EBP ne les calcule pas ici.
        """
        if not (equipment or {}).get("guarantee_type") and not (
                equipment or {}).get("extension_guarantee_type"):
            return equipment
        start = parse_date(start_date) or today()
        durations = self.equipment_guarantee_durations(equipment)
        for coverage, _label in GUARANTEE_COVERAGES:
            if durations.get(coverage, 0) > 0 and not parse_date(
                    equipment.get(f"{coverage}_start")):
                equipment[f"{coverage}_start"] = start.isoformat()
        return equipment

    def equipment_coverage(self, equipment, on_date=None):
        """Couvertures actives d'un équipement à une date.

        CustomerProductEntity.CalculateCurrentlyGuarantee (0x06014804 /
        RVA 0x198D378) : une couverture est active quand son début est passé et
        que sa fin est vide ou postérieure au jour (fin exclusive). Le
        déplacement n'entre pas dans « actuellement garanti ». Un contrat
        d'entretien actif couvre pièces et main d'œuvre (début <= jour <= fin,
        fin incluse), ce qui reprend le statut 2 des contrats EBP.
        """
        equipment = equipment or {}
        day = parse_date(on_date) or today()
        if isinstance(equipment, str):
            equipment = self.equipment(equipment) or {}
        active = {}
        for coverage, _label in GUARANTEE_COVERAGES:
            start = parse_date(equipment.get(f"{coverage}_start"))
            end = parse_date(equipment.get(f"{coverage}_end"))
            active[coverage] = bool(start and start <= day
                                    and (end is None or end > day))
        contract_start = parse_date(equipment.get("contract_start"))
        contract_end = parse_date(equipment.get("contract_end"))
        contract = bool((contract_start or contract_end)
                        and (contract_start is None or contract_start <= day)
                        and (contract_end is None or contract_end >= day))
        covered = [label for coverage, label in GUARANTEE_COVERAGES[:2]
                   if active[coverage]]
        if contract:
            covered.append("Contrat")
        labels = [label for coverage, label in GUARANTEE_COVERAGES
                  if active[coverage]]
        if contract:
            labels.append("Contrat")
        return {
            "parts": active["parts"], "labour": active["labour"],
            "travel": active["travel"], "contract": contract,
            "guaranteed": bool(covered), "covered_labels": covered,
            "labels": labels, "date": day.isoformat(),
        }

    def equipment_coverage_label(self, equipment, on_date=None):
        """Phrase courte pour la fiche et la liste des équipements."""
        if isinstance(equipment, str):
            equipment = self.equipment(equipment) or {}
        coverage = self.equipment_coverage(equipment, on_date)
        if not coverage["guaranteed"]:
            return "Hors garantie"
        return "Sous garantie : " + ", ".join(coverage["covered_labels"])

    def save_equipment(self, payload, equipment_id=None):
        """Crée ou modifie une fiche d'équipement rattachée à un client."""
        existing = self.equipment(equipment_id) if equipment_id else None
        client_id = str(payload.get("client_id") or (existing or {}).get("client_id") or "").strip()
        client = self.partner(client_id)
        if not client or client.get("kind") != "customer":
            return False, "Sélectionnez le client propriétaire de l'équipement.", equipment_id
        name = str(payload.get("name") or (existing or {}).get("name") or "").strip()
        if not name:
            return False, "Le nom de l'équipement est obligatoire.", equipment_id
        serial = str(payload.get("serial") or (existing or {}).get("serial") or "").strip()
        if serial:
            for other in self.data.setdefault("equipments", []):
                if (other is not existing
                        and str(other.get("client_id")) == client_id
                        and str(other.get("serial") or "").strip().casefold()
                        == serial.casefold()):
                    return False, "Un équipement de ce client porte déjà ce numéro de série.", equipment_id
        now = dt.datetime.now().isoformat(timespec="seconds")
        if existing is None:
            numbers = [int(m.group(1)) for e in self.data["equipments"]
                       for m in [re.match(r"EQP(\d+)$", str(e.get("id") or ""))] if m]
            code = f"EQP{(max(numbers) if numbers else 0) + 1:04d}"
            existing = {"id": code, "client_id": client_id, "created": now,
                        "history": [
                            {"date": now, "user": "Administrateur",
                             "action": "Création", "detail": name}]}
            self.data["equipments"].append(existing)
        before = dict(existing)

        def kept(key, default=""):
            return payload[key] if key in payload else (existing or {}).get(key, default)

        existing.update({
            "client_id": client_id,
            "name": name,
            "category": str(payload.get("category") or (existing or {}).get("category") or "").strip(),
            "serial": serial,
            "site": str(payload.get("site") or (existing or {}).get("site") or "").strip(),
            "contract": str(payload.get("contract") or (existing or {}).get("contract") or "").strip(),
            "contract_start": str(kept("contract_start") or "").strip(),
            "contract_end": str(kept("contract_end") or "").strip(),
            "warranty_end": str(kept("warranty_end") or "").strip(),
            "guarantee_type": str(kept("guarantee_type") or "").strip(),
            "extension_guarantee_type": str(
                kept("extension_guarantee_type") or "").strip(),
            "notes": str(payload.get("notes") or "").strip(),
            "active": bool(payload.get("active", True)),
            "updated": now,
        })
        for coverage, _label in GUARANTEE_COVERAGES:
            for side in ("start", "end"):
                key = f"{coverage}_{side}"
                existing[key] = str(kept(key) or "").strip()
        # Un début de garantie vide est renseigné par le type choisi, à la date
        # du contrat ou du jour (CustomerProductEntity.InitializeGuaranteeStartDates).
        self.initialize_equipment_guarantees(
            existing, parse_date(existing.get("contract_start")) or today())
        if existing.get("parts_end") and "warranty_end" not in payload:
            existing["warranty_end"] = existing["parts_end"]
        changes = [key for key in ("name", "serial", "site", "contract",
                                   "contract_end", "guarantee_type",
                                   "extension_guarantee_type", "parts_end",
                                   "labour_end", "travel_end", "active")
                   if str(before.get(key)) != str(existing.get(key))]
        if changes:
            existing.setdefault("history", []).append({
                "date": now, "user": "Administrateur", "action": "Modification",
                "detail": ", ".join(changes)})
        self.log("Équipement enregistré",
                 f"{existing['id']} · {client.get('name', '')} · {name}", existing["id"])
        self.save()
        return True, "Équipement enregistré.", existing["id"]

    def delete_equipment(self, equipment_id):
        equipment = self.equipment(equipment_id)
        if not equipment:
            return False, "Équipement introuvable."
        linked = [s for s in self.planning_slots
                  if str(s.get("equipment_id")) == str(equipment_id)]
        if linked:
            equipment["active"] = False
            equipment["updated"] = dt.datetime.now().isoformat(timespec="seconds")
            equipment.setdefault("history", []).append({
                "date": equipment["updated"], "user": "Administrateur",
                "action": "Désactivation",
                "detail": f"{len(linked)} intervention(s) conservée(s)"})
            self.save()
            return True, ("Équipement désactivé : son historique d'interventions "
                          "est conservé.")
        self.data["equipments"].remove(equipment)
        self.log("Équipement supprimé", equipment.get("name", ""), equipment_id)
        self.save()
        return True, "Équipement supprimé."

    def equipment_interventions(self, equipment_id):
        """Historique des rendez-vous et événements liés à un équipement."""
        rows = []
        for slot in self.planning_slots:
            if str(slot.get("equipment_id")) != str(equipment_id):
                continue
            rows.append({
                "date": slot.get("date", ""), "start": slot.get("start", ""),
                "end": slot.get("end", ""), "number": slot.get("number", ""),
                "status": slot.get("status", ""),
                "client_id": slot.get("client_id", ""),
                "items": ", ".join((self.item(row.get("item_id")) or {}).get("caption")
                                   or row.get("item_id")
                                   for row in self.planning_items_for(slot)),
                "invoice_number": slot.get("invoice_number", ""),
                "source": "Planification",
            })
        equipment = self.equipment(equipment_id) or {}
        for entry in equipment.get("history", []):
            rows.append({
                "date": str(entry.get("date") or "")[:10],
                "start": "", "end": "", "number": "",
                "status": entry.get("action", ""),
                "client_id": equipment.get("client_id", ""),
                "items": entry.get("detail", ""),
                "invoice_number": "", "source": "Fiche équipement",
            })
        return sorted(rows, key=lambda row: str(row.get("date") or ""), reverse=True)

    def planning_time_minutes(self, value):
        """Convertit « 9h30 », « 09:30 » ou « 9:30 » en minutes depuis minuit."""
        text = str(value or "").strip().lower().replace("h", ":").replace(".", ":")
        if not text:
            return None
        parts = text.split(":")
        try:
            hour = int(parts[0])
            minute = int(parts[1]) if len(parts) > 1 and parts[1] else 0
        except (TypeError, ValueError):
            return None
        if hour == 24 and minute == 0:
            return 24 * 60
        if not 0 <= hour <= 23 or not 0 <= minute <= 59:
            return None
        return hour * 60 + minute

    def planning_clock(self, value):
        minutes = self.planning_time_minutes(value)
        if minutes is None:
            return ""
        return f"{minutes // 60:02d}:{minutes % 60:02d}"

    def planning_bounds(self, slot):
        """Bornes réelles du créneau, ou (None, None) si la saisie est incomplète."""
        day = parse_date((slot or {}).get("date"))
        start = self.planning_time_minutes((slot or {}).get("start"))
        end = self.planning_time_minutes((slot or {}).get("end"))
        if not day or start is None or end is None or end <= start:
            return None, None
        return (dt.datetime.combine(day, dt.time(start // 60, start % 60)),
                dt.datetime.combine(day, dt.time(min(end // 60, 23), end % 60)))

    def planning_duration_hours(self, slot):
        start = self.planning_time_minutes((slot or {}).get("start"))
        end = self.planning_time_minutes((slot or {}).get("end"))
        if start is None or end is None or end <= start:
            return 0.0
        return round2((end - start) / 60.0)

    @staticmethod
    def planning_calculated_amounts(quantity, unit_price, expected_hours,
                                    hourly_cost):
        """Montants calculés d'un créneau, comme ScheduleEventEntityBase.

        Trois membres sont calculés et en lecture seule dans l'original :

        - ``NetAmountVatExcluded = Quantity × SalePriceVatExcluded``
          (``UpdateNetAmountVatExcluded`` 0x060100C2 / RVA 0x74AB0C) ;
        - ``CostAmount = Quantity × HourlyCostPrice``
          (``UpdateCostAmount`` 0x060100C1 / RVA 0x74AA98) ;
        - ``PredictedCostAmount = ExpectedDuration.DurationInHours ×
          HourlyCostPrice`` (``UpdatePredicatedCostAmount`` 0x060100C0 /
          RVA 0x74AA20).

        L'IL teste les deux ``decimal?`` : si l'un des deux facteurs n'a pas de
        valeur, le résultat est ``null`` (``initobj decimal?``), jamais zéro.
        """

        def optional(value):
            if value in (None, ""):
                return None
            return float(parse_number(value))

        def product(left, right):
            left = optional(left)
            right = optional(right)
            if left is None or right is None:
                return None
            return round8(left * right)

        return {
            "net_amount": product(quantity, unit_price),
            "cost_amount": product(quantity, hourly_cost),
            "predicted_cost": product(expected_hours, hourly_cost),
        }

    def planning_billable_hours(self, slot):
        """Durée qui alimente la quantité facturée.

        Règle de l'original : ScheduleEventEntity.GetDurationMemberToUpdateInvoiceQuantity
        (0x0600FFF1 / RVA 0x7433C4) choisit UpdatedWorkingDuration quand
        ScheduleEventDurationQuantityType vaut 0, et AchievedDuration quand il
        vaut 1. La durée prévue se déduit des dates ; la durée réalisée est
        saisie sur le créneau.
        """
        if str((slot or {}).get("quantity_source") or "planned") == "achieved":
            hours = parse_number((slot or {}).get("achieved_hours"))
            if hours > 0:
                return round2(hours)
        return self.planning_duration_hours(slot)

    def planning_alarm_type(self, value, default=1):
        """Type de rappel EBP : 1 minutes, 2 heures, 3 jours, 4 semaines, 5 mois."""
        try:
            number = int(parse_number(value))
        except (TypeError, ValueError):
            return default
        return number if number in PLANNING_ALARM_TYPES else default

    def planning_alarm_value(self, value):
        """Valeur du rappel, bornée comme le Reminder Int16 de l'original."""
        try:
            number = int(parse_number(value))
        except (TypeError, ValueError):
            number = 0
        return max(0, min(PLANNING_ALARM_MAX_VALUE, number))

    def planning_alarm_next(self, slot):
        """Date et heure du rappel, ou None.

        Règle de ScheduleEventEntity.UpdateNextReminder (0x0600FFAA /
        RVA 0x73A2F8) : on part de StartDateTime et on retire Reminder dans
        l'unité de ReminderType. Le type 4 retire 7 jours par unité (IL_0184)
        et le type 5 appelle DateTime.AddMonths (IL_01C9), qui borne le jour
        au dernier jour du mois cible.
        """
        slot = slot or {}
        if not slot.get("alarm_enabled"):
            return None
        alarm_type = self.planning_alarm_type(slot.get("alarm_type"))
        alarm_value = self.planning_alarm_value(slot.get("alarm_value"))
        start, _end = self.planning_bounds(slot)
        if not start:
            return None
        if alarm_type == 1:
            return start - dt.timedelta(minutes=alarm_value)
        if alarm_type == 2:
            return start - dt.timedelta(hours=alarm_value)
        if alarm_type == 3:
            return start - dt.timedelta(days=alarm_value)
        if alarm_type == 4:
            return start - dt.timedelta(days=7 * alarm_value)
        # Type 5 : AddMonths(-valeur), avec le jour borné au mois cible.
        month_index = start.month - 1 - alarm_value
        year = start.year + month_index // 12
        month = month_index % 12 + 1
        return start.replace(year=year, month=month,
                             day=min(start.day, monthrange(year, month)[1]))

    def planning_alarm_trigger(self, slot):
        """Durée RFC 5545 du VALARM, calculée depuis la règle EBP.

        Les types 1 à 4 gardent leur unité (minutes, heures, jours, semaines).
        Le type 5 (mois) n'a pas d'unité de durée en RFC 5545 : la différence
        réelle entre le début et AddMonths(-valeur) est écrite en minutes, ce
        qui conserve l'instant du rappel dans Google, Outlook et Apple.
        """
        slot = slot or {}
        next_alarm = self.planning_alarm_next(slot)
        start, _end = self.planning_bounds(slot)
        if not next_alarm or not start:
            return ""
        alarm_type = self.planning_alarm_type(slot.get("alarm_type"))
        alarm_value = self.planning_alarm_value(slot.get("alarm_value"))
        if alarm_type == 1:
            return f"-PT{alarm_value}M"
        if alarm_type == 2:
            return f"-PT{alarm_value}H"
        if alarm_type == 3:
            return f"-P{alarm_value}D"
        if alarm_type == 4:
            return f"-P{alarm_value}W"
        minutes = int((start - next_alarm).total_seconds() // 60)
        if minutes > 0:
            return f"-PT{minutes}M"
        return "-PT0M" if next_alarm == start else ""

    def planning_conflicts(self, candidate, ignore_id=None):
        """Créneaux qui chevauchent le candidat pour le client ou l'intervenant.

        L'original porte un ConflictTypes (masque) et un ConflictIndicator sur
        ScheduleEvent ; Gestion Plus recalcule le conflit à l'enregistrement pour
        ne jamais dépendre d'un indicateur périmé. Seuls les états contrôlés par
        IsEventStateValidForConflict comptent : un créneau réalisé ou annulé ne
        bloque rien. Un conflit porte son type EBP et sa gravité (Warning/Error).
        """
        if (candidate or {}).get("status") not in PLANNING_CONFLICT_STATUSES:
            return []
        start, end = self.planning_bounds(candidate)
        if not start or not end:
            return []
        conflicts = []
        seen = set()
        candidate_colleagues = [str(name) for name in
                                (candidate.get("colleagues") if candidate.get("colleagues")
                                 else [candidate.get("colleague")])
                                if str(name or "").strip()]
        if not candidate_colleagues and candidate.get("colleague"):
            candidate_colleagues = [candidate["colleague"]]
        for other in self.planning_slots:
            if other.get("id") == ignore_id:
                continue
            if other.get("status") not in PLANNING_CONFLICT_STATUSES:
                continue
            other_start, other_end = self.planning_bounds(other)
            if not other_start or not other_end:
                continue
            if not (start < other_end and end > other_start):
                continue
            other_client = self.partner(other.get("client_id"))
            other_client_name = (other_client or {}).get("name") or other.get("client_id", "")
            other_item = self.item(other.get("item_id"))
            label = (f"{fr_date(other.get('date'), short=True)} "
                     f"{other.get('start', '')}–{other.get('end', '')}")
            other_colleagues = self.planning_colleagues_for(other)
            for colleague in candidate_colleagues:
                if colleague not in other_colleagues:
                    continue
                key = ("colleague", other.get("id"), colleague)
                if key not in seen:
                    seen.add(key)
                    conflicts.append({
                        "type": "intervenant",
                        "type_id": 16,
                        "indicator": 2,
                        "message": (f"{colleague} est déjà réservé "
                                    f"le {label} ({other_client_name})."),
                    })
            if (candidate.get("equipment_id")
                    and candidate.get("equipment_id") == other.get("equipment_id")):
                key = ("equipment", other.get("id"))
                if key not in seen:
                    seen.add(key)
                    equipment = self.equipment(candidate.get("equipment_id")) or {}
                    conflicts.append({
                        "type": "equipement", "type_id": 32, "indicator": 2,
                        "message": (f"L'équipement {equipment.get('name') or candidate.get('equipment_id')} "
                                    f"est déjà mobilisé le {label}."),
                    })
            if (candidate.get("client_id")
                    and candidate.get("client_id") == other.get("client_id")):
                key = ("client", other.get("id"))
                if key not in seen:
                    seen.add(key)
                    conflicts.append({
                        "type": "client",
                        "type_id": PLANNING_CLIENT_CONFLICT_TYPE,
                        "indicator": PLANNING_CLIENT_CONFLICT_INDICATOR,
                        "message": (f"{other_client_name} a déjà un créneau le {label} "
                                    f"({(other_item or {}).get('caption', 'autre produit')})."),
                    })
        return conflicts

    def _planning_next_number(self, date=None):
        highest = int(parse_number(self.data.setdefault("counters", {}).get("EVE", 0)))
        for slot in self.planning_slots:
            text = str(slot.get("number") or "")
            digits = re.findall(r"\d+", text)
            if digits and (text.upper().startswith("EVE")
                           or text.upper().startswith("RDV")):
                highest = max(highest, int(digits[-1]))
        highest += 1
        self.data["counters"]["EVE"] = highest
        self.settings.setdefault("numbering", {})["EVE"] = highest
        return self.format_number("EVE", highest, date=date, prefix="EVE")

    def save_planning_slot(self, payload, slot_id=None, force=False):
        """Réserve ou modifie un créneau client × produit.

        Le créneau est refusé s'il chevauche un autre créneau du même client ou
        du même intervenant, sauf `force=True` : le conflit est alors conservé
        dans le dossier et signalé dans l'agenda.
        """
        day = parse_date(payload.get("date"))
        start = self.planning_clock(payload.get("start"))
        end = self.planning_clock(payload.get("end"))
        if not day:
            return False, "La date du créneau est obligatoire.", slot_id
        if not start or not end:
            return False, "Les heures de début et de fin sont obligatoires (HH:MM).", slot_id
        if self.planning_time_minutes(end) <= self.planning_time_minutes(start):
            return False, "L'heure de fin doit être postérieure à l'heure de début.", slot_id
        if (self.planning_time_minutes(start) < PLANNING_START_HOUR * 60
                or self.planning_time_minutes(end) > PLANNING_END_HOUR * 60):
            return False, (f"L'agenda couvre {PLANNING_START_HOUR}:00 à "
                           f"{PLANNING_END_HOUR}:00."), slot_id
        client_id = str(payload.get("client_id") or "").strip()
        item_id = str(payload.get("item_id") or "").strip()
        internal = payload.get("solution_internal") is True
        partner = self.partner(client_id) or {}
        if (client_id or not internal) and partner.get("kind") != "customer":
            return False, "Sélectionnez un client.", slot_id
        if int(partner.get("active_state", 0)) == 2:
            return False, "Ce client est bloqué : aucun nouveau créneau ne peut lui être réservé.", slot_id
        raw_items = payload.get("items")
        # Une modification en masse (dict du créneau + item_id / unit_price)
        # peut conserver l'ancienne liste `items` : si le premier article ou
        # son prix ne correspondent plus aux champs explicites, on repart de
        # ces champs. La fiche de créneau, elle, envoie une liste cohérente.
        if isinstance(raw_items, list) and raw_items and payload.get("item_id"):
            first = raw_items[0] if isinstance(raw_items[0], dict) else {}
            mismatch = (
                str(first.get("item_id") or "") != str(payload.get("item_id") or "")
                or (payload.get("unit_price") not in (None, "")
                    and abs(parse_number(first.get("unit_price"))
                            - parse_number(payload.get("unit_price"))) > 0.0001)
                or (payload.get("quantity") not in (None, "")
                    and abs(parse_number(first.get("quantity"))
                            - parse_number(payload.get("quantity"))) > 0.0001))
            if mismatch:
                raw_items = None
        planning_items = []
        if isinstance(raw_items, list) and raw_items:
            for row in raw_items:
                if not isinstance(row, dict):
                    continue
                row_item_id = str(row.get("item_id") or "").strip()
                if not row_item_id:
                    continue
                if not self.item(row_item_id):
                    return False, f"L'article {row_item_id} est introuvable.", slot_id
                planning_items.append({
                    "item_id": row_item_id,
                    "quantity": round(parse_number(row.get("quantity")), 3),
                    "unit_price": round(parse_number(row.get("unit_price")), 4),
                    "vat_rate": round(parse_number(row.get("vat_rate", 20)), 2),
                })
        if not planning_items and item_id:
            if not self.item(item_id):
                return False, "Sélectionnez un produit ou un service à réserver.", slot_id
            planning_items = [{
                "item_id": item_id,
                "quantity": round(parse_number(payload.get("quantity")), 3),
                "unit_price": round(parse_number(payload.get("unit_price")), 4),
                "vat_rate": round(parse_number(payload.get("vat_rate", 20)), 2),
            }]
        if not planning_items and not internal:
            return False, "Sélectionnez un produit ou un service à réserver.", slot_id
        first = planning_items[0] if planning_items else {}
        item_id = first.get("item_id", "")
        item = self.item(item_id) or {}
        status = str(payload.get("status") or "Réservé").strip()
        if status not in PLANNING_STATUSES:
            status = "Réservé"
        existing = self.planning_slot(slot_id) if slot_id else None
        invoice_locked = False
        if existing and existing.get("invoice_id"):
            for key, value in (("date", day.isoformat()), ("start", start), ("end", end),
                               ("client_id", client_id), ("item_id", item_id)):
                if str(existing.get(key) or "") != str(value or ""):
                    invoice_locked = True
            if ("quantity" in payload
                    and abs(parse_number(existing.get("quantity"))
                            - parse_number(payload.get("quantity"))) > 0.0001):
                invoice_locked = True
            if ("unit_price" in payload
                    and abs(parse_number(existing.get("unit_price"))
                            - parse_number(payload.get("unit_price"))) > 0.0001):
                invoice_locked = True
            if isinstance(payload.get("items"), list):
                before = [(row.get("item_id"), round(parse_number(row.get("quantity")), 3),
                           round(parse_number(row.get("unit_price")), 4))
                          for row in self.planning_items_for(existing)]
                after = [(row.get("item_id"), round(parse_number(row.get("quantity")), 3),
                          round(parse_number(row.get("unit_price")), 4))
                         for row in self.planning_items_for({"items": payload.get("items")})]
                if before != after:
                    invoice_locked = True
        if invoice_locked:
            return False, ("Ce créneau est déjà facturé : créez un avoir ou un nouveau "
                           "créneau pour changer la réservation."), slot_id
        if (existing and existing.get("invoice_id") and status == "Annulé"
                and existing.get("status") != "Annulé"):
            return False, ("Ce créneau est déjà facturé : annulez la facture par un "
                           "avoir avant de marquer le créneau annulé."), slot_id
        duration = self.planning_duration_hours({"start": start, "end": end})
        achieved_hours = parse_number(payload.get("achieved_hours"))
        if achieved_hours <= 0:
            achieved_hours = duration
        quantity_source = str(payload.get("quantity_source") or "planned")
        if quantity_source not in ("planned", "achieved"):
            quantity_source = "planned"
        billable = (achieved_hours if quantity_source == "achieved" else duration)
        # Rappel : trois champs distincts, comme ScheduleEventEntity
        # (Reminder, ReminderType, ReminderEnabled), calculés par UpdateNextReminder.
        alarm_enabled = bool(payload.get("alarm_enabled", False))
        alarm_type = self.planning_alarm_type(payload.get("alarm_type"))
        alarm_value = self.planning_alarm_value(payload.get("alarm_value"))
        for row in planning_items:
            linked = self.item(row["item_id"]) or {}
            if row["quantity"] <= 0:
                row["quantity"] = billable
            if not row["unit_price"]:
                row["unit_price"] = parse_number(linked.get("sale_price_ht"))
            row["quantity"] = round(row["quantity"], 3)
            row["unit_price"] = round(row["unit_price"], 4)
            if not row.get("vat_rate"):
                row["vat_rate"] = round(parse_number(linked.get("vat_rate", 20)), 2)
        quantity = round(first.get("quantity", 0), 3)
        unit_price = round(first.get("unit_price", 0), 4)
        if len(planning_items) == 1 and payload.get("quantity_from_duration"):
            quantity = round(billable, 3)
            planning_items[0]["quantity"] = quantity
        # Trajet : un trajet non facturable est bloqué et ne peut jamais
        # entrer dans une ligne de facture ou dans le total du rendez-vous.
        travel_billable = bool(payload.get("travel_billable", False))
        travel_blocked = bool(payload.get("travel_blocked", True))
        if travel_blocked:
            travel_billable = False
        travel_amount = (round_amount(payload.get("travel_amount"))
                         if travel_billable else 0.0)
        travel_note = str(payload.get("travel_note") or "").strip()
        if travel_blocked and not travel_note:
            travel_note = "Trajet non facturable bloqué : il n'est pas repris en facture."
        primary_colleague = str(payload.get("colleague") or "").strip()
        if "colleagues" in payload and isinstance(payload.get("colleagues"), list):
            colleagues = [str(name).strip() for name in payload.get("colleagues") or []
                          if str(name).strip()]
            if primary_colleague and primary_colleague not in colleagues:
                colleagues.insert(0, primary_colleague)
        else:
            # Modification en masse du seul champ « formateur » : la liste
            # multiple ne doit pas conserver l'ancien intervenant.
            colleagues = [primary_colleague] if primary_colleague else []
        vat_rate = round(parse_number(payload.get("vat_rate",
                                                  first.get("vat_rate", 0))), 2)
        for row in planning_items:
            row["vat_rate"] = vat_rate
        # HourlyCostPrice est un decimal? de l'original : vide veut dire
        # « aucun coût connu », et les deux montants de coût restent alors
        # nuls au lieu de valoir zéro (UpdateCostAmount 0x74AA98).
        if "hourly_cost" in payload:
            raw_cost = payload.get("hourly_cost")
            hourly_cost = (None if raw_cost in (None, "")
                           else max(0.0, parse_number(raw_cost)))
        else:
            hourly_cost = (None if existing is None
                           else existing.get("hourly_cost"))
        amounts = self.planning_calculated_amounts(
            quantity, unit_price, duration, hourly_cost)
        amounts["net_amount"] = round_amount(
            sum(parse_number(row.get("quantity")) * parse_number(row.get("unit_price"))
                for row in planning_items) + travel_amount)
        candidate = {
            "date": day.isoformat(), "start": start, "end": end,
            "client_id": client_id, "item_id": item_id,
            "colleague": primary_colleague,
            "colleagues": colleagues,
            "equipment_id": str(payload.get("equipment_id") or "").strip(),
            "status": status,
        }
        conflicts = self.planning_conflicts(candidate, ignore_id=slot_id)
        if conflicts and not force:
            return False, "Conflit de réservation : " + " ".join(
                c["message"] for c in conflicts), slot_id
        conflict_types = 0
        conflict_indicator = 0
        for conflict in conflicts:
            conflict_types |= int(conflict.get("type_id") or 0)
            conflict_indicator = max(conflict_indicator,
                                     int(conflict.get("indicator") or 0))
        note = " ".join(
            f"{PLANNING_CONFLICT_INDICATORS.get(int(c.get('indicator') or 0), '')} : "
            f"{c['message']}" for c in conflicts)
        now = dt.datetime.now().isoformat(timespec="seconds")
        values = {
            "date": day.isoformat(), "start": start, "end": end,
            "client_id": client_id, "item_id": item_id,
            "colleague": candidate["colleague"],
            "colleagues": colleagues,
            "items": planning_items,
            "equipment_id": candidate["equipment_id"],
            "vat_rate": vat_rate,
            "travel_billable": travel_billable,
            "travel_amount": travel_amount,
            "travel_blocked": travel_blocked,
            "travel_note": travel_note,
            "status": status,
            "event_type": (str(payload.get("event_type") or "Formation")
                           if str(payload.get("event_type") or "Formation")
                           in self.choice_values("planning_event_types")
                           else (self.choice_values("planning_event_types") or ["Formation"])[0]),
            "mode": (str(payload.get("mode") or "Présentiel")
                     if str(payload.get("mode") or "Présentiel")
                     in self.choice_values("planning_modes")
                     else (self.choice_values("planning_modes") or ["Présentiel"])[0]),
            "location": str(payload.get("location") or "").strip(),
            "notes": str(payload.get("notes") or "").strip(),
            "quantity": quantity,
            "quantity_source": quantity_source,
            "achieved_hours": round(achieved_hours, 3),
            "quantity_from_duration": bool(payload.get("quantity_from_duration", False)),
            "alarm_enabled": alarm_enabled,
            "alarm_type": alarm_type,
            "alarm_value": alarm_value,
            "unit_price": unit_price,
            "hourly_cost": (None if hourly_cost is None
                            else round(hourly_cost, 4)),
            # Les trois montants calculés par l'original, en lecture seule :
            # montant HT, coût de la quantité et coût prévu de la durée.
            "net_amount": amounts["net_amount"],
            "cost_amount": amounts["cost_amount"],
            "predicted_cost": amounts["predicted_cost"],
            "to_invoice": not internal and bool(payload.get("to_invoice", True)),
            "conflict": bool(conflicts),
            "conflict_types": conflict_types,
            "conflict_indicator": conflict_indicator,
            "conflict_note": note,
            "updated": now,
        }
        if existing is None:
            existing = {
                "id": uid("PLN"), "number": self._planning_next_number(day),
                "created": now, "invoice_id": "", "invoice_number": "",
                "history": [],
            }
            self.planning_slots.append(existing)
        if internal or existing.get("solution_internal"):
            values["solution_internal"] = internal
        existing.update(values)
        existing.setdefault("ical_uid", f"{existing['id']}@comptaplus.local")
        if payload.get("ical_uid"):
            existing["ical_uid"] = str(payload.get("ical_uid")).strip()
        if payload.get("ical_calendar"):
            existing["ical_calendar"] = str(payload.get("ical_calendar"))
        if payload.get("sync_source"):
            existing["ical_last_sync"] = now
            existing["ical_source"] = str(payload.get("sync_source"))
        equipment = self.equipment(existing.get("equipment_id")) if existing.get("equipment_id") else None
        if equipment is not None:
            equipment.setdefault("history", []).append({
                "date": now, "user": "Administrateur",
                "action": "Intervention planifiée",
                "detail": (f"{existing.get('number', '')} · {fr_date(day)} "
                           f"{start}–{end} · {status}")})
        existing.setdefault("history", []).append({
            "date": now, "user": "Administrateur",
            "action": ("Synchronisation" if payload.get("sync_source")
                       else "Réservation" if slot_id is None else "Modification"),
            "detail": (f"{fr_date(day)} {start}–{end} · {partner.get('name', '')} · "
                       f"{item.get('caption', '')}"),
        })
        self.log("Créneau planifié",
                 f"{existing['number']} · {partner.get('name', '')} · "
                 f"{fr_date(day)} {start}–{end}", existing["id"])
        self.save()
        message = (f"Créneau {existing['number']} enregistré." if not conflicts
                   else f"Créneau {existing['number']} enregistré avec un conflit signalé.")
        return True, message, existing["id"]

    def planning_bulk_conflicts(self, slot_ids, changes):
        """Conflits qu'apporterait une modification en masse de créneaux.

        Les changements sont simulés sur les créneaux en mémoire, puis retirés
        immédiatement : rien n'est enregistré. Cela permet de prévenir une
        seule fois la personne avant d'appliquer un statut, un formateur, un
        produit ou un client à plusieurs créneaux, sans oublier les conflits
        que ces créneaux créeraient entre eux.
        """
        allowed = ("status", "colleague", "item_id", "client_id")
        changes = {key: value for key, value in (changes or {}).items()
                   if key in allowed}
        if not changes:
            return []
        targets = []
        for slot_id in slot_ids or []:
            slot = self.planning_slot(slot_id)
            if not slot:
                continue
            if all(str(slot.get(key) or "") == str(value or "")
                   for key, value in changes.items()):
                continue
            targets.append(slot)
        saved = {slot.get("id"): {**{key: slot.get(key) for key in changes},
                                  "colleagues": list(slot.get("colleagues") or [])}
                 for slot in targets}
        conflicts = []
        try:
            for slot in targets:
                slot.update(changes)
                if "colleague" in changes:
                    slot["colleagues"] = ([changes["colleague"]]
                                          if str(changes["colleague"] or "").strip()
                                          else [])
            for slot in targets:
                for conflict in self.planning_conflicts(
                        slot, ignore_id=slot.get("id")):
                    conflicts.append({
                        "slot_id": slot.get("id"),
                        "number": slot.get("number", ""),
                        "type": conflict.get("type"),
                        "message": conflict.get("message", ""),
                    })
        finally:
            for slot in targets:
                slot.update(saved[slot.get("id")])
        return conflicts

    def set_planning_status(self, slot_id, status, force=True):
        """Change le seul statut d'un créneau, sans ouvrir sa fiche.

        Utilisé par le clic droit de l'agenda (menu « Changer le statut »).
        Les règles de `save_planning_slot` restent seules juges : un créneau
        facturé ne peut pas être annulé, et un conflit reste signalé.
        """
        slot = self.planning_slot(slot_id)
        if not slot:
            return False, "Créneau introuvable."
        status = str(status or "").strip()
        if status not in PLANNING_STATUSES:
            return False, "Statut de créneau inconnu."
        if str(slot.get("status") or "") == status:
            return True, f"Le créneau {slot.get('number', '')} est déjà « {status} »."
        old_status = str(slot.get("status") or "")
        payload = dict(slot)
        payload["status"] = status
        ok, message, _sid = self.save_planning_slot(payload, slot_id, force=force)
        if not ok:
            return False, message
        slot = self.planning_slot(slot_id) or slot
        slot.setdefault("history", []).append({
            "date": dt.datetime.now().isoformat(timespec="seconds"),
            "user": "Administrateur",
            "action": "Changement de statut",
            "detail": f"{old_status} → {status}",
        })
        self.log("Statut du créneau",
                 f"{slot.get('number', '')} · {old_status} → {status}", slot_id)
        self.save()
        return True, f"Créneau {slot.get('number', '')} : statut « {status} »."

    def delete_planning_slot(self, slot_id):
        slot = self.planning_slot(slot_id)
        if not slot:
            return False, "Créneau introuvable."
        if slot.get("invoice_id"):
            return False, ("Ce créneau est facturé : il ne peut plus être supprimé. "
                           "Créez un avoir sur la facture concernée.")
        self.planning_slots.remove(slot)
        self.log("Créneau supprimé", f"{slot.get('number', '')} · {fr_date(slot.get('date'))}",
                 slot_id)
        self.save()
        return True, "Créneau supprimé."

    def planning_colleagues_for(self, slot):
        """Intervenants d'un créneau, liste récente ou champ historique."""
        slot = slot or {}
        names = [str(name).strip() for name in (slot.get("colleagues") or [])
                 if str(name).strip()]
        legacy = str(slot.get("colleague") or "").strip()
        if legacy and legacy not in names:
            names.insert(0, legacy)
        return names

    def planning_items_for(self, slot):
        """Articles d'un créneau, avec quantité, prix et TVA.

        Les dossiers antérieurs n'ont qu'un article ; la liste est alors
        reconstituée depuis les champs historiques, sans réécrire le dossier.
        """
        slot = slot or {}
        lines = []
        for row in (slot.get("items") or []):
            if not isinstance(row, dict):
                continue
            item_id = str(row.get("item_id") or "").strip()
            if not item_id:
                continue
            lines.append({
                "item_id": item_id,
                "quantity": round(parse_number(row.get("quantity")), 3),
                "unit_price": round(parse_number(row.get("unit_price")), 4),
                "vat_rate": round(parse_number(row.get("vat_rate",
                                                      slot.get("vat_rate", 20))), 2),
                "caption": str(row.get("caption") or ""),
            })
        if not lines and str(slot.get("item_id") or "").strip():
            lines.append({
                "item_id": str(slot.get("item_id")).strip(),
                "quantity": round(parse_number(slot.get("quantity")), 3),
                "unit_price": round(parse_number(slot.get("unit_price")), 4),
                "vat_rate": round(parse_number(slot.get("vat_rate", 20)), 2),
                "caption": "",
            })
        return lines

    def planning_travel_amount(self, slot):
        """Frais de trajet facturables ; un trajet bloqué vaut toujours zéro."""
        slot = slot or {}
        if not slot.get("travel_billable") or slot.get("travel_blocked"):
            return 0.0
        return round_amount(slot.get("travel_amount"))

    def planning_slots_between(self, start, end, filters=None):
        filters = filters or {}
        result = []
        for slot in self.planning_slots:
            day = parse_date(slot.get("date"))
            if not day or day < start or day > end:
                continue
            if filters.get("client_id") and slot.get("client_id") != filters["client_id"]:
                continue
            if filters.get("item_id") and filters["item_id"] not in [
                    row.get("item_id") for row in self.planning_items_for(slot)]:
                continue
            if filters.get("colleague") and filters["colleague"] not in \
                    self.planning_colleagues_for(slot):
                continue
            if filters.get("status") and slot.get("status") != filters["status"]:
                continue
            if filters.get("equipment_id") and slot.get("equipment_id") != filters["equipment_id"]:
                continue
            result.append(slot)
        return sorted(result, key=lambda s: (s.get("date", ""), s.get("start", ""),
                                             s.get("number", "")))

    def planning_kpis(self, start=None, end=None, filters=None):
        start = start or (today() - dt.timedelta(days=today().weekday()))
        end = end or (start + dt.timedelta(days=6))
        slots = self.planning_slots_between(start, end, filters)
        active = [s for s in slots if s.get("status") != "Annulé"]
        hours = round2(sum(self.planning_duration_hours(s) for s in active))
        expected = round2(sum(self.planning_slot_net_amount(s) for s in active))
        confirmed = len([s for s in slots if s.get("status") == "Confirmé"])
        reserved = len([s for s in slots if s.get("status") == "Réservé"])
        to_confirm = len([s for s in slots if s.get("status") == "À confirmer"])
        done = len([s for s in slots if s.get("status") == "Réalisé"])
        pending = [s for s in self.planning_slots
                   if s.get("status") == "Réalisé" and s.get("to_invoice", True)
                   and not s.get("invoice_id")]
        pending_amount = round2(sum(self.planning_slot_net_amount(s)
                                    for s in pending))
        clients = {s.get("client_id") for s in active if s.get("client_id")}
        items = {row.get("item_id") for s in active
                 for row in self.planning_items_for(s) if row.get("item_id")}
        equipments = {s.get("equipment_id") for s in active if s.get("equipment_id")}
        return {
            "slots": len(slots), "active": len(active), "hours": hours,
            "expected": expected, "confirmed": confirmed, "reserved": reserved,
            "to_confirm": to_confirm, "done": done,
            "clients": len(clients), "items": len(items),
            "equipments": len(equipments),
            "pending": len(pending), "pending_amount": pending_amount,
            "week_start": start, "week_end": end,
        }

    # -- agenda externe : iCalendar, Google Agenda, Outlook -----------------
    def planning_uid(self, slot):
        """UID stable d'un créneau, conservé dans le dossier.

        L'UID ne change jamais : c'est lui qui permet à Google Agenda,
        Outlook ou Apple Calendrier de reconnaître un événement déjà importé
        au lieu d'en créer un doublon.
        """
        slot = slot or {}
        uid = str(slot.get("ical_uid") or "").strip()
        if not uid:
            base = str(slot.get("id") or uuid.uuid4().hex)
            uid = f"{base}@comptaplus.local"
            slot["ical_uid"] = uid
        return uid

    def planning_external_event(self, slot):
        partner = self.partner((slot or {}).get("client_id")) or {}
        item = self.item((slot or {}).get("item_id")) or {}
        event_type = str((slot or {}).get("event_type") or "Session")
        client_name = partner.get("name") or (slot or {}).get("client_id", "")
        item_name = item.get("caption") or (slot or {}).get("item_id", "")
        item_names = [(self.item(row.get("item_id")) or {}).get("caption")
                      or row.get("item_id")
                      for row in self.planning_items_for(slot)]
        colleague_names = self.planning_colleagues_for(slot)
        summary = " — ".join(part for part in (event_type, client_name,
                                               ", ".join(item_names) or item_name)
                             if part)
        if slot.get("solution_title"):
            summary = slot["solution_title"]
        lines = [
            f"Client : {client_name}",
            "Produits / services : " + (", ".join(item_names) or item_name),
            "Intervenants : " + (", ".join(colleague_names) or "—"),
            f"Type : {event_type} · Mode : {slot.get('mode') or '—'}",
            f"Statut : {slot.get('status') or 'Réservé'}",
            (f"Quantité facturée : {number_fr(slot.get('quantity'), 2)} · "
             f"Prix HT : {money(slot.get('unit_price'))}"),
        ]
        if slot.get("equipment_id"):
            equipment = self.equipment(slot.get("equipment_id")) or {}
            lines.append("Équipement : " + (equipment.get("name") or slot.get("equipment_id")))
        if slot.get("travel_blocked"):
            lines.append("Trajet non facturable : bloqué, hors facture.")
        elif slot.get("travel_billable"):
            lines.append("Trajet facturable : " + money(slot.get("travel_amount")))
        if slot.get("invoice_number"):
            lines.append(f"Facture : {slot.get('invoice_number')}")
        if slot.get("notes"):
            lines.extend(["", str(slot.get("notes"))])
        lines.extend(["", f"Gestion Plus : {slot.get('number') or slot.get('id', '')}"])
        alarm_next = self.planning_alarm_next(slot)
        alarm_type = self.planning_alarm_type(slot.get("alarm_type"))
        alarm_value = self.planning_alarm_value(slot.get("alarm_value"))
        alarm = {
            "enabled": bool(slot.get("alarm_enabled")),
            "type": alarm_type,
            "value": alarm_value,
            "unit": PLANNING_ALARM_TYPES.get(alarm_type, "minutes"),
            "trigger": self.planning_alarm_trigger(slot),
            "next": (alarm_next.strftime("%Y-%m-%dT%H:%M")
                     if alarm_next else ""),
        }
        return {
            "uid": self.planning_uid(slot),
            "id": slot.get("id", ""),
            "number": slot.get("number", ""),
            "date": slot.get("date", ""),
            "start": slot.get("start", ""),
            "end": slot.get("end", ""),
            "summary": summary or "Session Gestion Plus",
            "description": "\n".join(lines),
            "location": slot.get("location", ""),
            "status": slot.get("status") or "Réservé",
            "stable_status": slot.get("status") or "Réservé",
            "categories": ["Gestion Plus", event_type],
            "client_id": slot.get("client_id", ""),
            "client_name": client_name,
            "item_id": slot.get("item_id", ""),
            "item_name": item_name,
            "event_type": event_type,
            "mode": slot.get("mode", ""),
            "quantity": slot.get("quantity"),
            "unit_price": slot.get("unit_price"),
            "invoice_number": slot.get("invoice_number", ""),
            "all_day": False,
            "alarm": alarm,
        }

    def planning_export_ics(self, slots=None, calendar_name=None):
        """Agenda complet au format iCalendar (RFC 5545, UTF-8)."""
        selected = list(self.planning_slots if slots is None else slots)
        selected.sort(key=lambda slot: (slot.get("date", ""), slot.get("start", ""),
                                        slot.get("number", "")))
        events = [self.planning_external_event(slot) for slot in selected]
        company = str((self.company or {}).get("name") or "Gestion Plus")
        return calendar_sync.build_calendar(
            events, calendar_name=calendar_name or f"{company} — Planification")

    def planning_export_google_csv(self, slots=None):
        selected = list(self.planning_slots if slots is None else slots)
        selected.sort(key=lambda slot: (slot.get("date", ""), slot.get("start", "")))
        return calendar_sync.google_csv(
            [self.planning_external_event(slot) for slot in selected])

    def planning_export_google_html(self, slots=None):
        selected = list(self.planning_slots if slots is None else slots)
        selected.sort(key=lambda slot: (slot.get("date", ""), slot.get("start", "")))
        company = str((self.company or {}).get("name") or "Gestion Plus")
        return calendar_sync.google_html(
            [self.planning_external_event(slot) for slot in selected],
            calendar_name=f"{company} — Planification")

    def _planning_guess(self, text, rows, label_key):
        """Retrouve un client ou un article par son nom, sans ambiguïté."""
        folded = str(text or "").casefold()
        matches = []
        for row in rows:
            label = str(row.get(label_key) or "").strip()
            if label and label.casefold() in folded:
                matches.append((len(label), row))
        if not matches:
            return ""
        matches.sort(key=lambda item: item[0], reverse=True)
        if len(matches) > 1 and matches[0][0] == matches[1][0]:
            return ""
        return matches[0][1].get("id", "")

    def _planning_import_client(self, event):
        client_id = str(event.get("client_id") or "").strip()
        partner = self.partner(client_id)
        if partner and partner.get("kind") == "customer":
            return client_id
        text = f"{event.get('summary', '')} {event.get('description', '')}"
        return self._planning_guess(
            text, self.clients(True, include_archived=False), "name")

    def _planning_import_item(self, event):
        item_id = str(event.get("item_id") or "").strip()
        if self.item(item_id):
            return item_id
        text = f"{event.get('summary', '')} {event.get('description', '')}"
        return self._planning_guess(text, self.active_items(), "caption")

    def planning_import_ics(self, text):
        """Relit un agenda externe et met à jour les créneaux par leur UID.

        Un créneau déjà facturé n'est jamais modifié. Un événement inconnu
        n'est créé que si son client et son article sont identifiables (champs
        X-COMPTA-PLUS ou nom présent dans le titre) ; sinon il est signalé.
        """
        parsed = calendar_sync.parse_calendar(text)
        report = {
            "calendar_name": parsed.get("calendar_name", ""),
            "events": len(parsed.get("events") or []),
            "updated": 0, "created": 0, "unchanged": 0,
            "skipped": 0, "locked": 0, "errors": [],
            "notes": list(parsed.get("warnings") or []),
        }
        changed = False
        for event in parsed.get("events") or []:
            uid = str(event.get("uid") or "").strip()
            slot = next((candidate for candidate in self.planning_slots
                         if str(candidate.get("ical_uid") or "") == uid), None)
            if slot is None and uid:
                base = uid.split("@", 1)[0].split("#", 1)[0]
                candidate = self.planning_slot(base)
                if candidate and (not candidate.get("ical_uid")
                                  or str(candidate.get("ical_uid")).startswith(base)):
                    slot = candidate
            start_minutes = self.planning_time_minutes(event.get("start"))
            end_minutes = self.planning_time_minutes(event.get("end"))
            if start_minutes is None or end_minutes is None:
                report["skipped"] += 1
                report["notes"].append(
                    f"« {event.get('summary') or uid} » sans horaire lisible.")
                continue
            window_start = PLANNING_START_HOUR * 60
            window_end = PLANNING_END_HOUR * 60
            if end_minutes <= window_start or start_minutes >= window_end:
                report["skipped"] += 1
                report["notes"].append(
                    f"« {event.get('summary') or uid} » hors de l'agenda "
                    f"{PLANNING_START_HOUR}:00–{PLANNING_END_HOUR}:00.")
                continue
            start = f"{max(start_minutes, window_start) // 60:02d}:" \
                    f"{max(start_minutes, window_start) % 60:02d}"
            end = f"{min(end_minutes, window_end) // 60:02d}:" \
                  f"{min(end_minutes, window_end) % 60:02d}"
            if self.planning_time_minutes(end) <= self.planning_time_minutes(start):
                report["skipped"] += 1
                continue
            if start != event.get("start") or end != event.get("end"):
                report["notes"].append(
                    f"« {event.get('summary') or uid} » ramené dans l'agenda "
                    f"{PLANNING_START_HOUR}:00–{PLANNING_END_HOUR}:00.")
            status = str(event.get("status") or "Réservé")
            if status not in PLANNING_STATUSES:
                status = "Réservé"
            if slot is not None:
                if slot.get("invoice_id"):
                    report["locked"] += 1
                    report["notes"].append(
                        f"{slot.get('number')} est facturé : il n'est pas modifié.")
                    continue
                if slot.get("status") == "Réalisé" and status != "Annulé":
                    status = "Réalisé"
                event_alarm = event.get("alarm") or {}
                alarm_same = True
                if event_alarm.get("enabled"):
                    alarm_same = bool(
                        slot.get("alarm_enabled")
                        and self.planning_alarm_type(slot.get("alarm_type"))
                        == self.planning_alarm_type(event_alarm.get("type"))
                        and self.planning_alarm_value(slot.get("alarm_value"))
                        == self.planning_alarm_value(event_alarm.get("value")))
                same = (
                    str(slot.get("date")) == event.get("date")
                    and slot.get("start") == start and slot.get("end") == end
                    and slot.get("status") == status
                    and (not event.get("location")
                         or str(slot.get("location") or "") == event.get("location"))
                    and alarm_same
                )
                if same:
                    if str(slot.get("ical_uid") or "") != uid:
                        slot["ical_uid"] = uid
                        changed = True
                    report["unchanged"] += 1
                    continue
                payload = dict(slot)
                payload.update({
                    "date": event.get("date"), "start": start, "end": end,
                    "status": status, "ical_uid": uid,
                    "ical_calendar": parsed.get("calendar_name", ""),
                    "sync_source": "Agenda",
                })
                if event.get("location"):
                    payload["location"] = event.get("location")
                if event_alarm.get("enabled"):
                    payload.update({
                        "alarm_enabled": True,
                        "alarm_type": event_alarm.get("type", 1),
                        "alarm_value": event_alarm.get("value", 0),
                    })
                ok, message, _slot_id = self.save_planning_slot(
                    payload, slot_id=slot.get("id"), force=True)
                if ok:
                    report["updated"] += 1
                    changed = True
                else:
                    report["errors"].append(message)
                continue
            client_id = self._planning_import_client(event)
            item_id = self._planning_import_item(event)
            if not client_id or not item_id:
                report["skipped"] += 1
                report["notes"].append(
                    f"« {event.get('summary') or uid} » non rattaché : "
                    "client ou article introuvable.")
                continue
            item = self.item(item_id) or {}
            duration = self.planning_duration_hours({"start": start, "end": end})
            quantity = parse_number(event.get("quantity")) or duration
            price = parse_number(event.get("unit_price"))
            if price <= 0:
                price = parse_number(item.get("sale_price_ht"))
            event_type = str(event.get("event_type") or "Autre")
            if event_type not in self.choice_values("planning_event_types"):
                event_type = ("Autre" if "Autre" in self.choice_values("planning_event_types")
                              else (self.choice_values("planning_event_types") or ["Autre"])[0])
            mode = str(event.get("mode") or "Présentiel")
            if mode not in self.choice_values("planning_modes"):
                mode = (self.choice_values("planning_modes") or ["Présentiel"])[0]
            event_alarm = event.get("alarm") or {}
            payload = {
                "date": event.get("date"), "start": start, "end": end,
                "client_id": client_id, "item_id": item_id,
                "colleague": "", "status": status,
                "event_type": event_type, "mode": mode,
                "location": event.get("location", ""),
                "notes": (("[Journée entière] " if event.get("all_day") else "")
                          + str(event.get("description") or "")).strip(),
                "quantity": quantity,
                "quantity_from_duration": not bool(event.get("quantity")),
                "unit_price": price, "to_invoice": False,
                "alarm_enabled": bool(event_alarm.get("enabled")),
                "alarm_type": event_alarm.get("type", 1),
                "alarm_value": event_alarm.get("value", 0),
                "ical_uid": uid, "ical_calendar": parsed.get("calendar_name", ""),
                "sync_source": "Agenda",
            }
            ok, message, slot_id = self.save_planning_slot(payload, force=True)
            if ok:
                report["created"] += 1
                changed = True
            else:
                report["errors"].append(message)
        if changed:
            self.save()
        return report

    def planning_import_file(self, path):
        last_error = None
        for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return self.planning_import_ics(handle.read())
            except UnicodeDecodeError as exc:
                last_error = exc
                continue
            except OSError as exc:
                return {"events": 0, "updated": 0, "created": 0, "unchanged": 0,
                        "skipped": 0, "locked": 0,
                        "errors": [str(exc)], "notes": [],
                        "calendar_name": ""}
        return {"events": 0, "updated": 0, "created": 0, "unchanged": 0,
                "skipped": 0, "locked": 0, "errors": [str(last_error)],
                "notes": [], "calendar_name": ""}

    # -- import d'agenda en deux temps : choisir le client puis le produit ---
    def planning_import_candidates(self, text, source=""):
        """Lit un agenda externe sans rien enregistrer.

        Renvoie les événements avec le créneau existant qu'ils mettraient à
        jour, le client et le produit proposés par le titre, et l'action
        possible. L'assistant laisse ensuite choisir le client et le
        produit/service événement par événement avant l'import réel.
        """
        parsed = calendar_sync.parse_calendar(text)
        candidates = []
        warnings = list(parsed.get("warnings") or [])
        window_start = PLANNING_START_HOUR * 60
        window_end = PLANNING_END_HOUR * 60
        for event in parsed.get("events") or []:
            uid = str(event.get("uid") or "").strip()
            summary = str(event.get("summary") or "").strip()
            candidate = {
                "uid": uid, "summary": summary or "(sans titre)",
                "calendar_name": parsed.get("calendar_name", ""),
                "date": event.get("date") or "",
                "start": event.get("start") or "", "end": event.get("end") or "",
                "location": str(event.get("location") or ""),
                "description": str(event.get("description") or ""),
                "all_day": bool(event.get("all_day")),
                "quantity": parse_number(event.get("quantity")),
                "unit_price": parse_number(event.get("unit_price")),
                "client_id": "", "item_id": "",
                "slot_id": "", "action": "skip", "reason": "",
                "locked": False, "existing": False,
                "alarm_enabled": bool((event.get("alarm") or {}).get("enabled")),
                "alarm_type": (event.get("alarm") or {}).get("type", 1),
                "alarm_value": (event.get("alarm") or {}).get("value", 0),
            }
            slot = next((candidate_slot for candidate_slot in self.planning_slots
                         if str(candidate_slot.get("ical_uid") or "") == uid), None)
            if slot is None and uid:
                base = uid.split("@", 1)[0].split("#", 1)[0]
                found = self.planning_slot(base)
                if found and (not found.get("ical_uid")
                              or str(found.get("ical_uid")).startswith(base)):
                    slot = found
            start_minutes = self.planning_time_minutes(event.get("start"))
            end_minutes = self.planning_time_minutes(event.get("end"))
            if start_minutes is None or end_minutes is None:
                candidate["reason"] = "Horaire illisible dans l'agenda."
                candidates.append(candidate)
                continue
            if end_minutes <= window_start or start_minutes >= window_end:
                candidate["reason"] = (
                    f"Hors de l'agenda {PLANNING_START_HOUR}:00–"
                    f"{PLANNING_END_HOUR}:00.")
                candidates.append(candidate)
                continue
            start = f"{max(start_minutes, window_start) // 60:02d}:" \
                    f"{max(start_minutes, window_start) % 60:02d}"
            end = f"{min(end_minutes, window_end) // 60:02d}:" \
                  f"{min(end_minutes, window_end) % 60:02d}"
            candidate["start"], candidate["end"] = start, end
            if self.planning_time_minutes(end) <= self.planning_time_minutes(start):
                candidate["reason"] = "Heure de fin avant l'heure de début."
                candidates.append(candidate)
                continue
            if start != event.get("start") or end != event.get("end"):
                warnings.append(
                    f"« {summary or uid} » ramené dans l'agenda "
                    f"{PLANNING_START_HOUR}:00–{PLANNING_END_HOUR}:00.")
            status = str(event.get("status") or "Réservé")
            if status not in PLANNING_STATUSES:
                status = "Réservé"
            candidate["status"] = status
            if slot is not None:
                candidate.update({
                    "slot_id": slot.get("id", ""), "existing": True,
                    "client_id": slot.get("client_id", ""),
                    "item_id": slot.get("item_id", ""),
                    "status": ("Réalisé" if slot.get("status") == "Réalisé"
                               and status != "Annulé" else status),
                    "locked": bool(slot.get("invoice_id")),
                    "quantity": parse_number(slot.get("quantity")),
                    "unit_price": parse_number(slot.get("unit_price")),
                    "action": ("locked" if slot.get("invoice_id")
                               else "update"),
                })
                if slot.get("invoice_id"):
                    candidate["reason"] = (
                        "Créneau déjà facturé : il ne sera pas modifié.")
                    warnings.append(
                        f"{slot.get('number')} est facturé : il n'est pas modifié.")
                if not slot.get("alarm_enabled") and not candidate["alarm_enabled"]:
                    candidate.update({"alarm_enabled": False})
                elif slot.get("alarm_enabled") and not candidate["alarm_enabled"]:
                    candidate.update({
                        "alarm_enabled": True,
                        "alarm_type": slot.get("alarm_type", 1),
                        "alarm_value": slot.get("alarm_value", 0),
                    })
                candidates.append(candidate)
                continue
            client_id = self._planning_import_client(event)
            item_id = self._planning_import_item(event)
            candidate.update({
                "client_id": client_id, "item_id": item_id,
                "action": "create",
                "quantity": candidate["quantity"] or self.planning_duration_hours(
                    {"start": start, "end": end}),
                "quantity_from_duration": not bool(event.get("quantity")),
            })
            if not client_id or not item_id:
                candidate["reason"] = (
                    "Choisissez le client et le produit dans l'assistant.")
            candidates.append(candidate)
        return {
            "calendar_name": parsed.get("calendar_name", ""),
            "source": source, "events": len(parsed.get("events") or []),
            "candidates": candidates, "warnings": warnings,
        }

    def planning_apply_import(self, candidates, choices=None):
        """Enregistre les événements retenus avec le client choisi.

        ``choices`` peut être une liste alignée sur les candidats ou un
        dictionnaire indexé par UID. Chaque choix accepte ``include``,
        ``client_id``, ``item_id``, ``unit_price`` et ``quantity``. Une ligne
        sans client ou sans produit est ignorée, jamais devinée.
        """
        def choice_at(index, candidate):
            if choices is None:
                return {}
            if isinstance(choices, dict):
                return (choices.get(candidate.get("uid"))
                        or choices.get(str(index)) or {})
            try:
                return choices[index] or {}
            except (IndexError, KeyError, TypeError):
                return {}

        report = {
            "calendar_name": next(
                (str(row.get("calendar_name") or "")
                 for row in (candidates or []) if row.get("calendar_name")), ""),
            "events": len(candidates or []),
            "updated": 0, "created": 0, "unchanged": 0,
            "skipped": 0, "locked": 0, "errors": [], "notes": [],
            "selected": 0,
        }
        changed = False
        for index, candidate in enumerate(candidates or []):
            choice = choice_at(index, candidate)
            if choice.get("include") is False:
                report["skipped"] += 1
                continue
            if not choice.get("include", True):
                report["skipped"] += 1
                continue
            report["selected"] += 1
            client_id = str(choice.get("client_id")
                            or candidate.get("client_id") or "").strip()
            item_id = str(choice.get("item_id")
                          or candidate.get("item_id") or "").strip()
            slot_id = str(candidate.get("slot_id") or "")
            slot = self.planning_slot(slot_id) if slot_id else None
            summary = candidate.get("summary") or candidate.get("uid") or ""
            if slot is not None and slot.get("invoice_id"):
                report["locked"] += 1
                report["notes"].append(
                    f"{slot.get('number')} est facturé : il n'est pas modifié.")
                continue
            if not client_id or not item_id:
                report["skipped"] += 1
                report["notes"].append(
                    f"« {summary} » non rattaché : client ou article à choisir.")
                continue
            partner = self.partner(client_id)
            item = self.item(item_id)
            if not partner or partner.get("kind") != "customer":
                report["skipped"] += 1
                report["notes"].append(f"« {summary} » : client introuvable.")
                continue
            if not item:
                report["skipped"] += 1
                report["notes"].append(f"« {summary} » : produit introuvable.")
                continue
            status = str(candidate.get("status") or "Réservé")
            if status not in PLANNING_STATUSES:
                status = "Réservé"
            if slot is not None:
                same = (
                    str(slot.get("date")) == candidate.get("date")
                    and slot.get("start") == candidate.get("start")
                    and slot.get("end") == candidate.get("end")
                    and slot.get("status") == status
                    and str(slot.get("client_id") or "") == client_id
                    and str(slot.get("item_id") or "") == item_id
                    and (not candidate.get("location")
                         or str(slot.get("location") or "")
                         == candidate.get("location"))
                    and (choice.get("unit_price") in (None, "")
                         or abs(parse_number(slot.get("unit_price"))
                                - parse_number(choice.get("unit_price"))) < 0.0001)
                    and (choice.get("quantity") in (None, "")
                         or abs(parse_number(slot.get("quantity"))
                                - parse_number(choice.get("quantity"))) < 0.0001)
                )
                if same:
                    if str(slot.get("ical_uid") or "") != candidate.get("uid"):
                        slot["ical_uid"] = candidate.get("uid")
                        changed = True
                    report["unchanged"] += 1
                    continue
                payload = dict(slot)
                payload.update({
                    "date": candidate.get("date"),
                    "start": candidate.get("start"),
                    "end": candidate.get("end"),
                    "status": status,
                    "client_id": client_id,
                    "item_id": item_id,
                    "ical_uid": candidate.get("uid"),
                    "ical_calendar": report["calendar_name"],
                    "sync_source": "Agenda",
                })
                if candidate.get("location"):
                    payload["location"] = candidate.get("location")
                if candidate.get("alarm_enabled"):
                    payload.update({
                        "alarm_enabled": True,
                        "alarm_type": candidate.get("alarm_type", 1),
                        "alarm_value": candidate.get("alarm_value", 0),
                    })
                if choice.get("unit_price") not in (None, ""):
                    payload["unit_price"] = parse_number(choice.get("unit_price"))
                if choice.get("quantity") not in (None, ""):
                    payload["quantity"] = parse_number(choice.get("quantity"))
                    payload["quantity_from_duration"] = False
                ok, message, _slot_id = self.save_planning_slot(
                    payload, slot_id=slot.get("id"), force=True)
                if ok:
                    report["updated"] += 1
                    changed = True
                else:
                    report["errors"].append(message)
                continue
            duration = self.planning_duration_hours(
                {"start": candidate.get("start"), "end": candidate.get("end")})
            quantity = choice.get("quantity")
            if quantity in (None, ""):
                quantity = candidate.get("quantity")
            if not quantity:
                quantity = duration
            quantity_from_duration = bool(
                candidate.get("quantity_from_duration")
                and choice.get("quantity") in (None, ""))
            price = choice.get("unit_price")
            if price in (None, ""):
                price = candidate.get("unit_price")
            if not parse_number(price):
                price = parse_number(item.get("sale_price_ht"))
            event_type = "Autre"
            if "Autre" not in self.choice_values("planning_event_types"):
                event_type = (self.choice_values("planning_event_types")
                              or ["Autre"])[0]
            mode = (self.choice_values("planning_modes") or ["Présentiel"])[0]
            payload = {
                "date": candidate.get("date"),
                "start": candidate.get("start"), "end": candidate.get("end"),
                "client_id": client_id, "item_id": item_id,
                "colleague": "", "status": status,
                "event_type": event_type, "mode": mode,
                "location": candidate.get("location", ""),
                "notes": (("[Journée entière] " if candidate.get("all_day") else "")
                          + str(candidate.get("description") or "")).strip(),
                "quantity": round(parse_number(quantity), 3),
                "quantity_from_duration": quantity_from_duration,
                "unit_price": round(parse_number(price), 4),
                "to_invoice": False,
                "alarm_enabled": bool(candidate.get("alarm_enabled")),
                "alarm_type": candidate.get("alarm_type", 1),
                "alarm_value": candidate.get("alarm_value", 0),
                "ical_uid": candidate.get("uid"),
                "ical_calendar": report["calendar_name"],
                "sync_source": "Agenda",
            }
            ok, message, _slot_id = self.save_planning_slot(payload, force=True)
            if ok:
                report["created"] += 1
                changed = True
            else:
                report["errors"].append(message)
        if changed:
            self.save()
        return report

    def planning_fetch_url(self, url, timeout=15):
        """Télécharge un agenda iCalendar sans l'importer.

        L'assistant s'en sert pour montrer les événements et laisser choisir
        le client et le produit avant toute écriture.
        """
        address = str(url or "").strip()
        empty = {"text": "", "url": address, "notes": [], "errors": []}
        if address.lower().startswith("webcal://"):
            rest = address[9:]
            host = rest.split("/", 1)[0].split(":", 1)[0].strip("[]").lower()
            scheme = "http" if host in ("127.0.0.1", "localhost", "::1") else "https"
            address = scheme + "://" + rest
        if not address.lower().startswith(("http://", "https://")):
            empty["errors"] = ["Adresse invalide : utilisez une URL http(s) ou "
                               "webcal:// d'un agenda iCalendar."]
            return empty
        try:
            response, ssl_note = self._open_calendar_url(address, timeout)
            with response:
                payload = response.read(8 * 1024 * 1024)
                charset = response.headers.get_content_charset() or "utf-8"
        except Exception as exc:
            empty["errors"] = [f"Téléchargement impossible : {exc}"]
            return empty
        try:
            text = payload.decode(charset, errors="replace")
        except LookupError:
            text = payload.decode("utf-8", errors="replace")
        return {
            "text": text, "url": address,
            "notes": [ssl_note] if ssl_note else [], "errors": [],
        }

    @staticmethod
    def _calendar_cafiles():
        """Fichiers de certificats utilisables quand Python n'en trouve pas.

        Sur macOS, un Python installé hors du système ne charge pas toujours
        les racines du trousseau : la lecture d'une adresse Google/iCloud
        échouait alors avec CERTIFICATE_VERIFY_FAILED. On essaie certifi puis
        les emplacements habituels de macOS et de Homebrew.
        """
        files = []
        try:
            import certifi
            path = certifi.where()
            if path and os.path.isfile(path):
                files.append(path)
        except Exception:
            pass
        for path in ("/etc/ssl/cert.pem",
                     "/usr/local/etc/openssl/cert.pem",
                     "/usr/local/etc/openssl@3/cert.pem",
                     "/opt/homebrew/etc/openssl@3/cert.pem",
                     "/opt/homebrew/etc/ca-certificates/cert.pem"):
            if os.path.isfile(path) and path not in files:
                files.append(path)
        return files

    def _open_calendar_url(self, address, timeout):
        """Ouvre une adresse iCalendar, avec repli sur les racines du Mac."""
        request = urllib.request.Request(
            address, headers={"User-Agent": "Gestion Plus/1.0",
                              "Accept": "text/calendar, text/plain, */*"})
        try:
            return urllib.request.urlopen(request, timeout=timeout), ""
        except urllib.error.URLError as exc:
            reason = getattr(exc, "reason", exc)
            if not isinstance(reason, ssl.SSLError):
                raise
        last_error = None
        for cafile in self._calendar_cafiles():
            try:
                context = ssl.create_default_context(cafile=cafile)
                return (urllib.request.urlopen(request, timeout=timeout,
                                               context=context), "")
            except urllib.error.URLError as exc:
                last_error = exc
                if not isinstance(getattr(exc, "reason", exc), ssl.SSLError):
                    raise
            except ssl.SSLError as exc:
                last_error = exc
        # Dernier recours : l'agenda est public et lu en lecture seule, mais
        # on le signale explicitement dans le rapport plutôt que de laisser
        # l'utilisateur devant un échec incompréhensible.
        try:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
            response = urllib.request.urlopen(request, timeout=timeout,
                                              context=context)
            return response, (
                "Certificats du système introuvables : la lecture de l'agenda "
                "s'est faite sans vérification du certificat (lecture seule).")
        except Exception:
            if last_error is not None:
                raise last_error
            raise

    def planning_import_url(self, url, timeout=15):
        """Lit un agenda publié à une adresse .ics (Google, Outlook, CalDAV).

        Google Agenda expose une « adresse secrète au format iCal » dans les
        paramètres du calendrier ; Outlook permet aussi de publier un flux
        iCalendar. Aucun identifiant n'est demandé : l'adresse doit être
        accessible en lecture.
        """
        fetched = self.planning_fetch_url(url, timeout=timeout)
        if fetched.get("errors"):
            return {"events": 0, "updated": 0, "created": 0, "unchanged": 0,
                    "skipped": 0, "locked": 0,
                    "notes": list(fetched.get("notes") or []),
                    "url": fetched.get("url", ""),
                    "errors": list(fetched.get("errors") or []),
                    "calendar_name": ""}
        report = self.planning_import_ics(fetched.get("text", ""))
        report["url"] = fetched.get("url", "")
        for note in reversed(fetched.get("notes") or []):
            report.setdefault("notes", []).insert(0, note)
        return report

    def planning_sync_folder(self, folder):
        """Synchronise par un dossier partagé (Drive, OneDrive, réseau...).

        L'application relit d'abord le fichier présent (modifications faites
        dans l'agenda externe), puis réécrit l'agenda fusionné. Le fichier
        garde un nom fixe pour que Google Drive ou OneDrive le synchronise.
        """
        folder = os.path.abspath(os.path.expanduser(str(folder or "").strip()))
        if not folder:
            raise ValueError("Choisissez un dossier de synchronisation.")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, calendar_sync.CALENDAR_FILE)
        legacy = os.path.join(folder, calendar_sync.LEGACY_CALENDAR_FILE)
        report = {"events": 0, "updated": 0, "created": 0, "unchanged": 0,
                  "skipped": 0, "locked": 0, "errors": [], "notes": [],
                  "calendar_name": "", "read_existing": False}
        # Un dossier synchronisé avec l'ancien nom « compta-plus » est repris
        # une fois : on lit l'ancien fichier, puis on écrit le nouveau nom.
        source = path if os.path.exists(path) else (
            legacy if os.path.exists(legacy) else None)
        if source is not None:
            report = self.planning_import_file(source)
            report["read_existing"] = True
            if source != path:
                report["migrated_from"] = os.path.basename(source)
            try:
                shutil.copy2(source, source + ".bak")
                report["backup"] = source + ".bak"
            except OSError:
                pass
        ics = self.planning_export_ics()
        # Écriture atomique : un dossier iCloud/Drive ne doit jamais voir un
        # fichier à moitié réécrit pendant que l'agenda le relit.
        temp_path = path + ".tmp"
        try:
            with open(temp_path, "w", encoding="utf-8", newline="") as handle:
                handle.write(ics)
            os.replace(temp_path, path)
        except OSError:
            try:
                if os.path.exists(temp_path):
                    os.remove(temp_path)
            except OSError:
                pass
            raise
        report["path"] = path
        report["written"] = True
        # Un abonnement encore branché sur l'ancien nom continue de recevoir
        # les mêmes créneaux ; le nouveau fichier reste la référence.
        if os.path.exists(legacy) and not os.path.islink(legacy):
            try:
                shutil.copy2(path, legacy)
                report["legacy_updated"] = True
            except OSError:
                pass
        info = dict(self.data.get("calendar_sync") or {})
        info.update({
            "folder": folder,
            "last_sync": dt.datetime.now().isoformat(timespec="seconds"),
            "calendar_file": calendar_sync.CALENDAR_FILE,
        })
        self.data["calendar_sync"] = info
        self.save()
        return report

    def planning_invoice_quantity(self, slot):
        """Quantité facturée d'un créneau : la saisie, sinon la durée facturable.

        La fiche enregistre déjà la quantité (durée prévue ou réalisée) ; ce
        calcul sert aussi à la sélection pour annoncer le montant exact qui
        sera facturé, sans dépendre d'une quantité vide.
        """
        return (parse_number((slot or {}).get("quantity"))
                or self.planning_billable_hours(slot))

    def planning_slot_net_amount(self, slot):
        """Montant HT d'un créneau : la valeur calculée, sinon le produit.

        ``NetAmountVatExcluded`` est un membre calculé et en lecture seule de
        l'original (``CreateMembers`` 0x060100A6 / RVA 0x7470A0, IL_0263) :
        Gestion Plus l'enregistre à chaque passage par ``save_planning_slot``.
        Les créneaux d'un dossier plus ancien, ou du jeu de démonstration, n'ont
        pas encore ce champ : le produit quantité × prix le reconstitue.
        """
        stored = (slot or {}).get("net_amount")
        if stored not in (None, ""):
            return round_amount(stored)
        rows = self.planning_items_for(slot)
        if rows:
            return round_amount(sum(parse_number(row.get("quantity"))
                                    * parse_number(row.get("unit_price"))
                                    for row in rows)
                                + self.planning_travel_amount(slot))
        return round_amount(self.planning_invoice_quantity(slot)
                            * parse_number((slot or {}).get("unit_price")))

    def planning_invoice_slot_label(self, slot):
        """Libellé d'une session : date courte et horaire, sous le produit."""
        date = fr_date((slot or {}).get("date"), short=True)
        start = str((slot or {}).get("start") or "").strip()
        end = str((slot or {}).get("end") or "").strip()
        if start and end:
            return f"{date} {start}–{end}"
        if start:
            return f"{date} {start}"
        return date

    def planning_invoice_line_groups(self, slots):
        """Lignes de facture attendues pour une liste de sessions.

        Le propriétaire a demandé que les factures issues de la planification
        soient regroupées par produit, avec les dates des sessions en dessous.
        Les sessions d'un même client, d'un même article et d'un même prix
        tarifaire forment donc une seule ligne : les quantités s'additionnent
        et les dates restent listées sous l'intitulé. Le prix fait partie de la
        clé pour que deux tarifs différents ne se moyennent jamais en silence
        et que le total de la facture reste exact.
        """
        groups = {}
        order = []
        for slot in slots or []:
            for row in self.planning_items_for(slot):
                vat = round(parse_number(row.get("vat_rate", slot.get("vat_rate", 20))), 2)
                key = (str(slot.get("client_id") or ""),
                       str(row.get("item_id") or ""),
                       round(parse_number(row.get("unit_price")), 6), vat)
                if key not in groups:
                    groups[key] = []
                    order.append(key)
                groups[key].append((slot, row))
            travel = self.planning_travel_amount(slot)
            if travel > 0.0005:
                vat = round(parse_number(slot.get("vat_rate", 20)), 2)
                key = (str(slot.get("client_id") or ""), "__TRAVEL__",
                       round(travel, 6), vat)
                if key not in groups:
                    groups[key] = []
                    order.append(key)
                groups[key].append((slot, {"item_id": "", "quantity": 1.0,
                                           "unit_price": travel, "vat_rate": vat,
                                           "caption": "Frais de déplacement"}))
        lines = []
        for key in order:
            client_id, item_id, price, vat = key
            rows = sorted(groups[key], key=lambda pair: (
                str(pair[0].get("date") or ""), str(pair[0].get("start") or "")))
            item = self.item(item_id) or {}
            caption = (item.get("caption", "") or item_id
                       if item_id != "__TRAVEL__" else "Frais de déplacement")
            quantity = round(sum(parse_number(row.get("quantity"))
                                 for _slot, row in rows), 3)
            lines.append({
                "client_id": client_id,
                "item_id": "" if item_id == "__TRAVEL__" else item_id,
                "caption": caption,
                "unit_price": price,
                "quantity": quantity,
                "vat_rate": vat,
                "amount_ht": round_amount(sum(
                    parse_number(row.get("quantity")) * parse_number(row.get("unit_price"))
                    for _slot, row in rows)),
                "dates": [self.planning_invoice_slot_label(slot)
                          for slot, _row in rows],
                "slot_ids": list(dict.fromkeys(s.get("id") for s, _row in rows)),
                "travel": item_id == "__TRAVEL__",
            })
        return lines

    def planning_invoice_selection(self, slot_ids):
        """Analyse une sélection de créneaux avant de la facturer.

        Retient les créneaux facturables, explique pourquoi les autres sont
        ignorés, et calcule les heures, le total HT et les clients concernés.
        Une sélection peut mélanger plusieurs clients : une facture est alors
        créée par client, avec les sessions regroupées par produit et leurs
        dates sous le libellé.
        """
        slots = []
        for slot_id in slot_ids or []:
            slot = self.planning_slot(slot_id)
            if slot and slot not in slots:
                slots.append(slot)
        eligible = []
        skipped = []
        for slot in slots:
            label = str(slot.get("number") or "Créneau")
            if slot.get("status") == "Annulé":
                skipped.append(f"{label} est annulé.")
                continue
            if slot.get("invoice_id"):
                skipped.append(f"{label} est déjà facturé.")
                continue
            partner = self.partner(slot.get("client_id"))
            rows = [row for row in self.planning_items_for(slot)
                    if self.item(row.get("item_id"))]
            if not partner or not rows:
                skipped.append(f"{label} n'a plus de client ou d'article.")
                continue
            if int(partner.get("active_state", 0)) == 2:
                skipped.append(f"{partner.get('name', '')} est bloqué : facture impossible.")
                continue
            eligible.append(slot)
        groups = {}
        for slot in eligible:
            groups.setdefault(slot.get("client_id"), []).append(slot)
        line_groups = self.planning_invoice_line_groups(eligible)
        hours = round2(sum(self.planning_duration_hours(s) for s in eligible))
        total = round2(sum(self.planning_slot_net_amount(s) for s in eligible))
        return {
            "selected": slots,
            "eligible": eligible,
            "skipped": skipped,
            "groups": groups,
            "line_groups": line_groups,
            "line_count": len(line_groups),
            "clients": len(groups),
            "hours": hours,
            "total": total,
            "not_done": [s for s in eligible if s.get("status") != "Réalisé"],
        }

    def planning_month_bounds(self, day=None):
        """Bornes du mois civil d'une date (1er jour, dernier jour inclus)."""
        day = parse_date(day) or today()
        start = day.replace(day=1)
        if start.month == 12:
            next_start = start.replace(year=start.year + 1, month=1, day=1)
        else:
            next_start = start.replace(month=start.month + 1, day=1)
        return start, next_start - dt.timedelta(days=1)

    def planning_period_selection(self, start, end, filters=None, only_done=False):
        """Analyse une période de facturation (mois ou dates choisies).

        La personne a demandé de pouvoir facturer « au mois, ou à la période
        sélectionnée, avec une date de début et une date de fin ». Ce rapport
        reprend exactement la sélection multi-créneaux existante : une facture
        par client, les sessions regroupées par produit. ``only_done`` limite
        aux sessions marquées Réalisé, qui est le défaut de l'assistant de
        facturation.
        """
        start = parse_date(start) or today()
        end = parse_date(end) or start
        if end < start:
            start, end = end, start
        slots = self.planning_slots_between(start, end, filters)
        if only_done:
            slots = [s for s in slots if s.get("status") == "Réalisé"]
        report = self.planning_invoice_selection(
            [s.get("id") for s in slots])
        report["start"] = start
        report["end"] = end
        report["only_done"] = bool(only_done)
        report["period_slots"] = slots
        return report

    def invoice_planning_period(self, start, end, filters=None,
                                only_done=False):
        """Facture tous les créneaux facturables d'une période.

        Retourne le rapport (pour l'écran et le test) puis les factures
        créées. Les créneaux déjà facturés, annulés ou liés à un client
        bloqué restent ignorés avec leur motif ; le reste est facturé par
        client, comme la sélection manuelle.
        """
        report = self.planning_period_selection(
            start, end, filters=filters, only_done=only_done)
        ids = [s.get("id") for s in report.get("eligible", [])]
        invoices, messages = self.invoice_planning_slots(ids)
        return report, invoices, messages

    def invoice_planning_slots(self, slot_ids):
        """Facture les créneaux sélectionnés, un brouillon par client.

        Les sessions sont regroupées par produit (et par prix) : une seule
        ligne porte le total des quantités, et les dates des sessions sont
        stockées dans ``planning_dates`` pour être imprimées sous l'intitulé.
        Une facture est validée si le dossier le permet ; sinon elle reste en
        brouillon, prête à être contrôlée dans la fiche document. Un créneau
        déjà facturé, annulé ou rattaché à un client bloqué est ignoré et
        expliqué, sans faire échouer le reste de la sélection.
        """
        report = self.planning_invoice_selection(slot_ids)
        slots = report["selected"]
        if not slots:
            return [], ["Aucun créneau sélectionné."]
        groups = report["groups"]
        line_groups = report["line_groups"]
        skipped = list(report["skipped"])
        invoices = []
        messages = []
        for client_id, group in groups.items():
            doc_id = self.new_document(2, client_id, date=today(), save=False)
            doc = self.doc(doc_id)
            doc["reference"] = "Planification"
            doc["number"] = self.assign_number(doc, final=False)
            doc["notes"] = ("Sessions de formation réservées dans la planification "
                            "et facturées au tarif du produit.")
            for line_group in [g for g in line_groups
                               if g.get("client_id") == client_id]:
                line = self.add_line_to_doc(
                    doc_id, line_group.get("item_id"),
                    qty=line_group.get("quantity"),
                    pu=line_group.get("unit_price"), save=False,
                    vat=line_group.get("vat_rate", 20),
                    caption=line_group.get("caption", ""))
                if line:
                    line["planning_dates"] = list(line_group.get("dates") or [])
                    line["planning_slot_ids"] = list(line_group.get("slot_ids") or [])
                    line["planning_travel"] = bool(line_group.get("travel"))
                    if line["planning_slot_ids"]:
                        line["planning_slot_id"] = line["planning_slot_ids"][0]
            # Aucune validation automatique : la facture de planification reste
            # un brouillon, que seul l'utilisateur valide depuis sa fiche. Une
            # transformation de document peut, elle, valider la pièce d'origine
            # après un avertissement explicite.
            ok, msg = self.save_document(doc_id, recalc=False)
            doc = self.doc(doc_id) or doc
            number = doc.get("number") or "brouillon"
            for slot in group:
                slot["invoice_id"] = doc_id
                slot["invoice_number"] = number
                slot["to_invoice"] = False
                slot["updated"] = dt.datetime.now().isoformat(timespec="seconds")
                slot.setdefault("history", []).append({
                    "date": slot["updated"], "user": "Administrateur",
                    "action": "Facturation",
                    "detail": f"Facture {number} · {money(doc.get('totals', {}).get('amount_ttc', 0))}",
                })
            invoices.append(doc_id)
            messages.append(f"Facture {number} créée en brouillon pour "
                            f"{len(group)} créneau(x). Vérifiez-la puis validez-la "
                            "depuis sa fiche.")
        if skipped:
            messages.extend(skipped)
        if invoices:
            self.log("Facturation de la planification",
                     ", ".join(str(n) for n in invoices), ",".join(invoices))
        self.save()
        return invoices, messages

    def planning_quote_slots(self, slot_ids):
        """Transforme des créneaux planifiés en devis, un brouillon par client.

        Même regroupement que la facturation (une ligne par produit, dates des
        sessions sous le libellé), mais la pièce créée est un devis : elle
        n'éteint pas la réservation et les créneaux restent facturables. Les
        dates sont conservées dans ``planning_dates`` pour l'impression.
        """
        report = self.planning_invoice_selection(slot_ids)
        slots = report["selected"]
        if not slots:
            return [], ["Aucun créneau sélectionné."]
        groups = report["groups"]
        line_groups = report["line_groups"]
        skipped = list(report["skipped"])
        quotes = []
        messages = []
        for client_id, group in groups.items():
            doc_id = self.new_document(1, client_id, date=today(), save=False)
            doc = self.doc(doc_id)
            doc["reference"] = "Prestation planifiée"
            doc["number"] = self.assign_number(doc, final=False)
            doc["notes"] = ("Sessions réservées dans la planification, reprises "
                            "dans ce devis au tarif du produit.")
            for line_group in [g for g in line_groups
                               if g.get("client_id") == client_id]:
                line = self.add_line_to_doc(
                    doc_id, line_group.get("item_id"),
                    qty=line_group.get("quantity"),
                    pu=line_group.get("unit_price"), save=False,
                    vat=line_group.get("vat_rate", 20),
                    caption=line_group.get("caption", ""))
                if line:
                    line["planning_dates"] = list(line_group.get("dates") or [])
                    line["planning_slot_ids"] = list(line_group.get("slot_ids") or [])
                    line["planning_travel"] = bool(line_group.get("travel"))
                    if line["planning_slot_ids"]:
                        line["planning_slot_id"] = line["planning_slot_ids"][0]
            ok, msg = self.save_document(doc_id, recalc=False)
            doc = self.doc(doc_id) or doc
            number = doc.get("number") or "brouillon"
            for slot in group:
                slot["quote_id"] = doc_id
                slot["quote_number"] = number
                slot["updated"] = dt.datetime.now().isoformat(timespec="seconds")
                slot.setdefault("history", []).append({
                    "date": slot["updated"], "user": "Administrateur",
                    "action": "Transfert en devis",
                    "detail": f"Devis {number}",
                })
            quotes.append(doc_id)
            messages.append(f"Devis {number} créé en brouillon pour "
                            f"{len(group)} créneau(x) de "
                            f"{(self.partner(client_id) or {}).get('name', client_id)}.")
        if skipped:
            messages.extend(skipped)
        if quotes:
            self.log("Transfert de la planification en devis",
                     ", ".join(str(q) for q in quotes), ",".join(quotes))
        self.save()
        return quotes, messages

    # -- reprise comptable : balance et échéances de l'année précédente ----
    def opening_balance_rows(self):
        return list(self.data.setdefault("opening_balance", []))

    def opening_commitment_rows(self, kind=None):
        rows = list(self.data.setdefault("opening_commitments", []))
        if kind:
            rows = [row for row in rows if str(row.get("kind")) == str(kind)]
        return sorted(rows, key=lambda row: (str(row.get("due_date") or ""),
                                             str(row.get("number") or "")))

    def opening_balance_totals(self):
        debit = round_amount(sum(parse_number(row.get("debit"))
                                 for row in self.opening_balance_rows()))
        credit = round_amount(sum(parse_number(row.get("credit"))
                                 for row in self.opening_balance_rows()))
        return {"debit": debit, "credit": credit,
                "balance": round_amount(debit - credit),
                "rows": len(self.opening_balance_rows()),
                "commitments": len(self.opening_commitment_rows()),
                "open": len([row for row in self.opening_commitment_rows()
                             if not row.get("lettered")])}

    def save_opening_entries(self, balance_rows, commitment_rows, replace=True):
        """Reprend une balance d'ouverture et des échéances antérieures.

        Aucune facture n'est recréée : les lignes restent des « reprises » et
        le lettrage ne touche ni aux stocks, ni aux règlements, ni au chiffre
        d'affaires. Les doublons d'échéance (même tiers, même numéro, même
        échéance) sont ignorés plutôt que dupliqués.
        """
        # Un import de balance ne doit pas effacer les échéances déjà reprises,
        # et inversement. Le remplacement ne s'applique donc qu'au côté qui
        # apporte des lignes ; `clear_opening_entries` vide les deux.
        existing = ([] if (replace and commitment_rows)
                    else list(self.opening_commitment_rows()))
        seen = {(str(row.get("kind")), str(row.get("partner_id")),
                 str(row.get("number")).casefold(), str(row.get("due_date")))
                for row in existing}
        added = 0
        skipped = 0
        for raw in commitment_rows or []:
            kind = str(raw.get("kind") or "customer").strip().lower()
            if kind not in ("customer", "supplier"):
                kind = "customer"
            partner_id = str(raw.get("partner_id") or "").strip()
            if partner_id and not self.partner(partner_id):
                skipped += 1
                continue
            number = str(raw.get("number") or "").strip()
            due = str(raw.get("due_date") or raw.get("date") or "").strip()
            amount = round_amount(raw.get("amount"))
            key = (kind, partner_id, number.casefold(), due)
            if key in seen:
                skipped += 1
                continue
            seen.add(key)
            existing.append({
                "id": uid("OUV"),
                "kind": kind,
                "partner_id": partner_id,
                "partner_name": str(raw.get("partner_name") or
                                    (self.partner(partner_id) or {}).get("name") or ""),
                "number": number,
                "date": str(raw.get("date") or ""),
                "due_date": due,
                "amount": amount,
                "remaining": (round_amount(raw.get("remaining"))
                              if raw.get("remaining") not in (None, "") else amount),
                "account": str(raw.get("account") or
                               ("411000" if kind == "customer" else "401000")),
                "lettered": False,
                "letter_ref": "",
                "created": dt.datetime.now().isoformat(timespec="seconds"),
            })
            added += 1
        if replace and balance_rows:
            balance = []
        else:
            balance = list(self.data.get("opening_balance") or [])
        for raw in balance_rows or []:
            account = _account_text(raw.get("account"))[:15]
            if not account:
                continue
            balance.append({
                "id": uid("BAL"),
                "account": account,
                "label": str(raw.get("label") or "").strip(),
                "debit": round_amount(raw.get("debit")),
                "credit": round_amount(raw.get("credit")),
                "analytic": str(raw.get("analytic") or "").strip(),
                "partner_id": str(raw.get("partner_id") or "").strip(),
                "date": str(raw.get("date") or ""),
            })
        self.data["opening_balance"] = balance
        self.data["opening_commitments"] = existing
        self.log("Reprise comptable", f"{len(balance)} ligne(s) de balance, "
                 f"{added} échéance(s) reprise(s), {skipped} ignorée(s)", "")
        self.save()
        return {"balance": len(balance), "commitments": added,
                "skipped": skipped, "total": len(existing)}

    def letter_opening_entries(self, commitment_ids, reference=""):
        """Lettre des échéances reprises, sans créer de facture ni d'écriture."""
        ids = [str(i) for i in (commitment_ids or []) if i]
        if len(ids) < 2:
            return False, "Sélectionnez au moins deux échéances à lettrer."
        rows = [row for row in self.opening_commitment_rows()
                if str(row.get("id")) in ids]
        if len(rows) < 2:
            return False, "Ces échéances sont introuvables."
        kinds = {str(row.get("kind")) for row in rows}
        if len(kinds) > 1:
            return False, "Lettrez ensemble des échéances de même nature (client ou fournisseur)."
        ref = str(reference or "").strip() or f"OUV-{len(self.data.setdefault('opening_lettering', [])) + 1:04d}"
        amount = round_amount(sum(parse_number(row.get("remaining", row.get("amount")))
                                  for row in rows))
        for row in rows:
            row["lettered"] = True
            row["letter_ref"] = ref
            row["lettered_at"] = dt.datetime.now().isoformat(timespec="seconds")
        entry = {"id": uid("LET"), "ref": ref, "kind": rows[0].get("kind"),
                 "ids": [row.get("id") for row in rows],
                 "amount": amount,
                 "date": dt.datetime.now().isoformat(timespec="seconds"),
                 "user": "Administrateur",
                 "source": "Reprise comptable"}
        self.data["opening_lettering"].append(entry)
        self.log("Lettrage de reprise", f"{ref} · {len(rows)} échéance(s) · {money(amount)}", ref)
        self.save()
        return True, f"{len(rows)} échéance(s) lettrée(s) sous la référence {ref}."

    def unletter_opening_entries(self, commitment_ids):
        ids = {str(i) for i in (commitment_ids or [])}
        touched = [row for row in self.opening_commitment_rows()
                   if str(row.get("id")) in ids and row.get("lettered")]
        if not touched:
            return False, "Aucune échéance lettrée dans la sélection."
        refs = {row.get("letter_ref") for row in touched}
        for row in touched:
            row["lettered"] = False
            row["letter_ref"] = ""
            row.pop("lettered_at", None)
        self.data["opening_lettering"] = [
            entry for entry in self.data.get("opening_lettering", [])
            if entry.get("ref") not in refs]
        self.save()
        return True, f"{len(touched)} échéance(s) délettrée(s)."

    def clear_opening_entries(self):
        self.data["opening_balance"] = []
        self.data["opening_commitments"] = []
        self.data["opening_lettering"] = []
        self.save()

    def partner_initial_amount(self, partner_id):
        """Encours initial reporté du tiers (EBP ThirdEntityBase.InitialAmount).

        Lu dans ThirdEntityBase.ApplyChangedMember (0x0600D743 / RVA 6226864,
        IL_03F1-0528) : CurrentAmount et ExtendedCurrentAmount sont ajustés de
        InitialAmount avant le recalcul de l'encours. Gestion Plus le stocke sur
        la fiche et l'ajoute aux échéances ouvertes.
        """
        p = self.partner(partner_id)
        if not p or p.get("kind") != "customer":
            return 0.0
        return parse_number(p.get("initial_amount"))

    def partner_current_amount(self, partner_id):
        """Encours courant = encours initial + solde des échéances client."""
        return round2(self.partner_initial_amount(partner_id) + sum(
            parse_number(c.get("remaining")) for c in self.commitments
            if c.get("partner_id") == partner_id and c.get("kind") == "customer"))

    def partner_balance(self, partner_id):
        return self.partner_current_amount(partner_id)

    def partner_exceed_amount(self, partner_id):
        """Dépassement d'encours, formule de ThirdEntityBase.CalculateExceedAmount.

        Token 0x0600D75B / RVA 6238196 : quand AllowedAmount est renseigné,
        ExceedAmount = max(0, CurrentAmount - AllowedAmount) ; sinon 0.
        Le réglage de dossier IsExtendedExceedAmountControlEnabled peut faire
        comparer ExtendedCurrentAmount à la place de CurrentAmount : Gestion
        Plus n'a pas d'encours étendu, il compare donc l'encours courant.
        """
        p = self.partner(partner_id)
        allowed = parse_number(p.get("allowed_amount")) if p else 0.0
        if allowed <= 0:
            return 0.0
        return round2(max(0.0, self.partner_current_amount(partner_id) - allowed))

    def partner_overdue_commitments(self, partner_id, delay=None):
        """Échéances client en retard de plus de `delay` jours.

        Reproduit CommitmentHelper.HasExceededCommitment (0x06006FB6 /
        RVA 0x32605C) : DueDate <= DateTime.Today.AddDays(-délai), et
        LiquidationType 0, non liquidée, non acompte, BalanceDue > 0. Le délai
        est celui du tiers, DueCommitmentsXDays (CustomerEntity 0x04006920,
        5 par défaut dans le schéma du dossier installé).
        """
        partner = self.partner(partner_id)
        if not partner or partner.get("kind") != "customer":
            return []
        if delay is None:
            delay = partner.get("due_commitments_x_days")
        days = clamp_due_commitments_x_days(delay)
        cutoff = today() - dt.timedelta(days=days)
        out = []
        for c in self.commitments:
            if c.get("partner_id") != partner_id or c.get("kind") != "customer":
                continue
            # Les acomptes (sous-types 4 et 5) sont exclus par IsDeposit = false.
            if int(parse_number(c.get("type"), 0)) in (4, 5):
                continue
            if parse_number(c.get("remaining")) <= 0:
                continue
            due = parse_date(c.get("due_date"))
            if due and due <= cutoff:
                out.append(c)
        return sorted(out, key=lambda c: c.get("due_date", ""))


    def partner_turnover(self, partner_id, year=None):
        year = year or today().year
        total = 0.0
        for d in self.documents:
            if d.get("flow") != "sale" or d.get("partner_id") != partner_id or not d.get("validation_state"):
                continue
            if int(d.get("type", 0)) not in (2, 9):
                continue
            if parse_date(d.get("date"), today()).year != year:
                continue
            total += parse_number(self.document_total(d).get("amount_ht")) * (-1 if is_credit(d.get("type")) else 1)
        return round2(total)

    # -- articles ----------------------------------------------------------
    def save_item(self, payload, item_id=None):
        code = str(payload.get("id", "")).strip().upper()
        caption = str(payload.get("caption", "")).strip()
        if not code:
            return False, "Le code article est obligatoire.", item_id
        if not caption:
            return False, "Le libellé de l'article est obligatoire.", item_id
        existing = self.item(item_id or code)
        created = existing is None
        previous_family = str((existing or {}).get("family") or "")
        for it in self.items:
            if it["id"] == code and (existing is None or it["id"] != existing["id"]):
                return False, "Ce code article existe déjà.", item_id
        if existing is None:
            existing = {
                "id": code, "caption": caption, "type": 0, "family": "Divers",
                "subfamily": "", "description": "", "unit": "U", "unece": "U",
                "usage": "both",
                "purchase_price": 0.0, "conversion": 1.0, "charge_rate": 0.0,
                "margin_rate": 0.0,
                "fixed_mode": "Aucun", "sale_price_ht": 0.0, "vat_rate": 20.0,
                "manage_stock": True, "allow_negative": False, "storehouse": "Dépôt principal",
                "location": "A1", "real_stock": 0.0, "virtual_stock": 0.0,
                "min_stock": 0.0, "max_stock": 0.0, "reorder_level": 0.0, "pump": 0.0,
                "barcode": "", "packaging": 1.0, "weight": 0.0, "volume": 0.0,
                "ecotax": 0.0, "ecotax_deee": 0.0, "stock_destination": "Marchandise",
                "account_sale": DEFAULT_ACCOUNTS["sale_goods"],
                "account_purchase": DEFAULT_ACCOUNTS["purchase_goods"],
                "account_service": DEFAULT_ACCOUNTS["sale_services"],
                "account_purchase_service": DEFAULT_ACCOUNTS["purchase_services"],
                "stock_account": "",
                "stock_variation_account": "",
                "analytic_grid_id": "",
                "analytical_section_id": "",
                "exclude_discount": False, "exclude_financial": False,
                "suppliers": [], "components": [], "image": "", "created": today().isoformat(),
                "archived": False, "archived_at": "",
                "labor_mode": "Taux horaire", "labor_hours": 0.0, "labor_rate": 0.0,
                "labor_forfait": 0.0, "labor_amount": 0.0, "materials_cost": 0.0,
                "overhead_amount": 0.0, "assembly_cost": 0.0,
            }
            self.items.append(existing)
        previous_item = dict(existing)
        existing.update(payload)
        existing["id"] = code
        existing["caption"] = caption
        # Codes de compte d'article en majuscules, sans séparateur.
        for account_key in ("account_sale", "account_purchase", "account_service",
                            "account_purchase_service", "stock_account",
                            "stock_variation_account"):
            if account_key in existing:
                existing[account_key] = _account_text(existing.get(account_key))[:15]
        existing.setdefault("analytical_section_id", "")
        if (existing.get("analytical_section_id")
                and not self.analytical_section(existing["analytical_section_id"])):
            existing["analytical_section_id"] = ""
        existing["type"] = int(payload.get("type", 0))
        # Sélection achat / vente : une valeur inconnue retombe sur « les deux »
        # pour ne jamais rendre une fiche article invisible.
        existing["usage"] = str(existing.get("usage") or "both").strip().lower()
        if existing["usage"] not in ITEM_USAGES:
            existing["usage"] = "both"
        # Comptes de vente / achat : l'original tient une ligne de compte par
        # taux de TVA (ItemAccountSchemaTable) et choisit la colonne bien ou
        # service selon le type d'article. Gestion Plus garde un couple de
        # comptes par nature, mais applique la même sélection bien/service.
        existing.setdefault("account_service", DEFAULT_ACCOUNTS["sale_services"])
        existing.setdefault("account_purchase_service",
                            DEFAULT_ACCOUNTS["purchase_services"])
        if item_is_service(existing):
            existing["account_service"] = (str(existing.get("account_service") or "").strip()
                                           or DEFAULT_ACCOUNTS["sale_services"])
            existing["account_purchase_service"] = (
                str(existing.get("account_purchase_service") or "").strip()
                or DEFAULT_ACCOUNTS["purchase_services"])
        else:
            existing["account_sale"] = (str(existing.get("account_sale") or "").strip()
                                        or DEFAULT_ACCOUNTS["sale_goods"])
            existing["account_purchase"] = (
                str(existing.get("account_purchase") or "").strip()
                or DEFAULT_ACCOUNTS["purchase_goods"])
        # EBP range sur l'article une grille analytique (AnalyticAccounting.GridId).
        # La grille est ici l'axe de la section choisie : on la conserve pour que
        # l'export sache à quel plan la section appartient.
        grid_section = self.analytical_section(existing.get("analytical_section_id"))
        existing["analytic_grid_id"] = (
            (self.analytical_axis_for(grid_section) or {}).get("id", "")
            if grid_section else "")
        if not self.item_family_by_name(existing.get("family")):
            self.ensure_item_families()
        family = self.item_family_by_name(existing.get("family"))
        existing["family_id"] = family["id"] if family else ""
        sub = (self.item_family_by_name(existing.get("subfamily"), family["id"])
               if family else None)
        existing["subfamily_id"] = sub["id"] if sub else ""
        applied_family = []
        family_changed = created or previous_family != str(existing.get("family") or "")
        # À la création, la famille de repli « Divers » ne doit pas écraser les
        # comptes que la personne vient de saisir : elle n'est pas un choix
        # explicite. Les autres familles transmettent, comme l'original.
        if (family and family_changed and not payload.get("skip_family_apply")
                and not (created and str(family.get("name", "")) == "Divers")):
            items_cfg = (self.data.get("settings") or {}).get("items") or {}
            applied_family = apply_family_to_item(
                existing, family,
                copy_empty=bool(items_cfg.get("copy_empty_values_from_family", True)))
            # La famille a pu apporter sa section analytique : la grille de
            # l'article suit la section réellement appliquée.
            grid_section = self.analytical_section(existing.get("analytical_section_id"))
            existing["analytic_grid_id"] = (
                (self.analytical_axis_for(grid_section) or {}).get("id", "")
                if grid_section else "")
        existing["components"] = normalise_components(
            payload.get("components", existing.get("components")))
        for comp in existing["components"]:
            if not parse_number(comp.get("price")):
                linked = self.item(comp.get("item_id"))
                comp["price"] = round2((linked or {}).get("pump") or
                                       (linked or {}).get("purchase_price"))
        existing["labor_mode"] = str(payload.get("labor_mode") or "Taux horaire")
        existing["labor_hours"] = round(parse_number(payload.get("labor_hours")), QTY_DECIMALS)
        existing["labor_rate"] = round2(payload.get("labor_rate"))
        existing["labor_forfait"] = round2(payload.get("labor_forfait"))
        if existing["labor_mode"] == "Forfait":
            existing["labor_amount"] = existing["labor_forfait"]
        else:
            existing["labor_amount"] = round2(
                parse_number(existing.get("labor_hours")) * parse_number(existing.get("labor_rate")))
        existing["materials_cost"] = item_materials_cost(existing)
        existing["overhead_amount"] = item_overhead_amount(existing)
        existing["assembly_cost"] = item_assembly_cost(existing)
        if existing["type"] != 0:
            existing["manage_stock"] = False
        if item_is_assembly(existing):
            existing["stock_destination"] = existing.get("stock_destination") or "Produit fini"
            if existing["components"] or parse_number(existing.get("labor_amount")):
                # `PurchasePrice` de l'original = somme des matières seules ;
                # les frais généraux et la main d'œuvre restent dans `CostPrice`.
                existing["purchase_price"] = existing["materials_cost"]
        existing["updated"] = today().isoformat()
        # Si l'article est la base d'une gamme, ses déclinaisons suivent le
        # nouveau libellé et les nouveaux axes.
        rng = self.range_for_item(code)
        if rng and rng.get("base_item_id") == code:
            self.generate_range_variants(rng["id"])
        # Les brouillons qui utilisent l'article reprennent son libellé, son
        # unité, sa TVA et, si le prix n'a pas été négocié, son nouveau prix.
        updated_docs = 0
        if not created:
            updated_docs = self._refresh_documents_from_item(code, previous_item)
        label = "Ouvrage enregistré" if item_is_assembly(existing) else "Article enregistré"
        self.log(label, f"{code} - {caption}", code)
        self.save()
        message = label + "."
        if updated_docs:
            message += f" {updated_docs} document(s) mis à jour."
        return True, message, code

    def item_is_used(self, item_id):
        """Vrai si l'article figure dans une pièce, un ouvrage ou un mouvement."""
        if any(any(l.get("item_id") == item_id for l in d.get("lines", []))
               for d in self.documents):
            return True
        if any(any((c or {}).get("item_id") == item_id for c in (it.get("components") or []))
               for it in self.items):
            return True
        if any(m.get("item_id") == item_id for m in self.data.get("stock_movements", [])):
            return True
        if any(it.get("variant_of") == item_id for it in self.items):
            return True
        return False

    def archive_item(self, item_id, archived=True):
        it = self.item(item_id)
        if not it:
            return False, "Article introuvable."
        it["archived"] = bool(archived)
        it["archived_at"] = (dt.datetime.now().isoformat(timespec="seconds")
                             if archived else "")
        self.log("Archivage article" if archived else "Désarchivage article",
                 f"{it.get('id', '')} - {it.get('caption', '')}", it.get("id", ""))
        self.save()
        return True, (f"Article {it.get('caption', '')} archivé." if archived
                      else f"Article {it.get('caption', '')} réactivé.")

    def delete_item(self, item_id):
        it = self.item(item_id)
        if not it:
            return False, "Article introuvable."
        parents = self.item_nomenclature_parents(item_id)
        if parents:
            return False, ("Cet article entre dans la nomenclature de "
                           + ", ".join(str(parent["id"]) for parent in parents)
                           + " : sa suppression est refusée tant que l'article parent "
                           "n'est pas purgé avec lui.")
        if self.item_is_used(item_id):
            return False, ("Cet article est utilisé dans des documents, un ouvrage "
                           "ou des mouvements de stock : sa suppression est refusée. "
                           "Archivez la fiche pour la retirer du catalogue.")
        if parse_number(it.get("real_stock")):
            return False, ("Cet article porte encore un stock : sa suppression est "
                           "refusée. Archivez-le ou ramenez son stock à zéro.")
        self.items.remove(it)
        # Une liaison vers un article supprimé deviendrait orpheline : on la
        # retire des fiches clients, sans toucher aux autres articles liés.
        for partner in self.partners:
            links = normalise_linked_items(partner.get("linked_items") or [])
            if any(row.get("item_id") == item_id for row in links):
                partner["linked_items"] = [row for row in links
                                           if row.get("item_id") != item_id]
        self.log("Suppression article", f"{it['id']} - {it['caption']}", it["id"])
        self.save()
        return True, "Article supprimé."

    def delete_items(self, item_ids):
        """Supprime plusieurs articles ; ceux qui sont utilisés sont archivés.

        La suppression définitive reste refusée pour un article présent dans
        une pièce, une nomenclature ou un mouvement, ou qui porte encore du
        stock. Un lot supprime donc les articles libres et met les autres en
        sommeil archivé, sans jamais perdre de document.
        """
        ids = []
        for item_id in item_ids or []:
            text = str(item_id or "").strip()
            if text and text not in ids:
                ids.append(text)
        deleted, archived, missing = [], [], []
        removed_ids = set()
        for item_id in ids:
            item = self.item(item_id)
            if item is None:
                missing.append(item_id)
                continue
            parents = self.item_nomenclature_parents(item_id)
            used = bool(parents or self.item_is_used(item_id)
                        or parse_number(item.get("real_stock")))
            if used:
                item["archived"] = True
                item["archived_at"] = dt.datetime.now().isoformat(
                    timespec="seconds")
                archived.append(item["id"])
                continue
            self.items.remove(item)
            removed_ids.add(item["id"])
            deleted.append(item["id"])
        if removed_ids:
            for partner in self.partners:
                links = normalise_linked_items(partner.get("linked_items") or [])
                if any(row.get("item_id") in removed_ids for row in links):
                    partner["linked_items"] = [
                        row for row in links
                        if row.get("item_id") not in removed_ids]
        if deleted or archived:
            self.log(
                "Suppression groupée d'articles",
                f"{len(deleted)} supprimé(s), {len(archived)} archivé(s) : "
                + ", ".join(deleted + archived))
            self.save()
        return {
            "deleted": len(deleted), "archived": len(archived),
            "missing": len(missing), "deleted_ids": deleted,
            "archived_ids": archived, "missing_ids": missing,
        }

    # --- Purge des articles (règles lues dans ItemPurgeOperation) ----------
    # EBP 24.1, EBP.Invoicing.Module.dll :
    #  · ItemPurgeOperationEntity.CreateMembers 0x06008FF5 / RVA 0x41C3A4 :
    #    ItemPurgeType vaut 1 (suppression) ou 2 (mise en sommeil), non
    #    nullable, DefaultExpression = 2.
    #  · GetsItemsFromSettingFilters 0x06008FEA / RVA 0x41BA48 : en mise en
    #    sommeil, la requête ne retient que ActiveState = 0 (fiches actives).
    #  · SetItemInSleeping 0x06008FE9 / RVA 0x41B97C : ActiveState passe à 1
    #    puis Save ; aucun contrôle de document.
    #  · UpdateWithItemsUsedInDocuments 0x06008FE7 / RVA 0x41B34C : en
    #    suppression, une fiche présente dans une ligne de pièce (vente,
    #    achat, stock) est écartée ; ShowUnsoldItems (défaut faux) limite les
    #    pièces retenues à la fenêtre DateFrom..DateTo.
    #  · UpdateItemsToPurge 0x06008FEB / RVA 0x41BC00 : une fiche utilisée
    #    dans une nomenclature ne part que si son parent part aussi ; 20
    #    passes au plus, sinon la purge est abandonnée (null).
    # Gestion Plus nomme « archivé » l'état « en sommeil » d'EBP et conserve
    # `active_state` (0 actif, 1 en sommeil) pour la traçabilité.
    def item_nomenclature_parents(self, item_id):
        """Articles dont la nomenclature contient cet article."""
        parents = []
        for parent in self.items:
            if parent.get("id") == item_id:
                continue
            for component in (parent.get("components") or []):
                if (component or {}).get("item_id") == item_id:
                    parents.append(parent)
                    break
        return parents

    def item_document_usage(self, item_id, date_from=None, date_to=None):
        """Pièces de vente / achat / stock qui portent l'article."""
        numbers = []
        for doc in self.documents:
            if doc.get("cancelled"):
                continue
            if not any((line or {}).get("item_id") == item_id
                       for line in (doc.get("lines") or [])):
                continue
            if date_from or date_to:
                day = str(doc.get("date") or "")[:10]
                if not day:
                    continue
                if date_from and day < str(date_from)[:10]:
                    continue
                if date_to and day > str(date_to)[:10]:
                    continue
            numbers.append(str(doc.get("number") or doc.get("id") or ""))
        for movement in self.data.get("stock_movements") or []:
            if movement.get("item_id") == item_id:
                numbers.append(str(movement.get("number") or "mouvement de stock"))
                break
        return [number for number in numbers if number]

    def purge_items(self, mode=ITEM_PURGE_SLEEP, include_goods=True,
                    include_services=True, include_nomenclatures=True,
                    include_active=True, include_sleeping=True,
                    exclude_item_without_stock=False, family=None,
                    supplier_id=None, vat_rate=None, created_from=None,
                    created_to=None, show_unsold_items=False,
                    date_from=None, date_to=None, item_ids=None,
                    dry_run=False):
        """Applique la purge EBP (suppression ou mise en sommeil) et rend un compte."""
        purge_type = item_purge_mode(mode)
        report = {"ok": False, "mode": purge_type,
                  "mode_label": ITEM_PURGE_TYPES.get(purge_type, ""),
                  "selected": 0, "purged": 0, "deleted": 0, "slept": 0,
                  "refused": [], "dry_run": bool(dry_run), "rounds": 0}
        if purge_type is None:
            report["error"] = ("Type de purge inconnu : choisissez 1 "
                               "(suppression) ou 2 (mise en sommeil).")
            report["report"] = report["error"]
            return report
        wanted = {str(value) for value in item_ids} if item_ids else None
        chosen = []
        for item in self.items:
            item_id = str(item.get("id") or "")
            if not item_id or (wanted is not None and item_id not in wanted):
                continue
            archived = bool(item.get("archived"))
            # Mise en sommeil : l'original ne sélectionne que les actives.
            if purge_type == ITEM_PURGE_SLEEP and archived:
                continue
            if archived and not include_sleeping:
                continue
            if not archived and not include_active:
                continue
            group = item_usage_group(item)
            if group == "goods" and not include_goods:
                continue
            if group == "service" and not include_services:
                continue
            if group == "nomenclature" and not include_nomenclatures:
                continue
            if exclude_item_without_stock and parse_number(item.get("real_stock")) == 0:
                continue
            if family and str(item.get("family") or "") != str(family):
                continue
            if supplier_id:
                links = [str((link or {}).get("partner_id") or "")
                         for link in (item.get("suppliers") or [])]
                if str(supplier_id) not in links:
                    continue
            if vat_rate is not None and abs(parse_number(item.get("vat_rate"))
                                            - parse_number(vat_rate)) > 1e-9:
                continue
            created = str(item.get("created") or "")[:10]
            if created_from and (not created or created < str(created_from)[:10]):
                continue
            if created_to and (not created or created > str(created_to)[:10]):
                continue
            chosen.append(item)
        report["selected"] = len(chosen)

        if purge_type == ITEM_PURGE_SLEEP:
            report.update({"ok": True, "purged": len(chosen), "slept": len(chosen)})
            if chosen and not dry_run:
                stamp = dt.datetime.now().isoformat(timespec="seconds")
                for item in chosen:
                    item["archived"] = True
                    item["archived_at"] = stamp
                    item["active_state"] = 1
                self.log("Purge des articles",
                         f"Mise en sommeil de {len(chosen)} fiche(s)", "")
                self.save()
            report["report"] = (
                f"Purge des articles — {report['mode_label']}\n"
                f"{len(chosen)} fiche(s) examinée(s), {len(chosen)} mise(s) en "
                f"sommeil, 0 refusée(s).")
            return report

        window_from = date_from if show_unsold_items else None
        window_to = date_to if show_unsold_items else None
        deletable = {}
        for item in chosen:
            usage = self.item_document_usage(item["id"], window_from, window_to)
            if usage:
                report["refused"].append({
                    "id": item["id"], "caption": item.get("caption", ""),
                    "reason": "documents",
                    "detail": ("utilisé dans " + _purge_number_text(usage)
                               if len(usage) > 1 else
                               f"utilisé dans la pièce {usage[0]}")})
                continue
            stock = parse_number(item.get("real_stock"))
            if stock:
                report["refused"].append({
                    "id": item["id"], "caption": item.get("caption", ""),
                    "reason": "stock",
                    "detail": f"stock restant {stock:g}"})
                continue
            deletable[item["id"]] = item
        parents = {item_id: self.item_nomenclature_parents(item_id)
                   for item_id in deletable}
        changed = True
        while changed and report["rounds"] < 20:
            changed = False
            report["rounds"] += 1
            for item_id in list(deletable):
                outside = [parent for parent in parents[item_id]
                           if parent["id"] not in deletable]
                if not outside:
                    continue
                report["refused"].append({
                    "id": item_id, "caption": deletable[item_id].get("caption", ""),
                    "reason": "nomenclature",
                    "detail": ("entre dans la nomenclature de "
                               + ", ".join(str(parent["id"]) for parent in outside)
                               + ", qui n'est pas dans la purge")})
                del deletable[item_id]
                changed = True
        report.update({"ok": True, "purged": len(deletable),
                       "deleted": len(deletable)})
        if deletable and not dry_run:
            for item in list(deletable.values()):
                if item in self.items:
                    self.items.remove(item)
            # Une liaison vers un article purgé deviendrait orpheline.
            for partner in self.partners:
                links = normalise_linked_items(partner.get("linked_items") or [])
                kept = [row for row in links
                        if row.get("item_id") not in deletable]
                if len(kept) != len(links):
                    partner["linked_items"] = kept
            self.log("Purge des articles",
                     f"Suppression de {len(deletable)} fiche(s)", "")
            self.save()
        lines = [f"Purge des articles — {report['mode_label']}",
                 (f"{len(chosen)} fiche(s) examinée(s), {report['purged']} "
                  f"traitée(s), {len(report['refused'])} refusée(s).")]
        for row in report["refused"][:20]:
            lines.append(f"· {row['id']} — {row['caption']} : {row['detail']}")
        if len(report["refused"]) > 20:
            lines.append(f"… et {len(report['refused']) - 20} autre(s).")
        report["report"] = "\n".join(lines)
        return report

    def stock_value(self, item):
        # StockValue de l'original = RealStock x Pump, en précision prix (5).
        return round_half_away(
            parse_number(item.get("real_stock"))
            * parse_number(item.get("pump") or item.get("purchase_price")),
            PRICE_DECIMALS)

    def adjust_stock(self, item_id, qty, cost=0.0, reason="Ajustement manuel",
                     stock_charge_amount=0.0):
        it = self.item(item_id)
        if not it:
            return False, "Article introuvable."
        qty = parse_number(qty)
        if qty == 0:
            return False, "La quantité doit être différente de zéro."
        old = parse_number(it.get("real_stock"))
        cost = parse_number(cost) or parse_number(it.get("pump"))
        if qty > 0:
            it["pump"] = pump_after_stock_entry(
                old, it.get("pump"), qty, cost,
                stock_charge_amount=stock_charge_amount)
        it["real_stock"] = round(old + qty, 3)
        it["virtual_stock"] = round(parse_number(it.get("virtual_stock")) + qty, 3)
        self._record_stock_movement(
            None, it, qty, cost,
            stock_charge_amount=stock_charge_amount)
        movement = self.data["stock_movements"][0]
        movement["source"] = "manual"
        movement["document"] = reason
        movement["date"] = iso(today())
        self.log("Mouvement de stock", f"{it['id']} {qty:+} - {reason}", it["id"])
        self.save()
        return True, "Mouvement enregistré."

    def low_stock(self):
        return [it for it in self.items if not it.get("archived")
                and int(it.get("type", 0)) == 0 and it.get("manage_stock")
                and parse_number(it.get("real_stock")) <= parse_number(it.get("reorder_level"))]

    def replenishable_items(self):
        """Articles sous le seuil qui peuvent réellement être achetés.

        Un article réservé aux ventes n'entre pas dans une commande
        fournisseur : il reste signalé en stock bas, mais ne peut pas être
        réapprovisionné par ce circuit.
        """
        return [it for it in self.low_stock() if item_allowed_in_flow(it, "purchase")]

    # -- gammes de produits et déclinaisons --------------------------------
    def range_by_id(self, range_id):
        for r in self.ranges:
            if r.get("id") == range_id:
                return r
        return None

    def range_for_item(self, item_id):
        it = self.item(item_id)
        if not it:
            return None
        if it.get("range_id"):
            return self.range_by_id(it["range_id"])
        for r in self.ranges:
            if r.get("base_item_id") == item_id:
                return r
        return None

    def range_items(self, range_id):
        return [it for it in self.items if it.get("range_id") == range_id]

    def _next_range_id(self):
        best = 0
        for r in self.ranges:
            rid = str(r.get("id", ""))
            if rid.startswith("GAM") and rid[3:].isdigit():
                best = max(best, int(rid[3:]))
        return f"GAM{best + 1:03d}"

    def _normalise_range_options(self, options):
        out = []
        for raw in options or []:
            if not isinstance(raw, dict):
                continue
            name = str(raw.get("name", "")).strip()
            values = raw.get("values", [])
            if isinstance(values, str):
                values = values.split(",")
            values = [str(v).strip() for v in values if str(v).strip()]
            clean = []
            for value in values:
                if value.lower() not in [v.lower() for v in clean]:
                    clean.append(value)
            if name and clean:
                out.append({"name": name, "values": clean})
            if len(out) >= RANGE_MAX_OPTIONS:
                break
        return out

    def _range_variant_code(self, base_id, combo, reserved=()):
        base = str(base_id or "ART")[:18]
        suffix = "-".join(_option_slug(value) for value in combo)
        code = (base + "-" + suffix)[:40].upper()
        index = 2
        while code in reserved or (self.item(code) and code not in reserved):
            tail = f"-{index}"
            code = ((base + "-" + suffix)[:40 - len(tail)] + tail).upper()
            index += 1
        return code

    def save_range(self, payload, range_id=None):
        name = str(payload.get("name", "")).strip()
        base_id = str(payload.get("base_item_id", "")).strip()
        options = self._normalise_range_options(payload.get("options"))
        if not name:
            return False, "Le nom de la gamme est obligatoire.", range_id
        if not base_id or not self.item(base_id):
            return False, "Choisissez l'article de base de la gamme.", range_id
        base = self.item(base_id)
        if base.get("variant_of"):
            return False, "Une déclinaison ne peut pas servir de base à une gamme.", range_id
        if not options:
            return False, "Définissez au moins un axe d'option avec une valeur.", range_id
        if len(options) < 3:
            # L'original accepte de 1 à 5 axes ; on signale simplement que la
            # personne en a demandé au moins trois, sans bloquer les gammes
            # plus simples (un seul coloris par exemple).
            pass
        existing = self.range_by_id(range_id) if range_id else None
        if existing is None:
            existing = {"id": self._next_range_id(), "created": today().isoformat()}
            self.ranges.append(existing)
        existing.update({
            "name": name, "base_item_id": base_id, "options": options,
            "updated": today().isoformat(),
            "combination_count": len(range_combinations(options)),
            "description": str(payload.get("description", "")).strip(),
        })
        count, ids = self.generate_range_variants(existing["id"])
        self.log("Gamme enregistrée",
                 f"{existing['name']} · {len(options)} option(s) · {count} déclinaison(s)",
                 existing["id"])
        return (True,
                f"Gamme « {name} » enregistrée : {len(options)} option(s), "
                f"{count} déclinaison(s) disponible(s).",
                existing["id"])

    def generate_range_variants(self, range_id):
        """Crée ou met à jour les articles correspondant aux combinaisons."""
        rng = self.range_by_id(range_id)
        if not rng:
            return 0, []
        base = self.item(rng.get("base_item_id"))
        if not base:
            return 0, []
        options = rng.get("options", [])
        combos = range_combinations(options)
        if not combos:
            return 0, []
        old_map = dict(rng.get("variants") or {})
        variants = {}
        ids = []
        reserved = set()
        for combo in combos:
            key = " | ".join(combo)
            code = old_map.get(key)
            if not code or not self.item(code):
                code = self._range_variant_code(base["id"], combo, reserved)
            reserved.add(code)
            label = range_combo_label(options, combo)
            variant = self.item(code)
            if variant is None:
                variant = json.loads(json.dumps(base))
                variant.update({
                    "id": code, "caption": (f"{base.get('caption','')} — {label}")[:80],
                    "variant_of": base["id"], "range_id": rng["id"],
                    "options": {options[i]["name"]: combo[i] for i in range(len(combo))},
                    "option_label": label, "real_stock": 0.0, "virtual_stock": 0.0,
                    "pump": parse_number(base.get("purchase_price")),
                    "barcode": "", "created": today().isoformat(),
                    "range_variant_obsolete": False,
                })
                # Les stocks d'une déclinaison sont propres à la déclinaison.
                variant["storehouse"] = base.get("storehouse", "Dépôt principal")
                self.items.append(variant)
            else:
                variant.update({
                    "caption": (f"{base.get('caption','')} — {label}")[:80],
                    "variant_of": base["id"], "range_id": rng["id"],
                    "options": {options[i]["name"]: combo[i] for i in range(len(combo))},
                    "option_label": label, "range_variant_obsolete": False,
                })
            variants[key] = code
            ids.append(code)
        for key, code in old_map.items():
            if key in variants:
                continue
            stale = self.item(code)
            if stale:
                stale["range_variant_obsolete"] = True
        rng["variants"] = variants
        rng["variant_ids"] = ids
        rng["combination_count"] = len(combos)
        self.save()
        return len(ids), ids

    def delete_range(self, range_id, delete_variants=False):
        rng = self.range_by_id(range_id)
        if not rng:
            return False, "Gamme introuvable."
        self.ranges.remove(rng)
        used_ids = {l.get("item_id") for d in self.documents for l in d.get("lines", [])}
        removed = 0
        for item_id in list(rng.get("variant_ids", [])):
            it = self.item(item_id)
            if not it:
                continue
            it.pop("range_id", None)
            it.pop("variant_of", None)
            it.pop("options", None)
            it.pop("option_label", None)
            if delete_variants and item_id not in used_ids:
                self.items.remove(it)
                removed += 1
        self.log("Gamme supprimée", f"{rng.get('name','')} ({removed} déclinaison(s) retirée(s))",
                 range_id)
        self.save()
        return True, f"Gamme supprimée. {removed} déclinaison(s) sans mouvement retirée(s)."

    # -- documents ---------------------------------------------------------
    def new_document(self, doc_type, partner_id="", flow=None, date=None, lines=None, save=True):
        doc_type = int(doc_type)
        flow = flow or ("purchase" if doc_type >= 20 else "sale")
        partner = self.partner(partner_id)
        doc = {
            "id": uid("DOC"), "flow": flow, "type": doc_type, "series": SERIES.get(doc_type, "XX"),
            "number": "", "date": iso(date or today()), "due_date": "",
            "validity_date": "", "validity_days": 0,
            "partner_id": partner_id, "partner_name": partner["name"] if partner else "",
            "state": 0, "validation_state": 0, "validated_at": "", "validated_by": "",
            "payment_mode": partner.get("settlement_mode", "Virement") if partner else "Virement",
            "remittance_mode": "",
            "colleague": partner.get("colleague", "") if partner else "",
            "price_list": partner.get("price_list", "Tarif général") if partner else "Tarif général",
            # La remise négociée sur la fiche client s'applique en pied de
            # document dès sa création ; l'escompte suit la même règle. Un
            # acompte ou un avoir a déjà son propre montant : pas de remise
            # client supplémentaire qui le diminuerait une seconde fois.
            "discount_rate": (parse_number(partner.get("discount", 0))
                              if partner and flow == "sale"
                              and doc_type not in (9, 10, 11, 25, 26) else 0.0),
            "financial_discount_rate": (parse_number(partner.get("financial_discount", 0))
                                        if partner and flow == "sale"
                                        and doc_type not in (9, 10, 11, 25, 26) else 0.0),
            "shipping_ht": 0.0, "shipping_vat_rate": 20.0, "ecotax_ht": 0.0,
            # Une pièce créée ici calcule son éco-contribution depuis les
            # lignes (voir Dossier._line_ecotax_amount). Les pièces reprises
            # d'un dossier antérieur ou d'un import gardent le montant déjà
            # porté par l'en-tête : _upgrade pose alors le drapeau à faux.
            # Le jeu de démonstration est figé (montants d'en-tête) pour ne
            # pas modifier rétroactivement ses totaux et ses échéances.
            "ecotax_from_lines": not self._seeding,
            "notes": "", "reference": "", "origin_type": 0, "origin_number": "", "origin_id": "",
            # Date de livraison : la facture directe peut la voir décaler à la
            # validation (UpdateDeliveryDateOnDirectInvoiceValidating). L'écart
            # de date est mémorisé séparément, comme NewInvoiceDateInterval.
            "delivery_date": "", "pending_date_shift_days": 0,
            "origin_chain": [],
            "analytical_section_id": "",
            "lines": [], "deposit_ids": [], "deposit_amount": 0.0,
            "deposit_config": default_deposit_config(),
            "template": "",
            "remaining_to_deliver": 0.0, "do_not_create_movement": False,
            "sealed": False,
            "operation_category": self.settings["sales"].get("operation_category", ""),
            # Régime de TVA de la pièce : normal, autoliquidation BTP ou
            # franchise 293 B. La fiche document permet de le changer pièce
            # par pièce, sans modifier le réglage général du dossier.
            "vat_regime": (sale_vat_default(self) if flow == "sale" else
                           ("Franchise en base 293 B" if self.company.get("vat_exempt") else VAT_REGIME_DEFAULT)),
            "transfer_sealed": False, "transformed_to_id": "", "transformed_to_type": 0,
            "transformed_to_number": "", "transformed_at": "", "transformed_by": "",
            "transformed_to_ids": [],
            "vat_payment_mode": self.settings["vat"].get("payment_mode", "Débits"),
            "buyer_reference": "", "service_code": "", "routing_code": "",
            "target_pa": "", "rfe_status": 0, "payment_provider_id": "", "online_payment_status": 0,
            "signature_status": "", "ocr_status": "", "deal": "",
            "history": [], "created": dt.datetime.now().isoformat(timespec="seconds"),
        }
        doc.update(self.commercial_payment_fields(doc, partner))
        if lines:
            doc["lines"] = [
                self._line_from(item_id, qty=qty, pu=pu, discount=disc, vat=vat,
                                partner_id=partner_id, flow=flow,
                                on_date=doc.get("date"))
                for item_id, qty, pu, disc, vat in lines]
        if is_quote(doc_type):
            days = clamp_quote_validity_days(
                self.settings["sales"].get("quote_validity_days", QUOTE_VALIDITY_DEFAULT_DAYS))
            start = parse_date(doc["date"], today())
            doc["validity_days"] = days
            doc["validity_date"] = (start + dt.timedelta(days=days)).isoformat()
            doc["due_date"] = ""
        if doc_type == PRICE_REQUEST_TYPE:
            # Demande de prix : avec tarif par défaut, et le fournisseur
            # choisi comme premier destinataire. L'écran permet de cocher
            # d'autres fournisseurs et de créer une pièce pour chacun.
            doc["price_request_prices"] = True
            doc["supplier_ids"] = [partner_id] if partner_id else []
        doc["deposit_config"].update({
            "percent": parse_number(self.settings["sales"].get("deposit_percent", 30), 30),
            "base": self.settings["sales"].get("deposit_base", "TTC"),
            "vat_rate": parse_number(self.settings["sales"].get("deposit_vat_rate", 20), 20),
            "due_days": int(parse_number(self.settings["sales"].get("deposit_due_days", 0), 0)),
            "label": doc_type_label(doc_type) + " " + (doc.get("number") or ""),
        })
        self.recalc(doc)
        # Une pièce qui crée une échéance reçoit sa date dès la création, comme
        # lorsqu'elle est saisie dans la fiche : la validation ne peut pas être
        # bloquée par un champ « échéance » resté vide.
        if not is_quote(doc_type) and not doc.get("due_date"):
            doc["due_date"] = document_calculated_due_date(doc,partner).isoformat()
            doc["due_date_mode"] = "auto"
        self.documents.append(doc)
        self.add_history(doc, "Création", f"{doc_type_label(doc_type)} en cours de saisie")
        if save:
            self.save()
        return doc["id"]

    def apply_partner_conditions(self, doc, partner, fallback_term=None):
        """Reprend sur la pièce les conditions commerciales de la fiche tiers.

        C'est le geste attendu quand on choisit (ou change) le client d'un
        document : mode et condition de règlement, commercial, catégorie
        tarifaire, remise négociée et escompte par défaut. La remise de la
        fiche s'applique en pied de document, exactement comme la « Remise
        client » de l'onglet Facturation & tarifs de l'original.
        """
        if not doc or not partner:
            return doc
        doc["partner_id"] = partner.get("id", doc.get("partner_id", ""))
        doc["partner_name"] = partner.get("name", doc.get("partner_name", ""))
        if partner.get("settlement_mode"):
            doc["payment_mode"] = partner.get("settlement_mode")
        mode = self.commercial_due_mode(doc)
        if doc.get("payment_term_origin") != "piece":
            doc.update(self.commercial_payment_fields(doc, partner, selection="", default=fallback_term))
        if not is_quote(doc.get("type")) and mode != "manual":
            doc["due_date"] = document_calculated_due_date(doc,partner).isoformat()
            doc["due_date_mode"] = "auto"
        doc["colleague"] = partner.get("colleague", "")
        doc["price_list"] = partner.get("price_list", "Tarif général")
        if (doc.get("flow") == "sale"
                and int(doc.get("type", 0) or 0) not in (9, 10, 11, 25, 26)):
            doc["discount_rate"] = round(parse_number(partner.get("discount", 0)), 4)
            doc["financial_discount_rate"] = round(
                parse_number(partner.get("financial_discount", 0)), 4)
        return doc

    # -- mise à jour des pièces depuis les fiches --------------------------
    @staticmethod
    def doc_is_editable(doc):
        """Vrai tant que la pièce n'est ni validée ni scellée.

        Une facture validée est un document légal figé : ses lignes et ses
        montants ne suivent pas les modifications ultérieures des fiches. Le
        nom du tiers reste en revanche une étiquette de liste, tenue à jour.
        """
        return not (doc.get("validation_state") or doc.get("sealed")
                    or doc.get("transfer_sealed"))

    @staticmethod
    def _item_flow_price(item, flow):
        """Prix de l'article utilisé par le flux de la pièce."""
        if not item:
            return 0.0
        if flow == "purchase":
            return parse_number(item.get("purchase_price"))
        return parse_number(item.get("sale_price_ht"))

    def _refresh_line_from_item(self, doc, line, item, previous=None,
                                force_prices=False):
        """Aligne une ligne de brouillon sur la fiche article.

        Une désignation, une unité, un taux ou un prix saisis à la main sur la
        pièce sont conservés : la mise à jour ne remplace que les valeurs qui
        venaient encore de l'article. Le bouton « Mettre à jour depuis les
        fiches » force, lui, toutes les valeurs (force_prices=True).
        """
        item = item or {}
        previous = previous or {}
        current_caption = str(line.get("caption") or "")
        old_caption = str(previous.get("caption") or "")
        new_caption = str(item.get("caption") or "")
        if force_prices or current_caption in ("", old_caption, new_caption):
            if new_caption:
                line["caption"] = new_caption
        current_unit = str(line.get("unit") or "")
        old_unit = str(previous.get("unit") or "")
        new_unit = str(item.get("unit") or current_unit)
        if force_prices or current_unit in ("", old_unit, new_unit):
            if new_unit:
                line["unit"] = new_unit
        old_vat = parse_number(previous.get("vat_rate"))
        new_vat = parse_number(item.get("vat_rate"), parse_number(line.get("vat_rate")))
        current_vat = parse_number(line.get("vat_rate"))
        if not line.get("vat_profile_snapshot") and (force_prices or abs(current_vat - old_vat) < 0.000001
                or abs(current_vat - new_vat) < 0.000001):
            line["vat_rate"] = new_vat
        old_price = self._item_flow_price(previous, doc.get("flow"))
        new_price = self._item_flow_price(item, doc.get("flow"))
        link = (self.partner_linked_item(doc.get("partner_id"), item.get("id"))
                if doc.get("flow") == "sale" else None)
        if link and link.get("price") is not None:
            new_price = link.get("price")
        current_price = parse_number(line.get("pu_ht"))
        if (force_prices or abs(current_price - old_price) < 0.000001
                or abs(current_price - new_price) < 0.000001):
            line["pu_ht"] = new_price
        if force_prices and link:
            line["discount"] = link.get("discount", 0)
        line["customer_reference"] = link.get("reference", "") if link else ""
        line["cost"] = item_unit_cost(item)
        line["labor_unit"] = (round2(item_labor_amount(item))
                              if item_is_assembly(item) else 0.0)
        line["exclude_footer"] = bool(item.get("exclude_discount", False))
        line["exclude_finance"] = bool(item.get("exclude_financial", False))
        # L'éco-contribution de la ligne suit sa fiche article tant qu'elle
        # n'a pas été fixée à la main sur la pièce (même logique que le prix).
        old_eco = round_amount(previous.get("ecotax"))
        new_eco = round_amount(item.get("ecotax"))
        current_eco = round_amount(line.get("ecotax_unit"))
        if (force_prices or abs(current_eco - old_eco) < 0.000001
                or abs(current_eco - new_eco) < 0.000001):
            line["ecotax_unit"] = new_eco

    def _refresh_documents_from_partner(self, partner_id, previous=None):
        """Met à jour les pièces d'un tiers après l'enregistrement de sa fiche.

        Les brouillons reprennent les conditions commerciales du tiers (mode et
        condition de règlement, commercial, tarif, remise et escompte) quand
        l'une de ces conditions a changé ; le nom affiché est actualisé
        partout, y compris sur les pièces scellées, car il ne s'agit que d'une
        étiquette de liste. Renvoie le nombre de pièces touchées.
        """
        partner = self.partner(partner_id)
        if not partner:
            return 0
        previous = previous or {}
        tracked = ("settlement_mode", "payment_term", "payment_term_mode", "due_days", "payment_day", "colleague",
                   "price_list", "discount", "financial_discount", "linked_items")

        def normalise_condition(key, value):
            if key == "due_days":
                return int(parse_number(value))
            if key in ("discount", "financial_discount"):
                return round(parse_number(value), 6)
            if key == "linked_items":
                return tuple(
                    (row.get("item_id"), row.get("price"), row.get("discount"),
                     row.get("reference"), row.get("note"))
                    for row in normalise_linked_items(value or []))
            return str(value or "")

        conditions_changed = any(
            normalise_condition(key, previous.get(key))
            != normalise_condition(key, partner.get(key))
            for key in tracked)
        linked_changed = (
            normalise_condition("linked_items", previous.get("linked_items"))
            != normalise_condition("linked_items", partner.get("linked_items")))
        touched = 0
        label = (partner.get("name") or partner_id)
        for doc in self.documents:
            if doc.get("partner_id") != partner_id:
                continue
            before = tuple(doc.get(key) for key in (
                "partner_name", "payment_mode", "payment_term", "due_date",
                "colleague", "price_list", "discount_rate",
                "financial_discount_rate"))
            doc["partner_name"] = label
            if self.doc_is_editable(doc) and conditions_changed:
                self.apply_partner_conditions(doc, partner)
                if linked_changed:
                    # Le prix négocié d'un article lié suit les brouillons ;
                    # une pièce validée ou scellée garde son prix d'émission.
                    for line in doc.get("lines", []):
                        item = self.item(line.get("item_id"))
                        if item:
                            self._refresh_line_from_item(doc, line, item,
                                                         previous=None,
                                                         force_prices=True)
                self.recalc(doc)
            after = tuple(doc.get(key) for key in (
                "partner_name", "payment_mode", "payment_term", "due_date",
                "colleague", "price_list", "discount_rate",
                "financial_discount_rate"))
            if after != before:
                touched += 1
                self.add_history(
                    doc, "Mise à jour depuis la fiche client",
                    f"{label} · conditions du tiers reprises sur le brouillon"
                    if self.doc_is_editable(doc) and conditions_changed
                    else f"{label} · nom actualisé")
        return touched

    def _refresh_documents_from_item(self, item_id, previous=None):
        """Aligne les lignes de brouillon sur la fiche article modifiée.

        Les pièces validées ou scellées ne bougent pas : elles gardent la
        désignation, l'unité et le prix du jour de leur émission. Renvoie le
        nombre de pièces touchées.
        """
        item = self.item(item_id)
        if not item:
            return 0
        touched = 0
        for doc in self.documents:
            if not self.doc_is_editable(doc):
                continue
            lines = [line for line in doc.get("lines", [])
                     if line.get("item_id") == item_id]
            if not lines:
                continue
            before = tuple(
                (line.get("caption"), line.get("unit"),
                 parse_number(line.get("pu_ht")), parse_number(line.get("vat_rate")))
                for line in lines)
            for line in lines:
                self._refresh_line_from_item(doc, line, item, previous=previous)
            self.recalc(doc)
            after = tuple(
                (line.get("caption"), line.get("unit"),
                 parse_number(line.get("pu_ht")), parse_number(line.get("vat_rate")))
                for line in lines)
            if after != before:
                touched += 1
                self.add_history(
                    doc, "Mise à jour depuis la fiche article",
                    f"{item.get('caption', item_id)} · {len(lines)} ligne(s) reprise(s)")
        return touched

    def refresh_document_from_records(self, doc_id, force_prices=True):
        """Bouton « Mettre à jour depuis les fiches ».

        Relit la fiche client et toutes les fiches article de la pièce, puis
        réécrit les conditions et les lignes. Refusé sur une pièce validée ou
        scellée : le contenu d'une facture émise ne se réécrit pas.
        """
        doc = self.doc(doc_id)
        if not doc:
            return False, "Pièce introuvable."
        if not self.doc_is_editable(doc):
            return False, ("Cette pièce est validée ou scellée : son contenu est figé. "
                           "Créez un avoir ou une nouvelle pièce pour repartir des "
                           "fiches à jour.")
        partner = self.partner(doc.get("partner_id"))
        if partner:
            self.apply_partner_conditions(doc, partner)
        refreshed = 0
        for line in doc.get("lines", []):
            item = self.item(line.get("item_id"))
            if not item:
                continue
            self._refresh_line_from_item(doc, line, item, previous=None,
                                         force_prices=force_prices)
            refreshed += 1
        self.recalc(doc)
        self.add_history(
            doc, "Mise à jour depuis les fiches",
            f"{doc.get('partner_name') or '—'} · {refreshed} ligne(s) alignée(s) sur les fiches")
        self.log("Pièce mise à jour",
                 f"{doc.get('number') or 'brouillon'} · {refreshed} ligne(s)", doc_id)
        self.save()
        return True, (f"Pièce mise à jour depuis la fiche client et "
                      f"{refreshed} ligne(s) d'article.")

    # -- Tarifs (PriceListHelper, 0x0200071B) -------------------------------
    def tariffs(self) -> list:
        """Les tarifs du dossier, dans l'ordre où ils ont été enregistrés."""
        return [t for t in (self.data.get("tariffs") or []) if isinstance(t, dict)]

    def tariff(self, tariff_id):
        for tariff in self.tariffs():
            if str(tariff.get("id")) == str(tariff_id):
                return tariff
        return None

    def _next_tariff_id(self):
        used = {str(t.get("id") or "") for t in self.tariffs()}
        number = 1
        while "TAR%04d" % number in used:
            number += 1
        return "TAR%04d" % number

    def save_tariff(self, payload) -> dict:
        """Crée ou met à jour un tarif. Le nom reste modifiable."""
        raw = dict(payload or {})
        if not str(raw.get("id") or "").strip():
            raw["id"] = self._next_tariff_id()
        clean = normalise_tariff(raw)
        existing = self.tariff(clean["id"])
        if existing is None:
            self.data.setdefault("tariffs", []).append(clean)
        else:
            existing.clear()
            existing.update(clean)
        self.save()
        return self.tariff(clean["id"])

    def delete_tariff(self, tariff_id) -> bool:
        before = len(self.tariffs())
        self.data["tariffs"] = [t for t in self.tariffs()
                                if str(t.get("id")) != str(tariff_id)]
        if len(self.tariffs()) == before:
            return False
        self.save()
        return True

    def tariff_matches(self, tariff, partner=None, item=None, on_date=None) -> bool:
        """Ce tarif s'applique-t-il à ce client et cet article à cette date ?

        Les cibles reprennent les méthodes ``GetPriceListIdsFor*`` de
        PriceListHelper (0x06006EBE..0x06006ED2) : client, famille, catégorie
        tarifaire, commercial, article, famille ou sous-famille d'article,
        couple client + article. La fenêtre de dates est celle de
        ``IsInFromToInterval`` (0x06006EDD).
        """
        if not tariff or not tariff.get("active", True):
            return False
        if not tariff_window_ok(tariff, on_date):
            return False
        target = tariff.get("target") or {}
        kind = str(target.get("kind") or "all")
        want = str(target.get("value") or "").strip().upper()
        if kind == "all":
            return True
        if not want:
            return False
        partner = partner or {}
        item = item or {}
        if kind == "partner":
            return str(partner.get("id") or "").upper() == want
        if kind == "partner_family":
            family = self.partner_family(partner.get("family_id"))
            return bool(family) and (
                str(family.get("id") or "").upper() == want
                or str(family.get("name") or "").upper() == want)
        if kind == "partner_category":
            return str(partner.get("price_list") or "").upper() == want
        if kind == "colleague":
            return str(partner.get("colleague") or "").upper() == want
        if not item:
            return False
        if kind == "item":
            return str(item.get("id") or "").upper() == want
        if kind == "item_family":
            family = self.item_family(item.get("family_id"))
            return bool(family) and (
                str(family.get("id") or "").upper() == want
                or str(family.get("name") or "").upper() == want)
        if kind == "item_subfamily":
            return str(item.get("subfamily") or "").strip().upper() == want
        if kind == "partner_item":
            return ("%s:%s" % (str(partner.get("id") or "").upper(),
                               str(item.get("id") or "").upper())) == want
        return False

    def applicable_tariffs(self, partner=None, item=None, on_date=None) -> list:
        """Tarifs applicables, classés comme ``ComparePriceListByDate``.

        Le plus récemment commencé passe devant ; à date de début égale,
        l'identifiant tranche. C'est l'ordre que l'original donne à
        ``FillSortedPriceListCollectionByPriority`` (0x06006EDB).
        """
        found = [t for t in self.tariffs()
                 if self.tariff_matches(t, partner, item, on_date)]
        return sorted(found, key=tariff_sort_key)

    def tariff_net_price(self, tariff, base_price) -> float:
        """Prix net d'un tarif pour un prix de base.

        ``GetResultAmounts`` (0x06006EE8) : remise en montant, le prix net est
        ``prix - remise`` (IL_0345..IL_0377) ; remise en pourcentage, il est
        ``prix x (1 - remise/100)`` (IL_041C..IL_0493). Le résultat est ramené
        à la précision des prix du dossier.
        """
        price = parse_number(base_price)
        discount = max(0.0, parse_number((tariff or {}).get("discount")))
        if str((tariff or {}).get("discount_mode") or "percent") == "amount":
            net = price - discount
        else:
            net = price * (1 - discount / 100.0)
        return max(0.0, round_half_away(net, PRICE_DECIMALS))

    def resolve_tariff_price(self, partner_id, item_id, on_date=None, base_price=None):
        """Prix et tarif retenus pour un article vendu à un client.

        Renvoie ``(prix, tarif)``. Le tarif doit couvrir la date de la pièce ;
        s'il porte un prix pour l'article, ce prix remplace le prix de base.
        Quand le réglage « meilleur tarif » est actif
        (``UseBestPriceListForCustomer``, PriceListOptionsComplexEntityMember),
        le prix net le plus bas l'emporte ; sinon le tarif le plus récemment
        commencé gagne. Sans tarif applicable, ``(None, None)``.
        """
        item = self.item(item_id) if item_id else None
        if not item:
            return None, None
        partner = self.partner(partner_id) if partner_id else None
        candidates = self.applicable_tariffs(partner, item, on_date)
        if not candidates:
            return None, None
        base = parse_number(base_price if base_price is not None
                            else item.get("sale_price_ht"))
        priced = []
        for tariff in candidates:
            price = tariff.get("prices", {}).get(str(item_id).upper())
            if price is None:
                continue
            priced.append((self.tariff_net_price(tariff, price), tariff))
        if not priced:
            return None, None
        best_price_setting = bool(_sales_settings(self.settings).get(
            "use_best_price_list", False))
        if best_price_setting:
            return min(priced, key=lambda pair: pair[0])
        return priced[0][0], priced[0][1]

    def _line_from(self, item_id="", qty=1.0, pu=None, discount=None, vat=None,
                   caption=None, partner_id=None, flow="sale", on_date=None):
        it = self.item(item_id) if item_id else None
        qty = parse_number(qty, 1.0)
        # Article lié au client : le prix négocié (s'il existe) remplace le
        # tarif général à la création de la ligne. Un prix laissé vide sur la
        # liaison ne change rien ; une remise de liaison s'applique seulement
        # si la pièce n'en impose pas une.
        link = (self.partner_linked_item(partner_id, item_id)
                if it and flow == "sale" else None)
        if pu is None:
            if link and link.get("price") is not None:
                pu = link.get("price")
            else:
                pu = it.get("sale_price_ht", 0) if it else 0
                # Tarif daté et ciblé (PriceListHelper) : le prix du tarif
                # remplace le prix de la fiche article quand il s'applique.
                if it and flow == "sale":
                    tariff_price, _tariff = self.resolve_tariff_price(
                        partner_id, item_id, on_date, pu)
                    if tariff_price is not None:
                        pu = tariff_price
        if discount is None:
            discount = link.get("discount", 0) if link else 0
        pu = parse_number(pu)
        labor_unit = item_labor_amount(it) if item_is_assembly(it) else 0.0
        rate=parse_number(vat if vat is not None else (it.get("vat_rate", 20) if it else 20))
        profil=comptes_tva_ligne(it,flow,rate)
        return {
            "id": uid("L"), "item_id": item_id or "", "caption": caption if caption is not None else (it.get("caption", "") if it else ""),
            "description": "", "qty": qty, "unit": it.get("unit", "U") if it else "U",
            "pu_ht": pu, "discount": parse_number(discount),
            "customer_reference": (link.get("reference", "") if link else ""),
            "vat_rate": rate,
            **({"vat_profile_snapshot":profil} if profil else {}),
            "exclude_footer": bool(it.get("exclude_discount", False)) if it else False,
            "exclude_finance": bool(it.get("exclude_financial", False)) if it else False,
            "cost": item_unit_cost(it) if it else 0.0,
            "labor_unit": round2(labor_unit), "labor_ht": 0.0,
            # Éco-contribution : l'unité est reprise de la fiche article
            # (TradeDocumentLineEntityBase.SetEcotaxIdFromItem, 0x0601230A)
            # puis multipliée par la quantité à chaque recalcul.
            "ecotax_unit": round_amount(it.get("ecotax")) if it else 0.0,
            "ecotax_ht": 0.0,
            # Section analytique par défaut de l'article : elle est reprise
            # sur la ligne si le document n'impose pas sa propre section.
            "analytical_section_id": (it.get("analytical_section_id", "") if it else ""),
            "analytical_allocations": [],
            "purchase_nature": "", "purchase_account": "",
            "delivered_qty": 0.0, "invoiced_qty": 0.0, "amount_ht": 0.0,
        }

    def add_line_to_doc(self, doc_id, item_id="", qty=1.0, pu=None, discount=None, vat=None,
                        caption=None, save=True, *, description=None):
        doc = self.doc(doc_id)
        if not doc:
            return None
        if doc.get("sealed") or doc.get("transfer_sealed"):
            return None
        if item_id and not item_allowed_in_flow(self.item(item_id), doc.get("flow")):
            return None
        line = self._line_from(item_id, qty, pu, discount, vat, caption,
                               partner_id=doc.get("partner_id"),
                               flow=doc.get("flow", "sale"),
                               on_date=doc.get("date"))
        if description is not None:
            line["description"] = description
        if doc.get("analytical_section_id"):
            line["analytical_section_id"] = doc.get("analytical_section_id", "")
        line["analytical_allocations"] = (
            [{"section_id": line.get("analytical_section_id"),
              "amount": 0.0, "auto": True}]
            if line.get("analytical_section_id") else [])
        if pu is None and doc.get("flow") == "purchase" and self.item(item_id):
            line["pu_ht"] = parse_number(self.item(item_id).get("purchase_price"))
            line["cost"] = line["pu_ht"]
        doc["lines"].append(line)
        self.recalc(doc)
        if save:
            self.save()
        return line

    def update_line(self, doc_id, line_id, values):
        doc = self.doc(doc_id)
        if not doc or doc.get("sealed") or doc.get("transfer_sealed"):
            return
        for line in doc.get("lines", []):
            if line["id"] == line_id:
                if ("item_id" in values and values.get("item_id")
                        and values.get("item_id") != line.get("item_id")
                        and not item_allowed_in_flow(
                            self.item(values.get("item_id")), doc.get("flow"))):
                    return
                old_section = str(line.get("analytical_section_id") or "")
                old_article, old_rate = line.get("item_id"), line.get("vat_rate")
                line.update({k:v for k,v in values.items() if k!="reprendre_imputation_tva"})
                if values.get("reprendre_imputation_tva") or old_article!=line.get("item_id") or old_rate!=line.get("vat_rate"):
                    nouveau=self.item(line.get("item_id")) if line.get("item_id") else None
                    profil=comptes_tva_ligne(nouveau,doc.get("flow","sale"),line.get("vat_rate"))
                    if profil: line["vat_profile_snapshot"]=profil
                    else: line.pop("vat_profile_snapshot",None)
                new_section = str(line.get("analytical_section_id") or "")
                if "analytical_section_id" in values and new_section != old_section:
                    # Changer la section de la ligne remplace sa ventilation :
                    # une affectation manuelle ne doit pas survivre en silence.
                    line["analytical_allocations"] = (
                        [{"section_id": new_section,
                          "amount": round_amount(line.get("amount_ht")), "auto": True}]
                        if new_section else [])
                if line.get("item_id"):
                    it = self.item(line["item_id"])
                    if it and not values.get("caption"):
                        line["caption"] = it.get("caption", "")
                        line["unit"] = it.get("unit", "U")
                    if it and values.get("item_id"):
                        # Changer d'article recharge son éco-contribution
                        # unitaire, comme l'original au chargement de l'article.
                        line["ecotax_unit"] = round_amount(it.get("ecotax"))
                break
        self.recalc(doc)
        self.save()

    def remove_line(self, doc_id, line_id):
        doc = self.doc(doc_id)
        if not doc or doc.get("sealed") or doc.get("transfer_sealed"):
            return
        doc["lines"] = [l for l in doc.get("lines", []) if l["id"] != line_id]
        self.recalc(doc)
        self.save()

    def configured_payment_terms(self):
        return self.settings.get("commercial_payment", {}).get("rules", {})

    def commercial_payment_default(self, flow):
        return (self.settings.get("commercial_payment", {}).get("defaults", {}).get(flow)
                or normalise_payment_term(self.settings["sales"].get("quote_payment_term"))
                or DEFAULT_PAYMENT_TERM)

    def commercial_payment_fields(self, doc, partner, selection=None, default=None):
        """Conserve les paramètres de la condition portée par la pièce."""
        existing = doc.get("payment_condition")
        known = self.configured_payment_terms()
        flow = doc.get("flow") or ("purchase" if int(doc.get("type",0) or 0)>=20 else "sale")
        if selection is None and isinstance(existing, dict) and existing.get("name") == doc.get("payment_term"):
            return {"payment_term":existing["name"],"payment_condition":dict(existing)}
        term = selection if selection is not None else doc.get("payment_term")
        if not term:
            default = default or self.commercial_payment_default(flow)
            if not partner or partner.get("payment_term_mode") == "dossier":
                term = default
            else:
                term = partner.get("payment_term") or (
                    payment_term_for_partner(partner,default) if partner.get("due_days") not in (None,"") else default)
        if term in known:
            return {"payment_term":term,"payment_condition":{"name":term,**known[term]}}
        return {"payment_term":normalise_payment_term(term) or self.commercial_payment_default(flow),
                "payment_condition":None}

    def commercial_dates(self, doc, values, creating=False):
        """Conserve une échéance manuelle et recalcule une échéance automatique."""
        values = dict(values)
        previous = parse_date(doc.get("date"))
        typ = int(doc.get("type") or 0)
        if "date" in values and not parse_date(values["date"]):
            raise ValueError("Renseignez une date de pièce valide.")
        day = parse_date(values.get("date"), previous)
        if not day:
            raise ValueError("Renseignez une date de pièce valide.")
        if "date" in values:
            values["date"] = day.isoformat()
        partner = self.partner(doc.get("partner_id")) or {}
        raw_term = values.get("payment_term")
        if raw_term and raw_term not in self.configured_payment_terms() and not normalise_payment_term(raw_term):
            raise ValueError("Choisissez une condition de règlement valide.")
        values.update(self.commercial_payment_fields(doc, partner, selection=raw_term))
        if raw_term is not None:
            values["payment_term_origin"] = "piece" if raw_term else "tiers"
        if is_quote(typ):
            values.pop("due_date_mode",None)
            values.pop("payment_received_date",None)
            values["due_date"]=""
            if creating or "date" in values or "validity_days" in values:
                configured=self.settings["sales"].get("quote_validity_days",QUOTE_VALIDITY_DEFAULT_DAYS)
                days=clamp_quote_validity_days(values.get("validity_days",doc.get("validity_days")),configured)
                values.update(validity_days=days,validity_date=(day+dt.timedelta(days=days)).isoformat())
            return values
        values.pop("validity_days",None)
        if "payment_received_date" in values:
            raw_receipt=values["payment_received_date"]
            received=parse_date(raw_receipt)
            if raw_receipt and not received:
                raise ValueError("Renseignez une date de réception valide.")
            if received and received<day:
                raise ValueError("La réception de la facture ne peut pas précéder son émission.")
            values["payment_received_date"]=received.isoformat() if received else ""
        auto_day = document_calculated_due_date({**doc,**values,"date":day.isoformat()},partner)
        mode = values.get("due_date_mode")
        proposed = values.get("due_date")
        if mode not in (None,"auto","manual"):
            raise ValueError("Mode de calcul de l’échéance inconnu.")
        if mode is None:
            if "due_date" in values: mode="manual" if proposed else "auto"
            elif creating: mode="auto"
            else: mode=self.commercial_due_mode(doc)
        if mode=="manual" and not proposed and "due_date" not in values:
            proposed=doc.get("due_date")
        due = parse_date(proposed) if mode=="manual" else auto_day
        if not due:
            raise ValueError("Renseignez une date d’échéance valide ou utilisez le calcul automatique.")
        if due < day:
            raise ValueError("L’échéance ne peut pas être antérieure à la date de la pièce.")
        values.update(due_date=due.isoformat(),due_date_mode=mode)
        return values

    def commercial_due_mode(self,doc):
        mode=doc.get("due_date_mode")
        if mode not in ("auto","manual"):
            day=parse_date(doc.get("date"))
            due=parse_date(doc.get("due_date"))
            p=self.partner(doc.get("partner_id")) or {}
            computed=document_calculated_due_date(doc,p) if day else None
            mode="manual" if due and due!=computed else "auto"
        return mode

    def save_document(self, doc_id, values=None, recalc=True):
        doc = self.doc(doc_id)
        if not doc:
            return False, "Document introuvable."
        old_date = doc.get("date")
        if (values and not (doc.get("sealed") or doc.get("transfer_sealed") or doc.get("validation_state"))
                and {"date","due_date","payment_term","due_date_mode","payment_received_date","validity_days"} & values.keys()):
            try:
                values=self.commercial_dates(doc,values)
            except ValueError as exc:
                return False,str(exc)
        if values:
            for key, value in values.items():
                if (doc.get("sealed") or doc.get("transfer_sealed")) and key not in (
                        "notes", "buyer_reference", "service_code", "target_pa"):
                    continue
                doc[key] = value
            if "date" in values:
                note_document_date_change(doc, doc.get("date"), old_date)
            else:
                # Une sauvegarde sans changement de date remet l'intervalle à
                # zéro, comme PreviousValue == valeur courante dans l'original.
                doc["pending_date_shift_days"] = 0
        if recalc:
            self.recalc(doc)
        self.save()
        return True, "Document enregistré."

    def add_history(self, doc, action, detail=""):
        doc.setdefault("history", []).append({
            "date": dt.datetime.now().isoformat(timespec="seconds"),
            "user": "Administrateur", "action": action, "detail": detail,
        })

    def stock_check_errors(self, doc):
        """Contrôle de stock d'une pièce de vente, avant validation.

        Reproduit DocumentLineEntityBase.DoCheckStock / ExecuteCheckStock
        (0x06015969 / RVA 0xA4BD28, 0x0601596A / RVA 0xA4BEDC) et
        DocumentEntityBase.DoGetTotalQuantitiesForCheckingStock
        (0x06015B77 / RVA 0xA60A3C) :
        - le réglage CheckItemStock de SaleDocumentOptionComplexEntityMember
          (0x0600624C) doit être vrai ;
        - les quantités sont cumulées par article sur toutes les lignes
          (RealQuantity dans l'IL), y compris les composants d'un ouvrage ;
        - un article non géré en stock ou autorisant le stock négatif est
          ignoré (CanCheckStock, 0x0601596E) ;
        - le stock opposable dépend de StockControlType, et la pièce est
          refusée si `total demandé > stock disponible` (IL_069C..IL_06C9) ;
        - en stock virtuel (type 1, le défaut du dossier), le stock opposable
          est le stock réel augmenté des réservations des commandes ouvertes,
          en excluant la pièce elle-même pour ne pas la compter deux fois.
        """
        if not check_item_stock_enabled(self.settings):
            return []
        if not doc or doc.get("do_not_create_movement"):
            return []
        if doc.get("flow") != "sale" or int(doc.get("type", 0)) not in (2, 6):
            return []
        totals = {}

        def add_item(item_id, quantity, depth=0):
            if not item_id or abs(quantity) < 1e-9 or depth > ASSEMBLY_STOCK_DEPTH:
                return
            item = self.item(item_id)
            if not item:
                return
            if item_is_assembly(item):
                for component in normalise_components(item.get("components")):
                    child = self.item(component.get("item_id"))
                    if not child:
                        continue
                    add_item(child["id"],
                             parse_number(component.get("qty")) * quantity,
                             depth + 1)
                return
            if int(item.get("type", 0)) != 0 or not item.get("manage_stock"):
                return
            totals[item["id"]] = totals.get(item["id"], 0.0) + quantity

        for line in doc.get("lines", []):
            add_item(line.get("item_id"), parse_number(line.get("qty")))

        control = stock_control_type(self.settings)
        # La réservation de la pièce contrôlée n'est pas une quantité
        # disponible pour elle-même : on recalcule sans elle.
        reserved = self.order_reservations(exclude_ids={doc.get("id", "")})
        errors = []
        for item_id, quantity in totals.items():
            item = self.item(item_id)
            if not item or item.get("allow_negative"):
                continue
            available = item_available_stock(
                item, control, reserved.get(item_id, 0.0))
            if quantity > available + 1e-9:
                errors.append(stock_out_message(item, quantity, available, control))
        return errors

    def _revalidate_sealed_document(self, doc, justification=""):
        """Valide à nouveau une pièce déjà validée et scellée.

        Demande du propriétaire (passe 2026-11) : même transférée et scellée,
        une pièce doit rester validable. On ne réattribue aucun numéro et on ne
        touche ni aux lignes, ni aux montants, ni aux adresses, ni au stock, ni
        aux échéances. L'acte est tracé séparément ; `validated_at`, date de la
        première validation légale, reste intacte pour l'anti-fraude.
        """
        now = dt.datetime.now().isoformat(timespec="seconds")
        if not doc.get("validated_at"):
            doc["validated_at"] = now
        doc.setdefault("first_validated_at", doc["validated_at"])
        count = max(1, int(doc.get("validation_count", 0) or 0))
        doc["validation_count"] = count + 1
        doc["last_validated_at"] = now
        doc["last_validated_by"] = "Administrateur"
        doc["validation_state"] = VALIDATION_STATE_VALIDATED
        doc["sealed"] = True
        if int(doc.get("state", 0) or 0) == 0:
            doc["state"] = 2
        event = {
            "at": now, "by": "Administrateur",
            "action": "Renouvellement de validation",
            "sealed": True, "transferred": bool(doc.get("transfer_sealed")),
            # Règle lue dans l'original : ValidateDocument renvoie vrai sans
            # toucher à la pièce dès que l'état de validation n'est pas 0.
            # La confirmation explicite est donc un ajout du propriétaire, pas
            # une réécriture d'EBP ; on garde la règle dans la trace.
            "ebp_rule": ("DocumentHelper.ValidateDocument 0x06007038 / RVA 0x34395C "
                         "IL_0051..IL_0054 : état 1/2/3 → retour vrai, aucune modification"),
            "ebp_no_op": True,
            "source": "demande du propriétaire (validation d'une pièce scellée)",
        }
        if justification and justification.strip():
            event["justification"] = justification.strip()
        doc.setdefault("validation_history", []).append(event)
        self.add_history(doc, "Validation confirmée",
                         "Pièce scellée : numéro, lignes et montants inchangés.")
        self.log("Validation confirmée",
                 f"{doc_type_label(doc.get('type'))} {doc.get('number', '')}",
                 doc.get("id", ""))
        self.save()
        return (True,
                f"{doc_type_label(doc.get('type'))} {doc.get('number', '')} "
                "validée à nouveau. La pièce reste scellée ; son numéro, ses "
                "lignes et ses montants sont inchangés.",
                "ok")

    def validate_document(self, doc_id, justification="", override_encours=False, seed=False,
                          override_commitment_delay=False):
        doc = self.doc(doc_id)
        if not doc:
            return False, "Document introuvable.", "error"
        # Une pièce déjà validée reste scellée, mais le propriétaire peut
        # confirmer à nouveau la validation : c'est un acte tracé, pas une
        # réouverture de la pièce. Aucun numéro, montant ou mouvement ne bouge.
        if doc.get("validation_state"):
            return self._revalidate_sealed_document(doc, justification=justification)
        issued, due = parse_date(doc.get("date")), parse_date(doc.get("due_date"))
        if is_invoice(doc.get("type")) and issued and due and due < issued:
            return False, "L’échéance est antérieure à la date de la pièce. Corrigez le brouillon avant de le valider.", "date_echeance"
        if not doc.get("lines"):
            return False, "Le document ne contient aucune ligne.", "empty"
        partner = self.partner(doc.get("partner_id"))
        if not partner:
            return False, "Sélectionnez un tiers avant de valider.", "partner"
        # Une pièce scellée après transformation mais jamais validée (dossier
        # importé ou ancien) doit pouvoir l'être encore. Son contenu étant figé,
        # les contrôles de brouillon (stock, mentions, postdate, encours,
        # chronologie) ne doivent pas l'empêcher : ils ne pourraient plus être
        # corrigés sans casser le scellement.
        sealed = bool(doc.get("sealed") or doc.get("transfer_sealed"))
        if doc.get("flow") == "sale" and int(partner.get("active_state", 0)) == 2:
            return False, "Ce tiers est bloqué : la vente est interdite.", "blocked"
        self.recalc(doc)
        # Sélection achat / vente : une restriction posée après la saisie ne
        # doit pas laisser valider une pièce qui contient un article exclu.
        if not seed and not sealed:
            usage_errors = self.document_usage_errors(doc)
            if usage_errors:
                return (False,
                        "Sélection achat / vente — validation bloquée.\n\n"
                        + "\n".join(usage_errors), "usage")
        # Contrôle de stock : CheckItemStock est vrai par défaut dans l'original
        # (SaleDocumentOptionComplexEntityMember.CreateMembers, IL_0AB0). Les
        # pièces de démonstration déjà validées (seed) ne repassent pas ici.
        if not seed and not sealed:
            stock_errors = self.stock_check_errors(doc)
            if stock_errors:
                return (False,
                        "Stock insuffisant — validation bloquée.\n\n"
                        + "\n\n".join(stock_errors),
                        "stock")
        doc_date = parse_date(doc.get("date"), today())
        education = education_enabled(self)
        # Postdate : CheckPostDateLimit (SaleDocumentHelper, 0x06006DC4 /
        # RVA 0x2CC3B4) refuse une pièce dont la date dépasse
        # DateTime.Now.AddDays(PostDateMaxAuthorizedDays). ValidateDocument
        # (0x06007038 / RVA 0x34395C, IL_00C5..IL_00DA) l'appelle pour TOUTE
        # pièce validable, sans filtre de sous-type ; le réglage vaut 10 jours
        # par défaut (0..365). Le veto à la saisie, lui, ne vise que les
        # sous-types 2..5 (OnDocumentDateChanging 0x06006DC6 et
        # postdate_change_locked) : ne pas confondre les deux listes.
        if doc.get("flow") == "sale" and not education and not sealed:
            max_post_date = post_date_max_days(self.settings)
            limit = post_date_limit(self.settings)
            if doc_date > limit:
                return (False,
                        f"Postdate refusée : le {fr_date(doc_date)} dépasse la limite de "
                        f"{max_post_date} jour(s) après aujourd'hui (au plus le {fr_date(limit)}).",
                        "postdate")
        # Conformite legale obligatoire : aucune piece commerciale ne peut etre
        # validee si une mention obligatoire manque. Les jeux de demonstration
        # (seed=True) sont deja complets et ne passent pas par cette barriere.
        if not seed and not sealed:
            blockers = legal_blocking_issues(self, doc)
            if blockers:
                detail = " ; ".join(c["detail"] or c["label"] for c in blockers[:5])
                return (False,
                        "Mentions obligatoires manquantes — validation bloquée.\n\n" + detail,
                        "legal")
        if doc.get("flow") == "sale" and int(doc.get("type")) in (2, 10) and not override_encours and not education and not sealed:
            allowed = parse_number(partner.get("allowed_amount"))
            balance = self.partner_balance(partner["id"])
            if allowed > 0 and balance + parse_number(doc["totals"]["net_to_pay"]) > allowed:
                return False, (f"Encours autorisé dépassé : {money(balance)} déjà dû, "
                               f"{money(doc['totals']['net_to_pay'])} à facturer, plafond {money(allowed)}."), "encours"
        # Retard de paiement (contrôle du tiers, action du dossier) : la règle
        # est lue dans SaleDocumentEntityBase.DoCheckExceededCommitmentDate
        # 0x060136EF / RVA 0x91E580, IL_0043..IL_0164, qui délègue le comptage
        # à CommitmentHelper.HasExceededCommitment 0x06006FB6 / RVA 0x32605C.
        if (doc.get("flow") == "sale" and not seed and not sealed and not education
                and as_bool(partner.get("check_exceed_commitment_date"))):
            action = commitment_date_action(self.settings)
            if action in (1, 2):
                late = self.partner_overdue_commitments(partner["id"])
                if late:
                    total = round2(sum(parse_number(c.get("remaining")) for c in late))
                    delay_days = clamp_due_commitments_x_days(
                        partner.get("due_commitments_x_days"))
                    authorized = commitment_date_authorized(self.settings)
                    if not (override_commitment_delay and authorized):
                        prefix = "Document bloqué" if action == 2 else "Retard de paiement"
                        return (False,
                                f"{prefix} : le client {partner.get('name') or partner.get('id')} a "
                                f"{len(late)} échéance(s) échue(s) de plus de {delay_days} jour(s) "
                                f"pour {money(total)}. "
                                + ("Confirmez la validation pour passer outre (droit EBP 1024)."
                                   if authorized else
                                   "Le droit de passer outre le retard (1024) n'est pas accordé "
                                   "dans les paramètres des ventes."),
                                "commitment_delay")
                    doc["commitment_warning"] = (
                        f" Retard de paiement signalé : {len(late)} échéance(s) de plus de "
                        f"{delay_days} jour(s) pour {money(total)}.")
                    self.add_history(doc, "Retard de paiement",
                                     f"{len(late)} échéance(s) de plus de {delay_days} jour(s), "
                                     f"{money(total)} — validation confirmée.")
        # Chronologie : GetValidatedDocumentDateAfter (DocumentHelper,
        # 0x0600703A / RVA 0x3441AC) cherche la dernière pièce validée après
        # cette date dans le même sous-type, la même série et le même préfixe.
        # On compare donc type et série, pas toutes les pièces du dossier.
        last = None
        series = doc.get("series") or SERIES.get(int(doc.get("type", 0)), "")
        for other in self.documents:
            if other is doc or not other.get("validation_state"):
                continue
            if int(other.get("type", 0)) not in (2, 7, 9, 10, 11, 23, 24, 25):
                continue
            if int(other.get("type", 0)) != int(doc.get("type", 0)):
                continue
            other_series = other.get("series") or SERIES.get(int(other.get("type", 0)), "")
            if other_series != series:
                continue
            d = parse_date(other.get("date"))
            if d and (last is None or d > last):
                last = d
        if last and doc_date < last and not justification.strip() and not education and not sealed:
            return (False,
                    f"La date est antérieure à la dernière pièce validée de la série {series}. "
                    "Une justification est obligatoire.", "chronology")
        if not doc.get("number") or str(doc.get("number", "")).startswith("TMP"):
            self.assign_number(doc, final=True)
        # Date de livraison d'une facture directe. Preuve IL :
        # SaleInvoiceDbEntityDataAdapter.DateChangedOnValidating
        # (0x0601316E / RVA 0x8EA358) ne traite que SaleInvoiceEntity, sort si
        # OriginDocumentType a une valeur (IL_00B3), puis, si
        # UpdateDeliveryDateOnDirectInvoiceValidating est vrai (IL_017B), pose
        # DeliveryDate = DeliveryDate + (DocumentDate - DocumentDate.PreviousValue)
        # en jours (IL_01A8..IL_01E8). Ce n'est ni la date de la pièce ni la date
        # du jour : seule la différence des dates décale la livraison.
        if (not seed and doc.get("flow") == "sale"
                and int(doc.get("type", 0)) == 2
                and not doc.get("origin_type") and not doc.get("origin_id")
                and doc.get("delivery_date")
                and update_delivery_date_on_validation(self.settings)):
            delta = int(doc.get("pending_date_shift_days", 0) or 0)
            current_delivery = parse_date(doc.get("delivery_date"))
            if current_delivery and delta:
                shifted = current_delivery + dt.timedelta(days=delta)
                doc["delivery_date"] = shifted.isoformat()
                doc.setdefault("validation_history", []).append({
                    "at": dt.datetime.now().isoformat(timespec="seconds"),
                    "by": "Administrateur",
                    "action": "Date de livraison ajustée",
                    "detail": (f"{fr_date(current_delivery)} → {fr_date(shifted)} "
                               f"({delta:+d} jour(s), écart de la date de la pièce)"),
                    "ebp_rule": ("SaleInvoiceDbEntityDataAdapter.DateChangedOnValidating "
                                 "0x0601316E / RVA 0x8EA358, IL_0118..IL_01E8 : "
                                 "DeliveryDate += DocumentDate - PreviousDocumentDate"),
                })
                self.add_history(doc, "Date de livraison ajustée",
                                 f"{fr_date(current_delivery)} → {fr_date(shifted)} "
                                 f"({delta:+d} jour(s)).")
        doc["pending_date_shift_days"] = 0
        # Une facture de planification naît désormais en brouillon : ses
        # créneaux ont mémorisé « brouillon » ou un numéro temporaire. La
        # validation par l'utilisateur met à jour leur numéro définitif.
        for slot in self.planning_slots:
            if slot.get("invoice_id") == doc.get("id"):
                slot["invoice_number"] = doc.get("number", "")
        doc["validation_state"] = VALIDATION_STATE_VALIDATED
        doc["state"] = 2
        if seed:
            stamped = dt.datetime.combine(doc_date + dt.timedelta(days=1), dt.time(9, 30))
            doc["validated_at"] = stamped.isoformat(timespec="seconds")
        else:
            doc["validated_at"] = dt.datetime.now().isoformat(timespec="seconds")
        doc["validated_by"] = "Administrateur"
        doc["sealed"] = True
        # Une facture fournisseur lue par le portail des dépenses passe de
        # « À traiter » à « Validée » quand elle est validée : le filtre du
        # portail ne la laisse plus dans la file d'attente.
        if doc.get("flow") == "purchase" and doc.get("ocr_status"):
            doc["ocr_status"] = "Validée"
        # Trace de validation : la date légale reste `validated_at` ; les
        # confirmations ultérieures s'ajoutent sans la réécrire.
        now = doc["validated_at"]
        doc.setdefault("first_validated_at", now)
        doc["last_validated_at"] = now
        doc["last_validated_by"] = doc["validated_by"]
        doc["validation_count"] = max(1, int(doc.get("validation_count", 0) or 0))
        doc.setdefault("validation_history", []).append({
            "at": now, "by": doc["validated_by"], "action": "Validation",
            "sealed": True, "transferred": bool(doc.get("transfer_sealed")),
        })
        if justification:
            doc["rupture_justification"] = justification
        self.add_history(doc, "Validation", f"Numéro définitif {doc['number']} - {money(doc['totals']['net_to_pay'])}")
        self._apply_stock(doc, seed=seed)
        if doc.get("flow") == "sale" and int(doc.get("type")) in (2, 7, 9, 10, 11):
            self._create_commitment(doc)
            if is_credit(doc.get("type")):
                # Un avoir sur facture se lettre immédiatement avec la facture
                # d'origine : le restant dû de celle-ci diminue du montant de
                # l'avoir, sans attendre un pointage manuel.
                self._auto_apply_credit(doc)
        if doc.get("flow") == "purchase" and int(doc.get("type")) in (23, 24, 25, 26):
            self._create_commitment(doc)
            if is_credit(doc.get("type")):
                self._auto_apply_credit(doc)
        converted = self._auto_convert_prospect(doc, partner)
        self.log("Validation", f"{doc_type_label(doc['type'])} {doc['number']}", doc["id"])
        if not seed:
            self.save()
        message = f"{doc_type_label(doc['type'])} {doc['number']} validée."
        if doc.get("commitment_warning"):
            message += doc["commitment_warning"]
        if converted:
            message += " Prospect converti en client."
        return True, message, "ok"

    def _apply_stock(self, doc, seed=False):
        """Applique le stock d'un bon de livraison, de retour ou de réception.

        Règle du dossier : seuls les bons créent un mouvement. Valider une
        facture, une commande ou un avoir ne touche jamais au stock — le stock
        suit la marchandise, pas la pièce financière. C'est aussi ce qui évite
        le double comptage (bon de réception 50 + facture d'achat 50 = 100).

        Chaque bon n'est appliqué qu'une fois : le drapeau `stock_applied` et
        le couple document + ligne empêchent un second passage, même si une
        validation était rejouée.
        """
        if not doc or doc.get("do_not_create_movement"):
            return
        if doc.get("stock_applied"):
            return
        if not document_moves_stock(doc):
            doc["stock_applied"] = True
            doc["stock_movement"] = "aucun"
            return
        flow = doc.get("flow")
        sign = document_stock_sign(doc)
        if not sign:
            return
        for line in doc.get("lines", []):
            it = self.item(line.get("item_id"))
            if not it:
                continue
            if line_purchase_nature(line):
                # Une immobilisation ou une consommation n'entre pas en stock
                # de marchandises : la case cochée sur la ligne d'achat prime.
                continue
            if item_is_assembly(it):
                # Un ouvrage n'est pas stocké : ce sont ses matières premières
                # qui sortent (BL) ou rentrent (bon de retour).
                if flow == "sale":
                    self._consume_assembly_components(
                        it, parse_number(line.get("qty")) * sign, doc,
                        line_id=line.get("id", ""))
                continue
            if int(it.get("type", 0)) != 0 or not it.get("manage_stock"):
                continue
            if self._movement_exists(doc, it["id"], line.get("id", "")):
                continue
            qty = parse_number(line.get("qty")) * sign
            if abs(qty) < 1e-9:
                continue
            old_stock = parse_number(it.get("real_stock"))
            unit_cost = parse_number(line.get("pu_ht")) if sign > 0 else parse_number(it.get("pump"))
            stock_charge_amount = parse_number(line.get("stock_charge_amount"))
            if sign > 0:
                it["pump"] = pump_after_stock_entry(
                    old_stock, it.get("pump"), qty, unit_cost,
                    stock_charge_amount=stock_charge_amount)
            if sign > 0 and flow == "purchase":
                it["purchase_price"] = round2(line.get("pu_ht"))
            it["real_stock"] = round(old_stock + qty, 3)
            it["virtual_stock"] = round(parse_number(it.get("virtual_stock")) + qty, 3)
            self._record_stock_movement(
                doc, it, qty, unit_cost,
                stock_charge_amount=stock_charge_amount,
                line_id=line.get("id", ""))
        doc["stock_applied"] = True
        doc["stock_movement"] = "bon"

    def _record_stock_movement(self, doc, item, qty, unit_cost,
                               stock_charge_amount=0.0, line_id="",
                               assembly="", assembly_path=""):
        """Écrit un mouvement daté avec le solde de l'article après coup.

        Le solde est celui du stock réel au moment de l'écriture : le journal
        peut ainsi se vérifier ligne à ligne, sans recalcul approximatif.
        """
        doc = doc or {}
        source = stock_movement_source(doc) if doc else "manual"
        subtype = stock_movement_subtype(doc, source)
        movement = {
            "id": uid("MVT"),
            "date": doc.get("date") or iso(today()),
            "created": dt.datetime.now().isoformat(timespec="seconds"),
            "item_id": item["id"],
            "qty": round(qty, 3),
            "type": "Entrée" if qty > 0 else "Sortie",
            "movement_type": 0,          # MovementTypes.Real = 0
            "ebp_subtype": subtype,      # StockMovementDocumentSubTypes
            "document": doc.get("number", ""),
            "doc_id": doc.get("id", ""),
            "doc_type": int(doc.get("type", 0) or 0),
            "flow": doc.get("flow", ""),
            "line_id": line_id,
            "assembly": assembly,
            "assembly_path": assembly_path,
            "storehouse": item.get("storehouse", "Dépôt principal"),
            "unit_cost": round_half_away(unit_cost, PRICE_DECIMALS),
            "stock_charge_amount": round_half_away(stock_charge_amount, PRICE_DECIMALS),
            "stock_after": round(parse_number(item.get("real_stock")), 3),
            "source": source,
        }
        self.data["stock_movements"].insert(0, movement)
        return movement

    def _movement_exists(self, doc, item_id, line_id, assembly_path=""):
        """Vrai si ce bon a déjà écrit exactement ce mouvement de ligne."""
        if not doc or not line_id:
            return False
        for movement in self.data.get("stock_movements", []):
            if (movement.get("doc_id") == doc.get("id")
                    and movement.get("line_id") == line_id
                    and movement.get("item_id") == item_id
                    and (movement.get("assembly_path") or "") == (assembly_path or "")):
                return True
        return False

    def _consume_assembly_components(self, item, qty, doc, depth=0,
                                     line_id="", path=""):
        """Sort (ou remet) les matières premières d'un ouvrage.

        `qty` est signé : négatif sur un bon de livraison, positif sur un bon
        de retour. Les ouvrages imbriqués sont développés jusqu'à
        ASSEMBLY_STOCK_DEPTH.
        """
        if depth > ASSEMBLY_STOCK_DEPTH or abs(parse_number(qty)) < 1e-9:
            return
        for index, comp in enumerate(normalise_components(item.get("components"))):
            component = self.item(comp.get("item_id"))
            if not component:
                continue
            comp_qty = round(parse_number(comp.get("qty")) * parse_number(qty), QTY_DECIMALS)
            if abs(comp_qty) < 1e-9:
                continue
            comp_path = f"{path}.{index}" if path else str(index)
            if item_is_assembly(component):
                self._consume_assembly_components(
                    component, comp_qty, doc, depth + 1, line_id, comp_path)
                continue
            if int(component.get("type", 0)) != 0 or not component.get("manage_stock"):
                continue
            if self._movement_exists(doc, component["id"], line_id, comp_path):
                continue
            old_stock = parse_number(component.get("real_stock"))
            unit_cost = parse_number(comp.get("price")) or item_unit_cost(component)
            component["real_stock"] = round(old_stock + comp_qty, 3)
            component["virtual_stock"] = round(
                parse_number(component.get("virtual_stock")) + comp_qty, 3)
            self._record_stock_movement(
                doc, component, comp_qty, unit_cost,
                line_id=line_id, assembly=item.get("id", ""),
                assembly_path=comp_path)

    def _auto_convert_prospect(self, doc, partner):
        """Un devis ou une commande validé transforme le prospect en client.

        La conversion est volontairement automatique et traçable : elle ne
        modifie ni le code tiers, ni les documents déjà saisis. Elle évite de
        ressaisir la fiche au moment où le client passe réellement commande.
        """
        if not partner or not partner.get("is_prospect"):
            return ""
        if doc.get("flow") != "sale" or int(doc.get("type", 0)) not in (1, 3, 4):
            return ""
        partner["is_prospect"] = False
        partner["converted_at"] = dt.datetime.now().isoformat(timespec="seconds")
        partner["conversion_reason"] = (
            f"{doc_type_label(doc.get('type'))} {doc.get('number', '')} validé")
        self.log("Prospect converti en client",
                 f"{partner.get('id', '')} - {partner.get('name', '')} · "
                 f"{doc_type_label(doc.get('type'))} {doc.get('number', '')}",
                 partner.get("id", ""))
        return partner.get("name", "")

    def _create_commitment(self, doc):
        partner = self.partner(doc.get("partner_id"))
        term = payment_term_for_document(doc, partner)
        due = parse_date(doc.get("due_date")) or document_calculated_due_date(doc,partner)
        amount = parse_number(doc["totals"].get("net_to_pay"))
        if is_credit(doc.get("type")):
            amount = -amount
        doc["payment_term"] = term
        if not doc.get("due_date"):
            doc["due_date"] = due.isoformat()
        commitment = {
            "id": uid("ECH"), "doc_id": doc["id"], "doc_number": doc.get("number", ""),
            "partner_id": doc.get("partner_id", ""), "partner_name": doc.get("partner_name", ""),
            "date": doc.get("date"), "due_date": due.isoformat(), "amount": round2(amount),
            "paid": 0.0, "remaining": round2(amount), "mode": doc.get("payment_mode", "Virement"),
            "remittance_mode": doc.get("remittance_mode", ""),
            "kind": "customer" if doc.get("flow") == "sale" else "supplier", "type": doc.get("type"),
            # SaleCommitmentSchemaTable.LastReminderLevel et LastReminderDate :
            # la relance suivante se date depuis ces deux valeurs
            # (GetFiltredCommitmentIds 0x0600C560 / RVA 0x55D2AC).
            "last_reminder_level": 0, "last_reminder_date": "", "reminder_count": 0,
        }
        self.commitments.append(commitment)
        doc["commitment_id"] = commitment["id"]
        return commitment

    def _auto_apply_credit(self, credit):
        """Lettre automatiquement un avoir avec la facture qu'il corrige.

        Sans ce lettrage, le solde global du client baissait bien (l'avoir est
        une échéance négative) mais la facture continuait d'afficher son
        montant initial comme restant dû. On impute donc l'avoir sur
        l'échéance de la facture d'origine, comme le ferait « Pointage entre
        échéances », et le reliquat affiché devient le vrai reste à payer.
        """
        if not credit or credit.get("credit_applied"):
            return None
        origin = self.doc(credit.get("origin_id"))
        if not origin:
            return None
        inv = next((c for c in self.commitments
                    if c.get("id") == origin.get("commitment_id")), None)
        cr = next((c for c in self.commitments
                   if c.get("id") == credit.get("commitment_id")), None)
        if not inv or not cr:
            return None
        credit_open = abs(min(0.0, parse_number(cr.get("remaining"))))
        invoice_open = max(0.0, parse_number(inv.get("remaining")))
        amount = round2(min(invoice_open, credit_open))
        if amount <= 0.00001:
            credit["credit_applied"] = 0.0
            return None
        inv["paid"] = round2(parse_number(inv.get("paid")) + amount)
        inv["remaining"] = round2(parse_number(inv.get("remaining")) - amount)
        cr["paid"] = round2(parse_number(cr.get("paid")) - amount)
        cr["remaining"] = round2(parse_number(cr.get("remaining")) + amount)
        credit["credit_applied"] = amount
        credit["applied_to_invoice"] = origin.get("id", "")
        credit["applied_to_invoice_number"] = origin.get("number", "")
        settlement = {
            "id": uid("REG"), "date": iso(today()), "amount": 0.0,
            "mode": "Avoir", "remittance_mode": "Aucun",
            "bank": "", "reference": (f"Avoir {credit.get('number', '')} sur "
                                      f"{origin.get('number', '')}"),
            "allocations": [{"commitment_id": inv["id"], "amount": amount},
                            {"commitment_id": cr["id"], "amount": -amount}],
            "kind": inv.get("kind", "customer"),
            "partner_id": credit.get("partner_id", ""),
            "partner_name": credit.get("partner_name", ""),
        }
        self.data.setdefault("settlements", []).insert(0, settlement)
        self.log("Avoir imputé",
                 f"{credit.get('number', '')} → {origin.get('number', '')} : "
                 f"{money(amount)}", credit.get("id", ""))
        return amount

    def delete_document(self, doc_id):
        doc = self.doc(doc_id)
        if not doc:
            return False, "Document introuvable."
        if doc.get("transfer_sealed"):
            return False, ("Document scellé après sa transformation : il ne peut plus "
                           "être supprimé. Créez un avoir si une correction est nécessaire.")
        if doc.get("validation_state"):
            return False, ("Conformité anti-fraude : une facture, un avoir ou un acompte validé "
                           "ne peut jamais être supprimé. Transformez-le en avoir.")
        # DocumentHelper.IsDocumentTransferedToInvoice (0x060070F0 /
        # RVA 0x35B7A4) compte les DocumentLineAssociation de la pièce
        # (OriginDocumentId, TransferedDocumentSubType, TransferedDocumentId)
        # et refuse la suppression dès qu'une ligne a été transférée. On ne se
        # fie donc pas au seul scellement : une commande partiellement livrée
        # reste ouverte à son reliquat, mais sa suppression laisserait un BL
        # orphelin et est refusée de la même façon.
        children = self.document_children(doc_id)
        if children:
            child = children[0]
            return False, ("Ce document est lié à "
                           f"{doc_type_label(int(child.get('type', 0) or 0))} "
                           f"{child.get('number', '')} : sa suppression est refusée. "
                           "Supprimez d'abord la pièce liée ou laissez la chaîne intacte.")
        # Supprimer un bon de livraison/réception rend au bon de commande les
        # quantités qu'il avait livrées : la réservation du reliquat doit
        # remonter, et une commande qui n'était scellée que par cette
        # livraison complète redevient ouverte.
        origin = self.doc(doc.get("origin_id")) if doc.get("origin_id") else None
        if (origin and int(origin.get("type", 0) or 0) in ORDER_STOCK_TYPES
                and int(doc.get("type", 0) or 0) in (6, 22)):
            given_back = {}
            for line in doc.get("lines", []):
                key = line.get("origin_line_id") or ""
                given_back[key] = given_back.get(key, 0.0) + parse_number(line.get("qty"))
            restored = False
            for line in origin.get("lines", []):
                back = given_back.get(line.get("id", ""), 0.0)
                if back:
                    line["delivered_qty"] = max(
                        0.0, parse_number(line.get("delivered_qty")) - back)
                    restored = True
            if restored:
                fully = all(
                    parse_number(line.get("delivered_qty")) + 0.000001
                    >= parse_number(line.get("qty"))
                    for line in origin.get("lines", []))
                if not fully:
                    origin["transfer_sealed"] = False
                    origin["sealed"] = False
                    origin["state"] = 0
                    origin["partially_delivered"] = any(
                        parse_number(line.get("delivered_qty")) > 0
                        for line in origin.get("lines", []))
                    origin["transformed_to_id"] = ""
                    origin["transformed_to_type"] = 0
                    origin["transformed_to_number"] = ""
        self.documents.remove(doc)
        # Une pièce supprimée libère les créneaux de planification qu'elle
        # facturait, sinon ils resteraient marqués « facturé » sans facture.
        for slot in self.planning_slots:
            if slot.get("invoice_id") == doc_id:
                slot["invoice_id"] = ""
                slot["invoice_number"] = ""
                slot["to_invoice"] = True
        # commitments est une propriete en lecture seule : on remplace la
        # liste dans les donnees du dossier au lieu de reassigner l'attribut.
        self.data["commitments"] = [c for c in self.commitments
                                    if c.get("doc_id") != doc_id]
        self.log("Suppression brouillon", f"{doc_type_label(doc['type'])} {doc.get('number','')}", doc_id)
        self.save()
        return True, "Brouillon supprimé."

    # -- devalidation exceptionnelle par code developpeur -------------------
    DEV_DEVALIDATION_CODE = "rosebud"

    def devalidate_document(self, doc_id, reason="", code=""):
        """Rouvre une piece validee apres saisie du code developpeur.

        Le bouton « Supprimer » d'une piece validee affiche d'abord
        l'avertissement anti-fraude ; c'est seulement dans cette fenetre que
        le code est demande. Le code ne remplace aucune regle : la piece doit
        etre sans enfant, sans reglement, et le motif est obligatoire. La
        trace de validation et le motif de devalidation restent dans
        l'historique de la piece.
        """
        doc = self.doc(doc_id)
        if not doc:
            return False, "Document introuvable."
        if _text(code).strip().casefold() != self.DEV_DEVALIDATION_CODE:
            return False, "Code développeur invalide."
        reason = _text(reason)
        if not reason:
            return False, "Indiquez le motif de la dévalidation."
        if not (doc.get("validation_state") or doc.get("sealed")
                or doc.get("transfer_sealed")):
            return False, "Ce document n'est pas validé : il est déjà modifiable."
        children = self.document_children(doc_id)
        if children:
            child = children[0]
            return False, ("Cette pièce est liée à "
                           f"{doc_type_label(int(child.get('type', 0) or 0))} "
                           f"{child.get('number', '')} : la dévalidation casserait "
                           "la chaîne documentaire. Supprimez ou dévalidez d'abord "
                           "la pièce liée.")
        commitments = [c for c in self.commitments if c.get("doc_id") == doc_id]
        commitment_ids = {c.get("id") for c in commitments if c.get("id")}
        linked_settlement = None
        for settlement in self.data.get("settlements", []):
            if any((a or {}).get("commitment_id") in commitment_ids
                   for a in (settlement.get("allocations") or [])):
                linked_settlement = settlement
                break
        if linked_settlement or any(abs(parse_number(c.get("paid"))) > 0.00001
                                    for c in commitments):
            return False, ("Des règlements sont rattachés à cette pièce : "
                           "dépointez-les avant de la dévalider.")
        # Une entrée de stock met à jour le PUMP et le prix d'achat : les
        # annuler proprement demanderait de rejouer tout l'historique de
        # valorisation. On refuse donc les bons d'entrée (réception, retour
        # client) ; une sortie de stock (bon de livraison) se remet exactement.
        if (doc.get("stock_applied") and document_moves_stock(doc)
                and document_stock_sign(doc) > 0):
            return False, ("Cette pièce a fait entrer du stock et recalculé le "
                           "PUMP : sa dévalidation est refusée. Corrigez-la par "
                           "un avoir ou un bon de retour.")
        reversed_movements = self._reverse_stock(doc)
        if commitments:
            self.data["commitments"] = [
                c for c in self.commitments if c.get("doc_id") != doc_id]
        doc.pop("commitment_id", None)
        for slot in self.planning_slots:
            if slot.get("invoice_id") == doc_id:
                slot["invoice_id"] = ""
                slot["invoice_number"] = ""
                slot["to_invoice"] = True
        now = dt.datetime.now().isoformat(timespec="seconds")
        doc["devalidated_at"] = now
        doc["devalidated_by"] = "Administrateur"
        doc["devalidation_code"] = "code développeur"
        doc["devalidation_reason"] = reason
        doc["devalidation_count"] = int(doc.get("devalidation_count", 0) or 0) + 1
        doc.setdefault("devalidation_history", []).append({
            "at": now, "by": "Administrateur", "reason": reason,
            "previous_number": doc.get("number", ""),
            "previous_validation_at": doc.get("validated_at", ""),
            "reversed_stock_movements": reversed_movements,
        })
        doc.setdefault("validation_history", []).append({
            "at": now, "by": "Administrateur",
            "action": "Dévalidation (code développeur)", "reason": reason,
            "sealed": False, "transferred": False,
        })
        doc["validation_state"] = 0
        doc["state"] = 0
        doc["sealed"] = False
        doc["transfer_sealed"] = False
        doc["invoiced"] = False
        self.add_history(doc, "Dévalidation",
                         f"Motif : {reason} (code développeur) — pièce rouverte")
        self.log("Dévalidation", f"{doc_type_label(doc['type'])} "
                 f"{doc.get('number', '')} — {reason}", doc_id)
        self.save()
        return True, (f"{doc_type_label(doc['type'])} {doc.get('number', '')} "
                      "dévalidée et déverrouillée. Le motif est enregistré.")

    def _reverse_stock(self, doc):
        """Retire les mouvements de stock ecrits par la validation d'un bon.

        La devalidation doit rendre le stock exactement comme avant, sinon un
        bon de livraison rouvert laisserait une sortie fantome. Les mouvements
        sont supprimes et le stock reel/virtuel est recale du meme montant.
        """
        if not doc or not doc.get("stock_applied"):
            return 0
        doc_id = doc.get("id", "")
        movements = [m for m in self.data.get("stock_movements", [])
                     if m.get("doc_id") == doc_id]
        for movement in movements:
            item = self.item(movement.get("item_id"))
            if not item:
                continue
            qty = parse_number(movement.get("qty"))
            item["real_stock"] = round(parse_number(item.get("real_stock")) - qty, 3)
            item["virtual_stock"] = round(
                parse_number(item.get("virtual_stock")) - qty, 3)
        if movements:
            self.data["stock_movements"] = [
                m for m in self.data.get("stock_movements", [])
                if m.get("doc_id") != doc_id]
        doc["stock_applied"] = False
        doc["stock_movement"] = ""
        return len(movements)

    def _inherited_deposit_ids(self, src):
        """Acomptes à reprendre sur une pièce transformée.

        Un bon de livraison n'est pas une pièce financière : il ne déduit pas
        l'acompte de son total. La facture qui en découle doit pourtant le
        reprendre, même si le BL a été créé par « Livrer la commande » (qui ne
        recopie pas les acomptes). On remonte donc la chaîne d'origine
        (BL → commande → devis) pour retrouver les factures d'acompte
        réellement validées, sans jamais les compter deux fois.
        """
        ids = []
        seen = set()
        current = src
        while current and current.get("id") not in seen:
            seen.add(current.get("id"))
            for dep_id in current.get("deposit_ids", []):
                if dep_id not in ids:
                    ids.append(dep_id)
            parent_id = current.get("origin_id")
            current = self.doc(parent_id) if parent_id else None
        return ids

    def _mark_transferred(self, src, target):
        """Scelle la pièce d'origine après une transformation.

        Le scellement est distinct de la validation légale : il empêche toute
        nouvelle transformation et toute modification de la pièce source, même
        si celle-ci n'était qu'un devis ou une commande non validée. La fiche
        garde la trace de la pièce créée (type, numéro, identifiant).
        """
        if not src or not target:
            return
        # La pièce d'origine a été validée juste avant la transformation : son
        # numéro est définitif, elle est scellée et ne peut plus être modifiée.
        # La nouvelle pièce, elle, reste un brouillon modifiable.
        src["transfer_sealed"] = True
        src["sealed"] = True
        src["transformed_at"] = dt.datetime.now().isoformat(timespec="seconds")
        src["transformed_by"] = "Administrateur"
        src["transformed_to_id"] = target.get("id", "")
        src["transformed_to_type"] = int(target.get("type", 0) or 0)
        src["transformed_to_number"] = target.get("number", "")
        links = src.setdefault("transformed_to_ids", [])
        if target.get("id") and target["id"] not in links:
            links.append(target["id"])
        src["state"] = 3

    def transform_document(self, doc_id, target_type=None, auto_validate=False):
        src = self.doc(doc_id)
        if not src:
            return None, "Document introuvable."
        typ = int(src.get("type", 1))
        # Une pièce transformée est scellée : la seule suite autorisée est
        # l'avoir complémentaire d'une facture qui n'a été créditée qu'en
        # partie. On vérifie le reliquat réel, jamais le seul drapeau.
        if src.get("transfer_sealed"):
            credit_target = CREDIT_TARGETS.get(typ)
            available = (self.credit_available(src["id"])
                         if credit_target and not src.get("credited") else {})
            has_remainder = any(parse_number(q) > 0.00001
                                for q in available.values())
            if not (credit_target and has_remainder):
                return (None, "Ce document est scellé après sa transformation : "
                              "aucune nouvelle transformation n'est possible. "
                              "Seule une facture partiellement créditée accepte "
                              "un avoir complémentaire.")
            if target_type is None:
                target_type = credit_target
            if int(target_type) != credit_target:
                return (None, "Ce document est scellé : seul un avoir "
                              "complémentaire pour le reliquat peut encore être créé.")
        elif src.get("progress_ids") and not src.get("fully_progressed"):
            return (None, "Ce document est déjà facturé en situations : terminez "
                          "l'avancement ou transformez la dernière situation.")
        # Verrou de réalité : même si un dossier ancien ou importé a perdu le
        # drapeau de scellement, les quantités livrées et les pièces liées
        # interdisent de recréer un BL ou une facture déjà émis.
        requested = int(target_type) if target_type is not None else None
        if not src.get("transfer_sealed"):
            if typ in (4, 21):
                state = self.order_delivery_state(src)
                receipt_type = 6 if typ == 4 else 22
                invoice_type = 2 if typ == 4 else 23
                if state["fully_delivered"]:
                    if state["has_invoice"]:
                        return (None, "Cette commande a déjà été entièrement livrée "
                                      "et facturée : aucun nouveau bon de livraison "
                                      "n'est possible.")
                    return (None, "Cette commande est déjà entièrement livrée : "
                                  "aucun nouveau bon de livraison n'est possible.")
                if state["has_invoice"] and requested in (None, receipt_type, invoice_type):
                    return (None, "Cette commande est déjà facturée : aucun nouveau "
                                  "bon de livraison n'est possible.")
                if state["has_bl"] and requested in (None, receipt_type):
                    return (None, "Un bon de livraison existe déjà pour cette commande : "
                                  "utilisez « Livrer la commande » pour le seul reliquat.")
                if state["has_bl"] and requested == invoice_type:
                    return (None, "Cette commande a déjà un bon de livraison : "
                                  "facturez le bon de livraison, pas la commande.")
                if state["delivered"] > 0.000001 and requested in (None, receipt_type, invoice_type):
                    return (None, "Cette commande a déjà été partiellement livrée : "
                                  "utilisez « Livrer la commande » pour le reliquat.")
            elif typ in (6, 22) and requested in (2, 23):
                if any(int(child.get("type", 0) or 0) in (2, 7, 23)
                       for child in self.document_children(src.get("id"))):
                    return (None, "Ce bon de livraison est déjà facturé : "
                                  "aucune seconde facture n'est possible.")
            elif typ in (1, 3, 5, 10, 20) and self.document_children(src.get("id")):
                return (None, "Ce document a déjà été transformé : "
                              "aucune nouvelle transformation n'est possible.")
        targets = transform_targets(src, self)
        if target_type is None:
            target_type = targets[0] if targets else None
        if not target_type:
            if typ in CREDIT_TARGETS and src.get("credited"):
                return None, "Cette facture est déjà intégralement créditée."
            return None, "Aucune transformation standard pour ce document."
        if int(target_type) not in targets:
            return (None, f"{doc_type_label(int(target_type))} n'est pas une transformation "
                          f"directe de {doc_type_label(typ)}.")
        target_type = int(target_type)
        # Règle du dossier : dès qu'une pièce est transférée, la pièce
        # d'origine est d'abord validée (numéro définitif, contrôles légaux et
        # de stock) puis scellée. La pièce créée reste au contraire un brouillon
        # modifiable ; sa validation se fait après vérification, depuis sa
        # propre fiche. On ne valide donc jamais la cible ici.
        if not src.get("validation_state"):
            ok, validation_message, _validation_code = self.validate_document(src["id"])
            if not ok:
                return (None,
                        "La pièce d'origine doit être validée avant sa transformation : "
                        + validation_message)
            src = self.doc(doc_id) or src
        # Un avoir est une pièce financière : il ne reprend ni le port ni les
        # remises de pied de la facture. On passe par le même constructeur que
        # l'avoir partiel, qui ne crédite que le reliquat exact.
        if target_type in (9, 11) and typ in (2, 7, 10):
            return self.create_credit_note(
                src["id"], mode="total",
                reason=("Avoir complémentaire" if src.get("transfer_sealed")
                        else "Avoir total"),
                validate=False)
        carry_deposits = target_type not in (9, 11, 24)
        # Un avoir complémentaire ne reprend que le reliquat exact de chaque
        # ligne déjà créditée, jamais à nouveau la quantité facturée entière.
        credit_remainder = None
        if target_type in CREDIT_TARGETS.values() and typ in CREDIT_TARGETS:
            credit_remainder = self.credit_available(src["id"])
        # Une facture finale après des factures d'avancement ne facture que le
        # solde : les quantités déjà facturées par situation sont retirées.
        progress_percent = 0.0
        if target_type == 2 and typ in (1, 3, 4, 5):
            progress_percent = min(100.0, self.progress_summary(src["id"])["percent"])
        new = {
            "id": uid("DOC"), "flow": src.get("flow"), "type": int(target_type),
            "series": SERIES.get(int(target_type), "XX"), "number": "",
            "date": today().isoformat(), "due_date": "", "validity_date": "", "validity_days": 0,
            "partner_id": src.get("partner_id", ""),
            "partner_name": src.get("partner_name", ""), "state": 0, "validation_state": 0,
            "validated_at": "", "validated_by": "", "payment_mode": src.get("payment_mode", "Virement"),
            **self.commercial_payment_fields(src, self.partner(src.get("partner_id"))),
            "payment_term_origin": "piece",
            "colleague": src.get("colleague", ""), "price_list": src.get("price_list", "Tarif général"),
            "discount_rate": src.get("discount_rate", 0), "financial_discount_rate": src.get("financial_discount_rate", 0),
            "shipping_ht": src.get("shipping_ht", 0), "shipping_vat_rate": src.get("shipping_vat_rate", 20),
            "ecotax_ht": src.get("ecotax_ht", 0), "notes": src.get("notes", ""), "reference": src.get("reference", ""),
            # Une pièce engendrée suit le mode de calcul de sa pièce d'origine :
            # une pièce historique (en-tête seul) ne se met pas à recalculer
            # l'éco-contribution de ses lignes par surprise.
            "ecotax_from_lines": bool(src.get("ecotax_from_lines")),
            "template": src.get("template", ""),
            "analytical_section_id": src.get("analytical_section_id", ""),
            "origin_type": typ, "origin_number": src.get("number", ""), "origin_id": src["id"],
            "origin_chain": document_origin_chain(self, src) + [document_origin_entry(src)],
            "lines": [], "deposit_ids": list(src.get("deposit_ids", [])) if carry_deposits else [],
            "deposit_amount": parse_number(src.get("deposit_amount")) if carry_deposits else 0.0,
            "deposit_config": dict(src.get("deposit_config") or default_deposit_config()) if carry_deposits else default_deposit_config(),
            "remaining_to_deliver": 0.0,
            "do_not_create_movement": False, "sealed": False,
            "transfer_sealed": False, "transformed_to_id": "", "transformed_to_type": 0,
            "transformed_to_number": "", "transformed_at": "", "transformed_by": "",
            "transformed_to_ids": [],
            "operation_category": src.get("operation_category", ""),
            "vat_payment_mode": src.get("vat_payment_mode", "Débits"),
            "buyer_reference": "", "service_code": "", "routing_code": "", "target_pa": "",
            "rfe_status": 0, "payment_provider_id": "", "online_payment_status": 0,
            "signature_status": "", "ocr_status": "", "deal": src.get("deal", ""),
            "progress_deduction_percent": progress_percent, "credited_ids": [],
            "history": [], "created": dt.datetime.now().isoformat(timespec="seconds"),
        }
        if target_type in (9, 11, 24):
            # Un avoir ne reprend pas le port ni les remises de pied.
            new["discount_rate"] = 0.0
            new["financial_discount_rate"] = 0.0
            new["shipping_ht"] = 0.0
            new["ecotax_ht"] = 0.0
        if progress_percent:
            new["notes"] = (str(src.get("notes", "")).strip() + " " +
                            f"Solde après {number_fr(progress_percent, 2)} % déjà facturé "
                            f"en facture(s) d'avancement.").strip()

        if carry_deposits:
            # Un acompte saisi sur le devis ou la commande suit toute la chaîne
            # (y compris un BL créé par « Livrer la commande ») et se déduit
            # une seule fois. Il est imputé à la première facture de la chaîne :
            # les autres livraisons facturées ensuite ne le déduisent plus.
            for dep_id in self._inherited_deposit_ids(src):
                dep = self.doc(dep_id)
                if not dep or dep.get("partner_id") != new.get("partner_id"):
                    continue
                already_invoiced = any(
                    int(other.get("type", 0)) in (2, 7)
                    and dep_id in other.get("deposit_ids", [])
                    for other in self.documents)
                if not already_invoiced and dep_id not in new["deposit_ids"]:
                    new["deposit_ids"].append(dep_id)

        if is_quote(int(target_type)):
            days = clamp_quote_validity_days(
                src.get("validity_days") or self.settings["sales"].get(
                    "quote_validity_days", QUOTE_VALIDITY_DEFAULT_DAYS))
            start = parse_date(new["date"], today())
            new["validity_days"] = days
            new["validity_date"] = (start + dt.timedelta(days=days)).isoformat()
        else:
            # La condition choisie sur le devis devient une date d'échéance
            # seulement sur la pièce qui crée un règlement.
            new["due_date"] = document_calculated_due_date(new, self.partner(new.get("partner_id"))).isoformat()
            new["due_date_mode"] = "auto"
        if carry_deposits and src.get("deposit_source_id") and not src.get("deposit_ids"):
            # Un acompte transformé/dupliqué garde la référence de son document d'origine.
            new["deposit_source_id"] = src.get("deposit_source_id")
            new["deposit_source_number"] = src.get("deposit_source_number", "")
            new["deposit_percent"] = src.get("deposit_percent", 0)
            new["deposit_base"] = src.get("deposit_base", "TTC")
            new["deposit_amount"] = src.get("deposit_amount", 0)
        for line in src.get("lines", []):
            copy = dict(line)
            copy["id"] = uid("L")
            copy["amount_ht"] = 0.0
            copy["origin_line_id"] = line.get("id", "")
            if (typ, target_type) in ((4, 6), (21, 22)):
                # Bon de livraison (vente) ou bon de réception (achat) :
                # seule la quantité restante est transférée, pour que le
                # reliquat reste réservé et livrable.
                copy["qty"] = max(0.0, parse_number(line.get("qty")) - parse_number(line.get("delivered_qty")))
                copy["delivered_qty"] = 0.0
            if typ == 6 and target_type == 2:
                new["do_not_create_movement"] = True
                copy["qty"] = max(0.0, parse_number(line.get("qty")) - parse_number(line.get("invoiced_qty")))
                copy["invoiced_qty"] = copy["qty"]
            if progress_percent:
                copy["qty"] = round(parse_number(line.get("qty")) * (100.0 - progress_percent) / 100.0, QTY_DECIMALS)
                copy["invoiced_qty"] = copy["qty"]
            if credit_remainder is not None:
                # Avoir complémentaire : uniquement le reliquat non crédité.
                copy["qty"] = min(parse_number(copy.get("qty")),
                                  parse_number(credit_remainder.get(line.get("id", ""), 0.0)))
                copy["delivered_qty"] = copy["qty"]
                copy["invoiced_qty"] = copy["qty"]
            new["lines"].append(copy)
        new["lines"] = [l for l in new["lines"] if parse_number(l.get("qty")) > 0]
        if not new["lines"]:
            return None, "Toutes les quantités ont déjà été transformées ou facturées."
        if progress_percent:
            # Port et éco-contribution suivent la même quote-part que les lignes.
            ratio = (100.0 - progress_percent) / 100.0
            new["shipping_ht"] = round_amount(parse_number(new.get("shipping_ht")) * ratio)
            new["ecotax_ht"] = round_amount(parse_number(new.get("ecotax_ht")) * ratio)
        self.recalc(new)
        if not new.get("number"):
            new["number"] = self.assign_number(new, final=False)
        self.documents.append(new)
        if (typ, target_type) in ((4, 6), (21, 22)):
            delivered_by_origin = {}
            for dst_line in new.get("lines", []):
                origin = dst_line.get("origin_line_id") or ""
                delivered_by_origin[origin] = (
                    delivered_by_origin.get(origin, 0.0) + parse_number(dst_line.get("qty")))
            for src_line in src.get("lines", []):
                added = delivered_by_origin.get(src_line.get("id", ""), 0.0)
                if added:
                    src_line["delivered_qty"] = min(
                        parse_number(src_line.get("qty")),
                        parse_number(src_line.get("delivered_qty")) + added)
            fully_delivered = all(
                parse_number(l.get("delivered_qty")) + 0.000001 >= parse_number(l.get("qty"))
                for l in src.get("lines", []))
            if fully_delivered:
                src["state"] = 3
            self.recalc(src)
        if typ == 6:
            src["invoiced"] = True
            src["state"] = 3
        if typ in (1, 3, 5) and target_type in (4, 6):
            src["state"] = 3
        if target_type in (9, 11, 24):
            src.setdefault("credited_ids", []).append(new["id"])
            src["credited_amount"] = round_amount(
                sum(parse_number(self.document_total(self.doc(x)).get("net_to_pay"))
                    for x in src.get("credited_ids", []) if self.doc(x)))
            remaining_total = 0.0
            for line in src.get("lines", []):
                credited = sum(parse_number(c.get("qty")) for c in self._credit_lines_for(src, line))
                remaining_total += max(0.0, parse_number(line.get("qty")) - credited)
            src["credited"] = remaining_total <= 0.00001
        # La source est scellée une fois la nouvelle pièce réellement créée.
        # Un avoir complémentaire reste possible si le reliquat n'est pas nul.
        self._mark_transferred(src, new)
        self.add_history(new, "Transformation", f"Depuis {doc_type_label(typ)} {src.get('number','')}")
        self.add_history(src, "Transformation",
                         f"Vers {doc_type_label(target_type)} (brouillon)")
        self.log("Transformation", f"{doc_type_label(typ)} {src.get('number','')} → {doc_type_label(target_type)}", new["id"])
        self.save()
        message = (f"{doc_type_label(target_type)} {new.get('number', '') or 'brouillon'} "
                   f"créé en brouillon. {doc_type_label(typ)} {src.get('number', '')} "
                   "a été validée et scellée. Vérifiez la nouvelle pièce puis validez-la.")
        return new["id"], message

    def duplicate_as_credit(self, doc_id):
        return self.transform_document(doc_id, 9 if self.doc(doc_id) and self.doc(doc_id).get("flow") == "sale" else 24)

    def add_deposit_to_invoice(self, invoice_id, deposit_id):
        inv = self.doc(invoice_id)
        dep = self.doc(deposit_id)
        if not inv or not dep:
            return False, "Document introuvable."
        if int(dep.get("type")) not in (10, 25):
            return False, "Sélectionnez une facture d'acompte."
        if dep.get("partner_id") != inv.get("partner_id"):
            return False, "L'acompte doit appartenir au même tiers."
        if not dep.get("validation_state"):
            # L'affectation d'un acompte n'est pas une transformation : elle ne
            # doit jamais valider la pièce à la place de l'utilisateur.
            return False, ("Validez d'abord la facture d'acompte "
                           f"{dep.get('number', '')} : seule la validation "
                           "explicite ou une transformation peut la valider.")
        if deposit_id not in inv.setdefault("deposit_ids", []):
            inv["deposit_ids"].append(deposit_id)
        self.recalc(inv)
        self.add_history(inv, "Acompte affecté", f"{dep.get('number','')} - {money(dep['totals']['net_to_pay'])}")
        self.save()
        return True, "Acompte affecté."

    def create_deposit_invoice(self, parent_id, percent=None, amount=None, base="TTC",
                               vat_rate=None, date=None, label="", due_days=None,
                               mode=None, attach=True, validate=False):
        """Crée une facture d'acompte paramétrable depuis un devis, une commande ou une facture.

        Le pourcentage et le montant sont deux façons de décrire le même acompte :
        si le montant est fourni il fait foi, sinon il est calculé à partir du
        pourcentage. `base` vaut « HT » ou « TTC » et désigne la base de calcul.
        """
        parent = self.doc(parent_id)
        if not parent:
            return None, "Document introuvable."
        if int(parent.get("type")) in (10, 25):
            return None, "Une facture d'acompte ne peut pas porter un autre acompte."
        if parent.get("transfer_sealed"):
            return None, ("Ce document est scellé après sa transformation : "
                          "aucun acompte ne peut plus y être rattaché.")
        flow = parent.get("flow", "sale")
        dep_type = 10 if flow == "sale" else 25
        partner = self.partner(parent.get("partner_id"))
        if not partner:
            return None, "Sélectionnez un tiers avant de créer l'acompte."
        parent_tot = self.recalc(parent)
        base_key = "HT" if str(base).upper() == "HT" else "TTC"
        base_total = parse_number(parent_tot.get("amount_ht" if base_key == "HT" else "amount_ttc"))
        if base_total <= 0:
            return None, "Le document n'a pas encore de montant : ajoutez au moins une ligne."
        pct = parse_number(percent, 0)
        amt = parse_number(amount, 0)
        if amt <= 0:
            if pct <= 0:
                pct = parse_number(self.settings["sales"].get("deposit_percent", 30), 30)
            amt = round2(base_total * pct / 100.0)
        else:
            pct = round(pct if pct > 0 else (amt / base_total * 100.0), 4)
        if amt <= 0:
            return None, "Le montant de l'acompte doit être supérieur à zéro."
        if amt > base_total + 0.01:
            return None, "L'acompte ne peut pas dépasser le montant du document."
        rate = parse_number(vat_rate, parse_number(self.settings["sales"].get("deposit_vat_rate", 20)))
        dep_date = parse_date(date, today())
        days = int(parse_number(due_days, parse_number(self.settings["sales"].get("deposit_due_days", 0), 0)))
        amount_ht = round8(amt / (1 + rate / 100.0)) if base_key == "TTC" else round8(amt)
        amount_ttc = round2(amount_ht * (1 + rate / 100.0))
        pct_text = number_fr(pct, 2).rstrip("0").rstrip(",")
        caption = (label or "").strip() or (
            f"Acompte {pct_text} % sur {doc_type_label(parent.get('type'))} {parent.get('number','')}".strip())
        dep_id = self.new_document(dep_type, partner["id"], date=dep_date, save=False)
        dep = self.doc(dep_id)
        dep["number"] = self.assign_number(dep, final=False)
        dep["payment_mode"] = parent.get("payment_mode") or partner.get("settlement_mode", "Virement")
        dep["remittance_mode"] = parent.get("remittance_mode", "")
        dep["payment_term"] = f"{days} jours date de facture" if days > 0 else "Comptant"
        dep["payment_condition"] = None
        dep["payment_term_origin"] = "piece"
        dep["due_date_mode"] = "auto"
        dep["due_date"] = (dep_date + dt.timedelta(days=max(0, days))).isoformat()
        dep["deposit_source_id"] = parent["id"]
        dep["deposit_source_number"] = parent.get("number", "")
        dep["deposit_percent"] = round(pct, 4)
        dep["deposit_base"] = base_key
        dep["deposit_amount_base"] = round2(amt)
        dep["reference"] = parent.get("number", "")
        self.add_line_to_doc(dep_id, "", qty=1, pu=amount_ht, vat=rate,
                             caption=caption, save=False)
        self.recalc(dep)
        config = {
            "mode": mode if mode in ("percent", "amount", "both") else ("amount" if amt else "percent"),
            "percent": round(pct, 4), "amount": round2(amt), "base": base_key,
            "vat_rate": rate, "due_days": max(0, days), "label": caption,
        }
        parent["deposit_config"] = dict(config)
        if attach:
            ids = parent.setdefault("deposit_ids", [])
            if dep_id not in ids:
                ids.append(dep_id)
            parent["deposit_amount"] = amount_ttc
        self.recalc(parent)
        message = (f"Facture d'acompte {dep.get('number','')} créée en brouillon "
                   f"({money(amount_ttc)}). Vérifiez-la puis validez-la depuis sa fiche.")
        if validate:
            ok, msg, _ = self.validate_document(dep_id)
            if not ok:
                message = f"Facture d'acompte {dep.get('number','')} créée en brouillon : {msg}"
            else:
                message = f"Facture d'acompte {dep.get('number','')} créée et validée ({money(amount_ttc)})."
        self.recalc(parent)
        self.add_history(parent, "Facture d'acompte",
                         f"{dep.get('number','')} - {money(amount_ttc)} - {pct_text} %")
        self.log("Facture d'acompte", f"{dep.get('number','')} - {money(amount_ttc)}", dep_id)
        self.save()
        return dep_id, message

    # -- factures d'avancement (situations) -------------------------------
    def progress_summary(self, parent_id):
        """État de facturation d'avancement d'un devis ou d'une commande."""
        parent = self.doc(parent_id)
        docs = []
        seen = set()
        if parent:
            for pid in parent.get("progress_ids", []):
                d = self.doc(pid)
                if d and d["id"] not in seen:
                    docs.append(d)
                    seen.add(d["id"])
        for d in self.documents:
            if d.get("progress_source_id") == parent_id and d["id"] not in seen:
                docs.append(d)
                seen.add(d["id"])
        docs.sort(key=lambda d: (d.get("date", ""), d.get("created", "")))
        percent = sum(parse_number(d.get("progress_percent")) for d in docs)
        billed_ht = sum(parse_number(self.document_total(d).get("amount_ht"))
                        for d in docs if d.get("validation_state"))
        billed_ttc = sum(parse_number(self.document_total(d).get("net_to_pay"))
                         for d in docs if d.get("validation_state"))
        return {
            "docs": docs, "percent": round(percent, 4),
            "remaining_percent": round(max(0.0, 100.0 - percent), 4),
            "billed_ht": round_amount(billed_ht), "billed_ttc": round_amount(billed_ttc),
        }

    def progress_line_state(self, parent_id):
        """Cumul d'avancement de chaque ligne d'origine, lu dans l'IL.

        EBP ne stocke pas un pourcentage unique par document : chaque ligne
        de situation porte `TotalQuantityProgressPercentage` (champ 0x040058F1)
        et `PreviousTotalQuantityProgressPercentage` (0x040058F2). Le cumul
        d'une ligne se relit donc ligne à ligne
        (`ProgressStateHelper.CalculateQuantityProgressValues<T>`
        0x06010EE7 / RVA 0x7B3C1C). Les situations antérieures à cette version
        n'ont pas le champ : leur quantité facturée divisée par la quantité de
        référence redonne le même cumul.
        """
        parent = self.doc(parent_id)
        reference = {line.get("id"): parse_number(line.get("qty"))
                     for line in (parent or {}).get("lines", [])}
        state = {}
        for doc in self.documents:
            if doc.get("progress_source_id") != parent_id:
                continue
            for line in doc.get("lines", []):
                line_id = line.get("origin_line_id")
                if not line_id:
                    continue
                stored = line.get("progress_line_cumulative")
                if stored is None:
                    base = reference.get(line_id, 0.0)
                    stored = (parse_number(line.get("qty")) / base * 100.0
                              if base else 0.0)
                state[line_id] = max(state.get(line_id, 0.0),
                                     parse_number(stored))
        return {line_id: round(min(100.0, max(0.0, value)), 4)
                for line_id, value in state.items()}

    def progress_weighted_percent(self, parent, targets):
        """Pourcentage du document, moyenne pondérée des lignes (IL).

        `CalculateProgressPercentageFromAmount` 0x06010EEB / RVA 0x7B4F98
        calcule le pourcentage d'une ligne à partir de son montant HT :
        (TotalProgressRealNetAmountVatExcluded −
        PreviousTotalProgressRealNetAmountVatExcluded) /
        Reference.RealNetAmountVatExcluded × 100 (IL_02CB–IL_0316), et
        `CalculateTotalProgressPercentageFromAmount` 0x06010EEC / RVA 0x7B5628
        borne le cumul à 100 % (IL_023A–IL_0289). Au niveau du document, la
        moyenne se fait donc par les montants HT des lignes, pas en additionnant
        des pourcentages de lignes différentes.
        """
        parent = parent or {}
        total = 0.0
        weighted = 0.0
        for line in parent.get("lines", []):
            amount = abs(parse_number(line.get("amount_ht")))
            target = min(100.0, max(0.0, parse_number(targets.get(line.get("id"), 0.0))))
            if amount <= 0:
                continue
            total += amount
            weighted += amount * target
        if total <= 0:
            values = [min(100.0, max(0.0, parse_number(t)))
                      for t in (targets or {}).values()]
            return round(sum(values) / len(values), 4) if values else 0.0
        return round(min(100.0, weighted / total), 4)

    def create_progress_invoice(self, parent_id, percent, label="", date=None,
                                validate=False, base="TTC", cumulative=False,
                                line_percents=None):
        """Crée une facture d'avancement (situation) sur un devis ou une commande.

        Le pourcentage porte sur les lignes du document d'origine : la pièce
        reprend les articles, quantités et taux de TVA au prorata, ce qui donne
        une ventilation de TVA exacte. La pièce ne mouvemente pas le stock.
        Les situations successives partagent la série SIT et un compteur unique ;
        le pourcentage cumulé ne peut pas dépasser 100 % du document.

        `cumulative=True` suit la saisie de l'original : le pourcentage donné
        est l'avancement **cumulé** (total réalisé). La quantité facturée est
        alors la différence avec le cumul déjà facturé, comme
        `ProgressRealQuantity = quantité de référence ×
        (TotalQuantityProgressPercentage − PreviousTotalQuantityProgressPercentage) / 100`
        dans `ProgressStateHelper.CalculateQuantityProgressValues<T>`
        (0x06010EE7 / RVA 0x7B3C1C, IL_0157–IL_01AF).

        `line_percents` suit la vraie saisie d'EBP, qui est **par ligne** :
        {id de ligne du document d'origine: cumul visé en %}. Chaque ligne a
        son propre `TotalQuantityProgressPercentage` (champ 0x040058F1) et son
        `PreviousTotalQuantityProgressPercentage` (0x040058F2) ; la quantité
        facturée est la différence des deux appliquée à la quantité de
        référence. Le pourcentage du document n'est alors que la moyenne
        pondérée par les montants HT des lignes
        (`CalculateProgressPercentageFromAmount` 0x06010EEB / RVA 0x7B4F98).
        """
        parent = self.doc(parent_id)
        if not parent:
            return None, "Document d'origine introuvable."
        if int(parent.get("type")) not in (1, 3, 4, 5):
            return (None, "Une facture d'avancement se crée depuis un devis, "
                          "un devis d'étude, un avenant ou une commande.")
        if parent.get("transfer_sealed") and not parent.get("fully_progressed"):
            return (None, "Ce document est scellé après sa transformation : "
                          "aucune nouvelle facture d'avancement n'est possible.")
        if not parent.get("lines"):
            return None, "Le document d'origine ne contient aucune ligne."
        # Toute pièce issue d'un transfert laisse son document d'origine
        # validé et scellé ; la situation créée, elle, reste en brouillon.
        if not parent.get("validation_state"):
            ok, validation_message, _code = self.validate_document(parent_id)
            if not ok:
                return (None, "Le document d'origine doit être validé avant la "
                              "facture d'avancement : " + validation_message)
            parent = self.doc(parent_id) or parent
        summary = self.progress_summary(parent_id)
        available = summary["remaining_percent"]
        already = summary["percent"]
        state = self.progress_line_state(parent_id)
        line_targets = None
        if line_percents:
            # Saisie ligne à ligne : chaque valeur est le cumul visé de la
            # ligne (TotalQuantityProgressPercentage), jamais une tranche.
            cumulative = True
            line_targets = {}
            for line in parent.get("lines", []):
                line_id = line["id"]
                previous = min(100.0, max(0.0, parse_number(state.get(line_id, 0.0))))
                wanted = min(100.0, max(0.0, parse_number(
                    line_percents.get(line_id, previous))))
                if wanted < previous - 0.0001:
                    return (None, f"La ligne {line.get('caption', '')} ne peut pas "
                                  f"reculer sous les {number_fr(previous, 2)} % "
                                  "déjà facturés.")
                line_targets[line_id] = wanted
            target = self.progress_weighted_percent(parent, line_targets)
            if target <= already + 0.0001:
                return (None, "L'avancement cumulé doit dépasser les "
                              f"{number_fr(already, 2)} % déjà facturés.")
            pct = target - already
        else:
            requested = parse_number(percent)
            if requested <= 0:
                return None, "Indiquez un pourcentage supérieur à zéro."
            if available <= 0.0001:
                return None, "Ce document est déjà facturé à 100 % en situations."
            if cumulative:
                target = min(100.0, requested)
                if target <= already + 0.0001:
                    return (None, f"L'avancement cumulé doit dépasser les "
                                  f"{number_fr(already, 2)} % déjà facturés.")
                pct = target - already
            else:
                pct = min(requested, available)
                target = already + pct
            if pct <= 0:
                return None, "Indiquez un pourcentage supérieur à zéro."
        frac = pct / 100.0
        partner = self.partner(parent.get("partner_id"))
        if not partner:
            return None, "Sélectionnez un tiers sur le document d'origine."
        day = parse_date(date, today())
        doc_id = self.new_document(PROGRESS_TYPE, parent.get("partner_id"), date=day, save=False)
        doc = self.doc(doc_id)
        for key in ("payment_mode", "remittance_mode", "payment_term", "colleague", "price_list", "discount_rate",
                    "financial_discount_rate", "template", "notes", "reference",
                    "operation_category", "vat_payment_mode", "deal"):
            doc[key] = parent.get(key, doc.get(key))
        doc["origin_type"] = parent.get("type")
        doc["origin_id"] = parent["id"]
        doc["origin_number"] = parent.get("number", "")
        doc["origin_chain"] = (document_origin_chain(self, parent)
                               + [document_origin_entry(parent)])
        doc["shipping_ht"] = round_amount(parse_number(parent.get("shipping_ht")) * frac)
        doc["shipping_vat_rate"] = parent.get("shipping_vat_rate", 20)
        doc["ecotax_ht"] = round_amount(parse_number(parent.get("ecotax_ht")) * frac)
        doc["ecotax_from_lines"] = bool(parent.get("ecotax_from_lines"))
        due = parse_date(parent.get("due_date"))
        if not due:
            due = payment_term_due_date(day, payment_term_for_document(parent, partner),
                                        (partner or {}).get("payment_day"))
        doc["due_date"] = due.isoformat()
        doc["do_not_create_movement"] = True
        doc["analytical_section_id"] = parent.get("analytical_section_id", "")
        doc["progress_source_id"] = parent["id"]
        doc["progress_source_number"] = parent.get("number", "")
        doc["progress_percent"] = round(pct, 4)
        doc["progress_cumulative_percent"] = round(target, 4)
        doc["progress_entry_mode"] = "cumule" if cumulative else "tranche"
        doc["progress_index"] = len(summary["docs"]) + 1
        if label:
            doc["progress_tranche"] = label
        elif cumulative:
            doc["progress_tranche"] = (f"Avancement cumulé {number_fr(target, 2)} % "
                                       f"(+{number_fr(pct, 2)} %)")
        else:
            doc["progress_tranche"] = f"Tranche {doc['progress_index']} — {number_fr(pct, 2)} %"
        doc["lines"] = []
        new_targets = {}
        for line in parent.get("lines", []):
            line_id = line["id"]
            reference_qty = parse_number(line.get("qty"))
            previous = min(100.0, max(0.0, parse_number(state.get(line_id, 0.0))))
            if line_targets:
                line_target = line_targets[line_id]
            else:
                # Même en saisie globale, le cumul est tenu ligne à ligne :
                # la tranche s'ajoute au cumul de chaque ligne.
                line_target = min(100.0, previous + pct)
            delta = line_target - previous
            if reference_qty <= 0:
                # Une ligne sans quantité ne peut pas être facturée et ne
                # bloque pas l'achèvement du document.
                continue
            if delta <= 0.0001:
                new_targets[line_id] = previous
                continue
            qty = round(reference_qty * delta / 100.0, QTY_DECIMALS)
            if qty <= 0:
                new_targets[line_id] = previous
                continue
            copy = dict(line)
            copy["id"] = uid("L")
            copy["qty"] = qty
            copy["delivered_qty"] = qty
            copy["invoiced_qty"] = qty
            copy["amount_ht"] = 0.0
            copy["origin_line_id"] = line.get("id", "")
            # Champs de l'original sur la ligne de situation (0x040058F0..F5).
            copy["progress_line_ref_qty"] = reference_qty
            copy["progress_line_previous"] = round(previous, 4)
            copy["progress_line_cumulative"] = round(line_target, 4)
            copy["progress_line_percent"] = round(delta, 4)
            copy.setdefault("analytical_section_id", parent.get("analytical_section_id", ""))
            doc["lines"].append(copy)
            new_targets[line_id] = line_target
        if not doc["lines"]:
            self.documents.remove(doc)
            return None, "Le pourcentage demandé ne produit aucune ligne à facturer."
        if line_targets and new_targets:
            # Une ligne sans quantité ne change pas la moyenne pondérée.
            target = self.progress_weighted_percent(parent, new_targets)
            pct = max(0.0, target - already)
            doc["progress_percent"] = round(pct, 4)
            doc["progress_cumulative_percent"] = round(target, 4)
        doc["number"] = self.assign_number(doc, final=False)
        self.recalc(doc)
        if cumulative:
            detail = (f"Avancement cumulé {number_fr(target, 2)} % "
                      f"({number_fr(pct, 2)} % facturés) de "
                      f"{doc_type_label(parent.get('type'))} {parent.get('number','')}")
        else:
            detail = (f"{number_fr(pct, 2)} % de {doc_type_label(parent.get('type'))} "
                      f"{parent.get('number','')}")
        self.add_history(doc, "Situation", detail)
        parent.setdefault("progress_ids", []).append(doc_id)
        parent["progress_percent"] = round(target, 4)
        if new_targets:
            parent["progress_line_targets"] = {line_id: round(value, 4)
                                               for line_id, value in new_targets.items()}
        complete = (all(value >= 100 - 0.0001 for value in new_targets.values())
                    if line_targets else target >= 100 - 0.0001)
        if complete:
            parent["fully_progressed"] = True
            # Dernière situation : le document source est intégralement
            # facturé, donc scellé comme après toute transformation.
            self._mark_transferred(parent, doc)
        self.add_history(parent, "Facture d'avancement",
                         f"{doc.get('number','')} — {number_fr(pct, 2)} %"
                         + (f" (cumul {number_fr(target, 2)} %)" if cumulative else ""))
        self.log("Facture d'avancement",
                 f"{doc.get('number','')} — {number_fr(pct, 2)} %"
                 + (f" — cumul {number_fr(target, 2)} %" if cumulative else ""), doc_id)
        suffix = (f" — avancement cumulé {number_fr(target, 2)} %"
                  if cumulative else "")
        message = (f"Facture d'avancement {doc.get('number','')} créée en brouillon "
                   f"({number_fr(pct, 2)} %{suffix}).")
        if validate:
            ok, msg, _code = self.validate_document(doc_id)
            if ok:
                message = (f"Facture d'avancement {doc.get('number','')} validée "
                           f"({number_fr(pct, 2)} %{suffix} du document d'origine).")
            else:
                message = (f"Facture d'avancement {doc.get('number','')} créée en brouillon : {msg}")
        self.save()
        return doc_id, message

    # -- avoirs partiels ---------------------------------------------------
    def _credit_docs_for(self, invoice):
        out = []
        for cid in (invoice or {}).get("credited_ids", []):
            d = self.doc(cid)
            if d:
                out.append(d)
        return out

    def _credit_lines_for(self, invoice, line):
        line_id = line.get("id", "")
        return [cl for d in self._credit_docs_for(invoice)
                for cl in d.get("lines", [])
                if cl.get("origin_line_id") == line_id]

    def credit_available(self, invoice_id):
        """Quantités encore disponibles à créditer, ligne par ligne."""
        invoice = self.doc(invoice_id)
        if not invoice:
            return {}
        out = {}
        for line in invoice.get("lines", []):
            credited = sum(parse_number(c.get("qty")) for c in self._credit_lines_for(invoice, line))
            out[line["id"]] = max(0.0, parse_number(line.get("qty")) - credited)
        return out

    def create_credit_note(self, invoice_id, mode="total", quantities=None,
                           percent=None, reason="", date=None, validate=False):
        """Transforme une facture en avoir total ou partiel.

        `mode` vaut « total » (tout le reliquat de chaque ligne), « percent »
        (un pourcentage de chaque ligne) ou « lignes » (quantités fournies dans
        `quantities`, indexées par identifiant de ligne). Un avoir partiel
        conserve le lien ligne à ligne avec la facture d'origine.
        """
        invoice = self.doc(invoice_id)
        if not invoice:
            return None, "Facture introuvable."
        typ = int(invoice.get("type", 0))
        if typ not in (2, 7, 10):
            return None, "Seule une facture, une situation ou un acompte peut être transformé en avoir."
        if not invoice.get("validation_state"):
            return None, "Validez la facture avant de créer un avoir."
        target = 11 if typ == 10 else 9
        available = self.credit_available(invoice_id)
        if not any(qty > 0.00001 for qty in available.values()):
            return None, "Cette facture est déjà intégralement créditée."
        wanted = {}
        if mode == "percent":
            pct = parse_number(percent)
            if pct <= 0:
                return None, "Indiquez un pourcentage supérieur à zéro."
            for line_id, qty in available.items():
                wanted[line_id] = qty * min(100.0, pct) / 100.0
        elif mode == "lignes":
            for line_id, qty in (quantities or {}).items():
                wanted[line_id] = min(available.get(line_id, 0.0), max(0.0, parse_number(qty)))
        else:
            wanted = dict(available)
        partner = self.partner(invoice.get("partner_id"))
        if not partner:
            return None, "Le tiers de la facture est introuvable."
        day = parse_date(date, today())
        credit_id = self.new_document(target, invoice.get("partner_id"), date=day, save=False)
        credit = self.doc(credit_id)
        for key in ("payment_mode", "remittance_mode", "payment_term", "colleague", "price_list", "template",
                    "vat_payment_mode", "deal"):
            credit[key] = invoice.get(key, credit.get(key))
        credit["origin_type"] = typ
        credit["origin_id"] = invoice["id"]
        credit["origin_number"] = invoice.get("number", "")
        credit["origin_chain"] = (document_origin_chain(self, invoice)
                                  + [document_origin_entry(invoice)])
        credit["reference"] = invoice.get("number", "")
        credit["analytical_section_id"] = invoice.get("analytical_section_id", "")
        due = parse_date(invoice.get("due_date"))
        if not due:
            due = payment_term_due_date(day, payment_term_for_document(invoice, partner),
                                        (partner or {}).get("payment_day"))
        credit["due_date"] = due.isoformat()
        credit["discount_rate"] = parse_number(invoice.get("discount_rate", 0))
        credit["financial_discount_rate"] = 0
        credit["shipping_ht"] = 0
        credit["ecotax_ht"] = 0
        # L'avoir reprend le mode de la facture : une facture récente (calcul
        # par lignes) crédite l'éco-contribution, une facture historique garde
        # son montant d'en-tête.
        credit["ecotax_from_lines"] = bool(invoice.get("ecotax_from_lines"))
        credit["do_not_create_movement"] = False
        credit["credit_mode"] = mode
        credit["credit_reason"] = (reason or "").strip()
        if credit["credit_reason"]:
            credit["notes"] = credit["credit_reason"]
        credit["lines"] = []
        for line in invoice.get("lines", []):
            qty = min(available.get(line["id"], 0.0), max(0.0, parse_number(wanted.get(line["id"], 0))))
            if qty <= 0.00001:
                continue
            copy = dict(line)
            copy["id"] = uid("L")
            copy["qty"] = qty
            copy["delivered_qty"] = qty
            copy["invoiced_qty"] = qty
            copy["amount_ht"] = 0.0
            copy["origin_line_id"] = line["id"]
            copy.setdefault("analytical_section_id", invoice.get("analytical_section_id", ""))
            credit["lines"].append(copy)
        if not credit["lines"]:
            self.documents.remove(credit)
            return None, "Aucune quantité à créditer."
        credit["number"] = self.assign_number(credit, final=False)
        self.recalc(credit)
        self.add_history(credit, "Avoir", f"Sur {doc_type_label(typ)} {invoice.get('number','')}")
        invoice.setdefault("credited_ids", []).append(credit_id)
        invoice["credited_amount"] = round_amount(
            sum(parse_number(self.document_total(self.doc(cid)).get("net_to_pay"))
                for cid in invoice.get("credited_ids", []) if self.doc(cid)))
        remaining = self.credit_available(invoice_id)
        if not any(qty > 0.00001 for qty in remaining.values()):
            invoice["credited"] = True
        # La facture est scellée par son avoir. Si l'avoir n'est que partiel,
        # l'exception de l'avoir complémentaire reste ouverte pour le reliquat.
        self._mark_transferred(invoice, credit)
        self.add_history(invoice, "Avoir",
                         f"{credit.get('number','')} — {money(credit['totals']['net_to_pay'])}")
        self.log("Avoir", f"{credit.get('number','')} sur {invoice.get('number','')}", credit_id)
        message = (f"{doc_type_label(target)} {credit.get('number','')} créé en brouillon "
                   f"({money(credit['totals']['net_to_pay'])}).")
        if validate:
            ok, msg, _code = self.validate_document(credit_id)
            if ok:
                message = (f"{doc_type_label(target)} {credit.get('number','')} validé "
                           f"({money(credit['totals']['net_to_pay'])}).")
            else:
                message = f"{doc_type_label(target)} {credit.get('number','')} créé en brouillon : {msg}"
        self.save()
        return credit_id, message

    def duplicate_as_credit_total(self, doc_id):
        return self.create_credit_note(doc_id, mode="total", validate=False)

    # -- livraison ---------------------------------------------------------
    def deliver_order(self, doc_id, quantities=None, auto_validate=False):
        src = self.doc(doc_id)
        if not src or int(src.get("type")) not in (4, 21):
            return None, "Ce document n'est pas une commande."
        if src.get("transfer_sealed"):
            return None, ("Cette commande est scellée après sa transformation : "
                          "elle ne peut plus être livrée.")
        # La commande d'origine est validée puis scellée par la livraison ; le
        # bon de livraison créé reste un brouillon modifiable, à vérifier puis
        # valider pour mouvementer le stock.
        if not src.get("validation_state"):
            ok, validation_message, _validation_code = self.validate_document(doc_id)
            if not ok:
                return (None, "La commande d'origine doit être validée avant sa "
                              "livraison : " + validation_message)
            src = self.doc(doc_id) or src
        state = self.order_delivery_state(src)
        reception = "réceptionnée" if src.get("flow") == "purchase" else "livrée"
        if state["fully_delivered"]:
            if state["has_invoice"]:
                return None, (f"Cette commande a déjà été entièrement {reception} "
                              "et facturée : aucun nouveau bon de livraison n'est possible.")
            return None, (f"Cette commande a déjà été entièrement {reception} : "
                          "aucun nouveau bon de livraison n'est possible.")
        partner = self.partner(src.get("partner_id"))
        bl_type = 6 if src.get("flow") == "sale" else 22
        bl = {
            "id": uid("DOC"), "flow": src.get("flow"), "type": bl_type, "series": SERIES.get(bl_type, "BL"),
            "number": "", "date": today().isoformat(), "due_date": "",
            "partner_id": src.get("partner_id", ""), "partner_name": src.get("partner_name", ""),
            "state": 0, "validation_state": 0, "validated_at": "", "validated_by": "",
            "payment_mode": src.get("payment_mode", "Virement"), "colleague": src.get("colleague", ""),
            **self.commercial_payment_fields(src, partner),
            "payment_term_origin": "piece",
            "price_list": src.get("price_list", "Tarif général"),
            # Les conditions commerciales du devis/commande suivent la
            # livraison : remise de pied, escompte, port et éco-contribution.
            # Le port et l'éco-contribution sont proratisés quand la livraison
            # n'est que partielle, pour ne pas les facturer deux fois.
            "discount_rate": src.get("discount_rate", 0),
            "financial_discount_rate": src.get("financial_discount_rate", 0),
            "shipping_ht": src.get("shipping_ht", 0),
            "shipping_vat_rate": src.get("shipping_vat_rate", 20),
            "ecotax_ht": src.get("ecotax_ht", 0),
            "ecotax_vat_rate": src.get("ecotax_vat_rate", 20),
            "notes": src.get("notes", ""), "reference": src.get("reference", ""),
            "origin_type": src.get("type"), "origin_number": src.get("number", ""),
            "origin_id": src["id"],
            "origin_chain": document_origin_chain(self, src) + [document_origin_entry(src)],
            "analytical_section_id": src.get("analytical_section_id", ""),
            "lines": [], "deposit_ids": [], "deposit_amount": 0,
            "remaining_to_deliver": 0, "do_not_create_movement": False, "sealed": False,
            "operation_category": src.get("operation_category", ""),
            "vat_payment_mode": src.get("vat_payment_mode", "Débits"), "buyer_reference": "",
            "service_code": "", "routing_code": "", "target_pa": "", "rfe_status": 0,
            "payment_provider_id": "", "online_payment_status": 0, "signature_status": "",
            "ocr_status": "", "deal": src.get("deal", ""), "history": [],
            "created": dt.datetime.now().isoformat(timespec="seconds"),
        }
        for line in src.get("lines", []):
            remaining = max(0.0, parse_number(line.get("qty")) - parse_number(line.get("delivered_qty")))
            qty = remaining if quantities is None else parse_number(quantities.get(line["id"], 0))
            qty = min(remaining, max(0.0, qty))
            if qty <= 0:
                continue
            new_line = dict(line)
            new_line["id"] = uid("L")
            new_line["qty"] = qty
            new_line["delivered_qty"] = 0
            new_line["invoiced_qty"] = 0
            new_line["amount_ht"] = 0
            # Lien ligne à ligne : indispensable quand le même article figure
            # sur plusieurs lignes ou quand seules quelques lignes sont livrées.
            new_line["origin_line_id"] = line.get("id", "")
            bl["lines"].append(new_line)
        if not bl["lines"]:
            return None, "Aucune quantité à livrer."
        ordered_total = sum(parse_number(l.get("qty")) for l in src.get("lines", []))
        delivered_total = sum(parse_number(l.get("qty")) for l in bl["lines"])
        ratio = (delivered_total / ordered_total) if ordered_total > 0 else 1.0
        if ratio < 0.999999:
            bl["shipping_ht"] = round_amount(parse_number(bl.get("shipping_ht")) * ratio)
            bl["ecotax_ht"] = round_amount(parse_number(bl.get("ecotax_ht")) * ratio)
        self.recalc(bl)
        bl["number"] = self.assign_number(bl, final=False)
        self.documents.append(bl)
        self.add_history(bl, "Création", f"Livraison de {src.get('number','')}")
        delivered_by_origin = {}
        for bl_line in bl["lines"]:
            origin = bl_line.get("origin_line_id") or ""
            delivered_by_origin[origin] = (
                delivered_by_origin.get(origin, 0.0) + parse_number(bl_line.get("qty")))
        for line in src.get("lines", []):
            added = delivered_by_origin.get(line.get("id", ""), 0.0)
            if added:
                line["delivered_qty"] = min(
                    parse_number(line.get("qty")),
                    parse_number(line.get("delivered_qty")) + added)
        fully_delivered = all(
            parse_number(l.get("delivered_qty")) + 0.000001 >= parse_number(l.get("qty"))
            for l in src.get("lines", []))
        if fully_delivered:
            # Commande entièrement livrée : elle est scellée. Une livraison
            # partielle laisse au contraire la commande ouverte au reliquat.
            self._mark_transferred(src, bl)
        else:
            src["partially_delivered"] = True
        self.recalc(src)
        self.log("Livraison", f"{src.get('number','')} → {doc_type_label(bl_type)}", bl["id"])
        self.save()
        message = (f"{doc_type_label(bl_type)} {bl.get('number', '')} créé en brouillon "
                   f"avec {len(bl['lines'])} ligne(s). La commande "
                   f"{src.get('number', '')} a été validée et scellée. Vérifiez le bon "
                   "puis validez-le pour mouvementer le stock.")
        return bl["id"], message

    # -- parcours commercial et réapprovisionnement ------------------------
    def document_descendants(self, doc_id, _seen=None):
        """Toutes les pièces issues d'un document, directes ou en cascade.

        Le lien est lu par identifiant, puis par type + numéro pour les pièces
        importées d'EBP qui n'ont pas d'identifiant local d'origine.
        """
        seen = set() if _seen is None else _seen
        if not doc_id or doc_id in seen:
            return []
        seen.add(doc_id)
        index = self._children_index()
        out = []

        def walk(parent_id):
            for child in index.get(parent_id, []):
                child_id = child.get("id")
                if not child_id or child_id in seen:
                    continue
                seen.add(child_id)
                out.append(child)
                walk(child_id)

        walk(doc_id)
        return out

    def _linked_replenishment_orders(self, doc_id):
        return [d for d in self.documents
                if d.get("flow") == "purchase" and int(d.get("type", 0)) == 21
                and d.get("replenishment_for_id") == doc_id]

    def replenishment_needs(self, doc_id):
        """Besoins d'achat pour livrer une commande client.

        Le stock opposable est le stock réel : un réapprovisionnement sert à
        rendre la marchandise physiquement disponible. Les ouvrages sont
        développés en matières premières. Dès qu'une commande fournisseur a
        été générée pour cette commande client, elle n'est plus proposée une
        seconde fois.
        """
        doc = self.doc(doc_id)
        if not doc or doc.get("flow") != "sale" or int(doc.get("type", 0)) != 4:
            return []
        if self._linked_replenishment_orders(doc_id):
            return []
        totals = {}

        def add_item(item_id, quantity, depth=0):
            if not item_id or abs(quantity) < 1e-9 or depth > ASSEMBLY_STOCK_DEPTH:
                return
            item = self.item(item_id)
            if not item:
                return
            if item_is_assembly(item):
                for comp in normalise_components(item.get("components")):
                    add_item(comp.get("item_id"),
                             parse_number(comp.get("qty")) * quantity, depth + 1)
                return
            if int(item.get("type", 0)) != 0 or not item.get("manage_stock"):
                return
            if not item_allowed_in_flow(item, "purchase"):
                return
            totals[item["id"]] = totals.get(item["id"], 0.0) + quantity

        for line in doc.get("lines", []):
            add_item(line.get("item_id"), parse_number(line.get("qty")))
        needs = []
        suppliers = self.suppliers(True)
        fallback_supplier = suppliers[0]["id"] if suppliers else ""
        for item_id, quantity in totals.items():
            item = self.item(item_id)
            if not item or item.get("allow_negative"):
                continue
            stock = parse_number(item.get("real_stock"))
            need = round(quantity - stock, QTY_DECIMALS)
            if need <= 1e-9:
                continue
            supplier_id = item_main_supplier_id(item) or fallback_supplier
            supplier = self.partner(supplier_id)
            needs.append({
                "item": item, "item_id": item_id, "caption": item.get("caption", item_id),
                "need": need, "stock": stock, "supplier_id": supplier_id,
                "supplier_name": (supplier or {}).get("name", supplier_id),
                "purchase_price": parse_number(item.get("purchase_price")),
            })
        return sorted(needs, key=lambda n: (n.get("supplier_id", ""), n.get("caption", "")))

    def create_replenishment_for_order(self, doc_id):
        """Génère les commandes fournisseur des articles manquants.

        Chaque commande porte le lien vers la commande client
        (`replenishment_for_id`) pour que le parcours reste traçable, sans
        inventer une transformation de vente vers achat.
        """
        doc = self.doc(doc_id)
        if not doc or doc.get("flow") != "sale" or int(doc.get("type", 0)) != 4:
            return [], "Le réapprovisionnement se lance depuis une commande client."
        existing = self._linked_replenishment_orders(doc_id)
        if existing:
            return [d["id"] for d in existing], "Une commande fournisseur est déjà liée à cette commande client."
        needs = self.replenishment_needs(doc_id)
        if not needs:
            return [], "Le stock disponible couvre déjà toute la commande."
        by_supplier = {}
        for row in needs:
            by_supplier.setdefault(row["supplier_id"], []).append(row)
        created = []
        for supplier_id, rows in by_supplier.items():
            po_id = self.new_document(21, supplier_id, date=today(), save=False)
            po = self.doc(po_id)
            if not po:
                continue
            po["number"] = self.assign_number(po, final=False)
            source_number = doc.get("number") or "commande en préparation"
            po["reference"] = f"Réappro. {source_number}".strip()
            po["notes"] = (f"Réapprovisionnement de la commande client "
                           f"{source_number} du {fr_date(doc.get('date'))}.")
            po["replenishment_for_id"] = doc_id
            po["replenishment_for_number"] = doc.get("number", "")
            for row in rows:
                self.add_line_to_doc(po_id, row["item_id"], qty=row["need"],
                                     pu=row["purchase_price"], save=False)
            self.recalc(po)
            created.append(po_id)
        if not created:
            return [], "Aucun fournisseur n'est renseigné pour les articles manquants."
        doc["replenishment_order_ids"] = list(doc.get("replenishment_order_ids", [])) + created
        doc["replenishment_generated_at"] = dt.datetime.now().isoformat(timespec="seconds")
        self.add_history(doc, "Réapprovisionnement",
                         f"{len(created)} commande(s) fournisseur liée(s)")
        self.log("Réapprovisionnement",
                 f"{doc.get('number', '')} → {len(created)} commande(s) fournisseur", doc_id)
        self.save()
        return created, (f"{len(created)} commande(s) fournisseur générée(s) pour "
                         f"{len(needs)} article(s) manquant(s).")

    def verify_document(self, doc_id):
        """Contrôle complet d'une pièce avant sa validation.

        Le contrôle est volontairement séparé de `validate_document` : il
        montre à l'utilisateur les points verts, les avertissements et les
        blocages, sans modifier la pièce. Les contrôles de date, de stock et de
        mentions ne s'appliquent qu'aux brouillons ; une pièce déjà scellée est
        vérifiée pour information.
        """
        doc = self.doc(doc_id)
        if not doc:
            return {"ok": False, "checks": [], "blocking": [],
                    "warnings": [], "totals": {}}
        totals = self.recalc(doc)
        partner = self.partner(doc.get("partner_id"))
        is_draft = not doc.get("validation_state")
        checks = []

        def add(key, label, ok, detail="", blocking=True, fix=None):
            checks.append({"key": key, "label": label, "ok": bool(ok),
                           "detail": detail, "blocking": bool(blocking and not ok),
                           "fix": dict(fix or {})})

        add("partner", "Tiers identifié", bool(partner),
            (partner or {}).get("name", "Aucun tiers sélectionné"),
            fix={"target": "partner", "partner_id": doc.get("partner_id", "")})
        active = int((partner or {}).get("active_state", 0))
        add("active", "Tiers actif",
            doc.get("flow") != "sale" or active != 2,
            "Tiers bloqué : la vente est interdite." if active == 2 else
            ("Tiers en sommeil." if active == 1 else "Actif"),
            blocking=doc.get("flow") == "sale",
            fix={"target": "partner", "partner_id": doc.get("partner_id", "")})
        add("lines", "Lignes de la pièce", bool(doc.get("lines")),
            f"{len(doc.get('lines', []))} ligne(s)", fix={"target": "doc"})
        add("number", "Numérotation", True,
            (f"{doc.get('number')} (temporaire)" if str(doc.get("number", "")).startswith("TMP")
             else str(doc.get("number") or "Attribuée à l'enregistrement")),
            blocking=False)
        add("date", "Date de la pièce", bool(doc.get("date")),
            fr_date(doc.get("date")), fix={"target": "doc"})
        add("totals", "Totaux calculés", parse_number(totals.get("amount_ttc")) > 0,
            f"HT {money(totals.get('amount_ht'))} · TTC {money(totals.get('amount_ttc'))} · "
            f"net {money(totals.get('net_to_pay'))}", fix={"target": "doc"})
        if is_draft:
            legal = legal_blocking_issues(self, doc)
            add("legal", "Mentions obligatoires", not legal,
                (" ; ".join(c.get("label", "") for c in legal[:4])
                 if legal else "Toutes les mentions sont présentes."),
                fix={"target": "legal"})
        else:
            add("sealed", "Document validé et scellé", True,
                f"Validé par {doc.get('validated_by') or '—'} le {fr_date(doc.get('validated_at'))}")
        if is_draft and doc.get("flow") == "sale" and int(doc.get("type", 0)) in (2, 7, 9, 10, 11):
            limit = post_date_limit(self.settings)
            add("postdate", "Date autorisée",
                parse_date(doc.get("date"), today()) <= limit,
                f"Au plus le {fr_date(limit)}.",
                fix={"target": "settings", "section": "sales"})
        if is_draft:
            stock_errors = self.stock_check_errors(doc)
            add("stock", "Stock disponible", not stock_errors,
                ("\n".join(stock_errors[:3]) if stock_errors else "Stock suffisant."),
                fix={"target": "replenish"})
        dep = parse_number(totals.get("deposit"))
        add("deposit", "Acomptes cohérents",
            dep <= parse_number(totals.get("amount_ttc")) + 0.01,
            f"{money(dep)} déduit(s)" if dep else "Aucun acompte déduit.",
            fix={"target": "doc", "tab": "payment"})
        if int(doc.get("type", 0)) in (9, 11, 24, 26) and is_draft:
            add("origin_invoice", "Facture d'origine référencée",
                bool(doc.get("origin_number") or doc.get("reference")),
                doc.get("origin_number") or doc.get("reference") or
                "Un avoir doit rappeler la facture annulée.", fix={"target": "doc"})
        if is_payable_invoice(doc) and doc.get("flow") == "sale":
            add("due", "Échéance de règlement", bool(doc.get("due_date")),
                fr_date(doc.get("due_date")), fix={"target": "doc", "tab": "payment"})
            if doc.get("validation_state"):
                commitment = next((c for c in self.commitments
                                   if c.get("doc_id") == doc.get("id")), None)
                add("commitment", "Échéance financière", bool(commitment),
                    (f"{money(commitment.get('remaining'))} restant dû"
                     if commitment else "Aucune échéance ouverte."),
                    fix={"target": "commitments"})
        if int(doc.get("type", 0)) == 1:
            validity = parse_date(quote_validity_date(doc))
            add("validity", "Validité commerciale",
                not validity or validity >= today(),
                f"Valable jusqu'au {fr_date(validity)}." if validity else "—",
                blocking=False, fix={"target": "doc", "tab": "payment"})
        blocking = [c for c in checks if c["blocking"]]
        warnings = [c for c in checks if not c["ok"] and not c["blocking"]]
        return {"ok": not blocking, "checks": checks, "blocking": blocking,
                "warnings": warnings, "totals": totals}

    def workflow_steps(self, doc):
        """Parcours commercial de la pièce, du devis au règlement."""
        if not doc:
            return []
        flow = doc.get("flow", "sale")
        typ = int(doc.get("type", 0))
        desc = self.document_descendants(doc.get("id"))
        sealed = bool(doc.get("validation_state"))
        transferred = bool(doc.get("transfer_sealed") and not sealed)
        partner = self.partner(doc.get("partner_id"))
        lines = doc.get("lines", [])
        totals = self.recalc(doc)

        def mk(key, label, status, detail="", action="", target=None):
            return {"key": key, "label": label, "status": status,
                    "detail": detail, "action": action, "target": target}

        def has(types, validated=None):
            return next((d for d in desc if int(d.get("type", 0)) in types
                         and (validated is None or bool(d.get("validation_state")) == validated)),
                        None)

        def invoice_closed(invoice):
            if not invoice:
                return False
            commitment = next((c for c in self.commitments
                               if c.get("doc_id") == invoice.get("id")), None)
            if int(invoice.get("type", 0)) in (9, 11, 24, 26):
                # Un avoir porte une échéance négative : il est soldé quand
                # son restant revient à zéro après pointage.
                return bool(commitment and
                            abs(parse_number(commitment.get("remaining"))) <= 0.005)
            if invoice.get("credited"):
                return True
            if commitment and parse_number(commitment.get("remaining")) <= 0.005:
                return True
            return False

        verification = self.verify_document(doc.get("id"))
        verification_ok = verification.get("ok", False)

        def percent_text(value):
            return number_fr(parse_number(value), 2).rstrip("0").rstrip(",")

        def sale_conditions(with_validity=False):
            """Résumé des choix faits à la saisie : règlement, remises, frais,
            frais accessoires et acomptes. Il rend le parcours lisible d'un
            coup d'œil, sans ouvrir chaque onglet."""
            bits = []
            term = payment_term_for_document(doc, partner)
            if term:
                bits.append("règlement "
                            + term.replace("jours", "j").replace("à réception", "à récept."))
            if with_validity:
                bits.append(f"validité {quote_validity_days(doc)} j")
            mode = str(doc.get("payment_mode") or "").strip()
            if mode and mode != "Virement":
                bits.append({"Prélèvement SEPA": "SEPA",
                             "Carte bancaire": "CB"}.get(mode, mode))
            discount = parse_number(doc.get("discount_rate"))
            financial = parse_number(doc.get("financial_discount_rate"))
            shipping = parse_number(doc.get("shipping_ht"))
            ecotax = parse_number(doc.get("ecotax_ht"))
            if discount:
                bits.append(f"remise {percent_text(discount)} %")
            if financial:
                bits.append(f"escompte {percent_text(financial)} %")
            if shipping:
                bits.append(f"port {money(shipping)}")
            if ecotax:
                bits.append(f"éco {money(ecotax)}")
            deposit_total = 0.0
            for dep_id in doc.get("deposit_ids", []):
                dep = self.doc(dep_id)
                if dep:
                    deposit_total += parse_number(self.document_total(dep).get("net_to_pay"))
            if deposit_total:
                bits.append(f"acompte {money(deposit_total)}")
            return " · ".join(bits)

        if flow == "purchase":
            if typ in (23, 25):
                commitment = next((c for c in self.commitments
                                   if c.get("doc_id") == doc.get("id")), None)
                paid = bool(commitment and
                            parse_number(commitment.get("remaining")) <= 0.005)
                return [
                    mk("saisie", "Saisie de la facture fournisseur",
                       "done" if partner and lines else "current",
                       f"{len(lines)} ligne(s) · {money(totals.get('amount_ttc'))} TTC"),
                    mk("verification", "Vérification de la facture fournisseur",
                       "done" if verification_ok or sealed else "warn",
                       "Contrôle complet réussi." if verification_ok else
                       "Vérifiez le fournisseur, les lignes, la TVA et l'échéance.",
                       "verify" if not sealed else ""),
                    mk("validation", "Validation de la facture fournisseur",
                       "done" if sealed or transferred else ("current" if verification_ok else "warn"),
                       ("Facture d'achat validée." if sealed else
                        ("Facture d'achat scellée après transformation." if transferred else
                         "La validation attribue le numéro définitif.")),
                       "" if sealed or transferred else "validate"),
                    mk("reglement", "Règlement fournisseur",
                       "done" if paid else ("current" if sealed else "wait"),
                       "Décaissement enregistré." if paid else
                       (f"{money(commitment.get('remaining'))} restant à payer"
                        if commitment else "Réglez la facture fournisseur."),
                       "pay" if sealed and not paid else ""),
                ]
            if typ == 24:
                commitment = next((c for c in self.commitments
                                   if c.get("doc_id") == doc.get("id")), None)
                pointed = bool(commitment and
                               abs(parse_number(commitment.get("remaining"))) <= 0.005)
                return [
                    mk("saisie", "Saisie de l'avoir fournisseur",
                       "done" if partner and lines else "current",
                       f"{len(lines)} ligne(s) · origine {doc.get('origin_number') or '—'}"),
                    mk("verification", "Vérification de l'avoir fournisseur",
                       "done" if verification_ok or sealed else "warn",
                       "Contrôle complet réussi." if verification_ok else
                       "Vérifiez la référence d'origine et les quantités.",
                       "verify" if not sealed else ""),
                    mk("validation", "Validation de l'avoir fournisseur",
                       "done" if sealed or transferred else "current",
                       ("Avoir fournisseur validé." if sealed else
                        ("Avoir fournisseur scellé après transformation." if transferred
                         else "Validez l'avoir.")),
                       "" if sealed or transferred else "validate"),
                    mk("affectation", "Pointage ou remboursement",
                       "done" if pointed else ("current" if sealed else "wait"),
                       "Avoir soldé." if pointed else "Pointez l'avoir avec la facture fournisseur.",
                       "pay" if sealed and not pointed else ""),
                ]
            steps = [
                mk("saisie", "Saisie de la pièce",
                   "done" if partner and lines else "current",
                   f"{doc_type_label(typ)} · {len(lines)} ligne(s)", "verify"),
                mk("validation", "Validation",
                   "done" if sealed or transferred else "current",
                   ("Pièce validée." if sealed else
                    ("Pièce scellée après transformation." if transferred
                     else "Contrôlez puis validez la pièce.")),
                   "" if sealed or transferred else "validate"),
            ]
            if typ in (20, 21):
                receipt = has((22,))
                steps.append(mk("reception", "Réception",
                                "done" if receipt else ("current" if sealed else "wait"),
                                (f"Bon de réception {receipt.get('number')}" if receipt
                                 else "Réception totale ou partielle."),
                                "deliver" if sealed and not receipt else ""))
            invoice = has((23, 24, 25))
            steps.append(mk("facture", "Facture d'achat",
                            "done" if invoice else ("current" if sealed else "wait"),
                            (f"Facture {invoice.get('number')}" if invoice
                             else "Transformez la réception en facture d'achat."),
                            "transform" if sealed and not invoice else "", 23))
            commitment = next((c for c in self.commitments
                               if c.get("doc_id") == (invoice or doc).get("id")), None)
            paid = bool(commitment and parse_number(commitment.get("remaining")) <= 0.005)
            steps.append(mk("reglement", "Règlement fournisseur",
                            "done" if paid else ("current" if invoice and invoice.get("validation_state") else "wait"),
                            "Décaissement enregistré." if paid else "Réglez la facture fournisseur.",
                            "pay" if paid is False and invoice and invoice.get("validation_state") else ""))
            return steps

        if typ in (1, 3, 5):
            order = has((4,))
            bl = has((6,))
            invoice = has((2, 7))
            steps = [
                mk("saisie", "Saisie du devis",
                   "done" if partner and lines else "current",
                   f"{len(lines)} ligne{'s' if len(lines) > 1 else ''} · "
                   f"{sale_conditions(with_validity=True)}"),
                mk("validation", "Validation du devis",
                   "done" if sealed or transferred else
                   "warn" if verification.get("blocking") else "current",
                   ("Devis validé." if sealed else
                    ("Devis scellé après transformation — validation encore possible."
                     if transferred else
                     ("À compléter : " + verification["blocking"][0]["label"]
                      if verification.get("blocking") else "Vérifiez le devis puis validez-le."))),
                   "" if sealed or transferred else "verify"),
                mk("commande", "Transformation en commande",
                   "done" if order else ("skip" if invoice and not order else
                                         ("current" if sealed else "wait")),
                   (f"Commande {order.get('number')}" if order else
                    ("Le devis a été facturé directement." if invoice and not order
                     else "Le devis validé devient une commande.")),
                   "transform" if sealed and not order and not invoice else "", 4),
                mk("livraison", "Bon de livraison",
                   "done" if bl else ("skip" if invoice and not bl else
                                      ("current" if order and order.get("validation_state") else "wait")),
                   (f"Bon de livraison {bl.get('number')}" if bl else
                    ("Facturation directe sans bon de livraison." if invoice and not bl
                     else "Livrez la commande, totalement ou partiellement.")),
                   "deliver" if order and order.get("validation_state") and not bl else ""),
                mk("facture", "Facture",
                   "done" if invoice else ("current" if bl and bl.get("validation_state") else "wait"),
                   (f"Facture {invoice.get('number')}" if invoice else
                    "Transformez le bon de livraison en facture."),
                   "transform" if bl and bl.get("validation_state") and not invoice else "", 2),
                mk("reglement", "Règlement ou avoir",
                   "done" if invoice_closed(invoice) else
                   ("current" if invoice and invoice.get("validation_state") else "wait"),
                   ("Facture soldée ou créditée." if invoice_closed(invoice) else
                    "Réglez la facture ou créez un avoir total/partiel."),
                   "pay" if invoice and invoice.get("validation_state") and not invoice_closed(invoice) else ""),
            ]
            return steps

        if typ == 4:
            bl = has((6,))
            invoice = has((2, 7))
            delivery_state = self.order_delivery_state(doc)
            remaining_to_deliver = delivery_state.get("remaining_total", 0.0)
            needs = self.replenishment_needs(doc.get("id"))
            linked = self._linked_replenishment_orders(doc.get("id"))
            if linked:
                receipts = []
                for po in linked:
                    receipts.extend(d for d in self.document_descendants(po["id"])
                                    if int(d.get("type", 0)) == 22)
                received = [r for r in receipts if r.get("validation_state")]
                if received and len(received) >= len(linked):
                    replenish_status = "done"
                    replenish_detail = f"{len(linked)} commande(s) fournisseur réceptionnée(s)."
                else:
                    replenish_status = "warn"
                    replenish_detail = (f"Commande fournisseur "
                                        f"{linked[0].get('number') or 'brouillon'} à réceptionner.")
            elif needs:
                replenish_status = "warn"
                replenish_detail = (f"{len(needs)} article(s) à commander : "
                                    + ", ".join(n["caption"] for n in needs[:3]))
            else:
                replenish_status = "skip"
                replenish_detail = "Stock disponible, aucun achat nécessaire."
            steps = [
                mk("saisie", "Saisie de la commande",
                   "done" if partner and lines else "current",
                   f"{len(lines)} ligne{'s' if len(lines) > 1 else ''} · {sale_conditions()}"),
                mk("validation", "Validation de la commande",
                   "done" if sealed or transferred else
                   "warn" if verification.get("blocking") else "current",
                   ("Commande validée." if sealed else
                    ("Commande scellée après transformation — validation encore possible."
                     if transferred else
                     ("À compléter : " + verification["blocking"][0]["label"]
                      if verification.get("blocking") else "Vérifiez la commande puis validez-la."))),
                   "" if sealed or transferred else "verify"),
                mk("reappro", "Réapprovisionnement",
                   replenish_status, replenish_detail,
                   "replenish" if needs else
                   ("open" if linked and not (linked and replenish_status == "done") else ""),
                   linked[0].get("id") if linked and replenish_status != "done" else None),
                mk("livraison", "Bon de livraison",
                   "done" if (bl or delivery_state.get("fully_delivered")) else
                   ("skip" if invoice and not bl else
                    ("current" if sealed else "wait")),
                   (f"Bon de livraison {bl.get('number')}" if bl else
                    ("Facturée directement." if invoice and not bl else
                     ("Commande entièrement livrée." if delivery_state.get("fully_delivered")
                      else (f"Reliquat à livrer : {qty_text(remaining_to_deliver)}."
                            if remaining_to_deliver > 0 else
                            "Livrez la commande, totalement ou partiellement.")))),
                   "deliver" if (sealed and not delivery_state.get("fully_delivered")
                                 and not invoice and not doc.get("transfer_sealed")) else ""),
                mk("facture", "Facture",
                   "done" if invoice else ("current" if bl and bl.get("validation_state") else "wait"),
                   (f"Facture {invoice.get('number')}" if invoice else
                    "Transformez le bon de livraison en facture."),
                   "transform" if bl and bl.get("validation_state") and not invoice else "", 2),
                mk("reglement", "Règlement ou avoir",
                   "done" if invoice_closed(invoice) else
                   ("current" if invoice and invoice.get("validation_state") else "wait"),
                   ("Facture soldée ou créditée." if invoice_closed(invoice) else
                    "Réglez la facture ou créez un avoir total/partiel."),
                   "pay" if invoice and invoice.get("validation_state") and not invoice_closed(invoice) else ""),
            ]
            return steps

        if typ == 6:
            invoice = has((2, 7))
            inv_verify = self.verify_document(invoice.get("id")) if invoice else None
            steps = [
                mk("saisie", "Saisie du bon de livraison",
                   "done" if partner and lines else "current",
                   f"{len(lines)} ligne(s) · {money(totals.get('amount_ttc'))} TTC"),
                mk("validation", "Validation du bon de livraison",
                   "done" if sealed or transferred else
                   "warn" if verification.get("blocking") else "current",
                   ("Stock mouvementé et bon de livraison scellé." if sealed else
                    ("Bon de livraison scellé après son transfert en facture."
                     if transferred else
                     ("À compléter : " + verification["blocking"][0]["label"]
                      if verification.get("blocking") else "Contrôlez le stock puis validez."))),
                   "" if sealed or transferred else "verify"),
                mk("facture", "Transfert en facture",
                   "done" if invoice else ("current" if sealed else "wait"),
                   (f"Facture {invoice.get('number')}" if invoice else
                    "Transformez le bon de livraison en facture."),
                   "transform" if sealed and not invoice else "", 2),
                mk("verification_facture", "Vérification de la facture",
                   "done" if (invoice and (invoice.get("validation_state") or
                                           (inv_verify or {}).get("ok"))) else
                   ("current" if invoice else "wait"),
                   (f"{(inv_verify or {}).get('blocking', [{}])[0].get('label', '')}"
                    if invoice and (inv_verify or {}).get("blocking")
                    else ("Facture vérifiée." if invoice and (inv_verify or {}).get("ok")
                          else "La facture doit être contrôlée.")),
                   "verify_invoice" if invoice else ""),
                mk("validation_facture", "Validation de la facture",
                   "done" if invoice and invoice.get("validation_state") else
                   ("current" if invoice and (inv_verify or {}).get("ok") else "wait"),
                   ("Facture validée et numérotée." if invoice and invoice.get("validation_state")
                    else "Validez la facture après vérification."),
                   "validate_invoice" if invoice and not invoice.get("validation_state")
                   and (inv_verify or {}).get("ok") else ""),
                mk("reglement", "Règlement ou avoir",
                   "done" if invoice_closed(invoice) else
                   ("current" if invoice and invoice.get("validation_state") else "wait"),
                   ("Facture soldée ou créditée." if invoice_closed(invoice) else
                    "Réglez la facture ou créez un avoir total/partiel."),
                   "pay" if invoice and invoice.get("validation_state") and not invoice_closed(invoice) else ""),
            ]
            return steps

        if typ in (2, 7):
            commitment = next((c for c in self.commitments
                               if c.get("doc_id") == doc.get("id")), None)
            closed = invoice_closed(doc)
            steps = [
                mk("saisie", "Saisie et contrôle",
                   "done" if partner and lines else "current",
                   f"{len(lines)} ligne(s) · {money(totals.get('amount_ttc'))} TTC"),
                mk("verification", "Vérification de la facture",
                   "done" if verification_ok or sealed else "warn",
                   ("Contrôle complet réussi." if verification_ok else
                    "À corriger : " + ", ".join(c["label"] for c in verification.get("blocking", [])[:3])),
                   "verify" if not sealed else ""),
                mk("validation", "Validation de la facture",
                   "done" if sealed else ("current" if verification_ok else "warn"),
                   ("Facture validée, numéro définitif et scellé." if sealed else
                    "La validation attribue le numéro définitif."),
                   "" if sealed else "validate"),
                mk("reglement", "Règlement ou avoir",
                   "done" if closed else ("current" if sealed else "wait"),
                   ("Facture soldée ou créditée." if closed else
                    (f"{money(commitment.get('remaining'))} restant dû" if commitment else
                     "Réglez la facture ou créez un avoir total/partiel.")),
                   "pay" if sealed and not closed else ""),
            ]
            return steps

        if typ in (9, 11, 24, 26):
            closed = invoice_closed(doc)
            return [
                mk("saisie", "Saisie de l'avoir",
                   "done" if partner and lines else "current",
                   f"{len(lines)} ligne(s) · origine {doc.get('origin_number') or '—'}"),
                mk("verification", "Vérification de l'avoir",
                   "done" if verification_ok or sealed else "warn",
                   "Contrôle complet réussi." if verification_ok else
                   "Vérifiez la référence d'origine et les quantités.",
                   "verify" if not sealed else ""),
                mk("validation", "Validation de l'avoir",
                   "done" if sealed else "current",
                   "Avoir validé et scellé." if sealed else "Validez l'avoir.",
                   "" if sealed else "validate"),
                mk("affectation", "Pointage ou remboursement",
                   "done" if closed else ("current" if sealed else "wait"),
                   "Avoir soldé." if closed else "Pointez l'avoir avec la facture.",
                   "pay" if sealed and not closed else ""),
            ]

        if typ in (10, 25):
            source = self.doc(doc.get("deposit_source_id")) if doc.get("deposit_source_id") else None
            attached = bool(source and doc["id"] in source.get("deposit_ids", []))
            return [
                mk("saisie", "Saisie de l'acompte",
                   "done" if partner and lines else "current",
                   f"{number_fr(doc.get('deposit_percent'), 2)} % du "
                   f"{doc.get('deposit_base', 'TTC')} de {doc.get('deposit_source_number') or '—'}"),
                mk("verification", "Vérification de l'acompte",
                   "done" if verification_ok or sealed else "warn",
                   "Contrôle complet réussi." if verification_ok else "Vérifiez le montant.",
                   "verify" if not sealed else ""),
                mk("validation", "Validation de l'acompte",
                   "done" if sealed else "current",
                   "Acompte validé." if sealed else "Validez la facture d'acompte.",
                   "" if sealed else "validate"),
                mk("affectation", "Affectation à la facture",
                   "done" if attached else ("current" if sealed else "wait"),
                   ("Affecté à " + source.get("number", "")) if attached else
                   "Affectez l'acompte à la facture finale.",
                   "open" if source else "", source.get("id") if source else None),
            ]

        return [
            mk("saisie", "Saisie", "done" if partner and lines else "current",
               f"{doc_type_label(typ)} · {len(lines)} ligne(s)"),
            mk("validation", "Validation", "done" if sealed else "current",
               "Pièce validée." if sealed else "Vérifiez puis validez.",
               "" if sealed else "verify"),
        ]

    # -- reglements --------------------------------------------------------
    def open_commitments(self, kind=None, late_only=False):
        out = []
        for c in self.commitments:
            if parse_number(c.get("remaining")) == 0:
                continue
            if kind and c.get("kind") != kind:
                continue
            if late_only and parse_date(c.get("due_date"), today()) >= today():
                continue
            out.append(c)
        return sorted(out, key=lambda c: c.get("due_date", ""))

    def all_commitments(self, kind=None):
        out = [c for c in self.commitments if not kind or c.get("kind") == kind]
        return sorted(out, key=lambda c: c.get("due_date", ""), reverse=True)

    def record_payment(self, commitment_ids, amount, mode="Virement", date=None, bank="",
                       reference="", remittance_mode="", due_date=None, save=True):
        """Enregistre un encaissement client ou un décaissement fournisseur.

        Le mode de remise (LCR, chèques, SEPA…) et l'échéance de l'effet sont
        conservés sur le règlement. L'échéance choisie met aussi à jour
        l'échéance ouverte de la facture, par exemple quand une LCR est tirée
        à 30 jours : le restant dû reste suivi à la bonne date.
        """
        amount = round2(amount)
        if amount <= 0:
            return False, "Le montant doit être supérieur à zéro."
        ids = list(commitment_ids)
        selected = [c for c in self.commitments if c["id"] in ids]
        open_total = round2(sum(parse_number(c.get("remaining")) for c in selected))
        if amount > open_total + 0.005:
            return False, f"Le montant dépasse le restant dû ({money(open_total)})."
        remaining_amount = amount
        allocations = []
        for c in sorted(selected, key=lambda c: c.get("due_date", "")):
            due = parse_number(c.get("remaining"))
            if due <= 0:
                continue
            take = min(due, remaining_amount)
            if take <= 0:
                break
            allocations.append({"commitment_id": c["id"], "amount": round2(take)})
            remaining_amount = round2(remaining_amount - take)
        if not allocations:
            return False, "Aucune échéance ouverte sélectionnée."
        operation_date = parse_date(date, today()) or today()
        settlement_due = parse_date(due_date, operation_date) or operation_date
        kinds = {c.get("kind") or "customer" for c in selected}
        kind = ("customer" if kinds == {"customer"}
                else ("supplier" if kinds == {"supplier"} else "mixte"))
        settlement = {
            "id": uid("REG"), "date": iso(operation_date), "amount": round2(amount),
            "mode": mode, "remittance_mode": remittance_mode or "Aucun",
            "due_date": iso(settlement_due),
            "bank": bank or self.company.get("bank", ""), "reference": reference,
            "allocations": allocations, "kind": kind,
        }
        if selected:
            settlement["partner_id"] = selected[0].get("partner_id", "")
            settlement["partner_name"] = selected[0].get("partner_name", "")
        self.data["settlements"].insert(0, settlement)
        for alloc in allocations:
            c = next((x for x in self.commitments if x["id"] == alloc["commitment_id"]), None)
            if c:
                c["paid"] = round2(parse_number(c.get("paid")) + alloc["amount"])
                c["remaining"] = round2(parse_number(c.get("amount")) - parse_number(c.get("paid")))
                c["mode"] = mode
                if remittance_mode:
                    c["remittance_mode"] = remittance_mode
                    _doc = self.doc(c.get("doc_id"))
                    if _doc:
                        _doc["remittance_mode"] = remittance_mode
                if due_date:
                    c["due_date"] = iso(settlement_due)
        details = [money(amount), mode]
        if remittance_mode and remittance_mode != "Aucun":
            details.append(remittance_mode)
        if due_date:
            details.append("échéance " + fr_date(settlement_due))
        self.log("Décaissement" if kind == "supplier" else "Règlement",
                 " · ".join(details), settlement["id"])
        if save:
            self.save()
        label = "Décaissement" if kind == "supplier" else "Règlement"
        extras = []
        if mode:
            extras.append(mode)
        if remittance_mode and remittance_mode != "Aucun":
            extras.append(remittance_mode)
        if due_date:
            extras.append("échéance " + fr_date(settlement_due))
        suffix = (" (" + ", ".join(extras) + ")") if extras else ""
        return True, f"{label} de {money(amount)} enregistré{suffix}."

    def point_commitments(self, invoice_commitment_id, credit_commitment_id, amount=None):
        """Lettre un avoir sur une facture, en totalité ou partiellement.

        `amount` permet un pointage partiel : l'avoir n'est imputé que pour la
        partie demandée et la facture reste ouverte pour le solde. Sans montant,
        on impute le maximum possible, comme le faisait le bouton « Pointer ».
        Le reliquat de l'avoir reste disponible pour une autre facture du même
        tiers.
        """
        inv = next((c for c in self.commitments if c["id"] == invoice_commitment_id), None)
        credit = next((c for c in self.commitments if c["id"] == credit_commitment_id), None)
        if not inv or not credit:
            return False, "Sélectionnez une échéance de facture et un avoir."
        if str(inv.get("partner_id") or "") != str(credit.get("partner_id") or ""):
            return False, "La facture et l'avoir doivent appartenir au même tiers."
        invoice_open = max(0.0, parse_number(inv.get("remaining")))
        credit_open = abs(min(0.0, parse_number(credit.get("remaining"))))
        if invoice_open <= 0 or credit_open <= 0:
            return False, "Le pointage nécessite une facture due et un avoir ouvert."
        maximum = round2(min(invoice_open, credit_open))
        value = maximum if amount is None else round2(parse_number(amount))
        if value <= 0:
            return False, "Le montant à pointer doit être supérieur à zéro."
        if value > maximum + 0.005:
            return False, (f"Le montant à pointer dépasse le maximum possible "
                           f"({money(maximum)}).")
        partial = value < maximum - 0.005
        inv["paid"] = round2(parse_number(inv.get("paid")) + value)
        inv["remaining"] = round2(parse_number(inv.get("remaining")) - value)
        credit["paid"] = round2(parse_number(credit.get("paid")) - value)
        credit["remaining"] = round2(parse_number(credit.get("remaining")) + value)
        credit["credit_applied"] = round2(parse_number(credit.get("credit_applied")) + value)
        if inv.get("doc_id"):
            credit["applied_to_invoice"] = inv.get("doc_id")
            credit["applied_to_invoice_number"] = inv.get("doc_number", "")
        credit.setdefault("pointages", []).append({
            "date": iso(today()), "amount": value,
            "invoice_id": inv.get("doc_id", ""),
            "invoice_number": inv.get("doc_number", ""),
        })
        label = "Pointage partiel" if partial else "Pointage"
        settlement = {
            "id": uid("REG"), "date": iso(today()), "amount": 0.0, "mode": label,
            "bank": "", "reference": f"{label} {inv.get('doc_number','')} / {credit.get('doc_number','')}",
            "allocations": [{"commitment_id": inv["id"], "amount": value},
                            {"commitment_id": credit["id"], "amount": -value}],
            "kind": "customer",
            "partner_id": inv.get("partner_id", ""),
            "partner_name": inv.get("partner_name", ""),
        }
        self.data["settlements"].insert(0, settlement)
        self.log(label, settlement["reference"], settlement["id"])
        self.save()
        return True, (f"{label} de {money(value)} effectué — reste à payer "
                      f"{money(inv.get('remaining'))} sur {inv.get('doc_number', '')}, "
                      f"avoir restant {money(abs(parse_number(credit.get('remaining'))))}.")

    def facturx_issues(self, doc):
        """Contrôles de structure Factur-X avant export ou transmission PDP.

        Le XML seul ne suffit pas : la PDP et l'annuaire exigent une pièce
        validée, un vendeur et un acheteur identifiables, des unités UNECE et
        une ventilation de TVA cohérente. Ces contrôles sont volontairement
        lisibles et n'inventent aucune donnée manquante.
        """
        issues = []
        if not doc:
            return ["Document introuvable."]
        typ = int(doc.get("type", 0))
        if typ not in (2, 9):
            issues.append("Factur-X ne s'applique qu'aux factures (type 2) et aux avoirs (type 9).")
        number = str(doc.get("number") or "")
        if not number or number.startswith("TMP"):
            issues.append("Le numéro définitif est attribué à la validation : validez la pièce avant l'export.")
        if not doc.get("validation_state"):
            issues.append("La pièce doit être validée et scellée avant sa transmission.")
        company = self.company
        education = education_enabled(self)
        siret = "".join(ch for ch in str(company.get("siret", "")) if ch.isdigit())
        if not education and (not siret or siret_problem(siret, company)):
            issues.append("Le SIRET de la société est absent ou invalide.")
        if not _text(company.get("name")):
            issues.append("La raison sociale du vendeur est absente.")
        if not _text(company.get("address1")) or not _text(company.get("zip")) or not _text(company.get("city")):
            issues.append("L'adresse complète du vendeur est obligatoire.")
        if not (company.get("vat_exempt") or formation_vat(doc) or doc.get("vat_regime") == "Franchise en base 293 B") and not _text(company.get("vat_number")):
            issues.append("Le numéro de TVA du vendeur est absent (ou cochez « franchise de TVA »).")
        partner = self.partner(doc.get("partner_id")) or {}
        if not _text(partner.get("name")):
            issues.append("Le client de la pièce est introuvable.")
        if not _text(partner.get("address1")) or not _text(partner.get("zip")) or not _text(partner.get("city")):
            issues.append("L'adresse complète du client est obligatoire.")
        if not doc.get("lines"):
            issues.append("La pièce ne contient aucune ligne.")
        for line in doc.get("lines", []):
            unit = _text(line.get("unit"))
            if unit not in {code for code, _label in UNITS}:
                issues.append("Une ligne utilise une unité sans code UNECE.")
                break
        partner_siret = "".join(ch for ch in str(partner.get("siret", "")) if ch.isdigit())
        # FacturXHelper.CheckInvoice 0x0600a3a0 ne contrôle pas le SIRET du
        # client : il lit CompanySiret (vendeur) puis Third.Gln (acheteur).
        # Le contrôle local reste donc limité au SIRET réellement saisi et au
        # pays de la fiche ; un client particulier en est dispensé.
        partner_siret_problem = siret_problem(partner_siret, partner)
        if (not education and not is_private_individual(partner)
                and partner.get("kind") == "customer" and partner_siret
                and partner_siret_problem):
            issues.append(partner_siret_problem)
        if typ == 9 and not _text(doc.get("origin_number")):
            issues.append("Un avoir doit référencer la facture d'origine.")
        if typ in (2, 9) and not parse_date(doc.get("due_date")):
            issues.append("L'échéance de règlement est absente.")
        if doc.get("lines") and not any(parse_number(l.get("vat_rate")) > 0 for l in doc["lines"]):
            if not (formation_vat(doc) or self.settings.get("exemption_reasons")):
                issues.append("Une TVA à 0 % exige un motif d'exonération.")
        return issues

    def facturx_export(self, doc_id, path):
        """Écrit un XML Factur-X (profil BASIC ou EN 16931) transmissible à une PDP."""
        from xml.sax.saxutils import escape
        import xml.etree.ElementTree as ET

        doc = self.doc(doc_id)
        if not doc:
            return False, "Document introuvable.", path
        issues = self.facturx_issues(doc)
        if issues:
            return (False,
                    "Export Factur-X impossible : " + " ; ".join(issues[:4]),
                    path)
        partner = self.partner(doc.get("partner_id")) or {}
        company = self.company
        totals = self.recalc(doc)
        typ = int(doc.get("type", 2))
        type_code = "381" if typ == 9 else "380"
        profile = _text((self.settings.get("e_invoicing") or {}).get("profile", "BASIC")).upper()
        guideline = ("urn:cen.eu:en16931:2017" if profile in ("EN16931", "EN 16931")
                     else "urn:factur-x.eu:1p0:basic")
        unpaid = parse_number(totals.get("net_to_pay"))
        deposit = parse_number(totals.get("deposit"))
        due = parse_date(doc.get("due_date"), today()).strftime("%Y%m%d")
        issued = parse_date(doc.get("date"), today()).strftime("%Y%m%d")
        payment_codes = {"Virement": "30", "Prélèvement SEPA": "59", "Carte bancaire": "48",
                         "Chèque": "20", "Espèces": "10", "Traite": "30"}
        payment_code = payment_codes.get(_text(doc.get("payment_mode")), "30")
        buyer_ref = (_text(doc.get("buyer_reference")) or _text(doc.get("service_code"))
                     or _text(partner.get("id")) or _text(doc.get("number")))
        legal = legal_notes(self, doc)
        if formation_vat(doc):
            legal.append(FORMATION_VAT_MENTION)
        notes = " — ".join(legal)
        exemption_reason = (FORMATION_VAT_MENTION if formation_vat(doc) else
                            (self.settings.get("exemption_reasons") or ["TVA exonérée"])[0])
        company_siret = "".join(ch for ch in str(company.get("siret", "")) if ch.isdigit())
        partner_siret = "".join(ch for ch in str(partner.get("siret", "")) if ch.isdigit())
        partner_id_scheme = "0009" if len(partner_siret) == 14 else "0002"
        partner_legal_id = partner_siret if len(partner_siret) == 14 else _text(partner.get("siren"))

        lines = ['<?xml version="1.0" encoding="UTF-8"?>',
                 '<rsm:CrossIndustryInvoice xmlns:rsm="urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100"',
                 ' xmlns:ram="urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100"',
                 ' xmlns:udt="urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100"',
                 ' xmlns:qdt="urn:un:unece:uncefact:data:standard:QualifiedDataType:100">',
                 '  <rsm:ExchangedDocumentContext>',
                 f'    <ram:GuidelineSpecifiedDocumentContextParameter><ram:ID>{guideline}</ram:ID></ram:GuidelineSpecifiedDocumentContextParameter>',
                 '  </rsm:ExchangedDocumentContext>',
                 '  <rsm:ExchangedDocument>',
                 f'    <ram:ID>{escape(str(doc.get("number", "")))}</ram:ID>',
                 f'    <ram:TypeCode>{type_code}</ram:TypeCode>',
                 f'    <ram:IssueDateTime><udt:DateTimeString format="102">{issued}</udt:DateTimeString></ram:IssueDateTime>',
                 '    <ram:IncludedNote><ram:Content>' + escape(notes) + '</ram:Content></ram:IncludedNote>',
                 '  </rsm:ExchangedDocument>',
                 '  <rsm:SupplyChainTradeTransaction>']
        for index, line in enumerate(doc.get("lines", []), 1):
            qty = parse_number(line.get("qty"))
            discount = parse_number(line.get("discount"))
            net_unit = parse_number(line.get("pu_ht")) * (1 - discount / 100.0)
            rate = 0.0 if formation_vat(doc) else parse_number(line.get("vat_rate"))
            category = "E" if rate == 0 else "S"
            exemption = ""
            if rate == 0:
                exemption = ("<ram:ExemptionReason>" +
                             escape(exemption_reason) +
                             "</ram:ExemptionReason>")
            lines += ['    <ram:IncludedSupplyChainTradeLineItem>',
                      f'      <ram:AssociatedDocumentLineDocument><ram:LineID>{index}</ram:LineID></ram:AssociatedDocumentLineDocument>',
                      '      <ram:SpecifiedTradeProduct><ram:Name>' + escape(line.get("caption", "")) + '</ram:Name>'
                      + ('<ram:SellerAssignedID>' + escape(line.get("item_id", "")) + '</ram:SellerAssignedID>' if line.get("item_id") else '')
                      + '</ram:SpecifiedTradeProduct>',
                      '      <ram:SpecifiedLineTradeAgreement><ram:NetPriceProductTradePrice><ram:ChargeAmount>'
                      + f'{net_unit:.4f}' + '</ram:ChargeAmount></ram:NetPriceProductTradePrice></ram:SpecifiedLineTradeAgreement>',
                      '      <ram:SpecifiedLineTradeDelivery><ram:BilledQuantity unitCode="'
                      + escape(line.get("unit", "U")) + '">' + f'{qty:.4f}'
                      + '</ram:BilledQuantity></ram:SpecifiedLineTradeDelivery>',
                      '      <ram:SpecifiedLineTradeSettlement>',
                      '        <ram:ApplicableTradeTax><ram:TypeCode>VAT</ram:TypeCode>'
                      + exemption
                      + '<ram:CategoryCode>' + category + '</ram:CategoryCode>'
                      + '<ram:RateApplicablePercent>' + f'{rate:.1f}' + '</ram:RateApplicablePercent></ram:ApplicableTradeTax>',
                      '        <ram:SpecifiedTradeSettlementLineMonetarySummation><ram:LineTotalAmount>'
                      + f'{parse_number(line.get("amount_ht")):.2f}' + '</ram:LineTotalAmount></ram:SpecifiedTradeSettlementLineMonetarySummation>',
                      '      </ram:SpecifiedLineTradeSettlement>',
                      '    </ram:IncludedSupplyChainTradeLineItem>']
        lines += ['    <ram:ApplicableHeaderTradeAgreement>',
                  ('      <ram:BuyerReference>' + escape(buyer_ref) + '</ram:BuyerReference>') if buyer_ref else '',
                  f'      <ram:SellerTradeParty><ram:Name>{escape(company.get("name", ""))}</ram:Name>'
                  + (f'<ram:SpecifiedLegalOrganization><ram:ID schemeID="0009">{escape(company_siret)}</ram:ID></ram:SpecifiedLegalOrganization>' if company_siret else '')
                  + f'<ram:PostalTradeAddress><ram:PostcodeCode>{escape(company.get("zip", ""))}</ram:PostcodeCode>'
                  + f'<ram:LineOne>{escape(company.get("address1", ""))}</ram:LineOne>'
                  + (f'<ram:LineTwo>{escape(company.get("address2", ""))}</ram:LineTwo>' if company.get("address2") else '')
                  + f'<ram:CityName>{escape(company.get("city", ""))}</ram:CityName>'
                  + f'<ram:CountryID>{escape(company.get("country", "FR"))}</ram:CountryID></ram:PostalTradeAddress>'
                  + (f'<ram:SpecifiedTaxRegistration><ram:ID schemeID="VA">{escape(company.get("vat_number", ""))}</ram:ID></ram:SpecifiedTaxRegistration>' if company.get("vat_number") else '')
                  + '</ram:SellerTradeParty>',
                  f'      <ram:BuyerTradeParty><ram:Name>{escape(partner.get("name", ""))}</ram:Name>'
                  + (f'<ram:SpecifiedLegalOrganization><ram:ID schemeID="{partner_id_scheme}">{escape(partner_legal_id)}</ram:ID></ram:SpecifiedLegalOrganization>' if partner_legal_id else '')
                  + f'<ram:PostalTradeAddress><ram:PostcodeCode>{escape(partner.get("zip", ""))}</ram:PostcodeCode>'
                  + f'<ram:LineOne>{escape(partner.get("address1", ""))}</ram:LineOne>'
                  + f'<ram:CityName>{escape(partner.get("city", ""))}</ram:CityName>'
                  + f'<ram:CountryID>{escape(partner.get("country", "FR"))}</ram:CountryID></ram:PostalTradeAddress>'
                  + (f'<ram:SpecifiedTaxRegistration><ram:ID schemeID="VA">{escape(partner.get("vat_number", ""))}</ram:ID></ram:SpecifiedTaxRegistration>' if partner.get("vat_number") else '')
                  + '</ram:BuyerTradeParty>',
                  '    </ram:ApplicableHeaderTradeAgreement>',
                  '    <ram:ApplicableHeaderTradeDelivery/>',
                  '    <ram:ApplicableHeaderTradeSettlement>',
                  f'      <ram:PaymentReference>{escape(str(doc.get("reference", "")))}</ram:PaymentReference>',
                  '      <ram:InvoiceCurrencyCode>EUR</ram:InvoiceCurrencyCode>',
                  '      <ram:SpecifiedTradeSettlementPaymentMeans><ram:TypeCode>' + payment_code
                  + '</ram:TypeCode></ram:SpecifiedTradeSettlementPaymentMeans>']
        for group in totals.get("vat_groups", []):
            rate = parse_number(group.get("rate"))
            category = "E" if rate == 0 else "S"
            lines += ['      <ram:ApplicableTradeTax>',
                      f'        <ram:CalculatedAmount>{parse_number(group.get("vat")):.2f}</ram:CalculatedAmount>',
                      '        <ram:TypeCode>VAT</ram:TypeCode>',
                      ('        <ram:ExemptionReason>' + escape(exemption_reason) + '</ram:ExemptionReason>') if rate == 0 else '',
                      f'        <ram:BasisAmount>{parse_number(group.get("base")):.2f}</ram:BasisAmount>',
                      f'        <ram:CategoryCode>{category}</ram:CategoryCode>',
                      f'        <ram:RateApplicablePercent>{rate:.1f}</ram:RateApplicablePercent>',
                      '      </ram:ApplicableTradeTax>']
        lines += ['      <ram:SpecifiedTradePaymentTerms><ram:Description>'
                  + escape(f"{doc.get('payment_mode', 'Virement')} — échéance {fr_date(doc.get('due_date'))}")
                  + '</ram:Description><ram:DueDate>' + due + '</ram:DueDate></ram:SpecifiedTradePaymentTerms>',
                  '      <ram:SpecifiedTradeSettlementHeaderMonetarySummation>',
                  '        <ram:LineTotalAmount>' + f'{parse_number(totals["subtotal"]):.2f}' + '</ram:LineTotalAmount>',
                  (('        <ram:ChargeTotalAmount>' +
                    f'{parse_number(totals.get("shipping")) + parse_number(totals.get("ecotax")):.2f}' +
                    '</ram:ChargeTotalAmount>')
                   if (parse_number(totals.get("shipping")) + parse_number(totals.get("ecotax"))) else ''),
                  (('        <ram:AllowanceTotalAmount>' +
                    f'{parse_number(totals.get("footer_discount")):.2f}' +
                    '</ram:AllowanceTotalAmount>') if parse_number(totals.get("footer_discount")) else ''),
                  '        <ram:TaxBasisTotalAmount>' + f'{parse_number(totals["amount_ht"]):.2f}' + '</ram:TaxBasisTotalAmount>',
                  '        <ram:TaxTotalAmount currencyID="EUR">' + f'{parse_number(totals["vat"]):.2f}' + '</ram:TaxTotalAmount>',
                  '        <ram:GrandTotalAmount>' + f'{parse_number(totals["amount_ttc"]):.2f}' + '</ram:GrandTotalAmount>',
                  ('        <ram:TotalPrepaidAmount>' + f'{deposit:.2f}' + '</ram:TotalPrepaidAmount>') if deposit else '',
                  '        <ram:DuePayableAmount>' + f'{unpaid:.2f}' + '</ram:DuePayableAmount>',
                  '      </ram:SpecifiedTradeSettlementHeaderMonetarySummation>']
        if typ == 9:
            lines += ['      <ram:InvoiceReferencedDocument><ram:IssuerAssignedID>'
                      + escape(str(doc.get("origin_number", "")))
                      + '</ram:IssuerAssignedID></ram:InvoiceReferencedDocument>']
        lines += ['    </ram:ApplicableHeaderTradeSettlement>',
                  '  </rsm:SupplyChainTradeTransaction>',
                  '</rsm:CrossIndustryInvoice>']
        xml = "\n".join(part for part in lines if part != "")
        try:
            ET.fromstring(xml)
        except ET.ParseError as exc:
            return False, f"Le XML Factur-X généré est invalide : {exc}", path
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(xml)
        doc["rfe_status"] = max(int(doc.get("rfe_status", 0)), 0)
        doc["facturx_export"] = path
        doc["facturx_profile"] = profile or "BASIC"
        self.add_history(doc, "Export Factur-X", os.path.basename(path))
        self.save()
        return True, "Factur-X exporté.", path

    def sepa_export(self, path, direction="debit"):
        from xml.sax.saxutils import escape
        now = dt.datetime.now()
        msg_id = f"CP-{now.strftime('%Y%m%d%H%M%S')}"
        lines = []
        total = 0.0
        if direction == "debit":
            recipients = []
            for c in self.open_commitments("customer", late_only=False):
                partner = self.partner(c.get("partner_id"))
                if not partner or not partner.get("iban") or not partner.get("sepa_mandate"):
                    continue
                amount = parse_number(c.get("remaining"))
                if amount <= 0:
                    continue
                total += amount
                recipients.append((c, partner, amount))
            if not recipients:
                return False, "Aucun mandat SEPA client complet (IBAN + RUM) à prélever.", 0, 0.0
            lines += ['<?xml version="1.0" encoding="UTF-8"?>',
                      '<Document xmlns="urn:iso:std:iso:20022:tech:xsd:pain.008.001.08">',
                      '  <CstmrDrctDbtInitn>',
                      f'    <GrpHdr><MsgId>{msg_id}</MsgId><CreDtTm>{now.isoformat(timespec="seconds")}</CreDtTm>'
                      f'<NbOfTxs>{len(recipients)}</NbOfTxs><CtrlSum>{total:.2f}</CtrlSum>'
                      f'<InitgPty><Nm>{escape(self.company.get("name", ""))}</Nm></InitgPty></GrpHdr>',
                      '    <PmtInf><PmtInfId>PRLV-' + now.strftime('%Y%m%d') + '</PmtInfId>'
                      '<PmtMtd>DD</PmtMtd><NbOfTxs>' + str(len(recipients)) + '</NbOfTxs>'
                      '<CtrlSum>' + f'{total:.2f}' + '</CtrlSum>'
                      '<PmtTpInf><SvcLvl><Cd>SEPA</Cd></SvcLvl><LclInstrm><Cd>CORE</Cd></LclInstrm>'
                      '<SeqTp>RCUR</SeqTp></PmtTpInf>'
                      f'<ReqdColltnDt>{today().isoformat()}</ReqdColltnDt>'
                      f'<Cdtr><Nm>{escape(self.company.get("name", ""))}</Nm></Cdtr>'
                      f'<CdtrAcct><Id><IBAN>{self.company.get("iban", "")}</IBAN></Id></CdtrAcct>'
                      f'<CdtrAgt><FinInstnId><BICFI>{self.company.get("bic", "")}</BICFI></FinInstnId></CdtrAgt>'
                      '<ChrgBr>SLEV</ChrgBr>']
            for c, partner, amount in recipients:
                lines.append(
                    '      <DrctDbtTxInf><PmtId><EndToEndId>' + escape(c.get("doc_number", "")) + '</EndToEndId></PmtId>'
                    '<InstdAmt Ccy="EUR">' + f'{amount:.2f}' + '</InstdAmt>'
                    '<DrctDbtTx><MndtRltdInf><MndtId>' + escape(partner.get("sepa_mandate", "")) + '</MndtId>'
                    '<DtOfSgntr>' + (partner.get("created") or today().isoformat()) + '</DtOfSgntr>'
                    '<AmdmntInd>false</AmdmntInd></MndtRltdInf></DrctDbtTx>'
                    '<DbtrAgt><FinInstnId><BICFI>' + escape(partner.get("bic", "")) + '</BICFI></FinInstnId></DbtrAgt>'
                    '<Dbtr><Nm>' + escape(partner.get("name", "")) + '</Nm></Dbtr>'
                    '<DbtrAcct><Id><IBAN>' + escape(partner.get("iban", "")) + '</IBAN></Id></DbtrAcct>'
                    '<Purp><Cd>SUPP</Cd></Purp></DrctDbtTxInf>')
            lines += ['    </PmtInf>', '  </CstmrDrctDbtInitn>', '</Document>']
        else:
            recipients = []
            for c in self.open_commitments("supplier", late_only=False):
                partner = self.partner(c.get("partner_id"))
                if not partner or not partner.get("iban"):
                    continue
                amount = parse_number(c.get("remaining"))
                if amount <= 0:
                    continue
                total += amount
                recipients.append((c, partner, amount))
            if not recipients:
                return False, "Aucun fournisseur avec IBAN à payer.", 0, 0.0
            lines += ['<?xml version="1.0" encoding="UTF-8"?>',
                      '<Document xmlns="urn:iso:std:iso:20022:tech:xsd:pain.001.001.09">',
                      '  <CstmrCdtTrfInitn>',
                      f'    <GrpHdr><MsgId>{msg_id}</MsgId><CreDtTm>{now.isoformat(timespec="seconds")}</CreDtTm>'
                      f'<NbOfTxs>{len(recipients)}</NbOfTxs><CtrlSum>{total:.2f}</CtrlSum>'
                      f'<InitgPty><Nm>{escape(self.company.get("name", ""))}</Nm></InitgPty></GrpHdr>',
                      '    <PmtInf><PmtInfId>VIR-' + now.strftime('%Y%m%d') + '</PmtInfId>'
                      '<PmtMtd>TRF</PmtMtd><NbOfTxs>' + str(len(recipients)) + '</NbOfTxs>'
                      '<CtrlSum>' + f'{total:.2f}' + '</CtrlSum>'
                      f'<ReqdExctnDt>{today().isoformat()}</ReqdExctnDt>'
                      f'<Dbtr><Nm>{escape(self.company.get("name", ""))}</Nm></Dbtr>'
                      f'<DbtrAcct><Id><IBAN>{self.company.get("iban", "")}</IBAN></Id></DbtrAcct>'
                      f'<DbtrAgt><FinInstnId><BICFI>{self.company.get("bic", "")}</BICFI></FinInstnId></DbtrAgt>'
                      '<ChrgBr>SLEV</ChrgBr>']
            for c, partner, amount in recipients:
                lines.append(
                    '      <CdtTrfTxInf><PmtId><EndToEndId>' + escape(c.get("doc_number", "")) + '</EndToEndId></PmtId>'
                    '<Amt><InstdAmt Ccy="EUR">' + f'{amount:.2f}' + '</InstdAmt></Amt>'
                    '<CdtrAgt><FinInstnId><BICFI>' + escape(partner.get("bic", "")) + '</BICFI></FinInstnId></CdtrAgt>'
                    '<Cdtr><Nm>' + escape(partner.get("name", "")) + '</Nm></Cdtr>'
                    '<CdtrAcct><Id><IBAN>' + escape(partner.get("iban", "")) + '</IBAN></Id></CdtrAcct>'
                    '<RmtInf><Ustrd>' + escape(c.get("doc_number", "")) + '</Ustrd></RmtInf></CdtTrfTxInf>')
            lines += ['    </PmtInf>', '  </CstmrCdtTrfInitn>', '</Document>']
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines))
        self.log("Export SEPA", f"{direction} - {len(recipients)} opération(s)", path)
        self.save()
        return True, f"{len(recipients)} opération(s) SEPA exportée(s).", len(recipients), round2(total)

    def create_remittance(self, settlement_ids, bank="", reference=""):
        selected = [s for s in self.data.get("settlements", []) if s.get("id") in settlement_ids]
        if not selected:
            return None, "Sélectionnez au moins un règlement."
        total = round2(sum(parse_number(s.get("amount")) for s in selected))
        remittance = {
            "id": uid("REM"), "date": iso(today()), "bank": bank or self.company.get("bank", ""),
            "reference": reference or f"REM-{today().strftime('%Y%m%d')}-{len(self.data.get('remittances', [])) + 1:03d}",
            "amount": total, "settlement_ids": [s["id"] for s in selected],
            "count": len(selected),
        }
        self.data.setdefault("remittances", []).insert(0, remittance)
        self.log("Remise en banque", f"{money(total)} - {remittance['reference']}", remittance["id"])
        self.save()
        return remittance, f"Remise {remittance['reference']} créée ({money(total)})."

    def reminder_settings(self):
        """Réglages de relance, aux valeurs lues dans l'IL de l'original.

        SettlementReminderLetterOptionsComplexEntityMember.CreateMembers
        (0x06005E90 / RVA 0x217B78) fournit les défauts et les bornes ; le
        dossier peut les changer, jamais au-delà de ces bornes.
        """
        defaults = {
            "level_min": REMINDER_LEVEL_MIN,
            "level_max": REMINDER_LEVEL_MAX,
            "critical_level": REMINDER_CRITICAL_LEVEL_DEFAULT,
            "day_numbers": list(REMINDER_DAY_NUMBERS_DEFAULT),
            "late_penalties_rate": REMINDER_LATE_PENALTIES_RATE_DEFAULT,
            "lump_sum_recovery": REMINDER_LUMP_SUM_RECOVERY_DEFAULT,
            "must_be_sent_by_mail": REMINDER_MUST_BE_SENT_BY_MAIL_DEFAULT,
            "not_increment_level": REMINDER_NOT_INCREMENT_LEVEL_DEFAULT,
            "show_credit_memo": REMINDER_SHOW_CREDIT_MEMO_DEFAULT,
            "sending_mode": 2,
        }
        stored = self.settings.setdefault("reminder", {})
        if not isinstance(stored, dict):
            stored = {}
            self.settings["reminder"] = stored
        settings = dict(defaults)
        settings["critical_level"] = clamp_reminder_level(
            stored.get("critical_level"), REMINDER_CRITICAL_LEVEL_DEFAULT)
        raw_days = stored.get("day_numbers")
        if not isinstance(raw_days, (list, tuple)) or len(raw_days) != 3:
            raw_days = defaults["day_numbers"]
        settings["day_numbers"] = [max(0, min(999, int(parse_number(value, 5))))
                                   for value in raw_days]
        settings["late_penalties_rate"] = max(
            0.0, min(REMINDER_LATE_PENALTIES_RATE_MAX,
                     round2(parse_number(stored.get("late_penalties_rate"),
                                         REMINDER_LATE_PENALTIES_RATE_DEFAULT))))
        settings["lump_sum_recovery"] = max(
            0.0, round2(parse_number(stored.get("lump_sum_recovery"),
                                     REMINDER_LUMP_SUM_RECOVERY_DEFAULT)))
        settings["must_be_sent_by_mail"] = bool(
            stored.get("must_be_sent_by_mail", REMINDER_MUST_BE_SENT_BY_MAIL_DEFAULT))
        settings["not_increment_level"] = bool(
            stored.get("not_increment_level", REMINDER_NOT_INCREMENT_LEVEL_DEFAULT))
        settings["show_credit_memo"] = bool(
            stored.get("show_credit_memo", REMINDER_SHOW_CREDIT_MEMO_DEFAULT))
        try:
            mode = int(parse_number(stored.get("sending_mode"), 2))
        except (TypeError, ValueError):
            mode = 2
        settings["sending_mode"] = mode if mode in REMINDER_SENDING_MODES else 2
        return settings

    def reminder_sending_mode_label(self, mode=None):
        settings = self.reminder_settings()
        if mode is None:
            mode = settings["sending_mode"]
        try:
            mode = int(mode)
        except (TypeError, ValueError):
            mode = settings["sending_mode"]
        return REMINDER_SENDING_MODES.get(mode, REMINDER_SENDING_MODES[2])

    def reminder_candidates(self):
        out = []
        settings = self.reminder_settings()
        defaults = settings["day_numbers"]
        for c in self.open_commitments("customer", late_only=True):
            partner = self.partner(c.get("partner_id"))
            if not partner:
                continue
            # GetCommitmentSelectQuery filtre BalanceDue / CurrencyBalanceDue
            # sur NumericOperator 5 pour 0 (IL_0373..IL_03e5 et
            # IL_0488..IL_050c) : un avoir (solde négatif) n'est pas relancé.
            if parse_number(c.get("remaining")) <= 0:
                continue
            days = (today() - parse_date(c.get("due_date"), today())).days
            r1 = int(parse_number(partner.get("reminder_days_1", defaults[0]), defaults[0]))
            r2 = int(parse_number(partner.get("reminder_days_2", defaults[1]), defaults[1]))
            r3 = int(parse_number(partner.get("reminder_days_3", defaults[2]), defaults[2]))
            # Règle lue dans GetFiltredCommitmentIds : le délai du niveau
            # suivant se compte depuis la dernière relance, et le niveau 4
            # (après trois relances) ne demande plus que l'échéance dépassée.
            last_level = int(parse_number(c.get("last_reminder_level"), 0))
            if not reminder_is_due(c.get("due_date"), (r1, r2, r3),
                                   last_level, c.get("last_reminder_date")):
                continue
            level = reminder_next_level(last_level,
                                        settings["not_increment_level"])
            out.append({
                "commitment": c, "partner": partner, "days": days, "level": level,
                "last_level": last_level,
                "last_reminder_date": c.get("last_reminder_date", ""),
                "critical": level >= settings["critical_level"],
                "sending_mode": settings["sending_mode"],
                "sending_mode_label": self.reminder_sending_mode_label(),
            })
        return out


    # -- stock / inventaire ------------------------------------------------
    def stock_movements(self, item_id=None):
        out = self.data["stock_movements"]
        if item_id:
            out = [m for m in out if m.get("item_id") == item_id]
        return out[:400]

    def _stock_balance_map(self):
        """Solde après chaque mouvement, sans réécrire les anciens.

        Les mouvements récents portent `stock_after` au moment de l'écriture.
        Les plus anciens (inventaires, imports, dossiers repris) sont
        complétés à la lecture en remontant depuis le stock réel actuel : on
        obtient un solde cohérent et vérifiable sans modifier le dossier.
        """
        movements = self.data.get("stock_movements", [])
        by_item = {}
        for movement in movements:
            by_item.setdefault(movement.get("item_id", ""), []).append(movement)
        balances = {}
        for item_id, rows in by_item.items():
            item = self.item(item_id)
            cursor = parse_number(item.get("real_stock")) if item else 0.0
            # La liste est écrite du plus récent au plus ancien.
            for movement in rows:
                stored = movement.get("stock_after")
                if stored is None:
                    balances[movement.get("id")] = round(cursor, 3)
                else:
                    balances[movement.get("id")] = round(parse_number(stored), 3)
                cursor = round(balances[movement.get("id")]
                               - parse_number(movement.get("qty")), 3)
        return balances

    def stock_ledger(self, item_id=None, date_from=None, date_to=None,
                     direction="all", query="", limit=None,
                     movement_type="all"):
        """Journal des entrées et sorties, filtrable et avec solde après.

        `direction` vaut all, in (entrées) ou out (sorties). `movement_type`
        suit MovementTypes de l'original : all, 0 réel, 1 virtuel, 2
        réservation, 3 écart. Chaque ligne indique la pièce d'origine, le
        dépôt, le coût et le stock restant, ce qui permet de vérifier qu'un bon
        de 50 n'a produit qu'une entrée de 50.
        """
        balances = self._stock_balance_map()
        items = {it["id"]: it for it in self.items}
        docs = {d.get("id"): d for d in self.documents}
        docs_by_number = {d.get("number"): d for d in self.documents if d.get("number")}
        start = parse_date(date_from) if date_from else None
        end = parse_date(date_to) if date_to else None
        needle = (query or "").strip().lower()
        rows = []
        for movement in self.data.get("stock_movements", []):
            if item_id and movement.get("item_id") != item_id:
                continue
            day = parse_date(movement.get("date"))
            if start and day and day < start:
                continue
            if end and day and day > end:
                continue
            qty = parse_number(movement.get("qty"))
            if direction == "in" and qty <= 0:
                continue
            if direction == "out" and qty >= 0:
                continue
            try:
                mtype = int(movement.get("movement_type", 0) or 0)
            except (TypeError, ValueError):
                mtype = 0
            if str(movement_type) not in ("all", "None", "") and str(movement_type) != str(mtype):
                continue
            item = items.get(movement.get("item_id")) or {}
            doc = docs.get(movement.get("doc_id")) or docs_by_number.get(movement.get("document"))
            if doc:
                document_label = (f"{doc_type_label(doc.get('type'))} "
                                  f"{doc.get('number', '')}").strip()
                doc_type = int(doc.get("type", 0) or 0)
                doc_id = doc.get("id", "")
            else:
                document_label = movement.get("document") or "—"
                doc_type = int(movement.get("doc_type", 0) or 0)
                doc_id = movement.get("doc_id", "")
            source = movement.get("source") or ""
            if not source:
                if movement.get("assembly"):
                    source = "assembly"
                elif str(document_label).startswith("INV"):
                    source = "inventory"
                elif doc:
                    source = stock_movement_source(doc)
                elif movement.get("ebp_id"):
                    source = "import"
                elif movement.get("document"):
                    source = "manual"
                else:
                    source = "legacy"
            source_label = STOCK_MOVEMENT_SOURCE_LABELS.get(
                source, "Ouvrage" if source == "assembly" else "Mouvement")
            if source == "legacy" and doc:
                # Mouvement écrit avant la règle « bons uniquement » : on garde
                # la trace mais on dit qu'il vient d'une pièce financière.
                source_label = f"{doc_type_label(doc.get('type'))} (ancienne règle)"
            subtype = movement.get("ebp_subtype")
            if subtype is None:
                subtype = stock_movement_subtype(doc, source)
            subtype_label = stock_movement_subtype_label(subtype)
            if subtype_label and source in ("sale", "return", "purchase"):
                source_label = subtype_label
            haystack = " ".join(str(value or "") for value in (
                movement.get("item_id"), item.get("caption"), document_label,
                movement.get("storehouse"), movement.get("type"), source_label,
                movement_type_label(mtype), subtype_label))
            if needle and needle not in haystack.lower():
                continue
            unit_cost = parse_number(movement.get("unit_cost"))
            rows.append({
                "id": movement.get("id"),
                "date": movement.get("date") or "",
                "created": movement.get("created") or "",
                "item_id": movement.get("item_id", ""),
                "item_code": item.get("id", movement.get("item_id", "")),
                "item_caption": item.get("caption", movement.get("item_id", "")),
                "qty": round(qty, 3),
                "in_qty": qty if qty > 0 else 0.0,
                "out_qty": -qty if qty < 0 else 0.0,
                "stock_after": balances.get(movement.get("id")),
                "type": movement.get("type", ""),
                "movement_type": mtype,
                "movement_type_label": movement_type_label(mtype),
                "ebp_subtype": subtype,
                "ebp_subtype_label": subtype_label,
                "document": document_label,
                "doc_id": doc_id,
                "doc_type": doc_type,
                "storehouse": movement.get("storehouse", ""),
                "unit_cost": unit_cost,
                "value": round_amount(qty * unit_cost),
                "source": source,
                "source_label": source_label,
                "assembly": movement.get("assembly", ""),
            })
        rows.sort(key=lambda row: (row["date"] or "", row["created"] or ""), reverse=True)
        if limit:
            rows = rows[:limit]
        return rows

    def stock_ledger_totals(self, rows):
        """Totaux d'un journal filtré : entrées, sorties et valeurs."""
        entries = sum(row["in_qty"] for row in rows)
        exits = sum(row["out_qty"] for row in rows)
        return {
            "count": len(rows),
            "entries": round(entries, 3),
            "exits": round(exits, 3),
            "balance": round(entries - exits, 3),
            "entry_value": round_amount(sum(row["in_qty"] * row["unit_cost"] for row in rows)),
            "exit_value": round_amount(sum(row["out_qty"] * row["unit_cost"] for row in rows)),
        }

    def stock_ledger_check(self):
        """Articles dont le dernier mouvement ne rejoint pas le stock actuel.

        Un écart signale un stock modifié hors journal (import, ancien dossier,
        correction directe) : le suivi le montre au lieu de le masquer.
        """
        balances = self._stock_balance_map()
        latest = {}
        for movement in self.data.get("stock_movements", []):
            item_id = movement.get("item_id")
            key = (movement.get("date") or "", movement.get("created") or "")
            if item_id not in latest or key > latest[item_id][0]:
                latest[item_id] = (key, movement)
        issues = []
        for item in self.items:
            if int(item.get("type", 0)) != 0 or not item.get("manage_stock"):
                continue
            entry = latest.get(item["id"])
            if not entry:
                continue
            movement = entry[1]
            expected = balances.get(movement.get("id"))
            if expected is None:
                continue
            actual = parse_number(item.get("real_stock"))
            if abs(expected - actual) > 0.005:
                issues.append({
                    "item_id": item["id"], "caption": item.get("caption", ""),
                    "expected": round(expected, 3), "actual": round(actual, 3),
                    "gap": round(actual - expected, 3),
                    "document": movement.get("document", ""),
                    "date": movement.get("date", ""),
                })
        return issues

    def repair_stock_double_movements(self, force=False):
        """Retire le mouvement de facture qui doublait un bon (reprise unique).

        Les versions précédentes appliquaient aussi le stock sur la facture
        d'achat issue d'un bon de réception : 50 reçus puis facturés donnaient
        100. On reconnaît le doublon par le lien facture → bon et par la même
        quantité sur le même article, on retire le mouvement de la facture et
        on remet le stock au niveau. L'opération est tracée et ne s'exécute
        qu'une fois par dossier, sauf `force=True` depuis le bouton de contrôle.
        """
        if not force and self.data.get("stock_double_repair_done"):
            return 0
        movements = list(self.data.get("stock_movements", []))
        docs_by_id = {d.get("id"): d for d in self.documents}
        docs_by_number = {d.get("number"): d for d in self.documents if d.get("number")}

        def resolve(movement):
            return (docs_by_id.get(movement.get("doc_id"))
                    or docs_by_number.get(movement.get("document")))

        delivery_quantities = {}
        for movement in movements:
            doc = resolve(movement)
            if not document_moves_stock(doc):
                continue
            delivery_quantities.setdefault(doc["id"], set()).add(
                (movement.get("item_id"), round(parse_number(movement.get("qty")), 3)))

        def linked_deliveries(doc):
            found = []
            seen = set()

            def add(candidate):
                if (candidate and document_moves_stock(candidate)
                        and candidate.get("id") not in seen):
                    found.append(candidate)
                    seen.add(candidate.get("id"))

            add(docs_by_id.get(doc.get("origin_id")))
            add(docs_by_number.get(doc.get("origin_number")))
            for entry in doc.get("origin_chain") or []:
                if not isinstance(entry, dict):
                    continue
                add(docs_by_id.get(entry.get("id")))
                add(docs_by_number.get(entry.get("number")))
            return found

        kept, removed = [], []
        for movement in movements:
            doc = resolve(movement)
            if not doc or document_moves_stock(doc):
                kept.append(movement)
                continue
            signature = (movement.get("item_id"),
                         round(parse_number(movement.get("qty")), 3))
            duplicate = any(signature in delivery_quantities.get(delivery["id"], set())
                            for delivery in linked_deliveries(doc))
            if not duplicate:
                kept.append(movement)
                continue
            item = self.item(movement.get("item_id"))
            if item:
                reversal = parse_number(movement.get("qty"))
                item["real_stock"] = round(parse_number(item.get("real_stock")) - reversal, 3)
                item["virtual_stock"] = round(
                    parse_number(item.get("virtual_stock")) - reversal, 3)
            removed.append((doc, movement))
        self.data["stock_movements"] = kept
        self.data["stock_double_repair_done"] = True
        if removed:
            detail = " ; ".join(
                f"{doc.get('number', '')} {movement.get('item_id', '')} "
                f"{parse_number(movement.get('qty')):+}"
                for doc, movement in removed[:6])
            if len(removed) > 6:
                detail += f" (+{len(removed) - 6})"
            self.log("Correction stock",
                     f"{len(removed)} mouvement(s) de facture en double retiré(s) : {detail}")
        # Les bons déjà appliqués ne doivent pas repasser, et les factures
        # restent sans mouvement même si une validation était rejouée.
        for doc in self.documents:
            if not doc.get("validation_state") or doc.get("stock_applied"):
                continue
            if document_moves_stock(doc) and doc["id"] in delivery_quantities:
                doc["stock_applied"] = True
                doc["stock_movement"] = "bon"
            elif not document_moves_stock(doc):
                doc["stock_applied"] = True
                doc["stock_movement"] = "aucun"
        return len(removed)

    def apply_inventory(self, lines, date=None, storehouse="Dépôt principal", transfer=False,
                        kind="Périodique"):
        record, changed = self.save_inventory(lines, date=date, storehouse=storehouse,
                                              transfer=transfer, kind=kind)
        return changed

    def save_inventory(self, lines, date=None, storehouse="Dépôt principal", transfer=False,
                       kind="Périodique"):
        """Enregistre un inventaire initial ou périodique et régularise le stock.

        Un inventaire initial part d'un stock nul et fixe le stock de départ.
        Un inventaire périodique compare le comptage au stock réel et n'écrit
        que les écarts. Dans les deux cas, aucune ligne n'est modifiée avant la
        validation : cette méthode est appelée au moment de valider la feuille.
        """
        kind = kind if kind in INVENTORY_KINDS else "Périodique"
        day = parse_date(date, today())
        counter = self._series_counter("INV") + 1
        self.data.setdefault("counters", {})["INV"] = counter
        number = f"INV{counter:0{NUMBER_DIGITS}d}"
        changed = 0
        record_lines = []
        total_value = 0.0
        for entry in lines:
            it = self.item(entry.get("item_id"))
            if not it:
                continue
            new_qty = round(parse_number(entry.get("new_qty")), 3)
            old_qty = parse_number(it.get("real_stock"))
            diff = round(new_qty - old_qty, 3)
            unit = (parse_number(entry.get("unit_price"))
                    or parse_number(it.get("pump"))
                    or parse_number(it.get("purchase_price")))
            record_lines.append({
                "item_id": it["id"], "caption": it.get("caption", ""),
                "old_qty": round(old_qty, 3), "new_qty": new_qty,
                "diff": diff, "unit_price": round_amount(unit),
                "value": round_amount(diff * unit),
            })
            total_value += diff * unit
            if diff == 0:
                if kind == "Initial" and unit > 0 and not parse_number(it.get("pump")):
                    it["pump"] = round_half_away(unit, pump_decimal_count())
                continue
            it["real_stock"] = new_qty
            it["virtual_stock"] = round(parse_number(it.get("virtual_stock")) + diff, 3)
            stock_charge_amount = parse_number(entry.get("stock_charge_amount"))
            if unit > 0 and diff > 0:
                it["pump"] = pump_after_stock_entry(
                    old_qty, it.get("pump"), diff, unit,
                    stock_charge_amount=stock_charge_amount)
            elif kind == "Initial" or not parse_number(it.get("pump")):
                it["pump"] = round_half_away(unit, pump_decimal_count())
            self._record_stock_movement(
                None, it, diff, unit,
                stock_charge_amount=stock_charge_amount)
            movement = self.data["stock_movements"][0]
            movement["source"] = "inventory"
            movement["date"] = iso(day)
            movement["document"] = f"{number} · {kind}"
            movement["storehouse"] = storehouse
            changed += 1
        record = {
            "id": number, "number": number, "date": iso(day), "kind": kind,
            "storehouse": storehouse, "lines": record_lines,
            "changed": changed, "value": round_amount(total_value),
            "transferred_to_accounting": bool(transfer),
            "user": "Administrateur",
            "created": dt.datetime.now().isoformat(timespec="seconds"),
        }
        self.data.setdefault("inventories", []).insert(0, record)
        self.log("Inventaire validé",
                 f"{number} · {kind} · {changed} article(s) ajusté(s)", number)
        self.save()
        return record, changed

    def last_inventory(self):
        invs = self.inventories
        return invs[0] if invs else None

    # -- tableau de bord ---------------------------------------------------
    def exercise_year(self):
        start = parse_date(self.settings.get("exercise_start"))
        return start.year if start else today().year

    def kpis(self):
        year = self.exercise_year()
        previous = year - 1
        ca = ca_prev = margin = 0.0
        monthly = [0.0] * 12
        monthly_prev = [0.0] * 12
        invoice_count = 0
        for d in self.documents:
            if d.get("flow") != "sale" or not d.get("validation_state"):
                continue
            typ = int(d.get("type", 0))
            if typ not in (2, 9):
                continue
            ddate = parse_date(d.get("date"), today())
            total = d["totals"]
            sign = -1 if typ == 9 else 1
            if ddate.year == year:
                ca += sign * parse_number(total.get("amount_ht"))
                margin += sign * parse_number(total.get("margin"))
                monthly[ddate.month - 1] += sign * parse_number(total.get("amount_ht"))
                invoice_count += 1
            elif ddate.year == previous:
                ca_prev += sign * parse_number(total.get("amount_ht"))
                monthly_prev[ddate.month - 1] += sign * parse_number(total.get("amount_ht"))
        unpaid = (sum(parse_number(p.get("initial_amount")) for p in self.partners
                      if p.get("kind") == "customer")
                  + sum(parse_number(c.get("remaining")) for c in self.commitments
                        if c.get("kind") == "customer" and parse_number(c.get("remaining")) > 0))
        late = sum(parse_number(c.get("remaining")) for c in self.open_commitments("customer", late_only=True))
        quotes = [d for d in self.documents if d.get("flow") == "sale" and int(d.get("type")) == 1 and not d.get("validation_state")]
        orders = [d for d in self.documents if d.get("flow") == "sale" and int(d.get("type")) == 4 and not d.get("transferred")]
        bls = [d for d in self.documents if d.get("flow") == "sale" and int(d.get("type")) == 6 and d.get("validation_state") and not d.get("invoiced")]
        low = self.low_stock()
        return {
            "ca": round2(ca), "ca_prev": round2(ca_prev),
            "delta": round2((ca - ca_prev) / ca_prev * 100) if ca_prev else 0.0,
            "margin": round2(margin), "margin_rate": round2(margin / ca * 100) if ca else 0.0,
            "unpaid": round2(unpaid), "late": round2(late), "invoice_count": invoice_count,
            "quotes": len(quotes), "orders": len(orders), "bls": len(bls), "low": len(low),
            "monthly": [round2(x) for x in monthly], "monthly_prev": [round2(x) for x in monthly_prev],
            "previous": previous, "year": year,
            "stock_value": round2(sum(self.stock_value(it) for it in self.items)),
        }

    def top_clients(self, limit=5):
        values = {}
        for d in self.documents:
            if d.get("flow") != "sale" or not d.get("validation_state") or int(d.get("type")) not in (2, 9):
                continue
            if parse_date(d.get("date"), today()).year != self.exercise_year():
                continue
            sign = -1 if is_credit(d.get("type")) else 1
            values[d.get("partner_id")] = values.get(d.get("partner_id"), 0.0) + sign * parse_number(d["totals"].get("amount_ht"))
        out = []
        for pid, val in values.items():
            p = self.partner(pid)
            if p:
                out.append({"partner": p, "value": round2(val)})
        return sorted(out, key=lambda x: -x["value"])[:limit]

    def top_items(self, limit=5):
        values = {}
        for d in self.documents:
            if d.get("flow") != "sale" or not d.get("validation_state") or int(d.get("type")) not in (2, 9):
                continue
            if parse_date(d.get("date"), today()).year != self.exercise_year():
                continue
            sign = -1 if is_credit(d.get("type")) else 1
            for line in d.get("lines", []):
                if line.get("item_id"):
                    values[line["item_id"]] = values.get(line["item_id"], 0.0) + sign * parse_number(line.get("amount_ht"))
        out = []
        for iid, val in values.items():
            it = self.item(iid)
            if it:
                out.append({"item": it, "value": round2(val)})
        return sorted(out, key=lambda x: -x["value"])[:limit]

    def dashboard_lists(self):
        quotes = sorted([d for d in self.documents if d.get("flow") == "sale" and int(d.get("type")) == 1
                         and not d.get("validation_state")], key=lambda d: d.get("date", ""))[:6]
        orders = [d for d in self.documents if d.get("flow") == "sale" and int(d.get("type")) == 4
                  and parse_number(d.get("remaining_to_deliver")) > 0][:6]
        bls = [d for d in self.documents if d.get("flow") == "sale" and int(d.get("type")) == 6
               and d.get("validation_state") and not d.get("invoiced")][:6]
        late = sorted(self.open_commitments("customer", late_only=True), key=lambda c: c.get("due_date", ""))[:6]
        low = sorted(self.low_stock(), key=lambda it: parse_number(it.get("real_stock")) - parse_number(it.get("reorder_level")))[:6]
        return {"quotes": quotes, "orders": orders, "bls": bls, "late": late, "low": low}

    def compliance_check(self, doc=None):
        issues = []
        company = self.company
        education = education_enabled(self)
        if not education and (not company.get("siret")
                              or siret_problem(company.get("siret"), company)):
            issues.append("SIRET de la société absent ou invalide.")
        if not company.get("country"):
            issues.append("Pays de la société manquant.")
        if len(self.settings.get("legal_mentions", [])) < 3:
            issues.append("Les 3 mentions légales RFE ne sont pas renseignées.")
        units_ok = all(it.get("unece") for it in self.items)
        if not units_ok:
            issues.append("Certaines unités d'articles n'ont pas de code UNECE.")
        if doc:
            partner = self.partner(doc.get("partner_id"))
            if partner and partner.get("kind") == "customer":
                if (not education and not is_private_individual(partner)
                        and (not partner.get("siret")
                             or siret_problem(partner.get("siret"), partner))):
                    issues.append("SIRET du client absent ou invalide.")
                if not partner.get("country"):
                    issues.append("Pays du client manquant.")
            raw_category = doc.get("operation_category")
            category = normalise_operation_category(raw_category)
            if not category:
                if str(raw_category or "").strip():
                    issues.append(
                        "Catégorie d'opérations RFE inconnue : "
                        f"{raw_category}.")
                else:
                    issues.append("Catégorie d'opérations RFE manquante.")
            for check in legal_blocking_issues(self, doc):
                detail = check.get("detail") or check.get("label")
                if detail not in issues:
                    issues.append(detail)
        return issues

    def rfe_label(self, code):
        labels = {0: "Non transmise", 200: "Déposée", 201: "Émise", 202: "Reçue",
                  203: "Mise à disposition", 204: "Prise en charge", 205: "Approuvée",
                  206: "Approuvée partiellement", 207: "Refusée", 208: "En litige",
                  209: "Suspendue", 210: "Complétée", 211: "Encaissée"}
        return labels.get(int(code or 0), "Non transmise")

    # -- imports / exports -------------------------------------------------
    def export_csv(self, path, headers, rows, delimiter=";"):
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh, delimiter=delimiter)
            writer.writerow(headers)
            writer.writerows(rows)
        return path

    def fec_export(self, path, start, end):
        start = parse_date(start, dt.date(today().year, 1, 1))
        end = parse_date(end, today())
        header = ["JournalCode", "JournalLib", "EcritureNum", "EcritureDate", "CompteNum",
                  "CompteLib", "CompAuxNum", "CompAuxLib", "PieceRef", "PieceDate",
                  "EcritureLib", "Debit", "Credit", "EcritureLet", "DateLet",
                  "ValidDate", "Montantdevise", "Idevise"]
        rows = []
        ecriture = 0
        for d in sorted(self.documents, key=lambda x: x.get("date", "")):
            if not d.get("validation_state"):
                continue
            ddate = parse_date(d.get("date"), today())
            if ddate < start or ddate > end:
                continue
            if d.get("flow") != "sale":
                continue
            typ = int(d.get("type", 0))
            if typ not in (2, 9):
                continue
            ecriture += 1
            num = f"VE{ecriture:06d}"
            partner = self.partner(d.get("partner_id")) or {}
            sign = -1 if typ == 9 else 1
            total = d["totals"]
            ht = parse_number(total.get("amount_ht")) * sign
            tva = parse_number(total.get("vat")) * sign
            ttc = parse_number(total.get("amount_ttc")) * sign
            rows.append(["VE", "Ventes", num, ddate.strftime("%Y%m%d"), "411000", "Clients",
                         partner.get("id", ""), partner.get("name", ""), d.get("number", ""),
                         ddate.strftime("%Y%m%d"), f"{doc_type_label(typ)} {d.get('number','')}",
                         fec_amount(ttc), "0", "", "", "", "", ""])
            rows.append(["VE", "Ventes", num, ddate.strftime("%Y%m%d"), "701000", "Ventes de produits finis",
                         "", "", d.get("number", ""), ddate.strftime("%Y%m%d"),
                         f"{doc_type_label(typ)} {d.get('number','')}", "0", fec_amount(ht), "", "", "", "", ""])
            if tva:
                rows.append(["VE", "Ventes", num, ddate.strftime("%Y%m%d"), "445710", "TVA collectée",
                             "", "", d.get("number", ""), ddate.strftime("%Y%m%d"),
                             f"TVA {doc_type_label(typ)} {d.get('number','')}", "0", fec_amount(tva), "", "", "", "", ""])
        for d in sorted(self.documents, key=lambda x: x.get("date", "")):
            if not d.get("validation_state") or d.get("flow") != "purchase":
                continue
            ddate = parse_date(d.get("date"), today())
            if ddate < start or ddate > end:
                continue
            typ = int(d.get("type", 0))
            if typ not in (23, 24):
                continue
            ecriture += 1
            num = f"AC{ecriture:06d}"
            partner = self.partner(d.get("partner_id")) or {}
            sign = -1 if typ == 24 else 1
            total = d["totals"]
            ht = parse_number(total.get("amount_ht")) * sign
            tva = parse_number(total.get("vat")) * sign
            ttc = parse_number(total.get("amount_ttc")) * sign
            rows.append(["AC", "Achats", num, ddate.strftime("%Y%m%d"), "607000", "Achats de marchandises",
                         "", "", d.get("number", ""), ddate.strftime("%Y%m%d"),
                         f"{doc_type_label(typ)} {d.get('number','')}", fec_amount(ht), "0", "", "", "", "", ""])
            if tva:
                rows.append(["AC", "Achats", num, ddate.strftime("%Y%m%d"), "445660", "TVA déductible",
                             "", "", d.get("number", ""), ddate.strftime("%Y%m%d"),
                             f"TVA {doc_type_label(typ)} {d.get('number','')}", fec_amount(tva), "0", "", "", "", "", ""])
            rows.append(["AC", "Achats", num, ddate.strftime("%Y%m%d"), "401000", "Fournisseurs",
                         partner.get("id", ""), partner.get("name", ""), d.get("number", ""),
                         ddate.strftime("%Y%m%d"), f"{doc_type_label(typ)} {d.get('number','')}",
                         "0", fec_amount(ttc), "", "", "", "", ""])
            # Autoliquidation BTP : la TVA n'est pas payée au fournisseur,
            # mais elle doit apparaître en comptabilité. On écrit la TVA
            # déductible au débit et la TVA collectée au crédit, pour le même
            # montant ; le compte fournisseur reste au HT.
            reverse = parse_number(total.get("reverse_charge_vat")) * sign
            if reverse:
                rows.append(["AC", "Achats", num, ddate.strftime("%Y%m%d"), "445660",
                             "TVA déductible sur biens et services",
                             "", "", d.get("number", ""), ddate.strftime("%Y%m%d"),
                             f"TVA autoliquidée {d.get('number','')}",
                             fec_amount(reverse), "0", "", "", "", "", ""])
                rows.append(["AC", "Achats", num, ddate.strftime("%Y%m%d"), "445200",
                             "TVA collectée intracommunautaire / autoliquidation",
                             "", "", d.get("number", ""), ddate.strftime("%Y%m%d"),
                             f"TVA autoliquidée {d.get('number','')}",
                             "0", fec_amount(reverse), "", "", "", "", ""])
        for s in self.data["settlements"]:
            sdate = parse_date(s.get("date"), today())
            if sdate < start or sdate > end or parse_number(s.get("amount")) <= 0:
                continue
            ecriture += 1
            num = f"BQ{ecriture:06d}"
            amount = parse_number(s.get("amount"))
            rows.append(["BQ", "Banque", num, sdate.strftime("%Y%m%d"), "512000", "Banque",
                         "", "", s.get("reference", ""), sdate.strftime("%Y%m%d"),
                         f"Encaissement {s.get('mode','')}", fec_amount(amount), "0", "", "", "", "", ""])
            rows.append(["BQ", "Banque", num, sdate.strftime("%Y%m%d"), "411000", "Clients",
                         "", "", s.get("reference", ""), sdate.strftime("%Y%m%d"),
                         f"Encaissement {s.get('mode','')}", "0", fec_amount(amount), "", "", "", "", ""])
        # IL FecExportOperation.CreateLineHeader / CreateEntryLine :
        # chaque champ est suivi du littéral "|" (ldstr "|"), jamais d'une
        # tabulation. Les dates sont écrites en yyyyMMdd.
        with open(path, "w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh, delimiter="|", lineterminator="\r\n",
                                quoting=csv.QUOTE_MINIMAL)
            writer.writerow(header)
            writer.writerows(rows)
        self.log("Export FEC", f"{len(rows)} écritures - {path}", path)
        self.save()
        return path, len(rows)

    def backup(self):
        folder = os.path.join(data_dir(), "backups")
        os.makedirs(folder, exist_ok=True)
        name = f"dossier-{dt.datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
        target = os.path.join(folder, name)
        with open(target, "w", encoding="utf-8") as fh:
            json.dump(self.data, fh, ensure_ascii=False, indent=1)
        # Les pièces jointes accompagnent la sauvegarde locale dans un dossier
        # voisin du JSON : une restauration les retrouve sans base externe.
        attachments_target = os.path.splitext(target)[0] + ".attachments"
        shutil.rmtree(attachments_target, ignore_errors=True)
        self.export_attachments_to_folder(attachments_target)
        self.log("Sauvegarde", target, target)
        self.save()
        return target

    def backups(self):
        folder = os.path.join(data_dir(), "backups")
        if not os.path.isdir(folder):
            return []
        return sorted((os.path.join(folder, n) for n in os.listdir(folder) if n.endswith(".json")), reverse=True)

    def assistant_answer(self, question):
        q = (question or "").lower()
        k = self.kpis()
        if any(w in q for w in ("chiffre d'affaires", "chiffre d affaires", " ca ", "ca?", "ca ")):
            return (f"Le chiffre d'affaires net HT de l'exercice {k['year']} est de {money(k['ca'])}, "
                    f"soit {'+' if k['delta'] >= 0 else ''}{number_fr(k['delta'])} % par rapport à {k['previous']}. "
                    f"La marge brute représente {money(k['margin'])} ({number_fr(k['margin_rate'])} %).")
        if "impay" in q or "retard" in q or "échéance" in q:
            late = self.open_commitments("customer", late_only=True)
            detail = ", ".join(f"{c['partner_name']} {money(c['remaining'])}" for c in late[:3])
            return f"L'encours client ouvert est de {money(k['unpaid'])}, dont {money(k['late'])} échus. " + (f"Principaux retards : {detail}." if detail else "Aucun retard à signaler.")
        if "marge" in q or "top client" in q or "meilleur" in q:
            top = self.top_clients(5)
            return "Top clients par CA HT : " + ", ".join(f"{x['partner']['name']} ({money(x['value'])})" for x in top) + "."
        if "stock" in q or "seuil" in q or "réappro" in q:
            low = self.low_stock()
            return f"{len(low)} article(s) sont au seuil de réapprovisionnement : " + ", ".join(f"{i['caption']} ({number_fr(i['real_stock'])} en stock)" for i in low[:6]) + "."
        if "devis" in q:
            qs = [d for d in self.documents if d.get("flow") == "sale" and int(d.get("type")) == 1 and not d.get("validation_state")]
            return f"{len(qs)} devis sont en cours pour {money(sum(parse_number(d['totals']['amount_ttc']) for d in qs))} TTC."
        if "facture" in q:
            return f"{k['invoice_count']} facture(s) et avoir(s) validés sur l'exercice, pour un CA net HT de {money(k['ca'])}."
        return (f"Synthèse du dossier : CA net HT {money(k['ca'])} ({k['delta']:+.1f} %), "
                f"marge {money(k['margin'])}, encours {money(k['unpaid'])}, "
                f"{k['quotes']} devis en cours, {k['low']} alerte(s) de stock. "
                "Demandez-moi par exemple : « Quel est mon top 10 clients en marge ? » ou « Liste les factures échues > 30 jours ».")

    # ------------------------------------------------------------------
    # jeu de demonstration
    # ------------------------------------------------------------------
    def _seed(self):
        self._seeding = True
        random.seed(2401)
        data = self._empty()
        self.data = data
        settings = data["settings"]
        settings["exercise_start"] = f"{today().year}-01-01"
        settings["exercise_end"] = f"{today().year}-12-31"

        # partenaires -----------------------------------------------------
        def siren(n):
            return f"{n:09d}"

        customer_specs = [
            ("CLI001", "Maison Lumen", "customer", "12 quai Saint-Vincent", "69001", "Lyon", "contact@maisonlumen.fr", "04 78 22 10 40", 45000, 30, 0),
            ("CLI002", "Nordik Studio", "customer", "8 rue des Tanneurs", "59000", "Lille", "achats@nordik-studio.fr", "03 20 44 18 02", 30000, 45, 0),
            ("CLI003", "Atelier Brique", "customer", "45 rue Sainte-Catherine", "33000", "Bordeaux", "bonjour@atelierbrique.fr", "05 56 31 80 10", 15000, 30, 0),
            ("CLI004", "SAS Verrière", "customer", "3 avenue de la Gare", "35000", "Rennes", "compta@verriere.fr", "02 99 14 62 30", 25000, 30, 2),
            ("CLI005", "Collectif Ardent", "customer", "27 rue de la République", "13002", "Marseille", "hello@collectif-ardent.fr", "04 91 08 44 12", 12000, 30, 0),
            ("CLI006", "Mairie de Vannes", "customer", "1 place de l'Hôtel de Ville", "56000", "Vannes", "facturation@mairie-vannes.fr", "02 97 01 60 00", 60000, 60, 0),
            ("CLI007", "Éditions Rivage", "customer", "14 rue des Carmes", "75005", "Paris", "achats@editions-rivage.fr", "01 42 08 77 10", 20000, 30, 0),
            ("CLI008", "Studio Mistral", "customer", "5 impasse des Lilas", "34000", "Montpellier", "studio@mistral.fr", "04 67 55 02 18", 18000, 30, 1),
        ]
        for i, (code, name, kind, address, zip_code, city, email, phone, allowed, due, state) in enumerate(customer_specs):
            s = siren(812345670 + i)
            siret = make_siret(s)
            p = {
                "id": code, "kind": kind, "name": name, "is_prospect": False,
                "active_state": state, "legal_form": "SARL" if i % 2 else "SAS",
                "siren": s, "siret": siret, "vat_number": vat_from_siren(s), "naf": "3102Z",
                "country": "FR", "address1": address, "address2": "", "zip": zip_code, "city": city,
                "email": email, "phone": phone, "website": "",
                "territoriality": "France", "price_list": "Tarif général" if i % 3 else "Tarif revendeur",
                "discount": 0.0, "financial_discount": 0.0,
                "colleague": ["Camille Morel", "Lucas Bernard", "Inès Perrin"][i % 3],
                "invoicing_customer": "", "settlement_mode": "Virement" if i % 2 else "Prélèvement SEPA",
                "due_days": due, "iban": f"FR763000100794123456789{i:04d}", "bic": "BDFEFRPPCCT",
                "sepa_mandate": f"RUM-2026-{i+1:03d}",
                "allowed_amount": allowed, "reminder_days_1": 5, "reminder_days_2": 5, "reminder_days_3": 5,
                "account": DEFAULT_ACCOUNTS["customer_root"],
                "subsidiary": partner_auxiliary_account("customer", code), "notes": "",
                "contacts": [
                    {"civility": "Mme", "name": "Martin", "first_name": "Claire", "function": "Achats",
                     "email": email, "phone": phone, "mobile": "", "doc_type": "Facture"},
                    {"civility": "M.", "name": "Lefèvre", "first_name": "Hugo", "function": "Comptabilité",
                     "email": f"compta.{code.lower()}@example.fr", "phone": phone, "mobile": "", "doc_type": "Devis"},
                ],
                "delivery_addresses": [
                    {"label": "Siège", "address1": address, "zip": zip_code, "city": city, "country": "FR"},
                ],
                "created": (today() - dt.timedelta(days=500 - i * 20)).isoformat(),
            }
            p["payment_term"] = payment_term_for_partner(p)
            self.partners.append(p)
        supplier_specs = [
            ("FOU001", "Bois & Co", "15 route de la Scierie", "01100", "Oyonnax", "commandes@boisandco.fr", "04 74 12 66 20"),
            ("FOU002", "Tissus Mistral", "9 rue des Teinturiers", "84000", "Avignon", "contact@tissus-mistral.fr", "04 90 14 22 50"),
            ("FOU003", "Quincaillerie Vallée", "62 avenue du Rhône", "74000", "Annecy", "pro@quincaillerie-vallee.fr", "04 50 22 18 70"),
            ("FOU004", "Transports Rhône", "2 zone des Portes", "69800", "Saint-Priest", "planning@transports-rhone.fr", "04 72 90 44 10"),
        ]
        for i, (code, name, address, zip_code, city, email, phone) in enumerate(supplier_specs):
            s = siren(823456780 + i)
            siret = make_siret(s)
            supplier = {
                "id": code, "kind": "supplier", "name": name, "is_prospect": False, "active_state": 0,
                "legal_form": "SARL", "siren": s, "siret": siret, "vat_number": vat_from_siren(s),
                "naf": "4610Z", "country": "FR", "address1": address, "address2": "", "zip": zip_code,
                "city": city, "email": email, "phone": phone, "website": "", "territoriality": "France",
                "price_list": "Achat", "discount": 0, "financial_discount": 0, "colleague": "",
                "settlement_mode": "Virement", "due_days": 45, "iban": f"FR763006610041123456789{i:04d}",
                "bic": "AGRIFRPP", "allowed_amount": 0, "reminder_days_1": 5, "reminder_days_2": 5,
                "reminder_days_3": 5, "account": DEFAULT_ACCOUNTS["supplier_root"],
                "subsidiary": partner_auxiliary_account("supplier", code),
                "notes": "", "contacts": [], "delivery_addresses": [], "created": (today() - dt.timedelta(days=700)).isoformat(),
            }
            supplier["payment_term"] = payment_term_for_partner(supplier)
            self.partners.append(supplier)

        # articles --------------------------------------------------------
        item_specs = [
            ("ART001", "Fauteuil Lumen", "Mobilier", 0, "U", 185.0, 349.0, 20, 24, 8, "182.40", "Fauteuil en frêne huilé, assise textile."),
            ("ART002", "Table Orme massif", "Mobilier", 0, "U", 620.0, 1290.0, 20, 6, 3, "604.00", "Table 220 × 100 cm, plateau orme massif."),
            ("ART003", "Lampe Halo", "Lumière", 0, "U", 48.0, 119.0, 20, 42, 12, "46.50", "Lampe de table, abat-jour lin."),
            ("ART004", "Caisson Nord", "Mobilier", 0, "U", 310.0, 590.0, 20, 3, 5, "298.00", "Caisson suspendu 3 tiroirs."),
            ("ART005", "Banc Sillage", "Mobilier", 0, "U", 440.0, 850.0, 20, 0, 2, "432.00", "Banc 160 cm, piètement acier."),
            ("ART006", "Étagère Rive", "Mobilier", 0, "U", 210.0, 429.0, 20, 11, 4, "205.00", "Étagère murale 5 niveaux."),
            ("ART007", "Coussin Rive", "Textile", 0, "U", 18.0, 45.0, 20, 65, 20, "17.20", "Coussin 45 × 45 cm, laine bouclée."),
            ("ART008", "Service pose & installation", "Services", 1, "HUR", 38.0, 65.0, 20, 0, 0, "0", "Main-d'œuvre atelier et pose sur site."),
            ("ART009", "Livraison France", "Services", 1, "U", 55.0, 90.0, 20, 0, 0, "0", "Livraison et mise en place."),
            ("ART010", "Éco-participation mobilier", "Services", 1, "U", 0.0, 12.5, 20, 0, 0, "0", "Contribution REP mobilier."),
            ("ART011", "Fauteuil Lumen — pack", "Mobilier", 2, "U", 0.0, 420.0, 20, 0, 0, "0", "Nomenclature : fauteuil + coussin."),
            ("ART012", "Table atelier 180", "Mobilier", 0, "U", 410.0, 890.0, 20, 4, 2, "405.00", "Table haute atelier, chêne clair."),
            # Prestations de formation : elles alimentent l'agenda de
            # démonstration et se facturent à l'heure depuis la planification.
            ("ART013", "Formation — Devis & facturation", "Services", 1, "HUR", 0.0, 120.0, 20, 0, 0, "0", "Parcours de 3 heures : construire un devis, le transformer et le facturer sans erreur."),
            ("ART014", "Formation — Excel appliqué à la gestion", "Services", 1, "HUR", 0.0, 95.0, 20, 0, 0, "0", "Tableaux de bord, imports et suivi des échéances dans un tableur."),
            ("ART015", "Accompagnement — Facturation électronique", "Services", 1, "HUR", 0.0, 150.0, 20, 0, 0, "0", "Mise en place de la facturation électronique et des mentions obligatoires."),
            # Matières premières et ouvrage assemblé de démonstration : le coût
            # de l'ouvrage est la somme des matières et de la main d'œuvre, et
            # sa facturation isole la main d'œuvre dans « dont main d'œuvre ».
            ("MAT001", "Plateau chêne massif 180", "Matières premières", 0, "U", 120.0, 0.0, 20, 30, 10, "118.00", "Matière première : plateau chêne massif 180 × 90 cm."),
            ("MAT002", "Piètement acier noir", "Matières premières", 0, "U", 90.0, 0.0, 20, 45, 15, "88.00", "Matière première : piètement acier thermolaqué."),
            ("MAT003", "Vernis mat écologique", "Matières premières", 0, "LTR", 15.0, 0.0, 20, 60, 20, "14.50", "Matière première : vernis mat à faible émission."),
            ("OUV001", "Table atelier 180 — ouvrage", "Mobilier", 3, "U", 225.0, 890.0, 20, 0, 0, "0", "Ouvrage assemblé : plateau chêne, piètement acier, vernis et 4 h de main d'œuvre atelier."),
        ]
        for i, (code, caption, family, typ, unit, pa, pv, vat, stock, seuil, pump, desc) in enumerate(item_specs):
            unece = "HUR" if unit == "HUR" else "U"
            components = []
            labor_hours = labor_rate = labor_amount = 0.0
            if typ == 2:
                components = [{"item_id": "ART001", "qty": 1, "price": 349},
                              {"item_id": "ART007", "qty": 1, "price": 45}]
            elif typ == 3:
                components = [{"item_id": "MAT001", "qty": 1, "price": 120},
                              {"item_id": "MAT002", "qty": 1, "price": 90},
                              {"item_id": "MAT003", "qty": 1, "price": 15}]
                labor_hours, labor_rate = 4.0, 55.0
                labor_amount = 220.0
            materials_cost = round2(sum(parse_number(c["qty"]) * parse_number(c["price"])
                                        for c in components))
            # Même formule que l'IL : frais généraux sur le prix d'achat des
            # matières, puis main d'œuvre locale.
            overhead_amount = round2(materials_cost * 6.0 / 100.0) if typ == 3 else 0.0
            assembly_cost = round2(materials_cost + overhead_amount + labor_amount)
            destination = ("Matière première" if family == "Matières premières"
                           else ("Produit fini" if typ == 3 else "Marchandise"))
            self.items.append({
                "id": code, "caption": caption, "type": typ, "family": family, "subfamily": "",
                "description": desc, "unit": unit, "unece": unece,
                "purchase_price": materials_cost if typ == 3 else pa,
                "conversion": 1.0, "charge_rate": 6.0, "fixed_mode": "Aucun",
                "sale_price_ht": pv, "vat_rate": vat, "manage_stock": typ == 0,
                "allow_negative": False, "storehouse": "Dépôt principal", "location": f"A{i+1}",
                "real_stock": stock, "virtual_stock": stock, "min_stock": max(0, seuil - 1), "max_stock": max(seuil * 4, 20),
                "reorder_level": seuil, "pump": parse_number(pump) or pa, "barcode": f"37600000{i:04d}",
                "packaging": 1, "weight": 12 + i, "volume": 0.2, "ecotax": 12.5 if family == "Mobilier" else 0.0,
                "ecotax_deee": 0.0, "stock_destination": destination,
                "account_sale": DEFAULT_ACCOUNTS["sale_goods"],
                "account_purchase": DEFAULT_ACCOUNTS["purchase_goods"],
                "account_service": DEFAULT_ACCOUNTS["sale_services"],
                "account_purchase_service": DEFAULT_ACCOUNTS["purchase_services"],
                "exclude_discount": False, "exclude_financial": False,
                "suppliers": [{"supplier_id": "FOU001", "ref": f"BC-{code[-3:]}", "price": pa, "main": True}],
                "components": components,
                "labor_mode": "Taux horaire", "labor_hours": labor_hours,
                "labor_rate": labor_rate, "labor_forfait": 0.0, "labor_amount": labor_amount,
                "materials_cost": materials_cost, "overhead_amount": overhead_amount,
                "assembly_cost": assembly_cost,
                "created": (today() - dt.timedelta(days=400 - i * 8)).isoformat(),
            })

        # gammes de produits ---------------------------------------------
        # Trois axes d'options sur un article de base : chaque combinaison
        # devient un article réel, avec son propre stock et son propre prix.
        self.save_range({
            "name": "Fauteuil Lumen — tailles et finitions",
            "base_item_id": "ART001",
            "description": "Gamme de démonstration : taille, couleur et tissu.",
            "options": [
                {"name": "Taille", "values": ["Petit", "Grand"]},
                {"name": "Couleur", "values": ["Naturel", "Noir"]},
                {"name": "Tissu", "values": ["Lin", "Laine"]},
            ],
        })
        demo_range = self.ranges[0] if self.ranges else None
        if demo_range:
            for idx, variant_id in enumerate(demo_range.get("variant_ids", [])):
                variant = self.item(variant_id)
                if variant:
                    variant["real_stock"] = 12 + (idx % 4)
                    variant["virtual_stock"] = variant["real_stock"]

        # sections analytiques de démonstration ---------------------------
        self.analytical_axes.extend([
            {"id": "AXE-ACT", "code": "ACT", "label": "Activité", "kind": "Activité",
             "active": True, "created": dt.datetime.now().isoformat(timespec="seconds")},
            {"id": "AXE-SITE", "code": "SITE", "label": "Site / agence", "kind": "Site",
             "active": True, "created": dt.datetime.now().isoformat(timespec="seconds")},
        ])
        self.analytical_sections.extend([
            {"id": "SEC-AGENCEMENT", "code": "ACT-AGENCEMENT", "label": "Agencement sur mesure",
             "axis_id": "AXE-ACT", "parent_id": "", "active": True, "notes": ""},
            {"id": "SEC-MOBILIER", "code": "ACT-MOBILIER", "label": "Mobilier & objets",
             "axis_id": "AXE-ACT", "parent_id": "", "active": True, "notes": ""},
            {"id": "SEC-LYON", "code": "SITE-LYON", "label": "Atelier de Lyon",
             "axis_id": "AXE-SITE", "parent_id": "", "active": True, "notes": ""},
            {"id": "SEC-PARIS", "code": "SITE-PARIS", "label": "Showroom de Paris",
             "axis_id": "AXE-SITE", "parent_id": "", "active": True, "notes": ""},
        ])
        # Chaque article de démonstration porte une section analytique par
        # défaut : elle est reprise sur les nouvelles lignes de document et
        # rend le lien comptable visible dès la fiche article.
        for it in self.items:
            family = it.get("family", "")
            if family == "Matières premières":
                it["analytical_section_id"] = "SEC-LYON"
            elif family == "Mobilier":
                it["analytical_section_id"] = "SEC-MOBILIER"
            else:
                it["analytical_section_id"] = "SEC-AGENCEMENT"

        # documents de vente ---------------------------------------------
        customers = [p for p in self.partners if p["kind"] == "customer" and p["active_state"] == 0]
        sellable = [it for it in self.items if int(it["type"]) in (0, 1, 2, 3)
                    and it.get("stock_destination") != "Matière première"]
        year = today().year
        # exercice precedent : une facture par mois
        for month in range(1, 13):
            customer = customers[(month - 1) % len(customers)]
            d = self._seed_invoice(customer, dt.date(year - 1, month, min(18, monthrange(year - 1, month)[1])), sellable, month)
        # exercice courant : deux factures par mois jusqu'au mois en cours
        for month in range(1, today().month + 1):
            for k in range(2):
                day = [6, 19][k] if month != today().month else [max(1, today().day - 12), max(1, today().day - 3)][k]
                customer = customers[(month * 3 + k * 2) % len(customers)]
                self._seed_invoice(customer, dt.date(year, month, min(day, monthrange(year, month)[1])), sellable, month + k)
        # devis, commandes et BL
        self._seed_quote(customers[0], sellable, today() - dt.timedelta(days=18), 3, 12)
        self._seed_quote(customers[2], sellable, today() - dt.timedelta(days=7), 1, 8)
        self._seed_quote(customers[4], sellable, today() - dt.timedelta(days=2), 2, 15)
        self._seed_order(customers[1], sellable, today() - dt.timedelta(days=9), 2)
        self._seed_order(customers[5], sellable, today() - dt.timedelta(days=5), 1)
        self._seed_delivery(customers[3], sellable, today() - dt.timedelta(days=4))
        self._seed_delivery(customers[0], sellable, today() - dt.timedelta(days=2))
        # achats
        self._seed_purchases()
        # ventilation analytique de démonstration : factures et achats validés
        demo_sections = ["SEC-AGENCEMENT", "SEC-MOBILIER", "SEC-LYON", "SEC-PARIS"]
        for idx, doc in enumerate(self.documents):
            if int(doc.get("type", 0)) not in (2, 7, 9, 10, 11, 23, 24, 25):
                continue
            section_id = demo_sections[idx % len(demo_sections)]
            doc["analytical_section_id"] = section_id
            for line in doc.get("lines", []):
                line["analytical_section_id"] = section_id
        # historiques d'inventaire : un inventaire initial puis un comptage
        # périodique, sans modifier les quantités du jeu de démonstration.
        start = dt.date(year, 1, 2)
        snapshots = []
        for it in self.items:
            if int(it.get("type", 0)) != 0 or not it.get("manage_stock"):
                continue
            qty = parse_number(it.get("real_stock"))
            snapshots.append({
                "item_id": it["id"], "caption": it.get("caption", ""),
                "old_qty": 0.0, "new_qty": qty, "diff": qty,
                "unit_price": parse_number(it.get("pump")), "value": parse_number(it.get("pump")) * qty,
            })
        for idx, (kind, day) in enumerate((("Initial", start), ("Périodique", dt.date(year, 4, 1)))):
            number = f"INV{idx + 1:0{NUMBER_DIGITS}d}"
            self.data["counters"]["INV"] = idx + 1
            lines = [dict(line) for line in snapshots]
            if kind == "Périodique" and lines:
                lines[0] = dict(lines[0])
                lines[0]["new_qty"] = round(max(0.0, lines[0]["new_qty"] - 1), 3)
                lines[0]["diff"] = -1.0
                lines[0]["value"] = -lines[0]["unit_price"]
            self.data["inventories"].insert(0, {
                "id": number, "number": number, "date": day.isoformat(), "kind": kind,
                "storehouse": "Dépôt principal", "lines": lines,
                "changed": 1 if kind == "Périodique" else len(lines),
                "value": round_amount(sum(parse_number(l.get("value")) for l in lines)),
                "transferred_to_accounting": True, "user": "Administrateur",
                "created": dt.datetime.combine(day, dt.time(18, 0)).isoformat(timespec="seconds"),
            })
        # quelques règlements pour rendre l'echeancier vivant
        for c in list(self.commitments):
            due = parse_date(c.get("due_date"), today())
            if c.get("kind") != "customer" or parse_number(c.get("remaining")) <= 0:
                continue
            if due < today() - dt.timedelta(days=20):
                self.record_payment([c["id"]], parse_number(c["remaining"]), c.get("mode", "Virement"),
                                    date=min(today(), due), bank=self.company.get("bank", ""), save=False)
            elif due < today() + dt.timedelta(days=5) and random.random() < 0.35:
                part = round2(parse_number(c["remaining"]) * 0.4)
                self.record_payment([c["id"]], part, c.get("mode", "Virement"), save=False)
        # Agenda de démonstration : des sessions passées restées à facturer et
        # une semaine en cours déjà bien remplie. Les dates suivent le jour
        # d'ouverture du dossier pour que l'écran Planification soit vivant.
        monday = today() - dt.timedelta(days=today().weekday())
        planning_specs = [
            (-7, "09:00", "12:00", "CLI001", "ART013", "Camille Morel", "Réalisé",
             "Visio", "Session devis & facturation — groupe Maison Lumen", True),
            (-6, "14:00", "16:00", "CLI002", "ART014", "Lucas Bernard", "Réalisé",
             "Présentiel", "Excel appliqué au suivi des échéances", True),
            (0, "09:00", "12:00", "CLI003", "ART013", "Camille Morel", "Confirmé",
             "Visio", "Devis, commande et facture : parcours complet", False),
            (0, "14:00", "16:00", "CLI001", "ART014", "Lucas Bernard", "Réservé",
             "Présentiel", "Tableaux de bord et imports CSV", False),
            (1, "09:30", "12:30", "CLI005", "ART013", "Camille Morel", "Confirmé",
             "Présentiel", "Atelier facturation — salle 2", False),
            (2, "14:00", "16:00", "CLI006", "ART015", "Inès Perrin", "Confirmé",
             "Visio", "Préparation Factur-X et mentions obligatoires", False),
            (3, "09:00", "12:00", "CLI007", "ART014", "Lucas Bernard", "Réservé",
             "Visio", "Suivi des règlements et relances", False),
            (4, "13:30", "16:30", "CLI008", "ART013", "Camille Morel", "Confirmé",
             "Présentiel", "Devis & facturation — niveau 1", False),
            (7, "09:00", "11:00", "CLI001", "ART015", "Inès Perrin", "Réservé",
             "Visio", "Point d'avancement facturation électronique", False),
        ]
        for idx, (offset, start, end, client_id, item_id, colleague, status,
                  mode, notes, past) in enumerate(planning_specs, start=1):
            item = self.item(item_id) or {}
            start_dt = dt.datetime.combine(
                monday + dt.timedelta(days=offset),
                dt.time(int(start[:2]), int(start[3:])))
            end_dt = dt.datetime.combine(
                monday + dt.timedelta(days=offset),
                dt.time(int(end[:2]), int(end[3:])))
            hours = round2((end_dt - start_dt).total_seconds() / 3600.0)
            self.data["planning_slots"].append({
                "id": f"PLN-DEMO-{idx:03d}", "number": f"EVE{idx:05d}",
                "date": start_dt.date().isoformat(), "start": start, "end": end,
                "client_id": client_id, "item_id": item_id, "colleague": colleague,
                "status": status, "event_type": "Formation", "mode": mode,
                "location": ("Lien de visioconférence" if mode == "Visio"
                             else ("Salle 2 — Atelier Horizon" if mode == "Présentiel"
                                   else "")),
                "notes": notes, "quantity": hours,
                "unit_price": parse_number(item.get("sale_price_ht")),
                "hourly_cost": None,
                "net_amount": round8(hours * parse_number(item.get("sale_price_ht"))),
                "cost_amount": None, "predicted_cost": None,
                "to_invoice": bool(past), "invoice_id": "", "invoice_number": "",
                "conflict": False, "conflict_note": "",
                "created": (start_dt - dt.timedelta(days=10)).isoformat(timespec="seconds"),
                "updated": (start_dt - dt.timedelta(days=2)).isoformat(timespec="seconds"),
                "history": [{"date": (start_dt - dt.timedelta(days=10)).isoformat(timespec="seconds"),
                             "user": "Administrateur", "action": "Réservation",
                             "detail": "Créneau de démonstration"}],
            })
        self.data["counters"]["EVE"] = len(planning_specs)
        self.ensure_item_families()
        self.ensure_item_usage()
        self.ensure_colleagues()
        # Deux exemples de documents qualité, pour montrer la mise en forme
        # attendue. Ils restent modifiables et supprimables comme les autres.
        try:
            import qualite
            data["quality_docs"] = qualite.demo_documents(self)
        except Exception:
            data.setdefault("quality_docs", [])
        # Une présentation de démonstration, pour que Présentation s'ouvre sur un
        # vrai diaporama plutôt que sur une bibliothèque vide.
        try:
            import deckcraft
            template = deckcraft.TEMPLATE_BY_NAME.get("Présentation commerciale")
            if template:
                data.setdefault("deckcraft_decks", []).insert(0, deckcraft.new_deck(
                    "Atelier Horizon — présentation commerciale",
                    template["theme"], [dict(slide) for slide in template["slides"]]))
                deckcraft.resolve_deck(data["deckcraft_decks"][0], self)
        except Exception:
            data.setdefault("deckcraft_decks", [])
        self._seeding = False
        return data

    def _seed_invoice(self, customer, date, items, variant):
        choice = [items[(variant * 2) % len(items)], items[(variant * 2 + 3) % len(items)]]
        doc_id = self.new_document(2, customer["id"], date=date, save=False)
        doc = self.doc(doc_id)
        doc["colleague"] = customer.get("colleague", "")
        for idx, it in enumerate(choice):
            qty = [1, 2, 3, 4, 1, 2][(variant + idx) % 6]
            if it["type"] == 1:
                qty = [2, 4, 1][idx % 3]
            self.add_line_to_doc(doc_id, it["id"], qty=qty, save=False)
        if variant % 4 == 0:
            doc["discount_rate"] = 5.0
        if variant % 5 == 0:
            doc["shipping_ht"] = 45.0
        doc["do_not_create_movement"] = True
        # Données de démonstration : la catégorie RFE est renseignée pour que
        # le dossier d'exemple soit complet. Elle suit la nature des articles
        # (bien, service, ou les deux -> « Mixte », extension locale).
        kinds = {int(it.get("type", 0)) for it in choice}
        doc["operation_category"] = (
            "Livraisons de biens" if kinds == {0}
            else "Prestations de services" if kinds == {1}
            else "Mixte")
        self.recalc(doc)
        ok, msg, _ = self.validate_document(doc_id, seed=True)
        if not ok:
            # ne jamais bloquer le jeu de demonstration sur une regle de date
            doc["validation_state"] = 1
            doc["state"] = 2
            if not doc.get("number"):
                self.assign_number(doc, True)
            doc["totals"] = self.recalc(doc)
            self._create_commitment(doc)
        return doc_id

    def _seed_quote(self, customer, items, date, lines, valid_days):
        doc_id = self.new_document(1, customer["id"], date=date, save=False)
        doc = self.doc(doc_id)
        doc["number"] = self.assign_number(doc, final=True)
        for i in range(max(1, lines)):
            it = items[(i * 3) % len(items)]
            self.add_line_to_doc(doc_id, it["id"], qty=1 + (i % 2), save=False)
        valid_days = clamp_quote_validity_days(valid_days)
        doc["validity_days"] = valid_days
        doc["validity_date"] = (date + dt.timedelta(days=valid_days)).isoformat()
        doc["due_date"] = ""
        self.recalc(doc)
        return doc_id

    def _seed_order(self, customer, items, date, lines):
        doc_id = self.new_document(4, customer["id"], date=date, save=False)
        doc = self.doc(doc_id)
        doc["number"] = self.assign_number(doc, final=True)
        for i in range(max(1, lines)):
            it = items[(i * 4 + 1) % len(items)]
            self.add_line_to_doc(doc_id, it["id"], qty=1 + (i % 3), save=False)
        doc["do_not_create_movement"] = True
        self.recalc(doc)
        return doc_id

    def _seed_delivery(self, customer, items, date):
        doc_id = self.new_document(6, customer["id"], date=date, save=False)
        doc = self.doc(doc_id)
        it = items[(date.day) % len(items)]
        self.add_line_to_doc(doc_id, it["id"], qty=2, save=False)
        doc["do_not_create_movement"] = True
        self.recalc(doc)
        self.validate_document(doc_id, seed=True)
        if not doc.get("number"):
            doc["number"] = self.assign_number(doc, final=True)
        return doc_id

    def _seed_purchases(self):
        suppliers = [p for p in self.partners if p["kind"] == "supplier"]
        # commande fournisseur ouverte
        doc_id = self.new_document(21, suppliers[0]["id"], date=today() - dt.timedelta(days=8), save=False)
        doc = self.doc(doc_id)
        doc["number"] = self.assign_number(doc, final=False)
        self.add_line_to_doc(doc_id, "ART001", qty=10, save=False)
        self.add_line_to_doc(doc_id, "ART003", qty=20, save=False)
        doc["do_not_create_movement"] = True
        self.recalc(doc)
        # factures d'achat
        for i, sup in enumerate(suppliers[:3]):
            did = self.new_document(23, sup["id"], date=today() - dt.timedelta(days=30 - i * 9), save=False)
            d = self.doc(did)
            self.add_line_to_doc(did, ["ART002", "ART004", "ART007"][i], qty=2 + i, save=False)
            d["origin_number"] = f"F-{2026}-{100 + i}"
            d["reference"] = d["origin_number"]
            d["ocr_status"] = "Validée"
            d["do_not_create_movement"] = True
            d["due_date"] = (today() - dt.timedelta(days=30 - i * 9) + dt.timedelta(days=45)).isoformat()
            self.recalc(d)
            self.validate_document(did, seed=True)
        # brouillon issu du portail des depenses
        did = self.new_document(23, suppliers[1]["id"], date=today(), save=False)
        d = self.doc(did)
        d["ocr_status"] = "À traiter"
        d["origin_number"] = "FA-2026-0842"
        d["reference"] = "FA-2026-0842"
        d["shipping_ht"] = 38.0
        self.add_line_to_doc(did, "ART007", qty=12, save=False)
        self.recalc(d)
        # demande de prix
        did = self.new_document(20, suppliers[3]["id"], date=today() - dt.timedelta(days=2), save=False)
        self.add_line_to_doc(did, "ART009", qty=1, save=False)
        self.recalc(self.doc(did))
        self.add_history(d, "Import OCR", "Document déposé dans le portail des dépenses")

    # -- Suite Plus : dossiers liés entre les logiciels ---------------------
    def suite_data(self):
        """Bloc « suite » du dossier, toujours complet et réparable."""
        suite = self.data.get("suite")
        if not isinstance(suite, dict):
            suite = {}
            self.data["suite"] = suite
        suite["code"] = suite_plus.normalise_code(suite.get("code"))
        if not isinstance(suite.get("linked"), list):
            suite["linked"] = []
        if not isinstance(suite.get("custom_softwares"), list):
            suite["custom_softwares"] = []
        return suite

    def suite_code(self):
        """Code commun du dossier, créé une seule fois puis stable."""
        suite = self.suite_data()
        code = suite_plus.normalise_code(suite.get("code"))
        if not code:
            code = suite_plus.generate_code(self.company.get("name"))
            suite["code"] = code
            self.log("Code de dossier Suite Plus créé", code)
            self.save()
        else:
            suite["code"] = code
        return code

    def suite_software_options(self):
        """Les logiciels proposés : ceux de la suite, plus les noms libres."""
        options = [dict(row) for row in suite_plus.SOFTWARES]
        known = {row["key"] for row in options}
        for index, name in enumerate(self.suite_data().get("custom_softwares") or []):
            label = str(name or "").strip()
            if not label:
                continue
            key = "custom-" + re.sub(r"[^a-z0-9]+", "-", suite_plus.ascii_text(label).lower()).strip("-")
            if key in known:
                continue
            options.append({"key": key, "label": label, "family": "Logiciel de la suite",
                            "color": "#847C9C", "custom": label})
            known.add(key)
        return options

    def ensure_suite_marker(self):
        """Écrit la carte commune à côté du dossier courant.

        Un dossier de démonstration ou un test sans sauvegarde n'écrit rien :
        la carte ne doit apparaître qu'à côté d'un vrai dossier.
        """
        if self.demo or not self.autosave:
            return False, ""
        code = self.suite_code()
        payload = suite_plus.build_marker(
            code, label=self.company.get("name"), company=self.company.get("name"),
            software_name=APP_NAME, software_key="gestion", dossier_path=self.path)
        try:
            target = suite_plus.write_marker(self.path, payload)
        except OSError:
            return False, ""
        return True, target

    def set_suite_code(self, value, cascade=True):
        """Change le code commun et met à jour les cartes des dossiers liés."""
        code = suite_plus.normalise_code(value)
        if not suite_plus.valid_code(code):
            return False, ("Choisissez un code de 3 à 40 caractères : lettres, "
                           "chiffres et tirets.")
        suite = self.suite_data()
        old = suite_plus.normalise_code(suite.get("code"))
        if code == old:
            return True, f"Le code du dossier reste {code}."
        suite["code"] = code
        updated = 0
        for link in suite["linked"]:
            if not isinstance(link, dict):
                continue
            link["code"] = code
            try:
                self._write_suite_marker(link, code)
                updated += 1
            except (OSError, TypeError):
                pass
        self.log("Code de dossier Suite Plus changé",
                 f"{old or '(aucun)'} → {code} · {updated} carte(s) mise(s) à jour", code)
        self.save()
        try:
            self.ensure_suite_marker()
        except (OSError, TypeError):
            pass
        return True, (f"Code {code} enregistré"
                      + (f" · {updated} dossier(s) lié(s) mis à jour." if updated else "."))

    def _write_suite_marker(self, link, code):
        """Met à jour la carte d'un dossier lié en gardant son identité."""
        path = str(link.get("path") or "")
        if not path or not os.path.exists(path):
            raise OSError("Le dossier lié est introuvable.")
        info = suite_plus.dossier_info(path)
        old = info.get("marker") or {}
        payload = suite_plus.build_marker(
            code,
            label=old.get("label") or self.company.get("name"),
            company=old.get("company") or self.company.get("name"),
            software_name=old.get("software") or suite_plus.software_label(
                link.get("software"), link.get("custom", "")),
            software_key=old.get("software_key") or link.get("software", ""),
            dossier_path=path)
        return suite_plus.write_marker(path, payload)

    def suite_link(self, link_id):
        for link in self.suite_data()["linked"]:
            if isinstance(link, dict) and link.get("id") == link_id:
                return link
        return None

    def link_suite_dossier(self, software_key, path, label="", custom_software="",
                           share_partners=True, adopt_code=False):
        """Lie le dossier courant à un dossier d'un autre logiciel de la suite."""
        software_key = str(software_key or "other")
        custom = str(custom_software or "").strip()
        if software_key.startswith("custom-"):
            custom = custom or suite_plus.software_label(software_key)
            software_key = "other"
        if not suite_plus.is_known_software(software_key):
            software_key = "other"
        if software_key == "other":
            if not custom:
                return False, "Indiquez le nom du logiciel à relier.", None
            suite = self.suite_data()
            known = {str(name).casefold() for name in suite.get("custom_softwares") or []}
            if custom.casefold() not in known:
                suite["custom_softwares"].append(custom)
        path = str(path or "").strip().strip('"')
        if not path:
            return False, "Choisissez le dossier de l'autre logiciel.", None
        path = os.path.abspath(os.path.expanduser(path))
        if not os.path.exists(path):
            return False, "Ce dossier est introuvable. Vérifiez le chemin choisi.", None
        lower = path.replace("\\", "/").lower()
        name = lower.rsplit("/", 1)[-1]
        is_suite_file = (name.endswith(".suite.json")
                         or name == "dossier-suite.json"
                         or ".partage-" in name
                         or (name.startswith("partage-") and name.endswith(".json")))
        if is_suite_file:
            return False, ("Ce fichier est une carte ou un partage de la suite, "
                           "pas un dossier. Choisissez le dossier lui-même."), None
        if suite_plus.same_path(path, self.path):
            return False, "C'est le dossier Gestion Plus en cours : aucun lien nécessaire.", None
        suite = self.suite_data()
        for link in suite["linked"]:
            if isinstance(link, dict) and suite_plus.same_path(link.get("path", ""), path):
                return False, "Ce dossier est déjà lié.", link
        info = suite_plus.dossier_info(path)
        code = self.suite_code()
        marker_code = (info.get("marker") or {}).get("code") or ""
        marker_code = suite_plus.normalise_code(marker_code)
        if marker_code and marker_code != code:
            if not adopt_code:
                return False, (
                    f"Le dossier choisi porte déjà le code {marker_code}. "
                    "Adoptez ce code commun pour relier les deux dossiers, ou "
                    "choisissez un autre dossier."), {
                        "code_conflict": marker_code, "path": path,
                        "label": info.get("label") or os.path.basename(path)}
            ok, message = self.set_suite_code(marker_code, cascade=True)
            if not ok:
                return False, message, None
            code = marker_code
        software_label = suite_plus.software_label(software_key, custom)
        title = str(label or "").strip() or info.get("label") or software_label
        link = {
            "id": suite_plus.new_link_id(),
            "software": software_key,
            "software_label": software_label,
            "custom": custom,
            "label": title,
            "company": info.get("company") or "",
            "path": path,
            "kind": "folder" if info.get("is_dir") else "file",
            "code": code,
            "share_partners": bool(share_partners),
            "linked_at": suite_plus.now_text(),
            "last_sync": "",
            "last_status": "",
            "imported": 0,
            "shared": 0,
            "marker_path": info.get("marker_path") or suite_plus.marker_path(path),
        }
        suite["linked"].append(link)
        self.log("Dossier Suite Plus lié",
                 f"{software_label} · {title} · {path}", link["id"])
        try:
            self.ensure_suite_marker()
        except (OSError, TypeError):
            pass
        self.save()
        ok, message, _ = self.sync_suite_link(link["id"])
        return True, message, link

    def suite_link_rows(self):
        """Les liens avec leur état recalculé à l'instant."""
        current = self.suite_code()
        rows = []
        for link in self.suite_data()["linked"]:
            if not isinstance(link, dict):
                continue
            info = suite_plus.dossier_info(link.get("path", ""))
            status, status_label = suite_plus.link_status(link, info, current)
            rows.append({
                "id": link.get("id", ""),
                "software": link.get("software", "other"),
                "software_label": suite_plus.software_label(
                    link.get("software", "other"), link.get("custom", "")),
                "software_family": suite_plus.software_family(
                    link.get("software", "other"), link.get("custom", "")),
                "label": link.get("label") or info.get("label") or "",
                "company": info.get("company") or link.get("company") or "",
                "path": link.get("path", ""),
                "kind": "folder" if info.get("is_dir") else link.get("kind", "file"),
                "code": current,
                "marker_code": (info.get("marker") or {}).get("code", ""),
                "status": status,
                "status_label": status_label,
                "exists": bool(info.get("exists")),
                "partners": info.get("partners", 0),
                "documents": info.get("documents", 0),
                "projects": info.get("projects", 0),
                "risks": info.get("risks", 0),
                "share_partners": bool(link.get("share_partners", True)),
                "last_sync": link.get("last_sync", ""),
                "last_sync_text": suite_plus.format_datetime(link.get("last_sync", "")),
                "imported": int(link.get("imported") or 0),
                "shared": int(link.get("shared") or 0),
                "linked_at": link.get("linked_at", ""),
                "marker_path": info.get("marker_path") or suite_plus.marker_path(
                    link.get("path", "")),
            })
        order = {row["key"]: index for index, row in enumerate(suite_plus.SOFTWARES)}
        rows.sort(key=lambda row: (order.get(row["software"], 90),
                                   str(row["label"]).casefold()))
        return rows

    def sync_suite_link(self, link_id):
        """Écrit la carte et le partage, puis reprend les fiches absentes."""
        link = self.suite_link(link_id)
        if not link:
            return False, "Ce dossier lié n'existe plus.", None
        path = str(link.get("path") or "")
        info = suite_plus.dossier_info(path)
        if not info.get("exists"):
            link["last_status"] = "missing"
            link["last_sync"] = suite_plus.now_text()
            self.save()
            return False, (f"Le dossier {path} est introuvable. "
                           "Rebranchez le disque ou déliez-le."), None
        code = self.suite_code()
        try:
            self._write_suite_marker(link, code)
        except OSError as exc:
            link["last_status"] = "unreadable"
            self.save()
            return False, f"La carte du dossier n'a pas pu être écrite : {exc}", None
        shared = 0
        added = 0
        skipped = 0
        if link.get("share_partners", True):
            shared_rows = suite_plus.shared_partners(self.partners)
            try:
                suite_plus.write_partage(
                    path, suite_plus.build_partage(code, self.company.get("name"),
                                                   self.partners),
                    software_key="gestion")
                shared = len(shared_rows)
            except OSError:
                shared = 0
            incoming = []
            for partage in suite_plus.read_other_partages(path, code, "gestion"):
                incoming.extend(partage.get("partners") or [])
            if not incoming:
                incoming = suite_plus.read_partners_from_dossier(path)
            additions, skipped = suite_plus.merge_partners(self.partners, incoming)
            for row in additions:
                row["id"] = suite_plus.unique_partner_id(
                    self.partners, link.get("software", ""))
                ok, _msg, _pid = self.save_partner(row)
                if ok:
                    added += 1
        link["code"] = code
        link["company"] = info.get("company") or link.get("company") or ""
        link["last_sync"] = suite_plus.now_text()
        link["last_status"] = "linked"
        link["imported"] = added
        link["shared"] = shared
        self.log("Dossier Suite Plus synchronisé",
                 f"{link.get('software_label', '')} · {link.get('label', '')} · "
                 f"{added} fiche(s) reprise(s), {shared} partagée(s)", link.get("id", ""))
        self.save()
        parts = ["Dossier synchronisé"]
        if added:
            parts.append(f"{added} fiche(s) reprise(s)")
        if shared:
            parts.append(f"{shared} fiche(s) partagée(s)")
        if skipped:
            parts.append(f"{skipped} déjà présente(s)")
        return True, " · ".join(parts) + ".", link

    def sync_all_suite_links(self):
        links = [link.get("id") for link in self.suite_data()["linked"]
                 if isinstance(link, dict) and link.get("id")]
        if not links:
            return False, "Aucun dossier lié pour le moment.", 0
        done = 0
        added = 0
        for link_id in links:
            ok, _message, link = self.sync_suite_link(link_id)
            if ok:
                done += 1
                added += int((link or {}).get("imported") or 0)
        message = f"{done} dossier(s) synchronisé(s)"
        if added:
            message += f" · {added} fiche(s) reprise(s)"
        return done == len(links), message + ".", done

    def unlink_suite_dossier(self, link_id):
        link = self.suite_link(link_id)
        if not link:
            return False, "Ce dossier lié n'existe plus."
        self.suite_data()["linked"] = [
            row for row in self.suite_data()["linked"]
            if not (isinstance(row, dict) and row.get("id") == link_id)]
        self.log("Dossier Suite Plus délié",
                 f"{link.get('software_label', '')} · {link.get('label', '')}",
                 link_id)
        self.save()
        return True, (f"{link.get('label') or 'Le dossier'} n'est plus lié. "
                      "Sa carte et ses fichiers restent intacts sur le disque.")


def create_demo(path=None):
    return Dossier(path=path, demo=True)
