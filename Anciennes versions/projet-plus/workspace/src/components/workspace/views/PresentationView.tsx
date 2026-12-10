"use client";

import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ChangeEvent,
  type DragEvent,
} from "react";
import { createPortal } from "react-dom";
import { useWorkspace } from "../workspace-context";
import { WIcon } from "../ws-icons";
import { SlideCanvas, themeStyle } from "./SlideCanvas";
import { DiagramDialog, type DiagramValue } from "../DiagramDialog";
import {
  DECK_THEMES,
  SLIDE_LAYOUTS,
  deckTheme,
  defaultSlideDiagram,
  htmlToLines,
  slideTitleText,
  type Deck,
  type Slide,
  type SlideLayout,
  type SlideTransition,
} from "@/lib/presentation-data";
import { downloadDeck } from "@/lib/pptx";
import { diagramType } from "@/lib/diagrams";

type TabId = "accueil" | "insertion" | "diaporama" | "affichage";

const TABS: { id: TabId; label: string }[] = [
  { id: "accueil", label: "Accueil" },
  { id: "insertion", label: "Insertion" },
  { id: "diaporama", label: "Diaporama" },
  { id: "affichage", label: "Affichage" },
];

const TRANSITIONS: { id: SlideTransition; label: string }[] = [
  { id: "none", label: "Aucune" },
  { id: "fade", label: "Fondu" },
  { id: "slide", label: "Glissement" },
  { id: "zoom", label: "Zoom" },
];

/* ------------------------------------------------------------
   Small ribbon building blocks (same look as WordCraft)
   ------------------------------------------------------------ */

function RibbonGroup({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="wc-group">
      <div className="wc-group-body">{children}</div>
      <span className="wc-group-label">{label}</span>
    </div>
  );
}

function RibbonButton({
  icon,
  label,
  onClick,
  title,
  active,
  disabled,
}: {
  icon?: string;
  label: string;
  onClick?: () => void;
  title?: string;
  active?: boolean;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      className={`wc-rb${active ? " is-active" : ""}`}
      title={title ?? label}
      disabled={disabled}
      onMouseDown={(event) => event.preventDefault()}
      onClick={onClick}
    >
      {icon && <WIcon name={icon} size={15} />}
      <span>{label}</span>
    </button>
  );
}

function RibbonIcon({
  icon,
  label,
  onClick,
  active,
}: {
  icon: string;
  label: string;
  onClick?: () => void;
  active?: boolean;
}) {
  return (
    <button
      type="button"
      className={`wc-ib${active ? " is-active" : ""}`}
      aria-label={label}
      title={label}
      onMouseDown={(event) => event.preventDefault()}
      onClick={onClick}
    >
      <WIcon name={icon} size={17} />
    </button>
  );
}

function RibbonBig({
  icon,
  label,
  onClick,
  active,
}: {
  icon: string;
  label: string;
  onClick?: () => void;
  active?: boolean;
}) {
  return (
    <button
      type="button"
      className={`wc-big${active ? " is-active" : ""}`}
      onMouseDown={(event) => event.preventDefault()}
      onClick={onClick}
    >
      <span className="wc-big-icon">
        <WIcon name={icon} size={22} />
      </span>
      <span>{label}</span>
    </button>
  );
}

function LayoutGlyph({ layout }: { layout: SlideLayout }) {
  return (
    <span className={`dk-lg dk-lg--${layout}`} aria-hidden="true">
      <span />
      <span />
      <span />
    </span>
  );
}

/* ------------------------------------------------------------
   Presenter mode
   ------------------------------------------------------------ */

