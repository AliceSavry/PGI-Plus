"use client";

import { useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { useWorkspace } from "../workspace-context";
import { WIcon } from "../ws-icons";
import { formatLong } from "@/lib/workspace-data";
import { DiagramDialog, type DiagramValue } from "../DiagramDialog";
import { buildDiagramFigure, decodeDiagramLabels } from "@/lib/diagrams";
import { DOCUMENT_TEMPLATES, type DocumentTemplate } from "@/lib/doc-templates";
import { escapeText } from "@/lib/presentation-data";
import { requestText } from "@/lib/request-text";

const EMOJIS = ["👋", "🚀", "🗺️", "📝", "📊", "🎨", "🧭", "💡", "📌", "✅", "🗂️", "🌱"];
const TEXT_COLORS = ["#1d2b3a", "#b01601", "#ab4a00", "#0f6220", "#005bab", "#7237ae", "#9d2472", "#6f7f91"];
const HIGHLIGHTS = ["#fff3da", "#e6f3fe", "#d9f2df", "#fbeaf4", "#efe7f6", "#fdd3cd", "#fff9d6", "#e8edf3"];
const FONTS = ["Calibri", "Segoe UI", "Georgia", "Times New Roman", "Arial", "Consolas"];
const SIZES = ["10", "11", "12", "14", "18", "24", "36"];
const STYLE_GALLERY = [
  { label: "Normal", tag: "p", size: 12, weight: 400, italic: false },
  { label: "Titre 1", tag: "h2", size: 16, weight: 600, italic: false },
  { label: "Titre 2", tag: "h3", size: 14, weight: 600, italic: false },
  { label: "Titre 3", tag: "h4", size: 12, weight: 600, italic: false },
  { label: "Citation", tag: "blockquote", size: 12, weight: 400, italic: true },
];

type DocTab = "accueil" | "insertion" | "mise-en-page" | "references" | "revision" | "affichage";
type MarginSize = "normal" | "etroit" | "large";
type Orientation = "portrait" | "paysage";
type PageFormat = "a4" | "letter";
type LayoutMode = "print" | "web" | "read";

const TABS: { id: DocTab; label: string }[] = [
  { id: "accueil", label: "Accueil" },
  { id: "insertion", label: "Insertion" },
  { id: "mise-en-page", label: "Mise en page" },
  { id: "references", label: "Références" },
  { id: "revision", label: "Révision" },
  { id: "affichage", label: "Affichage" },
];

const PAGE_FORMATS: Record<PageFormat, { width: number; height: number; label: string }> = {
  a4: { width: 794, height: 1123, label: "A4 (21 × 29,7 cm)" },
  letter: { width: 816, height: 1056, label: "Lettre US (8,5 × 11 po)" },
};

const MARGINS: Record<MarginSize, { px: number; label: string }> = {
  normal: { px: 72, label: "Normales (2,54 cm)" },
  etroit: { px: 44, label: "Étroites (1,55 cm)" },
  large: { px: 96, label: "Larges (3,4 cm)" },
};

function RibbonGroup({ label, children }: { label: string; children: ReactNode }) {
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
  title,
  onClick,
  active,
  disabled,
}: {
  icon?: string;
  label: string;
  title?: string;
  onClick?: () => void;
  active?: boolean;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      className={`wc-rb${active ? " is-active" : ""}`}
      title={title ?? label}
      aria-pressed={active || undefined}
      disabled={disabled}
      onMouseDown={(event) => event.preventDefault()}
      onClick={onClick}
    >
      {icon && <WIcon name={icon} size={16} />}
      <span>{label}</span>
    </button>
  );
}

function RibbonIconButton({
  icon,
  label,
  title,
  onClick,
  active,
  disabled,
}: {
  icon: string;
  label: string;
  title?: string;
  onClick?: () => void;
  active?: boolean;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      className={`wc-ib${active ? " is-active" : ""}`}
      aria-label={label}
      title={title ?? label}
      aria-pressed={active || undefined}
      disabled={disabled}
      onMouseDown={(event) => event.preventDefault()}
      onClick={onClick}
    >
      <WIcon name={icon} size={17} />
    </button>
  );
}

