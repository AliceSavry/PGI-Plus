/* ============================================================
   Diagrammes Projet Plus
   A self-contained SVG diagram library shared by the document
   editor, the workbook and the presentation editor. Inspired by
   the WordCraft "Insérer un diagramme" gallery, extended with
   timelines, trees and multi-step cycles.
   Nothing here touches the DOM: the same output is used on the
   server, in the browser, in saved documents and in print.
   ============================================================ */

export type DiagramCategoryId =
  | "liste"
  | "processus"
  | "cycle"
  | "hierarchie"
  | "relation"
  | "matrice"
  | "pyramide"
  | "chronologie";

export interface DiagramCategory {
  id: DiagramCategoryId;
  label: string;
}

export const DIAGRAM_CATEGORIES: DiagramCategory[] = [
  { id: "liste", label: "Liste" },
  { id: "processus", label: "Processus" },
  { id: "cycle", label: "Cycle" },
  { id: "hierarchie", label: "Hiérarchie" },
  { id: "relation", label: "Relation" },
  { id: "matrice", label: "Matrice" },
  { id: "pyramide", label: "Pyramide" },
  { id: "chronologie", label: "Chronologie" },
];

export interface DiagramPalette {
  id: string;
  label: string;
  solid: string;
  onSolid: string;
  soft: string;
  onSoft: string;
  accent: string;
  line: string;
  ink: string;
  muted: string;
}

export const DIAGRAM_PALETTES: DiagramPalette[] = [
  {
    id: "navy",
    label: "Bleu nuit",
    solid: "#14263d",
    onSolid: "#ffffff",
    soft: "#e8eef6",
    onSoft: "#14263d",
    accent: "#f5821f",
    line: "#b9c6d6",
    ink: "#1d2b3a",
    muted: "#6f7f91",
  },
  {
    id: "ocean",
    label: "Bleu",
    solid: "#1f5c8f",
    onSolid: "#ffffff",
    soft: "#e7f1fb",
    onSoft: "#15364f",
    accent: "#f5821f",
    line: "#bcd4e6",
    ink: "#1d2b3a",
    muted: "#6f7f91",
  },
  {
    id: "orange",
    label: "Orange",
    solid: "#c25a0d",
    onSolid: "#ffffff",
    soft: "#fff0df",
    onSoft: "#6c3306",
    accent: "#14263d",
    line: "#f0cfaa",
    ink: "#1d2b3a",
    muted: "#8a6a4e",
  },
  {
    id: "green",
    label: "Vert",
    solid: "#17694a",
    onSolid: "#ffffff",
    soft: "#e6f5ee",
    onSoft: "#0d3f2c",
    accent: "#e9a400",
    line: "#bfdccd",
    ink: "#1d2b3a",
    muted: "#5f7a6c",
  },
  {
    id: "slate",
    label: "Ardoise",
    solid: "#40566b",
    onSolid: "#ffffff",
    soft: "#edf1f5",
    onSoft: "#253648",
    accent: "#f5821f",
    line: "#c8d3de",
    ink: "#1d2b3a",
    muted: "#6f7f91",
  },
];

export interface DiagramType {
  id: string;
  label: string;
  category: DiagramCategoryId;
  description: string;
  /** Number of editable text labels. */
  slots: number;
  /** Default labels, one per slot. */
  labels: string[];
}

