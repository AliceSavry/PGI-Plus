import {
  createBlankDeck,
  createSeedDecks,
  normalizeDecks,
  type Deck,
} from "./presentation-data";

export type { Deck } from "./presentation-data";

export type TaskStatus = "backlog" | "todo" | "doing" | "done";

export type TaskPriority = "Basse" | "Moyenne" | "Haute" | "Urgente";

export type FormulaFormat = "text" | "currency" | "percent" | "number";

export interface Member {
  id: string;
  name: string;
  initials: string;
  role: string;
  color: string;
  /** Les personnes responsables du projet portent ce repère. */
  lead?: boolean;
  email?: string;
}

/** A WordCraft page, a GridCraft sheet or a DeckCraft presentation attached to a step. */
export type AttachmentKind = "doc" | "grid" | "deck";

export interface Attachment {
  id: string;
  kind: AttachmentKind;
  /** Page id, deck id, or GridCraft sheet name. */
  refId: string;
  title: string;
}

export interface Subtask {
  id: string;
  title: string;
  done: boolean;
}

export interface Task {
  id: string;
  title: string;
  status: TaskStatus;
  priority: TaskPriority;
  assignee: string;
  tag: string;
  start: string;
  end: string;
  progress: number;
  budget: number;
  deps: string[];
  notes: string;
  /** Documents, workbooks and decks attached to this Kanban/Gantt step. */
  attachments?: Attachment[];
  /** Optional Gestion Plus links. */
  clientId?: string;
  productId?: string;
  quoteId?: string;
  updatedAt?: number;
}

/* ---------- Veille & curation ---------- */

export type WatchStatus = "inbox" | "reading" | "kept" | "archived";

export interface WatchFeed {
  id: string;
  name: string;
  url: string;
  category: string;
  color: string;
  createdAt: number;
}

export interface WatchItem {
  id: string;
  feedId: string;
  source: string;
  title: string;
  url: string;
  excerpt: string;
  publishedAt: string;
  tags: string[];
  status: WatchStatus;
  relevance: 1 | 2 | 3;
  notes: string;
  createdAt: number;
}

/* ---------- Gestion Plus: clients, produits, devis ---------- */

export interface Client {
  id: string;
  name: string;
  contact: string;
  email: string;
  phone: string;
  city: string;
  segment: string;
  color: string;
}

export interface Product {
  id: string;
  name: string;
  category: string;
  price: number;
  unit: string;
  description: string;
}

export type QuoteStatus = "brouillon" | "envoyé" | "accepté" | "refusé";

export interface QuoteLine {
  id: string;
  productId: string;
  label: string;
  qty: number;
  unitPrice: number;
  discount: number;
}

export interface Quote {
  id: string;
  number: string;
  clientId: string;
  title: string;
  status: QuoteStatus;
  date: string;
  validUntil: string;
  lines: QuoteLine[];
  notes: string;
}

export interface GridSheet {
  id: string;
  name: string;
  description: string;
}

export interface Page {
  id: string;
  title: string;
  emoji: string;
  html: string;
  updatedAt: number;
}

export interface FormulaField {
  id: string;
  name: string;
  expression: string;
  format: FormulaFormat;
}

export interface WorkspaceState {
  projectName: string;
  projectDescription: string;
  tasks: Task[];
  pages: Page[];
  formulas: FormulaField[];
  selectedPageId: string;
  decks: Deck[];
  selectedDeckId: string;
  watchFeeds: WatchFeed[];
  watchItems: WatchItem[];
  clients: Client[];
  products: Product[];
  quotes: Quote[];
  /** L'équipe et les responsables, propres à chaque projet. */
  members: Member[];
  /** Le référent affiché en tête de projet (id d'un membre). */
  leadId: string;
}

/** Palette des personnes : douce et lisible sur les surfaces claires. */
export const MEMBER_COLORS = [
  "#e7d3c2",
  "#cfe3d4",
  "#d8d3f0",
  "#f2d6c1",
  "#f2d7e2",
  "#d5e2f2",
  "#f4e6b8",
  "#d9e4d0",
  "#ead6ee",
  "#cde7e4",
];

export const DEFAULT_MEMBERS: Member[] = [
  {
    id: "u1",
    name: "Camille Durand",
    initials: "CD",
    role: "Responsable de projet",
    color: "#e7d3c2",
    lead: true,
    email: "camille.durand@exemple.fr",
  },
  {
    id: "u2",
    name: "Yanis Morel",
    initials: "YM",
    role: "Designer produit",
    color: "#cfe3d4",
    email: "yanis.morel@exemple.fr",
  },
  {
    id: "u3",
    name: "Léa Fontaine",
    initials: "LF",
    role: "Développeuse",
    color: "#d8d3f0",
    email: "lea.fontaine@exemple.fr",
  },
  {
    id: "u4",
    name: "Maxime Roy",
    initials: "MR",
    role: "Développeur",
    color: "#f2d6c1",
    email: "maxime.roy@exemple.fr",
  },
  {
    id: "u5",
    name: "Sofia Benali",
    initials: "SB",
    role: "Marketing",
    color: "#f2d7e2",
    email: "sofia.benali@exemple.fr",
  },
  {
    id: "u6",
    name: "Noah Petit",
    initials: "NP",
    role: "Data",
    color: "#d5e2f2",
    email: "noah.petit@exemple.fr",
  },
];

/** @deprecated Kept for older saved snapshots; use the members of the project. */
export const MEMBERS = DEFAULT_MEMBERS;

