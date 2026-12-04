"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useWorkspace } from "../workspace-context";
import { WIcon } from "../ws-icons";
import {
  PRIORITY_META,
  PROJECT_END,
  PROJECT_START,
  STATUS_META,
  addDays,
  daysBetween,
  formatShort,
  memberById,
  parseISO,
  type Task,
  type TaskStatus,
} from "@/lib/workspace-data";

const TODAY = "2026-11-27";
const ROW_HEIGHT = 50;

const ZOOMS = [
  { value: 64, label: "Jour", hint: "64 px / jour" },
  { value: 32, label: "Semaine", hint: "32 px / jour" },
  { value: 16, label: "Mois", hint: "16 px / jour" },
];

function buildDays(start: string, end: string): string[] {
  const days: string[] = [];
  let cursor = start;
  while (cursor <= end && days.length < 400) {
    days.push(cursor);
    cursor = addDays(cursor, 1);
  }
  return days;
}

export function GanttView() {
  const { data, updateTask, openTask, newTask, notify } = useWorkspace();
  const [zoom, setZoom] = useState(32);
  const [hideDone, setHideDone] = useState(false);
  const [showLinks, setShowLinks] = useState(true);
  const [hovered, setHovered] = useState<string | null>(null);
  const [panning, setPanning] = useState(false);
  const [showAllDeps, setShowAllDeps] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);
  const panRef = useRef<{ x: number; left: number } | null>(null);
  const suppressClick = useRef(false);
  const autoScrolled = useRef(false);
  const [drag, setDrag] = useState<{
    id: string;
    mode: "move" | "end";
    startX: number;
    baseStart: string;
    baseEnd: string;
    delta: number;
    moved: boolean;
  } | null>(null);

  const days = useMemo(() => buildDays(PROJECT_START, PROJECT_END), []);
  const tasks = useMemo(
    () => data.tasks.filter((task) => !hideDone || task.status !== "done"),
    [data.tasks, hideDone],
  );
  const totalWidth = days.length * zoom;

  useEffect(() => {
    if (autoScrolled.current) return;
    const element = scrollRef.current;
    if (!element) return;
    const timer = window.setTimeout(() => {
      const index = daysBetween(PROJECT_START, TODAY);
      element.scrollLeft = Math.max(0, index * zoom - element.clientWidth / 2);
      autoScrolled.current = true;
    }, 80);
    return () => window.clearTimeout(timer);
  }, [zoom]);

  useEffect(() => {
    if (!drag) return;
    const onMove = (event: PointerEvent) => {
      const delta = Math.round((event.clientX - drag.startX) / zoom);
      setDrag((current) =>
        current
          ? { ...current, delta, moved: current.moved || Math.abs(event.clientX - current.startX) > 3 }
          : current,
      );
    };
    const onUp = () => {
      setDrag((current) => {
        if (!current) return null;
        if (current.moved && current.delta !== 0) {
          suppressClick.current = true;
          window.setTimeout(() => {
            suppressClick.current = false;
          }, 120);
          if (current.mode === "move") {
            updateTask(current.id, {
              start: addDays(current.baseStart, current.delta),
              end: addDays(current.baseEnd, current.delta),
            });
            notify("Dates de la tâche mises à jour.");
          } else {
            const nextEnd = addDays(current.baseEnd, current.delta);
            if (nextEnd >= current.baseStart) {
              updateTask(current.id, { end: nextEnd });
              notify("Échéance ajustée.");
            }
          }
        }
        return null;
      });
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    return () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
    };
  }, [drag, zoom, updateTask, notify]);

  const scrollToToday = () => {
    if (!scrollRef.current) return;
    const index = daysBetween(PROJECT_START, TODAY);
    scrollRef.current.scrollTo({
      left: Math.max(0, index * zoom - scrollRef.current.clientWidth / 2),
      behavior: "smooth",
    });
  };

  const nudge = (direction: -1 | 1) => {
    const element = scrollRef.current;
    if (!element) return;
    const amount = Math.max(280, Math.round(element.clientWidth * 0.72));
    element.scrollBy({ left: direction * amount, behavior: "smooth" });
  };

  const months = useMemo(() => {
    const groups: { label: string; start: number; days: number }[] = [];
    days.forEach((day, index) => {
      const date = parseISO(day);
      const label = new Intl.DateTimeFormat("fr-FR", { month: "long", year: "numeric" }).format(date);
      const last = groups[groups.length - 1];
      if (last && last.label === label) last.days += 1;
      else groups.push({ label, start: index, days: 1 });
    });
    return groups;
  }, [days]);

  const weeks = useMemo(() => {
    const groups: { label: string; start: number; days: number }[] = [];
    days.forEach((day, index) => {
      const date = parseISO(day);
      const startOfWeek = new Date(date);
      const offset = (date.getDay() + 6) % 7;
      startOfWeek.setDate(date.getDate() - offset);
      const label = new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "short" }).format(startOfWeek);
      const last = groups[groups.length - 1];
      if (last && last.label === label) last.days += 1;
      else groups.push({ label, start: index, days: 1 });
    });
    return groups;
  }, [days]);

  const positions = useMemo(() => {
    const map = new Map<string, { start: number; end: number; top: number }>();
    tasks.forEach((task, index) => {
      const start = Math.max(0, daysBetween(PROJECT_START, task.start));
      const end = Math.max(start, Math.min(days.length - 1, daysBetween(PROJECT_START, task.end)));
      map.set(task.id, { start, end, top: 64 + index * ROW_HEIGHT });
    });
    return map;
  }, [tasks, days.length]);

  const dragOffset = (task: Task) => {
    if (!drag || drag.id !== task.id) return 0;
    if (drag.mode === "move") return drag.delta;
    return 0;
  };

  const dependencies = useMemo(
    () =>
      tasks.flatMap((task) =>
        task.deps
          .map((depId) => {
            const from = positions.get(depId);
            const to = positions.get(task.id);
            const pred = data.tasks.find((item) => item.id === depId);
            if (!from || !to || !pred) return null;
            return {
              key: `${depId}-${task.id}`,
              pred,
              task,
              from,
              to,
              done: pred.status === "done",
              late: pred.status !== "done" && pred.end >= task.start,
            };
          })
          .filter(
            (
              edge,
            ): edge is {
              key: string;
              pred: Task;
              task: Task;
              from: { start: number; end: number; top: number };
              to: { start: number; end: number; top: number };
              done: boolean;
              late: boolean;
            } => Boolean(edge),
          ),
      ),
    [data.tasks, positions, tasks],
  );

  const blockedTasks = tasks.filter(
    (task) =>
      task.status !== "done" &&
      task.deps.some((depId) => {
        const pred = data.tasks.find((item) => item.id === depId);
        return pred && pred.status !== "done";
      }),
  );
  const readyDeps = dependencies.filter((edge) => edge.done).length;
  const highlighted = (edge: { pred: Task; task: Task }) =>
    hovered === edge.pred.id || hovered === edge.task.id;

  return (
    <div className="ws-view ws-gantt-view">
      <div className="ws-view-head">
        <div>
          <h2>Timeline Gantt</h2>
          <p>
            Naviguez de gauche à droite, déplacez les barres et lisez les antériorités d&apos;un
            coup d&apos;œil.
          </p>
        </div>
        <div className="ws-view-actions">
          <button type="button" className="ws-btn ws-btn--ghost" onClick={scrollToToday}>
            <WIcon name="target" size={16} />
            Aujourd&apos;hui
          </button>
          <button type="button" className="ws-btn ws-btn--primary" onClick={() => newTask("todo")}>
            <WIcon name="plus" size={16} />
            Nouvelle tâche
          </button>
        </div>
      </div>

      <div className="ws-toolbar ws-gantt-toolbar">
        <div className="ws-segment" role="group" aria-label="Zoom de la timeline">
          {ZOOMS.map((item) => (
            <button
              key={item.value}
              type="button"
              className={zoom === item.value ? "is-active" : ""}
              title={item.hint}
              onClick={() => setZoom(item.value)}
            >
              {item.label}
            </button>
          ))}
        </div>
        <label className="ws-checkbox">
          <input type="checkbox" checked={hideDone} onChange={(event) => setHideDone(event.target.checked)} />
          <span>Masquer les tâches terminées</span>
        </label>
        <label className="ws-checkbox">
          <input
            type="checkbox"
            checked={showLinks}
            onChange={(event) => setShowLinks(event.target.checked)}
          />
          <span>Afficher les liens</span>
        </label>
        <span className="ws-toolbar-spacer" />
        <div className="ws-legend">
          <span>
            <i style={{ background: "#1B9A68" }} /> Antériorité terminée
          </span>
          <span>
            <i style={{ background: "#D64545" }} /> En attente
          </span>
        </div>
      </div>

      <div className="ws-gantt-nav" role="group" aria-label="Navigation dans la timeline">
        <div className="ws-gantt-nav-buttons">
          <button type="button" aria-label="Reculer dans la timeline" onClick={() => nudge(-1)}>
            <WIcon name="chevronLeft" size={17} />
          </button>
          <button type="button" aria-label="Avancer dans la timeline" onClick={() => nudge(1)}>
            <WIcon name="chevronRight" size={17} />
          </button>
        </div>
        <span className="ws-gantt-nav-range">
          {formatShort(PROJECT_START)} → {formatShort(PROJECT_END)}
        </span>
        <span className="ws-gantt-nav-hint">
          <WIcon name="drag" size={13} />
          Glissez la timeline ou utilisez les flèches pour naviguer
        </span>
        <button type="button" className="ws-gantt-nav-today" onClick={scrollToToday}>
          <WIcon name="target" size={14} />
          Aujourd&apos;hui
        </button>
      </div>

      <div className={`ws-gantt-shell${panning ? " is-panning" : ""}`}>
        <div className="ws-gantt-left">
          <div className="ws-gantt-left-head">
            <span>Tâches · {tasks.length}</span>
            <span className="ws-gantt-count">{blockedTasks.length} en attente</span>
          </div>
          {tasks.map((task) => {
            const member = memberById(task.assignee, data.members);
            const status = STATUS_META[task.status];
            const blocked = blockedTasks.some((item) => item.id === task.id);
            return (
              <button
                type="button"
                className={`ws-gantt-task${hovered === task.id ? " is-hovered" : ""}`}
                key={task.id}
                onClick={() => openTask(task.id)}
                onMouseEnter={() => setHovered(task.id)}
                onMouseLeave={() => setHovered(null)}
              >
                <span className="ws-gantt-grip">
                  <WIcon name="drag" size={13} />
                </span>
                <span className="ws-gantt-task-copy">
                  <span className="ws-gantt-task-title">{task.title}</span>
                  <span className="ws-gantt-task-meta">
                    <span className="ws-dot" style={{ background: PRIORITY_META[task.priority].color }} />
                    {task.progress} %
                    {blocked && (
                      <span className="ws-gantt-task-dep is-late" title="Antériorités encore ouvertes">
                        <WIcon name="link" size={11} />
                        {task.deps.length}
                      </span>
                    )}
                    {!blocked && task.deps.length > 0 && (
                      <span className="ws-gantt-task-dep" title="Antériorités terminées">
                        <WIcon name="link" size={11} />
                        {task.deps.length}
                      </span>
                    )}
                    {(task.attachments ?? []).length > 0 && (
                      <span className="ws-gantt-task-dep" title="Documents attachés">
                        <WIcon name="paperclip" size={11} />
                        {(task.attachments ?? []).length}
                      </span>
                    )}
                    {task.clientId && (
                      <span
                        className="ws-gantt-task-client"
                        title={data.clients.find((client) => client.id === task.clientId)?.name}
                      >
                        <WIcon name="building" size={10} />
                        {data.clients.find((client) => client.id === task.clientId)?.name}
                      </span>
                    )}
                  </span>
                  <span className="ws-gantt-row-progress">
                    <span style={{ width: `${task.progress}%`, background: status.color }} />
                  </span>
                </span>
                <span className="ws-avatar ws-avatar--xs" style={{ background: member.color }}>
                  {member.initials}
                </span>
              </button>
            );
          })}
        </div>

        <div
          className="ws-gantt-scroll"
          ref={scrollRef}
          onWheel={(event) => {
            if (event.shiftKey) {
              event.currentTarget.scrollLeft += event.deltaY || event.deltaX;
              event.preventDefault();
            }
          }}
          onPointerDown={(event) => {
            const target = event.target as HTMLElement;
            if (target.closest(".ws-gantt-bar, button, a, input")) return;
            panRef.current = {
              x: event.clientX,
              left: event.currentTarget.scrollLeft,
            };
            setPanning(true);
            event.currentTarget.setPointerCapture(event.pointerId);
          }}
          onPointerMove={(event) => {
            if (!panRef.current) return;
            event.currentTarget.scrollLeft =
              panRef.current.left - (event.clientX - panRef.current.x);
          }}
          onPointerUp={() => {
            panRef.current = null;
            setPanning(false);
          }}
          onPointerCancel={() => {
            panRef.current = null;
            setPanning(false);
          }}
        >
          <div
            className="ws-gantt-canvas"
            style={{ width: totalWidth, minHeight: 64 + tasks.length * ROW_HEIGHT }}
          >
            <div className="ws-gantt-header">
              <div className="ws-gantt-months">
                {months.map((month) => (
                  <span key={month.label} style={{ width: month.days * zoom }}>
                    {month.label}
                  </span>
                ))}
              </div>
              <div className="ws-gantt-weeks">
                {weeks.map((week) => (
                  <span key={`${week.label}-${week.start}`} style={{ width: week.days * zoom }}>
                    {zoom >= 20 ? week.label : ""}
                  </span>
                ))}
              </div>
            </div>

            <div
              className="ws-gantt-grid"
              style={{
                height: tasks.length * ROW_HEIGHT,
                backgroundSize: `${zoom}px 100%`,
              }}
            >
              {days.map((day, index) => {
                const date = parseISO(day);
                const weekend = date.getDay() === 0 || date.getDay() === 6;
                return (
                  <span
                    key={day}
                    className={`ws-gantt-day${weekend ? " is-weekend" : ""}`}
                    style={{ left: index * zoom, width: zoom }}
                  />
                );
              })}
            </div>

            {showLinks && (
              <svg
                className="ws-gantt-links"
                width={totalWidth}
                height={64 + tasks.length * ROW_HEIGHT}
                aria-hidden="true"
              >
                {dependencies.map((edge) => {
                  const sx = (edge.from.end + 1) * zoom;
                  const sy = edge.from.top + ROW_HEIGHT / 2;
                  const tx = edge.to.start * zoom;
                  const ty = edge.to.top + ROW_HEIGHT / 2;
                  const midX = sx + Math.max(14, Math.min(28, zoom));
                  const path =
                    tx > sx + 24
                      ? `M${sx},${sy} H${midX} V${ty} H${tx - 7}`
                      : `M${sx},${sy} H${midX} V${ty} H${tx - 7}`;
                  const color = edge.done ? "#1B9A68" : edge.late ? "#D64545" : "#8DA0B5";
                  const active = highlighted(edge);
                  return (
                    <g
                      key={edge.key}
                      className={`ws-gantt-link${active ? " is-active" : ""}${
                        hovered && !active ? " is-dim" : ""
                      }`}
                    >
                      <path
                        d={path}
                        fill="none"
                        stroke={color}
                        strokeWidth={active ? 2.4 : 1.5}
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        strokeDasharray={edge.done ? undefined : "5 4"}
                      />
                      <path d={`M${tx - 2},${ty} l-7,-3.6 v7.2 Z`} fill={color} />
                    </g>
                  );
                })}
              </svg>
            )}

            {tasks.map((task, index) => {
              const start = Math.max(0, daysBetween(PROJECT_START, task.start));
              const end = Math.min(days.length - 1, daysBetween(PROJECT_START, task.end));
              const left = (start + dragOffset(task)) * zoom + 2;
              const width = Math.max(zoom * 0.8, (end - start + 1) * zoom - 4);
              const meta = STATUS_META[task.status];
              const isDragging = drag?.id === task.id;
              const blocked = blockedTasks.some((item) => item.id === task.id);
              return (
                <div
                  key={task.id}
                  className={`ws-gantt-bar${isDragging ? " is-dragging" : ""}${
                    hovered === task.id ? " is-hovered" : ""
                  }${blocked ? " is-blocked" : ""}`}
                  style={{
                    left,
                    top: 64 + index * ROW_HEIGHT + 13,
                    width,
                    background: meta.color,
                    color: "#ffffff",
                    borderColor: blocked ? "#D64545" : meta.color,
                  }}
                  onMouseEnter={() => setHovered(task.id)}
                  onMouseLeave={() => setHovered(null)}
                  onPointerDown={(event) => {
                    if ((event.target as HTMLElement).classList.contains("ws-gantt-handle")) return;
                    setDrag({
                      id: task.id,
                      mode: "move",
                      startX: event.clientX,
                      baseStart: task.start,
                      baseEnd: task.end,
                      delta: 0,
                      moved: false,
                    });
                  }}
                  onClick={() => {
                    if (!suppressClick.current) openTask(task.id);
                  }}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(event) => {
                    if (event.key === "Enter") openTask(task.id);
                  }}
                  title={`${task.title} · ${formatShort(task.start)} → ${formatShort(task.end)} · ${task.progress} %${
                    blocked ? " · antériorités en attente" : ""
                  }`}
                  aria-label={`${task.title}, du ${formatShort(task.start)} au ${formatShort(task.end)}, ${task.progress} pour cent`}
                >
                  <span
                    className="ws-gantt-bar-progress"
                    style={{ width: `${task.progress}%`, background: "rgba(255,255,255,0.28)" }}
                  />
                  <span className="ws-gantt-bar-label">
                    {width > 108 ? task.title : ""}
                  </span>
                  {width > 46 && <span className="ws-gantt-bar-pct">{task.progress} %</span>}
                  {blocked && <span className="ws-gantt-bar-lock" title="Antériorités en attente">!</span>}
                  <span
                    className="ws-gantt-handle"
                    onPointerDown={(event) => {
                      event.stopPropagation();
                      setDrag({
                        id: task.id,
                        mode: "end",
                        startX: event.clientX,
                        baseStart: task.start,
                        baseEnd: task.end,
                        delta: 0,
                        moved: false,
                      });
                    }}
                    title="Ajuster la fin"
                  />
                </div>
              );
            })}

            <div
              className="ws-gantt-today"
              style={{ left: daysBetween(PROJECT_START, TODAY) * zoom }}
            >
              <span>Aujourd&apos;hui</span>
            </div>
          </div>
        </div>
      </div>

      <div className="ws-gantt-deps-card">
        <div className="ws-gantt-deps-head">
          <div>
            <h3>
              <WIcon name="link" size={16} />
              Antériorités
            </h3>
            <p>
              {dependencies.length} lien{dependencies.length > 1 ? "s" : ""} · {readyDeps}{" "}
              terminé{readyDeps > 1 ? "s" : ""} · {blockedTasks.length} tâche
              {blockedTasks.length > 1 ? "s" : ""} en attente
            </p>
          </div>
          {dependencies.length > 4 && (
            <button
              type="button"
              className="ws-link-btn"
              onClick={() => setShowAllDeps((value) => !value)}
            >
              {showAllDeps ? "Réduire" : "Tout afficher"}
              <WIcon name={showAllDeps ? "chevronUp" : "chevronDown"} size={14} />
            </button>
          )}
        </div>
        <div className={`ws-gantt-deps-list${showAllDeps ? " is-expanded" : ""}`}>
          {dependencies.length === 0 && (
            <p className="ws-gantt-deps-empty">
              Aucune antériorité définie. Ouvrez une tâche pour relier les étapes entre elles.
            </p>
          )}
          {dependencies.slice(0, showAllDeps ? dependencies.length : 4).map((edge) => (
            <button
              type="button"
              className={`ws-gantt-dep${edge.done ? " is-done" : edge.late ? " is-late" : ""}`}
              key={edge.key}
              onMouseEnter={() => setHovered(edge.pred.id)}
              onMouseLeave={() => setHovered(null)}
              onClick={() => openTask(edge.task.id)}
            >
              <span className="ws-gantt-dep-title">{edge.pred.title}</span>
              <WIcon name="arrowRight" size={13} />
              <span className="ws-gantt-dep-title">{edge.task.title}</span>
              <span
                className="ws-gantt-dep-badge"
                style={{
                  color: edge.done ? "#1B9A68" : edge.late ? "#D64545" : "#8A5A00",
                  background: edge.done ? "#E7F7F0" : edge.late ? "#FDECEC" : "#FFF3DA",
                }}
              >
                {edge.done ? "prêt" : edge.late ? "en retard" : "en attente"}
              </span>
            </button>
          ))}
        </div>
      </div>

      <p className="ws-hint">
        <WIcon name="info" size={15} />
        Glissez le fond de la timeline pour la parcourir, une barre pour la déplacer et son bord
        droit pour ajuster la fin. Les pointillés rouges signalent une antériorité qui bloque.
      </p>
    </div>
  );
}
