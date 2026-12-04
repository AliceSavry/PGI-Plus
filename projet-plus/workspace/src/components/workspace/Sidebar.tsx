"use client";

import { useState } from "react";
import { useWorkspace, type ViewId } from "./workspace-context";
import { WIcon } from "./ws-icons";
import { STATUS_META } from "@/lib/workspace-data";

const VIEW_LINKS: { id: ViewId; label: string; icon: string }[] = [
  { id: "kanban", label: "Tableau Kanban", icon: "board" },
  { id: "gantt", label: "Planning Gantt", icon: "timeline" },
  { id: "table", label: "Tableaux", icon: "table" },
  { id: "docs", label: "Documents", icon: "doc" },
  { id: "presentation", label: "Présentations", icon: "presentation" },
  { id: "charts", label: "Graphiques", icon: "chart" },
  { id: "veille", label: "Veille & curation", icon: "rss" },
  { id: "crm", label: "Gestion Plus", icon: "building" },
];

export function Sidebar({ onClose }: { onClose?: () => void }) {
  const {
    data,
    appearance,
    view,
    setView,
    addPage,
    openPage,
    openPalette,
    mineOnly,
    setMineOnly,
    notify,
    openTeam,
    saveNow,
    decks,
    selectedDeckId,
    addDeck,
    openDeck,
  } = useWorkspace();
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [pagesOpen, setPagesOpen] = useState(true);

  const currentUser =
    data.members.find((member) => member.id === data.leadId) ?? data.members[0];

  return (
    <aside className="ws-sidebar">
      <div className="ws-sidebar-top">
        <button type="button" className="ws-workspace" aria-label="Changer d'espace">
          <span className="ws-workspace-mark">P+</span>
          <span className="ws-workspace-text">
            <strong>Projet Plus</strong>
            <small>Espace local</small>
          </span>
          <WIcon name="chevronDown" size={16} />
        </button>
        <button
          type="button"
          className="ws-search"
          onClick={openPalette}
          aria-label="Rechercher dans l'espace"
        >
          <WIcon name="search" size={17} />
          <span>Rechercher</span>
          <kbd>⌘K</kbd>
        </button>
      </div>

      <div className="ws-sidebar-scroll">
        <nav className="ws-nav" aria-label="Navigation de l'espace">
          <button
            type="button"
            className={`ws-nav-item${view === "dashboard" && !mineOnly ? " is-active" : ""}`}
            onClick={() => {
              setMineOnly(false);
              setView("dashboard");
              onClose?.();
            }}
          >
            <WIcon name="home" size={18} />
            Tableau de bord
          </button>
          <button
            type="button"
            className={`ws-nav-item${mineOnly ? " is-active" : ""}`}
            onClick={() => {
              setMineOnly(true);
              setView("kanban");
              onClose?.();
            }}
          >
            <WIcon name="checklist" size={18} />
            Mon travail
            <span className="ws-nav-count">
              {data.tasks.filter((task) => task.assignee === currentUser.id && task.status !== "done").length}
            </span>
          </button>
          <button
            type="button"
            className="ws-nav-item"
            onClick={() => {
              setMineOnly(false);
              setView("kanban");
              onClose?.();
            }}
          >
            <WIcon name="target" size={18} />
            Toutes les tâches
            <span className="ws-nav-count">{data.tasks.length}</span>
          </button>
          <button
            type="button"
            className="ws-nav-item"
            onClick={() => {
              openTeam();
              onClose?.();
            }}
          >
            <WIcon name="users" size={18} />
            Équipe &amp; responsables
            <span className="ws-nav-count">{data.members.length}</span>
          </button>
        </nav>

        <div className="ws-sidebar-section">
          <div className="ws-sidebar-heading">
            <span>Projet</span>
            <button
              type="button"
              aria-label="Nouveau projet"
              title="Nouveau projet"
              onClick={() => window.dispatchEvent(new CustomEvent("pp:new-project"))}
            >
              <WIcon name="plus" size={15} />
            </button>
          </div>
          <button
            type="button"
            className="ws-project"
            onClick={() => {
              setMineOnly(false);
              setView("dashboard");
              onClose?.();
            }}
          >
            <span className="ws-project-emoji">{appearance.icon}</span>
            <span className="ws-project-name">{data.projectName}</span>
          </button>
          <div className="ws-view-links">
            {VIEW_LINKS.map((item) => (
              <button
                key={item.id}
                type="button"
                className={`ws-view-link${view === item.id ? " is-active" : ""}`}
                onClick={() => {
                  setMineOnly(false);
                  setView(item.id);
                  onClose?.();
                }}
              >
                <WIcon name={item.icon} size={16} />
                {item.label}
              </button>
            ))}
          </div>
        </div>

        <div className="ws-sidebar-section">
          <div className="ws-sidebar-heading">
            <button
              type="button"
              className="ws-heading-toggle"
              aria-expanded={pagesOpen}
              onClick={() => setPagesOpen((value) => !value)}
            >
              <WIcon name={pagesOpen ? "chevronDown" : "chevronRight"} size={14} />
              Documents
            </button>
            <button
              type="button"
              aria-label="Nouveau document"
              onClick={() => {
                const id = addPage();
                openPage(id);
                onClose?.();
              }}
            >
              <WIcon name="plus" size={15} />
            </button>
          </div>
          {pagesOpen && (
            <div className="ws-page-list">
              {data.pages.map((page) => (
                <button
                  key={page.id}
                  type="button"
                  className={`ws-page-link${
                    view === "docs" && data.selectedPageId === page.id ? " is-active" : ""
                  }`}
                  onClick={() => {
                    openPage(page.id);
                    onClose?.();
                  }}
                >
                  <span className="ws-page-emoji">{page.emoji}</span>
                  <span>{page.title || "Sans titre"}</span>
                </button>
              ))}
              <button
                type="button"
                className="ws-page-add"
                onClick={() => {
                  const id = addPage();
                  openPage(id);
                  onClose?.();
                }}
              >
                <WIcon name="plus" size={14} />
                Nouveau document
              </button>
            </div>
          )}
        </div>

        <div className="ws-sidebar-section">
          <div className="ws-sidebar-heading">
            <span>Présentations</span>
            <button
              type="button"
              aria-label="Nouvelle présentation"
              title="Nouvelle présentation"
              onClick={() => {
                const id = addDeck("Présentation sans titre");
                openDeck(id);
                onClose?.();
              }}
            >
              <WIcon name="plus" size={15} />
            </button>
          </div>
          <div className="ws-page-list">
            {decks.map((deck) => (
              <button
                key={deck.id}
                type="button"
                className={`ws-page-link${
                  view === "presentation" && selectedDeckId === deck.id ? " is-active" : ""
                }`}
                onClick={() => {
                  openDeck(deck.id);
                  onClose?.();
                }}
              >
                <span className="ws-page-emoji">📽️</span>
                <span>{deck.title || "Sans titre"}</span>
                <span className="ws-deck-count">{deck.slides.length}</span>
              </button>
            ))}
            <button
              type="button"
              className="ws-page-add"
              onClick={() => {
                window.dispatchEvent(new CustomEvent("pp:import"));
                onClose?.();
              }}
            >
              <WIcon name="upload" size={14} />
              Importer un fichier
            </button>
          </div>
        </div>

        <div className="ws-sidebar-section ws-sidebar-team">
          <div className="ws-sidebar-heading">
            <span>Équipe &amp; responsables</span>
            <button type="button" aria-label="Gérer l'équipe" title="Gérer l'équipe" onClick={openTeam}>
              <WIcon name="userPlus" size={15} />
            </button>
          </div>
          <button type="button" className="ws-team" onClick={openTeam} title="Personnaliser les responsables">
            {data.members.slice(0, 4).map((member) => (
              <span className="ws-team-member" key={member.id} title={`${member.name} · ${member.role}`}>
                <span className="ws-avatar" style={{ background: member.color }}>
                  {member.initials}
                </span>
                {member.name.split(" ")[0]}
              </span>
            ))}
            {data.members.length > 4 && (
              <span className="ws-team-more">+{data.members.length - 4}</span>
            )}
            <span className="ws-team-manage">Gérer</span>
          </button>
        </div>
      </div>

      <div className="ws-sidebar-bottom">
        <div className="ws-settings-wrap">
          <button
            type="button"
            className="ws-nav-item"
            aria-expanded={settingsOpen}
            onClick={() => setSettingsOpen((value) => !value)}
          >
            <WIcon name="settings" size={17} />
            Paramètres
            <WIcon name={settingsOpen ? "chevronDown" : "chevronRight"} size={14} className="ws-nav-end" />
          </button>
          {settingsOpen && (
            <div className="ws-settings-menu">
              <button
                type="button"
                onClick={() => {
                  setSettingsOpen(false);
                  saveNow();
                }}
              >
                Enregistrer maintenant
              </button>
              <button
                type="button"
                onClick={() => {
                  setSettingsOpen(false);
                  openTeam();
                }}
              >
                Responsables &amp; équipe
              </button>
              <button
                type="button"
                onClick={() => {
                  setSettingsOpen(false);
                  window.dispatchEvent(new CustomEvent("pp:appearance"));
                }}
              >
                Apparence et icône
              </button>
              <button
                type="button"
                onClick={() => {
                  setSettingsOpen(false);
                  window.dispatchEvent(new CustomEvent("pp:reset"));
                }}
              >
                Réinitialiser l&apos;espace
              </button>
              <button
                type="button"
                onClick={() => {
                  setSettingsOpen(false);
                  window.dispatchEvent(new CustomEvent("pp:help"));
                }}
              >
                Raccourcis et aide
              </button>
            </div>
          )}
        </div>

        <div className="pp-local-card">
          <div className="pp-local-head">
            <span className="pp-local-mark">
              <WIcon name="check" size={14} />
            </span>
            <span>
              <strong>Base locale</strong>
              <small>Sauvegarde automatique</small>
            </span>
          </div>
          <button type="button" className="pp-local-btn" onClick={saveNow}>
            Enregistrer
          </button>
          <button
            type="button"
            className="pp-local-btn pp-local-btn--ghost"
            onClick={() => window.dispatchEvent(new CustomEvent("pp:new-project"))}
          >
            Nouveau projet
          </button>
        </div>

        <div className="pp-sidebar-version">
          <span>Projet Plus {process.env.NEXT_PUBLIC_PROJET_PLUS_VERSION}</span>
          <span>Aucun compte</span>
        </div>
      </div>
    </aside>
  );
}