export const STATUS_META: Record<
  TaskStatus,
  { label: string; color: string; soft: string; order: number }
> = {
  backlog: { label: "Idées", color: "#6F7F91", soft: "#EDF2F7", order: 0 },
  todo: { label: "À faire", color: "#2F6FED", soft: "#EAF1FF", order: 1 },
  doing: { label: "En cours", color: "#F5821F", soft: "#FFF1E2", order: 2 },
  done: { label: "Terminé", color: "#1B9A68", soft: "#E7F7F0", order: 3 },
};

export const PRIORITY_META: Record<TaskPriority, { color: string; soft: string; rank: number }> = {
  Basse: { color: "#6F7F91", soft: "#EDF2F7", rank: 0 },
  Moyenne: { color: "#2F6FED", soft: "#EAF1FF", rank: 1 },
  Haute: { color: "#D96A0B", soft: "#FFF1E2", rank: 2 },
  Urgente: { color: "#D64545", soft: "#FDECEC", rank: 3 },
};

export const TAGS = ["Produit", "Design", "Développement", "Recherche", "Marketing", "Ops"];

export const TAG_COLORS: Record<string, { color: string; soft: string }> = {
  Produit: { color: "#6C5CE7", soft: "#F0EDFF" },
  Design: { color: "#B03A87", soft: "#FBEBF5" },
  Développement: { color: "#2F6FED", soft: "#EAF1FF" },
  Recherche: { color: "#0A7B77", soft: "#E4F5F4" },
  Marketing: { color: "#D96A0B", soft: "#FFF1E2" },
  Ops: { color: "#6F7F91", soft: "#EDF2F7" },
};

/** The workbook tabs of GridCraft, used as attachable documents. */
export const GRID_SHEETS: GridSheet[] = [
  { id: "Tâches", name: "Tâches", description: "Suivi détaillé des tâches, budgets et avancement" },
  { id: "Synthèse", name: "Synthèse", description: "Indicateurs calculés du projet" },
  { id: "Budget", name: "Budget", description: "Coûts, consommé et reste à faire" },
  { id: "Équipe", name: "Équipe", description: "Charge et disponibilité par personne" },
];

export const ATTACHMENT_KIND_META: Record<
  AttachmentKind,
  { label: string; short: string; icon: string; color: string; soft: string }
> = {
  doc: { label: "WordCraft", short: "Document", icon: "doc", color: "#2F6FED", soft: "#EAF1FF" },
  grid: { label: "GridCraft", short: "Tableur", icon: "table", color: "#1B9A68", soft: "#E7F7F0" },
  deck: { label: "DeckCraft", short: "Présentation", icon: "presentation", color: "#B03A87", soft: "#FBEBF5" },
};

export const WATCH_STATUS_META: Record<
  WatchStatus,
  { label: string; color: string; soft: string; order: number }
> = {
  inbox: { label: "À trier", color: "#6F7F91", soft: "#EDF2F7", order: 0 },
  reading: { label: "À qualifier", color: "#F5821F", soft: "#FFF1E2", order: 1 },
  kept: { label: "Retenu", color: "#2F6FED", soft: "#EAF1FF", order: 2 },
  archived: { label: "Archivé", color: "#1B9A68", soft: "#E7F7F0", order: 3 },
};

export const QUOTE_STATUS_META: Record<
  QuoteStatus,
  { label: string; color: string; soft: string }
> = {
  brouillon: { label: "Brouillon", color: "#6F7F91", soft: "#EDF2F7" },
  envoyé: { label: "Envoyé", color: "#F5821F", soft: "#FFF1E2" },
  accepté: { label: "Accepté", color: "#1B9A68", soft: "#E7F7F0" },
  refusé: { label: "Refusé", color: "#D64545", soft: "#FDECEC" },
};

const seedClients: Client[] = [
  {
    id: "c1",
    name: "Atelier Nova",
    contact: "Claire Roussel",
    email: "claire@atelier-nova.fr",
    phone: "01 84 22 10 40",
    city: "Lyon",
    segment: "Agence",
    color: "#d8d3f0",
  },
  {
    id: "c2",
    name: "Groupe Méridian",
    contact: "Thomas Vasseur",
    email: "t.vasseur@meridian.fr",
    phone: "01 44 08 72 15",
    city: "Paris",
    segment: "Grand compte",
    color: "#d5e2f2",
  },
  {
    id: "c3",
    name: "Studio Lumen",
    contact: "Inès Belkacem",
    email: "ines@studio-lumen.fr",
    phone: "05 56 31 88 02",
    city: "Bordeaux",
    segment: "Studio",
    color: "#f2d7e2",
  },
  {
    id: "c4",
    name: "Coopérative Horizon",
    contact: "Pauline Girard",
    email: "p.girard@horizon.coop",
    phone: "02 40 12 55 31",
    city: "Nantes",
    segment: "Coopérative",
    color: "#cfe3d4",
  },
  {
    id: "c5",
    name: "Maison Vertu",
    contact: "Antoine Delmas",
    email: "a.delmas@maisonvertu.fr",
    phone: "04 78 90 12 06",
    city: "Lyon",
    segment: "PME",
    color: "#f2d6c1",
  },
];

