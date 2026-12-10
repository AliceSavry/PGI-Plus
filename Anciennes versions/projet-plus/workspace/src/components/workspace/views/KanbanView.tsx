"use client";

import { useMemo, useState } from "react";
import { useWorkspace } from "../workspace-context";
import { WIcon } from "../ws-icons";
import {
  ATTACHMENT_KIND_META,
  PRIORITY_META,
  STATUS_META,
  TAG_COLORS,
  formatShort,
  memberById,
  quoteById,
  type Task,
  type TaskStatus,
} from "@/lib/workspace-data";

const COLUMNS: TaskStatus[] = ["backlog", "todo", "doing", "done"];

function formatEuroShort(value: number): string {
  if (!value) return "—";
  if (value >= 1000) return `${Math.round(value / 1000)} k€`;
  return `${value} €`;
}

export function KanbanView() {
  const { data, moveTask, openTask, newTask, notify, mineOnly, setMineOnly } = useWorkspace();
  const [query, setQuery] = useState("");
  const [priority, setPriority] = useState("all");
  const [sort, setSort] = useState("due");
  const [addingIn, setAddingIn] = useState<TaskStatus | null>(null);
  const [draft, setDraft] = useState("");
  const [dragOver, setDragOver] = useState<{ status: TaskStatus; before?: string } | null>(null);

  const filtered = useMemo(() => {
    let tasks = [...data.tasks];
    if (mineOnly) tasks = tasks.filter((task) => task.assignee === data.leadId);
    if (priority !== "all") tasks = tasks.filter((task) => task.priority === priority);
    if (query.trim()) {
      const term = query.trim().toLowerCase();
      tasks = tasks.filter(
        (task) =>
          task.title.toLowerCase().includes(term) ||
          task.tag.toLowerCase().includes(term) ||
          memberById(task.assignee, data.members).name.toLowerCase().includes(term),
      );
    }
    tasks.sort((a, b) => {
      if (sort === "priority") {
        return PRIORITY_META[b.priority].rank - PRIORITY_META[a.priority].rank;
      }
      if (sort === "progress") return b.progress - a.progress;
      return a.end.localeCompare(b.end);
    });
    return tasks;
  }, [data.tasks, data.members, data.leadId, mineOnly, priority, query, sort]);

  const submitDraft = (status: TaskStatus) => {
    if (!draft.trim()) {
      setAddingIn(null);
      return;
    }
    if (typeof window !== "undefined") {
      window.dispatchEvent(
        new CustomEvent("pp:quick-add", { detail: { title: draft.trim(), status } }),
      );
    }
    setDraft("");
    setAddingIn(null);
  };

  return (
    <div className="ws-view ws-kanban-view">
      <div className="ws-view-head">
        <div>
          <h2>Tableau Kanban</h2>
          <p>Glissez une carte pour changer son statut. Cliquez pour ouvrir le détail.</p>
        </div>
        <div className="ws-view-actions">
          <button type="button" className="ws-btn ws-btn--ghost" onClick={() => window.print()}>
            <WIcon name="download" size={16} />
            Exporter
          </button>
          <button type="button" className="ws-btn ws-btn--primary" onClick={() => newTask("todo")}>
            <WIcon name="plus" size={16} />
            Nouvelle tâche
          </button>
        </div>
      </div>

      <div className="ws-toolbar">
        <div className="ws-field-search">
          <WIcon name="search" size={16} />
          <input
            type="search"
            placeholder="Rechercher une tâche…"
            value={query}
            aria-label="Rechercher une tâche"
            onChange={(event) => setQuery(event.target.value)}
          />
          {query && (
            <button type="button" aria-label="Effacer" onClick={() => setQuery("")}>
              <WIcon name="close" size={14} />
            </button>
          )}
        </div>
        <div className="ws-segment" role="group" aria-label="Filtrer les tâches">
          <button
            type="button"
            className={!mineOnly ? "is-active" : ""}
            onClick={() => setMineOnly(false)}
          >
            Toutes
          </button>
          <button
            type="button"
            className={mineOnly ? "is-active" : ""}
            onClick={() => setMineOnly(true)}
          >
            Mes tâches
          </button>
        </div>
        <label className="ws-select">
          <WIcon name="flag" size={15} />
          <select value={priority} onChange={(event) => setPriority(event.target.value)} aria-label="Filtrer par priorité">
            <option value="all">Toutes priorités</option>
            <option value="Urgente">Urgente</option>
            <option value="Haute">Haute</option>
            <option value="Moyenne">Moyenne</option>
            <option value="Basse">Basse</option>
          </select>
        </label>
        <label className="ws-select">
          <WIcon name="sort" size={15} />
          <select value={sort} onChange={(event) => setSort(event.target.value)} aria-label="Trier les cartes">
            <option value="due">Échéance</option>
            <option value="priority">Priorité</option>
            <option value="progress">Avancement</option>
          </select>
        </label>
        <span className="ws-toolbar-count">
          {filtered.length} tâche{filtered.length > 1 ? "s" : ""}
        </span>
      </div>

      <div className="ws-kanban">
        {COLUMNS.map((status) => {
          const meta = STATUS_META[status];
          const tasks = filtered.filter((task) => task.status === status);
          const columnProgress = tasks.length
            ? Math.round(tasks.reduce((sum, task) => sum + task.progress, 0) / tasks.length)
            : 0;
          const columnBudget = tasks.reduce((sum, task) => sum + task.budget, 0);
          return (
            <section
              className={`ws-column${dragOver?.status === status ? " is-dragover" : ""}`}
              key={status}
              aria-label={meta.label}
              onDragOver={(event) => {
                event.preventDefault();
                setDragOver({ status });
              }}
              onDragLeave={(event) => {
                if (!event.currentTarget.contains(event.relatedTarget as Node)) {
                  setDragOver(null);
                }
              }}
              onDrop={(event) => {
                event.preventDefault();
                const id = event.dataTransfer.getData("text/plain");
                if (id) {
                  moveTask(id, status, dragOver?.before);
                  notify(`Tâche déplacée vers « ${meta.label} ».`);
                }
                setDragOver(null);
              }}
            >
              <header className="ws-column-head">
                <span className="ws-column-dot" style={{ background: meta.color }} />
                <h3>{meta.label}</h3>
                <span className="ws-column-count">{tasks.length}</span>
                <button
                  type="button"
                  className="ws-column-add"
                  aria-label={`Ajouter une tâche dans ${meta.label}`}
                  onClick={() => {
                    setAddingIn(status);
                    setDraft("");
                  }}
                >
                  <WIcon name="plus" size={15} />
                </button>
              </header>
              <div className="ws-column-summary">
                <span className="ws-column-avg">
                  <strong>{columnProgress} %</strong> avancement moyen
                </span>
                <span className="ws-column-budget">{formatEuroShort(columnBudget)}</span>
              </div>
              <div className="ws-column-meter" aria-hidden="true">
                <span style={{ width: `${columnProgress}%`, background: meta.color }} />
              </div>

              <div className="ws-column-body">
                {tasks.map((task) => (
                  <KanbanCard
                    key={task.id}
                    task={task}
                    clientName={
                      data.clients.find((client) => client.id === task.clientId)?.name
                    }
                    quoteNumber={quoteById(data.quotes, task.quoteId)?.number}
                    onOpen={() => openTask(task.id)}
                    onDragStart={(event) => {
                      event.dataTransfer.setData("text/plain", task.id);
                      event.dataTransfer.effectAllowed = "move";
                    }}
                    onDragOver={(event) => {
                      event.preventDefault();
                      event.stopPropagation();
                      setDragOver({ status, before: task.id });
                    }}
                  />
                ))}

                {addingIn === status && (
                  <div className="ws-card ws-card--compose">
                    <textarea
                      autoFocus
                      rows={2}
                      value={draft}
                      placeholder="Titre de la tâche…"
                      onChange={(event) => setDraft(event.target.value)}
                      onKeyDown={(event) => {
                        if (event.key === "Enter" && !event.shiftKey) {
                          event.preventDefault();
                          submitDraft(status);
                        }
                        if (event.key === "Escape") setAddingIn(null);
                      }}
                    />
                    <div className="ws-compose-actions">
                      <button type="button" className="ws-btn ws-btn--primary ws-btn--sm" onClick={() => submitDraft(status)}>
                        Ajouter
                      </button>
                      <button type="button" className="ws-btn ws-btn--text ws-btn--sm" onClick={() => setAddingIn(null)}>
                        Annuler
                      </button>
                    </div>
                  </div>
                )}

                {tasks.length === 0 && addingIn !== status && (
                  <div className="ws-column-empty">
                    <p>Aucune tâche ici.</p>
                    <button
                      type="button"
                      onClick={() => {
                        setAddingIn(status);
                        setDraft("");
                      }}
                    >
                      <WIcon name="plus" size={14} />
                      Ajouter une tâche
                    </button>
                  </div>
                )}

                {addingIn !== status && tasks.length > 0 && (
                  <button
                    type="button"
                    className="ws-column-new"
                    onClick={() => {
                      setAddingIn(status);
                      setDraft("");
                    }}
                  >
                    <WIcon name="plus" size={15} />
                    Ajouter une tâche
                  </button>
                )}
              </div>
            </section>
          );
        })}
      </div>

      <p className="ws-hint">
        <WIcon name="info" size={15} />
        Astuce : ouvrez une fiche pour gérer les antériorités et les dates de la timeline.
      </p>
    </div>
  );
}

