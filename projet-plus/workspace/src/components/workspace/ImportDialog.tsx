"use client";

import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type DragEvent,
} from "react";
import { useWorkspace } from "./workspace-context";
import { WIcon } from "./ws-icons";
import {
  blocksToPageHtml,
  importSourceLabel,
  parseImportFile,
  type ImportResult,
  type ImportSource,
} from "@/lib/importers";
import { DECK_THEMES, createSlide, escapeText, type Slide } from "@/lib/presentation-data";

const SOURCES: {
  id: ImportSource;
  label: string;
  icon: string;
  accept: string;
  hint: string;
  tip: string;
}[] = [
  {
    id: "notion",
    label: "Notion",
    icon: "doc",
    accept: ".zip,.md,.markdown,.html,.htm,.csv,.txt,.json",
    hint: "Archive .zip, Markdown, HTML ou CSV",
    tip: "Dans Notion, ouvrez le menu ⋯ de la page → Exporter → « Markdown & CSV », puis déposez le .zip ici. Une page seule peut aussi être exportée en .md ou .html.",
  },
  {
    id: "word",
    label: "WORD",
    icon: "doc",
    accept: ".docx",
    hint: ".docx (Word 2007 et plus récent)",
    tip: "Les titres, paragraphes, listes et tableaux sont repris. Pour un ancien .doc, enregistrez-le d'abord au format .docx depuis Word ou LibreOffice.",
  },
  {
    id: "pdf",
    label: "PDF",
    icon: "printLayout",
    accept: ".pdf",
    hint: ".pdf contenant du texte",
    tip: "Le texte du PDF est extrait avec ses titres. La mise en page et les images ne sont pas reprises. Un PDF scanné (photo de pages) doit d'abord passer par un logiciel d'OCR.",
  },
  {
    id: "pptx",
    label: "POWERPOINT",
    icon: "presentation",
    accept: ".pptx,.ppsx",
    hint: ".pptx (PowerPoint 2007 et plus récent)",
    tip: "Les titres, textes et notes de chaque diapositive sont repris. Les images, formes et animations ne sont pas converties : vos diapositives sont réhabillées avec un thème Projet Plus.",
  },
];

function blockLabel(result: ImportResult, index: number): string {
  const block = result.blocks[index];
  if (!block) return "";
  switch (block.kind) {
    case "heading":
      return "Titre";
    case "bullet":
      return "Puce";
    case "quote":
      return "Citation";
    case "code":
      return "Code";
    case "table":
      return `Tableau (${block.rows.length} lignes)`;
    default:
      return "Texte";
  }
}

function blockText(result: ImportResult, index: number): string {
  const block = result.blocks[index];
  if (!block) return "";
  if (block.kind === "table") {
    return block.rows[0]?.join(" · ") ?? "";
  }
  return block.text;
}

