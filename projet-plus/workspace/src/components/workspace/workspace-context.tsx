"use client";

import { createContext, useContext } from "react";
import type {
  Attachment,
  Client,
  FormulaField,
  Member,
  Page,
  Product,
  Quote,
  QuoteLine,
  Task,
  TaskStatus,
  WatchFeed,
  WatchItem,
  WorkspaceState,
} from "@/lib/workspace-data";
import type { Deck, Slide, SlideLayout } from "@/lib/presentation-data";

export type ViewId =
  | "dashboard"
  | "kanban"
  | "gantt"
  | "table"
  | "docs"
  | "presentation"
  | "charts"
  | "veille"
  | "crm";

export type AccentId = "orange" | "blue" | "green" | "purple";

export interface AccentChoice {
  id: AccentId;
  label: string;
  color: string;
  soft: string;
}

/** The four accents stay inside the Gestion Plus / Risk Plus family. */
export const ACCENTS: AccentChoice[] = [
  { id: "orange", label: "Orange", color: "#f5821f", soft: "#fff1e2" },
  { id: "blue", label: "Bleu", color: "#2f6fed", soft: "#eaf1ff" },
  { id: "green", label: "Vert", color: "#1b9a68", soft: "#e7f7f0" },
  { id: "purple", label: "Prune", color: "#6c5ce7", soft: "#f0edff" },
];

export const PROJECT_ICONS = ["🚀", "🎯", "📁", "💡", "🧭", "🛠️", "📊", "🧪"];

export interface Appearance {
  accent: AccentId;
  icon: string;
}

export const DEFAULT_APPEARANCE: Appearance = { accent: "orange", icon: "🚀" };

export function accentChoice(id: AccentId): AccentChoice {
  return ACCENTS.find((choice) => choice.id === id) ?? ACCENTS[0];
}

export interface WorkspaceContextValue {
  data: WorkspaceState;
  appearance: Appearance;
  setAppearance: (patch: Partial<Appearance>) => void;
  openAppearance: () => void;
  view: ViewId;
  setView: (view: ViewId) => void;
  updateTask: (id: string, patch: Partial<Task>) => void;
  addTask: (task: Task) => void;
  deleteTask: (id: string) => void;
  moveTask: (id: string, status: TaskStatus, beforeId?: string) => void;
  updatePage: (id: string, patch: Partial<Page>) => void;
  addPage: (title?: string) => string;
  addPageFromTemplate: (template: Pick<Page, "title" | "emoji" | "html">) => string;
  deletePage: (id: string) => void;
  duplicatePage: (id: string) => void;
  addFormula: (formula: FormulaField) => void;
  deleteFormula: (id: string) => void;
  openTask: (id: string) => void;
  newTask: (status?: TaskStatus) => void;
  notify: (message: string) => void;
  openPalette: () => void;
  openPage: (id: string) => void;
  openAttachment: (attachment: Attachment) => void;
  mineOnly: boolean;
  setMineOnly: (value: boolean) => void;
  undo: () => void;
  redo: () => void;
  canUndo: boolean;
  canRedo: boolean;
  saveNow: () => void;
  lastSaved: number | null;
  isRailCollapsed: boolean;
  toggleRail: () => void;
  /* Presentations (DeckCraft-style) */
  decks: Deck[];
  selectedDeckId: string;
  addDeck: (title?: string, slides?: Slide[]) => string;
  deleteDeck: (id: string) => void;
  duplicateDeck: (id: string) => void;
  selectDeck: (id: string) => void;
  updateDeck: (
    id: string,
    patch: Partial<Pick<Deck, "title" | "theme" | "selectedSlideId">>,
  ) => void;
  selectSlide: (deckId: string, slideId: string) => void;
  updateSlide: (deckId: string, slideId: string, patch: Partial<Slide>) => void;
  addSlide: (deckId: string, layout?: SlideLayout, afterId?: string) => string;
  duplicateSlide: (deckId: string, slideId: string) => void;
  deleteSlide: (deckId: string, slideId: string) => void;
  moveSlide: (deckId: string, from: number, to: number) => void;
  openDeck: (id: string) => void;
  /* Veille & curation */
  addWatchFeed: (feed: WatchFeed) => void;
  removeWatchFeed: (id: string) => void;
  addWatchItem: (item: WatchItem) => void;
  addWatchItems: (items: WatchItem[]) => void;
  updateWatchItem: (id: string, patch: Partial<WatchItem>) => void;
  removeWatchItem: (id: string) => void;
  /* Gestion Plus */
  addClient: (client: Client) => void;
  updateClient: (id: string, patch: Partial<Client>) => void;
  deleteClient: (id: string) => void;
  addProduct: (product: Product) => void;
  updateProduct: (id: string, patch: Partial<Product>) => void;
  deleteProduct: (id: string) => void;
  addQuote: (quote: Quote) => void;
  updateQuote: (id: string, patch: Partial<Quote>) => void;
  deleteQuote: (id: string) => void;
  updateQuoteLine: (quoteId: string, lineId: string, patch: Partial<QuoteLine>) => void;
  /* Équipe et responsables du projet */
  openTeam: () => void;
  applyTeam: (members: Member[], leadId: string) => void;
}

export const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

export function useWorkspace(): WorkspaceContextValue {
  const value = useContext(WorkspaceContext);
  if (!value) throw new Error("useWorkspace must be used inside WorkspaceApp");
  return value;
}
