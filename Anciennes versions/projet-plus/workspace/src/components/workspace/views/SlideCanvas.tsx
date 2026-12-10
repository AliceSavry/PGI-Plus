"use client";

import { useLayoutEffect, useRef, type CSSProperties } from "react";
import { WIcon } from "../ws-icons";
import type { DeckTheme, Slide } from "@/lib/presentation-data";
import { defaultDiagramLabels, renderDiagramSvg } from "@/lib/diagrams";

export function themeStyle(theme: DeckTheme): CSSProperties {
  return {
    "--dk-bg": theme.bg,
    "--dk-bg-alt": theme.bgAlt,
    "--dk-surface": theme.surface,
    "--dk-ink": theme.ink,
    "--dk-muted": theme.muted,
    "--dk-accent": theme.accent,
    "--dk-accent-soft": theme.accentSoft,
    "--dk-line": theme.line,
    "--dk-display": theme.display,
    "--dk-body": theme.body,
  } as CSSProperties;
}

function EditableHtml({
  value,
  onChange,
  className,
  placeholder,
  editable,
  multiline = true,
  label,
  onFocus,
}: {
  value: string;
  onChange?: (value: string) => void;
  className: string;
  placeholder: string;
  editable?: boolean;
  multiline?: boolean;
  label: string;
  onFocus?: () => void;
}) {
  const ref = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    const element = ref.current;
    if (!element) return;
    if (document.activeElement === element) return;
    if (element.innerHTML !== value) element.innerHTML = value;
  }, [value]);

  if (!editable) {
    return (
      <div
        className={className}
        aria-label={label}
        dangerouslySetInnerHTML={{ __html: value }}
      />
    );
  }

  return (
    <div
      ref={ref}
      className={`${className} is-editable`}
      contentEditable
      suppressContentEditableWarning
      role="textbox"
      aria-multiline={multiline}
      aria-label={label}
      data-placeholder={placeholder}
      spellCheck
      onFocus={onFocus}
      onInput={(event) => onChange?.(event.currentTarget.innerHTML)}
      onKeyDown={(event) => {
        if (!multiline && event.key === "Enter") event.preventDefault();
        if (event.key === "Escape") event.currentTarget.blur();
      }}
      onPaste={(event) => {
        event.preventDefault();
        const text = event.clipboardData.getData("text/plain");
        document.execCommand("insertText", false, text);
      }}
    />
  );
}

function EditableText({
  value,
  onChange,
  className,
  placeholder,
  editable,
  label,
}: {
  value: string;
  onChange?: (value: string) => void;
  className: string;
  placeholder: string;
  editable?: boolean;
  label: string;
}) {
  const ref = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    const element = ref.current;
    if (!element) return;
    if (document.activeElement === element) return;
    if (element.innerText !== value) element.innerText = value;
  }, [value]);

  if (!editable) {
    return (
      <div className={className} aria-label={label}>
        {value}
      </div>
    );
  }

  return (
    <div
      ref={ref}
      className={`${className} is-editable`}
      contentEditable
      suppressContentEditableWarning
      role="textbox"
      aria-multiline="true"
      aria-label={label}
      data-placeholder={placeholder}
      spellCheck
      onInput={(event) => onChange?.(event.currentTarget.innerText)}
      onKeyDown={(event) => {
        if (event.key === "Escape") event.currentTarget.blur();
      }}
      onPaste={(event) => {
        event.preventDefault();
        document.execCommand(
          "insertText",
          false,
          event.clipboardData.getData("text/plain"),
        );
      }}
    />
  );
}

function AltLines({ value }: { value: string }) {
  const lines = value
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
  return (
    <>
      {lines.map((line, index) => (
        <p key={`${index}-${line.slice(0, 12)}`}>{line}</p>
      ))}
    </>
  );
}