function RibbonBigButton({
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

export function DocsView() {
  const {
    data,
    updatePage,
    addPageFromTemplate,
    deletePage,
    duplicatePage,
    notify,
    openPage,
  } = useWorkspace();
  const page = data.pages.find((item) => item.id === data.selectedPageId) ?? data.pages[0];
  const author = data.members.find((member) => member.id === data.leadId) ?? data.members[0];
  const editorRef = useRef<HTMLDivElement>(null);
  const imageInput = useRef<HTMLInputElement>(null);
  const saveTimer = useRef<number | undefined>(undefined);
  const pageIdRef = useRef(page?.id);
  const diagramTarget = useRef<HTMLElement | null>(null);
  const savedRange = useRef<Range | null>(null);

  const [tab, setTab] = useState<DocTab>("accueil");
  const [fileOpen, setFileOpen] = useState(false);
  const [templateCategory, setTemplateCategory] = useState("Tous");
  const [navOpen, setNavOpen] = useState(true);
  const [rulerOpen, setRulerOpen] = useState(true);
  const [zoom, setZoom] = useState(100);
  const [layout, setLayout] = useState<LayoutMode>("print");
  const [margins, setMargins] = useState<MarginSize>("normal");
  const [orientation, setOrientation] = useState<Orientation>("portrait");
  const [pageFormat, setPageFormat] = useState<PageFormat>("a4");
  const [columns, setColumns] = useState<1 | 2>(1);
  const [showHeader, setShowHeader] = useState(true);
  const [showFooter, setShowFooter] = useState(true);
  const [readOnly, setReadOnly] = useState(false);
  const [spellcheck, setSpellcheck] = useState(true);
  const [language, setLanguage] = useState("fr-FR");
  const [fontName, setFontName] = useState("Calibri");
  const [fontSize, setFontSize] = useState("11");
  const [blockStyle, setBlockStyle] = useState("p");
  const [colorMenu, setColorMenu] = useState<"text" | "highlight" | null>(null);
  const [tableOpen, setTableOpen] = useState(false);
  const [tableHover, setTableHover] = useState({ rows: 2, cols: 3 });
  const [diagramOpen, setDiagramOpen] = useState(false);
  const [diagramMode, setDiagramMode] = useState<"insert" | "update">("insert");
  const [diagramInitial, setDiagramInitial] = useState<Partial<DiagramValue> | undefined>(undefined);
  const [diagramSelected, setDiagramSelected] = useState(false);
  const [emojiOpen, setEmojiOpen] = useState(false);
  const [statsOpen, setStatsOpen] = useState(false);
  const [navFilter, setNavFilter] = useState("");
  const [draftHtml, setDraftHtml] = useState(page?.html ?? "");
  const [saveState, setSaveState] = useState<"saved" | "saving">("saved");

  useEffect(() => {
    if (!page || !editorRef.current) return;
    if (pageIdRef.current !== page.id) {
      editorRef.current.innerHTML = page.html;
      pageIdRef.current = page.id;
      setDraftHtml(page.html);
      setSaveState("saved");
    }
  }, [page]);

  useEffect(() => {
    if (editorRef.current && pageIdRef.current === page?.id && !editorRef.current.innerHTML) {
      editorRef.current.innerHTML = page?.html ?? "";
    }
  }, [page?.id, page?.html]);

  useEffect(() => {
    const closeOnSmallScreens = () => {
      if (window.innerWidth <= 1320) setNavOpen(false);
    };
    closeOnSmallScreens();
    window.addEventListener("resize", closeOnSmallScreens);
    return () => window.removeEventListener("resize", closeOnSmallScreens);
  }, []);

  useEffect(() => {
    setDiagramSelected(false);
  }, [page?.id]);

  useEffect(() => {
    const onPointerDown = (event: PointerEvent) => {
      const target = event.target as Element | null;
      if (!target?.closest(".wc-diagram, .wc-diagram-tools")) {
        diagramTarget.current = null;
        setDiagramSelected(false);
      }
    };
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, []);

  useEffect(() => {
    const onSelection = () => {
      const selection = window.getSelection();
      if (!selection || !editorRef.current) return;
      if (!editorRef.current.contains(selection.anchorNode)) return;
      const block = String(document.queryCommandValue("formatBlock") || "p")
        .toLowerCase()
        .replace(/[<>]/g, "");
      setBlockStyle(block || "p");
    };
    document.addEventListener("selectionchange", onSelection);
    return () => document.removeEventListener("selectionchange", onSelection);
  }, []);

  const outline = useMemo(() => {
    return [...draftHtml.matchAll(/<h([2-4])[^>]*>(.*?)<\/h\1>/gi)].map((match) => ({
      level: Number(match[1]),
      text: match[2].replace(/<[^>]+>/g, "").trim(),
    }));
  }, [draftHtml]);

  const wordStats = useMemo(() => {
    const text = draftHtml
      .replace(/<svg[\s\S]*?<\/svg>/gi, " ")
      .replace(/<[^>]+>/g, " ")
      .replace(/&nbsp;/g, " ")
      .replace(/\s+/g, " ")
      .trim();
    const words = text ? text.split(" ").filter(Boolean).length : 0;
    const characters = text.replace(/\s/g, "").length;
    const paragraphs = (draftHtml.match(/<(p|h[1-6]|li|blockquote|td)[\s>]/gi) || []).length;
    return {
      words,
      characters,
      paragraphs,
      minutes: Math.max(1, Math.round(words / 200)),
    };
  }, [draftHtml]);

  if (!page) return null;

  const pageDims = PAGE_FORMATS[pageFormat];
  const pageWidth = orientation === "portrait" ? pageDims.width : pageDims.height;
  const pageHeight = orientation === "portrait" ? pageDims.height : pageDims.width;
  const marginPx = MARGINS[margins].px;
  const totalCm = Math.round((pageWidth / 96) * 2.54);

  const syncFromEditor = () => {
    const id = page.id;
    const html = editorRef.current?.innerHTML ?? "";
    setDraftHtml(html);
    setSaveState("saving");
    window.clearTimeout(saveTimer.current);
    saveTimer.current = window.setTimeout(() => {
      updatePage(id, { html, updatedAt: Date.now() });
      setSaveState("saved");
    }, 320);
  };

  const exec = (command: string, value?: string) => {
    if (readOnly) {
      notify("Le document est protégé. Désactivez la protection dans Révision.");
      return;
    }
    editorRef.current?.focus();
    try {
      document.execCommand("styleWithCSS", false, "true");
      document.execCommand(command, false, value);
    } catch {
      /* the command is unavailable in this browser */
    }
    syncFromEditor();
  };

  const insertHTML = (html: string) => {
    if (readOnly) {
      notify("Le document est protégé. Désactivez la protection dans Révision.");
      return;
    }
    editorRef.current?.focus();
    document.execCommand("insertHTML", false, html);
    syncFromEditor();
  };

  const applyBlock = (tag: string, label: string) => {
    exec("formatBlock", tag);
    setBlockStyle(tag);
    notify(`Style « ${label} » appliqué.`);
  };

  const createFromTemplate = (template: DocumentTemplate) => {
    addPageFromTemplate({
      title: template.title,
      emoji: template.emoji,
      html: template.html,
    });
    setDraftHtml(template.html);
    setFileOpen(false);
    setTab("accueil");
    setSaveState("saved");
    setZoom(100);
    notify(`Document « ${template.name} » créé.`);
  };

  const templateCategories = [
    "Tous",
    ...Array.from(new Set(DOCUMENT_TEMPLATES.map((item) => item.category))),
  ];
  const visibleTemplates =
    templateCategory === "Tous"
      ? DOCUMENT_TEMPLATES
      : DOCUMENT_TEMPLATES.filter((item) => item.category === templateCategory);

  const duplicate = () => {
    duplicatePage(page.id);
    notify("Document dupliqué.");
  };

  const remove = () => {
    if (data.pages.length <= 1) {
      notify("Gardez au moins un document.");
      return;
    }
    if (window.confirm(`Supprimer « ${page.title} » ?`)) {
      deletePage(page.id);
      notify("Document supprimé.");
    }
  };

  const exportDocument = () => {
    const html = editorRef.current?.innerHTML ?? page.html;
    const body = `<html xmlns:o="urn:schemas-microsoft-com:office:office" xmlns:w="urn:schemas-microsoft-com:office:word" xmlns="http://www.w3.org/TR/REC-html40"><head><meta charset="utf-8"><title>${page.title}</title><style>@page{size:A4;margin:2.5cm}body{font-family:Calibri,Segoe UI,sans-serif;font-size:11pt;line-height:1.5;color:#1d2b3a}h1,h2,h3{color:#14263d}table{border-collapse:collapse;width:100%}td,th{border:1px solid #c9d4e0;padding:6px 8px;text-align:left}th{background:#eef3f8}blockquote{border-left:3px solid #f5821f;margin:12px 0;padding:4px 14px;color:#4b5b6b}</style></head><body><h1>${page.title}</h1>${html}</body></html>`;
    const blob = new Blob([body], { type: "application/msword" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `${page.title || "document"}.doc`;
    anchor.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    notify("Document exporté pour Word (.doc).");
  };

  const createLink = async () => {
    const url = await requestText("Adresse du lien", "https://");
    if (url) exec("createLink", url);
  };

  const insertTable = (rows: number, cols: number) => {
    const heads = Array.from({ length: cols }, (_, index) => `<th>Colonne ${index + 1}</th>`).join("");
    const cells = `<td>&nbsp;</td>`.repeat(cols);
    const body = `<tr>${cells}</tr>`.repeat(rows);
    insertHTML(`<table><thead><tr>${heads}</tr></thead><tbody>${body}</tbody></table><p><br></p>`);
    setTableOpen(false);
    notify(`Tableau ${cols} × ${rows} inséré.`);
  };

  const insertToc = () => {
    const headings = editorRef.current?.querySelectorAll("h2, h3, h4");
    if (!headings || !headings.length) {
      notify("Ajoutez d'abord des titres pour créer un sommaire.");
      return;
    }
    const items = [...headings].map((heading, index) => {
      heading.id = `wc-heading-${index}`;
      return `<p class="wc-toc-line wc-toc-level-${heading.tagName.slice(1)}"><a href="#${heading.id}">${heading.textContent ?? ""}</a></p>`;
    });
    insertHTML(`<div class="wc-toc"><p class="wc-toc-title">Sommaire</p>${items.join("")}</div><p><br></p>`);
    notify("Sommaire inséré.");
  };

  const insertFootnote = async () => {
    const text = await requestText("Texte de la note de bas de page");
    if (!text) return;
    insertHTML(
      `<sup class="wc-note-ref">1</sup><p class="wc-footnote"><sup>1</sup> ${text.replace(/[<>]/g, "")}</p><p><br></p>`,
    );
    notify("Note de bas de page ajoutée.");
  };

  const insertCaption = async () => {
    const text = await requestText("Texte de la légende", "Figure 1 — ");
    if (!text) return;
    insertHTML(`<p class="wc-caption">${text.replace(/[<>]/g, "")}</p><p><br></p>`);
  };

  const insertDate = () => {
    const value = new Intl.DateTimeFormat("fr-FR", {
      day: "numeric",
      month: "long",
      year: "numeric",
    }).format(new Date());
    insertHTML(`${value}&nbsp;`);
  };

  const insertImage = (file: File | undefined) => {
    if (!file) return;
    if (!file.type.startsWith("image/")) {
      notify("Choisissez un fichier image.");
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      insertHTML(
        `<img src="${String(reader.result)}" alt="${file.name.replace(/"/g, "")}" style="max-width:100%;height:auto" /><p><br></p>`,
      );
      notify("Image insérée dans le document.");
    };
    reader.readAsDataURL(file);
  };

  const openDiagramInsert = () => {
    if (readOnly) {
      notify("Le document est protégé. Désactivez la protection dans Révision.");
      return;
    }
    setDiagramSelected(false);
    const selection = window.getSelection();
    savedRange.current =
      selection && selection.rangeCount && editorRef.current?.contains(selection.anchorNode)
        ? selection.getRangeAt(0).cloneRange()
        : null;
    diagramTarget.current = null;
    setDiagramInitial(undefined);
    setDiagramMode("insert");
    setDiagramOpen(true);
  };

  const openDiagramEdit = (figure: HTMLElement) => {
    if (readOnly) {
      notify("Le document est protégé. Désactivez la protection dans Révision.");
      return;
    }
    setDiagramSelected(false);
    const type = figure.dataset.diagramType ?? "list-basic";
    diagramTarget.current = figure;
    setDiagramInitial({
      type,
      labels: decodeDiagramLabels(figure.dataset.diagramLabels),
      palette: figure.dataset.diagramPalette ?? "navy",
    });
    setDiagramMode("update");
    setDiagramOpen(true);
  };

  const confirmDiagram = (value: DiagramValue) => {
    const markup = buildDiagramFigure(value.type, value.labels, value.palette);
    if (diagramMode === "update" && diagramTarget.current) {
      diagramTarget.current.outerHTML = markup;
      diagramTarget.current = null;
      syncFromEditor();
      notify("Diagramme mis à jour.");
    } else {
      const marker = `dg-${Date.now()}`;
      const marked = markup.replace(
        '<figure class="wc-diagram"',
        `<figure class="wc-diagram" data-diagram-new="${marker}"`,
      );
      const editor = editorRef.current;
      if (!editor) {
        setDiagramOpen(false);
        return;
      }
      if (!savedRange.current) {
        // No caret: add the diagram as a new block at the very end. Going
        // through execCommand would nest it inside the last list item.
        editor.insertAdjacentHTML("beforeend", `${marked}<p><br></p>`);
        editor.focus();
      } else {
        editor.focus();
        const selection = window.getSelection();
        if (selection) {
          selection.removeAllRanges();
          selection.addRange(savedRange.current);
        }
        document.execCommand("insertHTML", false, `${marked}<p><br></p>`);
      }
      savedRange.current = null;
      const inserted = editorRef.current?.querySelector(
        `figure[data-diagram-new="${marker}"]`,
      ) as HTMLElement | null;
      if (inserted) {
        inserted.removeAttribute("data-diagram-new");
        inserted.scrollIntoView({ block: "center", behavior: "smooth" });
      }
      syncFromEditor();
      notify("Diagramme inséré. Cliquez dessus pour le modifier.");
    }
    setDiagramOpen(false);
  };

  const deleteDiagram = () => {
    diagramTarget.current?.remove();
    diagramTarget.current = null;
    syncFromEditor();
    setDiagramOpen(false);
    notify("Diagramme supprimé.");
  };

  const goToHeading = (index: number) => {
    const target = editorRef.current?.querySelectorAll("h2, h3, h4")[index] as HTMLElement | undefined;
    target?.scrollIntoView({ block: "center", behavior: "smooth" });
  };

  const toggleFullscreen = () => {
    if (typeof document === "undefined") return;
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen?.().catch(() => {
        notify("Le plein écran n'est pas disponible dans ce navigateur.");
      });
    } else {
      document.exitFullscreen?.().catch(() => undefined);
    }
  };

  const filteredPages = data.pages.filter((item) =>
    item.title.toLowerCase().includes(navFilter.trim().toLowerCase()),
  );
  const filteredOutline = outline.filter((item) =>
    item.text.toLowerCase().includes(navFilter.trim().toLowerCase()),
  );

  const pageStyle = {
    "--wc-page-w": `${pageWidth}px`,
    "--wc-page-h": `${pageHeight}px`,
    "--wc-margin": `${marginPx}px`,
    "--wc-zoom": zoom / 100,
  } as CSSProperties;

  return (
    <div className={`wc${layout === "read" ? " is-reading" : ""}${navOpen ? " has-nav" : ""}`}>
      <div className="wc-tabbar">
        <div className="wc-tabs" role="tablist" aria-label="Ruban du document">
          <button
            type="button"
            className={`wc-filetab${fileOpen ? " is-active" : ""}`}
            onClick={() => setFileOpen(true)}
          >
            Fichier
          </button>
          {TABS.map((item) => (
            <button
              key={item.id}
              type="button"
              role="tab"
              aria-selected={tab === item.id && !fileOpen}
              className={`wc-tab${tab === item.id && !fileOpen ? " is-active" : ""}`}
              onClick={() => {
                setFileOpen(false);
                setTab(item.id);
              }}
            >
              {item.label}
            </button>
          ))}
        </div>
        <div className="wc-tabbar-spacer" />
        <span className={`wc-save-chip${saveState === "saving" ? " is-saving" : ""}`}>
          <span className="wc-save-dot" />
          {saveState === "saving" ? "Enregistrement…" : "Enregistré"}
        </span>
        <span className="wc-docname">{page.title || "Sans titre"}</span>
      </div>

      {!fileOpen && (
        <div className="wc-ribbon" role="toolbar" aria-label="Mise en forme du document">
          {tab === "accueil" && (
            <>
              <RibbonGroup label="Presse-papiers">
                <RibbonBigButton
                  icon="paste"
                  label="Coller"
                  onClick={async () => {
                    if (readOnly) {
                      notify("Le document est protégé.");
                      return;
                    }
                    try {
                      const text = await navigator.clipboard.readText();
                      if (text) {
                        editorRef.current?.focus();
                        document.execCommand("insertText", false, text);
                        syncFromEditor();
                      } else {
                        notify("Le presse-papiers est vide.");
                      }
                    } catch {
                      notify("Utilisez Ctrl+V pour coller : le navigateur a refusé l'accès au presse-papiers.");
                    }
                  }}
                />
                <div className="wc-col">
                  <RibbonButton icon="cut" label="Couper" onClick={() => exec("cut")} />
                  <RibbonButton icon="copy" label="Copier" onClick={() => exec("copy")} />
                  <RibbonButton
                    icon="paint"
                    label="Reproduire"
                    title="Reproduire la mise en forme"
                    onClick={() => notify("Sélectionnez le texte à mettre en forme, puis choisissez un style.")}
                  />
                </div>
              </RibbonGroup>

              <RibbonGroup label="Police">
                <div className="wc-col">
                  <div className="wc-row">
                    <select
                      className="wc-select wc-select--font"
                      aria-label="Police"
                      value={fontName}
                      onChange={(event) => {
                        setFontName(event.target.value);
                        exec("fontName", event.target.value);
                      }}
                    >
                      {FONTS.map((font) => (
                        <option value={font} key={font}>
                          {font}
                        </option>
                      ))}
                    </select>
                    <select
                      className="wc-select wc-select--size"
                      aria-label="Taille de police"
                      value={fontSize}
                      onChange={(event) => {
                        setFontSize(event.target.value);
                        const map: Record<string, string> = {
                          "10": "1",
                          "11": "2",
                          "12": "3",
                          "14": "4",
                          "18": "5",
                          "24": "6",
                          "36": "7",
                        };
                        exec("fontSize", map[event.target.value] ?? "3");
                      }}
                    >
                      {SIZES.map((size) => (
                        <option value={size} key={size}>
                          {size}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="wc-row">
                    <RibbonIconButton icon="bold" label="Gras" title="Gras (Ctrl+B)" onClick={() => exec("bold")} />
                    <RibbonIconButton icon="italic" label="Italique" title="Italique (Ctrl+I)" onClick={() => exec("italic")} />
                    <RibbonIconButton icon="underline" label="Souligné" title="Souligné (Ctrl+U)" onClick={() => exec("underline")} />
                    <RibbonIconButton icon="strike" label="Barré" onClick={() => exec("strikeThrough")} />
                    <span className="wc-vsep" />
                    <div className="wc-pop-wrap">
                      <button
                        type="button"
                        className="wc-ib wc-ib--wide"
                        aria-label="Couleur du texte"
                        title="Couleur du texte"
                        onMouseDown={(event) => event.preventDefault()}
                        onClick={() => setColorMenu((current) => (current === "text" ? null : "text"))}
                      >
                        <WIcon name="fontColor" size={17} />
                        <span className="wc-color-bar" style={{ background: "#b01601" }} />
                      </button>
                      {colorMenu === "text" && (
                        <div className="wc-swatches">
                          {TEXT_COLORS.map((color) => (
                            <button
                              key={color}
                              type="button"
                              aria-label={`Couleur ${color}`}
                              style={{ background: color }}
                              onMouseDown={(event) => event.preventDefault()}
                              onClick={() => {
                                exec("foreColor", color);
                                setColorMenu(null);
                              }}
                            />
                          ))}
                        </div>
                      )}
                    </div>
                    <div className="wc-pop-wrap">
                      <button
                        type="button"
                        className="wc-ib wc-ib--wide"
                        aria-label="Surligner"
                        title="Surligner"
                        onMouseDown={(event) => event.preventDefault()}
                        onClick={() => setColorMenu((current) => (current === "highlight" ? null : "highlight"))}
                      >
                        <WIcon name="highlight" size={17} />
                        <span className="wc-color-bar" style={{ background: "#ffe58a" }} />
                      </button>
                      {colorMenu === "highlight" && (
                        <div className="wc-swatches">
                          {HIGHLIGHTS.map((color) => (
                            <button
                              key={color}
                              type="button"
                              aria-label={`Surligner ${color}`}
                              style={{ background: color }}
                              onMouseDown={(event) => event.preventDefault()}
                              onClick={() => {
                                document.execCommand("styleWithCSS", false, "true");
                                document.execCommand("hiliteColor", false, color);
                                syncFromEditor();
                                setColorMenu(null);
                              }}
                            />
                          ))}
                        </div>
                      )}
                    </div>
                    <RibbonIconButton
                      icon="clearFormat"
                      label="Effacer la mise en forme"
                      onClick={() => exec("removeFormat")}
                    />
                  </div>
                </div>
              </RibbonGroup>

              <RibbonGroup label="Paragraphe">
                <div className="wc-col">
                  <div className="wc-row">
                    <RibbonIconButton icon="list" label="Liste à puces" onClick={() => exec("insertUnorderedList")} />
                    <RibbonIconButton icon="ordered" label="Liste numérotée" onClick={() => exec("insertOrderedList")} />
                    <RibbonIconButton icon="outdent" label="Diminuer le retrait" onClick={() => exec("outdent")} />
                    <RibbonIconButton icon="indent" label="Augmenter le retrait" onClick={() => exec("indent")} />
                  </div>
                  <div className="wc-row">
                    <RibbonIconButton icon="alignLeft" label="Aligner à gauche" onClick={() => exec("justifyLeft")} />
                    <RibbonIconButton icon="alignCenter" label="Centrer" onClick={() => exec("justifyCenter")} />
                    <RibbonIconButton icon="alignRight" label="Aligner à droite" onClick={() => exec("justifyRight")} />
                    <RibbonIconButton icon="alignJustify" label="Justifier" onClick={() => exec("justifyFull")} />
                    <RibbonIconButton
                      icon="lineSpacing"
                      label="Interligne"
                      onClick={() => exec("formatBlock", "p")}
                    />
                  </div>
                </div>
              </RibbonGroup>

              <RibbonGroup label="Styles">
                <div className="wc-styles">
                  {STYLE_GALLERY.map((style) => (
                    <button
                      key={style.tag}
                      type="button"
                      className={`wc-style-card${blockStyle === style.tag ? " is-active" : ""}`}
                      onMouseDown={(event) => event.preventDefault()}
                      onClick={() => applyBlock(style.tag, style.label)}
                    >
                      <span
                        style={{
                          fontSize: style.size,
                          fontWeight: style.weight,
                          fontStyle: style.italic ? "italic" : "normal",
                        }}
                      >
                        {style.label}
                      </span>
                    </button>
                  ))}
                </div>
              </RibbonGroup>

              <RibbonGroup label="Édition">
                <div className="wc-col">
                  <RibbonButton
                    icon="search"
                    label="Rechercher"
                    onClick={() => {
                      setNavOpen(true);
                      setNavFilter("");
                    }}
                  />
                  <RibbonButton icon="panelLeft" label="Volet" active={navOpen} onClick={() => setNavOpen((value) => !value)} />
                  <RibbonButton icon="doc" label="Nouveau document" onClick={() => setFileOpen(true)} />
                </div>
              </RibbonGroup>
            </>
          )}

          {tab === "insertion" && (
            <>
              <RibbonGroup label="Tableaux">
                <div className="wc-pop-wrap">
                  <button
                    type="button"
                    className={`wc-big${tableOpen ? " is-active" : ""}`}
                    onMouseDown={(event) => event.preventDefault()}
                    onClick={() => setTableOpen((value) => !value)}
                  >
                    <span className="wc-big-icon">
                      <WIcon name="table" size={22} />
                    </span>
                    <span>Tableau</span>
                  </button>
                  {tableOpen && (
                    <div className="wc-table-pop">
                      <p>
                        {tableHover.cols} × {tableHover.rows}
                      </p>
                      <div className="wc-table-grid">
                        {Array.from({ length: 6 }).map((_, row) => (
                          <div className="wc-table-row" key={row}>
                            {Array.from({ length: 8 }).map((__, col) => (
                              <button
                                key={col}
                                type="button"
                                className={
                                  row < tableHover.rows && col < tableHover.cols ? "is-on" : ""
                                }
                                aria-label={`Insérer un tableau de ${col + 1} colonnes et ${row + 1} lignes`}
                                onMouseEnter={() => setTableHover({ rows: row + 1, cols: col + 1 })}
                                onClick={() => insertTable(row + 1, col + 1)}
                              />
                            ))}
                          </div>
                        ))}
                      </div>
                      <button
                        type="button"
                        className="wc-table-more"
                        onClick={async () => {
                          const cols = Number(await requestText("Nombre de colonnes", "3"));
                          if (!Number.isInteger(cols) || cols < 1) return;
                          const rows = Number(await requestText("Nombre de lignes", "3"));
                          if (Number.isInteger(rows) && rows > 0) insertTable(Math.min(30, rows), Math.min(12, cols));
                        }}
                      >
                        Insérer un tableau…
                      </button>
                    </div>
                  )}
                </div>
              </RibbonGroup>

              <RibbonGroup label="Illustrations">
                <RibbonBigButton
                  icon="diagram"
                  label="Diagramme"
                  onClick={openDiagramInsert}
                />
                <RibbonBigButton
                  icon="image"
                  label="Image"
                  onClick={() => imageInput.current?.click()}
                />
                <RibbonButton icon="callout" label="Zone de texte" onClick={() => insertHTML('<div class="wc-callout">💡 Point clé : décrivez ici l’idée importante.</div><p><br></p>')} />
              </RibbonGroup>

              <RibbonGroup label="Liens">
                <RibbonBigButton icon="link" label="Lien" onClick={createLink} />
                <RibbonButton
                  icon="link"
                  label="Signet"
                  onClick={async () => {
                    const id = `wc-bookmark-${Date.now()}`;
                    const name = await requestText("Nom du signet", "Repère");
                    if (name) insertHTML(`<a id="${id}" class="wc-bookmark">${escapeText(name)}</a>`);
                  }}
                />
              </RibbonGroup>

              <RibbonGroup label="En-tête et pied de page">
                <div className="wc-col">
                  <RibbonButton icon="header" label="En-tête" active={showHeader} onClick={() => setShowHeader((value) => !value)} />
                  <RibbonButton icon="footer" label="Pied de page" active={showFooter} onClick={() => setShowFooter((value) => !value)} />
                  <RibbonButton icon="pageNumber" label="Numéro de page" active={showFooter} onClick={() => setShowFooter(true)} />
                </div>
              </RibbonGroup>

              <RibbonGroup label="Texte">
                <div className="wc-col">
                  <RibbonButton icon="calendar" label="Date" onClick={insertDate} />
                  <RibbonButton icon="divider" label="Saut de page" onClick={() => insertHTML('<div class="wc-break" contenteditable="false">— saut de page —</div><p><br></p>')} />
                  <RibbonButton icon="symbol" label="Symbole" onClick={() => insertHTML("&nbsp;—&nbsp;")} />
                </div>
              </RibbonGroup>

              <RibbonGroup label="Commentaires">
                <RibbonBigButton
                  icon="comment"
                  label="Commentaire"
                  onClick={() => notify("Sélectionnez du texte puis utilisez Révision > Nouveau commentaire.")}
                />
              </RibbonGroup>

              <input
                ref={imageInput}
                type="file"
                accept="image/*"
                hidden
                onChange={(event) => {
                  insertImage(event.target.files?.[0]);
                  event.target.value = "";
                }}
                aria-label="Insérer une image"
              />
            </>
          )}

          {tab === "mise-en-page" && (
            <>
              <RibbonGroup label="Mise en page">
                <div className="wc-col">
                  <label className="wc-labeled-select">
                    <span>Marges</span>
                    <select
                      value={margins}
                      onChange={(event) => setMargins(event.target.value as MarginSize)}
                    >
                      {(Object.keys(MARGINS) as MarginSize[]).map((value) => (
                        <option key={value} value={value}>
                          {MARGINS[value].label}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="wc-labeled-select">
                    <span>Orientation</span>
                    <select
                      value={orientation}
                      onChange={(event) => setOrientation(event.target.value as Orientation)}
                    >
                      <option value="portrait">Portrait</option>
                      <option value="paysage">Paysage</option>
                    </select>
                  </label>
                </div>
                <div className="wc-col">
                  <label className="wc-labeled-select">
                    <span>Taille</span>
                    <select
                      value={pageFormat}
                      onChange={(event) => setPageFormat(event.target.value as PageFormat)}
                    >
                      {(Object.keys(PAGE_FORMATS) as PageFormat[]).map((value) => (
                        <option key={value} value={value}>
                          {PAGE_FORMATS[value].label}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="wc-labeled-select">
                    <span>Colonnes</span>
                    <select
                      value={columns}
                      onChange={(event) => setColumns(Number(event.target.value) === 2 ? 2 : 1)}
                    >
                      <option value={1}>Une colonne</option>
                      <option value={2}>Deux colonnes</option>
                    </select>
                  </label>
                </div>
              </RibbonGroup>

              <RibbonGroup label="Affichage">
                <div className="wc-col">
                  <RibbonButton icon="printLayout" label="Imprimer" active={layout === "print"} onClick={() => setLayout("print")} />
                  <RibbonButton icon="web" label="Web" active={layout === "web"} onClick={() => setLayout("web")} />
                  <RibbonButton icon="read" label="Lecture" active={layout === "read"} onClick={() => setLayout("read")} />
                </div>
              </RibbonGroup>

              <RibbonGroup label="Règles">
                <RibbonButton icon="margins" label="Règles" active={rulerOpen} onClick={() => setRulerOpen((value) => !value)} />
                <RibbonButton icon="columns" label="Deux colonnes" active={columns === 2} onClick={() => setColumns(columns === 2 ? 1 : 2)} />
              </RibbonGroup>

              <RibbonGroup label="Paragraphe">
                <div className="wc-col">
                  <RibbonButton icon="indent" label="Retrait" onClick={() => exec("indent")} />
                  <RibbonButton icon="outdent" label="Hors retrait" onClick={() => exec("outdent")} />
                </div>
              </RibbonGroup>
            </>
          )}

          {tab === "references" && (
            <>
              <RibbonGroup label="Table des matières">
                <RibbonBigButton icon="toc" label="Sommaire" onClick={insertToc} />
                <RibbonButton icon="pageNumber" label="Numéros de page" onClick={() => setShowFooter(true)} />
              </RibbonGroup>
              <RibbonGroup label="Notes">
                <RibbonBigButton icon="footnote" label="Note de bas de page" onClick={insertFootnote} />
                <RibbonButton icon="comment" label="Commentaire" onClick={() => notify("Sélectionnez du texte et utilisez Révision pour commenter.")} />
              </RibbonGroup>
              <RibbonGroup label="Légendes">
                <RibbonBigButton icon="caption" label="Légende" onClick={insertCaption} />
                <RibbonButton icon="table" label="Table des illustrations" onClick={() => notify("Ajoutez des légendes pour générer la table des illustrations.")} />
              </RibbonGroup>
              <RibbonGroup label="Citations">
                <RibbonButton icon="quote" label="Citation" onClick={() => exec("formatBlock", "blockquote")} />
                <RibbonButton icon="bookmark" label="Renvoi" onClick={() => notify("Placez le curseur sur un titre pour créer un renvoi.")} />
              </RibbonGroup>
            </>
          )}

          {tab === "revision" && (
            <>
              <RibbonGroup label="Vérification">
                <div className="wc-col">
                  <RibbonButton
                    icon="spellcheck"
                    label="Orthographe"
                    active={spellcheck}
                    onClick={() => {
                      setSpellcheck((value) => !value);
                      notify(spellcheck ? "Vérification désactivée." : "Vérification activée : les mots sont soulignés.");
                    }}
                  />
                  <label className="wc-labeled-select">
                    <span>Langue</span>
                    <select value={language} onChange={(event) => setLanguage(event.target.value)}>
                      <option value="fr-FR">Français (France)</option>
                      <option value="fr-CA">Français (Canada)</option>
                      <option value="en-US">English (US)</option>
                    </select>
                  </label>
                </div>
              </RibbonGroup>

              <RibbonGroup label="Mise en forme">
                <div className="wc-col">
                  <RibbonButton icon="clearFormat" label="Effacer la mise en forme" onClick={() => exec("removeFormat")} />
                  <RibbonButton icon="type" label="Tout sélectionner" onClick={() => exec("selectAll")} />
                  <RibbonButton icon="undo" label="Annuler" onClick={() => exec("undo")} />
                </div>
              </RibbonGroup>

              <RibbonGroup label="Statistiques">
                <RibbonButton icon="sum" label="Statistiques" active={statsOpen} onClick={() => setStatsOpen((value) => !value)} />
                <RibbonButton icon="read" label="Mode lecture" active={layout === "read"} onClick={() => setLayout("read")} />
              </RibbonGroup>

              <RibbonGroup label="Protéger">
                <RibbonButton
                  icon="lock"
                  label={readOnly ? "Lecture seule" : "Protéger"}
                  active={readOnly}
                  onClick={() => {
                    setReadOnly((value) => !value);
                    notify(readOnly ? "Modification réactivée." : "Document protégé en lecture seule.");
                  }}
                />
                <RibbonButton icon="refresh" label="Rétablir" onClick={() => notify("Utilisez Ctrl+Z dans le document pour annuler une modification.")} />
              </RibbonGroup>
            </>
          )}

          {tab === "affichage" && (
            <>
              <RibbonGroup label="Affichages">
                <RibbonBigButton icon="printLayout" label="Page" active={layout === "print"} onClick={() => setLayout("print")} />
                <RibbonBigButton icon="web" label="Web" active={layout === "web"} onClick={() => setLayout("web")} />
                <RibbonBigButton icon="read" label="Lecture" active={layout === "read"} onClick={() => setLayout("read")} />
              </RibbonGroup>

              <RibbonGroup label="Afficher">
                <div className="wc-col">
                  <RibbonButton icon="panelLeft" label="Volet de navigation" active={navOpen} onClick={() => setNavOpen((value) => !value)} />
                  <RibbonButton icon="margins" label="Règles" active={rulerOpen} onClick={() => setRulerOpen((value) => !value)} />
                  <RibbonButton icon="gridlines" label="Repères" onClick={() => notify("Les repères de paragraphe sont visibles dans le document.")} />
                </div>
              </RibbonGroup>

              <RibbonGroup label="Zoom">
                <div className="wc-zoom-group">
                  <RibbonIconButton icon="zoomOut" label="Zoom arrière" onClick={() => setZoom((value) => Math.max(50, value - 10))} />
                  <input
                    type="range"
                    min={50}
                    max={150}
                    step={10}
                    value={zoom}
                    aria-label="Niveau de zoom"
                    onChange={(event) => setZoom(Number(event.target.value))}
                  />
                  <RibbonIconButton icon="zoomIn" label="Zoom avant" onClick={() => setZoom((value) => Math.min(150, value + 10))} />
                  <span className="wc-zoom-value">{zoom} %</span>
                </div>
                <RibbonButton icon="printLayout" label="Page entière" onClick={() => { setZoom(100); setLayout("print"); }} />
              </RibbonGroup>

              <RibbonGroup label="Fenêtre">
                <RibbonButton icon="external" label="Plein écran" onClick={toggleFullscreen} />
                <RibbonButton icon="doc" label="Nouvelle fenêtre" onClick={() => window.open(window.location.href, "_blank")} />
              </RibbonGroup>

              <RibbonGroup label="Document">
                <RibbonButton
                  icon="download"
                  label="Exporter pour Word"
                  onClick={exportDocument}
                />
                <RibbonButton icon="printLayout" label="Imprimer" onClick={() => window.print()} />
              </RibbonGroup>
            </>
          )}
        </div>
      )}

      <div className="wc-body">
        {navOpen && !fileOpen && layout !== "read" && (
          <aside className="wc-nav">
            <div className="wc-nav-head">
              <span>Navigation</span>
              <button
                type="button"
                aria-label="Fermer le volet de navigation"
                onClick={() => setNavOpen(false)}
              >
                <WIcon name="close" size={14} />
              </button>
            </div>
            <div className="wc-nav-search">
              <WIcon name="search" size={14} />
              <input
                value={navFilter}
                onChange={(event) => setNavFilter(event.target.value)}
                placeholder="Rechercher un titre ou un document"
                aria-label="Rechercher un titre ou un document"
              />
            </div>

            <div className="wc-nav-section">
              <div className="wc-nav-title">
                <span>Documents</span>
                <button type="button" aria-label="Nouveau document" onClick={() => setFileOpen(true)}>
                  <WIcon name="plus" size={14} />
                </button>
              </div>
              <div className="wc-nav-docs">
                {filteredPages.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    className={`wc-nav-doc${item.id === page.id ? " is-active" : ""}`}
                    onClick={() => openPage(item.id)}
                  >
                    <span>{item.emoji}</span>
                    <span>{item.title || "Sans titre"}</span>
                  </button>
                ))}
              </div>
            </div>

            <div className="wc-nav-section wc-nav-outline">
              <div className="wc-nav-title">
                <span>Titres</span>
                <span className="wc-nav-count">{outline.length}</span>
              </div>
              {filteredOutline.length ? (
                filteredOutline.map((item, index) => (
                  <button
                    key={`${item.text}-${index}`}
                    type="button"
                    className={`wc-nav-heading is-level-${item.level}`}
                    onClick={() => goToHeading(outline.indexOf(item))}
                  >
                    {item.text}
                  </button>
                ))
              ) : (
                <p className="wc-nav-empty">
                  Ajoutez des titres avec les styles Titre 1, 2 ou 3 pour afficher le plan.
                </p>
              )}
            </div>

            <div className="wc-nav-section wc-nav-info">
              <div className="wc-nav-title">
                <span>Document</span>
              </div>
              <dl>
                <div>
                  <dt>Modifié</dt>
                  <dd>{new Date(page.updatedAt).toLocaleDateString("fr-FR", { day: "numeric", month: "short" })}</dd>
                </div>
                <div>
                  <dt>Mots</dt>
                  <dd>{wordStats.words}</dd>
                </div>
                <div>
                  <dt>Lecture</dt>
                  <dd>~{wordStats.minutes} min</dd>
                </div>
              </dl>
            </div>
          </aside>
        )}

        <div className="wc-canvas">
          {layout === "read" ? (
            <div className="wc-readbar">
              <span>Mode lecture</span>
              <button type="button" className="ws-btn ws-btn--ghost" onClick={() => setLayout("print")}>
                Quitter la lecture
              </button>
            </div>
          ) : null}

          <div
            className={`wc-sheet${rulerOpen && layout === "print" ? " has-rulers" : ""}${layout === "web" ? " is-web" : ""}`}
            style={pageStyle}
          >
            {rulerOpen && layout === "print" && (
              <>
                <div className="wc-ruler-corner" />
                <div className="wc-ruler-h" style={{ width: pageWidth }}>
                  <span className="wc-ruler-margin" style={{ left: 0, width: marginPx }} />
                  <span className="wc-ruler-margin" style={{ right: 0, width: marginPx }} />
                  {Array.from({ length: totalCm + 1 }).map((_, index) => (
                    <span
                      className="wc-ruler-tick"
                      key={index}
                      style={{ left: `${(index / totalCm) * 100}%` }}
                    >
                      <i />
                      <b>{index}</b>
                    </span>
                  ))}
                </div>
                <div className="wc-ruler-v" style={{ height: pageHeight }}>
                  {Array.from({ length: totalCm + 1 }).map((_, index) => (
                    <span
                      className="wc-ruler-tick"
                      key={index}
                      style={{ top: `${(index / totalCm) * 100}%` }}
                    >
                      <i />
                      {index % 2 === 0 && <b>{index}</b>}
                    </span>
                  ))}
                </div>
              </>
            )}

            <article
              className={`wc-page${readOnly ? " is-readonly" : ""}${columns === 2 ? " is-columns" : ""}`}
            >
              {showHeader && (
                <header className="wc-page-header">
                  <span>{data.projectName}</span>
                  <span>{page.title || "Document"}</span>
                </header>
              )}

              <div className="wc-title-row">
                <div className="wc-emoji-wrap">
                  <button
                    type="button"
                    className="wc-emoji"
                    aria-label="Changer l'icône du document"
                    onClick={() => setEmojiOpen((value) => !value)}
                  >
                    {page.emoji}
                  </button>
                  {emojiOpen && (
                    <div className="wc-emoji-pop">
                      {EMOJIS.map((emoji) => (
                        <button
                          key={emoji}
                          type="button"
                          onClick={() => {
                            updatePage(page.id, { emoji });
                            setEmojiOpen(false);
                          }}
                        >
                          {emoji}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
                <input
                  className="wc-title-input"
                  value={page.title}
                  aria-label="Titre du document"
                  placeholder="Document sans titre"
                  readOnly={readOnly}
                  onChange={(event) => {
                    updatePage(page.id, { title: event.target.value, updatedAt: Date.now() });
                    setSaveState("saving");
                    window.clearTimeout(saveTimer.current);
                    saveTimer.current = window.setTimeout(() => setSaveState("saved"), 500);
                  }}
                />
              </div>
              <div className="wc-doc-meta">
                <span className="ws-avatar ws-avatar--xs" style={{ background: author?.color }}>
                  {author?.initials ?? "PP"}
                </span>
                <span>{author?.name ?? "Équipe projet"}</span>
                <span>·</span>
                <span>{formatLong(new Date(page.updatedAt).toISOString().slice(0, 10))}</span>
                <span>·</span>
                <span>{wordStats.words} mots</span>
                {readOnly && <span className="wc-lock-chip">Lecture seule</span>}
              </div>

              <div
                ref={editorRef}
                className="wc-doc-editor"
                contentEditable={!readOnly}
                suppressContentEditableWarning
                spellCheck={spellcheck}
                lang={language}
                role="textbox"
                aria-multiline="true"
                aria-label="Contenu du document"
                onInput={syncFromEditor}
                onClick={(event) => {
                  const figure = (event.target as HTMLElement).closest(
                    "figure.wc-diagram",
                  ) as HTMLElement | null;
                  if (!figure || readOnly) {
                    diagramTarget.current = null;
                    setDiagramSelected(false);
                    return;
                  }
                  diagramTarget.current = figure;
                  setDiagramSelected(true);
                }}
                onDoubleClick={(event) => {
                  const figure = (event.target as HTMLElement).closest(
                    "figure.wc-diagram",
                  ) as HTMLElement | null;
                  if (figure) {
                    event.preventDefault();
                    openDiagramEdit(figure);
                  }
                }}
                onKeyDown={(event) => {
                  if (event.key === "Tab") {
                    event.preventDefault();
                    document.execCommand("insertText", false, "    ");
                  }
                }}
              />

              {showFooter && (
                <footer className="wc-page-footer">
                  <span>{data.projectName}</span>
                  <span>Page 1 sur 1</span>
                </footer>
              )}
            </article>
          </div>

          {statsOpen && (
            <aside className="wc-stats">
              <div className="wc-stats-head">
                <strong>Statistiques</strong>
                <button type="button" aria-label="Fermer" onClick={() => setStatsOpen(false)}>
                  <WIcon name="close" size={14} />
                </button>
              </div>
              <dl>
                <div>
                  <dt>Mots</dt>
                  <dd>{wordStats.words}</dd>
                </div>
                <div>
                  <dt>Caractères (sans espaces)</dt>
                  <dd>{wordStats.characters}</dd>
                </div>
                <div>
                  <dt>Paragraphes</dt>
                  <dd>{wordStats.paragraphs}</dd>
                </div>
                <div>
                  <dt>Temps de lecture</dt>
                  <dd>~{wordStats.minutes} min</dd>
                </div>
                <div>
                  <dt>Titres</dt>
                  <dd>{outline.length}</dd>
                </div>
              </dl>
              <p className="wc-stats-note">Statistiques du document ouvert, mises à jour à la frappe.</p>
            </aside>
          )}
        </div>
      </div>

      <div className="wc-statusbar">
        <span className="wc-status-item">Page 1 sur 1</span>
        <span className="wc-status-sep" />
        <span className="wc-status-item">{wordStats.words} mots</span>
        <span className="wc-status-sep wc-status-hide-sm" />
        <span className="wc-status-item wc-status-hide-sm">Français (France)</span>
        <span className="wc-status-spacer" />
        <span className={`wc-status-item${saveState === "saving" ? " is-saving" : ""}`}>
          {saveState === "saving" ? "Enregistrement…" : "Enregistré localement"}
        </span>
        <span className="wc-status-sep" />
        <button
          type="button"
          className="wc-status-btn"
          aria-label="Zoom arrière"
          onClick={() => setZoom((value) => Math.max(50, value - 10))}
        >
          <WIcon name="zoomOut" size={14} />
        </button>
        <input
          className="wc-status-zoom"
          type="range"
          min={50}
          max={150}
          step={10}
          value={zoom}
          aria-label="Zoom du document"
          onChange={(event) => setZoom(Number(event.target.value))}
        />
        <button
          type="button"
          className="wc-status-btn"
          aria-label="Zoom avant"
          onClick={() => setZoom((value) => Math.min(150, value + 10))}
        >
          <WIcon name="zoomIn" size={14} />
        </button>
        <span className="wc-status-zoom-value">{zoom} %</span>
        <span className="wc-status-sep wc-status-hide-sm" />
        <button
          type="button"
          className={`wc-status-btn${layout === "print" ? " is-active" : ""}`}
          aria-label="Affichage page"
          title="Affichage page"
          onClick={() => setLayout("print")}
        >
          <WIcon name="printLayout" size={14} />
        </button>
        <button
          type="button"
          className={`wc-status-btn${layout === "read" ? " is-active" : ""}`}
          aria-label="Mode lecture"
          title="Mode lecture"
          onClick={() => setLayout(layout === "read" ? "print" : "read")}
        >
          <WIcon name="read" size={14} />
        </button>
      </div>

      {fileOpen && (
        <div className="wc-backstage">
          <div className="wc-backstage-side">
            <button type="button" className="wc-backstage-back" onClick={() => setFileOpen(false)}>
              <WIcon name="chevronLeft" size={16} />
              Retour au document
            </button>
            <div className="wc-backstage-brand">
              <span className="pp-brand-logo">P+</span>
              <div>
                <strong>Projet Plus</strong>
                <small>Documents</small>
              </div>
            </div>
            <nav aria-label="Menu Fichier">
              <button type="button" className="is-active" onClick={() => setFileOpen(true)}>
                <WIcon name="plus" size={16} /> Nouveau
              </button>
              <button type="button" onClick={() => notify("Utilisez la liste des documents récents pour ouvrir un fichier.")}>
                <WIcon name="doc" size={16} /> Ouvrir
              </button>
              <button
                type="button"
                onClick={() => {
                  setFileOpen(false);
                  window.dispatchEvent(new CustomEvent("pp:import"));
                }}
              >
                <WIcon name="upload" size={16} /> Importer un fichier
              </button>
              <button
                type="button"
                onClick={() => {
                  setFileOpen(false);
                  notify(
                    `${page.title} · ${wordStats.words} mots · ${wordStats.paragraphs} paragraphes · lecture ~${wordStats.minutes} min.`,
                  );
                }}
              >
                <WIcon name="info" size={16} /> Informations
              </button>
              <button type="button" onClick={() => { setFileOpen(false); setReadOnly(true); }}>
                <WIcon name="lock" size={16} /> Protéger
              </button>
              <span className="wc-backstage-sep" />
              <button type="button" onClick={exportDocument}>
                <WIcon name="download" size={16} /> Exporter pour Word
              </button>
              <button type="button" onClick={() => window.print()}>
                <WIcon name="printLayout" size={16} /> Imprimer
              </button>
              <button type="button" onClick={duplicate}>
                <WIcon name="copy" size={16} /> Dupliquer
              </button>
              <button type="button" className="is-danger" onClick={remove}>
                <WIcon name="trash" size={16} /> Supprimer
              </button>
            </nav>
            <div className="wc-backstage-foot">
              <strong>{page.title || "Sans titre"}</strong>
              <span>
                {wordStats.words} mots · {wordStats.minutes} min de lecture
              </span>
              <span>Enregistré sur cet ordinateur</span>
            </div>
          </div>

          <div className="wc-backstage-main">
            <div className="wc-backstage-hero">
              <p className="wc-backstage-eyebrow">Fichier</p>
              <h2>Bonjour Camille</h2>
              <p>Créez un document à partir d&apos;un modèle, ou reprenez un document récent.</p>
            </div>

            <section className="wc-backstage-section">
              <div className="wc-backstage-section-head">
                <h3>Nouveau document</h3>
                <span>{DOCUMENT_TEMPLATES.length} modèles WordCraft</span>
              </div>
              <div className="wc-template-cats" role="group" aria-label="Catégories de modèles">
                {templateCategories.map((category) => (
                  <button
                    type="button"
                    key={category}
                    className={templateCategory === category ? "is-active" : ""}
                    onClick={() => setTemplateCategory(category)}
                  >
                    {category}
                  </button>
                ))}
              </div>
              <div className="wc-template-grid">
                {visibleTemplates.map((template) => (
                  <button
                    type="button"
                    className="wc-template"
                    key={template.id}
                    onClick={() => createFromTemplate(template)}
                  >
                    <span className={`wc-template-preview is-${template.id}`}>
                      <span className="wc-template-emoji">{template.emoji}</span>
                      <span className="wc-template-lines">
                        <i />
                        <i />
                        <i />
                        <i />
                      </span>
                    </span>
                    <span className="wc-template-copy">
                      <strong>{template.name}</strong>
                      <small>{template.description}</small>
                      <em>{template.category}</em>
                    </span>
                  </button>
                ))}
              </div>
            </section>

            <section className="wc-backstage-section">
              <div className="wc-backstage-section-head">
                <h3>Documents récents</h3>
                <button type="button" className="wc-backstage-link" onClick={() => setFileOpen(false)}>
                  Voir le document ouvert
                </button>
              </div>
              <div className="wc-recent-list">
                {data.pages.map((item) => (
                  <button
                    type="button"
                    key={item.id}
                    className={`wc-recent${item.id === page.id ? " is-current" : ""}`}
                    onClick={() => {
                      openPage(item.id);
                      setFileOpen(false);
                    }}
                  >
                    <span className="wc-recent-icon">{item.emoji}</span>
                    <span className="wc-recent-copy">
                      <strong>{item.title || "Sans titre"}</strong>
                      <small>
                        Modifié le{" "}
                        {new Date(item.updatedAt).toLocaleDateString("fr-FR", {
                          day: "numeric",
                          month: "long",
                          year: "numeric",
                        })}
                      </small>
                    </span>
                    {item.id === page.id && <span className="wc-recent-badge">Ouvert</span>}
                  </button>
                ))}
              </div>
            </section>

            <div className="wc-backstage-tip">
              <WIcon name="sparkles" size={16} />
              <p>
                Les documents sont enregistrés automatiquement dans votre navigateur. Exportez-les
                pour les ouvrir dans Word, ou imprimez-les en PDF.
              </p>
            </div>
          </div>
        </div>
      )}

      {diagramSelected && (
        <div
          className="wc-diagram-tools"
          role="toolbar"
          aria-label="Diagramme sélectionné"
          onMouseDown={(event) => event.preventDefault()}
        >
          <span>
            <WIcon name="diagram" size={13} />
            Diagramme
          </span>
          <button
            type="button"
            onClick={() => {
              const figure = diagramTarget.current;
              setDiagramSelected(false);
              if (figure) openDiagramEdit(figure);
            }}
          >
            <WIcon name="pencil" size={13} />
            Modifier
          </button>
          <button
            type="button"
            className="is-danger"
            onClick={() => {
              diagramTarget.current?.remove();
              diagramTarget.current = null;
              setDiagramSelected(false);
              syncFromEditor();
              notify("Diagramme supprimé.");
            }}
          >
            <WIcon name="trash" size={13} />
            Supprimer
          </button>
        </div>
      )}

      <DiagramDialog
        open={diagramOpen}
        mode={diagramMode}
        initial={diagramInitial}
        target="document"
        hint="Cliquez sur le diagramme pour le modifier ou le supprimer."
        onClose={() => setDiagramOpen(false)}
        onConfirm={confirmDiagram}
        onDelete={diagramMode === "update" ? deleteDiagram : undefined}
      />
    </div>
  );
}
