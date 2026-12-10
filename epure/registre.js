const domains = {gedon:"Gestion électronique des documents",rh:"Ressources humaines",budget:"Gestion et prévisions budgétaires"};

const sections = {
  gestion:[["clients","Clients","rh"],["atelier","Pièces commerciales","gestion"],
    ["fournisseurs","Fournisseurs","rh"],["catalogue","Articles et services","stack"],
    ["achats","Documents d’achat","ledger"],["stocks","Stocks et inventaires","stack"],
    ["reglements","Échéances et règlements","ledger"],["conditions-reglement","Conditions de règlement","settings"]],
  compta:[["saisie-compta","Brouillard","ledger"],
    ["journaux","Journaux enregistrés","stack"],["a-nouveaux","Clôture et à-nouveaux","folder"],["etats-financiers","États de synthèse","analytic"],["plan-comptable","Plan comptable","folder"],
    ["banque","Rapprochement bancaire","ledger"],["lettrage","Lettrage des comptes","flag"],
    ["immobilisations","Immobilisations","stack"],["emprunts","Emprunts","ledger"],["declarations","Déclarations","ledger"]],
  projet:[["projets","Projets et tranches","projet"]], planif:[["agenda","Agenda","planif"],["intervenants","Intervenants","rh"]],
  risk:[["atelier","Registre des risques","risk"],["actions","Plan d’actions","flag"]],
};
const app = (id,name,colors,status="available") => ({
  id,name,colors,status,domain:domains[id],navigation:status==="planned" ? [["","Présentation","clock"]] : id==="gedon" ? [["","Vue d’ensemble","grid"],["bibliotheque","Bibliothèque","folder"],
      ["factures-mail","Boîte de réception","ledger"],["ateliers","Ateliers","stack"],["rangement","Paramétrage GED&ON","settings"],
      ["recuperation","Récupération historique","clock"]] :
    [["","Vue d’ensemble","grid"],...(sections[id]||[]),["analytique","Analytique","analytic"]]
});

export const applications = [
  app("planif", "Planif Plus", ["#224E5B","#447D92","#DAEDF0","#F1F8F9","#E5F1F4","#B4DAE4"]),
  app("gestion", "Gestion Plus", ["#243C34","#527B68","#E2E9E1","#F6F7F2","#EEF3ED","#BDE1C6"]),
  app("compta", "Compta Plus", ["#213F65","#4576B2","#E1ECFA","#F4F7FB","#EBF1F8","#B9D2F0"]),
  app("projet", "Projet Plus", ["#604923","#A88044","#F6ECD9","#FAF8F3","#F7F1E6","#EAD0A3"]),
  app("risk", "Risk Plus", ["#49315C","#825D9F","#F1E8F7","#F8F5FA","#F2EBF6","#DCC7E9"]),
  app("gedon", "GED&ON Plus", ["#164E4D","#138A89","#DBEEEB","#F3F9F8","#E8F3F1","#B6DFDB"]),
  app("rh", "RH Plus", ["#693D33","#B56B58","#F2E2DC","#FAF6F4","#F6EDE8","#EABFB2"], "planned"),
  app("budget", "Budget Plus", ["#383C79","#6265B1","#E7E8F7","#F6F6FB","#EEEFF8","#CDCEF0"], "planned"),
];

export const rubriquesGestion = [
  {id:"equipements",label:"Équipements",icon:"panel",detail:"Fiches clients, contrats, garanties et historique des interventions."},
  {id:"mouvements",label:"Journal de stock",icon:"clock",detail:"Entrées, sorties, dépôts et solde après mouvement."},
  {id:"reapprovisionnement",label:"Réapprovisionnement",icon:"stack",detail:"Articles sous le seuil et commandes fournisseurs."},
  {id:"familles",label:"Familles",icon:"folder",detail:"Classement des clients, fournisseurs et articles."},
  {id:"gammes",label:"Gammes et déclinaisons",icon:"stack",detail:"Créer les variantes d’un article selon ses axes et valeurs."},
  {id:"relances",label:"Relances",icon:"flag",detail:"Échéances clients à relancer selon les règles du dossier."},
  {id:"depenses",label:"Dépenses",icon:"ledger",detail:"Lecture des factures fournisseurs et préparation des brouillons."},
  {id:"rapports",label:"Rapports et exports",icon:"analytic",detail:"Indicateurs, palmarès et export des listes."},
  {id:"courriers",label:"Courriers et contrats",icon:"ledger",detail:"Modèles du dossier, génération et téléchargement Word."},
  {id:"journal",label:"Journal d’activité",icon:"clock",detail:"Historique des actions enregistrées dans le dossier."},
  {id:"reglages",label:"Paramètres de gestion",icon:"settings",detail:"Identité de l’entreprise et listes de choix."},
];

const rubrique = (id,label,icon,detail)=>({id,label,icon,detail});

export const rubriques = {
  gestion:[...rubriquesGestion,rubrique("pieces-jointes","Pièces jointes","folder","Ajouter et retrouver les justificatifs rattachés aux tiers.")],
  projet:[
    rubrique("kanban","Kanban","grid","Déplacer les tâches entre les étapes du projet."),
    rubrique("gantt","Diagramme de Gantt","planif","Suivre le calendrier, le responsable et l’avancement des tâches."),
    rubrique("notes-projet","Documents du projet","ledger","Créer des notes et retrouver les documents importés."),
    rubrique("equipe-projet","Équipe du projet","rh","Gérer les membres et les affectations."),
  ],
  risk:[
    rubrique("audit-qualite","Audit qualité","ledger","Évaluer les questions et consigner les constats."),
    rubrique("matrice-risques","Matrice des risques","grid","Consulter les scores et les priorités du registre."),
    rubrique("kanban-risk","Kanban des actions","flag","Suivre les actions de prévention et leurs responsables."),
    rubrique("objectifs-smart","Objectifs SMART","analytic","Décrire les objectifs et suivre leur progression."),
    rubrique("duerp","DUERP","risk","Recenser les unités de travail, les risques et les mesures de prévention."),
  ],
  compta:[
    rubrique("grand-livre","Grand livre","stack","Examiner les mouvements comptabilisés par compte."),
    rubrique("balance-comptable","Balance comptable","analytic","Totaliser les débits, crédits et soldes enregistrés."),
    rubrique("grand-livre-auxiliaire","Grand livre auxiliaire","stack","Consulter les mouvements détaillés par tiers."),
    rubrique("balance-auxiliaire","Balance auxiliaire","analytic","Vérifier le solde de chaque compte auxiliaire."),
    rubrique("revision-comptable","Révision comptable","flag","Ébauche du dossier de travail : cycles, état des contrôles et notes de l’exercice."),
  ],
};

export const rubriquesTitres = {gestion:"Gestion",projet:"Projet",risk:"Risk",compta:"Compta"};

export const widgets = [
  {id:"strategie", title:"Vue stratégique", span:8, height:"standard"},
  {id:"indicateurs", title:"Indicateurs essentiels", span:4, height:"standard"},
  {id:"recent", title:"Données récentes", span:8, height:"standard"},
  {id:"contexte", title:"Panneau contextuel", span:4, height:"standard"},
  {id:"priorites", title:"Mes priorités", span:4, height:"compact"},
  {id:"acces", title:"Accès rapides", span:8, height:"compact"},
];
