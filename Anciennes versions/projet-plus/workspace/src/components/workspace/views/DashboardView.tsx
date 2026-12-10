"use client";

import { useEffect, useState } from "react";
import { useWorkspace } from "../workspace-context";
import { WIcon } from "../ws-icons";
import {
  PRIORITY_META,
  PROJECT_START,
  STATUS_META,
  addDays,
  daysBetween,
  formatEuro,
  formatShort,
  memberById,
  parseISO,
  timeAgo,
  type Task,
  type TaskStatus,
} from "@/lib/workspace-data";

const TODAY = "2026-11-27";
const WEEK_COUNT = 8;

function clamp(value: number, min = 0, max = 1): number {
  return Math.min(max, Math.max(min, value));
}

function Sparkline({ values, color }: { values: number[]; color: string }) {
  const max = Math.max(...values, 1);
  const points = values
    .map((value, index) => `${(index / (values.length - 1)) * 96 + 2},${28 - (value / max) * 24}`)
    .join(" ");
  return (
    <svg width="100" height="32" viewBox="0 0 100 32" fill="none" aria-hidden="true">
      <polyline points={points} stroke={color} strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function DashboardView() {
  const { data, openTask, newTask, setView, lastSaved, openTeam } =
    useWorkspace();
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);
  const tasks = data.tasks;
  const done = tasks.filter((task) => task.status === "done").length;
  const avgProgress = tasks.length
    ? Math.round(tasks.reduce((sum, task) => sum + task.progress, 0) / tasks.length)
    : 0;
  const totalBudget = tasks.reduce((sum, task) => sum + task.budget, 0);
  const spent = Math.round(
    tasks.reduce((sum, task) => sum + (task.budget * task.progress) / 100, 0),
  );
  const blockedTasks = tasks.filter(
    (task) =>
      task.status !== "done" &&
      task.deps.some((depId) => {
        const pred = tasks.find((item) => item.id === depId);
        return pred && pred.status !== "done";
      }),
  );
  const overdue = tasks.filter((task) => task.status !== "done" && task.end < TODAY);
  const risky = tasks.filter(
    (task) =>
      task.status !== "done" &&
      (task.progress < 40 || task.end < TODAY || blockedTasks.some((item) => item.id === task.id)),
  );
  const counts = (Object.keys(STATUS_META) as TaskStatus[]).map((status) => ({
    status,
    count: tasks.filter((task) => task.status === status).length,
  }));
  const upcoming = tasks
    .filter((task) => task.status !== "done")
    .sort((a, b) => a.end.localeCompare(b.end))
    .slice(0, 5);
  const workload = data.members.map((member) => ({
    member,
    count: tasks.filter((task) => task.assignee === member.id && task.status !== "done").length,
    progress: tasks
      .filter((task) => task.assignee === member.id)
      .reduce((sum, task, _index, arr) => sum + task.progress / Math.max(arr.length, 1), 0),
  })).sort((a, b) => b.count - a.count);
  const maxLoad = Math.max(...workload.map((item) => item.count), 1);

  /* The curve is recomputed from the tasks on every change: no cached figure. */
  const weekStarts = Array.from({ length: WEEK_COUNT }, (_, index) =>
    addDays(PROJECT_START, index * 7),
  );
  const plannedAt = (date: string): number => {
    if (!tasks.length) return 0;
    const total = tasks.reduce((sum, task) => {
      const span = Math.max(1, daysBetween(task.start, task.end));
      return sum + clamp(daysBetween(task.start, date) / span);
    }, 0);
    return (total / tasks.length) * 100;
  };
  const actualAt = (date: string): number => {
    if (!tasks.length) return 0;
    const total = tasks.reduce((sum, task) => {
      const span = Math.max(1, daysBetween(task.start, TODAY));
      return sum + (task.progress / 100) * clamp(daysBetween(task.start, date) / span);
    }, 0);
    return (total / tasks.length) * 100;
  };
  const weeks = weekStarts.map((date, index) => ({
    label: formatShort(date),
    planned: plannedAt(date),
    index,
  }));
  const actualPoints = weeks
    .filter((week) => week.label && daysBetween(PROJECT_START, weekStarts[week.index]) <= daysBetween(PROJECT_START, TODAY))
    .map((week) => ({ index: week.index, value: actualAt(weekStarts[week.index]) }));
  const todayIndex = daysBetween(PROJECT_START, TODAY) / 7;
  const actualNow = actualAt(TODAY);
  if (
    actualPoints.length === 0 ||
    actualPoints[actualPoints.length - 1].index < todayIndex
  ) {
    actualPoints.push({ index: todayIndex, value: actualNow });
  }
  const weeklyGain = Math.round(actualNow - actualAt(addDays(TODAY, -7)));

  const width = 620;
  const height = 230;
  const padX = 42;
  const padY = 26;
  const plotW = width - padX - 18;
  const plotH = height - padY - 36;
  const x = (index: number) => padX + (index / (weeks.length - 1)) * plotW;
  const y = (value: number) => padY + plotH - (value / 100) * plotH;
  const plannedPath = weeks
    .map((week, index) => `${index === 0 ? "M" : "L"}${x(index)},${y(week.planned)}`)
    .join(" ");
  const actualPath = actualPoints
    .map((point, index) => `${index === 0 ? "M" : "L"}${x(point.index)},${y(point.value)}`)
    .join(" ");
  const lastActual = actualPoints.length - 1;

  const recent = [...tasks]
    .sort((a, b) => (b.updatedAt ?? 0) - (a.updatedAt ?? 0))
    .slice(0, 4);
  const nextStep = upcoming[0];

  return (
    <div className="ws-view ws-dash">
      <div className="ws-section-head">
        <div>
          <h2>Tableau de bord</h2>
          <p>Le pouls du projet, en un coup d&apos;œil.</p>
          <span className="ws-live-pill" suppressHydrationWarning>
            <i />
            Mis à jour {mounted ? timeAgo(lastSaved ?? undefined) : "localement"} · {avgProgress} %
            réalisé
          </span>
        </div>
        <div className="ws-head-actions">
          <button type="button" className="ws-btn ws-btn--ghost" onClick={() => setView("gantt")}>
            <WIcon name="timeline" size={16} />
            Voir la timeline
          </button>
          <button type="button" className="ws-btn ws-btn--primary" onClick={() => newTask("todo")}>
            <WIcon name="plus" size={16} />
            Nouvelle tâche
          </button>
        </div>
      </div>

      <div className="ws-stats">
        <article className="ws-stat">
          <div className="ws-stat-top">
            <span className="ws-stat-label">Avancement global</span>
            <span className="ws-stat-icon" style={{ background: "#e6f3fe", color: "#005bab" }}>
              <WIcon name="target" size={18} />
            </span>
          </div>
          <div className="ws-stat-value">{avgProgress}%</div>
          <div className="ws-progress">
            <span style={{ width: `${avgProgress}%`, background: "#2F6FED" }} />
          </div>
          <p className="ws-stat-foot">
            {tasks.length
              ? `+${Math.max(0, weeklyGain)} points cette semaine`
              : "Aucune tâche pour l'instant"}
          </p>
        </article>
        <article className="ws-stat">
          <div className="ws-stat-top">
            <span className="ws-stat-label">Tâches terminées</span>
            <span className="ws-stat-icon" style={{ background: "#d9f2df", color: "#0f6220" }}>
              <WIcon name="check" size={18} />
            </span>
          </div>
          <div className="ws-stat-value">
            {done}
            <span className="ws-stat-total"> / {tasks.length}</span>
          </div>
          <div className="ws-progress">
            <span
              style={{
                width: `${tasks.length ? (done / tasks.length) * 100 : 0}%`,
                background: "#1B9A68",
              }}
            />
          </div>
          <p className="ws-stat-foot">{tasks.length - done} tâches encore ouvertes</p>
        </article>
        <article className="ws-stat">
          <div className="ws-stat-top">
            <span className="ws-stat-label">Budget consommé</span>
            <span className="ws-stat-icon" style={{ background: "#fff3da", color: "#ab4a00" }}>
              <WIcon name="euro" size={18} />
            </span>
          </div>
          <div className="ws-stat-value">{formatEuro(spent)}</div>
          <div className="ws-progress">
            <span
              style={{
                width: `${totalBudget ? (spent / totalBudget) * 100 : 0}%`,
                background: "#F5821F",
              }}
            />
          </div>
          <p className="ws-stat-foot">sur {formatEuro(totalBudget)} planifiés</p>
        </article>
        <article className="ws-stat">
          <div className="ws-stat-top">
            <span className="ws-stat-label">Points d&apos;attention</span>
            <span className="ws-stat-icon" style={{ background: "#fdd3cd", color: "#b01601" }}>
              <WIcon name="warning" size={18} />
            </span>
          </div>
          <div className="ws-stat-value">{risky.length}</div>
          <div className="ws-stat-foot-row">
            <p className="ws-stat-foot">
              {blockedTasks.length} bloquée{blockedTasks.length > 1 ? "s" : ""} ·{" "}
              {overdue.length} en retard
            </p>
            <Sparkline
              values={[risky.length + 1, risky.length + 2, risky.length, risky.length + 1, risky.length, risky.length]}
              color="#e8564a"
            />
          </div>
        </article>
      </div>

      <div className="ws-dash-grid">
        <article className="ws-card">
          <div className="ws-card-head">
            <div>
              <h3>Avancement du projet</h3>
              <p className="ws-card-sub">Réalisé comparé au plan de charge</p>
            </div>
            <div className="ws-legend">
              <span>
                <i style={{ background: "#2F6FED" }} /> Réalisé
              </span>
              <span>
                <i style={{ background: "#93A1B1" }} /> Planifié
              </span>
            </div>
          </div>
          <svg viewBox={`0 0 ${width} ${height}`} className="ws-line-chart" role="img" aria-label="Courbe d'avancement du projet">
            {[0, 25, 50, 75, 100].map((value) => (
              <g key={value}>
                <line x1={padX} x2={width - 18} y1={y(value)} y2={y(value)} stroke="#E8EDF3" strokeWidth="1" />
                <text x={padX - 10} y={y(value) + 4} textAnchor="end" fontSize="10" fill="#93A1B1">
                  {value} %
                </text>
              </g>
            ))}
            {weeks.map((week, index) => (
              <text key={week.label} x={x(index)} y={height - 10} textAnchor="middle" fontSize="10" fill="#93A1B1">
                {week.label}
              </text>
            ))}
            <path d={plannedPath} fill="none" stroke="#94A3B8" strokeWidth="2" strokeDasharray="4 4" />
            <path
              d={`${actualPath} L${x(actualPoints[lastActual]?.index ?? 0)},${y(0)} L${x(0)},${y(0)} Z`}
              fill="url(#areaBlue)"
              opacity="0.65"
            />
            <defs>
              <linearGradient id="areaBlue" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#2F6FED" stopOpacity="0.22" />
                <stop offset="100%" stopColor="#2F6FED" stopOpacity="0" />
              </linearGradient>
            </defs>
            <path d={actualPath} fill="none" stroke="#2F6FED" strokeWidth="2.6" strokeLinecap="round" />
            {actualPoints.map((point) => (
              <circle
                key={`${point.index}-${point.value}`}
                cx={x(point.index)}
                cy={y(point.value)}
                r="3.4"
                fill="#fff"
                stroke="#2F6FED"
                strokeWidth="2"
                aria-label={`${Math.round(point.value)} pour cent`}
              />
            ))}
            <g>
              <line
                x1={x(todayIndex)}
                x2={x(todayIndex)}
                y1={padY}
                y2={padY + plotH}
                stroke="#F5821F"
                strokeWidth="1"
                strokeDasharray="3 4"
              />
              <rect x={x(todayIndex) + 6} y={padY} width="58" height="18" rx="4" fill="#fff7e8" />
              <text x={x(todayIndex) + 12} y={padY + 12} fontSize="9.5" fill="#ab4a00">
                Aujourd&apos;hui
              </text>
            </g>
          </svg>
        </article>

        <article className="ws-card">
          <div className="ws-card-head">
            <div>
              <h3>Répartition par statut</h3>
              <p className="ws-card-sub">Toutes les tâches du projet</p>
            </div>
          </div>
          <div className="ws-donut-wrap">
            <svg viewBox="0 0 170 170" className="ws-donut" role="img" aria-label="Répartition des tâches par statut">
              <circle cx="85" cy="85" r="60" fill="none" stroke="#EDF2F7" strokeWidth="18" />
              {(() => {
                const circumference = 2 * Math.PI * 60;
                let offset = 0;
                return counts.map((item) => {
                  const fraction = item.count / Math.max(tasks.length, 1);
                  const dash = fraction * circumference;
                  const element = (
                    <circle
                      key={item.status}
                      cx="85"
                      cy="85"
                      r="60"
                      fill="none"
                      stroke={STATUS_META[item.status].color}
                      strokeWidth="18"
                      strokeDasharray={`${Math.max(dash - 2, 0)} ${circumference}`}
                      strokeDashoffset={-offset}
                      transform="rotate(-90 85 85)"
                      strokeLinecap="butt"
                    />
                  );
                  offset += dash;
                  return element;
                });
              })()}
              <text x="85" y="80" textAnchor="middle" fontSize="28" fontWeight="500" fill="#14263D">
                {tasks.length}
              </text>
              <text x="85" y="98" textAnchor="middle" fontSize="10.5" fill="#78736f">
                tâches
              </text>
            </svg>
            <ul className="ws-donut-legend">
              {counts.map((item) => (
                <li key={item.status}>
                  <span className="ws-dot" style={{ background: STATUS_META[item.status].color }} />
                  <span>{STATUS_META[item.status].label}</span>
                  <strong>{item.count}</strong>
                </li>
              ))}
            </ul>
          </div>
        </article>
      </div>

      <div className="ws-dash-grid ws-dash-grid--half">
        <article className="ws-card">
          <div className="ws-card-head">
            <div>
              <h3>Prochaines échéances</h3>
              <p className="ws-card-sub">Les cinq prochaines étapes</p>
            </div>
            <button type="button" className="ws-link-btn" onClick={() => setView("table")}>
              Tout voir
              <WIcon name="arrowRight" size={14} />
            </button>
          </div>
          <ul className="ws-upcoming">
            {upcoming.length === 0 ? (
              <li className="ws-upcoming-empty">
                <WIcon name="calendar" size={17} />
                <span>Aucune échéance pour le moment. Créez une première tâche.</span>
              </li>
            ) : (
              upcoming.map((task) => {
                const member = memberById(task.assignee, data.members);
                return (
                  <li key={task.id}>
                    <button type="button" onClick={() => openTask(task.id)}>
                      <span className="ws-upcoming-date">{formatShort(task.end)}</span>
                      <span className="ws-upcoming-copy">
                        <strong>{task.title}</strong>
                        <span>
                          <span className="ws-dot" style={{ background: STATUS_META[task.status].color }} />
                          {STATUS_META[task.status].label} · {task.tag}
                        </span>
                      </span>
                      <span className="ws-avatar ws-avatar--sm" style={{ background: member.color }}>
                        {member.initials}
                      </span>
                    </button>
                  </li>
                );
              })
            )}
          </ul>
        </article>

        <article className="ws-card">
          <div className="ws-card-head">
            <div>
              <h3>Charge de l&apos;équipe</h3>
              <p className="ws-card-sub">
                Tâches ouvertes par personne ·{" "}
                {data.members.find((member) => member.id === data.leadId)?.name ?? "à définir"} pilote
                le projet
              </p>
            </div>
            <button type="button" className="ws-link-btn" onClick={openTeam}>
              <WIcon name="users" size={14} />
              Gérer
            </button>
          </div>
          <ul className="ws-workload">
            {workload.slice(0, 6).map((item) => (
              <li key={item.member.id}>
                <span className="ws-avatar ws-avatar--sm" style={{ background: item.member.color }}>
                  {item.member.initials}
                </span>
                <span className="ws-workload-name">
                  {item.member.name.split(" ")[0]}
                  {item.member.id === data.leadId && <em className="ws-workload-lead">resp.</em>}
                </span>
                <span className="ws-workload-bar">
                  <span style={{ width: `${(item.count / maxLoad) * 100}%` }} />
                </span>
                <span className="ws-workload-count">{item.count}</span>
              </li>
            ))}
          </ul>
          <div className="ws-card-note">
            <WIcon name="info" size={15} />
            Rééquilibrez la charge en réassignant une tâche depuis le Kanban.
          </div>
        </article>
      </div>

      <div className="ws-dash-grid ws-dash-grid--half">
        <article className="ws-card">
          <div className="ws-card-head">
            <div>
              <h3>Activité récente</h3>
              <p className="ws-card-sub">Les dernières modifications</p>
            </div>
          </div>
          <ul className="ws-activity">
            {recent.length === 0 ? (
              <li className="ws-upcoming-empty">
                <WIcon name="sparkles" size={17} />
                <span>Aucune activité pour le moment. Vos modifications apparaîtront ici.</span>
              </li>
            ) : (
              <>
                {recent.map((task) => {
                  const member = memberById(task.assignee, data.members);
                  return (
                    <li key={task.id}>
                      <span className="ws-avatar ws-avatar--sm" style={{ background: member.color }}>
                        {member.initials}
                      </span>
                      <span>
                        <strong>{member.name.split(" ")[0]}</strong> a mis à jour «{" "}
                        {task.title} » à <strong>{task.progress} %</strong>.
                        <small suppressHydrationWarning>
                          {STATUS_META[task.status].label} ·{" "}
                          {mounted ? timeAgo(task.updatedAt) : "récemment"}
                        </small>
                      </span>
                      <button
                        type="button"
                        className="ws-activity-open"
                        aria-label={`Ouvrir ${task.title}`}
                        onClick={() => openTask(task.id)}
                      >
                        <WIcon name="arrowRight" size={14} />
                      </button>
                    </li>
                  );
                })}
              </>
            )}
          </ul>
        </article>

        {tasks.length === 0 ? (
          <article className="ws-card ws-card--accent">
            <div className="ws-card-head">
              <div>
                <h3>Bien démarrer</h3>
                <p className="ws-card-sub">Votre projet est prêt à être rempli</p>
              </div>
              <span className="ws-badge ws-badge--orange">Premiers pas</span>
            </div>
            <p className="ws-meeting-copy">
              Créez une première tâche, planifiez-la dans le Gantt puis rédigez votre page de
              projet. Tout est enregistré automatiquement.
            </p>
            <div className="ws-meeting-actions">
              <button type="button" className="ws-btn ws-btn--primary" onClick={() => newTask("todo")}>
                <WIcon name="plus" size={15} />
                Nouvelle tâche
              </button>
              <button
                type="button"
                className="ws-btn ws-btn--ghost"
                onClick={() => setView("docs")}
              >
                <WIcon name="doc" size={15} />
                Ouvrir la page
              </button>
            </div>
            <div className="ws-meeting-foot">
              <WIcon name="info" size={15} />
              Astuce : appuyez sur N pour créer une tâche, ou Ctrl+S pour enregistrer.
            </div>
          </article>
        ) : (
          <article className="ws-card ws-card--accent">
            <div className="ws-card-head">
              <div>
                <h3>Prochain jalon</h3>
                <p className="ws-card-sub">
                  {nextStep
                    ? `${formatShort(nextStep.end)} · ${nextStep.title}`
                    : "Toutes les étapes sont terminées"}
                </p>
              </div>
              <span className="ws-badge ws-badge--orange">
                {nextStep ? `${nextStep.progress} %` : "Terminé"}
              </span>
            </div>
            <p className="ws-meeting-copy">
              {nextStep
                ? (nextStep.notes ||
                  "Ouvrez la tâche pour ajuster son avancement, ses documents et ses antériorités.")
                : "Bravo, le projet est complet. Créez une nouvelle étape ou partagez le bilan."}
            </p>
            <div className="ws-meeting-actions">
              {nextStep && (
                <button
                  type="button"
                  className="ws-btn ws-btn--ghost"
                  onClick={() => openTask(nextStep.id)}
                >
                  <WIcon name="checklist" size={15} />
                  Ouvrir la tâche
                </button>
              )}
              <button type="button" className="ws-btn ws-btn--ghost" onClick={() => setView("gantt")}>
                <WIcon name="timeline" size={15} />
                Voir la timeline
              </button>
            </div>
            <div className="ws-meeting-foot">
              <WIcon name="users" size={15} />
              {nextStep
                ? `${memberById(nextStep.assignee, data.members).name} · ${STATUS_META[nextStep.status].label} · ${(nextStep.attachments ?? []).length} document${(nextStep.attachments ?? []).length > 1 ? "s" : ""}`
                : "L’équipe peut passer à la rétrospective."}
            </div>
          </article>
        )}
      </div>
    </div>
  );
}
