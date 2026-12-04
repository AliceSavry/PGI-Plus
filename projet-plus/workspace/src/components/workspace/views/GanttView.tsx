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
  toISO,
  type Task,
  type TaskStatus,
} from "@/lib/workspace-data";

const TODAY = "2026-11-27";
const ROW_HEIGHT = 46;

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
  const [zoom, setZoom] = useState(20);
  const [hideDone, setHideDone] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);
  const suppressClick = useRef(false);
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
    scrollRef.current.scrollTo({ left: Math.max(0, index * zoom - 240), behavior: "smooth" });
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
      map.set(task.id, { start, end, top: index * ROW_HEIGHT });
    });
    return map;
  }, [tasks, days.length]);

  const dragOffset = (task: Task) => {
    if (!drag || drag.id !== task.id) return 0;
    if (drag.mode === "move") return drag.delta;
    return 0;
  };

  return (
    <div className="ws-view ws-gantt-view">
      <div className="ws-view-head">
        <div>
          <h2>Timeline Gantt</h2>
          <p>Visualisez les échéances et les antériorités. Glissez une barre pour déplacer une tâche.</p>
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

      <div className="ws-toolbar">
        <div className="ws-segment" role="group" aria-label="Zoom de la timeline">
          {[
            { value: 12, label: "Compact" },
            { value: 20, label: "Semaine" },
            { value: 32, label: "Large" },
          ].map((item) => (
            <button
              key={item.value}
              type="button"
              className={zoom === item.value ? "is-active" : ""}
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
        <span className="ws-toolbar-spacer" />
        <div className="ws-legend">
          {(Object.keys(STATUS_META) as TaskStatus[]).map((status) => (
            <span key={status}>
              <i style={{ background: STATUS_META[status].color }} />
              {STATUS_META[status].label}
            </span>
          ))}
        </div>
      </div>

      <div className="ws-gantt-shell">
        <div className="ws-gantt-left">
          <div className="ws-gantt-left-head">
            <span>Tâches</span>
            <span className="ws-gantt-count">{tasks.length}</span>
          </div>
          {tasks.map((task) => {
            const member = memberById(task.assignee);
            return (
              <button
                type="button"
                className="ws-gantt-task"
                key={task.id}
                onClick={() => openTask(task.id)}
              >
                <span className="ws-gantt-grip">
                  <WIcon name="drag" size={13} />
                </span>
                <span className="ws-gantt-task-copy">
                  <span className="ws-gantt-task-title">{task.title}</span>
                  <span className="ws-gantt-task-meta" style={{ color: PRIORITY_META[task.priority].color }}>
                    <span className="ws-dot" style={{ background: PRIORITY_META[task.priority].color }} />
                    {task.priority}
                  </span>
                </span>
                <span className="ws-avatar ws-avatar--xs" style={{ background: member.color }}>
                  {member.initials}
                </span>
              </button>
            );
          })}
        </div>

        <div className="ws-gantt-scroll" ref={scrollRef}>
          <div className="ws-gantt-canvas" style={{ width: totalWidth }}>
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
                    {week.label}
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

            <svg
              className="ws-gantt-links"
              width={totalWidth}
              height={tasks.length * ROW_HEIGHT}
              aria-hidden="true"
            >
              {tasks.flatMap((task) =>
                task.deps.map((depId) => {
                  const from = positions.get(depId);
                  const to = positions.get(task.id);
                  if (!from || !to) return null;
                  const sx = (from.end + 1) * zoom;
                  const sy = from.top + 23;
                  const tx = to.start * zoom;
                  const ty = to.top + 23;
                  const route = tx < sx + 16;
                  const midX = route ? Math.max(sx, tx) + 16 : Math.max(sx + 10, tx - 10);
                  const path = `M${sx},${sy} H${midX} V${ty} H${tx - 4}`;
                  return (
                    <g key={`${depId}-${task.id}`}>
                      <path d={path} fill="none" stroke="#94a3b8" strokeWidth="1.3" />
                      <path d={`M${tx - 4},${ty} l-5,-3 v6 Z`} fill="#94a3b8" />
                    </g>
                  );
                }),
              )}
            </svg>

            {tasks.map((task, index) => {
              const start = Math.max(0, daysBetween(PROJECT_START, task.start));
              const end = Math.min(days.length - 1, daysBetween(PROJECT_START, task.end));
              const left = (start + dragOffset(task)) * zoom + 2;
              const width = Math.max(zoom * 0.8, (end - start + 1) * zoom - 4);
              const meta = STATUS_META[task.status];
              const isDragging = drag?.id === task.id;
              return (
                <div
                  key={task.id}
                  className={`ws-gantt-bar${isDragging ? " is-dragging" : ""}`}
                  style={{
                    left,
                    top: 58 + index * ROW_HEIGHT + 11,
                    width,
                    background: meta.color,
                    color: "#ffffff",
                    borderColor: meta.color,
                  }}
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
                  aria-label={`${task.title}, du ${formatShort(task.start)} au ${formatShort(task.end)}`}
                >
                  <span
                    className="ws-gantt-bar-progress"
                    style={{ width: `${task.progress}%`, background: "rgba(255,255,255,0.3)" }}
                  />
                  <span className="ws-gantt-bar-label">
                    {width > 90 ? task.title : ""}
                  </span>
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

      <p className="ws-hint">
        <WIcon name="link" size={15} />
        Les flèches indiquent les antériorités. Modifiez-les dans la fiche d&apos;une tâche,
        onglet « Détails ».
      </p>
    </div>
  );
}