export const DIAGRAM_TYPES: DiagramType[] = [
  {
    id: "list-basic",
    label: "Liste de base",
    category: "liste",
    description: "Affiche des éléments de même importance sous forme de blocs en lignes.",
    slots: 6,
    labels: ["Cadrage", "Conception", "Réalisation", "Tests", "Lancement", "Bilan"],
  },
  {
    id: "list-vertical",
    label: "Liste numérotée",
    category: "liste",
    description: "Un déroulé vertical numéroté, idéal pour des étapes ou des critères.",
    slots: 5,
    labels: ["Objectifs", "Périmètre", "Équipe", "Planning", "Budget"],
  },
  {
    id: "process-basic",
    label: "Processus de base",
    category: "processus",
    description: "Quatre étapes successives reliées dans le sens de lecture.",
    slots: 4,
    labels: ["Préparer", "Concevoir", "Réaliser", "Lancer"],
  },
  {
    id: "process-zigzag",
    label: "Processus en zigzag",
    category: "processus",
    description: "Un parcours en va-et-vient qui montre les allers-retours d'un projet.",
    slots: 4,
    labels: ["Analyser", "Prioriser", "Exécuter", "Mesurer"],
  },
  {
    id: "cycle-basic",
    label: "Cycle de base",
    category: "cycle",
    description: "Six étapes organisées en boucle autour d'un même objectif.",
    slots: 6,
    labels: ["Planifier", "Concevoir", "Produire", "Tester", "Lancer", "Améliorer"],
  },
  {
    id: "cycle-4",
    label: "Cycle à quatre étapes",
    category: "cycle",
    description: "Quatre grandes phases qui tournent autour d'un centre.",
    slots: 4,
    labels: ["Planifier", "Faire", "Vérifier", "Ajuster"],
  },
  {
    id: "hierarchy-basic",
    label: "Hiérarchie",
    category: "hierarchie",
    description: "Un niveau supérieur et trois équipes rattachées.",
    slots: 4,
    labels: ["Projet", "Produit", "Technique", "Design"],
  },
  {
    id: "hierarchy-tree",
    label: "Organigramme",
    category: "hierarchie",
    description: "Une direction, deux pôles et quatre équipes : l'organigramme complet.",
    slots: 7,
    labels: ["Direction", "Pôle produit", "Pôle technique", "Équipe A", "Équipe B", "Équipe C", "Équipe D"],
  },
  {
    id: "pyramid-basic",
    label: "Pyramide de base",
    category: "pyramide",
    description: "Trois niveaux, de la vision à l'exécution.",
    slots: 3,
    labels: ["Vision", "Stratégie", "Exécution"],
  },
  {
    id: "pyramid-4",
    label: "Pyramide à quatre niveaux",
    category: "pyramide",
    description: "Quatre étages pour détailler une stratégie ou une organisation.",
    slots: 4,
    labels: ["Vision", "Objectifs", "Initiatives", "Tâches"],
  },
  {
    id: "matrix-basic",
    label: "Matrice de base",
    category: "matrice",
    description: "Quatre blocs pour classer des idées ou des actions.",
    slots: 4,
    labels: ["Faire d'abord", "Planifier", "Déléguer", "Éliminer"],
  },
  {
    id: "matrix-decision",
    label: "Matrice de décision",
    category: "matrice",
    description: "Deux axes et quatre quadrants pour arbitrer un portefeuille.",
    slots: 4,
    labels: ["Quick win", "Grand projet", "À déléguer", "À abandonner"],
  },
  {
    id: "radial-basic",
    label: "Radial de base",
    category: "relation",
    description: "Un sujet central entouré de ses six composantes.",
    slots: 6,
    labels: ["Produit", "Design", "Tech", "Marketing", "Ventes", "Support"],
  },
  {
    id: "venn-basic",
    label: "Venn de base",
    category: "relation",
    description: "Trois cercles qui se croisent pour montrer ce qui se recoupe.",
    slots: 3,
    labels: ["Équipe", "Clients", "Produit"],
  },
  {
    id: "timeline",
    label: "Chronologie",
    category: "chronologie",
    description: "Quatre jalons posés sur une ligne de temps.",
    slots: 4,
    labels: ["Cadrage", "Pilote", "Déploiement", "Bilan"],
  },
];

export function diagramType(id: string): DiagramType {
  return DIAGRAM_TYPES.find((type) => type.id === id) ?? DIAGRAM_TYPES[0];
}

export function diagramPalette(id: string): DiagramPalette {
  return DIAGRAM_PALETTES.find((palette) => palette.id === id) ?? DIAGRAM_PALETTES[0];
}

export function defaultDiagramLabels(typeId: string): string[] {
  return [...diagramType(typeId).labels];
}

/** Fill a label list to the type's slot count, keeping what the user typed. */
export function fitDiagramLabels(typeId: string, labels: string[]): string[] {
  const type = diagramType(typeId);
  return Array.from({ length: type.slots }, (_, index) => labels[index] ?? type.labels[index] ?? "");
}

/* ------------------------------------------------------------------
   Small SVG helpers
   ------------------------------------------------------------------ */

const FONT = "'Segoe UI', system-ui, -apple-system, sans-serif";

function esc(value: string): string {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;");
}

function trimLabel(value: string, max = 28): string {
  const clean = (value || "").replace(/\s+/g, " ").trim();
  if (clean.length <= max) return clean;
  return `${clean.slice(0, Math.max(0, max - 1)).trimEnd()}…`;
}

function wrap(value: string, maxChars: number, maxLines = 2): string[] {
  const words = (value || "").replace(/\s+/g, " ").trim().split(" ").filter(Boolean);
  if (!words.length) return [""];
  const lines: string[] = [];
  let current = "";
  for (const word of words) {
    const candidate = current ? `${current} ${word}` : word;
    if (candidate.length <= maxChars || !current) {
      current = candidate;
    } else {
      lines.push(current);
      current = word;
      if (lines.length === maxLines - 1) break;
    }
  }
  if (lines.length < maxLines && current) lines.push(current);
  if (!lines.length) lines.push(trimLabel(value, maxChars));
  if (lines.length === maxLines) {
    const consumed = lines.join(" ").split(" ").length;
    if (consumed < words.length) lines[maxLines - 1] = trimLabel(`${lines[maxLines - 1]} …`, maxChars + 2);
  }
  return lines.map((line) => trimLabel(line, maxChars + 1));
}

