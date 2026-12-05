"use client";

import { useEffect, useState } from "react";
import type { ViewId } from "./workspace-context";
import { WIcon } from "./ws-icons";

declare global {
  interface Window {
    projetPlus?: { checkForUpdates: () => Promise<void> };
  }
}

type MenuEntry =
  | {
      label: string;
      icon?: string;
      shortcut?: string;
      onClick: () => void;
      disabled?: boolean;
      checked?: boolean;
      danger?: boolean;
    }
  | { separator: true };

const VIEWS: { id: ViewId; label: string; icon: string }[] = [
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

function formatSaved(value: number | null): string {
  if (!value) return "Sauvegarde locale";
  return `Enregistré · ${new Date(value).toLocaleTimeString("fr-FR", {
    hour: "2-digit",
    minute: "2-digit",
  })}`;
}

export function AppChrome({
  projectName,
  view,
  lastSaved,
  canUndo,
  canRedo,
  railCollapsed,
  onUndo,
  onRedo,
  onSave,
  onNewProject,
  onOpenProject,
  onExport,
  onPrint,
  onReset,
  onNewPage,
  onNewTask,
  onHelp,
  onSelectView,
  onToggleRail,
  onOpenPalette,
  onNotify,
}: {
  projectName: string;
  view: ViewId;
  lastSaved: number | null;
  canUndo: boolean;
  canRedo: boolean;
  railCollapsed: boolean;
  onUndo: () => void;
  onRedo: () => void;
  onSave: () => void;
  onNewProject: (name: string, template: "sample" | "blank") => void;
  onOpenProject: () => void;
  onExport: () => void;
  onPrint: () => void;
  onReset: () => void;
  onNewPage: () => void;
  onNewTask: () => void;
  onHelp: () => void;
  onSelectView: (view: ViewId) => void;
  onToggleRail: () => void;
  onOpenPalette: () => void;
  onNotify: (message: string) => void;
}) {
  const [openMenu, setOpenMenu] = useState<string | null>(null);
  const [mobileMenu, setMobileMenu] = useState(false);
  const [newProjectOpen, setNewProjectOpen] = useState(false);
  const [resetOpen, setResetOpen] = useState(false);
  const [aboutOpen, setAboutOpen] = useState(false);
  const [renameOpen, setRenameOpen] = useState(false);
  const [renameDraft, setRenameDraft] = useState("");
  const [projectDraft, setProjectDraft] = useState("Mon nouveau projet");
  const [template, setTemplate] = useState<"blank" | "sample">("blank");

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpenMenu(null);
        setMobileMenu(false);
        setNewProjectOpen(false);
        setResetOpen(false);
        setAboutOpen(false);
        setRenameOpen(false);
      }
    };
    const onNewProject = () => {
      setProjectDraft("Mon nouveau projet");
      setTemplate("blank");
      setNewProjectOpen(true);
    };
    const onResetRequest = () => setResetOpen(true);
    window.addEventListener("keydown", onKey);
    window.addEventListener("pp:new-project", onNewProject);
    window.addEventListener("pp:reset", onResetRequest);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("pp:new-project", onNewProject);
      window.removeEventListener("pp:reset", onResetRequest);
    };
  }, []);

  useEffect(() => {
    const onRenameRequest = () => {
      setRenameDraft(projectName);
      setRenameOpen(true);
    };
    window.addEventListener("pp:rename-request", onRenameRequest);
    return () => window.removeEventListener("pp:rename-request", onRenameRequest);
  }, [projectName]);

  const closeMenus = () => {
    setOpenMenu(null);
    setMobileMenu(false);
  };

  const run = (action: () => void) => {
    closeMenus();
    action();
  };

  const toggleFullscreen = () => {
    if (typeof document === "undefined") return;
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen?.().catch(() => {
        onNotify("Le plein écran n’est pas disponible pour cette fenêtre.");
      });
    } else {
      document.exitFullscreen?.().catch(() => undefined);
    }
  };

  const menuEntries: Record<string, MenuEntry[]> = {
    fichier: [
      {
        label: "Nouveau projet…",
        icon: "doc",
        onClick: () => {
          setProjectDraft("Mon nouveau projet");
          setTemplate("blank");
          setNewProjectOpen(true);
        },
      },
      { label: process.env.NEXT_PUBLIC_PROJET_PLUS_BASE ? "Ouvrir une copie…" : "Ouvrir un projet…", icon: "download", onClick: onOpenProject },
      { separator: true },
      {
        label: "Importer depuis Notion, Word, PDF…",
        icon: "upload",
        onClick: () => window.dispatchEvent(new CustomEvent("pp:import")),
      },
      { separator: true },
      { label: "Enregistrer", icon: "check", shortcut: "Ctrl S", onClick: onSave },
      { label: process.env.NEXT_PUBLIC_PROJET_PLUS_BASE ? "Enregistrer une copie" : "Exporter une copie", icon: "download", onClick: onExport },
      { label: "Imprimer / PDF", icon: "doc", shortcut: "Ctrl P", onClick: onPrint },
      { separator: true },
      {
        label: "Réinitialiser l'espace…",
        icon: "refresh",
        onClick: () => setResetOpen(true),
        danger: true,
      },
    ],
    edition: [
      {
        label: "Annuler",
        icon: "undo",
        shortcut: "Ctrl Z",
        onClick: onUndo,
        disabled: !canUndo,
      },
      {
        label: "Rétablir",
        icon: "redo",
        shortcut: "Ctrl Y",
        onClick: onRedo,
        disabled: !canRedo,
      },
      { separator: true },
      {
        label: "Rechercher dans le projet",
        icon: "search",
        shortcut: "Ctrl K",
        onClick: onOpenPalette,
      },
      { label: "Nouveau document", icon: "doc", onClick: onNewPage },
      { label: "Nouvelle tâche", icon: "checklist", onClick: onNewTask },
    ],
    affichage: [
      ...VIEWS.map((item) => ({
        label: item.label,
        icon: item.icon,
        onClick: () => onSelectView(item.id),
        checked: view === item.id,
      })),
      { separator: true },
      {
        label: railCollapsed ? "Afficher la navigation" : "Masquer la navigation",
        icon: "panelLeft",
        onClick: onToggleRail,
      },
      { label: "Plein écran", icon: "external", onClick: toggleFullscreen },
    ],
    insertion: [
      { label: "Nouvelle tâche", icon: "checklist", onClick: onNewTask },
      { label: "Nouveau document", icon: "doc", onClick: onNewPage },
      {
        label: "Importer un fichier…",
        icon: "upload",
        onClick: () => window.dispatchEvent(new CustomEvent("pp:import")),
      },
      { separator: true },
      { label: "Nouveau graphique", icon: "chart", onClick: () => onSelectView("charts") },
      { label: "Nouvelle formule", icon: "table", onClick: () => onSelectView("table") },
    ],
    aide: [
      { label: "Aide et raccourcis", icon: "info", shortcut: "?", onClick: onHelp },
      {
        label: "Vérifier les mises à jour…",
        icon: "refresh",
        onClick: () => {
          if (!window.projetPlus) {
            window.open("https://alicesavry.github.io/PGI-Plus/#projet-plus", "_blank", "noopener");
            return;
          }
          void window.projetPlus.checkForUpdates().catch(() => {
            onNotify("Impossible de vérifier les mises à jour.");
          });
        },
      },
      { label: "À propos de Projet Plus", icon: "sparkles", onClick: () => setAboutOpen(true) },
    ],
  };

  const menus = [
    { id: "fichier", label: "Fichier" },
    { id: "edition", label: "Édition" },
    { id: "affichage", label: "Affichage" },
    { id: "insertion", label: "Insertion" },
    { id: "aide", label: "Aide" },
  ];

  const renderMenu = (id: string) => {
    const entries = menuEntries[id] ?? [];
    return (
      <div className="pp-menu-pop" role="menu" aria-label={id}>
        {entries.map((entry, index) =>
          "separator" in entry ? (
            <div className="pp-menu-sep" key={`sep-${index}`} />
          ) : (
            <button
              type="button"
              role="menuitem"
              key={entry.label}
              className={`pp-menu-item${entry.danger ? " is-danger" : ""}`}
              disabled={entry.disabled}
              onClick={() => run(entry.onClick)}
            >
              {entry.icon && <WIcon name={entry.icon} size={15} />}
              <span>{entry.label}</span>
              {entry.checked && <WIcon name="check" size={14} className="pp-menu-check" />}
              {entry.shortcut && <kbd>{entry.shortcut}</kbd>}
            </button>
          ),
        )}
      </div>
    );
  };

  return (
    <>
      <header className="pp-titlebar">
        <div className="pp-titlebar-left">
          <button
            type="button"
            className="pp-titlebar-icon pp-rail-toggle"
            aria-label={railCollapsed ? "Afficher la navigation" : "Masquer la navigation"}
            title={railCollapsed ? "Afficher la navigation" : "Masquer la navigation"}
            onClick={onToggleRail}
          >
            <WIcon name="panelLeft" size={17} />
          </button>
          <div className="pp-brand" title="Projet Plus — application locale">
            <span className="pp-brand-logo">P+</span>
            <span className="pp-brand-text">
              <strong>Projet Plus</strong>
              <small>Gestion de projet</small>
            </span>
          </div>

          <nav className="pp-menubar" aria-label="Menus de l'application">
            {menus.map((menu) => (
              <div className="pp-menu-wrap" key={menu.id}>
                <button
                  type="button"
                  className={`pp-menubar-btn${openMenu === menu.id ? " is-open" : ""}`}
                  aria-haspopup="menu"
                  aria-expanded={openMenu === menu.id}
                  onClick={() => setOpenMenu((current) => (current === menu.id ? null : menu.id))}
                >
                  {menu.label}
                </button>
                {openMenu === menu.id && renderMenu(menu.id)}
              </div>
            ))}
          </nav>

          <button
            type="button"
            className="pp-titlebar-icon pp-mobile-menu-btn"
            aria-label="Ouvrir le menu de l'application"
            aria-expanded={mobileMenu}
            onClick={() => setMobileMenu((value) => !value)}
          >
            <WIcon name={mobileMenu ? "close" : "menu"} size={19} />
          </button>
        </div>

        <button
          type="button"
          className="pp-doc-pill"
          onClick={() => onSelectView("dashboard")}
          title="Projet ouvert"
        >
          <span className="pp-doc-pill-dot" />
          <span>{projectName}</span>
          <WIcon name="chevronDown" size={13} />
        </button>

        <div className="pp-titlebar-spacer" />

        <button type="button" className="pp-search-pill" onClick={onOpenPalette}>
          <WIcon name="search" size={15} />
          <span>Rechercher dans le projet…</span>
          <kbd>Ctrl K</kbd>
        </button>

        <span className="pp-save-chip" title="Toutes les modifications sont enregistrées sur cet ordinateur">
          <span className="pp-save-dot" />
          {formatSaved(lastSaved)}
        </span>

        <div className="pp-titlebar-actions">
          <button
            type="button"
            className="pp-titlebar-icon"
            aria-label="Annuler"
            title="Annuler (Ctrl+Z)"
            disabled={!canUndo}
            onClick={onUndo}
          >
            <WIcon name="undo" size={17} />
          </button>
          <button
            type="button"
            className="pp-titlebar-icon"
            aria-label="Rétablir"
            title="Rétablir (Ctrl+Y)"
            disabled={!canRedo}
            onClick={onRedo}
          >
            <WIcon name="redo" size={17} />
          </button>
          <button
            type="button"
            className="pp-titlebar-icon pp-help-icon"
            aria-label="Aide"
            title="Aide et raccourcis"
            onClick={onHelp}
          >
            <span className="pp-help-mark">?</span>
          </button>
          <button
            type="button"
            className="pp-titlebar-icon pp-fullscreen"
            aria-label="Plein écran"
            title="Plein écran"
            onClick={toggleFullscreen}
          >
            <WIcon name="external" size={16} />
          </button>
          <button
            type="button"
            className="pp-local-avatar"
            title="Données locales — aucun compte requis"
            aria-label="À propos et données locales"
            onClick={() => setAboutOpen(true)}
          >
            PL
          </button>
        </div>
      </header>

      {openMenu && <button type="button" className="pp-menu-scrim" aria-label="Fermer le menu" onClick={closeMenus} />}

      {mobileMenu && (
        <>
          <button type="button" className="pp-menu-scrim" aria-label="Fermer le menu" onClick={closeMenus} />
          <div className="pp-mobile-sheet" role="dialog" aria-label="Menu de l'application">
            <div className="pp-mobile-sheet-head">
              <span>
                <span className="pp-brand-logo pp-brand-logo--sm">P+</span>
                Projet Plus
              </span>
              <button type="button" className="pp-titlebar-icon" aria-label="Fermer" onClick={closeMenus}>
                <WIcon name="close" size={18} />
              </button>
            </div>
            {menus.slice(0, 5).map((menu) => (
              <section className="pp-mobile-group" key={menu.id}>
                <p>{menu.label}</p>
                {(menuEntries[menu.id] ?? []).map((entry, index) =>
                  "separator" in entry ? null : (
                    <button
                      type="button"
                      key={`${menu.id}-${entry.label}`}
                      disabled={entry.disabled}
                      onClick={() => run(entry.onClick)}
                    >
                      {entry.icon && <WIcon name={entry.icon} size={16} />}
                      <span>{entry.label}</span>
                      {entry.checked && <WIcon name="check" size={14} className="pp-menu-check" />}
                    </button>
                  ),
                )}
              </section>
            ))}
          </div>
        </>
      )}

      {renameOpen && (
        <div
          className="pp-dialog-scrim"
          role="dialog"
          aria-modal="true"
          aria-labelledby="pp-rename-title"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setRenameOpen(false);
          }}
        >
          <form
            className="pp-dialog pp-rename-dialog"
            onSubmit={(event) => {
              event.preventDefault();
              const name = renameDraft.trim();
              if (name) {
                window.dispatchEvent(new CustomEvent("pp:rename", { detail: name }));
              }
              setRenameOpen(false);
            }}
          >
            <div className="pp-dialog-head">
              <div>
                <p className="pp-dialog-eyebrow">Projet</p>
                <h2 id="pp-rename-title">Renommer le projet</h2>
              </div>
              <button
                type="button"
                className="pp-dialog-close"
                aria-label="Fermer"
                onClick={() => setRenameOpen(false)}
              >
                <WIcon name="close" size={18} />
              </button>
            </div>
            <label className="pp-field">
              <span>Nom du projet</span>
              <input
                autoFocus
                value={renameDraft}
                onChange={(event) => setRenameDraft(event.target.value)}
                placeholder="Nom du projet"
              />
            </label>
            <div className="pp-dialog-actions">
              <button type="button" className="ws-btn ws-btn--ghost" onClick={() => setRenameOpen(false)}>
                Annuler
              </button>
              <button type="submit" className="ws-btn ws-btn--primary">
                Renommer
              </button>
            </div>
          </form>
        </div>
      )}

      {resetOpen && (
        <div
          className="pp-dialog-scrim"
          role="dialog"
          aria-modal="true"
          aria-labelledby="pp-reset-title"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setResetOpen(false);
          }}
        >
          <div className="pp-dialog pp-reset-dialog">
            <div className="pp-dialog-head">
              <div>
                <p className="pp-dialog-eyebrow">Fichier</p>
                <h2 id="pp-reset-title">Réinitialiser l&apos;espace</h2>
              </div>
              <button
                type="button"
                className="pp-dialog-close"
                aria-label="Fermer"
                onClick={() => setResetOpen(false)}
              >
                <WIcon name="close" size={18} />
              </button>
            </div>
            <p className="pp-about-copy">
              L&apos;espace reviendra au projet exemple « Lancement Projet Plus ». Toutes vos
              tâches, pages et formules locales seront remplacées.
            </p>
            <p className="pp-dialog-note">
              Pensez à exporter une copie depuis Fichier &gt; Exporter une copie avant de
              continuer.
            </p>
            <div className="pp-dialog-actions">
              <button type="button" className="ws-btn ws-btn--ghost" onClick={() => setResetOpen(false)}>
                Annuler
              </button>
              <button
                type="button"
                className="ws-btn ws-btn--primary"
                onClick={() => {
                  setResetOpen(false);
                  onReset();
                }}
              >
                Réinitialiser
              </button>
            </div>
          </div>
        </div>
      )}

      {newProjectOpen && (
        <div
          className="pp-dialog-scrim"
          role="dialog"
          aria-modal="true"
          aria-labelledby="pp-new-title"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setNewProjectOpen(false);
          }}
        >
          <form
            className="pp-dialog pp-new-dialog"
            onSubmit={(event) => {
              event.preventDefault();
              const name = projectDraft.trim() || "Nouveau projet";
              setNewProjectOpen(false);
              onNewProject(name, template);
            }}
          >
            <div className="pp-dialog-head">
              <div>
                <p className="pp-dialog-eyebrow">Fichier</p>
                <h2 id="pp-new-title">Nouveau projet</h2>
              </div>
              <button
                type="button"
                className="pp-dialog-close"
                aria-label="Fermer"
                onClick={() => setNewProjectOpen(false)}
              >
                <WIcon name="close" size={18} />
              </button>
            </div>

            <label className="pp-field">
              <span>Nom du projet</span>
              <input
                autoFocus
                value={projectDraft}
                onChange={(event) => setProjectDraft(event.target.value)}
                placeholder="Ex. Refonte du site vitrine"
              />
            </label>

            <fieldset className="pp-template-choice">
              <legend>Comment démarrer ?</legend>
              <label className={template === "blank" ? "is-selected" : ""}>
                <input
                  type="radio"
                  name="template"
                  value="blank"
                  checked={template === "blank"}
                  onChange={() => setTemplate("blank")}
                />
                <span>
                  <strong>Projet vierge</strong>
                  <small>Une page d'accueil et un espace vide, prêt à être rempli.</small>
                </span>
              </label>
              <label className={template === "sample" ? "is-selected" : ""}>
                <input
                  type="radio"
                  name="template"
                  value="sample"
                  checked={template === "sample"}
                  onChange={() => setTemplate("sample")}
                />
                <span>
                  <strong>Reprendre le projet exemple</strong>
                  <small>15 tâches, un budget, un planning et des pages de démonstration.</small>
                </span>
              </label>
            </fieldset>

            <p className="pp-dialog-note">
              Le projet actuellement ouvert sera remplacé. Exportez une copie depuis Fichier si vous
              souhaitez le conserver.
            </p>

            <div className="pp-dialog-actions">
              <button type="button" className="ws-btn ws-btn--ghost" onClick={() => setNewProjectOpen(false)}>
                Annuler
              </button>
              <button type="submit" className="ws-btn ws-btn--primary">
                Créer le projet
              </button>
            </div>
          </form>
        </div>
      )}

      {aboutOpen && (
        <div
          className="pp-dialog-scrim"
          role="dialog"
          aria-modal="true"
          aria-labelledby="pp-about-title"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setAboutOpen(false);
          }}
        >
          <div className="pp-dialog pp-about-dialog">
            <div className="pp-dialog-head">
              <div className="pp-about-brand">
                <span className="pp-brand-logo pp-brand-logo--lg">P+</span>
                <div>
                  <h2 id="pp-about-title">Projet Plus</h2>
                  <p className="pp-dialog-eyebrow">Application de bureau</p>
                </div>
              </div>
              <button type="button" className="pp-dialog-close" aria-label="Fermer" onClick={() => setAboutOpen(false)}>
                <WIcon name="close" size={18} />
              </button>
            </div>
            <p className="pp-about-copy">
              Une application de gestion de projet simple et complète : tableaux Kanban, planning
              Gantt avec antériorités, documents modifiables comme dans un traitement de texte avec
              diagrammes, bases de données avec formules, présentations et graphiques. Vous pouvez
              importer des pages Notion, des documents Word, des PDF et des présentations PowerPoint.
            </p>
            <p className="pp-about-credits">
              Les documents s&apos;inspirent de{" "}
              <a href="https://github.com/storytold/wordcraft" target="_blank" rel="noreferrer">
                WordCraft
              </a>
              , les tableaux et bases de données de{" "}
              <a href="https://github.com/storytold/gridcraft" target="_blank" rel="noreferrer">
                GridCraft
              </a>
              , et les présentations de{" "}
              <a href="https://github.com/storytold/deckcraft" target="_blank" rel="noreferrer">
                DeckCraft
              </a>
              , trois projets libres d&apos;ArtCraft.
            </p>
            <ul className="pp-about-list">
              <li>
                <WIcon name="lock" size={16} />
                <span>
                  <strong>Aucun compte requis</strong>
                  Votre espace s'ouvre directement, comme un document Word.
                </span>
              </li>
              <li>
                <WIcon name="check" size={16} />
                <span>
                  <strong>Enregistré sur cet ordinateur</strong>
                  Les modifications restent sur cet ordinateur et sont sauvegardées automatiquement.
                </span>
              </li>
              <li>
                <WIcon name="download" size={16} />
                <span>
                  <strong>Vos fichiers restent à vous</strong>
                  Exportez une copie du projet en un clic et réimportez-la quand vous le souhaitez.
                </span>
              </li>
            </ul>
            <div className="pp-dialog-actions">
              <button type="button" className="ws-btn ws-btn--primary" onClick={() => setAboutOpen(false)}>
                Fermer
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
