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
}

export const MEMBERS: Member[] = [
  { id: "u1", name: "Camille Durand", initials: "CD", role: "Cheffe de projet", color: "#e7d3c2" },
  { id: "u2", name: "Yanis Morel", initials: "YM", role: "Designer produit", color: "#cfe3d4" },
  { id: "u3", name: "Léa Fontaine", initials: "LF", role: "Développeuse", color: "#d8d3f0" },
  { id: "u4", name: "Maxime Roy", initials: "MR", role: "Développeur", color: "#f2d6c1" },
  { id: "u5", name: "Sofia Benali", initials: "SB", role: "Marketing", color: "#f2d7e2" },
  { id: "u6", name: "Noah Petit", initials: "NP", role: "Data", color: "#d5e2f2" },
];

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

export function createSeedState(): WorkspaceState {
  const decks = createSeedDecks();
  return {
    projectName: "Lancement Projet Plus",
    projectDescription:
      "Concevoir, tester et lancer la première version de Projet Plus avec trois équipes pilotes.",
    tasks: seedTasks.map((task) => ({ ...task, deps: [...task.deps] })),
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
  return {
    projectName,
    projectDescription: "Décrivez l'objectif de votre projet en quelques mots.",
    tasks: [],
    pages: [page],
    formulas: [],
    selectedPageId: page.id,
    decks,
    selectedDeckId: decks[0].id,
  };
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
  const pages = source.pages.length ? source.pages : fallback.pages;
  const decks =
    normalizeDecks(source.decks) ?? [createBlankDeck(`Présentation de ${source.projectName}`)];
  return {
    projectName: source.projectName,
    projectDescription: source.projectDescription ?? fallback.projectDescription,
    tasks: source.tasks.map((task) => ({ ...task, deps: task.deps ?? [] })),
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
  };
}

export function uid(prefix: string): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return `${prefix}-${crypto.randomUUID().slice(0, 8)}`;
  }
  return `${prefix}-${Math.random().toString(36).slice(2, 10)}`;
}

export function memberById(id: string): Member {
  return MEMBERS.find((member) => member.id === id) ?? MEMBERS[0];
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