const seedProducts: Product[] = [
  {
    id: "pr1",
    name: "Licence Projet Plus — Équipe",
    category: "Logiciel",
    price: 4900,
    unit: "an",
    description: "Jusqu'à 15 utilisateurs, Kanban, Gantt, documents et tableaux.",
  },
  {
    id: "pr2",
    name: "Licence Risk Plus — Équipe",
    category: "Logiciel",
    price: 3600,
    unit: "an",
    description: "Cartographie des risques, plans d'action et suivi des contrôles.",
  },
  {
    id: "pr3",
    name: "Accompagnement au déploiement",
    category: "Service",
    price: 7500,
    unit: "forfait",
    description: "Paramétrage, migration des données et deux ateliers de lancement.",
  },
  {
    id: "pr4",
    name: "Formation Kanban & Gantt",
    category: "Formation",
    price: 1800,
    unit: "session",
    description: "Une journée pour six personnes, supports et exercices inclus.",
  },
  {
    id: "pr5",
    name: "Audit de processus projet",
    category: "Conseil",
    price: 4200,
    unit: "forfait",
    description: "Diagnostic des pratiques, recommandations et feuille de route.",
  },
  {
    id: "pr6",
    name: "Support prioritaire",
    category: "Service",
    price: 1200,
    unit: "an",
    description: "Réponse en quatre heures ouvrées et revue trimestrielle.",
  },
];

const seedQuotes: Quote[] = [
  {
    id: "q1",
    number: "GP-2026-041",
    clientId: "c2",
    title: "Déploiement Projet Plus — 15 utilisateurs",
    status: "accepté",
    date: "2026-11-06",
    validUntil: "2026-12-06",
    notes: "Formation incluse la première semaine de décembre.",
    lines: [
      { id: "ql1", productId: "pr1", label: "Licence Projet Plus — Équipe", qty: 1, unitPrice: 4900, discount: 0 },
      { id: "ql2", productId: "pr3", label: "Accompagnement au déploiement", qty: 1, unitPrice: 7500, discount: 10 },
      { id: "ql3", productId: "pr4", label: "Formation Kanban & Gantt", qty: 2, unitPrice: 1800, discount: 0 },
    ],
  },
  {
    id: "q2",
    number: "GP-2026-042",
    clientId: "c1",
    title: "Projet Plus + Risk Plus pour l'agence",
    status: "envoyé",
    date: "2026-11-19",
    validUntil: "2026-12-19",
    notes: "Deux environnements séparés, facturation annuelle.",
    lines: [
      { id: "ql4", productId: "pr1", label: "Licence Projet Plus — Équipe", qty: 1, unitPrice: 4900, discount: 5 },
      { id: "ql5", productId: "pr2", label: "Licence Risk Plus — Équipe", qty: 1, unitPrice: 3600, discount: 0 },
    ],
  },
  {
    id: "q3",
    number: "GP-2026-043",
    clientId: "c3",
    title: "Audit et formation pour Studio Lumen",
    status: "brouillon",
    date: "2026-11-25",
    validUntil: "2026-12-25",
    notes: "À compléter avec le périmètre des ateliers.",
    lines: [
      { id: "ql6", productId: "pr5", label: "Audit de processus projet", qty: 1, unitPrice: 4200, discount: 0 },
      { id: "ql7", productId: "pr4", label: "Formation Kanban & Gantt", qty: 1, unitPrice: 1800, discount: 15 },
    ],
  },
];

const seedWatchFeeds: WatchFeed[] = [
  {
    id: "wf1",
    name: "Produit & expérience",
    url: "https://hnrss.org/frontpage",
    category: "Produit",
    color: "#2F6FED",
    createdAt: Date.now() - 1000 * 60 * 60 * 72,
  },
  {
    id: "wf2",
    name: "Design & interfaces",
    url: "https://www.smashingmagazine.com/feed/",
    category: "Design",
    color: "#B03A87",
    createdAt: Date.now() - 1000 * 60 * 60 * 60,
  },
  {
    id: "wf3",
    name: "Tech & données",
    url: "https://feeds.arstechnica.com/arstechnica/index",
    category: "Tech",
    color: "#1B9A68",
    createdAt: Date.now() - 1000 * 60 * 60 * 48,
  },
  {
    id: "wf4",
    name: "Méthodes & management",
    url: "https://www.cio.com/feed/",
    category: "Organisation",
    color: "#F5821F",
    createdAt: Date.now() - 1000 * 60 * 60 * 36,
  },
];

