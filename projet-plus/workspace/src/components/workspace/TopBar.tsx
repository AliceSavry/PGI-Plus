"use client";

import { useEffect, useRef, useState } from "react";
import { useWorkspace, type ViewId } from "./workspace-context";
import { WIcon } from "./ws-icons";
import { formatShort } from "@/lib/workspace-data";

const TABS: { id: ViewId; label: string; icon: string }[] = [
  { id: "dashboard", label: "Tableau de bord", icon: "home" },
  { id: "kanban", label: "Kanban", icon: "board" },
  { id: "gantt", label: "Gantt", icon: "timeline" },
  { id: "table", label: "Tableaux", icon: "table" },
  { id: "docs", label: "Documents", icon: "doc" },
  { id: "presentation", label: "Présentations", icon: "presentation" },
  { id: "charts", label: "Graphiques", icon: "chart" },
  { id: "veille", label: "Veille", icon: "rss" },
  { id: "crm", label: "Gestion Plus", icon: "building" },
];

export function TopBar({
  onExport,
  onNewPage,
}: {
  onExport: () => void;
  onNewPage: () => void;
}) {
  const {
    data,
    appearance,
    openAppearance,
    view,
    setView,
    mineOnly,
    setMineOnly,
    openPalette,
    notify,
    newTask,
    openTeam,
  } = useWorkspace();
  const [projectMenu, setProjectMenu] = useState(false);
  const tabstripRef = useRef<HTMLDivElement | null>(null);
  const firstPaint = useRef(true);

  /* On phones the view tabs scroll sideways: keep the active one in view so
     switching a view from the rail never leaves its tab hidden off-screen. */
  useEffect(() => {
    const strip = tabstripRef.current;
    if (!strip) return;
    const active = strip.querySelector<HTMLElement>(".pp-tab.is-active");
    if (!active) return;
    const stripBox = strip.getBoundingClientRect();
    const tabBox = active.getBoundingClientRect();
    if (tabBox.left >= stripBox.left && tabBox.right <= stripBox.right) {
      firstPaint.current = false;
      return;
    }
    const left =
      strip.scrollLeft +
      (tabBox.left - stripBox.left) -
      (stripBox.width - tabBox.width) / 2;
    const behavior: ScrollBehavior =
      firstPaint.current ||
      window.matchMedia("(prefers-reduced-motion: reduce)").matches
        ? "auto"
        : "smooth";
    strip.scrollTo({ left: Math.max(0, left), behavior });
    firstPaint.current = false;
  }, [view]);

  const done = data.tasks.filter((task) => task.status === "done").length;
  const starts = data.tasks.map((task) => task.start).filter(Boolean).sort();
  const ends = data.tasks.map((task) => task.end).filter(Boolean).sort();
  const firstDate = starts[0];
  const lastDate = ends[ends.length - 1];
  const people = data.members.length;
  const lead = data.members.find((member) => member.id === data.leadId) ?? data.members[0];

  return (
    <>
      <div className="pp-doc-head">
        <div className="pp-doc-title">
          <button
            type="button"
            className="pp-doc-icon"
            aria-label="Changer l'icône et les couleurs du projet"
            title="Personnaliser l'apparence"
            onClick={openAppearance}
          >
            {appearance.icon}
          </button>
          <div className="pp-doc-title-copy">
            <div className="pp-doc-title-line">
              <h1>{data.projectName}</h1>
              <span className="pp-doc-kind">Projet</span>
              <div className="pp-project-menu-wrap">
                <button
                  type="button"
                  className="pp-doc-icon-btn"
                  aria-label="Options du projet"
                  aria-expanded={projectMenu}
                  onClick={() => setProjectMenu((value) => !value)}
                >
                  <WIcon name="more" size={17} />
                </button>
                {projectMenu && (
                  <div className="ws-popover pp-project-popover">
                    <button
                      type="button"
                      onClick={() => {
                        setProjectMenu(false);
                        window.dispatchEvent(new CustomEvent("pp:help"));
                      }}
                    >
                      <WIcon name="info" size={15} />
                      Aide et raccourcis
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setProjectMenu(false);
                        window.dispatchEvent(new CustomEvent("pp:rename-request"));
                      }}
                    >
                      <WIcon name="type" size={15} />
                      Renommer le projet
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setProjectMenu(false);
                        openTeam();
                      }}
                    >
                      <WIcon name="users" size={15} />
                      Responsables &amp; équipe
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setProjectMenu(false);
                        onExport();
                      }}
                    >
                      <WIcon name="download" size={15} />
                      Exporter une copie
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setProjectMenu(false);
                        if (typeof window !== "undefined" && navigator.clipboard) {
                          navigator.clipboard.writeText(window.location.href).catch(() => undefined);
                        }
                        notify("Lien du projet copié.");
                      }}
                    >
                      <WIcon name="copy" size={15} />
                      Copier le lien
                    </button>
                  </div>
                )}
              </div>
            </div>

            <div className="pp-doc-meta">
              <span className="pp-doc-state">
                <span className="pp-doc-state-dot" />
                En cours
              </span>
              {firstDate && lastDate ? (
                <span className="pp-doc-meta-item">
                  <WIcon name="calendar" size={14} />
                  {formatShort(firstDate)} → {formatShort(lastDate)}
                </span>
              ) : (
                <span className="pp-doc-meta-item">
                  <WIcon name="calendar" size={14} />
                  Dates à définir
                </span>
              )}
              {lead && (
                <button
                  type="button"
                  className="pp-doc-meta-item pp-doc-lead"
                  onClick={openTeam}
                  title="Personnaliser les responsables du projet"
                >
                  <span className="pp-doc-lead-avatar" style={{ background: lead.color }}>
                    {lead.initials}
                  </span>
                  <span className="pp-doc-lead-copy">
                    <strong>{lead.name}</strong>
                    <small>{lead.role}</small>
                  </span>
                </button>
              )}
              <span className="pp-doc-meta-item">
                <WIcon name="checklist" size={14} />
                {done}/{data.tasks.length} tâches terminées
              </span>
              <button
                type="button"
                className="pp-doc-meta-item pp-doc-people pp-doc-meta-optional"
                onClick={openTeam}
                title="Gérer l'équipe et les responsables"
              >
                <WIcon name="users" size={14} />
                {people || 0} personne{people > 1 ? "s" : ""}
              </button>
              <span className="pp-doc-description">{data.projectDescription}</span>
            </div>
          </div>
        </div>

        <div className="pp-doc-actions">
          <button
            type="button"
            className="pp-doc-icon-btn pp-doc-search"
            aria-label="Rechercher dans le projet"
            title="Rechercher (Ctrl+K)"
            onClick={openPalette}
          >
            <WIcon name="search" size={17} />
          </button>
          <button
            type="button"
            className="ws-btn ws-btn--ghost"
            aria-label="Exporter le projet"
            onClick={onExport}
          >
            <WIcon name="download" size={16} />
            <span className="pp-btn-label">Exporter</span>
          </button>
          <button
            type="button"
            className="ws-btn ws-btn--primary"
            aria-label="Nouveau document"
            onClick={onNewPage}
          >
            <WIcon name="plus" size={16} />
            <span className="pp-btn-label">Nouveau document</span>
          </button>
        </div>
      </div>

      <div className="pp-tabstrip">
        <div
          className="pp-tabstrip-scroll"
          role="tablist"
          aria-label="Vues du projet"
          ref={tabstripRef}
          onWheel={(event) => {
            if (Math.abs(event.deltaY) > Math.abs(event.deltaX)) {
              event.currentTarget.scrollLeft += event.deltaY;
            }
          }}
        >
          {TABS.map((tab) => (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={view === tab.id}
              className={`pp-tab${view === tab.id ? " is-active" : ""}`}
              onClick={() => {
                setMineOnly(false);
                setView(tab.id);
              }}
            >
              <WIcon name={tab.icon} size={15} />
              {tab.label}
              {tab.id === "kanban" && mineOnly && <span className="pp-tab-dot" />}
            </button>
          ))}
        </div>
        <div className="pp-tabstrip-spacer" />
        <button
          type="button"
          className="pp-tabstrip-action"
          onClick={() => newTask("todo")}
          title="Nouvelle tâche (N)"
          aria-label="Nouvelle tâche"
        >
          <WIcon name="plus" size={14} />
          <span>Nouvelle tâche</span>
        </button>
      </div>
    </>
  );
}
