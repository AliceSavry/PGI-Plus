"use client";

import { useEffect, type CSSProperties } from "react";
import {
  ACCENTS,
  PROJECT_ICONS,
  accentChoice,
  type Appearance,
} from "./workspace-context";
import { WIcon } from "./ws-icons";

export function AppearanceDialog({
  open,
  appearance,
  onChange,
  onClose,
}: {
  open: boolean;
  appearance: Appearance;
  onChange: (patch: Partial<Appearance>) => void;
  onClose: () => void;
}) {
  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;
  const accent = accentChoice(appearance.accent);

  return (
    <div
      className="pp-dialog-scrim"
      role="dialog"
      aria-modal="true"
      aria-labelledby="pp-appearance-title"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div className="pp-dialog pp-appearance-dialog">
        <div className="pp-dialog-head">
          <div>
            <p className="pp-dialog-eyebrow">Personnalisation</p>
            <h2 id="pp-appearance-title">Apparence de l&apos;espace</h2>
          </div>
          <button type="button" className="pp-dialog-close" aria-label="Fermer" onClick={onClose}>
            <WIcon name="close" size={18} />
          </button>
        </div>

        <div className="pp-appearance-body">
          <section className="pp-appearance-section">
            <div className="pp-appearance-label-row">
              <span className="pp-appearance-label">
                <WIcon name="palette" size={15} />
                Couleur d&apos;accent
              </span>
              <span className="pp-appearance-value">{accent.label}</span>
            </div>
            <div className="pp-swatches" role="group" aria-label="Couleur d'accent">
              {ACCENTS.map((choice) => (
                <button
                  type="button"
                  key={choice.id}
                  className={`pp-swatch${appearance.accent === choice.id ? " is-active" : ""}`}
                  style={{ background: choice.color }}
                  aria-pressed={appearance.accent === choice.id}
                  aria-label={choice.label}
                  title={choice.label}
                  onClick={() => onChange({ accent: choice.id })}
                >
                  {appearance.accent === choice.id && <WIcon name="check" size={15} />}
                </button>
              ))}
            </div>
            <p className="pp-appearance-hint">
              La couleur s&apos;applique aux boutons, aux onglets actifs et aux repères du
              projet.
            </p>
          </section>

          <section className="pp-appearance-section">
            <div className="pp-appearance-label-row">
              <span className="pp-appearance-label">Icône du projet</span>
              <span className="pp-appearance-value">{appearance.icon}</span>
            </div>
            <div className="pp-icon-grid" role="group" aria-label="Icône du projet">
              {PROJECT_ICONS.map((icon) => (
                <button
                  type="button"
                  key={icon}
                  className={`pp-icon-choice${appearance.icon === icon ? " is-active" : ""}`}
                  aria-pressed={appearance.icon === icon}
                  aria-label={`Icône ${icon}`}
                  onClick={() => onChange({ icon })}
                >
                  {icon}
                </button>
              ))}
            </div>
          </section>

          <div
            className="pp-appearance-preview"
            style={{ "--preview-accent": accent.color, "--preview-soft": accent.soft } as CSSProperties}
          >
            <span className="pp-appearance-preview-icon">{appearance.icon}</span>
            <span className="pp-appearance-preview-copy">
              <strong>Aperçu</strong>
              <small>Votre espace, à votre couleur.</small>
            </span>
            <span className="pp-appearance-preview-btn">Nouvelle tâche</span>
          </div>
        </div>

        <div className="pp-dialog-actions">
          <button type="button" className="ws-btn ws-btn--primary" onClick={onClose}>
            Terminé
          </button>
        </div>
      </div>
    </div>
  );
}