export function SlideCanvas({
  slide,
  theme,
  index,
  total,
  deckTitle,
  editable = false,
  mini = false,
  onPatch,
  onEditDiagram,
}: {
  slide: Slide;
  theme: DeckTheme;
  index: number;
  total: number;
  deckTitle?: string;
  editable?: boolean;
  mini?: boolean;
  onPatch?: (patch: Partial<Slide>) => void;
  onEditDiagram?: () => void;
}) {
  const patch = (value: Partial<Slide>) => onPatch?.(value);
  const diagram = slide.diagram ?? {
    type: "cycle-basic",
    labels: defaultDiagramLabels("cycle-basic"),
    palette: "navy",
  };
  const title = (
    <EditableHtml
      value={slide.title}
      onChange={(value) => patch({ title: value })}
      className="dk-title"
      placeholder="Titre de la diapositive"
      editable={editable}
      multiline={false}
      label="Titre de la diapositive"
      onFocus={() => undefined}
    />
  );

  return (
    <div
      className={`dk-slide dk-layout-${slide.layout}${mini ? " is-mini" : ""}${
        theme.dark ? " is-dark" : ""
      }`}
      style={themeStyle(theme)}
      data-layout={slide.layout}
      data-slide={index + 1}
    >
      <div className="dk-slide-grain" aria-hidden="true" />

      {slide.layout === "cover" && (
        <div className="dk-cover">
          <div className="dk-cover-rule" aria-hidden="true" />
          <EditableHtml
            value={slide.body}
            onChange={(value) => patch({ body: value })}
            className="dk-eyebrow"
            placeholder="Sur-titre (facultatif)"
            editable={editable}
            multiline={false}
            label="Sur-titre"
          />
          {title}
          <EditableText
            value={slide.alt}
            onChange={(value) => patch({ alt: value })}
            className="dk-cover-sub"
            placeholder="Sous-titre : à qui, pourquoi, quand"
            editable={editable}
            label="Sous-titre"
          />
        </div>
      )}

      {slide.layout === "title" && (
        <div className="dk-title-only">
          <div className="dk-rule" aria-hidden="true" />
          {title}
          <EditableText
            value={slide.alt}
            onChange={(value) => patch({ alt: value })}
            className="dk-subtitle"
            placeholder="Précision ou sous-titre"
            editable={editable}
            label="Sous-titre"
          />
        </div>
      )}

      {slide.layout === "bullets" && (
        <div className="dk-bullets">
          {title}
          <EditableHtml
            value={slide.body}
            onChange={(value) => patch({ body: value })}
            className="dk-body-html"
            placeholder="Une puce par ligne (commencez par - )"
            editable={editable}
            label="Contenu de la diapositive"
          />
        </div>
      )}

      {slide.layout === "twoCols" && (
        <div className="dk-two-cols">
          {title}
          <div className="dk-two-grid">
            <EditableHtml
              value={slide.body}
              onChange={(value) => patch({ body: value })}
              className="dk-col dk-body-html"
              placeholder="Colonne de gauche"
              editable={editable}
              label="Colonne de gauche"
            />
            <div className="dk-col dk-col-alt">
              {editable ? (
                <EditableText
                  value={slide.alt}
                  onChange={(value) => patch({ alt: value })}
                  className="dk-alt-lines"
                  placeholder="Colonne de droite : une ligne par point"
                  editable
                  label="Colonne de droite"
                />
              ) : (
                <AltLines value={slide.alt} />
              )}
            </div>
          </div>
        </div>
      )}

      {slide.layout === "quote" && (
        <div className="dk-quote">
          <EditableHtml
            value={slide.body}
            onChange={(value) => patch({ body: value })}
            className="dk-quote-text"
            placeholder="La citation à retenir"
            editable={editable}
            label="Citation"
          />
          <EditableText
            value={slide.alt}
            onChange={(value) => patch({ alt: value })}
            className="dk-quote-author"
            placeholder="Auteur ou source"
            editable={editable}
            label="Auteur de la citation"
          />
        </div>
      )}

      {slide.layout === "section" && (
        <div className="dk-section">
          <span className="dk-section-number" aria-hidden="true">
            {String(index + 1).padStart(2, "0")}
          </span>
          {title}
          <EditableText
            value={slide.alt}
            onChange={(value) => patch({ alt: value })}
            className="dk-section-sub"
            placeholder="Ce que couvre cette partie"
            editable={editable}
            label="Description de la partie"
          />
        </div>
      )}

      {slide.layout === "metric" && (
        <div className="dk-metric">
          {title}
          <EditableHtml
            value={slide.body}
            onChange={(value) => patch({ body: value })}
            className="dk-metric-label"
            placeholder="Ce que mesure ce chiffre"
            editable={editable}
            label="Libellé du chiffre"
          />
          <EditableText
            value={slide.alt}
            onChange={(value) => patch({ alt: value })}
            className="dk-metric-source"
            placeholder="Source ou précision"
            editable={editable}
            label="Source du chiffre"
          />
        </div>
      )}

      {slide.layout === "image" && (
        <div className="dk-image">
          {title}
          <div className="dk-image-frame">
            {slide.image ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={slide.image} alt={slide.alt || "Illustration de la diapositive"} />
            ) : (
              <div className="dk-image-empty">
                <WIcon name="image" size={30} />
                {editable && <span>Choisissez « Image » dans l'onglet Insertion</span>}
              </div>
            )}
          </div>
          <EditableText
            value={slide.alt}
            onChange={(value) => patch({ alt: value })}
            className="dk-caption"
            placeholder="Légende de l'image"
            editable={editable}
            label="Légende"
          />
        </div>
      )}

      {slide.layout === "diagram" && (
        <div className="dk-diagram">
          {title}
          <div
            className="dk-diagram-card"
            role="img"
            aria-label={`Diagramme de la diapositive ${index + 1}`}
            title={editable ? "Double-cliquez pour modifier le diagramme" : undefined}
            onDoubleClick={() => {
              if (editable) onEditDiagram?.();
            }}
            dangerouslySetInnerHTML={{
              __html: renderDiagramSvg(diagram.type, diagram.labels, diagram.palette, {
                ariaLabel: "Diagramme de la diapositive",
              }),
            }}
          />
          {editable && !mini && (
            <button type="button" className="dk-diagram-chip" onClick={onEditDiagram}>
              <WIcon name="diagram" size={12} />
              Modifier le diagramme
            </button>
          )}
          {editable ? (
            <EditableText
              value={slide.alt}
              onChange={(value) => patch({ alt: value })}
              className="dk-diagram-caption"
              placeholder="Légende du diagramme (facultatif)"
              editable={!mini}
              label="Légende du diagramme"
            />
          ) : (
            slide.alt && <p className="dk-diagram-caption">{slide.alt}</p>
          )}
        </div>
      )}

      {!mini && (
        <footer className="dk-slide-foot">
          <span>{deckTitle}</span>
          <span>
            {index + 1} / {total}
          </span>
        </footer>
      )}
    </div>
  );
}
