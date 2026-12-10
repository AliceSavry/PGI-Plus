/* ============================================================
   DeckCraft-style presentations: slide deck model, themes and
   starter decks. Everything stays local, in the browser.
   Inspired by DeckCraft (github.com/storytold/deckcraft).
   ============================================================ */

import { defaultDiagramLabels } from "./diagrams";

export type SlideLayout =
  | "cover"
  | "title"
  | "bullets"
  | "twoCols"
  | "quote"
  | "section"
  | "metric"
  | "image"
  | "diagram";

export type SlideTransition = "none" | "fade" | "slide" | "zoom";

export interface SlideDiagram {
  type: string;
  labels: string[];
  palette: string;
}

export interface Slide {
  id: string;
  layout: SlideLayout;
  /** Inline HTML (bold, italic, links) — one line. */
  title: string;
  /** Block HTML: <p>, <ul><li>, headings, quotes. */
  body: string;
  /** Plain text: subtitle, second column, author or caption. */
  alt: string;
  notes: string;
  image: string;
  /** Diagram shown by the "diagram" layout. */
  diagram?: SlideDiagram;
  transition: SlideTransition;
  updatedAt: number;
}

export interface Deck {
  id: string;
  title: string;
  theme: string;
  slides: Slide[];
  selectedSlideId: string;
  createdAt: number;
  updatedAt: number;
}

export interface DeckTheme {
  id: string;
  label: string;
  bg: string;
  bgAlt: string;
  surface: string;
  ink: string;
  muted: string;
  accent: string;
  accentSoft: string;
  line: string;
  display: string;
  body: string;
  dark: boolean;
}

export const DECK_THEMES: DeckTheme[] = [
  {
    id: "artcraft",
    label: "ArtCraft",
    bg: "#fff7ee",
    bgAlt: "#ffead6",
    surface: "#ffffff",
    ink: "#2b1a0f",
    muted: "#8b7461",
    accent: "#f26b1d",
    accentSoft: "#ffe2cb",
    line: "#f0ddca",
    display: '"Avenir Next", "Segoe UI", system-ui, sans-serif',
    body: '"Segoe UI", system-ui, sans-serif',
    dark: false,
  },
  {
    id: "minuit",
    label: "Minuit",
    bg: "#101728",
    bgAlt: "#1a2440",
    surface: "#1b2438",
    ink: "#f4f7fd",
    muted: "#9fadc4",
    accent: "#ff9445",
    accentSoft: "#3a2a1e",
    line: "#2a3550",
    display: '"Segoe UI", system-ui, sans-serif',
    body: '"Segoe UI", system-ui, sans-serif',
    dark: true,
  },
  {
    id: "foret",
    label: "Forêt",
    bg: "#0f2f28",
    bgAlt: "#17453a",
    surface: "#123a31",
    ink: "#f1f7f2",
    muted: "#a9c6ba",
    accent: "#e2b45f",
    accentSoft: "#2c4a3f",
    line: "#245045",
    display: 'Georgia, "Times New Roman", serif',
    body: '"Segoe UI", system-ui, sans-serif',
    dark: true,
  },
  {
    id: "ocean",
    label: "Océan",
    bg: "#0b2740",
    bgAlt: "#123a5b",
    surface: "#10314d",
    ink: "#eef7fe",
    muted: "#9fbcd4",
    accent: "#4cc5ff",
    accentSoft: "#1a3d57",
    line: "#1c4768",
    display: '"Segoe UI", system-ui, sans-serif',
    body: '"Segoe UI", system-ui, sans-serif',
    dark: true,
  },
  {
    id: "papier",
    label: "Papier",
    bg: "#f7f1e6",
    bgAlt: "#efe4d2",
    surface: "#fffaf2",
    ink: "#33291f",
    muted: "#8c7c69",
    accent: "#b4572f",
    accentSoft: "#f1dccb",
    line: "#e3d4c0",
    display: 'Georgia, "Times New Roman", serif',
    body: 'Georgia, "Times New Roman", serif',
    dark: false,
  },
  {
    id: "mono",
    label: "Mono",
    bg: "#f2f2ef",
    bgAlt: "#e7e7e2",
    surface: "#ffffff",
    ink: "#161616",
    muted: "#71716c",
    accent: "#161616",
    accentSoft: "#e6e6e1",
    line: "#dcdcd6",
    display: '"Segoe UI", system-ui, sans-serif',
    body: '"Segoe UI", system-ui, sans-serif',
    dark: false,
  },
];