export function ImportDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { addPage, updatePage, openPage, addDeck, updateDeck, openDeck, notify } = useWorkspace();
  const [source, setSource] = useState<ImportSource>("notion");
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const [destination, setDestination] = useState<"document" | "presentation">("document");
  const [theme, setTheme] = useState("artcraft");
  const [fileName, setFileName] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);
  const activeSource = SOURCES.find((item) => item.id === source) ?? SOURCES[0];

  const reset = useCallback(() => {
    setBusy(false);
    setResult(null);
    setError(null);
    setTitle("");
    setFileName("");
    setDragging(false);
    setDestination("document");
    setTheme("artcraft");
    setSource("notion");
  }, []);

  useEffect(() => {
    if (!open) reset();
  }, [open, reset]);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !busy) onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [busy, onClose, open]);

  const handleFile = useCallback(async (file: File) => {
    setBusy(true);
    setError(null);
    setResult(null);
    setFileName(file.name);
    try {
      const parsed = await parseImportFile(file);
      setResult(parsed);
      setSource(parsed.source);
      setTitle(parsed.title.slice(0, 140));
      setDestination(parsed.source === "pptx" ? "presentation" : "document");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Ce fichier n'a pas pu être lu.");
    } finally {
      setBusy(false);
    }
  }, []);

  const onDrop = useCallback(
    (event: DragEvent<HTMLDivElement>) => {
      event.preventDefault();
      setDragging(false);
      const file = event.dataTransfer.files?.[0];
      if (file) void handleFile(file);
    },
    [handleFile],
  );

  const runImport = useCallback(() => {
    if (!result) return;
    const cleanTitle = title.trim() || result.title || "Import";
    try {
      if (destination === "document") {
        const html = blocksToPageHtml(result.blocks);
        const pageId = addPage(cleanTitle);
        updatePage(pageId, { html, title: cleanTitle, updatedAt: Date.now() });
        openPage(pageId);
        notify(`« ${cleanTitle} » importé depuis ${importSourceLabel(result.source)}.`);
      } else {
        const slides: Slide[] = result.slides.map((item) =>
          createSlide(item.layout, {
            title: escapeText(item.title),
            body: item.bodyHtml,
            alt: item.alt,
            notes: item.notes,
          }),
        );
        if (!slides.length) throw new Error("Aucune diapositive à créer.");
        const deckId = addDeck(cleanTitle, slides);
        updateDeck(deckId, { theme });
        openDeck(deckId);
        notify(
          `Présentation « ${cleanTitle} » créée : ${slides.length} diapositive${
            slides.length > 1 ? "s" : ""
          }.`,
        );
      }
      onClose();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "L'import a échoué.");
    }
  }, [
    addDeck,
    addPage,
    destination,
    notify,
    onClose,
    openDeck,
    openPage,
    result,
    theme,
    title,
    updateDeck,
    updatePage,
  ]);

  if (!open) return null;

  const slideCount =
    result?.slides.length ?? 0;

  return (
    <div
      className="imp-scrim"
      role="dialog"
      aria-modal="true"
      aria-label="Importer un document"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !busy) onClose();
      }}
    >
      <div className="imp-dialog">
        <header className="imp-head">
          <div className="imp-head-copy">
            <span className="imp-eyebrow">Importer</span>
            <h2>Depuis Notion, Word, un PDF ou PowerPoint</h2>
            <p>Tout est lu sur votre ordinateur. Aucun fichier n'est envoyé sur Internet.</p>
          </div>
          <button
            type="button"
            className="imp-close"
            aria-label="Fermer"
            onClick={onClose}
            disabled={busy}
          >
            <WIcon name="close" size={18} />
          </button>
        </header>

        <div className="imp-sources" role="tablist" aria-label="Type de fichier">
          {SOURCES.map((item) => (
            <button
              key={item.id}
              type="button"
              role="tab"
              aria-selected={source === item.id}
              className={`imp-source${source === item.id ? " is-active" : ""}`}
              onClick={() => {
                setSource(item.id);
                setError(null);
              }}
            >
              <WIcon name={item.icon} size={18} />
              <span>
                <strong>{item.label}</strong>
                <small>{item.hint}</small>
              </span>
            </button>
          ))}
        </div>

        <div className="imp-body">
          <div className="imp-main">
            <div
              className={`imp-drop${dragging ? " is-dragging" : ""}${busy ? " is-busy" : ""}`}
              onDragOver={(event) => {
                event.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={onDrop}
            >
              <input
                ref={inputRef}
                type="file"
                accept={activeSource.accept}
                aria-label="Choisir un fichier à importer"
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  event.target.value = "";
                  if (file) void handleFile(file);
                }}
              />
              {busy ? (
                <>
                  <span className="imp-spinner" aria-hidden="true" />
                  <strong>Lecture de « {fileName} »…</strong>
                  <p>Extraction du texte et des titres.</p>
                </>
              ) : result ? (
                <>
                  <span className="imp-drop-icon imp-drop-icon--ok">
                    <WIcon name="check" size={22} />
                  </span>
                  <strong>{fileName}</strong>
                  <p>
                    {importSourceLabel(result.source)} · {result.blocks.length} bloc
                    {result.blocks.length > 1 ? "s" : ""} · {slideCount} diapositive
                    {slideCount > 1 ? "s" : ""} possible{slideCount > 1 ? "s" : ""}
                  </p>
                  <button
                    type="button"
                    className="imp-again"
                    onClick={() => inputRef.current?.click()}
                  >
                    Choisir un autre fichier
                  </button>
                </>
              ) : (
                <>
                  <span className="imp-drop-icon">
                    <WIcon name="upload" size={24} />
                  </span>
                  <strong>Déposez votre fichier ici</strong>
                  <p>{activeSource.hint} — ou</p>
                  <button
                    type="button"
                    className="ws-btn ws-btn--primary"
                    onClick={() => inputRef.current?.click()}
                  >
                    Parcourir mes fichiers
                  </button>
                </>
              )}
            </div>

            {error && (
              <div className="imp-error" role="alert">
                <WIcon name="warning" size={17} />
                <span>{error}</span>
              </div>
            )}

            {result && !busy && (
              <>
                <div className="imp-preview">
                  <div className="imp-preview-head">
                    <span>Aperçu du contenu détecté</span>
                    <span className="imp-badge">{importSourceLabel(result.source)}</span>
                  </div>
                  <ol className="imp-blocks">
                    {result.blocks.slice(0, 6).map((block, index) => (
                      <li key={index} className={`is-${block.kind}`}>
                        <span>{blockLabel(result, index)}</span>
                        <p>{blockText(result, index).slice(0, 120)}</p>
                      </li>
                    ))}
                    {result.blocks.length > 6 && (
                      <li className="is-more">
                        + {result.blocks.length - 6} autre
                        {result.blocks.length - 6 > 1 ? "s" : ""} bloc
                        {result.blocks.length - 6 > 1 ? "s" : ""}
                      </li>
                    )}
                  </ol>
                  {result.details && <p className="imp-details">{result.details}</p>}
                </div>

                <div className="imp-note">
                  <WIcon name="info" size={15} />
                  <p>{result.note}</p>
                </div>
              </>
            )}

            {!result && !busy && (
              <div className="imp-tip">
                <WIcon name="info" size={15} />
                <p>{activeSource.tip}</p>
              </div>
            )}
          </div>

          <aside className="imp-side">
            <label className="imp-field">
              Nom dans Projet Plus
              <input
                value={title}
                placeholder="Titre du document ou de la présentation"
                onChange={(event) => setTitle(event.target.value)}
                disabled={!result || busy}
              />
            </label>

            <fieldset className="imp-destination" disabled={!result || busy}>
              <legend>Créer</legend>
              <button
                type="button"
                className={destination === "document" ? "is-active" : ""}
                onClick={() => setDestination("document")}
                aria-pressed={destination === "document"}
              >
                <WIcon name="doc" size={18} />
                <span>
                  <strong>Un document</strong>
                  <small>Éditable comme dans Word</small>
                </span>
              </button>
              <button
                type="button"
                className={destination === "presentation" ? "is-active" : ""}
                onClick={() => setDestination("presentation")}
                aria-pressed={destination === "presentation"}
              >
                <WIcon name="presentation" size={18} />
                <span>
                  <strong>Une présentation</strong>
                  <small>
                    {result?.source === "pptx"
                      ? `${slideCount} diapositive${slideCount > 1 ? "s" : ""} d'origine`
                      : "Une diapositive par titre"}
                  </small>
                </span>
              </button>
            </fieldset>

            {destination === "presentation" && (
              <label className="imp-field">
                Thème des diapositives
                <select value={theme} onChange={(event) => setTheme(event.target.value)}>
                  {DECK_THEMES.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.label}
                    </option>
                  ))}
                </select>
              </label>
            )}

            <div className="imp-summary">
              <strong>Ce qui sera repris</strong>
              <ul>
                <li>Titres et niveaux de titre</li>
                <li>Paragraphes et listes à puces</li>
                <li>Citations, code et tableaux</li>
                {result?.source === "pptx" && <li>Notes du présentateur</li>}
              </ul>
              <p>Images et mise en page avancée ne sont pas converties.</p>
            </div>
          </aside>
        </div>

        <footer className="imp-foot">
          <span className="imp-foot-note">
            <WIcon name="lock" size={14} />
            Lecture locale, sans compte
          </span>
          <button type="button" className="ws-btn ws-btn--ghost" onClick={onClose} disabled={busy}>
            Annuler
          </button>
          <button
            type="button"
            className="ws-btn ws-btn--primary"
            onClick={runImport}
            disabled={!result || busy || !title.trim()}
          >
            <WIcon name="upload" size={16} />
            {destination === "document" ? "Importer le document" : "Créer la présentation"}
          </button>
        </footer>
      </div>
    </div>
  );
}