const seedWatchItems: WatchItem[] = [
  {
    id: "wi1",
    feedId: "wf1",
    source: "Produit & expérience",
    title: "Les équipes produit réinventent le rituel de revue de projet",
    url: "https://example.com/veille/revue-de-projet",
    excerpt:
      "Des revues courtes, centrées sur les décisions plutôt que sur le statut, réduisent de moitié le temps passé en réunion.",
    publishedAt: "2026-12-03",
    tags: ["Rituels", "Équipe"],
    status: "inbox",
    relevance: 2,
    notes: "",
    createdAt: Date.now() - 1000 * 60 * 50,
  },
  {
    id: "wi2",
    feedId: "wf2",
    source: "Design & interfaces",
    title: "Pourquoi les tableaux de bord chargeables changent la donne",
    url: "https://example.com/veille/tableaux-de-bord",
    excerpt:
      "Afficher l'essentiel d'abord, puis laisser l'utilisateur creuser : une hiérarchie visuelle qui limite la charge mentale.",
    publishedAt: "2026-12-02",
    tags: ["UX", "Dashboard"],
    status: "reading",
    relevance: 3,
    notes: "À tester sur le tableau de bord : regrouper les indicateurs par question.",
    createdAt: Date.now() - 1000 * 60 * 60 * 5,
  },
  {
    id: "wi3",
    feedId: "wf3",
    source: "Tech & données",
    title: "Le calcul côté client revient au centre des outils de gestion",
    url: "https://example.com/veille/calcul-local",
    excerpt:
      "Les applications de travail privilégient des moteurs locaux pour les formules et les agrégats, avec une synchronisation différée.",
    publishedAt: "2026-12-02",
    tags: ["Architecture", "Formules"],
    status: "kept",
    relevance: 3,
    notes: "Valide notre choix de formule locale et d'export JSON.",
    createdAt: Date.now() - 1000 * 60 * 60 * 20,
  },
  {
    id: "wi4",
    feedId: "wf4",
    source: "Méthodes & management",
    title: "Le Gantt n'est pas mort : il a juste besoin de bonnes dépendances",
    url: "https://example.com/veille/gantt-dependances",
    excerpt:
      "Trois règles simples pour rendre une timeline lisible : peu de niveaux, des liens explicites et un chemin critique visible.",
    publishedAt: "2026-12-01",
    tags: ["Gantt", "Planification"],
    status: "reading",
    relevance: 3,
    notes: "Reprendre l'idée du chemin critique dans la vue Gantt.",
    createdAt: Date.now() - 1000 * 60 * 60 * 28,
  },
  {
    id: "wi5",
    feedId: "wf1",
    source: "Produit & expérience",
    title: "Documenter une décision en une page",
    url: "https://example.com/veille/decision-en-une-page",
    excerpt:
      "Un modèle simple : contexte, options, décision, conséquences, prochaine revue. Assez court pour être lu, assez précis pour être retrouvé.",
    publishedAt: "2026-11-30",
    tags: ["Documentation", "Décision"],
    status: "kept",
    relevance: 2,
    notes: "À ajouter aux modèles WordCraft.",
    createdAt: Date.now() - 1000 * 60 * 60 * 40,
  },
  {
    id: "wi6",
    feedId: "wf2",
    source: "Design & interfaces",
    title: "États vides : le moment le plus sous-estimé d'une application",
    url: "https://example.com/veille/etats-vides",
    excerpt:
      "Un bon état vide explique ce qui va apparaître, propose une action et rassure sur la sauvegarde.",
    publishedAt: "2026-11-29",
    tags: ["UX", "Onboarding"],
    status: "archived",
    relevance: 1,
    notes: "Déjà couvert par les écrans « Bien démarrer ».",
    createdAt: Date.now() - 1000 * 60 * 60 * 55,
  },
  {
    id: "wi7",
    feedId: "wf3",
    source: "Tech & données",
    title: "Le RSS résiste : les flux comme source de veille maîtrisée",
    url: "https://example.com/veille/rss",
    excerpt:
      "Face aux algorithmes, les flux RSS offrent une curation choisie, sans bruit ni dépendance à une plateforme.",
    publishedAt: "2026-11-28",
    tags: ["Veille", "RSS"],
    status: "kept",
    relevance: 2,
    notes: "Justifie la promesse du module Veille : la personne choisit ses sources.",
    createdAt: Date.now() - 1000 * 60 * 60 * 70,
  },
  {
    id: "wi8",
    feedId: "wf4",
    source: "Méthodes & management",
    title: "Trois indicateurs suffisent pour piloter un projet",
    url: "https://example.com/veille/trois-indicateurs",
    excerpt:
      "Avancement réel, échéances à risque et charge de l'équipe : le reste est du contexte.",
    publishedAt: "2026-11-27",
    tags: ["Pilotage", "Dashboard"],
    status: "inbox",
    relevance: 2,
    notes: "",
    createdAt: Date.now() - 1000 * 60 * 60 * 80,
  },
];

export const PROJECT_START = "2026-11-02";
export const PROJECT_END = "2026-12-22";