export const SLIDE_LAYOUTS: {
  id: SlideLayout;
  label: string;
  hint: string;
  body: string;
}[] = [
  {
    id: "bullets",
    label: "Titre et puces",
    hint: "Le plus courant",
    body: "<ul><li>Premier point clé</li><li>Deuxième point</li><li>Troisième point</li></ul>",
  },
  {
    id: "cover",
    label: "Couverture",
    hint: "Titre de la présentation",
    body: "",
  },
  { id: "title", label: "Titre seul", hint: "Une idée forte", body: "" },
  {
    id: "twoCols",
    label: "Deux colonnes",
    hint: "Comparer deux idées",
    body: "<ul><li>Point de gauche</li><li>Second point</li></ul>",
  },
  {
    id: "quote",
    label: "Citation",
    hint: "Une phrase à retenir",
    body: "<p>« La phrase qui résume tout. »</p>",
  },
  { id: "section", label: "Section", hint: "Séparer les parties", body: "" },
  {
    id: "metric",
    label: "Chiffre clé",
    hint: "Un indicateur",
    body: "<p>Indicateur mesuré sur le pilote</p>",
  },
  {
    id: "image",
    label: "Image",
    hint: "Capture ou photo",
    body: "",
  },
  {
    id: "diagram",
    label: "Diagramme",
    hint: "Cycle, liste, hiérarchie",
    body: "",
  },
];

export function deckTheme(id: string): DeckTheme {
  return DECK_THEMES.find((theme) => theme.id === id) ?? DECK_THEMES[0];
}

export function defaultSlideDiagram(type = "cycle-basic"): SlideDiagram {
  return {
    type,
    labels: defaultDiagramLabels(type),
    palette: "navy",
  };
}

function newId(prefix: string): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return `${prefix}-${crypto.randomUUID().slice(0, 8)}`;
  }
  return `${prefix}-${Math.random().toString(36).slice(2, 10)}`;
}

export function createSlide(layout: SlideLayout = "bullets", patch: Partial<Slide> = {}): Slide {
  const meta = SLIDE_LAYOUTS.find((item) => item.id === layout) ?? SLIDE_LAYOUTS[0];
  const slide: Slide = {
    id: newId("s"),
    layout,
    title: "",
    body: layout === "twoCols" ? meta.body : layout === "quote" ? meta.body : meta.body,
    alt: "",
    notes: "",
    image: "",
    transition: "fade",
    updatedAt: Date.now(),
    ...patch,
  };
  if (slide.layout === "diagram" && !slide.diagram) {
    slide.diagram = defaultSlideDiagram();
  }
  return slide;
}

export function createBlankDeck(title = "Présentation sans titre"): Deck {
  const slide = createSlide("cover", {
    title: escapeText(title),
    alt: "Sous-titre de votre présentation",
  });
  return {
    id: newId("d"),
    title,
    theme: "artcraft",
    slides: [slide],
    selectedSlideId: slide.id,
    createdAt: Date.now(),
    updatedAt: Date.now(),
  };
}

/* ------------------------------------------------------------
   Text helpers shared by the editor, the importers and the
   PowerPoint / PDF exporters.
   ------------------------------------------------------------ */