function text(
  x: number,
  y: number,
  value: string,
  options: {
    size?: number;
    fill: string;
    weight?: number | string;
    anchor?: "start" | "middle" | "end";
    maxChars?: number;
    maxLines?: number;
    lineHeight?: number;
    italic?: boolean;
  },
): string {
  const size = options.size ?? 15;
  const lines = wrap(value, options.maxChars ?? 18, options.maxLines ?? 2);
  const lineHeight = options.lineHeight ?? 1.14;
  const first = y - ((lines.length - 1) * size * lineHeight) / 2;
  const attrs = [
    `fill="${options.fill}"`,
    `font-family="${FONT}"`,
    `font-size="${size}"`,
    `font-weight="${options.weight ?? 600}"`,
    `text-anchor="${options.anchor ?? "middle"}"`,
    options.italic ? 'font-style="italic"' : "",
  ]
    .filter(Boolean)
    .join(" ");
  const spans = lines
    .map(
      (line, index) =>
        `<tspan x="${x}" y="${first + index * size * lineHeight}">${esc(line)}</tspan>`,
    )
    .join("");
  return `<text ${attrs}>${spans}</text>`;
}

function numberBadge(
  cx: number,
  cy: number,
  value: number,
  palette: DiagramPalette,
  size = 18,
): string {
  return `<circle cx="${cx}" cy="${cy}" r="${size / 2}" fill="${palette.accent}"/>${text(
    cx,
    cy + 0.5,
    String(value),
    { size: size * 0.56, fill: "#ffffff", weight: 700, maxChars: 2, maxLines: 1 },
  )}`;
}

function roundRect(
  x: number,
  y: number,
  width: number,
  height: number,
  fill: string,
  stroke?: string,
  radius = 10,
  strokeWidth = 1,
): string {
  return `<rect x="${x}" y="${y}" width="${width}" height="${height}" rx="${radius}" fill="${fill}"${
    stroke ? ` stroke="${stroke}" stroke-width="${strokeWidth}"` : ""
  }/>`;
}

function arrowHead(x: number, y: number, angle: number, color: string, size = 7): string {
  const tipX = x + Math.cos(angle) * size;
  const tipY = y + Math.sin(angle) * size;
  const backX = x - Math.cos(angle) * size * 0.7;
  const backY = y - Math.sin(angle) * size * 0.7;
  const offX = Math.cos(angle + Math.PI / 2) * size * 0.62;
  const offY = Math.sin(angle + Math.PI / 2) * size * 0.62;
  return `<polygon points="${tipX},${tipY} ${backX + offX},${backY + offY} ${
    backX - offX
  },${backY - offY}" fill="${color}"/>`;
}

const SIZE = { w: 720, h: 340 };

/* ------------------------------------------------------------------
   Renderers
   ------------------------------------------------------------------ */

interface RenderOptions {
  /** Thumbnails only draw the structure: no labels, no step numbers. */
  compact?: boolean;
}

function renderListBasic(p: DiagramPalette, labels: string[], compact: boolean): string {
  const cells = [] as string[];
  const xs = [54, 265, 476];
  const ys = [72, 196];
  for (let index = 0; index < 6; index += 1) {
    const x = xs[index % 3];
    const y = ys[Math.floor(index / 3)];
    const solid = index % 2 === 0;
    const fill = solid ? p.solid : p.soft;
    const stroke = solid ? undefined : p.line;
    const ink = solid ? p.onSolid : p.onSoft;
    cells.push(roundRect(x, y, 190, 76, fill, stroke));
    if (!compact) {
      cells.push(numberBadge(x + 25, y + 38, index + 1, p));
      cells.push(
        text(x + 48, y + 38, labels[index] ?? "", {
          size: 15,
          fill: ink,
          weight: 600,
          anchor: "start",
          maxChars: 13,
          maxLines: 2,
        }),
      );
    }
  }
  return cells.join("");
}

function renderListVertical(p: DiagramPalette, labels: string[], compact: boolean): string {
  const parts: string[] = [];
  const startY = 34;
  const height = 46;
  const gap = 12;
  const width = 520;
  const x = (SIZE.w - width) / 2;
  for (let index = 0; index < 5; index += 1) {
    const y = startY + index * (height + gap);
    parts.push(roundRect(x, y, width, height, p.soft, p.line));
    parts.push(`<rect x="${x}" y="${y}" width="7" height="${height}" rx="3.5" fill="${
      index % 2 === 0 ? p.solid : p.accent
    }"/>`);
    if (!compact) {
      parts.push(numberBadge(x + 34, y + height / 2, index + 1, p, 22));
      parts.push(
        text(x + 58, y + height / 2, labels[index] ?? "", {
          size: 15,
          fill: p.onSoft,
          weight: 600,
          anchor: "start",
          maxChars: 38,
          maxLines: 1,
        }),
      );
    }
  }
  return parts.join("");
}

