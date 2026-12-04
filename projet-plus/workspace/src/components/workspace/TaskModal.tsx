"use client";

import { useEffect, useMemo, useState } from "react";
import { WIcon } from "./ws-icons";
import {
  MEMBERS,
  PRIORITY_META,
  STATUS_META,
  TAGS,
  addDays,
  formatShort,
  memberById,
  parseISO,
  uid,
  type Task,
  type TaskPriority,
  type TaskStatus,
} from "@/lib/workspace-data";

const TODAY = "2026-11-27";

function emptyTask(status: TaskStatus): Task {
  return {
    id: uid("t"),
    title: "",
    status,
    priority: "Moyenne",
    assignee: MEMBERS[0].id,
    tag: "Produit",
    start: TODAY,
    end: addDays(TODAY, 3),
    progress: 0,
    budget: 0,
    deps: [],
    notes: "",
  };
}

export function TaskModal({
  open,
  task,
  initialStatus,
  allTasks,
  onClose,
  onSave,
  onDelete,
}: {
  open: boolean;
  task: Task | null;
  initialStatus?: TaskStatus;
  allTasks: Task[];
  onClose: () => void;
  onSave: (task: Task, isNew: boolean) => void;
  onDelete: (id: string) => void;
}) {
  const [draft, setDraft] = useState<Task>(() => emptyTask(initialStatus ?? "todo"));
  const [tab, setTab] = useState<"details" | "deps" | "notes">("details");
  const isNew = !task;

  useEffect(() => {
    if (!open) return;
    setDraft(task ? { ...task, deps: [...task.deps] } : emptyTask(initialStatus ?? "todo"));
    setTab("details");
  }, [open, task, initialStatus]);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
      if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
        event.preventDefault();
        submit();
      }
    };
    document.addEventListener("keydown", onKey);
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = previous;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, draft]);

  const blocked = useMemo(
    () => new Set(allTasks.filter((item) => item.deps.includes(draft.id)).map((item) => item.id)),
    [allTasks, draft.id],
  );

  const duration = useMemo(() => {
    const diff = Math.round((parseISO(draft.end).getTime() - parseISO(draft.start).getTime()) / 86_400_000) + 1;
    return Number.isFinite(diff) ? diff : 0;
  }, [draft.start, draft.end]);

  if (!open) return null;

  function submit() {
    if (!draft.title.trim()) {
      return;
    }
    const end = draft.end < draft.start ? draft.start : draft.end;
    onSave({ ...draft, title: draft.title.trim(), end }, isNew);
  }

  const set = <K extends keyof Task>(key: K, value: Task[K]) =>
    setDraft((current) => ({ ...current, [key]: value }));

  return (
    <div
      className="ws-modal-scrim"
      role="dialog"
      aria-modal="true"
      aria-labelledby="task-modal-title"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div className="ws-modal ws-task-modal">
        <div className="ws-task-modal-top">
          <div className="ws-task-modal-breadcrumb">
            <WIcon name="board" size={15} />
            {isNew ? "Nouvelle tâche" : "Détail de la tâche"}
          </div>
          <div className="ws-task-modal-actions">
            <span className={`ws-badge ws-status-badge ws-status-badge--${draft.status}`}>
              <span className="ws-dot" style={{ background: STATUS_META[draft.status].color }} />
              {STATUS_META[draft.status].label}
            </span>
            <button type="button" className="ws-icon-btn" aria-label="Fermer" onClick={onClose}>
              <WIcon name="close" size={19} />
            </button>
          </div>
        </div>

        <div className="ws-task-modal-body">
          <input
            id="task-modal-title"
            className="ws-task-title-input"
            placeholder="Titre de la tâche"
            value={draft.title}
            autoFocus
            onChange={(event) => set("title", event.target.value)}
          />

          <div className="ws-task-tabs" role="tablist">
            <button type="button" role="tab" aria-selected={tab === "details"} className={tab === "details" ? "is-active" : ""} onClick={() => setTab("details")}>
              Détails
            </button>
            <button type="button" role="tab" aria-selected={tab === "deps"} className={tab === "deps" ? "is-active" : ""} onClick={() => setTab("deps")}>
              Antériorités
              <span className="ws-count-pill">{draft.deps.length}</span>
            </button>
            <button type="button" role="tab" aria-selected={tab === "notes"} className={tab === "notes" ? "is-active" : ""} onClick={() => setTab("notes")}>
              Notes
            </button>
          </div>

          {tab === "details" && (
            <div className="ws-task-grid">
              <label className="ws-form-field">
                <span>Statut</span>
                <select value={draft.status} onChange={(event) => set("status", event.target.value as TaskStatus)}>
                  {(Object.keys(STATUS_META) as TaskStatus[]).map((status) => (
                    <option value={status} key={status}>
                      {STATUS_META[status].label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="ws-form-field">
                <span>Priorité</span>
                <select value={draft.priority} onChange={(event) => set("priority", event.target.value as TaskPriority)}>
                  {(Object.keys(PRIORITY_META) as TaskPriority[]).map((priority) => (
                    <option value={priority} key={priority}>
                      {priority}
                    </option>
                  ))}
                </select>
              </label>
              <label className="ws-form-field">
                <span>Assigné à</span>
                <select value={draft.assignee} onChange={(event) => set("assignee", event.target.value)}>
                  {MEMBERS.map((member) => (
                    <option value={member.id} key={member.id}>
                      {member.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="ws-form-field">
                <span>Étiquette</span>
                <select value={draft.tag} onChange={(event) => set("tag", event.target.value)}>
                  {TAGS.map((tag) => (
                    <option value={tag} key={tag}>
                      {tag}
                    </option>
                  ))}
                </select>
              </label>
              <label className="ws-form-field">
                <span>Date de début</span>
                <input
                  type="date"
                  value={draft.start}
                  onChange={(event) => {
                    const start = event.target.value;
                    setDraft((current) => ({
                      ...current,
                      start,
                      end: current.end < start ? start : current.end,
                    }));
                  }}
                />
              </label>
              <label className="ws-form-field">
                <span>Date de fin</span>
                <input type="date" value={draft.end} min={draft.start} onChange={(event) => set("end", event.target.value)} />
              </label>
              <label className="ws-form-field">
                <span>Budget (€)</span>
                <input type="number" min={0} step={100} value={draft.budget} onChange={(event) => set("budget", Number(event.target.value))} />
              </label>
              <div className="ws-form-field">
                <span>Durée</span>
                <div className="ws-duration">{duration} jour{duration > 1 ? "s" : ""}</div>
              </div>
              <div className="ws-form-field ws-form-field--wide">
                <span>Avancement</span>
                <div className="ws-slider-row">
                  <input
                    type="range"
                    min={0}
                    max={100}
                    value={draft.progress}
                    onChange={(event) => set("progress", Number(event.target.value))}
                  />
                  <div className="ws-slider-value">
                    <input
                      type="number"
                      min={0}
                      max={100}
                      value={draft.progress}
                      onChange={(event) =>
                        set("progress", Math.min(100, Math.max(0, Number(event.target.value))))
                      }
                    />
                    <span>%</span>
                  </div>
                </div>
              </div>
            </div>
          )}

          {tab === "deps" && (
            <div className="ws-deps-panel">
              <p className="ws-deps-help">
                Sélectionnez les tâches qui doivent être terminées avant celle-ci. Les flèches
                apparaissent dans la timeline.
              </p>
              <div className="ws-deps-list">
                {allTasks
                  .filter((item) => item.id !== draft.id)
                  .sort((a, b) => a.start.localeCompare(b.start))
                  .map((item) => {
                    const checked = draft.deps.includes(item.id);
                    const isBlocked = blocked.has(item.id);
                    const member = memberById(item.assignee);
                    return (
                      <label className={`ws-dep-item${isBlocked ? " is-disabled" : ""}`} key={item.id}>
                        <input
                          type="checkbox"
                          checked={checked}
                          disabled={isBlocked}
                          onChange={(event) => {
                            set(
                              "deps",
                              event.target.checked
                                ? [...draft.deps, item.id]
                                : draft.deps.filter((id) => id !== item.id),
                            );
                          }}
                        />
                        <span className="ws-dot" style={{ background: STATUS_META[item.status].color }} />
                        <span className="ws-dep-title">{item.title}</span>
                        <span className="ws-dep-date">
                          {formatShort(item.start)} → {formatShort(item.end)}
                        </span>
                        <span className="ws-avatar ws-avatar--xs" style={{ background: member.color }}>
                          {member.initials}
                        </span>
                        {isBlocked && <span className="ws-dep-blocked">dépend de cette tâche</span>}
                      </label>
                    );
                  })}
              </div>
              <p className="ws-deps-note">
                <WIcon name="warning" size={14} />
                Une tâche ne peut pas dépendre d’une tâche qui dépend déjà d’elle.
              </p>
            </div>
          )}

          {tab === "notes" && (
            <div className="ws-notes-panel">
              <label className="ws-form-field">
                <span>Notes et contexte</span>
                <textarea
                  rows={9}
                  placeholder="Ajoutez du contexte, des liens ou une checklist…"
                  value={draft.notes}
                  onChange={(event) => set("notes", event.target.value)}
                />
              </label>
            </div>
          )}
        </div>

        <div className="ws-task-modal-foot">
          {!isNew ? (
            <button type="button" className="ws-btn ws-btn--danger-text" onClick={() => onDelete(draft.id)}>
              <WIcon name="trash" size={15} />
              Supprimer
            </button>
          ) : (
            <span className="ws-task-new-note">La tâche apparaîtra dans toutes les vues.</span>
          )}
          <div className="ws-task-foot-actions">
            <button type="button" className="ws-btn ws-btn--ghost" onClick={onClose}>
              Annuler
            </button>
            <button type="button" className="ws-btn ws-btn--primary" onClick={submit} disabled={!draft.title.trim()}>
              {isNew ? "Créer la tâche" : "Enregistrer"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