export function escapeText(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export function stripHtml(html: string): string {
  if (!html) return "";
  if (typeof document === "undefined") {
    return html
      .replace(/<br\s*\/?>/gi, "\n")
      .replace(/<\/(p|li|h[1-6]|blockquote|tr)>/gi, "\n")
      .replace(/<[^>]+>/g, "")
      .replace(/&nbsp;/g, " ")
      .replace(/&amp;/g, "&")
      .replace(/&lt;/g, "<")
      .replace(/&gt;/g, ">")
      .replace(/&quot;/g, '"')
      .replace(/\n{3,}/g, "\n\n")
      .trim();
  }
  const holder = document.createElement("div");
  holder.innerHTML = html;
  const lines: string[] = [];
  const walk = (node: Node) => {
    if (node.nodeType === Node.TEXT_NODE) {
      lines.push(node.textContent ?? "");
      return;
    }
    if (node.nodeType !== Node.ELEMENT_NODE) return;
    const element = node as HTMLElement;
    const tag = element.tagName.toLowerCase();
    if (tag === "br") {
      lines.push("\n");
      return;
    }
    if (tag === "li") {
      if (lines.length && !lines[lines.length - 1].endsWith("\n")) lines.push("\n");
      lines.push("• ");
      Array.from(element.childNodes).forEach(walk);
      lines.push("\n");
      return;
    }
    Array.from(element.childNodes).forEach(walk);
    if (["p", "h1", "h2", "h3", "h4", "blockquote", "div"].includes(tag)) lines.push("\n");
  };
  Array.from(holder.childNodes).forEach(walk);
  return lines
    .join("")
    .replace(/[ \t]+\n/g, "\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

export function textToHtml(value: string): string {
  return value
    .split(/\n{2,}/)
    .map((block) => `<p>${escapeText(block).replace(/\n/g, "<br>")}</p>`)
    .join("");
}

export function linesToHtml(lines: string[], bullets = true): string {
  const cleaned = lines.map((line) => line.trim()).filter(Boolean);
  if (!cleaned.length) return "";
  if (!bullets) return cleaned.map((line) => `<p>${escapeText(line)}</p>`).join("");
  return `<ul>${cleaned.map((line) => `<li>${escapeText(line)}</li>`).join("")}</ul>`;
}

export function htmlToLines(html: string): string[] {
  return stripHtml(html)
    .split("\n")
    .map((line) => line.replace(/^•\s*/, "").trim())
    .filter(Boolean);
}

export function slideTitleText(slide: Slide): string {
  return stripHtml(slide.title).replace(/\s+/g, " ").trim();
}

export function deckSubtitle(deck: Deck): string {
  const cover = deck.slides[0];
  return cover ? cover.alt.trim() : "";
}

export function deckSlideCountLabel(deck: Deck): string {
  const count = deck.slides.length;
  return `${count} diapositive${count > 1 ? "s" : ""}`;
}

/* ------------------------------------------------------------
   Starter decks: a complete example, plus a short blank canvas.
   ------------------------------------------------------------ */

function slide(
  layout: SlideLayout,
  title: string,
  body = "",
  alt = "",
  notes = "",
): Slide {
  return createSlide(layout, {
    title: title ? escapeText(title) : "",
    body,
    alt,
    notes,
  });
}

export function createSeedDecks(): Deck[] {
  const now = Date.now();
  const mainSlides: Slide[] = [
    slide(
      "cover",
      "Projet Plus",
      "",
      "Concevoir, tester et lancer la première version avec trois équipes pilotes",
      "Présenter en 8 minutes. Poser le contexte, montrer le planning, conclure sur les indicateurs.",
    ),
    slide(
      "section",
      "Le contexte",
      "",
      "Pourquoi ce projet, et ce qu'il change pour les équipes",
      "Changer de partie avec la touche N ou les flèches de la télécommande.",
    ),
    slide(
      "bullets",
      "Le problème",
      "<ul><li>Les projets vivent dans des fichiers séparés.<br></li><li>Le suivi demande trois outils et deux réunions.</li><li>Les décisions ne laissent aucune trace.</li></ul>",
      "",
      "Insister sur le coût du suivi manuel : environ 4 heures par semaine et par chef de projet.",
    ),
    createSlide("diagram", {
      title: escapeText("Notre méthode en six étapes"),
      alt: "Un cycle simple, à adapter avec l'équipe",
      diagram: {
        type: "cycle-basic",
        labels: defaultDiagramLabels("cycle-basic"),
        palette: "navy",
      },
    }),
    slide(
      "twoCols",
      "Notre réponse",
      "<ul><li>Un espace unique : Kanban, Gantt, pages et données.</li><li>Tout se modifie directement, sans formation.</li></ul>",
      "Un seul fichier, sauvegardé localement\nUne interface familière, inspirée des outils bureautiques",
      "Faire le lien avec l'existant : les équipes n'ont pas besoin d'apprendre un nouveau vocabulaire.",
    ),
    slide(
      "metric",
      "8 min",
      "<p>Pour cadrer un projet et partager son planning</p>",
      "Mesuré sur les tests utilisateurs de novembre",
      "Le chiffre vient de 12 entretiens : le temps moyen pour créer un projet complet.",
    ),
    slide(
      "quote",
      "",
      "<p>« On ne rajoute rien avant le pilote. On rend ce qui existe évident à utiliser. »</p>",
      "Camille Durand, cheffe de projet",
      "Laisser un silence après la citation.",
    ),
    slide(
      "image",
      "À quoi ça ressemble",
      "",
      "Le tableau Kanban : une seule vue pour toutes les tâches du projet",
      "Déposer une capture d'écran dans la diapositive avec le bouton Image.",
    ),
    slide(
      "bullets",
      "Prochaines étapes",
      "<ul><li>Former les référents des trois équipes.</li><li>Lancer le pilote le 17 décembre.</li><li>Faire un bilan et décider de la suite.</li></ul>",
      "",
      "Conclure sur une demande claire : valider le pilote et les deux ateliers de formation.",
    ),
  ];

  const main: Deck = {
    id: "d-main",
    title: "Lancement Projet Plus",
    theme: "artcraft",
    slides: mainSlides,
    selectedSlideId: mainSlides[0].id,
    createdAt: now - 1000 * 60 * 60 * 26,
    updatedAt: now - 1000 * 60 * 12,
  };

  const pitchSlides: Slide[] = [
    slide("cover", "Pitch produit", "", "Une présentation à personnaliser en cinq minutes", ""),
    slide(
      "bullets",
      "Le constat",
      "<ul><li>Vos outils sont dispersés.</li><li>Vos décisions se perdent.</li></ul>",
    ),
    slide("metric", "3×", "<p>moins de temps passé à faire le point</p>", "Objectif du pilote"),
    slide("quote", "", "<p>« Simple à prendre en main, solide sur la durée. »</p>", "L'équipe produit"),
  ];
  const pitch: Deck = {
    id: "d-pitch",
    title: "Modèle — Pitch en 5 minutes",
    theme: "minuit",
    slides: pitchSlides,
    selectedSlideId: pitchSlides[0].id,
    createdAt: now - 1000 * 60 * 60 * 80,
    updatedAt: now - 1000 * 60 * 60 * 80,
  };

  return [main, pitch];
}

export function normalizeDecks(value: unknown): Deck[] | null {
  if (!Array.isArray(value)) return null;
  const decks: Deck[] = [];
  for (const raw of value) {
    if (!raw || typeof raw !== "object") continue;
    const deck = raw as Partial<Deck>;
    if (typeof deck.title !== "string" || !Array.isArray(deck.slides)) continue;
    const slides: Slide[] = [];
    for (const item of deck.slides) {
      if (!item || typeof item !== "object") continue;
      const source = item as Partial<Slide>;
      slides.push({
        id: typeof source.id === "string" ? source.id : newId("s"),
        layout: (SLIDE_LAYOUTS.some((layout) => layout.id === source.layout)
          ? source.layout
          : "bullets") as SlideLayout,
        title: typeof source.title === "string" ? source.title : "",
        body: typeof source.body === "string" ? source.body : "",
        alt: typeof source.alt === "string" ? source.alt : "",
        notes: typeof source.notes === "string" ? source.notes : "",
        image: typeof source.image === "string" ? source.image : "",
        diagram:
          source.diagram && typeof source.diagram === "object" && typeof source.diagram.type === "string"
            ? {
                type: source.diagram.type,
                labels:
                  Array.isArray(source.diagram.labels) && source.diagram.labels.every((label) => typeof label === "string")
                    ? (source.diagram.labels as string[])
                    : defaultDiagramLabels(source.diagram.type),
                palette: typeof source.diagram.palette === "string" ? source.diagram.palette : "navy",
              }
            : undefined,
        transition: (["none", "fade", "slide", "zoom"].includes(String(source.transition))
          ? source.transition
          : "fade") as SlideTransition,
        updatedAt: typeof source.updatedAt === "number" ? source.updatedAt : Date.now(),
      });
    }
    if (!slides.length) continue;
    decks.push({
      id: typeof deck.id === "string" ? deck.id : newId("d"),
      title: deck.title || "Présentation sans titre",
      theme: DECK_THEMES.some((theme) => theme.id === deck.theme) ? String(deck.theme) : "artcraft",
      slides,
      selectedSlideId:
        typeof deck.selectedSlideId === "string" &&
        slides.some((item) => item.id === deck.selectedSlideId)
          ? deck.selectedSlideId
          : slides[0].id,
      createdAt: typeof deck.createdAt === "number" ? deck.createdAt : Date.now(),
      updatedAt: typeof deck.updatedAt === "number" ? deck.updatedAt : Date.now(),
    });
  }
  return decks.length ? decks : null;
}