function renderProcessBasic(p: DiagramPalette, labels: string[], compact: boolean): string {
  const parts: string[] = [];
  const width = 150;
  const height = 92;
  const gap = 24;
  const total = 4 * width + 3 * gap;
  const startX = (SIZE.w - total) / 2;
  const y = 124;
  for (let index = 0; index < 4; index += 1) {
    const x = startX + index * (width + gap);
    parts.push(roundRect(x, y, width, height, index % 2 === 0 ? p.solid : p.soft, index % 2 === 0 ? undefined : p.line));
    if (!compact) {
      parts.push(numberBadge(x + 20, y + 18, index + 1, p, 20));
      parts.push(
        text(x + width / 2, y + height / 2 + 8, labels[index] ?? "", {
          size: 15,
          fill: index % 2 === 0 ? p.onSolid : p.onSoft,
          weight: 600,
          maxChars: 14,
          maxLines: 2,
        }),
      );
    }
    if (index < 3) {
      const cx = x + width + gap / 2;
      parts.push(`<path d="M${cx - 7} ${y + height / 2 - 7}l7 7-7 7" fill="none" stroke="${p.accent}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>`);
    }
  }
  return parts.join("");
}

function renderProcessZigzag(p: DiagramPalette, labels: string[], compact: boolean): string {
  const parts: string[] = [];
  const width = 152;
  const height = 76;
  const gap = 22;
  const startX = (SIZE.w - (4 * width + 3 * gap)) / 2;
  const ys = [64, 178, 64, 178];
  for (let index = 0; index < 4; index += 1) {
    const x = startX + index * (width + gap);
    const y = ys[index];
    parts.push(roundRect(x, y, width, height, index % 2 === 0 ? p.solid : p.soft, index % 2 === 0 ? undefined : p.line));
    if (!compact) {
      parts.push(numberBadge(x + 20, y + 18, index + 1, p, 20));
      parts.push(
        text(x + width / 2, y + height / 2 + 7, labels[index] ?? "", {
          size: 14,
          fill: index % 2 === 0 ? p.onSolid : p.onSoft,
          weight: 600,
          maxChars: 14,
          maxLines: 2,
        }),
      );
    }
  }
  for (let index = 0; index < 3; index += 1) {
    const fromX = startX + index * (width + gap) + width;
    const fromY = ys[index] + height / 2;
    const toX = startX + (index + 1) * (width + gap);
    const toY = ys[index + 1] + height / 2;
    const midX = (fromX + toX) / 2;
    parts.push(
      `<path d="M${fromX} ${fromY} H${midX} V${toY} H${toX - 7}" fill="none" stroke="${p.muted}" stroke-width="2" stroke-dasharray="4 4" stroke-linecap="round"/>`,
    );
    parts.push(arrowHead(toX, toY, 0, p.accent, 6));
  }
  return parts.join("");
}

function cyclePoints(count: number, cx: number, cy: number, radius: number, offset = -90) {
  return Array.from({ length: count }, (_, index) => {
    const angle = ((offset + (360 / count) * index) * Math.PI) / 180;
    return { x: cx + radius * Math.cos(angle), y: cy + radius * Math.sin(angle), angle };
  });
}

function cycleArrows(
  count: number,
  cx: number,
  cy: number,
  radius: number,
  p: DiagramPalette,
  offset = -90,
): string {
  const parts: string[] = [];
  for (let index = 0; index < count; index += 1) {
    const angle = ((offset + (360 / count) * index + 180 / count) * Math.PI) / 180;
    const x = cx + radius * Math.cos(angle);
    const y = cy + radius * Math.sin(angle);
    parts.push(arrowHead(x, y, angle + Math.PI / 2, p.accent, count > 4 ? 7 : 9));
  }
  return parts.join("");
}

function renderCycleBasic(p: DiagramPalette, labels: string[], compact: boolean): string {
  const cx = SIZE.w / 2;
  const cy = SIZE.h / 2;
  const radius = 116;
  const points = cyclePoints(6, cx, cy, radius);
  const parts: string[] = [
    `<circle cx="${cx}" cy="${cy}" r="${radius}" fill="none" stroke="${p.line}" stroke-width="1.4" stroke-dasharray="3 7"/>`,
    `<circle cx="${cx}" cy="${cy}" r="48" fill="${p.soft}" stroke="${p.line}" stroke-width="1"/>`,
  ];
  if (!compact) {
    parts.push(text(cx, cy, "Cycle", { size: 15, fill: p.onSoft, weight: 700, maxChars: 10, maxLines: 1 }));
  }
  parts.push(cycleArrows(6, cx, cy, radius, p));
  points.forEach((point, index) => {
    const solid = index % 2 === 0;
    parts.push(
      `<circle cx="${point.x}" cy="${point.y}" r="45" fill="${solid ? p.solid : p.soft}"${
        solid ? "" : ` stroke="${p.line}" stroke-width="1"`
      }/>`,
    );
    if (!compact) {
      parts.push(numberBadge(point.x - 30, point.y - 32, index + 1, p, 19));
      parts.push(
        text(point.x, point.y + 1, labels[index] ?? "", {
          size: 12.5,
          fill: solid ? p.onSolid : p.onSoft,
          weight: 600,
          maxChars: 10,
          maxLines: 2,
        }),
      );
    }
  });
  return parts.join("");
}

