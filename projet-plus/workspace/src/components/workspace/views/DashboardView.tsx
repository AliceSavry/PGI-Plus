"use client";

import { useWorkspace } from "../workspace-context";
import { WIcon } from "../ws-icons";
import {
  MEMBERS,
  PRIORITY_META,
  STATUS_META,
  formatEuro,
  formatShort,
  memberById,
  type TaskStatus,
} from "@/lib/workspace-data";

const WEEK_LABELS = [
  "2 nov.",
  "9 nov.",
  "16 nov.",
  "23 nov.",
  "30 nov.",
  "7 déc.",
  "14 déc.",
  "21 déc.",
];
const PLANNED = [0, 10, 24, 40, 56, 72, 88, 100];
const ACTUAL_BASE = [4, 16, 33, 48, 58];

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
  const { data, openTask, newTask, setView, openPage } = useWorkspace();
  const tasks = data.tasks;
  const done = tasks.filter((task) => task.status === "done").length;
  const avgProgress = tasks.length
    ? Math.round(tasks.reduce((sum, task) => sum + task.progress, 0) / tasks.length)
    : 0;
  const totalBudget = tasks.reduce((sum, task) => sum + task.budget, 0);
  const spent = Math.round(
    tasks.reduce((sum, task) => sum + (task.budget * task.progress) / 100, 0),
  );
  const risky = tasks.filter((task) => task.status !== "done" && task.progress < 40).length;
  const counts = (Object.keys(STATUS_META) as TaskStatus[]).map((status) => ({
    status,
    count: tasks.filter((task) => task.status === status).length,
  }));
  const upcoming = tasks
    .filter((task) => task.status !== "done")
    .sort((a, b) => a.end.localeCompare(b.end))
    .slice(0, 5);
  const workload = MEMBERS.map((member) => ({
    member,
    count: tasks.filter((task) => task.assignee === member.id && task.status !== "done").length,
    progress: tasks
      .filter((task) => task.assignee === member.id)
      .reduce((sum, task, _index, arr) => sum + task.progress / Math.max(arr.length, 1), 0),
  })).sort((a, b) => b.count - a.count);
  const maxLoad = Math.max(...workload.map((item) => item.count), 1);

  // The "today" point of the curve must be the same figure as the
  // "Avancement global" card; previously it was a hard-coded 58 %.
  const scale = avgProgress / (ACTUAL_BASE[ACTUAL_BASE.length - 1] || 1);
  const actualValues = ACTUAL_BASE.map((value) => value * scale);
  const weeks = WEEK_LABELS.map((label, index) => ({
    label,
    planned: PLANNED[index],
    actual: index < actualValues.length ? actualValues[index] : null,
  }));
  const weeklyGain = Math.round(
    actualValues[actualValues.length - 1] - actualValues[actualValues.length - 2],
  );

  const width = 620;
  const height = 230;
  const padX = 42;
  const padY = 26;
  const plotW = width - padX - 18;
  const plotH = height - padY - 36;
  const x = (index: number) => padX + (index / (weeks.length - 1)) * plotW;
  const y = (value: number) => padY + plotH - (value / 100) * plotH;
  const plannedPath = weeks.map((week, index) => `${index === 0 ? "M" : "L"}${x(index)},${y(week.planned)}`).join(" ");
  const actualWeeks = weeks.filter((week) => week.actual !== null);
  const actualPath = actualWeeks
    .map((week, index) => `${index === 0 ? "M" : "L"}${x(index)},${y(week.actual ?? 0)}`)
    .join(" ");
  const lastActual = actualWeeks.length - 1;

  return (
    <div className="ws-view ws-dash">
      <div className="ws-section-head">
        <div>
          <h2>Tableau de bord</h2>
          <p>Le pouls du projet, en un coup d&apos;œil.</p>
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
          <div className="ws-stat-value">{risky}</div>
          <div className="ws-stat-foot-row">
            <p className="ws-stat-foot">Tâches sous 40 % d&apos;avancement</p>
            <Sparkline values={[5, 4, 5, 3, 4, 3, 2, 3]} color="#e8564a" />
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
              d={`${actualPath} L${x(lastActual)},${y(0)} L${x(0)},${y(0)} Z`}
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
            {actualWeeks.map((week, index) => (
              <circle key={week.label} cx={x(index)} cy={y(week.actual ?? 0)} r="3.4" fill="#fff" stroke="#2F6FED" strokeWidth="2" />
            ))}
            <g>
              <line
                x1={x(lastActual)}
                x2={x(lastActual)}
                y1={padY}
                y2={padY + plotH}
                stroke="#F5821F"
                strokeWidth="1"
                strokeDasharray="3 4"
              />
              <rect x={x(lastActual) + 6} y={padY} width="58" height="18" rx="4" fill="#fff7e8" />
              <text x={x(lastActual) + 12} y={padY + 12} fontSize="9.5" fill="#ab4a00">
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
                const member = memberById(task.assignee);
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
              <p className="ws-card-sub">Tâches ouvertes par personne</p>
            </div>
          </div>
          <ul className="ws-workload">
            {workload.slice(0, 5).map((item) => (
              <li key={item.member.id}>
                <span className="ws-avatar ws-avatar--sm" style={{ background: item.member.color }}>
                  {item.member.initials}
                </span>
                <span className="ws-workload-name">{item.member.name.split(" ")[0]}</span>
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
            {tasks.length === 0 ? (
              <li className="ws-upcoming-empty">
                <WIcon name="sparkles" size={17} />
                <span>Aucune activité pour le moment. Vos modifications apparaîtront ici.</span>
              </li>
            ) : (
              <>
                <li>
                  <span className="ws-avatar ws-avatar--sm" style={{ background: "#cfe3d4" }}>YM</span>
                  <span>
                    <strong>Yanis</strong> a avancé « Design system et composants » à 72 %.
                    <small>Il y a 12 minutes</small>
                  </span>
                </li>
                <li>
                  <span className="ws-avatar ws-avatar--sm" style={{ background: "#d5e2f2" }}>NP</span>
                  <span>
                    <strong>Noah</strong> a ajouté la formule « Coût restant ».
                    <small>Il y a 1 heure</small>
                  </span>
                </li>
                <li>
                  <span className="ws-avatar ws-avatar--sm" style={{ background: "#e7d3c2" }}>CD</span>
                  <span>
                    <strong>Camille</strong> a déplacé « Migration des données clients » en cours.
                    <small>Il y a 2 heures</small>
                  </span>
                </li>
                <li>
                  <span className="ws-avatar ws-avatar--sm" style={{ background: "#f2d7e2" }}>SB</span>
                  <span>
                    <strong>Sofia</strong> a publié la page « Compte-rendu — réunion du 24 nov. ».
                    <small>Hier</small>
                  </span>
                </li>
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
                onClick={() => openPage(data.selectedPageId || data.pages[0]?.id)}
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
                <h3>Prochain rendez-vous</h3>
                <p className="ws-card-sub">Point d&apos;équipe · jeudi 27 novembre</p>
              </div>
              <span className="ws-badge ws-badge--orange">Aujourd&apos;hui</span>
            </div>
            <p className="ws-meeting-copy">
              Revue du pilote et des dépendances de la timeline. Objectif : valider la semaine
              du 1<sup>er</sup> décembre.
            </p>
            <div className="ws-meeting-actions">
              <button type="button" className="ws-btn ws-btn--ghost" onClick={() => openPage("p4")}>
                <WIcon name="doc" size={15} />
                Compte-rendu
              </button>
              <button type="button" className="ws-btn ws-btn--ghost" onClick={() => setView("gantt")}>
                <WIcon name="timeline" size={15} />
                Voir la timeline
              </button>
            </div>
            <div className="ws-meeting-foot">
              <WIcon name="users" size={15} />
              Camille, Yanis, Léa, Maxime, Sofia, Noah
            </div>
          </article>
        )}
      </div>
    </div>
  );
}
