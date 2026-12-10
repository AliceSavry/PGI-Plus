"use client";

import { useEffect, useMemo, useState } from "react";
import { WIcon } from "./ws-icons";
import { useWorkspace } from "./workspace-context";
import {
  ATTACHMENT_KIND_META,
  DEFAULT_MEMBERS,
  GRID_SHEETS,
  PRIORITY_META,
  QUOTE_STATUS_META,
  STATUS_META,
  TAGS,
  addDays,
  formatEuro,
  formatShort,
  memberById,
  parseISO,
  quoteTotal,
  uid,
  type Attachment,
  type AttachmentKind,
  type Task,
  type TaskPriority,
  type TaskStatus,
} from "@/lib/workspace-data";

const TODAY = "2026-11-27";

function emptyTask(status: TaskStatus, assignee?: string): Task {
  return {
    id: uid("t"),
    title: "",
    status,
    priority: "Moyenne",
    assignee: assignee ?? DEFAULT_MEMBERS[0].id,
    tag: "Produit",
    start: TODAY,
    end: addDays(TODAY, 3),
    progress: 0,
    budget: 0,
    deps: [],
    notes: "",
    attachments: [],
    updatedAt: Date.now(),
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
  const [draft, setDraft] = useState<Task>(() =>
    emptyTask(initialStatus ?? "todo", DEFAULT_MEMBERS[0].id),
  );
  const [tab, setTab] = useState<"details" | "documents" | "deps" | "notes">("details");
  const [attachKind, setAttachKind] = useState<AttachmentKind>("doc");
  const [depQuery, setDepQuery] = useState("");
  const isNew = !task;
  const ws = useWorkspace();
  const { data, openAttachment } = ws;

  useEffect(() => {
    if (!open) return;
    setDraft(
      task
        ? {
            ...task,
            deps: [...task.deps],
            attachments: [...(task.attachments ?? [])],
          }
        : emptyTask(initialStatus ?? "todo", data.members[0]?.id),
    );
    setTab("details");
    setAttachKind("doc");
    setDepQuery("");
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

  const successors = useMemo(
    () => allTasks.filter((item) => item.deps.includes(draft.id)),
    [allTasks, draft.id],
  );

  const duration = useMemo(() => {
    const diff = Math.round((parseISO(draft.end).getTime() - parseISO(draft.start).getTime()) / 86_400_000) + 1;
    return Number.isFinite(diff) ? diff : 0;
  }, [draft.start, draft.end]);

  const depTasks = useMemo(
    () =>
      allTasks
        .filter((item) => item.id !== draft.id)
        .sort((a, b) => a.start.localeCompare(b.start)),
    [allTasks, draft.id],
  );

  const filteredDeps = useMemo(() => {
    if (!depQuery.trim()) return depTasks;
    const term = depQuery.trim().toLowerCase();
    return depTasks.filter(
      (item) =>
        item.title.toLowerCase().includes(term) ||
        item.tag.toLowerCase().includes(term) ||
        memberById(item.assignee, data.members).name.toLowerCase().includes(term),
    );
  }, [depQuery, depTasks]);

  const selectedDeps = useMemo(
    () => allTasks.filter((item) => draft.deps.includes(item.id)),
    [allTasks, draft.deps],
  );
  const readyDeps = selectedDeps.filter((item) => item.status === "done").length;
  const latePred = selectedDeps.find((item) => item.end >= draft.start && draft.deps.length > 0);
  const linkedClient = data.clients.find((client) => client.id === draft.clientId);
  const linkedQuote = data.quotes.find((quote) => quote.id === draft.quoteId);
  const linkedProduct = data.products.find((product) => product.id === draft.productId);
  const attached = draft.attachments ?? [];

  const attachmentOptions = useMemo(() => {
    if (attachKind === "doc") {
      return data.pages.map((page) => ({
        kind: "doc" as const,
        refId: page.id,
        title: page.title || "Sans titre",
        meta: "WordCraft · Document",
        icon: "doc",
        color: ATTACHMENT_KIND_META.doc.color,
        soft: ATTACHMENT_KIND_META.doc.soft,
      }));
    }
    if (attachKind === "grid") {
      return GRID_SHEETS.map((sheet) => ({
        kind: "grid" as const,
        refId: sheet.id,
        title: sheet.name,
        meta: `GridCraft · ${sheet.description}`,
        icon: "table",
        color: ATTACHMENT_KIND_META.grid.color,
        soft: ATTACHMENT_KIND_META.grid.soft,
      }));
    }
    return data.decks.map((deck) => ({
      kind: "deck" as const,
      refId: deck.id,
      title: deck.title || "Sans titre",
      meta: `DeckCraft · ${deck.slides.length} diapositive${deck.slides.length > 1 ? "s" : ""}`,
      icon: "presentation",
      color: ATTACHMENT_KIND_META.deck.color,
      soft: ATTACHMENT_KIND_META.deck.soft,
    }));
  }, [attachKind, data.decks, data.pages]);

  const isAttached = (kind: AttachmentKind, refId: string) =>
    attached.some((item) => item.kind === kind && item.refId === refId);

  const toggleAttachment = (option: {
    kind: AttachmentKind;
    refId: string;
    title: string;
  }) => {
    setDraft((current) => {
      const list = current.attachments ?? [];
      const exists = list.some(
        (item) => item.kind === option.kind && item.refId === option.refId,
      );
      return {
        ...current,
        attachments: exists
          ? list.filter(
              (item) => !(item.kind === option.kind && item.refId === option.refId),
            )
          : [...list, { id: `${option.kind}:${option.refId}`, ...option }],
      };
    });
  };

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

  const setProgress = (value: number) => {
    const progress = Math.min(100, Math.max(0, Math.round(value)));
    setDraft((current) => {
      let status = current.status;
      if (progress === 100) status = "done";
      else if (progress === 0 && current.status === "done") status = "todo";
      else if (progress > 0 && (current.status === "backlog" || current.status === "done")) {
        status = "doing";
      }
      return { ...current, progress, status };
    });
  };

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
            <button type="button" role="tab" aria-selected={tab === "documents"} className={tab === "documents" ? "is-active" : ""} onClick={() => setTab("documents")}>
              <WIcon name="paperclip" size={14} />
              Documents
              <span className="ws-count-pill">{attached.length}</span>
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
                <select
                  value={draft.status}
                  onChange={(event) => {
                    const status = event.target.value as TaskStatus;
                    setDraft((current) => ({
                      ...current,
                      status,
                      progress:
                        status === "done"
                          ? 100
                          : current.status === "done" && current.progress >= 100
                            ? 90
                            : current.progress,
                    }));
                  }}
                >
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
                  {data.members.map((member) => (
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
                <span>Avancement précis</span>
                <div className="ws-slider-row">
                  <input
                    type="range"
                    min={0}
                    max={100}
                    step={1}
                    value={draft.progress}
                    onChange={(event) => setProgress(Number(event.target.value))}
                    aria-label="Avancement en pourcentage"
                  />
                  <div className="ws-slider-value">
                    <input
                      type="number"
                      min={0}
                      max={100}
                      value={draft.progress}
                      onChange={(event) => setProgress(Number(event.target.value))}
                      aria-label="Valeur de l’avancement"
                    />
                    <span>%</span>
                  </div>
                </div>
                <div className="ws-progress-presets" role="group" aria-label="Raccourcis d’avancement">
                  {[0, 25, 50, 75, 90, 100].map((value) => (
                    <button
                      key={value}
                      type="button"
                      className={draft.progress === value ? "is-active" : ""}
                      onClick={() => setProgress(value)}
                    >
                      {value} %
                    </button>
                  ))}
                </div>
                <small className="ws-form-hint">
                  L&apos;avancement réel est conservé au pourcentage près (par exemple 90 %).
                </small>
              </div>

              <div className="ws-form-field ws-form-field--wide ws-gp-link-box">
                <span>
                  <WIcon name="link" size={14} /> Liaison Gestion Plus
                </span>
                <div className="ws-gp-link-grid">
                  <label className="ws-gp-link-field">
                    <span>Client</span>
                    <select
                      value={draft.clientId ?? ""}
                      onChange={(event) => set("clientId", event.target.value || undefined)}
                    >
                      <option value="">Aucun client lié</option>
                      {data.clients.map((client) => (
                        <option value={client.id} key={client.id}>
                          {client.name} · {client.city}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="ws-gp-link-field">
                    <span>Produit / service</span>
                    <select
                      value={draft.productId ?? ""}
                      onChange={(event) => set("productId", event.target.value || undefined)}
                    >
                      <option value="">Aucun produit lié</option>
                      {data.products.map((product) => (
                        <option value={product.id} key={product.id}>
                          {product.name}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="ws-gp-link-field">
                    <span>Devis</span>
                    <select
                      value={draft.quoteId ?? ""}
                      onChange={(event) => set("quoteId", event.target.value || undefined)}
                    >
                      <option value="">Aucun devis lié</option>
                      {data.quotes.map((quote) => (
                        <option value={quote.id} key={quote.id}>
                          {quote.number} · {quote.title}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
                {(linkedClient || linkedProduct || linkedQuote) && (
                  <div className="ws-gp-link-summary">
                    {linkedClient && (
                      <span>
                        <WIcon name="building" size={13} /> {linkedClient.name}
                      </span>
                    )}
                    {linkedProduct && (
                      <span>
                        <WIcon name="box" size={13} /> {linkedProduct.name}
                      </span>
                    )}
                    {linkedQuote && (
                      <span>
                        <WIcon name="fileEuro" size={13} /> {linkedQuote.number} ·{" "}
                        {formatEuro(quoteTotal(linkedQuote))} ·{" "}
                        {QUOTE_STATUS_META[linkedQuote.status].label}
                      </span>
                    )}
                  </div>
                )}
                {!data.clients.length && (
                  <button
                    type="button"
                    className="ws-link-btn"
                    onClick={() => {
                      ws.setView("crm");
                      onClose();
                    }}
                  >
                    Créer un client dans Gestion Plus
                    <WIcon name="arrowRight" size={14} />
                  </button>
                )}
              </div>
            </div>
          )}

          {tab === "documents" && (
            <div className="ws-attach-panel">
              <div className="ws-attach-head">
                <div>
                  <strong>Documents de l&apos;étape</strong>
                  <p>
                    Attachez un document WordCraft, un classeur GridCraft ou une présentation
                    DeckCraft. Ils restent accessibles depuis le Kanban et le Gantt.
                  </p>
                </div>
                <span className="ws-attach-total">
                  <WIcon name="paperclip" size={14} />
                  {attached.length}
                </span>
              </div>

              {attached.length > 0 && (
                <ul className="ws-attach-list">
                  {attached.map((item) => {
                    const meta = ATTACHMENT_KIND_META[item.kind];
                    return (
                      <li key={item.id}>
                        <span
                          className="ws-attach-icon"
                          style={{ background: meta.soft, color: meta.color }}
                        >
                          <WIcon name={meta.icon} size={16} />
                        </span>
                        <span className="ws-attach-copy">
                          <strong>{item.title}</strong>
                          <small>{meta.label}</small>
                        </span>
                        <button
                          type="button"
                          className="ws-btn ws-btn--ghost ws-btn--sm"
                          onClick={() => {
                            openAttachment(item);
                            onClose();
                          }}
                        >
                          Ouvrir
                        </button>
                        <button
                          type="button"
                          className="ws-icon-btn"
                          aria-label={`Détacher ${item.title}`}
                          onClick={() => toggleAttachment(item)}
                        >
                          <WIcon name="close" size={15} />
                        </button>
                      </li>
                    );
                  })}
                </ul>
              )}

              <div className="ws-attach-picker">
                <div className="ws-segment" role="group" aria-label="Type de document">
                  {(Object.keys(ATTACHMENT_KIND_META) as AttachmentKind[]).map((kind) => (
                    <button
                      type="button"
                      key={kind}
                      className={attachKind === kind ? "is-active" : ""}
                      onClick={() => setAttachKind(kind)}
                    >
                      {ATTACHMENT_KIND_META[kind].label}
                    </button>
                  ))}
                </div>
                <div className="ws-attach-options">
                  {attachmentOptions.length === 0 && (
                    <p className="ws-attach-empty">
                      Aucun élément disponible. Créez-le d&apos;abord dans l&apos;espace de travail.
                    </p>
                  )}
                  {attachmentOptions.map((option) => {
                    const selected = isAttached(option.kind, option.refId);
                    return (
                      <button
                        type="button"
                        key={`${option.kind}:${option.refId}`}
                        className={`ws-attach-option${selected ? " is-selected" : ""}`}
                        onClick={() => toggleAttachment(option)}
                      >
                        <span
                          className="ws-attach-icon"
                          style={{ background: option.soft, color: option.color }}
                        >
                          <WIcon name={option.icon} size={16} />
                        </span>
                        <span className="ws-attach-copy">
                          <strong>{option.title}</strong>
                          <small>{option.meta}</small>
                        </span>
                        <span className="ws-attach-check">
                          {selected ? <WIcon name="check" size={15} /> : <WIcon name="plus" size={15} />}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>
          )}

          {tab === "deps" && (
            <div className="ws-deps-panel">
              <div className={`ws-deps-status${readyDeps === draft.deps.length ? " is-ready" : ""}`}>
                <span className="ws-deps-status-icon">
                  <WIcon
                    name={readyDeps === draft.deps.length ? "check" : "warning"}
                    size={16}
                  />
                </span>
                <div>
                  <strong>
                    {draft.deps.length === 0
                      ? "Aucune antériorité"
                      : readyDeps === draft.deps.length
                        ? "Tous les prérequis sont terminés"
                        : `${draft.deps.length - readyDeps} prérequis encore ouvert${draft.deps.length - readyDeps > 1 ? "s" : ""}`}
                  </strong>
                  <p>
                    Cochez les tâches qui doivent être terminées avant celle-ci. Les liens
                    apparaissent dans le Gantt.
                  </p>
                </div>
                <span className="ws-deps-ratio">
                  {readyDeps}/{draft.deps.length}
                </span>
              </div>

              {latePred && (
                <div className="ws-deps-warning">
                  <WIcon name="calendar" size={15} />
                  <span>
                    « {latePred.title} » se termine le {formatShort(latePred.end)}, après le début
                    de cette tâche ({formatShort(draft.start)}).
                  </span>
                  <button
                    type="button"
                    className="ws-btn ws-btn--ghost ws-btn--sm"
                    onClick={() => {
                      const start = addDays(latePred.end, 1);
                      setDraft((current) => ({
                        ...current,
                        start,
                        end: addDays(start, Math.max(duration - 1, 0)),
                      }));
                    }}
                  >
                    Aligner les dates
                  </button>
                </div>
              )}

              {successors.length > 0 && (
                <div className="ws-deps-successors">
                  <span>Cette tâche bloque :</span>
                  {successors.map((item) => (
                    <span className="ws-deps-chip" key={item.id}>
                      <span
                        className="ws-dot"
                        style={{ background: STATUS_META[item.status].color }}
                      />
                      {item.title}
                    </span>
                  ))}
                </div>
              )}

              <div className="ws-deps-columns">
                <div>
                  <div className="ws-deps-section-head">
                    <h4>Prérequis</h4>
                    <span>{draft.deps.length} sélectionné{draft.deps.length > 1 ? "s" : ""}</span>
                  </div>
                  <div className="ws-field-search ws-dep-search">
                    <WIcon name="search" size={15} />
                    <input
                      type="search"
                      value={depQuery}
                      onChange={(event) => setDepQuery(event.target.value)}
                      placeholder="Filtrer les tâches…"
                      aria-label="Filtrer les tâches disponibles"
                    />
                  </div>
                  <div className="ws-deps-list">
                    {filteredDeps.map((item) => {
                      const checked = draft.deps.includes(item.id);
                      const isBlocked = blocked.has(item.id);
                      const member = memberById(item.assignee, data.members);
                      return (
                        <label
                          className={`ws-dep-item${isBlocked ? " is-disabled" : ""}${checked ? " is-checked" : ""}`}
                          key={item.id}
                        >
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
                          <span className="ws-dep-check" aria-hidden="true">
                            {checked && <WIcon name="check" size={12} />}
                          </span>
                          <span
                            className="ws-dot"
                            style={{ background: STATUS_META[item.status].color }}
                          />
                          <span className="ws-dep-title">{item.title}</span>
                          <span className="ws-dep-progress">{item.progress} %</span>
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
                </div>

                <aside className="ws-deps-selected">
                  <div className="ws-deps-section-head">
                    <h4>Chaîne de dépendances</h4>
                  </div>
                  {selectedDeps.length === 0 ? (
                    <p className="ws-deps-empty">
                      Aucun prérequis. Cette étape peut démarrer immédiatement.
                    </p>
                  ) : (
                    <ol className="ws-deps-chain">
                      {selectedDeps
                        .slice()
                        .sort((a, b) => a.start.localeCompare(b.start))
                        .map((item, index) => (
                          <li key={item.id}>
                            <span className="ws-deps-chain-index">{index + 1}</span>
                            <span className="ws-deps-chain-copy">
                              <strong>{item.title}</strong>
                              <small>
                                {STATUS_META[item.status].label} · {item.progress} % · fin{" "}
                                {formatShort(item.end)}
                              </small>
                            </span>
                            <span
                              className="ws-dot"
                              style={{ background: STATUS_META[item.status].color }}
                            />
                          </li>
                        ))}
                    </ol>
                  )}
                  <p className="ws-deps-note">
                    <WIcon name="info" size={14} />
                    Une tâche ne peut pas dépendre d&apos;une tâche qui dépend déjà d&apos;elle.
                  </p>
                </aside>
              </div>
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
