"use client";

import { useCallback, useEffect, useRef, useState, type ChangeEvent, type CSSProperties } from "react";
import {
  createBlankState,
  createSeedState,
  normalizeWorkspaceState,
  DEFAULT_MEMBERS,
  addDays,
  uid,
  type Attachment,
  type Client,
  type FormulaField,
  type Member,
  type Page,
  type Product,
  type Quote,
  type QuoteLine,
  type Task,
  type TaskStatus,
  type WatchFeed,
  type WatchItem,
  type WorkspaceState,
} from "@/lib/workspace-data";
import {
  createBlankDeck,
  createSlide,
  type Deck,
  type Slide,
  type SlideLayout,
} from "@/lib/presentation-data";
import {
  WorkspaceContext,
  accentChoice,
  DEFAULT_APPEARANCE,
  type Appearance,
  type ViewId,
  type WorkspaceContextValue,
} from "./workspace-context";
import { AppChrome } from "./AppChrome";
import { AppearanceDialog } from "./AppearanceDialog";
import { TeamDialog } from "./TeamDialog";
import { Sidebar } from "./Sidebar";
import { TopBar } from "./TopBar";
import { TaskModal } from "./TaskModal";
import { CommandPalette } from "./CommandPalette";
import { ImportDialog } from "./ImportDialog";
import { DashboardView } from "./views/DashboardView";
import { KanbanView } from "./views/KanbanView";
import { GanttView } from "./views/GanttView";
import { TableView } from "./views/TableView";
import { DocsView } from "./views/DocsView";
import { PresentationView } from "./views/PresentationView";
import { ChartsView } from "./views/ChartsView";
import { WatchView } from "./views/WatchView";
import { CrmView } from "./views/CrmView";
import { WIcon } from "./ws-icons";

const STORAGE_KEY = "pp-workspace-v1";
const APPEARANCE_KEY = "pp-appearance-v1";
const VIEW_IDS: ViewId[] = [
  "dashboard",
  "kanban",
  "gantt",
  "table",
  "docs",
  "presentation",
  "charts",
  "veille",
  "crm",
];