function renderCycle4(p: DiagramPalette, labels: string[], compact: boolean): string {
  const cx = SIZE.w / 2;
  const cy = SIZE.h / 2;
  const radius = 122;
  const points = cyclePoints(4, cx, cy, radius);
  const parts: string[] = [
    `<circle cx="${cx}" cy="${cy}" r="${radius}" fill="none" stroke="${p.line}" stroke-width="1.4" stroke-dasharray="3 7"/>`,
    `<circle cx="${cx}" cy="${cy}" r="56" fill="${p.soft}" stroke="${p.line}" stroke-width="1"/>`,
  ];
  if (!compact) {
    parts.push(text(cx, cy, "Projet", { size: 15, fill: p.onSoft, weight: 700, maxChars: 10, maxLines: 1 }));
  }
  parts.push(cycleArrows(4, cx, cy, radius, p));
  points.forEach((point, index) => {
    const solid = index % 2 === 0;
    parts.push(
      `<circle cx="${point.x}" cy="${point.y}" r="58" fill="${solid ? p.solid : p.soft}"${
        solid ? "" : ` stroke="${p.line}" stroke-width="1"`
      }/>`,
    );
    if (!compact) {
      parts.push(numberBadge(point.x - 42, point.y - 44, index + 1, p, 21));
      parts.push(
        text(point.x, point.y + 1, labels[index] ?? "", {
          size: 14,
          fill: solid ? p.onSolid : p.onSoft,
          weight: 600,
          maxChars: 11,
          maxLines: 2,
        }),
      );
    }
  });
  return parts.join("");
}

function renderHierarchyBasic(p: DiagramPalette, labels: string[], compact: boolean): string {
  const parts: string[] = [];
  const cx = SIZE.w / 2;
  parts.push(roundRect(cx - 110, 24, 220, 66, p.solid));
  if (!compact) {
    parts.push(
      text(cx, 57, labels[0] ?? "", {
        size: 16,
        fill: p.onSolid,
        weight: 700,
        maxChars: 18,
        maxLines: 2,
      }),
    );
  }
  const childWidth = 180;
  const gap = 30;
  const total = 3 * childWidth + 2 * gap;
  const startX = (SIZE.w - total) / 2;
  const childY = 176;
  const childXs = [0, 1, 2].map((index) => startX + index * (childWidth + gap));
  parts.push(`<path d="M${cx} 90 V132" stroke="${p.muted}" stroke-width="2"/>`);
  parts.push(`<path d="M${childXs[0] + childWidth / 2} 132 H${childXs[2] + childWidth / 2}" stroke="${p.muted}" stroke-width="2"/>`);
  childXs.forEach((x, index) => {
    parts.push(`<path d="M${x + childWidth / 2} 132 V${childY}" stroke="${p.muted}" stroke-width="2"/>`);
    parts.push(`<circle cx="${x + childWidth / 2}" cy="132" r="3.4" fill="${p.accent}"/>`);
    parts.push(roundRect(x, childY, childWidth, 66, index === 1 ? p.solid : p.soft, index === 1 ? undefined : p.line));
    if (!compact) {
      parts.push(
        text(x + childWidth / 2, childY + 33, labels[index + 1] ?? "", {
          size: 15,
          fill: index === 1 ? p.onSolid : p.onSoft,
          weight: 600,
          maxChars: 16,
          maxLines: 2,
        }),
      );
    }
  });
  return parts.join("");
}

