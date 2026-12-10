"use client";

import { useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import { WIcon } from "./ws-icons";
import {
  DIAGRAM_CATEGORIES,
  DIAGRAM_PALETTES,
  DIAGRAM_TYPES,
  defaultDiagramLabels,
  diagramPalette,
  diagramType,
  fitDiagramLabels,
  renderDiagramSvg,
  type DiagramCategoryId,
} from "@/lib/diagrams";

export interface DiagramValue {
  type: string;
  labels: string[];
  palette: string;
}

export interface DiagramDialogProps {
  open: boolean;
  mode: "insert" | "update";
  initial?: Partial<DiagramValue>;
  target?: "document" | "feuille" | "diapositive";
  hint?: string;
  onClose: () => void;
  onConfirm: (value: DiagramValue) => void;
  onDelete?: () => void;
}

export function DiagramDialog({
  open,
  mode,
  initial,
  target = "document",
  hint,
  onClose,
  onConfirm,
  onDelete,
}: DiagramDialogProps) {
  const [mounted, setMounted] = useState(false);
  const [category, setCategory] = useState<"all" | DiagramCategoryId>("all");
  const [typeId, setTypeId] = useState(initial?.type ?? "list-basic");
  const [labels, setLabels] = useState<string[]>(
    fitDiagramLabels(initial?.type ?? "list-basic", initial?.labels ?? defaultDiagramLabels(initial?.type ?? "list-basic")),
  );
  const [palette, setPalette] = useState(initial?.palette ?? "navy");

  useEffect(() => setMounted(true), []);

  const initialSignature = initial ? JSON.stringify(initial) : "";

  useEffect(() => {
    if (!open) return;
    const nextType = initial?.type ?? "list-basic";
    setTypeId(nextType);
    setLabels(fitDiagramLabels(nextType, initial?.labels ?? defaultDiagramLabels(nextType)));
    setPalette(initial?.palette ?? "navy");
    setCategory("all");
    // The signature keeps the dialog from resetting while the user types.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, initialSignature]);

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.stopPropagation();
        onClose();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  const type = diagramType(typeId);
  const activePalette = diagramPalette(palette);

  const filtered = useMemo(
    () =>
      category === "all"
        ? DIAGRAM_TYPES
        : DIAGRAM_TYPES.filter((item) => item.category === category),
    [category],
  );

  const categoryLabel =
    DIAGRAM_CATEGORIES.find((item) => item.id === type.category)?.label ?? "Diagramme";

  const preview = useMemo(
    () => renderDiagramSvg(type.id, labels, palette, { ariaLabel: `Aperçu : ${type.label}` }),
    [type.id, labels, palette, type.label],
  );

  if (!mounted || !open) return null;

  const pickCategory = (next: "all" | DiagramCategoryId) => {
    setCategory(next);
    if (next !== "all" && !DIAGRAM_TYPES.some((item) => item.id === typeId && item.category === next)) {
      const first = DIAGRAM_TYPES.find((item) => item.category === next);
      if (first) {
        setTypeId(first.id);
        setLabels(defaultDiagramLabels(first.id));
      }
    }
  };

  const pickType = (nextId: string) => {
    setTypeId(nextId);
    setLabels(defaultDiagramLabels(nextId));
  };

  const setLabel = (index: number, value: string) => {
    setLabels((current) => {
      const next = [...current];
      next[index] = value;
      return next;
    });
  };

  const submit = () => {
    onConfirm({
      type: type.id,
      labels: fitDiagramLabels(type.id, labels),
      palette,
    });
  };

  const targetText =
    target === "feuille" ? "votre feuille" : target === "diapositive" ? "votre diapositive" : "votre document";

  return createPortal(
    <div
      className="dg-scrim"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div
        className="dg-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="dg-title"
        onMouseDown={(event) => event.stopPropagation()}
      >
        <header className="dg-head">
          <div className="dg-head-copy">
            <p className="dg-eyebrow">
              <WIcon name="diagram" size={13} />
              {mode === "insert" ? "Insertion · Diagramme" : "Diagramme · Modification"}
            </p>
            <h2 id="dg-title">{mode === "insert" ? "Insérer un diagramme" : "Modifier le diagramme"}</h2>
            <p>
              {mode === "insert"
                ? `Choisissez un modèle, ajustez les textes, puis insérez-le dans ${targetText}.`
                : "Changez le modèle, les couleurs ou les textes, puis mettez le diagramme à jour."}
            </p>
          </div>
          <button type="button" className="dg-close" aria-label="Fermer" onClick={onClose}>
            <WIcon name="close" size={17} />
          </button>
        </header>

        <div className="dg-body">
          <nav className="dg-cats" aria-label="Catégories de diagrammes">
            <button
              type="button"
              className={category === "all" ? "is-active" : ""}
              onClick={() => pickCategory("all")}
            >
              <span>Tout</span>
              <small>{DIAGRAM_TYPES.length}</small>
            </button>
            {DIAGRAM_CATEGORIES.map((item) => {
              const count = DIAGRAM_TYPES.filter((entry) => entry.category === item.id).length;
              return (
                <button
                  type="button"
                  key={item.id}
                  className={category === item.id ? "is-active" : ""}
                  onClick={() => pickCategory(item.id)}
                >
                  <span>{item.label}</span>
                  <small>{count}</small>
                </button>
              );
            })}
          </nav>

          <div className="dg-gallery-col">
            <div className="dg-gallery-top">
              <strong>{category === "all" ? "Tous les modèles" : categoryLabel}</strong>
              <span>{filtered.length} modèle{filtered.length > 1 ? "s" : ""}</span>
            </div>
            <div className="dg-gallery" role="listbox" aria-label="Modèles de diagrammes">
              {filtered.map((item) => {
                const active = item.id === typeId;
                return (
                  <button
                    type="button"
                    key={item.id}
                    role="option"
                    aria-selected={active}
                    className={`dg-card${active ? " is-active" : ""}`}
                    onClick={() => pickType(item.id)}
                  >
                    <span className="dg-thumb">
                      <span
                        className="dg-thumb-svg"
                        dangerouslySetInnerHTML={{
                          __html: renderDiagramSvg(item.id, item.labels, active ? palette : "slate", {
                            compact: true,
                            ariaLabel: item.label,
                          }),
                        }}
                      />
                      {active && (
                        <span className="dg-thumb-check">
                          <WIcon name="check" size={11} />
                        </span>
                      )}
                    </span>
                    <span className="dg-card-label">{item.label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <aside className="dg-preview" aria-label="Aperçu du diagramme">
            <div className="dg-preview-canvas" dangerouslySetInnerHTML={{ __html: preview }} />
            <div className="dg-preview-title">
              <strong>{type.label}</strong>
              <span>{categoryLabel}</span>
            </div>
            <p className="dg-preview-desc">{type.description}</p>

            <div className="dg-section">
              <div className="dg-section-head">
                <span>Couleur</span>
                <small>{activePalette.label}</small>
              </div>
              <div className="dg-palettes">
                {DIAGRAM_PALETTES.map((item) => (
                  <button
                    type="button"
                    key={item.id}
                    className={item.id === palette ? "is-active" : ""}
                    onClick={() => setPalette(item.id)}
                    aria-label={item.label}
                    aria-pressed={item.id === palette}
                    title={item.label}
                  >
                    <i style={{ background: item.solid }} />
                    <i style={{ background: item.accent }} />
                  </button>
                ))}
              </div>
            </div>

            <div className="dg-section">
              <div className="dg-section-head">
                <span>Textes</span>
                <small>{labels.length} blocs</small>
              </div>
              <div className="dg-label-list">
                {labels.map((label, index) => (
                  <label key={index}>
                    <span>{index + 1}</span>
                    <input
                      value={label}
                      onChange={(event) => setLabel(index, event.target.value)}
                      placeholder={`Bloc ${index + 1}`}
                      aria-label={`Texte du bloc ${index + 1}`}
                      maxLength={38}
                    />
                  </label>
                ))}
              </div>
            </div>
          </aside>
        </div>

        <footer className="dg-foot">
          <div className="dg-foot-left">
            {onDelete && mode === "update" ? (
              <button type="button" className="dg-delete" onClick={onDelete}>
                <WIcon name="trash" size={14} />
                Supprimer
              </button>
            ) : (
              <span className="dg-hint">
                <WIcon name="sparkles" size={14} />
                {hint ?? "Cliquez sur le diagramme pour le modifier."}
              </span>
            )}
          </div>
          <div className="dg-foot-actions">
            <button type="button" className="ws-btn ws-btn--ghost" onClick={onClose}>
              Annuler
            </button>
            <button type="button" className="ws-btn ws-btn--primary dg-submit" onClick={submit}>
              <WIcon name="diagram" size={15} />
              {mode === "insert" ? "Insérer le diagramme" : "Mettre à jour"}
            </button>
          </div>
        </footer>
      </div>
    </div>,
    document.body,
  );
}