const seedTasks: Task[] = [
  {
    id: "t1",
    title: "Cadrage du projet et objectifs",
    status: "done",
    priority: "Haute",
    assignee: "u1",
    tag: "Produit",
    start: "2026-11-02",
    end: "2026-11-06",
    progress: 100,
    budget: 4200,
    deps: [],
    notes:
      "Périmètre validé avec la direction : Kanban, Gantt, pages, bases de données et graphiques.",
  },
  {
    id: "t2",
    title: "Ateliers besoins utilisateurs",
    status: "done",
    priority: "Moyenne",
    assignee: "u1",
    tag: "Recherche",
    start: "2026-11-04",
    end: "2026-11-10",
    progress: 100,
    budget: 3600,
    deps: ["t1"],
    notes: "12 entretiens, 3 parcours clés identifiés.",
  },
  {
    id: "t3",
    title: "MVP du tableau Kanban",
    status: "done",
    priority: "Haute",
    assignee: "u3",
    tag: "Développement",
    start: "2026-11-09",
    end: "2026-11-18",
    progress: 100,
    budget: 9800,
    deps: ["t1"],
    notes: "Colonnes, glisser-déposer et filtres livrés.",
  },
  {
    id: "t4",
    title: "Design system et composants",
    status: "doing",
    priority: "Haute",
    assignee: "u2",
    tag: "Design",
    start: "2026-11-12",
    end: "2026-11-25",
    progress: 72,
    budget: 8400,
    deps: ["t2"],
    notes: "Tokens de couleur, typographie et états des composants.",
  },
  {
    id: "t5",
    title: "Éditeur de pages et modèles",
    status: "doing",
    priority: "Haute",
    assignee: "u4",
    tag: "Produit",
    start: "2026-11-16",
    end: "2026-11-28",
    progress: 58,
    budget: 11200,
    deps: ["t2"],
    notes: "Édition riche, autosauvegarde et insertion de blocs.",
  },
  {
    id: "t6",
    title: "Base de données et formules",
    status: "doing",
    priority: "Urgente",
    assignee: "u6",
    tag: "Développement",
    start: "2026-11-18",
    end: "2026-12-01",
    progress: 44,
    budget: 12600,
    deps: ["t3"],
    notes: "Colonnes calculées, agrégats et filtres.",
  },
  {
    id: "t7",
    title: "Timeline et antériorités",
    status: "doing",
    priority: "Moyenne",
    assignee: "u3",
    tag: "Produit",
    start: "2026-11-23",
    end: "2026-12-04",
    progress: 26,
    budget: 10400,
    deps: ["t4"],
    notes: "Glisser les barres, gérer les dépendances et le chemin critique.",
  },
  {
    id: "t8",
    title: "Graphiques de suivi de projet",
    status: "todo",
    priority: "Moyenne",
    assignee: "u6",
    tag: "Produit",
    start: "2026-11-26",
    end: "2026-12-08",
    progress: 12,
    budget: 7200,
    deps: ["t6"],
    notes: "Barres, lignes et donut alimentés par la base.",
  },
  {
    id: "t9",
    title: "Tests utilisateurs du pilote",
    status: "todo",
    priority: "Haute",
    assignee: "u1",
    tag: "Recherche",
    start: "2026-12-01",
    end: "2026-12-09",
    progress: 0,
    budget: 5400,
    deps: ["t5", "t6"],
    notes: "8 sessions filmées, grille d'observation partagée.",
  },
  {
    id: "t10",
    title: "Corrections UX prioritaires",
    status: "backlog",
    priority: "Moyenne",
    assignee: "u2",
    tag: "Design",
    start: "2026-12-08",
    end: "2026-12-14",
    progress: 0,
    budget: 6800,
    deps: ["t9"],
    notes: "Traiter les frictions relevées pendant les tests.",
  },
  {
    id: "t11",
    title: "Documentation et centre d'aide",
    status: "backlog",
    priority: "Basse",
    assignee: "u5",
    tag: "Marketing",
    start: "2026-12-03",
    end: "2026-12-11",
    progress: 20,
    budget: 3200,
    deps: ["t5"],
    notes: "Guides courts par usage et FAQ.",
  },
  {
    id: "t12",
    title: "Migration des données clients",
    status: "todo",
    priority: "Haute",
    assignee: "u4",
    tag: "Ops",
    start: "2026-11-30",
    end: "2026-12-07",
    progress: 30,
    budget: 7600,
    deps: ["t1"],
    notes: "Importer les projets et tâches depuis les tableurs existants.",
  },
  {
    id: "t13",
    title: "Formation de l'équipe pilote",
    status: "backlog",
    priority: "Basse",
    assignee: "u5",
    tag: "Ops",
    start: "2026-12-14",
    end: "2026-12-17",
    progress: 0,
    budget: 2600,
    deps: ["t11"],
    notes: "Deux ateliers de 45 minutes et un mémo d'une page.",
  },
  {
    id: "t14",
    title: "Lancement du pilote",
    status: "todo",
    priority: "Urgente",
    assignee: "u1",
    tag: "Produit",
    start: "2026-12-17",
    end: "2026-12-20",
    progress: 0,
    budget: 4800,
    deps: ["t9", "t10", "t12"],
    notes: "Ouverture à trois équipes, suivi quotidien la première semaine.",
  },
  {
    id: "t15",
    title: "Rétrospective et suite",
    status: "backlog",
    priority: "Moyenne",
    assignee: "u1",
    tag: "Produit",
    start: "2026-12-21",
    end: "2026-12-22",
    progress: 0,
    budget: 1800,
    deps: ["t14"],
    notes: "Bilan du pilote, métriques et backlog de la prochaine version.",
  },
];