function renderHierarchyTree(p: DiagramPalette, labels: string[], compact: boolean): string {
  const parts: string[] = [];
  const cx = SIZE.w / 2;
  const rootY = 16;
  parts.push(roundRect(cx - 100, rootY, 200, 58, p.solid));
  if (!compact) {
    parts.push(text(cx, rootY + 29, labels[0] ?? "", { size: 15, fill: p.onSolid, weight: 700, maxChars: 20, maxLines: 2 }));
  }
  const midWidth = 176;
  const midXs = [cx - 210, cx + 34];
  const midY = 116;
  parts.push(`<path d="M${cx} ${rootY + 58} V88" stroke="${p.muted}" stroke-width="2"/>`);
  parts.push(`<path d="M${midXs[0] + midWidth / 2} 88 H${midXs[1] + midWidth / 2}" stroke="${p.muted}" stroke-width="2"/>`);
  midXs.forEach((x, index) => {
    parts.push(`<path d="M${x + midWidth / 2} 88 V${midY}" stroke="${p.muted}" stroke-width="2"/>`);
    parts.push(roundRect(x, midY, midWidth, 56, index === 0 ? p.solid : p.soft, index === 1 ? p.line : undefined));
    if (!compact) {
      parts.push(
        text(x + midWidth / 2, midY + 28, labels[index + 1] ?? "", {
          size: 14,
          fill: index === 0 ? p.onSolid : p.onSoft,
          weight: 600,
          maxChars: 18,
          maxLines: 2,
        }),
      );
    }
  });
  const leafWidth = 140;
  const leafGap = 18;
  const leafXs = [0, 1, 2, 3].map(
    (index) => (SIZE.w - (4 * leafWidth + 3 * leafGap)) / 2 + index * (leafWidth + leafGap),
  );
  const leafY = 238;
  const stems = [midXs[0] + midWidth / 2, midXs[1] + midWidth / 2];
  parts.push(`<path d="M${stems[0]} ${midY + 56} V${leafY - 26}" stroke="${p.muted}" stroke-width="2"/>`);
  parts.push(`<path d="M${stems[1]} ${midY + 56} V${leafY - 26}" stroke="${p.muted}" stroke-width="2"/>`);
  parts.push(`<path d="M${leafXs[0] + leafWidth / 2} ${leafY - 26} H${leafXs[3] + leafWidth / 2}" stroke="${p.muted}" stroke-width="2"/>`);
  leafXs.forEach((x, index) => {
    parts.push(`<path d="M${x + leafWidth / 2} ${leafY - 26} V${leafY}" stroke="${p.muted}" stroke-width="2"/>`);
    parts.push(`<circle cx="${x + leafWidth / 2}" cy="${leafY - 26}" r="3" fill="${p.accent}"/>`);
    parts.push(roundRect(x, leafY, leafWidth, 52, p.soft, p.line));
    if (!compact) {
      parts.push(
        text(x + leafWidth / 2, leafY + 26, labels[index + 3] ?? "", {
          size: 13,
          fill: p.onSoft,
          weight: 600,
          maxChars: 15,
          maxLines: 2,
        }),
      );
    }
  });
  return parts.join("");
}

function renderPyramid(
  p: DiagramPalette,
  labels: string[],
  levels: number,
  compact: boolean,
): string {
  const parts: string[] = [];
  const cx = SIZE.w / 2;
  const height = levels === 3 ? 78 : 60;
  const gap = levels === 3 ? 10 : 7;
  const totalHeight = levels * height + (levels - 1) * gap;
  const startY = (SIZE.h - totalHeight) / 2;
  const topWidths: number[] = [];
  const bottomWidths: number[] = [];
  for (let index = 0; index < levels; index += 1) {
    topWidths.push(96 + index * (levels === 3 ? 110 : 92));
    bottomWidths.push(96 + (index + 1) * (levels === 3 ? 110 : 92));
  }
  for (let index = 0; index < levels; index += 1) {
    const y = startY + index * (height + gap);
    const topHalf = topWidths[index] / 2;
    const bottomHalf = bottomWidths[index] / 2;
    const fill = index === 0 ? p.solid : p.soft;
    const stroke = index === 0 ? p.line : p.line;
    parts.push(
      `<path d="M${cx - topHalf} ${y} L${cx + topHalf} ${y} L${cx + bottomHalf} ${
        y + height
      } L${cx - bottomHalf} ${y + height} Z" fill="${fill}" stroke="${stroke}" stroke-width="1"/>`,
    );
    if (!compact) {
      parts.push(
        text(cx, y + height / 2, labels[index] ?? "", {
          size: levels === 3 ? 16 : 14.5,
          fill: index === 0 ? p.onSolid : p.onSoft,
          weight: 600,
          maxChars: levels === 3 ? 22 : 24,
          maxLines: 1,
        }),
      );
    }
  }
  return parts.join("");
}

function renderMatrixBasic(p: DiagramPalette, labels: string[], compact: boolean): string {
  const parts: string[] = [];
  const cellW = 210;
  const cellH = 122;
  const gap = 16;
  const startX = (SIZE.w - (cellW * 2 + gap)) / 2;
  const startY = (SIZE.h - (cellH * 2 + gap)) / 2;
  for (let index = 0; index < 4; index += 1) {
    const col = index % 2;
    const row = Math.floor(index / 2);
    const x = startX + col * (cellW + gap);
    const y = startY + row * (cellH + gap);
    const solid = index === 0 || index === 3;
    parts.push(roundRect(x, y, cellW, cellH, solid ? p.solid : p.soft, solid ? undefined : p.line, 12));
    if (!compact) {
      parts.push(numberBadge(x + 20, y + 20, index + 1, p, 20));
      parts.push(
        text(x + cellW / 2, y + cellH / 2 + 10, labels[index] ?? "", {
          size: 15,
          fill: solid ? p.onSolid : p.onSoft,
          weight: 600,
          maxChars: 18,
          maxLines: 2,
        }),
      );
    }
  }
  return parts.join("");
}