function KanbanCard({
  task,
  clientName,
  quoteNumber,
  onOpen,
  onDragStart,
  onDragOver,
}: {
  task: Task;
  clientName?: string;
  quoteNumber?: string;
  onOpen: () => void;
  onDragStart: (event: React.DragEvent) => void;
  onDragOver: (event: React.DragEvent) => void;
}) {
  const { openAttachment, data } = useWorkspace();
  const member = memberById(task.assignee, data.members);
  const tag = TAG_COLORS[task.tag] ?? { color: "#494744", soft: "#E8EDF3" };
  const priority = PRIORITY_META[task.priority];
  const status = STATUS_META[task.status];
  const attachments = task.attachments ?? [];
  return (
    <article
      className="ws-card ws-card--kanban"
      draggable
      onDragStart={onDragStart}
      onDragOver={onDragOver}
      tabIndex={0}
      role="button"
      aria-label={`Ouvrir ${task.title}`}
      onClick={onOpen}
      onKeyDown={(event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          onOpen();
        }
      }}
    >
      <div className="ws-card-tags">
        <span className="ws-chip" style={{ color: tag.color, background: tag.soft }}>
          {task.tag}
        </span>
        <span className="ws-priority" style={{ color: priority.color }}>
          <span className="ws-dot" style={{ background: priority.color }} />
          {task.priority}
        </span>
        {quoteNumber && <span className="ws-card-quote">{quoteNumber}</span>}
      </div>
      <h4>{task.title}</h4>

      <div className="ws-card-progress ws-card-progress--always">
        <div className="ws-card-progress-head">
          <span>Avancement</span>
          <strong style={{ color: status.color }}>{task.progress} %</strong>
        </div>
        <div className="ws-card-progress-track">
          <span style={{ width: `${task.progress}%`, background: status.color }} />
        </div>
      </div>

      {attachments.length > 0 && (
        <div className="ws-card-attachments">
          {attachments.slice(0, 2).map((item) => {
            const meta = ATTACHMENT_KIND_META[item.kind];
            return (
              <button
                type="button"
                className="ws-card-attachment"
                key={item.id}
                title={`Ouvrir ${item.title}`}
                style={{ background: meta.soft, color: meta.color }}
                onClick={(event) => {
                  event.stopPropagation();
                  openAttachment(item);
                }}
              >
                <WIcon name={meta.icon} size={12} />
                <span>{item.title}</span>
              </button>
            );
          })}
          {attachments.length > 2 && (
            <span className="ws-card-attachment-more">+{attachments.length - 2}</span>
          )}
        </div>
      )}

      {clientName && (
        <span className="ws-card-client">
          <WIcon name="building" size={12} />
          {clientName}
        </span>
      )}

      {task.deps.length > 0 && (
        <span className="ws-card-deps">
          <WIcon name="link" size={13} />
          {task.deps.length} antériorité{task.deps.length > 1 ? "s" : ""}
        </span>
      )}
      <footer className="ws-card-foot">
        <span className="ws-avatar ws-avatar--sm" style={{ background: member.color }} title={member.name}>
          {member.initials}
        </span>
        <span className="ws-card-date">
          <WIcon name="calendar" size={13} />
          {formatShort(task.end)}
        </span>
        <WIcon name="drag" size={14} className="ws-card-drag" />
      </footer>
    </article>
  );
}