function PresentOverlay({
  deck,
  start,
  onClose,
}: {
  deck: Deck;
  start: number;
  onClose: () => void;
}) {
  const theme = deckTheme(deck.theme);
  const [index, setIndex] = useState(Math.min(Math.max(start, 0), deck.slides.length - 1));
  const [notes, setNotes] = useState(false);
  const [black, setBlack] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const rootRef = useRef<HTMLDivElement>(null);
  const slide = deck.slides[index];

  const next = useCallback(() => {
    setIndex((value) => Math.min(deck.slides.length - 1, value + 1));
  }, [deck.slides.length]);
  const previous = useCallback(() => {
    setIndex((value) => Math.max(0, value - 1));
  }, []);

  useEffect(() => {
    const timer = window.setInterval(() => setSeconds((value) => value + 1), 1000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    const element = rootRef.current;
    if (!element) return;
    element.requestFullscreen?.().catch(() => undefined);
  }, []);

  const close = useCallback(() => {
    if (typeof document !== "undefined" && document.fullscreenElement) {
      document.exitFullscreen?.().catch(() => undefined);
    }
    onClose();
  }, [onClose]);

  useEffect(() => {
    const onFullscreenChange = () => {
      if (!document.fullscreenElement) onClose();
    };
    document.addEventListener("fullscreenchange", onFullscreenChange);
    return () => document.removeEventListener("fullscreenchange", onFullscreenChange);
  }, [onClose]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const key = event.key;
      if (["ArrowRight", "ArrowDown", "PageDown", " ", "Enter"].includes(key)) {
        event.preventDefault();
        setBlack(false);
        next();
      } else if (["ArrowLeft", "ArrowUp", "PageUp", "Backspace"].includes(key)) {
        event.preventDefault();
        setBlack(false);
        previous();
      } else if (key === "Home") {
        event.preventDefault();
        setIndex(0);
      } else if (key === "End") {
        event.preventDefault();
        setIndex(deck.slides.length - 1);
      } else if (key === "Escape") {
        event.preventDefault();
        close();
      } else if (key.toLowerCase() === "n") {
        setNotes((value) => !value);
      } else if (key.toLowerCase() === "b") {
        setBlack((value) => !value);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [close, deck.slides.length, next, previous]);

  const time = `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(
    seconds % 60,
  ).padStart(2, "0")}`;

  return (
    <div className="dk-present" ref={rootRef} role="dialog" aria-label="Diaporama">
      <div className="dk-present-bar">
        <span className="dk-present-title">{deck.title}</span>
        <span className="dk-present-timer">
          <WIcon name="clock" size={14} /> {time}
        </span>
        <span className="dk-present-count">
          {index + 1} / {deck.slides.length}
        </span>
        <button
          type="button"
          className={`dk-present-btn${notes ? " is-active" : ""}`}
          onClick={() => setNotes((value) => !value)}
          title="Notes du présentateur (N)"
        >
          <WIcon name="doc" size={16} />
        </button>
        <button
          type="button"
          className="dk-present-btn"
          onClick={() => setBlack((value) => !value)}
          title="Écran noir (B)"
        >
          <WIcon name="close" size={15} />
        </button>
        <button type="button" className="dk-present-btn" onClick={close} title="Quitter (Échap)">
          <WIcon name="close" size={17} />
        </button>
      </div>

      <div className={`dk-present-stage${notes ? " has-notes" : ""}${black ? " is-black" : ""}`}>
        <div className="dk-present-frame">
          {black ? (
            <div className="dk-present-black" />
          ) : (
            <div key={slide.id} className={`dk-present-slide dk-anim-${slide.transition}`}>
              <div className="dk-present-canvas">
                <SlideCanvas
                  slide={slide}
                  theme={theme}
                  index={index}
                  total={deck.slides.length}
                  deckTitle={deck.title}
                />
              </div>
            </div>
          )}
          <button
            type="button"
            className="dk-present-zone dk-present-zone--prev"
            aria-label="Diapositive précédente"
            onClick={previous}
          />
          <button
            type="button"
            className="dk-present-zone dk-present-zone--next"
            aria-label="Diapositive suivante"
            onClick={next}
          />
        </div>
        {notes && (
          <aside className="dk-present-notes">
            <h3>Notes du présentateur</h3>
            <p>{slide.notes || "Aucune note pour cette diapositive. Ajoutez-en dans le panneau Notes de l'éditeur."}</p>
            <div className="dk-present-hint">
              <kbd>N</kbd> notes · <kbd>B</kbd> écran noir · <kbd>Échap</kbd> quitter
            </div>
          </aside>
        )}
      </div>

      <div className="dk-present-progress">
        <span style={{ width: `${((index + 1) / deck.slides.length) * 100}%` }} />
      </div>
    </div>
  );
}

/* ------------------------------------------------------------
   Notes panel (local draft, committed on blur)
   ------------------------------------------------------------ */

function NotesEditor({
  slide,
  onCommit,
}: {
  slide: Slide;
  onCommit: (value: string) => void;
}) {
  const [draft, setDraft] = useState(slide.notes);
  const slideId = slide.id;

  useEffect(() => {
    setDraft(slide.notes);
  }, [slideId, slide.notes]);

  return (
    <div className="dk-notes">
      <p className="dk-notes-hint">
        Visibles seulement par vous pendant la présentation (<kbd>N</kbd> en diaporama).
      </p>
      <textarea
        value={draft}
        placeholder="Ce que vous voulez dire à voix haute, les chiffres à citer, la transition vers la suite…"
        aria-label="Notes du présentateur"
        onChange={(event) => setDraft(event.target.value)}
        onBlur={() => onCommit(draft)}
      />
      <p className="dk-notes-count">{draft.trim() ? `${draft.trim().split(/\s+/).length} mots` : "Aucune note"}</p>
    </div>
  );
}

/* ------------------------------------------------------------
   Main editor
   ------------------------------------------------------------ */

export function PresentationView() {
  const {
    data,
    decks,
    selectedDeckId,
    addDeck,
    deleteDeck,
    duplicateDeck,
    selectDeck,
    updateDeck,
    updateSlide,
    addSlide,
    duplicateSlide,
    deleteSlide,
    moveSlide,
    notify,
    saveNow,
  } = useWorkspace();

  const deck: Deck | undefined =
    decks.find((item) => item.id === selectedDeckId) ?? decks[0];
  const slide: Slide | undefined =
    deck?.slides.find((item) => item.id === deck.selectedSlideId) ?? deck?.slides[0];
  const theme = deckTheme(deck?.theme ?? "artcraft");
  const slideIndex = deck && slide ? deck.slides.findIndex((item) => item.id === slide.id) : 0;

  const [tab, setTab] = useState<TabId>("accueil");
  const [fileMenu, setFileMenu] = useState(false);
  const [zoom, setZoom] = useState(100);
  const [fit, setFit] = useState(true);
  const [fitWidth, setFitWidth] = useState(880);
  const [showThumbs, setShowThumbs] = useState(true);
  const [showPanel, setShowPanel] = useState(true);
  const [panelTab, setPanelTab] = useState<"notes" | "infos">("notes");
  const [dragId, setDragId] = useState<string | null>(null);
  const [presenting, setPresenting] = useState(false);
  const [presentStart, setPresentStart] = useState(0);
  const [mounted, setMounted] = useState(false);
  const [diagramOpen, setDiagramOpen] = useState(false);
  const [diagramMode, setDiagramMode] = useState<"insert" | "update">("insert");
  const [diagramInitial, setDiagramInitial] = useState<Partial<DiagramValue> | undefined>(undefined);
  const imageInput = useRef<HTMLInputElement>(null);
  const frameWrap = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setMounted(true);
  }, []);

  /* Print / Export PDF shows the deck only */
  useEffect(() => {
    document.body.classList.add("dk-printing");
    return () => document.body.classList.remove("dk-printing");
  }, []);

  useEffect(() => {
    if (typeof window !== "undefined" && window.innerWidth < 1500) setShowPanel(false);
    if (typeof window !== "undefined" && window.innerWidth < 840) setShowThumbs(false);
  }, []);

  /* Fit the 16:9 slide to the space actually available (width AND height) */
  useEffect(() => {
    if (!fit) return undefined;
    const element = frameWrap.current;
    if (!element) return undefined;
    const measure = () => {
      const style = window.getComputedStyle(element);
      const paddingX =
        (parseFloat(style.paddingLeft) || 0) + (parseFloat(style.paddingRight) || 0);
      const paddingY =
        (parseFloat(style.paddingTop) || 0) + (parseFloat(style.paddingBottom) || 0);
      const width = element.clientWidth - paddingX;
      const height = element.clientHeight - paddingY;
      if (width <= 0) return;
      const byHeight = height > 0 ? (height * 16) / 9 : width;
      setFitWidth(Math.max(260, Math.min(1120, width, byHeight)));
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    window.addEventListener("resize", measure);
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", measure);
    };
  }, [fit, showThumbs, showPanel]);

  const selectSlide = useCallback(
    (slideId: string) => {
      if (!deck) return;
      updateDeck(deck.id, { selectedSlideId: slideId });
    },
    [deck, updateDeck],
  );

  const patchSlide = useCallback(
    (patch: Partial<Slide>) => {
      if (!deck || !slide) return;
      updateSlide(deck.id, slide.id, patch);
    },
    [deck, slide, updateSlide],
  );

  const newSlide = useCallback(
    (layout: SlideLayout = "bullets") => {
      if (!deck) return;
      const id = addSlide(deck.id, layout, slide?.id);
      selectSlide(id);
      notify("Diapositive ajoutée.");
    },
    [addSlide, deck, notify, selectSlide, slide?.id],
  );

  const removeSlide = useCallback(() => {
    if (!deck || !slide) return;
    if (deck.slides.length <= 1) {
      notify("Une présentation doit garder au moins une diapositive.");
      return;
    }
    if (!window.confirm("Supprimer cette diapositive ?")) return;
    deleteSlide(deck.id, slide.id);
    notify("Diapositive supprimée.");
  }, [deck, deleteSlide, notify, slide]);

  const openDiagramInsert = useCallback(() => {
    setDiagramInitial(defaultSlideDiagram());
    setDiagramMode("insert");
    setDiagramOpen(true);
  }, []);

  const openDiagramEdit = useCallback(() => {
    if (!slide) return;
    setDiagramInitial(slide.diagram ?? defaultSlideDiagram());
    setDiagramMode("update");
    setDiagramOpen(true);
  }, [slide]);

  const confirmDiagram = useCallback(
    (value: DiagramValue) => {
      if (!deck || !slide) return;
      if (diagramMode === "update") {
        updateSlide(deck.id, slide.id, { diagram: value });
        notify("Diagramme mis à jour.");
      } else {
        const id = addSlide(deck.id, "diagram", slide.id);
        updateSlide(deck.id, id, {
          diagram: value,
          title: diagramType(value.type).label,
          alt: "",
        });
        notify("Diapositive avec diagramme ajoutée.");
      }
      setDiagramOpen(false);
    },
    [addSlide, deck, diagramMode, notify, slide, updateSlide],
  );

  const deleteDiagram = useCallback(() => {
    if (!deck || !slide) return;
    patchSlide({ diagram: undefined, layout: "bullets" });
    setDiagramOpen(false);
    notify("Diagramme retiré de la diapositive.");
  }, [deck, notify, patchSlide, slide]);

  const runCommand = useCallback(
    (command: string, value?: string) => {
      const active = document.activeElement as HTMLElement | null;
      if (!active || !active.closest(".dk-slide")) {
        notify("Cliquez d'abord dans un texte de la diapositive, puis appliquez la mise en forme.");
        return;
      }
      document.execCommand(command, false, value);
      active.dispatchEvent(new Event("input", { bubbles: true }));
    },
    [notify],
  );

  const startPresentation = useCallback(
    (fromStart: boolean) => {
      if (!deck) return;
      setPresentStart(fromStart ? 0 : Math.max(0, slideIndex));
      setPresenting(true);
      if (typeof document !== "undefined" && !document.fullscreenElement) {
        document.documentElement.requestFullscreen?.().catch(() => undefined);
      }
    },
    [deck, slideIndex],
  );

  const exportPdf = useCallback(() => {
    notify("Choisissez « Enregistrer au format PDF » dans la fenêtre d'impression.");
    window.setTimeout(() => window.print(), 350);
  }, [notify]);

  const exportPptx = useCallback(() => {
    if (!deck) return;
    try {
      downloadDeck(deck);
      notify("Présentation exportée au format PowerPoint (.pptx).");
    } catch {
      notify("L'export a échoué. Réessayez après avoir enregistré votre travail.");
    }
  }, [deck, notify]);

  const importFile = useCallback(() => {
    setFileMenu(false);
    window.dispatchEvent(new CustomEvent("pp:import"));
  }, []);

  const insertImage = useCallback(
    (event: ChangeEvent<HTMLInputElement>) => {
      const file = event.target.files?.[0];
      event.target.value = "";
      if (!file || !deck || !slide) return;
      if (!/^image\/(png|jpe?g|webp)$/i.test(file.type)) {
        notify("Formats d'image acceptés : PNG, JPEG ou WebP.");
        return;
      }
      if (file.size > 12 * 1024 * 1024) {
        notify("Cette image est trop lourde (12 Mo maximum).");
        return;
      }
      const reader = new FileReader();
      reader.onload = () => {
        const source = String(reader.result);
        const image = new Image();
        image.onload = () => {
          const maxWidth = 1600;
          const maxHeight = 900;
          const ratio = Math.min(1, maxWidth / image.width, maxHeight / image.height);
          const canvas = document.createElement("canvas");
          canvas.width = Math.max(1, Math.round(image.width * ratio));
          canvas.height = Math.max(1, Math.round(image.height * ratio));
          const context = canvas.getContext("2d");
          if (context) {
            context.fillStyle = "#ffffff";
            context.fillRect(0, 0, canvas.width, canvas.height);
            context.drawImage(image, 0, 0, canvas.width, canvas.height);
          }
          const dataUrl = canvas.toDataURL("image/jpeg", 0.86);
          updateSlide(deck.id, slide.id, { image: dataUrl, layout: "image" });
          notify("Image insérée et optimisée pour la sauvegarde locale.");
        };
        image.onerror = () => notify("Cette image n'a pas pu être lue.");
        image.src = source;
      };
      reader.readAsDataURL(file);
    },
    [deck, notify, slide, updateSlide],
  );

  const onDropThumb = useCallback(
    (event: DragEvent<HTMLDivElement>, targetId: string) => {
      event.preventDefault();
      if (!deck || !dragId || dragId === targetId) return;
      const from = deck.slides.findIndex((item) => item.id === dragId);
      const to = deck.slides.findIndex((item) => item.id === targetId);
      if (from < 0 || to < 0) return;
      moveSlide(deck.id, from, to);
      setDragId(null);
    },
    [deck, dragId, moveSlide],
  );

  /* Keyboard: F5 starts the show, arrows change slides when not typing */
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      const typing = Boolean(
        target &&
          (target.tagName === "INPUT" ||
            target.tagName === "TEXTAREA" ||
            target.tagName === "SELECT" ||
            target.isContentEditable),
      );
      if (event.key === "F5") {
        event.preventDefault();
        startPresentation(!event.shiftKey);
        return;
      }
      if (typing || !deck) return;
      if (event.key === "PageDown" || (event.key === "ArrowDown" && event.altKey)) {
        event.preventDefault();
        const index = deck.slides.findIndex((item) => item.id === deck.selectedSlideId);
        if (index < deck.slides.length - 1) selectSlide(deck.slides[index + 1].id);
      }
      if (event.key === "PageUp" || (event.key === "ArrowUp" && event.altKey)) {
        event.preventDefault();
        const index = deck.slides.findIndex((item) => item.id === deck.selectedSlideId);
        if (index > 0) selectSlide(deck.slides[index - 1].id);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [deck, selectSlide, startPresentation]);

  const wordCount = useMemo(() => {
    if (!deck) return 0;
    return deck.slides.reduce((total, item) => {
      const text = `${slideTitleText(item)} ${htmlToLines(item.body).join(" ")} ${item.alt}`;
      return total + text.trim().split(/\s+/).filter(Boolean).length;
    }, 0);
  }, [deck]);

  if (!deck || !slide) {
    return (
      <div className="dk-empty">
        <WIcon name="presentation" size={38} />
        <h2>Aucune présentation</h2>
        <p>Créez votre première présentation pour commencer.</p>
        <button
          type="button"
          className="ws-btn ws-btn--primary"
          onClick={() => addDeck("Présentation sans titre")}
        >
          <WIcon name="plus" size={16} />
          Nouvelle présentation
        </button>
      </div>
    );
  }

  const printRoot =
    mounted &&
    createPortal(
      <div className="dk-print-root" aria-hidden="true">
        {deck.slides.map((item, index) => (
          <div className="dk-print-page" key={item.id}>
            <div className="dk-print-canvas">
              <SlideCanvas
                slide={item}
                theme={theme}
                index={index}
                total={deck.slides.length}
                deckTitle={deck.title}
              />
            </div>
          </div>
        ))}
      </div>,
      document.body,
    );

  return (
    <div className="wc dk">
      {/* ---------- Tab bar ---------- */}
      <div className="wc-tabbar">
        <button
          type="button"
          className={`wc-filetab${fileMenu ? " is-active" : ""}`}
          onClick={() => {
            setFileMenu((value) => !value);
          }}
        >
          Fichier
        </button>
        {fileMenu && (
          <>
            <button
              type="button"
              className="dk-menu-scrim"
              aria-label="Fermer le menu"
              onClick={() => setFileMenu(false)}
            />
            <div className="pp-menu-pop dk-filemenu" role="menu" aria-label="Fichier">
              <button
                type="button"
                role="menuitem"
                className="pp-menu-item"
                onClick={() => {
                  setFileMenu(false);
                  addDeck("Présentation sans titre");
                  notify("Nouvelle présentation créée.");
                }}
              >
                <WIcon name="plus" size={15} />
                <span>Nouvelle présentation</span>
              </button>
              <button
                type="button"
                role="menuitem"
                className="pp-menu-item"
                onClick={() => {
                  setFileMenu(false);
                  duplicateDeck(deck.id);
                  notify("Présentation dupliquée.");
                }}
              >
                <WIcon name="copy" size={15} />
                <span>Dupliquer la présentation</span>
              </button>
              <div className="pp-menu-sep" />
              <button
                type="button"
                role="menuitem"
                className="pp-menu-item"
                onClick={importFile}
              >
                <WIcon name="upload" size={15} />
                <span>Importer Notion, Word, PDF…</span>
              </button>
              <button
                type="button"
                role="menuitem"
                className="pp-menu-item"
                onClick={() => {
                  setFileMenu(false);
                  exportPptx();
                }}
              >
                <WIcon name="presentation" size={15} />
                <span>Exporter en PowerPoint (.pptx)</span>
              </button>
              <button
                type="button"
                role="menuitem"
                className="pp-menu-item"
                onClick={() => {
                  setFileMenu(false);
                  exportPdf();
                }}
              >
                <WIcon name="download" size={15} />
                <span>Exporter en PDF / imprimer</span>
              </button>
              <div className="pp-menu-sep" />
              <button
                type="button"
                role="menuitem"
                className="pp-menu-item"
                onClick={() => {
                  setFileMenu(false);
                  saveNow();
                }}
              >
                <WIcon name="check" size={15} />
                <span>Enregistrer maintenant</span>
                <kbd>Ctrl S</kbd>
              </button>
              <button
                type="button"
                role="menuitem"
                className="pp-menu-item is-danger"
                onClick={() => {
                  setFileMenu(false);
                  if (!window.confirm(`Supprimer la présentation « ${deck.title} » ?`)) return;
                  deleteDeck(deck.id);
                  notify("Présentation supprimée.");
                }}
              >
                <WIcon name="trash" size={15} />
                <span>Supprimer cette présentation</span>
              </button>
            </div>
          </>
        )}

        <div className="wc-tabs">
          {TABS.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`wc-tab${tab === item.id ? " is-active" : ""}`}
              onClick={() => setTab(item.id)}
            >
              {item.label}
            </button>
          ))}
        </div>
        <div className="wc-tabbar-spacer" />
        <input
          className="dk-deckname"
          value={deck.title}
          aria-label="Nom de la présentation"
          onChange={(event) => updateDeck(deck.id, { title: event.target.value })}
        />
        <span className="wc-save-chip">
          <span className="wc-save-dot" />
          Enregistré
        </span>
      </div>

      {/* ---------- Ribbon ---------- */}
      <div className="wc-ribbon">
        {tab === "accueil" && (
          <>
            <RibbonGroup label="Diapositive">
              <RibbonBig icon="plus" label="Nouvelle" onClick={() => newSlide("bullets")} />
              <div className="wc-col">
                <div className="wc-row">
                  <RibbonButton icon="copy" label="Dupliquer" onClick={() => duplicateSlide(deck.id, slide.id)} />
                  <RibbonButton icon="trash" label="Supprimer" onClick={removeSlide} />
                </div>
                <div className="wc-row">
                  <RibbonButton icon="play" label="Diaporama" onClick={() => startPresentation(true)} />
                </div>
              </div>
            </RibbonGroup>

            <RibbonGroup label="Disposition">
              <div className="dk-layouts">
                {SLIDE_LAYOUTS.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    className={`dk-layout-btn${slide.layout === item.id ? " is-active" : ""}`}
                    title={`${item.label} — ${item.hint}`}
                    aria-label={item.label}
                    onClick={() => {
                      patchSlide({
                        layout: item.id,
                        body: slide.body || item.body,
                      });
                    }}
                  >
                    <LayoutGlyph layout={item.id} />
                  </button>
                ))}
              </div>
            </RibbonGroup>

            <RibbonGroup label="Thème">
              <div className="wc-col">
                <label className="wc-labeled-select">
                  Thème
                  <select
                    value={deck.theme}
                    onChange={(event) => updateDeck(deck.id, { theme: event.target.value })}
                  >
                    {DECK_THEMES.map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.label}
                      </option>
                    ))}
                  </select>
                </label>
                <div className="dk-theme-dots">
                  {DECK_THEMES.map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      className={deck.theme === item.id ? "is-active" : ""}
                      style={{ background: item.bg, borderColor: item.accent }}
                      title={item.label}
                      aria-label={`Thème ${item.label}`}
                      onClick={() => updateDeck(deck.id, { theme: item.id })}
                    >
                      <span style={{ background: item.accent }} />
                    </button>
                  ))}
                </div>
              </div>
            </RibbonGroup>

            <RibbonGroup label="Texte">
              <div className="wc-col">
                <div className="wc-row">
                  <RibbonIcon icon="bold" label="Gras" onClick={() => runCommand("bold")} />
                  <RibbonIcon icon="italic" label="Italique" onClick={() => runCommand("italic")} />
                  <RibbonIcon icon="underline" label="Souligné" onClick={() => runCommand("underline")} />
                  <span className="wc-vsep" />
                  <RibbonIcon icon="list" label="Puces" onClick={() => runCommand("insertUnorderedList")} />
                  <RibbonIcon icon="ordered" label="Numérotation" onClick={() => runCommand("insertOrderedList")} />
                </div>
                <div className="wc-row">
                  <RibbonIcon icon="alignLeft" label="Aligner à gauche" onClick={() => runCommand("justifyLeft")} />
                  <RibbonIcon icon="alignCenter" label="Centrer" onClick={() => runCommand("justifyCenter")} />
                  <RibbonIcon icon="alignRight" label="Aligner à droite" onClick={() => runCommand("justifyRight")} />
                  <span className="wc-vsep" />
                  <RibbonIcon icon="undo" label="Annuler" onClick={() => runCommand("undo")} />
                  <RibbonIcon icon="redo" label="Rétablir" onClick={() => runCommand("redo")} />
                </div>
              </div>
            </RibbonGroup>
          </>
        )}

        {tab === "insertion" && (
          <>
            <RibbonGroup label="Diagrammes">
              <RibbonBig icon="diagram" label="Diagramme" onClick={openDiagramInsert} />
              <div className="wc-col">
                <RibbonButton
                  icon="pencil"
                  label="Modifier le diagramme"
                  onClick={openDiagramEdit}
                  disabled={slide.layout !== "diagram"}
                  title={
                    slide.layout === "diagram"
                      ? "Modifier le diagramme de la diapositive"
                      : "Appliquez d'abord la disposition Diagramme"
                  }
                />
                <RibbonButton
                  icon="layers"
                  label="Disposition diagramme"
                  onClick={() => patchSlide({ layout: "diagram", diagram: slide.diagram ?? defaultSlideDiagram() })}
                  active={slide.layout === "diagram"}
                />
              </div>
            </RibbonGroup>
            <RibbonGroup label="Contenu">
              <RibbonBig icon="image" label="Image" onClick={() => imageInput.current?.click()} />
              <RibbonBig icon="doc" label="Nouvelle diapo" onClick={() => newSlide("bullets")} />
              <RibbonBig icon="layers" label="Section" onClick={() => newSlide("section")} />
            </RibbonGroup>
            <RibbonGroup label="Remplir la diapositive">
              <div className="wc-col">
                <RibbonButton icon="quote" label="Citation" onClick={() => newSlide("quote")} />
                <RibbonButton icon="chart" label="Chiffre clé" onClick={() => newSlide("metric")} />
                <RibbonButton icon="columns" label="Deux colonnes" onClick={() => newSlide("twoCols")} />
              </div>
            </RibbonGroup>
            <RibbonGroup label="Depuis un autre outil">
              <RibbonBig icon="upload" label="Importer" onClick={importFile} />
              <div className="wc-col dk-import-col">
                <p className="dk-ribbon-note">
                  Notion, Word (.docx), PDF et PowerPoint (.pptx) : choisissez un document, il devient une
                  présentation.
                </p>
              </div>
            </RibbonGroup>
            <RibbonGroup label="Notes">
              <RibbonBig
                icon="doc"
                label="Notes"
                onClick={() => {
                  setShowPanel(true);
                  setPanelTab("notes");
                }}
              />
            </RibbonGroup>
          </>
        )}

        {tab === "diaporama" && (
          <>
            <RibbonGroup label="Lancer">
              <RibbonBig icon="play" label="Du début" onClick={() => startPresentation(true)} />
              <RibbonBig icon="target" label="De cette diapo" onClick={() => startPresentation(false)} />
            </RibbonGroup>
            <RibbonGroup label="Transition">
              <div className="wc-col">
                <label className="wc-labeled-select">
                  Effet
                  <select
                    value={slide.transition}
                    onChange={(event) =>
                      patchSlide({ transition: event.target.value as SlideTransition })
                    }
                  >
                    {TRANSITIONS.map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.label}
                      </option>
                    ))}
                  </select>
                </label>
                <RibbonButton
                  icon="play"
                  label="Appliquer à toutes"
                  onClick={() => {
                    deck.slides.forEach((item) =>
                      updateSlide(deck.id, item.id, { transition: slide.transition }),
                    );
                    notify("Transition appliquée à toutes les diapositives.");
                  }}
                />
              </div>
            </RibbonGroup>
            <RibbonGroup label="Présentateur">
              <div className="wc-col">
                <RibbonButton
                  icon="doc"
                  label="Notes (N)"
                  onClick={() => {
                    setShowPanel(true);
                    setPanelTab("notes");
                  }}
                />
                <RibbonButton icon="clock" label="Minuteur automatique" onClick={() => notify("Le minuteur démarre avec le diaporama.")} />
              </div>
            </RibbonGroup>
            <RibbonGroup label="Clavier">
              <div className="dk-shortcuts">
                <span><kbd>F5</kbd> lancer</span>
                <span><kbd>←</kbd><kbd>→</kbd> naviguer</span>
                <span><kbd>N</kbd> notes</span>
                <span><kbd>Échap</kbd> quitter</span>
              </div>
            </RibbonGroup>
          </>
        )}

        {tab === "affichage" && (
          <>
            <RibbonGroup label="Panneaux">
              <div className="wc-col">
                <RibbonButton
                  icon="panelLeft"
                  label="Vignettes"
                  active={showThumbs}
                  onClick={() => setShowThumbs((value) => !value)}
                />
                <RibbonButton
                  icon="doc"
                  label="Notes"
                  active={showPanel}
                  onClick={() => {
                    setShowPanel((value) => !value);
                    setPanelTab("notes");
                  }}
                />
              </div>
            </RibbonGroup>
            <RibbonGroup label="Zoom">
              <div className="wc-col">
                <div className="wc-zoom-group">
                  <button
                    type="button"
                    className="wc-ib"
                    aria-label="Zoom arrière"
                    onClick={() => {
                      setFit(false);
                      setZoom((value) => Math.max(50, value - 10));
                    }}
                  >
                    <WIcon name="zoomOut" size={16} />
                  </button>
                  <input
                    type="range"
                    min={50}
                    max={150}
                    step={10}
                    value={zoom}
                    aria-label="Zoom de la diapositive"
                    onChange={(event) => {
                      setFit(false);
                      setZoom(Number(event.target.value));
                    }}
                  />
                  <button
                    type="button"
                    className="wc-ib"
                    aria-label="Zoom avant"
                    onClick={() => {
                      setFit(false);
                      setZoom((value) => Math.min(150, value + 10));
                    }}
                  >
                    <WIcon name="zoomIn" size={16} />
                  </button>
                  <span className="wc-zoom-value">{zoom} %</span>
                </div>
                <RibbonButton
                  icon="grid"
                  label="Ajuster à la fenêtre"
                  active={fit}
                  onClick={() => setFit(true)}
                />
              </div>
            </RibbonGroup>
            <RibbonGroup label="Présentation">
              <RibbonBig icon="play" label="Plein écran" onClick={() => startPresentation(true)} />
            </RibbonGroup>
            <RibbonGroup label="Impression">
              <RibbonBig icon="download" label="PDF" onClick={exportPdf} />
              <div className="dk-shortcuts">
                <span>Une diapositive par page,</span>
                <span>format paysage.</span>
              </div>
            </RibbonGroup>
          </>
        )}
      </div>

      {/* ---------- Stage ---------- */}
      <div className={`dk-stage${showThumbs ? "" : " no-thumbs"}${showPanel ? "" : " no-panel"}`}>
        {showThumbs && (
          <aside className="dk-thumbs" aria-label="Diapositives">
            <div className="dk-thumbs-head">
              <span>
                Diapositives <em>{deck.slides.length}</em>
              </span>
              <button type="button" aria-label="Nouvelle diapositive" onClick={() => newSlide("bullets")}>
                <WIcon name="plus" size={15} />
              </button>
            </div>
            <div className="dk-thumb-list">
              {deck.slides.map((item, index) => (
                <div
                  key={item.id}
                  className={`dk-thumb${item.id === slide.id ? " is-active" : ""}${
                    dragId === item.id ? " is-dragging" : ""
                  }`}
                  role="button"
                  tabIndex={0}
                  aria-label={`Diapositive ${index + 1} : ${slideTitleText(item) || "sans titre"}`}
                  aria-current={item.id === slide.id}
                  draggable
                  onDragStart={() => setDragId(item.id)}
                  onDragEnd={() => setDragId(null)}
                  onDragOver={(event) => event.preventDefault()}
                  onDrop={(event) => onDropThumb(event, item.id)}
                  onClick={() => selectSlide(item.id)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" || event.key === " ") {
                      event.preventDefault();
                      selectSlide(item.id);
                    }
                  }}
                >
                  <span className="dk-thumb-num">{index + 1}</span>
                  <div className="dk-thumb-frame">
                    <SlideCanvas
                      slide={item}
                      theme={theme}
                      index={index}
                      total={deck.slides.length}
                      deckTitle={deck.title}
                      mini
                    />
                  </div>
                  <div className="dk-thumb-tools">
                    <button
                      type="button"
                      aria-label="Supprimer la diapositive"
                      onClick={(event) => {
                        event.stopPropagation();
                        if (deck.slides.length <= 1) {
                          notify("Une présentation doit garder au moins une diapositive.");
                          return;
                        }
                        if (!window.confirm("Supprimer cette diapositive ?")) return;
                        deleteSlide(deck.id, item.id);
                      }}
                    >
                      <WIcon name="trash" size={13} />
                    </button>
                  </div>
                </div>
              ))}
            </div>
            <button type="button" className="dk-thumb-add" onClick={() => newSlide("bullets")}>
              <WIcon name="plus" size={14} />
              Nouvelle diapositive
            </button>
          </aside>
        )}

        <div className="dk-canvas">
          <div className="dk-canvas-head">
            <span className="dk-canvas-label">
              {SLIDE_LAYOUTS.find((item) => item.id === slide.layout)?.label}
              <span className="dk-canvas-sep">·</span>
              Diapositive {slideIndex + 1} sur {deck.slides.length}
            </span>
            <div className="dk-canvas-actions">
              <button
                type="button"
                className={`dk-canvas-btn${showPanel && panelTab === "notes" ? " is-active" : ""}`}
                onClick={() => {
                  setShowPanel((value) => !(value && panelTab === "notes"));
                  setPanelTab("notes");
                }}
                title="Afficher ou masquer les notes du présentateur"
              >
                <WIcon name="doc" size={14} />
                Notes
              </button>
              <button
                type="button"
                className="dk-canvas-btn"
                onClick={() => startPresentation(false)}
                title="Lancer à partir de cette diapositive (Maj+F5)"
              >
                <WIcon name="play" size={14} />
                Diaporama
              </button>
            </div>
          </div>

          <div
            className="dk-frame-wrap"
            ref={frameWrap}
            onClick={(event) => {
              if (event.target === event.currentTarget) {
                /* clicking the empty canvas keeps focus in the deck */
                (event.currentTarget as HTMLElement).focus();
              }
            }}
          >
            <div
              className={`dk-frame${fit ? " is-fit" : ""}`}
              style={{ width: `${fit ? fitWidth : Math.round(zoom * 12.8)}px` }}
            >
              <SlideCanvas
                slide={slide}
                theme={theme}
                index={slideIndex}
                total={deck.slides.length}
                deckTitle={deck.title}
                editable
                onPatch={patchSlide}
                onEditDiagram={openDiagramEdit}
              />
            </div>
          </div>
          <p className="dk-canvas-tip">
            Cliquez dans le titre ou le texte pour écrire. Sélectionnez du texte pour le mettre en
            forme.
          </p>
        </div>

        {showPanel && (
          <aside className="dk-panel" aria-label="Notes et propriétés">
            <div className="dk-panel-tabs">
              <button
                type="button"
                className={panelTab === "notes" ? "is-active" : ""}
                onClick={() => setPanelTab("notes")}
              >
                Notes
              </button>
              <button
                type="button"
                className={panelTab === "infos" ? "is-active" : ""}
                onClick={() => setPanelTab("infos")}
              >
                Propriétés
              </button>
              <button
                type="button"
                className="dk-panel-close"
                aria-label="Fermer le panneau"
                onClick={() => setShowPanel(false)}
              >
                <WIcon name="close" size={14} />
              </button>
            </div>

            {panelTab === "notes" ? (
              <NotesEditor
                slide={slide}
                onCommit={(value) => patchSlide({ notes: value })}
              />
            ) : (
              <div className="dk-props">
                <label>
                  Disposition
                  <select
                    value={slide.layout}
                    onChange={(event) =>
                      patchSlide({ layout: event.target.value as SlideLayout })
                    }
                  >
                    {SLIDE_LAYOUTS.map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.label}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Transition
                  <select
                    value={slide.transition}
                    onChange={(event) =>
                      patchSlide({ transition: event.target.value as SlideTransition })
                    }
                  >
                    {TRANSITIONS.map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.label}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Thème
                  <select
                    value={deck.theme}
                    onChange={(event) => updateDeck(deck.id, { theme: event.target.value })}
                  >
                    {DECK_THEMES.map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.label}
                      </option>
                    ))}
                  </select>
                </label>
                <dl>
                  <div>
                    <dt>Diapositive</dt>
                    <dd>
                      {slideIndex + 1} / {deck.slides.length}
                    </dd>
                  </div>
                  <div>
                    <dt>Mots (présentation)</dt>
                    <dd>{wordCount}</dd>
                  </div>
                  <div>
                    <dt>Notes</dt>
                    <dd>{slide.notes.trim() ? "Renseignées" : "Vides"}</dd>
                  </div>
                  <div>
                    <dt>Image</dt>
                    <dd>{slide.image ? "Oui" : "Non"}</dd>
                  </div>
                  {slide.layout === "diagram" && (
                    <div>
                      <dt>Diagramme</dt>
                      <dd>{slide.diagram ? diagramType(slide.diagram.type).label : "Par défaut"}</dd>
                    </div>
                  )}
                </dl>
                <div className="dk-props-actions">
                  {slide.layout === "diagram" && (
                    <button type="button" className="ws-btn ws-btn--ghost" onClick={openDiagramEdit}>
                      <WIcon name="diagram" size={15} />
                      Modifier le diagramme
                    </button>
                  )}
                  <button type="button" className="ws-btn ws-btn--ghost" onClick={() => duplicateSlide(deck.id, slide.id)}>
                    <WIcon name="copy" size={15} />
                    Dupliquer
                  </button>
                  <button type="button" className="ws-btn ws-btn--ghost" onClick={removeSlide}>
                    <WIcon name="trash" size={15} />
                    Supprimer
                  </button>
                </div>
                <div className="dk-deck-switch">
                  <label>
                    Présentation ouverte
                    <select
                      value={deck.id}
                      onChange={(event) => selectDeck(event.target.value)}
                    >
                      {decks.map((item) => (
                        <option key={item.id} value={item.id}>
                          {item.title}
                        </option>
                      ))}
                    </select>
                  </label>
                  <button
                    type="button"
                    className="ws-btn ws-btn--primary"
                    onClick={() => addDeck("Présentation sans titre")}
                  >
                    <WIcon name="plus" size={15} />
                    Nouvelle présentation
                  </button>
                </div>
              </div>
            )}
          </aside>
        )}
      </div>

      <footer className="dk-statusbar">
        <span className="dk-status-item">
          <span className="dk-status-dot" />
          Prêt
        </span>
        <span className="dk-status-sep" />
        <span className="dk-status-item">
          {deck.slides.length} diapositive{deck.slides.length > 1 ? "s" : ""}
        </span>
        <span className="dk-status-sep dk-hide-sm" />
        <span className="dk-status-item dk-hide-sm">{theme.label}</span>
        <span className="dk-status-sep dk-hide-sm" />
        <span className="dk-status-item dk-hide-sm">{wordCount} mots</span>
        <span className="dk-status-spacer" />
        <span className="dk-status-note dk-hide-sm">
          Présentations inspirées de DeckCraft
        </span>
        <span className="dk-status-sep" />
        <button
          type="button"
          className="dk-status-btn"
          aria-label="Zoom arrière"
          onClick={() => {
            setFit(false);
            setZoom((value) => Math.max(50, value - 10));
          }}
        >
          <WIcon name="zoomOut" size={14} />
        </button>
        <span className="dk-status-item">{fit ? "Ajusté" : `${zoom} %`}</span>
        <button
          type="button"
          className="dk-status-btn"
          aria-label="Zoom avant"
          onClick={() => {
            setFit(false);
            setZoom((value) => Math.min(150, value + 10));
          }}
        >
          <WIcon name="zoomIn" size={14} />
        </button>
        <span className="dk-status-sep" />
        <span className="dk-status-item">DeckCraft · 16:9</span>
      </footer>

      <input
        ref={imageInput}
        type="file"
        accept="image/png,image/jpeg,image/webp"
        hidden
        onChange={insertImage}
        aria-label="Insérer une image"
      />

      {printRoot}

      <DiagramDialog
        open={diagramOpen}
        mode={diagramMode}
        initial={diagramInitial}
        target="diapositive"
        hint="Utilisez « Modifier le diagramme » sous la diapositive."
        onClose={() => setDiagramOpen(false)}
        onConfirm={confirmDiagram}
        onDelete={diagramMode === "update" ? deleteDiagram : undefined}
      />

      {mounted &&
        presenting &&
        createPortal(
          <PresentOverlay deck={deck} start={presentStart} onClose={() => setPresenting(false)} />,
          document.body,
        )}
    </div>
  );
}