export function WorkspaceApp() {
  const [data, setDataState] = useState<WorkspaceState>(createSeedState);
  const [view, setViewState] = useState<ViewId>("dashboard");
  const [mineOnly, setMineOnly] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [railCollapsed, setRailCollapsed] = useState(false);
  const [lastSaved, setLastSaved] = useState<number | null>(null);
  const [taskModal, setTaskModal] = useState<
    { mode: "new"; status: TaskStatus } | { mode: "edit"; id: string } | null
  >(null);
  const [toast, setToast] = useState<{ id: number; message: string } | null>(null);
  const [helpOpen, setHelpOpen] = useState(false);
  const [importOpen, setImportOpen] = useState(false);
  const [appearance, setAppearanceState] = useState<Appearance>(DEFAULT_APPEARANCE);
  const [appearanceOpen, setAppearanceOpen] = useState(false);
  const [teamOpen, setTeamOpen] = useState(false);
  const lastLocalEdit = useRef(0);
  const skipPush = useRef(false);
  const hydrated = useRef(false);
  const appearanceHydrated = useRef(false);
  const toastTimer = useRef<number | undefined>(undefined);
  const fileInput = useRef<HTMLInputElement>(null);
  const dataRef = useRef(data);
  dataRef.current = data;
  const undoStack = useRef<WorkspaceState[]>([]);
  const redoStack = useRef<WorkspaceState[]>([]);
  const [, bumpHistory] = useState(0);

  /* Navigation-only changes: no undo step, no noisy history */
  const patchState = useCallback(
    (updater: (current: WorkspaceState) => WorkspaceState) => {
      const next = updater(dataRef.current);
      if (!next || next === dataRef.current) return;
      dataRef.current = next;
      setDataState(next);
    },
    [],
  );

  /* Every content change keeps a local undo step and updates the open project */
  const setData = useCallback(
    (updater: WorkspaceState | ((current: WorkspaceState) => WorkspaceState)) => {
      const previous = dataRef.current;
      const next =
        typeof updater === "function"
          ? (updater as (current: WorkspaceState) => WorkspaceState)(previous)
          : updater;
      if (!next || next === previous) return;
      undoStack.current.push(previous);
      if (undoStack.current.length > 80) undoStack.current.shift();
      redoStack.current = [];
      dataRef.current = next;
      setDataState(next);
      bumpHistory((value) => value + 1);
    },
    [],
  );

  /* Load persisted workspace */
  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = normalizeWorkspaceState(JSON.parse(raw));
        setDataState(parsed);
        dataRef.current = parsed;
      }
      setLastSaved(Date.now());
    } catch {
      /* ignore corrupt state */
    }
    hydrated.current = true;
  }, []);

  /* Persist */
  useEffect(() => {
    if (!hydrated.current) return;
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(data));
    } catch {
      /* storage full / private mode */
    }
    setLastSaved(Date.now());
  }, [data]);

  /* Load the chosen accent and project icon */
  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(APPEARANCE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw) as Partial<Appearance>;
        setAppearanceState({
          accent:
            parsed.accent === "blue" ||
            parsed.accent === "green" ||
            parsed.accent === "purple" ||
            parsed.accent === "orange"
              ? parsed.accent
              : DEFAULT_APPEARANCE.accent,
          icon:
            typeof parsed.icon === "string" && parsed.icon.trim()
              ? parsed.icon
              : DEFAULT_APPEARANCE.icon,
        });
      }
    } catch {
      /* ignore an unreadable preference */
    }
    appearanceHydrated.current = true;
  }, []);

  /* Persist the appearance separately from the project data */
  useEffect(() => {
    if (!appearanceHydrated.current) return;
    try {
      window.localStorage.setItem(APPEARANCE_KEY, JSON.stringify(appearance));
    } catch {
      /* storage full / private mode */
    }
  }, [appearance]);

  const setAppearance = useCallback((patch: Partial<Appearance>) => {
    setAppearanceState((current) => ({ ...current, ...patch }));
  }, []);

  const openAppearance = useCallback(() => setAppearanceOpen(true), []);

  const openTeam = useCallback(() => setTeamOpen(true), []);

  const notify = useCallback((message: string) => {
    setToast({ id: Date.now(), message });
    window.clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => setToast(null), 3200);
  }, []);

  /* A single, undoable save for the whole team; a removed member's tasks go to
     the project lead so no task is ever left without an owner. */
  const applyTeam = useCallback(
    (members: Member[], leadId: string) => {
      setData((current) => {
        const ids = new Set(members.map((member) => member.id));
        const main =
          members.find((member) => member.id === leadId) ??
          members.find((member) => member.lead) ??
          members[0];
        return {
          ...current,
          members,
          leadId: main?.id ?? current.leadId,
          tasks: current.tasks.map((task) =>
            ids.has(task.assignee) || !main ? task : { ...task, assignee: main.id },
          ),
        };
      });
      notify("Équipe et responsables enregistrés.");
    },
    [notify, setData],
  );

  const setView = useCallback((next: ViewId) => {
    setViewState(next);
    setSidebarOpen(false);
    if (typeof window !== "undefined") window.scrollTo({ top: 0, behavior: "smooth" });
  }, []);

  /* Direct links such as /#gantt open the matching view */
  useEffect(() => {
    const applyHash = () => {
      const hash = window.location.hash.replace(/^#\/?/, "").toLowerCase();
      if ((VIEW_IDS as string[]).includes(hash)) {
        setViewState(hash as ViewId);
      }
    };
    applyHash();
    window.addEventListener("hashchange", applyHash);
    return () => window.removeEventListener("hashchange", applyHash);
  }, []);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const target = view === "dashboard" ? "" : `#${view}`;
    if (window.location.hash === target) return;
    window.history.replaceState(
      null,
      "",
      `${window.location.pathname}${window.location.search}${target}`,
    );
  }, [view]);

  const saveNow = useCallback(() => {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(dataRef.current));
      setLastSaved(Date.now());
      notify("Projet enregistré sur cet ordinateur.");
    } catch {
      notify("Impossible d'enregistrer : le stockage du navigateur est plein.");
    }
  }, [notify]);

  const undo = useCallback(() => {
    const previous = undoStack.current.pop();
    if (!previous) {
      notify("Aucune modification à annuler.");
      return;
    }
    redoStack.current.push(dataRef.current);
    dataRef.current = previous;
    setDataState(previous);
    bumpHistory((value) => value + 1);
    notify("Modification annulée.");
  }, [notify]);

  const redo = useCallback(() => {
    const next = redoStack.current.pop();
    if (!next) {
      notify("Aucune modification à rétablir.");
      return;
    }
    undoStack.current.push(dataRef.current);
    dataRef.current = next;
    setDataState(next);
    bumpHistory((value) => value + 1);
    notify("Modification rétablie.");
  }, [notify]);

  const toggleRail = useCallback(() => {
    if (typeof window !== "undefined" && window.innerWidth <= 1024) {
      setSidebarOpen((value) => !value);
    } else {
      setRailCollapsed((value) => !value);
    }
  }, []);

  const startNewProject = useCallback(
    (name: string, template: "sample" | "blank") => {
      const next =
        template === "sample"
          ? { ...createSeedState(), projectName: name }
          : createBlankState(name);
      dataRef.current = next;
      setDataState(next);
      undoStack.current = [];
      redoStack.current = [];
      bumpHistory((value) => value + 1);
      setMineOnly(false);
      setTaskModal(null);
      setViewState("dashboard");
      notify("Nouveau projet créé et enregistré localement.");
    },
    [notify],
  );

  const openProjectFile = useCallback(() => {
    fileInput.current?.click();
  }, []);

  const importProject = useCallback(
    (event: ChangeEvent<HTMLInputElement>) => {
      const file = event.target.files?.[0];
      event.target.value = "";
      if (!file) return;
      const reader = new FileReader();
      reader.onload = () => {
        try {
          const next = normalizeWorkspaceState(JSON.parse(String(reader.result)));
          if (process.env.NEXT_PUBLIC_PROJET_PLUS_BASE && !window.confirm(
            `Ouvrir « ${next.projectName} » et remplacer le projet actif ? Pour conserver le projet actuel, enregistrez-en une copie avant de continuer.`,
          )) return;
          try {
            window.localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
          } catch {
            notify("Le stockage sur cet appareil est indisponible ou plein.");
            return;
          }
          dataRef.current = next;
          setDataState(next);
          undoStack.current = [];
          redoStack.current = [];
          bumpHistory((value) => value + 1);
          setMineOnly(false);
          setTaskModal(null);
          setViewState("dashboard");
          notify(`Projet « ${next.projectName} » ouvert.`);
        } catch {
          notify("Ce fichier n'est pas un projet Projet Plus valide.");
        }
      };
      reader.readAsText(file);
    },
    [notify],
  );

  const exportProject = useCallback(async () => {
    const project = dataRef.current;
    const slug =
      project.projectName
        .toLowerCase()
        .normalize("NFD")
        .replace(/[\u0300-\u036f]/g, "")
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/(^-|-$)/g, "") || "projet";
    const file = new File([JSON.stringify(project, null, 2)], `${slug}.projetplus.json`, {
      type: "application/json",
    });
    const share = { files: [file] };
    if (process.env.NEXT_PUBLIC_PROJET_PLUS_BASE && navigator.canShare?.(share)) {
      try {
        await navigator.share(share);
        return;
      } catch (error) {
        if (error instanceof DOMException && error.name === "AbortError") return;
      }
    }
    const url = URL.createObjectURL(file);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = file.name;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 4000);
    notify("Copie envoyée aux téléchargements de l’appareil.");
  }, [notify]);

  const resetWorkspace = useCallback(() => {
    const next = createSeedState();
    dataRef.current = next;
    setDataState(next);
    undoStack.current = [];
    redoStack.current = [];
    bumpHistory((value) => value + 1);
    setMineOnly(false);
    setTaskModal(null);
    setViewState("dashboard");
    notify("L'espace de travail a été réinitialisé.");
  }, [notify]);

  const updateTask = useCallback((id: string, patch: Partial<Task>) => {
    setData((current) => ({
      ...current,
      tasks: current.tasks.map((task) =>
        task.id === id ? { ...task, ...patch, updatedAt: Date.now() } : task,
      ),
    }));
  }, []);

  const addTask = useCallback((task: Task) => {
    setData((current) => ({
      ...current,
      tasks: [
        ...current.tasks,
        {
          ...task,
          attachments: task.attachments ?? [],
          updatedAt: task.updatedAt ?? Date.now(),
        },
      ],
    }));
  }, []);

  const deleteTask = useCallback(
    (id: string) => {
      const task = data.tasks.find((item) => item.id === id);
      if (task && !window.confirm(`Supprimer « ${task.title} » ?`)) return;
      setData((current) => ({
        ...current,
        tasks: current.tasks.filter((item) => item.id !== id),
      }));
      setTaskModal(null);
      notify("Tâche supprimée.");
    },
    [data.tasks, notify],
  );

  const moveTask = useCallback((id: string, status: TaskStatus, beforeId?: string) => {
    setData((current) => {
      const moving = current.tasks.find((task) => task.id === id);
      if (!moving) return current;
      const rest = current.tasks.filter((task) => task.id !== id);
      const progress =
        status === "done"
          ? 100
          : moving.status === "done" && moving.progress >= 100
            ? 90
            : Math.min(moving.progress, 99);
      const updated = { ...moving, status, progress, updatedAt: Date.now() };
      let index = rest.length;
      if (beforeId) {
        const target = rest.findIndex((task) => task.id === beforeId);
        if (target >= 0) index = target;
      }
      rest.splice(index, 0, updated);
      return { ...current, tasks: rest };
    });
  }, []);

  const updatePage = useCallback((id: string, patch: Partial<Page>) => {
    setData((current) => ({
      ...current,
      pages: current.pages.map((page) => (page.id === id ? { ...page, ...patch } : page)),
    }));
  }, []);

  const addPage = useCallback(
    (title?: string) => {
      const page: Page = {
        id: uid("p"),
        title: title ?? "Sans titre",
        emoji: "📄",
        html: "<p><br></p>",
        updatedAt: Date.now(),
      };
      setData((current) => ({
        ...current,
        pages: [page, ...current.pages],
        selectedPageId: page.id,
      }));
      notify("Nouvelle page créée.");
      return page.id;
    },
    [notify],
  );

  const addPageFromTemplate = useCallback(
    (template: Pick<Page, "title" | "emoji" | "html">) => {
      const page: Page = {
        id: uid("p"),
        title: template.title || "Sans titre",
        emoji: template.emoji || "📄",
        html: template.html || "<p><br></p>",
        updatedAt: Date.now(),
      };
      setData((current) => ({
        ...current,
        pages: [page, ...current.pages],
        selectedPageId: page.id,
      }));
      setViewState("docs");
      notify(`Document « ${page.title} » créé.`);
      return page.id;
    },
    [notify],
  );

  const deletePage = useCallback(
    (id: string) => {
      setData((current) => {
        if (current.pages.length <= 1) return current;
        const pages = current.pages.filter((page) => page.id !== id);
        return {
          ...current,
          pages,
          selectedPageId:
            current.selectedPageId === id ? pages[0]?.id ?? "" : current.selectedPageId,
        };
      });
    },
    [],
  );

  const duplicatePage = useCallback(
    (id: string) => {
      setData((current) => {
        const source = current.pages.find((page) => page.id === id);
        if (!source) return current;
        const copy: Page = {
          ...source,
          id: uid("p"),
          title: `${source.title} (copie)`,
          updatedAt: Date.now(),
        };
        const index = current.pages.findIndex((page) => page.id === id);
        const pages = [...current.pages];
        pages.splice(index + 1, 0, copy);
        return { ...current, pages, selectedPageId: copy.id };
      });
      notify("Page dupliquée.");
    },
    [notify],
  );

  const addFormula = useCallback((formula: FormulaField) => {
    setData((current) => ({ ...current, formulas: [...current.formulas, formula] }));
  }, []);

  const deleteFormula = useCallback((id: string) => {
    setData((current) => ({
      ...current,
      formulas: current.formulas.filter((formula) => formula.id !== id),
    }));
  }, []);

  /* ---------- Presentations (DeckCraft-style) ---------- */

  const addDeck = useCallback(
    (title = "Présentation sans titre", slides?: Slide[]) => {
      const deck = createBlankDeck(title);
      if (slides && slides.length) {
        deck.slides = slides.map((item) => ({ ...item, id: item.id || uid("s") }));
        deck.selectedSlideId = deck.slides[0].id;
      }
      deck.updatedAt = Date.now();
      setData((current) => ({
        ...current,
        decks: [...current.decks, deck],
        selectedDeckId: deck.id,
      }));
      return deck.id;
    },
    [setData],
  );

  const deleteDeck = useCallback(
    (id: string) => {
      setData((current) => {
        let remaining = current.decks.filter((deck) => deck.id !== id);
        if (!remaining.length) {
          remaining = [createBlankDeck("Présentation sans titre")];
        }
        return {
          ...current,
          decks: remaining,
          selectedDeckId:
            current.selectedDeckId === id
              ? remaining[0]?.id ?? ""
              : current.selectedDeckId,
        };
      });
    },
    [setData],
  );

  const duplicateDeck = useCallback(
    (id: string) => {
      const source = dataRef.current.decks.find((deck) => deck.id === id);
      if (!source) return;
      const slides = source.slides.map((slide) => ({ ...slide, id: uid("s") }));
      const copy: Deck = {
        ...source,
        id: uid("d"),
        title: `${source.title} (copie)`,
        slides,
        selectedSlideId: slides[0]?.id ?? "",
        createdAt: Date.now(),
        updatedAt: Date.now(),
      };
      setData((current) => ({
        ...current,
        decks: [...current.decks, copy],
        selectedDeckId: copy.id,
      }));
    },
    [setData],
  );

  const selectDeck = useCallback(
    (id: string) => {
      patchState((current) => ({ ...current, selectedDeckId: id }));
    },
    [patchState],
  );

  const updateDeck = useCallback(
    (id: string, patch: Partial<Pick<Deck, "title" | "theme" | "selectedSlideId">>) => {
      setData((current) => ({
        ...current,
        decks: current.decks.map((deck) =>
          deck.id === id ? { ...deck, ...patch, updatedAt: Date.now() } : deck,
        ),
      }));
    },
    [setData],
  );

  const selectSlide = useCallback(
    (deckId: string, slideId: string) => {
      patchState((current) => ({
        ...current,
        decks: current.decks.map((deck) =>
          deck.id === deckId ? { ...deck, selectedSlideId: slideId } : deck,
        ),
      }));
    },
    [patchState],
  );

  const updateSlide = useCallback(
    (deckId: string, slideId: string, patch: Partial<Slide>) => {
      setData((current) => ({
        ...current,
        decks: current.decks.map((deck) =>
          deck.id === deckId
            ? {
                ...deck,
                updatedAt: Date.now(),
                slides: deck.slides.map((slide) =>
                  slide.id === slideId
                    ? { ...slide, ...patch, updatedAt: Date.now() }
                    : slide,
                ),
              }
            : deck,
        ),
      }));
    },
    [setData],
  );

  const addSlide = useCallback(
    (deckId: string, layout: SlideLayout = "bullets", afterId?: string) => {
      const slide = createSlide(layout);
      setData((current) => ({
        ...current,
        decks: current.decks.map((deck) => {
          if (deck.id !== deckId) return deck;
          const slides = [...deck.slides];
          const index = afterId ? slides.findIndex((item) => item.id === afterId) : -1;
          if (index >= 0) slides.splice(index + 1, 0, slide);
          else slides.push(slide);
          return {
            ...deck,
            slides,
            selectedSlideId: slide.id,
            updatedAt: Date.now(),
          };
        }),
      }));
      return slide.id;
    },
    [setData],
  );

  const duplicateSlide = useCallback(
    (deckId: string, slideId: string) => {
      setData((current) => ({
        ...current,
        decks: current.decks.map((deck) => {
          if (deck.id !== deckId) return deck;
          const index = deck.slides.findIndex((item) => item.id === slideId);
          if (index < 0) return deck;
          const copy: Slide = {
            ...deck.slides[index],
            id: uid("s"),
            updatedAt: Date.now(),
          };
          const slides = [...deck.slides];
          slides.splice(index + 1, 0, copy);
          return {
            ...deck,
            slides,
            selectedSlideId: copy.id,
            updatedAt: Date.now(),
          };
        }),
      }));
    },
    [setData],
  );

  const deleteSlide = useCallback(
    (deckId: string, slideId: string) => {
      setData((current) => ({
        ...current,
        decks: current.decks.map((deck) => {
          if (deck.id !== deckId || deck.slides.length <= 1) return deck;
          const index = deck.slides.findIndex((item) => item.id === slideId);
          if (index < 0) return deck;
          const slides = deck.slides.filter((item) => item.id !== slideId);
          const selectedSlideId =
            deck.selectedSlideId === slideId
              ? slides[Math.min(index, slides.length - 1)].id
              : deck.selectedSlideId;
          return { ...deck, slides, selectedSlideId, updatedAt: Date.now() };
        }),
      }));
    },
    [setData],
  );

  const moveSlide = useCallback(
    (deckId: string, from: number, to: number) => {
      setData((current) => ({
        ...current,
        decks: current.decks.map((deck) => {
          if (deck.id !== deckId) return deck;
          if (
            from < 0 ||
            to < 0 ||
            from >= deck.slides.length ||
            to >= deck.slides.length ||
            from === to
          ) {
            return deck;
          }
          const slides = [...deck.slides];
          const [moving] = slides.splice(from, 1);
          slides.splice(to, 0, moving);
          return { ...deck, slides, updatedAt: Date.now() };
        }),
      }));
    },
    [setData],
  );

  const openTask = useCallback((id: string) => {
    setTaskModal({ mode: "edit", id });
  }, []);

  const newTask = useCallback((status: TaskStatus = "todo") => {
    setTaskModal({ mode: "new", status });
  }, []);

  const openPage = useCallback(
    (id: string) => {
      setData((current) => ({ ...current, selectedPageId: id }));
      setView("docs");
    },
    [setView],
  );

  const openAttachment = useCallback(
    (attachment: Attachment) => {
      if (attachment.kind === "doc") {
        openPage(attachment.refId);
        return;
      }
      if (attachment.kind === "deck") {
        selectDeck(attachment.refId);
        setView("presentation");
        return;
      }
      try {
        window.sessionStorage.setItem("pp-open-sheet", attachment.refId);
      } catch {
        /* private mode */
      }
      setView("table");
      notify(`Classeur GridCraft ouvert sur « ${attachment.refId} ».`);
    },
    [notify, openPage, selectDeck, setView],
  );

  /* ---------- Veille & curation ---------- */

  const addWatchFeed = useCallback(
    (feed: WatchFeed) => {
      setData((current) => ({ ...current, watchFeeds: [...current.watchFeeds, feed] }));
    },
    [setData],
  );

  const removeWatchFeed = useCallback(
    (id: string) => {
      setData((current) => ({
        ...current,
        watchFeeds: current.watchFeeds.filter((feed) => feed.id !== id),
      }));
    },
    [setData],
  );

  const addWatchItem = useCallback(
    (item: WatchItem) => {
      setData((current) => ({ ...current, watchItems: [item, ...current.watchItems] }));
    },
    [setData],
  );

  const addWatchItems = useCallback(
    (items: WatchItem[]) => {
      if (!items.length) return;
      setData((current) => {
        const known = new Set(
          current.watchItems.map((item) => `${item.url}|${item.title.toLowerCase()}`),
        );
        const fresh = items.filter(
          (item) => !known.has(`${item.url}|${item.title.toLowerCase()}`),
        );
        if (!fresh.length) return current;
        return { ...current, watchItems: [...fresh, ...current.watchItems] };
      });
    },
    [setData],
  );

  const updateWatchItem = useCallback(
    (id: string, patch: Partial<WatchItem>) => {
      setData((current) => ({
        ...current,
        watchItems: current.watchItems.map((item) =>
          item.id === id ? { ...item, ...patch } : item,
        ),
      }));
    },
    [setData],
  );

  const removeWatchItem = useCallback(
    (id: string) => {
      setData((current) => ({
        ...current,
        watchItems: current.watchItems.filter((item) => item.id !== id),
      }));
    },
    [setData],
  );

  /* ---------- Gestion Plus ---------- */

  const addClient = useCallback(
    (client: Client) => {
      setData((current) => ({ ...current, clients: [...current.clients, client] }));
    },
    [setData],
  );

  const updateClient = useCallback(
    (id: string, patch: Partial<Client>) => {
      setData((current) => ({
        ...current,
        clients: current.clients.map((client) =>
          client.id === id ? { ...client, ...patch } : client,
        ),
      }));
    },
    [setData],
  );

  const deleteClient = useCallback(
    (id: string) => {
      setData((current) => ({
        ...current,
        clients: current.clients.filter((client) => client.id !== id),
        tasks: current.tasks.map((task) =>
          task.clientId === id ? { ...task, clientId: undefined } : task,
        ),
      }));
    },
    [setData],
  );

  const addProduct = useCallback(
    (product: Product) => {
      setData((current) => ({ ...current, products: [...current.products, product] }));
    },
    [setData],
  );

  const updateProduct = useCallback(
    (id: string, patch: Partial<Product>) => {
      setData((current) => ({
        ...current,
        products: current.products.map((product) =>
          product.id === id ? { ...product, ...patch } : product,
        ),
      }));
    },
    [setData],
  );

  const deleteProduct = useCallback(
    (id: string) => {
      setData((current) => ({
        ...current,
        products: current.products.filter((product) => product.id !== id),
        tasks: current.tasks.map((task) =>
          task.productId === id ? { ...task, productId: undefined } : task,
        ),
      }));
    },
    [setData],
  );

  const addQuote = useCallback(
    (quote: Quote) => {
      setData((current) => ({ ...current, quotes: [...current.quotes, quote] }));
    },
    [setData],
  );

  const updateQuote = useCallback(
    (id: string, patch: Partial<Quote>) => {
      setData((current) => ({
        ...current,
        quotes: current.quotes.map((quote) =>
          quote.id === id ? { ...quote, ...patch } : quote,
        ),
      }));
    },
    [setData],
  );

  const deleteQuote = useCallback(
    (id: string) => {
      setData((current) => ({
        ...current,
        quotes: current.quotes.filter((quote) => quote.id !== id),
        tasks: current.tasks.map((task) =>
          task.quoteId === id ? { ...task, quoteId: undefined } : task,
        ),
      }));
    },
    [setData],
  );

  const updateQuoteLine = useCallback(
    (quoteId: string, lineId: string, patch: Partial<QuoteLine>) => {
      setData((current) => ({
        ...current,
        quotes: current.quotes.map((quote) =>
          quote.id === quoteId
            ? {
                ...quote,
                lines: quote.lines.map((line) =>
                  line.id === lineId ? { ...line, ...patch } : line,
                ),
              }
            : quote,
        ),
      }));
    },
    [setData],
  );

  const openDeck = useCallback(
    (id: string) => {
      selectDeck(id);
      setView("presentation");
    },
    [selectDeck, setView],
  );

  const openPalette = useCallback(() => {
    window.dispatchEvent(new CustomEvent("pp:palette"));
  }, []);

  /* Global quick-add events coming from the Kanban and the table */
  useEffect(() => {
    const onQuickAdd = (event: Event) => {
      const detail = (event as CustomEvent<{ title: string; status: TaskStatus }>).detail;
      const task: Task = {
        id: uid("t"),
        title: detail.title,
        status: detail.status,
        priority: "Moyenne",
        assignee:
          dataRef.current.members.find((member) => member.id === dataRef.current.leadId)?.id ??
          dataRef.current.members[0]?.id ??
          DEFAULT_MEMBERS[0].id,
        tag: "Produit",
        start: "2026-11-27",
        end: addDays("2026-11-27", 3),
        progress: 0,
        budget: 0,
        deps: [],
        notes: "",
        attachments: [],
        updatedAt: Date.now(),
      };
      addTask(task);
      notify("Tâche ajoutée.");
    };
    const onAddTask = (event: Event) => {
      const detail = (event as CustomEvent<Task>).detail;
      addTask(detail);
    };
    const onRename = (event: Event) => {
      const detail = (event as CustomEvent<string>).detail;
      setData((current) => ({ ...current, projectName: detail }));
      notify("Projet renommé.");
    };
    const onHelp = () => setHelpOpen(true);
    const onReset = () => resetWorkspace();
    const onImport = () => setImportOpen(true);
    const onAppearance = () => setAppearanceOpen(true);
    const onTeam = () => setTeamOpen(true);
    window.addEventListener("pp:quick-add", onQuickAdd);
    window.addEventListener("pp:add-task", onAddTask);
    window.addEventListener("pp:rename", onRename);
    window.addEventListener("pp:help", onHelp);
    window.addEventListener("pp:reset", onReset);
    window.addEventListener("pp:import", onImport);
    window.addEventListener("pp:appearance", onAppearance);
    window.addEventListener("pp:team", onTeam);
    return () => {
      window.removeEventListener("pp:quick-add", onQuickAdd);
      window.removeEventListener("pp:add-task", onAddTask);
      window.removeEventListener("pp:rename", onRename);
      window.removeEventListener("pp:help", onHelp);
      window.removeEventListener("pp:reset", onReset);
      window.removeEventListener("pp:import", onImport);
      window.removeEventListener("pp:appearance", onAppearance);
      window.removeEventListener("pp:team", onTeam);
    };
  }, [addTask, notify, resetWorkspace]);

  /* Word-like shortcuts: save, print, undo/redo, quick task and help */
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      const editing = Boolean(
        target &&
          (target.tagName === "INPUT" ||
            target.tagName === "TEXTAREA" ||
            target.tagName === "SELECT" ||
            target.isContentEditable),
      );
      const modifier = event.metaKey || event.ctrlKey;
      const key = event.key.toLowerCase();

      if (modifier && key === "s") {
        event.preventDefault();
        saveNow();
        return;
      }
      if (modifier && key === "p") {
        event.preventDefault();
        window.print();
        return;
      }
      /* A slide show or a dialog owns the keyboard while it is open */
      if (!modifier && document.querySelector(".dk-present, .imp-scrim")) return;
      if (editing) return;
      if (modifier && key === "z") {
        event.preventDefault();
        if (event.shiftKey) redo();
        else undo();
        return;
      }
      if (modifier && key === "y") {
        event.preventDefault();
        redo();
        return;
      }
      if (!modifier && !event.altKey && key === "n") {
        event.preventDefault();
        newTask("todo");
      }
      if (event.key === "?") {
        event.preventDefault();
        setHelpOpen((value) => !value);
      }
      if (event.key === "Escape") {
        setHelpOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [newTask, saveNow, undo, redo]);

  const activeTask =
    taskModal?.mode === "edit"
      ? data.tasks.find((task) => task.id === taskModal.id) ?? null
      : null;

  const accent = accentChoice(appearance.accent);

  const value: WorkspaceContextValue = {
    data,
    appearance,
    setAppearance,
    openAppearance,
    openTeam,
    applyTeam,
    view,
    setView,
    updateTask,
    addTask,
    deleteTask,
    moveTask,
    updatePage,
    addPage,
    addPageFromTemplate,
    deletePage,
    duplicatePage,
    addFormula,
    deleteFormula,
    openTask,
    newTask,
    notify,
    openPalette,
    openPage,
    openAttachment,
    mineOnly,
    setMineOnly,
    undo,
    redo,
    canUndo: undoStack.current.length > 0,
    canRedo: redoStack.current.length > 0,
    saveNow,
    lastSaved,
    isRailCollapsed: railCollapsed,
    toggleRail,
    decks: data.decks,
    selectedDeckId: data.selectedDeckId,
    addDeck,
    deleteDeck,
    duplicateDeck,
    selectDeck,
    updateDeck,
    selectSlide,
    updateSlide,
    addSlide,
    duplicateSlide,
    deleteSlide,
    moveSlide,
    openDeck,
    addWatchFeed,
    removeWatchFeed,
    addWatchItem,
    addWatchItems,
    updateWatchItem,
    removeWatchItem,
    addClient,
    updateClient,
    deleteClient,
    addProduct,
    updateProduct,
    deleteProduct,
    addQuote,
    updateQuote,
    deleteQuote,
    updateQuoteLine,
  };

  const saveTask = (task: Task, isNew: boolean) => {
    if (isNew) {
      addTask(task);
      notify("Tâche créée.");
    } else {
      updateTask(task.id, task);
      notify("Modifications enregistrées.");
    }
    setTaskModal(null);
  };

  return (
    <WorkspaceContext.Provider value={value}>
      <div
        className={`ws-app${railCollapsed ? " is-rail-collapsed" : ""}`}
        style={
          {
            "--pp-orange": accent.color,
            "--pp-orange-soft": accent.soft,
          } as CSSProperties
        }
      >
        <AppChrome
          projectName={data.projectName}
          view={view}
          lastSaved={lastSaved}
          canUndo={undoStack.current.length > 0}
          canRedo={redoStack.current.length > 0}
          railCollapsed={railCollapsed}
          onUndo={undo}
          onRedo={redo}
          onSave={saveNow}
          onNewProject={startNewProject}
          onOpenProject={openProjectFile}
          onExport={exportProject}
          onPrint={() => window.print()}
          onReset={resetWorkspace}
          onNewPage={() => {
            const id = addPage("Sans titre");
            openPage(id);
          }}
          onNewTask={() => newTask("todo")}
          onHelp={() => setHelpOpen(true)}
          onSelectView={(next) => {
            setMineOnly(false);
            setView(next);
          }}
          onToggleRail={toggleRail}
          onOpenPalette={openPalette}
          onNotify={notify}
        />

        <input
          ref={fileInput}
          type="file"
          accept="application/json,.json,.projetplus"
          hidden
          onChange={importProject}
          aria-label="Ouvrir un projet Projet Plus"
        />

        <div className="ws-body">
          <div className={`ws-sidebar-wrap${sidebarOpen ? " is-open" : ""}`}>
            <Sidebar onClose={() => setSidebarOpen(false)} />
          </div>
          {sidebarOpen && (
            <button
              type="button"
              className="ws-sidebar-scrim"
              aria-label="Fermer la navigation"
              onClick={() => setSidebarOpen(false)}
            />
          )}

          <div className="ws-app-main">
            <TopBar
              onExport={exportProject}
              onNewPage={() => {
                const id = addPage("Sans titre");
                openPage(id);
              }}
            />

            <main className={`ws-content ws-content--${view}`}>
              {view === "dashboard" && <DashboardView />}
              {view === "kanban" && <KanbanView />}
              {view === "gantt" && <GanttView />}
              {view === "table" && <TableView />}
              {view === "docs" && <DocsView />}
              {view === "presentation" && <PresentationView />}
              {view === "charts" && <ChartsView />}
              {view === "veille" && <WatchView />}
              {view === "crm" && <CrmView />}
            </main>

            {view !== "docs" && view !== "table" && view !== "presentation" && (
              <footer className="pp-statusbar">
                <span className="pp-status-ready">
                  <span className="pp-status-dot" />
                  Prêt
                </span>
                <span className="pp-status-sep" />
                <span className="pp-status-text">{data.projectName}</span>
                <span className="pp-status-sep pp-status-hide-sm" />
                <span className="pp-status-text pp-status-hide-sm">
                  {data.tasks.length} tâche{data.tasks.length > 1 ? "s" : ""} · {data.pages.length}{" "}
                  document{data.pages.length > 1 ? "s" : ""} · {data.decks.length} présentation
                  {data.decks.length > 1 ? "s" : ""}
                </span>
                <span className="pp-status-spacer" />
                <span className="pp-status-text pp-status-hide-sm">
                  <span className="pp-status-dot" />
                  Sauvegarde locale active
                </span>
                <span className="pp-status-sep" />
                <span className="pp-status-version">Projet Plus {process.env.NEXT_PUBLIC_PROJET_PLUS_VERSION}</span>
              </footer>
            )}
          </div>
        </div>

        <TaskModal
          open={Boolean(taskModal)}
          task={activeTask}
          initialStatus={taskModal?.mode === "new" ? taskModal.status : undefined}
          allTasks={data.tasks}
          onClose={() => setTaskModal(null)}
          onSave={saveTask}
          onDelete={(id) => {
            deleteTask(id);
          }}
        />

        <CommandPalette />

        <ImportDialog open={importOpen} onClose={() => setImportOpen(false)} />

        <AppearanceDialog
          open={appearanceOpen}
          appearance={appearance}
          onChange={setAppearance}
          onClose={() => setAppearanceOpen(false)}
        />

        <TeamDialog
          open={teamOpen}
          members={data.members}
          leadId={data.leadId}
          tasks={data.tasks}
          onClose={() => setTeamOpen(false)}
          onApply={applyTeam}
        />


        <div className="ws-help-wrap">
          {helpOpen && (
            <div className="ws-help-panel">
              <div className="ws-help-head">
                <div>
                  <p className="pp-dialog-eyebrow">Aide</p>
                  <h3>Raccourcis et bonnes pratiques</h3>
                </div>
                <button type="button" aria-label="Fermer l'aide" onClick={() => setHelpOpen(false)}>
                  <WIcon name="close" size={16} />
                </button>
              </div>
              <ul>
                <li>
                  <span>Rechercher dans le projet</span>
                  <kbd>Ctrl K</kbd>
                </li>
                <li>
                  <span>Enregistrer maintenant</span>
                  <kbd>Ctrl S</kbd>
                </li>
                <li>
                  <span>Annuler la dernière action</span>
                  <kbd>Ctrl Z</kbd>
                </li>
                <li>
                  <span>Nouvelle tâche</span>
                  <kbd>N</kbd>
                </li>
                <li>
                  <span>Imprimer ou exporter en PDF</span>
                  <kbd>Ctrl P</kbd>
                </li>
                <li>
                  <span>Lancer un diaporama</span>
                  <kbd>F5</kbd>
                </li>
              </ul>
              <div className="ws-help-tip">
                <WIcon name="sparkles" size={15} />
                <p>
                  Glissez les cartes du Kanban, les barres du Gantt et les diapositives. Importez
                  une page Notion, un document Word, un PDF ou un PowerPoint depuis le menu
                  Fichier. Tout est enregistré automatiquement sur cet ordinateur.
                </p>
              </div>
              <button
                type="button"
                className="ws-btn ws-btn--ghost"
                onClick={() => {
                  setHelpOpen(false);
                  saveNow();
                }}
              >
                Enregistrer maintenant
              </button>
            </div>
          )}
        </div>

        {toast && (
          <div className="ws-toast" role="status" key={toast.id}>
            <WIcon name="check" size={15} />
            {toast.message}
          </div>
        )}
      </div>
    </WorkspaceContext.Provider>
  );
}