const seedPages: Page[] = [
  {
    id: "p1",
    title: "Bienvenue dans Projet Plus",
    emoji: "👋",
    updatedAt: Date.now() - 1000 * 60 * 24,
    html: `<h2>Un espace simple pour vos projets</h2>
<p>Projet Plus rassemble vos tableaux, vos plannings, vos pages et vos données au même endroit. Tout se modifie directement dans la page, comme dans un traitement de texte.</p>
<ul>
<li>Commencez par le <strong>tableau Kanban</strong> pour voir ce qui avance.</li>
<li>Ouvrez la <strong>timeline</strong> pour vérifier les dépendances et les échéances.</li>
<li>Utilisez les <strong>formules</strong> de la base de données pour calculer vos coûts.</li>
</ul>
<blockquote>Astuce : sélectionnez du texte pour le mettre en forme. Les modifications sont enregistrées automatiquement.</blockquote>
<h3>Ce que contient cet espace</h3>
<p>Le projet « Lancement Projet Plus » est un exemple complet : 15 tâches, 6 personnes, un budget et un planning réaliste. Modifiez-le librement, ou créez une nouvelle page pour votre propre projet.</p>
<callout>Besoin d'aide ? Ouvrez le menu <strong>?</strong> en bas à droite pour revoir les raccourcis.</callout>
<h3>Prochaines étapes</h3>
<ul class="checklist">
<li data-checked="true">Créer le tableau Kanban</li>
<li data-checked="true">Planifier la timeline</li>
<li data-checked="false">Ajouter les formules de budget</li>
<li data-checked="false">Partager l'espace avec l'équipe</li>
</ul>`,
  },
  {
    id: "p2",
    title: "Roadmap 2026",
    emoji: "🗺️",
    updatedAt: Date.now() - 1000 * 60 * 60 * 5,
    html: `<h2>Roadmap produit</h2>
<p>Une année en trois temps, du socle collaborative aux automatisations avancées.</p>
<h3>T1 — Socle</h3>
<ul>
<li><strong>Pages et documents</strong> avec mise en forme riche</li>
<li><strong>Tableaux Kanban</strong> et vues filtrées</li>
<li>Partage d'un espace et rôles simples</li>
</ul>
<h3>T2 — Pilotage</h3>
<ul>
<li><strong>Timeline Gantt</strong> et gestion des antériorités</li>
<li><strong>Bases de données</strong> et colonnes calculées</li>
<li>Graphiques de suivi et tableaux de bord</li>
</ul>
<h3>T3 — Automatisation</h3>
<ul>
<li>Modèles de projets et duplication</li>
<li>Rappels automatiques et résumés hebdomadaires</li>
<li>Connexions avec les outils de l'équipe</li>
</ul>
<blockquote>Notre cap : un outil qu'on comprend en cinq minutes et qu'on garde pendant cinq ans.</blockquote>`,
  },
  {
    id: "p3",
    title: "Lancement Projet Plus",
    emoji: "🚀",
    updatedAt: Date.now() - 1000 * 60 * 60 * 26,
    html: `<h2>Objectif du lancement</h2>
<p>Ouvrir Projet Plus à trois équipes pilotes avant la fin de l'année, avec un parcours complet : cadrage, planification, exécution et bilan.</p>
<h3>Périmètre du pilote</h3>
<ul class="checklist">
<li data-checked="true">Définir les profils et les rôles</li>
<li data-checked="true">Préparer la migration des données</li>
<li data-checked="false">Former les référents</li>
<li data-checked="false">Mettre en place le suivi hebdomadaire</li>
</ul>
<h3>Indicateurs de réussite</h3>
<p>Une équipe est autonome si elle crée son projet, planifie ses tâches et partage son bilan sans accompagnement.</p>
<table><thead><tr><th>Indicateur</th><th>Cible</th></tr></thead><tbody><tr><td>Projets créés</td><td>12</td></tr><tr><td>Tâches terminées</td><td>70 %</td></tr><tr><td>Satisfaction</td><td>&gt; 8/10</td></tr></tbody></table>
<h3>Risques identifiés</h3>
<ul>
<li>Migration plus longue que prévu sur les gros volumes.</li>
<li>Adoption inégale entre les équipes.</li>
<li>Charge de l'équipe support pendant la première semaine.</li>
</ul>`,
  },
  {
    id: "p4",
    title: "Compte-rendu — réunion du 24 nov.",
    emoji: "📝",
    updatedAt: Date.now() - 1000 * 60 * 60 * 50,
    html: `<h2>Réunion de suivi</h2>
<p><strong>Présents :</strong> Camille, Yanis, Léa, Maxime, Sofia, Noah.</p>
<h3>Décisions</h3>
<ul>
<li>La timeline sera livrée en deux temps : affichage, puis glisser-déposer.</li>
<li>On garde deux formules de démonstration : coût restant et alerte d'avancement.</li>
<li>Les tests utilisateurs sont confirmés la semaine du 1er décembre.</li>
</ul>
<h3>Actions</h3>
<ul class="checklist">
<li data-checked="true">Préparer le prototype de la timeline</li>
<li data-checked="false">Relire le parcours de migration</li>
<li data-checked="false">Envoyer les invitations aux équipes pilotes</li>
</ul>
<blockquote>« On ne rajoute rien avant le pilote. On rend ce qui existe évident à utiliser. »</blockquote>`,
  },
];

const SEED_ATTACHMENTS: Record<string, Attachment[]> = {
  t3: [
    { id: "a1", kind: "doc", refId: "p3", title: "Spécifications du tableau Kanban" },
    { id: "a2", kind: "grid", refId: "Tâches", title: "Tâches — suivi détaillé" },
  ],
  t4: [
    { id: "a3", kind: "doc", refId: "p2", title: "Roadmap 2026" },
    { id: "a4", kind: "deck", refId: "d-main", title: "Lancement Projet Plus" },
  ],
  t5: [
    { id: "a5", kind: "doc", refId: "p4", title: "Compte-rendu — réunion du 24 nov." },
    { id: "a6", kind: "grid", refId: "Synthèse", title: "Synthèse des indicateurs" },
  ],
  t6: [{ id: "a7", kind: "grid", refId: "Budget", title: "Budget prévisionnel" }],
  t7: [{ id: "a8", kind: "doc", refId: "p2", title: "Roadmap 2026" }],
  t9: [{ id: "a9", kind: "doc", refId: "p3", title: "Plan de recette" }],
  t14: [
    { id: "a10", kind: "deck", refId: "d-pitch", title: "Modèle — Pitch en 5 minutes" },
    { id: "a11", kind: "grid", refId: "Équipe", title: "Équipe — charge et rôles" },
  ],
};

const SEED_TASK_LINKS: Record<string, Pick<Task, "clientId" | "productId" | "quoteId">> = {
  t1: { clientId: "c2", productId: "pr1", quoteId: "q1" },
  t3: { clientId: "c2", productId: "pr1", quoteId: "q1" },
  t4: { clientId: "c1", productId: "pr2", quoteId: "q2" },
  t5: { clientId: "c2", productId: "pr3", quoteId: "q1" },
  t6: { clientId: "c1", productId: "pr1", quoteId: "q2" },
  t8: { clientId: "c2", productId: "pr1" },
  t9: { clientId: "c1", productId: "pr4", quoteId: "q2" },
  t12: { clientId: "c3", productId: "pr5", quoteId: "q3" },
  t14: { clientId: "c2", productId: "pr3", quoteId: "q1" },
};

