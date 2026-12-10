"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useWorkspace } from "./workspace-context";
import { WIcon } from "./ws-icons";
import { STATUS_META } from "@/lib/workspace-data";

interface Result {
  id: string;
  label: string;
  hint?: string;
  icon: string;
  color?: string;
  group: string;
  action: () => void;
}

export function CommandPalette() {
  const {
    data,
    setView,
    openTask,
    addPage,
    openPage,
    newTask,
    decks,
    addDeck,
    openDeck,
  } = useWorkspace();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const onOpen = () => {
      setOpen(true);
      setQuery("");
      setActive(0);
    };
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setOpen((value) => !value);
        setQuery("");
        setActive(0);
      }
      if (event.key === "Escape") setOpen(false);
    };
    window.addEventListener("pp:palette", onOpen);
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("pp:palette", onOpen);
      window.removeEventListener("keydown", onKey);
    };
  }, []);

  useEffect(() => {
    if (open) {
      const timer = window.setTimeout(() => inputRef.current?.focus(), 20);
      return () => window.clearTimeout(timer);
    }
    return undefined;
  }, [open]);

  const results = useMemo<Result[]>(() => {
    const actions: Result[] = [
      { id: "a-task", label: "Créer une tâche", hint: "Nouvelle tâche", icon: "plus", group: "Actions", action: () => newTask("todo") },
      {
        id: "a-page",
        label: "Créer un document",
        hint: "Document",
        icon: "doc",
        group: "Actions",
        action: () => {
          const id = addPage("Document sans titre");
          openPage(id);
        },
      },
      {
        id: "a-deck",
        label: "Créer une présentation",
        hint: "Diaporama",
        icon: "presentation",
        group: "Actions",
        action: () => {
          const id = addDeck("Présentation sans titre");
          openDeck(id);
        },
      },
      {
        id: "a-import",
        label: "Importer depuis Notion, Word ou PDF",
        hint: "Fichier",
        icon: "upload",
        group: "Actions",
        action: () => window.dispatchEvent(new CustomEvent("pp:import")),
      },
      { id: "v-dash", label: "Tableau de bord", hint: "Aller", icon: "home", group: "Aller à", action: () => setView("dashboard") },
      { id: "v-kanban", label: "Kanban", hint: "Aller", icon: "board", group: "Aller à", action: () => setView("kanban") },
      { id: "v-gantt", label: "Timeline Gantt", hint: "Aller", icon: "timeline", group: "Aller à", action: () => setView("gantt") },
      { id: "v-table", label: "Tableaux", hint: "Aller", icon: "table", group: "Aller à", action: () => setView("table") },
      { id: "v-docs", label: "Documents", hint: "Aller", icon: "doc", group: "Aller à", action: () => setView("docs") },
      { id: "v-decks", label: "Présentations", hint: "Aller", icon: "presentation", group: "Aller à", action: () => setView("presentation") },
      { id: "v-charts", label: "Graphiques", hint: "Aller", icon: "chart", group: "Aller à", action: () => setView("charts") },
      { id: "v-veille", label: "Veille & curation", hint: "Aller", icon: "rss", group: "Aller à", action: () => setView("veille") },
      { id: "v-crm", label: "Gestion Plus · clients & devis", hint: "Aller", icon: "building", group: "Aller à", action: () => setView("crm") },
    ];
    const deckResults: Result[] = decks.map((deck) => ({
      id: deck.id,
      label: deck.title || "Présentation sans titre",
      hint: `${deck.slides.length} diapositive${deck.slides.length > 1 ? "s" : ""} · Présentation`,
      icon: "presentation",
      group: "Présentations",
      action: () => openDeck(deck.id),
    }));
    const tasks: Result[] = data.tasks.map((task) => ({
      id: task.id,
      label: task.title,
      hint: `${STATUS_META[task.status].label} · échéance ${new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "short" }).format(new Date(task.end))}`,
      icon: "board",
      color: STATUS_META[task.status].color,
      group: "Tâches",
      action: () => openTask(task.id),
    }));
    const pages: Result[] = data.pages.map((page) => ({
      id: page.id,
      label: page.title || "Sans titre",
      hint: "Document",
      icon: "doc",
      group: "Documents",
      action: () => openPage(page.id),
    }));
    const all = [...actions, ...deckResults, ...pages, ...tasks];
    const term = query.trim().toLowerCase();
    if (!term) return all.slice(0, 16);
    return all
      .filter((item) => `${item.label} ${item.hint ?? ""}`.toLowerCase().includes(term))
      .slice(0, 16);
  }, [query, data.tasks, data.pages, addPage, addDeck, newTask, openPage, openDeck, openTask, setView, decks]);

  useEffect(() => {
    setActive(0);
  }, [query]);

  if (!open) return null;

  const groups = [...new Set(results.map((item) => item.group))];

  return (
    <div
      className="ws-palette-scrim"
      role="dialog"
      aria-modal="true"
      aria-label="Recherche globale"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) setOpen(false);
      }}
    >
      <div className="ws-palette">
        <div className="ws-palette-input">
          <WIcon name="search" size={19} />
          <input
            ref={inputRef}
            value={query}
            placeholder="Rechercher une tâche, une page, une action…"
            aria-label="Recherche globale"
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "ArrowDown") {
                event.preventDefault();
                setActive((value) => Math.min(results.length - 1, value + 1));
              }
              if (event.key === "ArrowUp") {
                event.preventDefault();
                setActive((value) => Math.max(0, value - 1));
              }
              if (event.key === "Enter" && results[active]) {
                results[active].action();
                setOpen(false);
              }
            }}
          />
          <kbd>esc</kbd>
        </div>
        <div className="ws-palette-results">
          {results.length === 0 && (
            <div className="ws-palette-empty">
              <WIcon name="search" size={20} />
              Aucun résultat pour « {query} ».
            </div>
          )}
          {groups.map((group) => (
            <div key={group} className="ws-palette-group">
              <p>{group}</p>
              {results
                .filter((item) => item.group === group)
                .map((item) => {
                  const index = results.indexOf(item);
                  return (
                    <button
                      key={item.id}
                      type="button"
                      className={`ws-palette-item${index === active ? " is-active" : ""}`}
                      onMouseEnter={() => setActive(index)}
                      onClick={() => {
                        item.action();
                        setOpen(false);
                      }}
                    >
                      <span className="ws-palette-icon" style={item.color ? { color: item.color } : undefined}>
                        <WIcon name={item.icon} size={17} />
                      </span>
                      <span className="ws-palette-label">{item.label}</span>
                      <span className="ws-palette-hint">{item.hint}</span>
                    </button>
                  );
                })}
            </div>
          ))}
        </div>
        <div className="ws-palette-foot">
          <span>
            <kbd>↑</kbd>
            <kbd>↓</kbd> naviguer
          </span>
          <span>
            <kbd>↵</kbd> ouvrir
          </span>
          <span className="ws-palette-foot-right">Projet Plus · Recherche globale</span>
        </div>
      </div>
    </div>
  );
}