function renderMatrixDecision(p: DiagramPalette, labels: string[], compact: boolean): string {
  const parts: string[] = [];
  const gridX = 196;
  const gridY = 42;
  const cellW = 200;
  const cellH = 126;
  const gap = 10;
  const cells = [
    { x: gridX, y: gridY, fill: p.solid, stroke: undefined as string | undefined },
    { x: gridX + cellW + gap, y: gridY, fill: p.soft, stroke: p.line },
    { x: gridX, y: gridY + cellH + gap, fill: p.soft, stroke: p.line },
    { x: gridX + cellW + gap, y: gridY + cellH + gap, fill: p.solid },
  ];
  cells.forEach((cell, index) => {
    parts.push(roundRect(cell.x, cell.y, cellW, cellH, cell.fill, cell.stroke, 4));
    if (!compact) {
      parts.push(
        text(cell.x + cellW / 2, cell.y + cellH / 2, labels[index] ?? "", {
          size: 15,
          fill: index === 0 || index === 3 ? p.onSolid : p.onSoft,
          weight: 600,
          maxChars: 17,
          maxLines: 2,
        }),
      );
    }
  });
  if (!compact) {
    parts.push(text(gridX + 8, 26, "Impact fort", { size: 11, fill: p.muted, weight: 700, anchor: "start", maxChars: 20, maxLines: 1 }));
    parts.push(text(gridX + 8, 318, "Impact faible", { size: 11, fill: p.muted, weight: 700, anchor: "start", maxChars: 20, maxLines: 1 }));
    parts.push(text(170, gridY + 8, "Effort", { size: 11, fill: p.muted, weight: 700, anchor: "end", maxChars: 10, maxLines: 1 }));
    parts.push(text(170, gridY + 24, "faible", { size: 11, fill: p.muted, weight: 700, anchor: "end", maxChars: 10, maxLines: 1 }));
  }
  return parts.join("");
}

function renderRadialBasic(p: DiagramPalette, labels: string[], compact: boolean): string {
  const cx = SIZE.w / 2;
  const cy = SIZE.h / 2;
  const radius = 128;
  const points = cyclePoints(6, cx, cy, radius);
  const parts: string[] = [];
  points.forEach((point) => {
    parts.push(
      `<line x1="${cx}" y1="${cy}" x2="${point.x}" y2="${point.y}" stroke="${p.line}" stroke-width="2"/>`,
    );
  });
  points.forEach((point, index) => {
    const inset = 0.24;
    const dotX = cx + (point.x - cx) * inset;
    const dotY = cy + (point.y - cy) * inset;
    parts.push(`<circle cx="${dotX}" cy="${dotY}" r="3" fill="${p.accent}"/>`);
    const solid = index % 2 === 0;
    parts.push(
      `<circle cx="${point.x}" cy="${point.y}" r="46" fill="${solid ? p.solid : p.soft}"${
        solid ? "" : ` stroke="${p.line}" stroke-width="1"`
      }/>`,
    );
    if (!compact) {
      parts.push(
        text(point.x, point.y, labels[index] ?? "", {
          size: 12.5,
          fill: solid ? p.onSolid : p.onSoft,
          weight: 600,
          maxChars: 10,
          maxLines: 2,
        }),
      );
    }
  });
  parts.push(`<circle cx="${cx}" cy="${cy}" r="58" fill="${p.solid}"/>`);
  if (!compact) {
    parts.push(text(cx, cy, "Projet", { size: 16, fill: p.onSolid, weight: 700, maxChars: 10, maxLines: 1 }));
  }
  return parts.join("");
}

function renderVennBasic(p: DiagramPalette, labels: string[], compact: boolean): string {
  const parts: string[] = [];
  const circles = [
    { cx: 360, cy: 136, fill: p.solid, opacity: 0.78, labelY: 108, labelX: 360, ink: p.onSolid },
    { cx: 296, cy: 226, fill: p.soft, opacity: 1, labelY: 268, labelX: 254, ink: p.onSoft },
    { cx: 424, cy: 226, fill: p.accent, opacity: 0.72, labelY: 268, labelX: 466, ink: "#ffffff" },
  ];
  circles.forEach((circle) => {
    parts.push(
      `<circle cx="${circle.cx}" cy="${circle.cy}" r="104" fill="${circle.fill}" fill-opacity="${circle.opacity}" stroke="${p.line}" stroke-width="1.2"/>`,
    );
  });
  if (!compact) {
    parts.push(
      text(360, 104, labels[0] ?? "", {
        size: 13.5,
        fill: p.onSolid,
        weight: 600,
        maxChars: 12,
        maxLines: 1,
      }),
    );
    parts.push(
      text(254, 268, labels[1] ?? "", {
        size: 13.5,
        fill: p.onSoft,
        weight: 600,
        maxChars: 12,
        maxLines: 1,
      }),
    );
    parts.push(
      text(466, 268, labels[2] ?? "", {
        size: 13.5,
        fill: "#ffffff",
        weight: 600,
        maxChars: 12,
        maxLines: 1,
      }),
    );
  }
  return parts.join("");
}