export function createSeedState(): WorkspaceState {
  const decks = createSeedDecks();
  return {
    projectName: "Lancement Projet Plus",
    projectDescription:
      "Concevoir, tester et lancer la première version de Projet Plus avec trois équipes pilotes.",
    tasks: seedTasks.map((task, index) => ({
      ...task,
      deps: [...task.deps],
      attachments: SEED_ATTACHMENTS[task.id] ?? [],
      ...(SEED_TASK_LINKS[task.id] ?? {}),
      updatedAt: Date.now() - index * 1000 * 60 * 47,
    })),
    pages: seedPages.map((page) => ({ ...page })),
    formulas: [
      {
        id: "f1",
        name: "Coût restant",
        expression: "Budget * (1 - Avancement / 100)",
        format: "currency",
      },
      {
        id: "f2",
        name: "Alerte",
        expression:
          'IF(Statut == "Terminé", "OK", IF(Avancement < 40, "À risque", "Sous contrôle"))',
        format: "text",
      },
    ],
    selectedPageId: "p1",
    decks,
    selectedDeckId: decks[0].id,
    watchFeeds: seedWatchFeeds.map((feed) => ({ ...feed })),
    watchItems: seedWatchItems.map((item) => ({ ...item, tags: [...item.tags] })),
    clients: seedClients.map((client) => ({ ...client })),
    products: seedProducts.map((product) => ({ ...product })),
    quotes: seedQuotes.map((quote) => ({
      ...quote,
      lines: quote.lines.map((line) => ({ ...line })),
    })),
    members: DEFAULT_MEMBERS.map((member) => ({ ...member })),
    leadId: DEFAULT_MEMBERS.find((member) => member.lead)?.id ?? DEFAULT_MEMBERS[0].id,
  };
}

export function createBlankState(projectName: string): WorkspaceState {
  const page: Page = {
    id: "p1",
    title: "Bienvenue dans votre projet",
    emoji: "📄",
    updatedAt: Date.now(),
    html: `<h2>Votre nouveau projet</h2>
<p>Ce document est votre espace de travail. Cliquez dans la page et écrivez comme dans un traitement de texte : titres, listes, tableaux et checklists sont disponibles dans la barre d'outils.</p>
<h3>Pour bien démarrer</h3>
<ul class="checklist">
<li data-checked="false">Décrire l'objectif du projet</li>
<li data-checked="false">Créer les premières tâches dans le Kanban</li>
<li data-checked="false">Planifier les dates et les antériorités dans le Gantt</li>
<li data-checked="false">Ajouter un budget et une formule de calcul</li>
</ul>
<blockquote>Tout est enregistré automatiquement sur cet ordinateur. Aucun compte n'est nécessaire.</blockquote>`,
  };
  const decks = [createBlankDeck("Présentation de " + projectName)];
  const firstMember: Member = {
    id: "u1",
    name: "Vous",
    initials: "VO",
    role: "Responsable de projet",
    color: MEMBER_COLORS[0],
    lead: true,
  };
  return {
    projectName,
    projectDescription: "Décrivez l'objectif de votre projet en quelques mots.",
    tasks: [],
    pages: [page],
    formulas: [],
    selectedPageId: page.id,
    decks,
    selectedDeckId: decks[0].id,
    watchFeeds: [],
    watchItems: [],
    clients: [],
    products: [],
    quotes: [],
    members: [firstMember],
    leadId: firstMember.id,
  };
}