function renderTimeline(p: DiagramPalette, labels: string[], compact: boolean): string {
  const parts: string[] = [];
  const y = 168;
  parts.push(`<line x1="52" y1="${y}" x2="660" y2="${y}" stroke="${p.line}" stroke-width="3" stroke-linecap="round"/>`);
  parts.push(arrowHead(668, y, 0, p.accent, 8));
  const xs = [110, 286, 462, 638];
  xs.forEach((x, index) => {
    const above = index % 2 === 0;
    parts.push(
      `<line x1="${x}" y1="${y - (above ? 30 : -30)}" x2="${x}" y2="${y}" stroke="${p.muted}" stroke-width="1.6" stroke-dasharray="3 4"/>`,
    );
    parts.push(`<circle cx="${x}" cy="${y}" r="16" fill="${index % 2 === 0 ? p.solid : p.accent}"/>`);
    if (!compact) {
      parts.push(numberBadge(x, y, index + 1, p, 15));
      parts.push(
        text(x, above ? y - 64 : y + 70, labels[index] ?? "", {
          size: 14,
          fill: p.ink,
          weight: 600,
          maxChars: 14,
          maxLines: 2,
        }),
      );
    }
  });
  return parts.join("");
}

const RENDERERS: Record<string, (p: DiagramPalette, labels: string[], compact: boolean) => string> = {
  "list-basic": renderListBasic,
  "list-vertical": renderListVertical,
  "process-basic": renderProcessBasic,
  "process-zigzag": renderProcessZigzag,
  "cycle-basic": renderCycleBasic,
  "cycle-4": renderCycle4,
  "hierarchy-basic": renderHierarchyBasic,
  "hierarchy-tree": renderHierarchyTree,
  "pyramid-basic": (p, labels, compact) => renderPyramid(p, labels, 3, compact),
  "pyramid-4": (p, labels, compact) => renderPyramid(p, labels, 4, compact),
  "matrix-basic": renderMatrixBasic,
  "matrix-decision": renderMatrixDecision,
  "radial-basic": renderRadialBasic,
  "venn-basic": renderVennBasic,
  timeline: renderTimeline,
};

export interface RenderDiagramOptions extends RenderOptions {
  palette?: string;
  /** Accessible description; defaults to the diagram type label. */
  ariaLabel?: string;
}

/** The complete, self-contained SVG markup for a diagram. */
export function renderDiagramSvg(
  typeId: string,
  labels: string[],
  paletteId = "navy",
  options: RenderDiagramOptions = {},
): string {
  const type = diagramType(typeId);
  const palette = diagramPalette(paletteId);
  const safeLabels = fitDiagramLabels(type.id, labels);
  const renderer = RENDERERS[type.id] ?? renderListBasic;
  const compact = Boolean(options.compact);
  const inner = renderer(palette, safeLabels, compact);
  const label = options.ariaLabel ?? `Diagramme : ${type.label}`;
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${SIZE.w} ${SIZE.h}" width="${SIZE.w}" height="${SIZE.h}" role="img" aria-label="${esc(label)}" style="display:block;width:100%;height:auto">${inner}</svg>`;
}

/* ------------------------------------------------------------------
   Helpers used by the three editors to persist and reopen a diagram
   ------------------------------------------------------------------ */

export function encodeDiagramLabels(labels: string[]): string {
  return labels.map((label) => encodeURIComponent(label)).join("|");
}

export function decodeDiagramLabels(value: string | null | undefined): string[] {
  if (!value) return [];
  return value
    .split("|")
    .map((part) => {
      try {
        return decodeURIComponent(part);
      } catch {
        return part;
      }
    })
    .filter((part, index, all) => part.length > 0 || all.length === 1);
}

/**
 * Markup inserted into a text document. The figure is atomic
 * (contenteditable=false) so the SVG can't be broken by typing, and
 * carries everything needed to reopen it in the diagram dialog.
 */
export function buildDiagramFigure(
  typeId: string,
  labels: string[],
  paletteId = "navy",
): string {
  const type = diagramType(typeId);
  const safeLabels = fitDiagramLabels(type.id, labels);
  const svg = renderDiagramSvg(type.id, safeLabels, paletteId);
  return `<figure class="wc-diagram" contenteditable="false" tabindex="0" role="img" aria-label="${esc(
    `Diagramme : ${type.label}`,
  )}" data-diagram-type="${esc(type.id)}" data-diagram-palette="${esc(paletteId)}" data-diagram-labels="${esc(
    encodeDiagramLabels(safeLabels),
  )}" title="Cliquez pour modifier le diagramme">${svg}</figure>`;
}