export function memberInitials(name: string): string {
  const parts = name
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  if (!parts.length) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

/** Reads a saved team, repairing anything an older file did not write. */
function normalizeMembers(raw: unknown, fallback: Member[]): Member[] {
  if (!Array.isArray(raw) || !raw.length) return fallback.map((member) => ({ ...member }));
  const seen = new Set<string>();
  const members = raw
    .map((entry, index): Member | null => {
      if (!entry || typeof entry !== "object") return null;
      const item = entry as Partial<Member>;
      const name = typeof item.name === "string" ? item.name.trim() : "";
      if (!name) return null;
      let id = typeof item.id === "string" && item.id ? item.id : `u${index + 1}`;
      if (seen.has(id)) id = `${id}-${index}`;
      seen.add(id);
      return {
        id,
        name,
        initials:
          typeof item.initials === "string" && item.initials.trim()
            ? item.initials.trim().slice(0, 3).toUpperCase()
            : memberInitials(name),
        role: typeof item.role === "string" && item.role.trim() ? item.role.trim() : "Membre de l'équipe",
        color:
          typeof item.color === "string" && /^#[0-9a-f]{6}$/i.test(item.color)
            ? item.color
            : MEMBER_COLORS[index % MEMBER_COLORS.length],
        lead: Boolean(item.lead),
        email: typeof item.email === "string" ? item.email : undefined,
      } satisfies Member;
    })
    .filter((member): member is Member => member !== null);
  return members.length ? members : fallback.map((member) => ({ ...member }));
}

/**
 * Accepts a saved or imported workspace and fills in anything an
 * older version did not write (presentations, missing ids…).
 */
export function normalizeWorkspaceState(raw: unknown): WorkspaceState {
  if (!raw || typeof raw !== "object") throw new Error("invalid");
  const source = raw as Partial<WorkspaceState>;
  if (
    typeof source.projectName !== "string" ||
    !Array.isArray(source.tasks) ||
    !Array.isArray(source.pages)
  ) {
    throw new Error("invalid");
  }
  const fallback = createSeedState();
  const members = normalizeMembers(source.members, fallback.members);
  const rawLead =
    typeof source.leadId === "string" && members.some((member) => member.id === source.leadId)
      ? source.leadId
      : members.find((member) => member.lead)?.id ?? members[0].id;
  const firstMemberId = members[0].id;
  const pages = source.pages.length ? source.pages : fallback.pages;
  const decks =
    normalizeDecks(source.decks) ?? [createBlankDeck(`Présentation de ${source.projectName}`)];
  const watchFeeds = Array.isArray(source.watchFeeds) ? source.watchFeeds : [];
  const watchItems = Array.isArray(source.watchItems)
    ? source.watchItems.map((item) => ({
        ...item,
        tags: Array.isArray(item.tags) ? item.tags : [],
        status: item.status ?? "inbox",
        relevance: (item.relevance ?? 1) as 1 | 2 | 3,
        notes: item.notes ?? "",
      }))
    : [];
  const clients = Array.isArray(source.clients) ? source.clients : [];
  const products = Array.isArray(source.products) ? source.products : [];
  const quotes = Array.isArray(source.quotes)
    ? source.quotes.map((quote) => ({
        ...quote,
        lines: Array.isArray(quote.lines) ? quote.lines : [],
      }))
    : [];
  return {
    projectName: source.projectName,
    projectDescription: source.projectDescription ?? fallback.projectDescription,
    tasks: source.tasks.map((task, index) => ({
      ...task,
      assignee: members.some((member) => member.id === task.assignee)
        ? task.assignee
        : firstMemberId,
      deps: task.deps ?? [],
      attachments: Array.isArray(task.attachments) ? task.attachments : [],
      updatedAt: task.updatedAt ?? Date.now() - index * 1000 * 60 * 47,
    })),
    pages,
    formulas: Array.isArray(source.formulas) ? source.formulas : [],
    selectedPageId:
      source.selectedPageId && pages.some((page) => page.id === source.selectedPageId)
        ? source.selectedPageId
        : pages[0].id,
    decks,
    selectedDeckId:
      source.selectedDeckId && decks.some((deck) => deck.id === source.selectedDeckId)
        ? source.selectedDeckId
        : decks[0].id,
    watchFeeds,
    watchItems,
    clients,
    products,
    quotes,
    members,
    leadId: rawLead,
  };
}

export function uid(prefix: string): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return `${prefix}-${crypto.randomUUID().slice(0, 8)}`;
  }
  return `${prefix}-${Math.random().toString(36).slice(2, 10)}`;
}

export function memberById(id: string, members: Member[] = DEFAULT_MEMBERS): Member {
  return members.find((member) => member.id === id) ?? members[0] ?? DEFAULT_MEMBERS[0];
}

export function parseISO(value: string): Date {
  const [year, month, day] = value.split("-").map(Number);
  return new Date(year, (month ?? 1) - 1, day ?? 1);
}

export function toISO(date: Date): string {
  const year = date.getFullYear();
  const month = `${date.getMonth() + 1}`.padStart(2, "0");
  const day = `${date.getDate()}`.padStart(2, "0");
  return `${year}-${month}-${day}`;
}

export function addDays(value: string | Date, days: number): string {
  const date = typeof value === "string" ? parseISO(value) : new Date(value);
  date.setDate(date.getDate() + days);
  return toISO(date);
}

export function daysBetween(a: string, b: string): number {
  const start = parseISO(a).getTime();
  const end = parseISO(b).getTime();
  return Math.round((end - start) / 86_400_000);
}

export function formatShort(value: string): string {
  return new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "short" }).format(
    parseISO(value),
  );
}

export function formatLong(value: string): string {
  return new Intl.DateTimeFormat("fr-FR", {
    day: "numeric",
    month: "long",
    year: "numeric",
  }).format(parseISO(value));
}

export function formatEuro(value: number): string {
  return new Intl.NumberFormat("fr-FR", {
    style: "currency",
    currency: "EUR",
    maximumFractionDigits: 0,
  })
    .format(value)
    /* A full non-breaking space stays legible in the large KPI figures. */
    .replace(/\u202f/g, "\u00a0");
}

export function quoteTotal(quote: Quote): number {
  return quote.lines.reduce(
    (sum, line) => sum + line.qty * line.unitPrice * (1 - line.discount / 100),
    0,
  );
}

export function clientById(clients: Client[], id?: string): Client | undefined {
  return id ? clients.find((client) => client.id === id) : undefined;
}

export function productById(products: Product[], id?: string): Product | undefined {
  return id ? products.find((product) => product.id === id) : undefined;
}

export function quoteById(quotes: Quote[], id?: string): Quote | undefined {
  return id ? quotes.find((quote) => quote.id === id) : undefined;
}

/** "il y a 12 min", used by the dashboard activity feed. */
export function timeAgo(timestamp?: number): string {
  if (!timestamp) return "à l’instant";
  const minutes = Math.max(0, Math.round((Date.now() - timestamp) / 60000));
  if (minutes < 1) return "à l’instant";
  if (minutes < 60) return `il y a ${minutes} min`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `il y a ${hours} h`;
  const days = Math.round(hours / 24);
  return days <= 1 ? "hier" : `il y a ${days} jours`;
}
