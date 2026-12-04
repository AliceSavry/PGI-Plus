"use client";

import { useMemo, useRef, useState } from "react";
import { useWorkspace } from "../workspace-context";
import { WIcon } from "../ws-icons";
import {
  STATUS_META,
  formatEuro,
  memberById,
  type TaskStatus,
} from "@/lib/workspace-data";

type ChartType = "bar" | "donut" | "line";
type Dimension = "status" | "assignee" | "tag";
type Measure = "count" | "budget" | "progress";

const PALETTE = ["#2F6FED", "#1B9A68", "#F5821F", "#9d2472", "#7237ae", "#0a7b77", "#dd5b00", "#78736f"];

const WEEKS = [
  { label: "2 nov.", planned: 0, actual: 4 },
  { label: "9 nov.", planned: 10, actual: 16 },
  { label: "16 nov.", planned: 24, actual: 33 },
  { label: "23 nov.", planned: 40, actual: 48 },
  { label: "30 nov.", planned: 56, actual: 58 },
  { label: "7 déc.", planned: 72, actual: 66 },
  { label: "14 déc.", planned: 88, actual: null },
  { label: "21 déc.", planned: 100, actual: null },
];

export function ChartsView() {
  const { data, notify } = useWorkspace();
  const [type, setType] = useState<ChartType>("bar");
  const [dimension, setDimension] = useState<Dimension>("status");
  const [measure, setMeasure] = useState<Measure>("count");
  const [showValues, setShowValues] = useState(true);
  const chartRef = useRef<SVGSVGElement>(null);

  const grouped = useMemo(() => {
    const map = new Map<string, { label: string; count: number; budget: number; progress: number; color: string }>();
    const ensure = (key: string, label: string, color: string) => {
      if (!map.has(key)) map.set(key, { label, count: 0, budget: 0, progress: 0, color });
      return map.get(key)!;
    };
    data.tasks.forEach((task) => {
      let key: string;
      let label: string;
      let color: string;
      if (dimension === "status") {
        key = task.status;
        label = STATUS_META[task.status].label;
        color = STATUS_META[task.status].color;
      } else if (dimension === "assignee") {
        key = task.assignee;
        label = memberById(task.assignee, data.members).name.split(" ")[0];
        color = "#2F6FED";
      } else {
        key = task.tag;
        label = task.tag;
        color = "#7237ae";
      }
      const group = ensure(key, label, color);
      group.count += 1;
      group.budget += task.budget;
      group.progress += task.progress;
    });
    const items = [...map.entries()].map(([key, group]) => ({
      key,
      label: group.label,
      color: group.color,
      value:
        measure === "count"
          ? group.count
          : measure === "budget"
            ? group.budget
            : Math.round(group.progress / Math.max(group.count, 1)),
      count: group.count,
    }));
    return items.sort((a, b) => {
      if (b.value !== a.value) return b.value - a.value;
      if (dimension === "status") {
        return (
          (STATUS_META[a.key as TaskStatus]?.order ?? 0) -
          (STATUS_META[b.key as TaskStatus]?.order ?? 0)
        );
      }
      return a.label.localeCompare(b.label, "fr");
    });
  }, [data.tasks, data.members, dimension, measure]);

  const total = grouped.reduce((sum, item) => sum + item.value, 0);
  const max = Math.max(...grouped.map((item) => item.value), 1);
  const measureLabel = measure === "count" ? "Tâches" : measure === "budget" ? "Budget" : "Avancement moyen";
  const dimensionLabel = dimension === "status" ? "Statut" : dimension === "assignee" ? "Assigné" : "Étiquette";
  const paletteFor = (index: number, color: string) =>
    dimension === "status" ? color : PALETTE[index % PALETTE.length];

  const formatValue = (value: number) =>
    measure === "budget" ? formatEuro(value) : measure === "progress" ? `${value} %` : `${value}`;

  const exportSvg = () => {
    if (!chartRef.current) return;
    const source = new XMLSerializer().serializeToString(chartRef.current);
    const blob = new Blob([source], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `graphique-${dimension}.svg`;
    anchor.click();
    URL.revokeObjectURL(url);
    notify("Graphique exporté en SVG.");
  };

  return (
    <div className="ws-view ws-charts-view">
      <div className="ws-view-head">
        <div>
          <h2>Graphiques</h2>
          <p>Transformez vos données en indicateurs clairs, sans quitter le projet.</p>
        </div>
        <div className="ws-view-actions">
          <button type="button" className="ws-btn ws-btn--ghost" onClick={exportSvg}>
            <WIcon name="download" size={16} />
            Exporter
          </button>
          <button type="button" className="ws-btn ws-btn--primary" onClick={() => notify("Graphique enregistré sur le tableau de bord (démo).")}>
            <WIcon name="plus" size={16} />
            Ajouter au tableau de bord
          </button>
        </div>
      </div>

      <div className="ws-chart-layout">
        <aside className="ws-chart-builder">
          <div className="ws-builder-block">
            <label className="ws-builder-label">Type de graphique</label>
            <div className="ws-chart-types" role="group" aria-label="Type de graphique">
              {[
                { id: "bar", label: "Barres", icon: "chart" },
                { id: "donut", label: "Donut", icon: "target" },
                { id: "line", label: "Courbe", icon: "timeline" },
              ].map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className={type === item.id ? "is-active" : ""}
                  onClick={() => setType(item.id as ChartType)}
                >
                  <WIcon name={item.icon} size={18} />
                  {item.label}
                </button>
              ))}
            </div>
          </div>

          <div className="ws-builder-block">
            <label className="ws-builder-label" htmlFor="chart-dimension">
              Axe des catégories
            </label>
            <select
              id="chart-dimension"
              className="ws-builder-select"
              value={dimension}
              onChange={(event) => setDimension(event.target.value as Dimension)}
              disabled={type === "line"}
            >
              <option value="status">Statut</option>
              <option value="assignee">Personne assignée</option>
              <option value="tag">Étiquette</option>
            </select>
          </div>

          <div className="ws-builder-block">
            <label className="ws-builder-label" htmlFor="chart-measure">
              Valeur mesurée
            </label>
            <select
              id="chart-measure"
              className="ws-builder-select"
              value={measure}
              onChange={(event) => setMeasure(event.target.value as Measure)}
              disabled={type === "line"}
            >
              <option value="count">Nombre de tâches</option>
              <option value="budget">Budget (€)</option>
              <option value="progress">Avancement moyen (%)</option>
            </select>
          </div>

          <div className="ws-builder-block">
            <label className="ws-checkbox">
              <input type="checkbox" checked={showValues} onChange={(event) => setShowValues(event.target.checked)} />
              <span>Afficher les valeurs</span>
            </label>
          </div>

          <div className="ws-builder-note">
            <WIcon name="info" size={15} />
            <p>
              {type === "line"
                ? "La courbe suit l’avancement dans le temps, à partir des dates des tâches."
                : `Les données viennent de la base de données. ${grouped.length} catégories, ${data.tasks.length} tâches.`}
            </p>
          </div>
        </aside>

        <div className="ws-chart-results">
          <article className="ws-card">
            <div className="ws-card-head">
              <div>
                <h3>
                  {measureLabel} par {dimensionLabel.toLowerCase()}
                </h3>
                <p className="ws-card-sub">
                  {type === "line" ? "Planifié et réalisé" : `${data.tasks.length} tâches · ${formatValue(total)} au total`}
                </p>
              </div>
              <span className="ws-badge">{type === "bar" ? "Barres" : type === "donut" ? "Donut" : "Courbe"}</span>
            </div>

            {type === "donut" ? (
              <div className="ws-chart-donut-wrap">
                <svg ref={chartRef} viewBox="0 0 240 240" className="ws-chart-donut" role="img" aria-label="Graphique donut">
                  <circle cx="120" cy="120" r="82" fill="none" stroke="#EDF2F7" strokeWidth="26" />
                  {(() => {
                    const circumference = 2 * Math.PI * 82;
                    let offset = 0;
                    return grouped.map((item, index) => {
                      const fraction = total ? item.value / total : 0;
                      const dash = fraction * circumference;
                      const element = (
                        <circle
                          key={item.key}
                          cx="120"
                          cy="120"
                          r="82"
                          fill="none"
                          stroke={paletteFor(index, item.color)}
                          strokeWidth="26"
                          strokeDasharray={`${Math.max(dash - 3, 0)} ${circumference}`}
                          strokeDashoffset={-offset}
                          transform="rotate(-90 120 120)"
                        />
                      );
                      offset += dash;
                      return element;
                    });
                  })()}
                  <text x="120" y="115" textAnchor="middle" fontSize="30" fontWeight="500" fill="#14263D">
                    {measure === "count" ? total : formatValue(total)}
                  </text>
                  <text x="120" y="135" textAnchor="middle" fontSize="11" fill="#78736f">
                    {measureLabel.toLowerCase()}
                  </text>
                </svg>
                <ul className="ws-chart-legend">
                  {grouped.map((item, index) => (
                    <li key={item.key}>
                      <span className="ws-dot" style={{ background: paletteFor(index, item.color) }} />
                      <span>{item.label}</span>
                      <strong>{formatValue(item.value)}</strong>
                      <small>{total ? Math.round((item.value / total) * 100) : 0} %</small>
                    </li>
                  ))}
                </ul>
              </div>
            ) : type === "bar" ? (
              <svg ref={chartRef} viewBox="0 0 660 330" className="ws-chart-svg" role="img" aria-label="Graphique en barres">
                {[0, 0.25, 0.5, 0.75, 1].map((ratio) => {
                  const y = 24 + (1 - ratio) * 250;
                  return (
                    <g key={ratio}>
                      <line x1="48" x2="648" y1={y} y2={y} stroke="#E8EDF3" strokeWidth="1" />
                      <text x="38" y={y + 4} textAnchor="end" fontSize="10" fill="#93A1B1">
                        {Math.round(max * ratio)}
                      </text>
                    </g>
                  );
                })}
                {grouped.map((item, index) => {
                  const slot = 600 / grouped.length;
                  const barWidth = Math.min(54, slot * 0.52);
                  const x = 48 + slot * index + (slot - barWidth) / 2;
                  const height = (item.value / max) * 250;
                  return (
                    <g key={item.key}>
                      <rect
                        x={x}
                        y={274 - height}
                        width={barWidth}
                        height={Math.max(height, 2)}
                        rx="4"
                        fill={paletteFor(index, item.color)}
                      />
                      {showValues && (
                        <text x={x + barWidth / 2} y={268 - height} textAnchor="middle" fontSize="10" fontWeight="500" fill="#5f5e59">
                          {measure === "budget" ? `${Math.round(item.value / 1000)} k€` : formatValue(item.value)}
                        </text>
                      )}
                      <text x={x + barWidth / 2} y={292} textAnchor="middle" fontSize="10.5" fill="#5f5e59">
                        {item.label.length > 14 ? `${item.label.slice(0, 13)}…` : item.label}
                      </text>
                    </g>
                  );
                })}
              </svg>
            ) : (
              <svg ref={chartRef} viewBox="0 0 660 330" className="ws-chart-svg" role="img" aria-label="Courbe d'avancement">
                {[0, 25, 50, 75, 100].map((value) => {
                  const y = 24 + (1 - value / 100) * 250;
                  return (
                    <g key={value}>
                      <line x1="48" x2="648" y1={y} y2={y} stroke="#E8EDF3" />
                      <text x="38" y={y + 4} textAnchor="end" fontSize="10" fill="#93A1B1">
                        {value} %
                      </text>
                    </g>
                  );
                })}
                {(() => {
                  const x = (index: number) => 60 + (index / (WEEKS.length - 1)) * 570;
                  const y = (value: number) => 24 + (1 - value / 100) * 250;
                  const planned = WEEKS.map((week, index) => `${index === 0 ? "M" : "L"}${x(index)},${y(week.planned)}`).join(" ");
                  const actualWeeks = WEEKS.filter((week) => week.actual !== null);
                  const actual = actualWeeks.map((week, index) => `${index === 0 ? "M" : "L"}${x(index)},${y(week.actual ?? 0)}`).join(" ");
                  return (
                    <>
                      {WEEKS.map((week, index) => (
                        <text key={week.label} x={x(index)} y={300} textAnchor="middle" fontSize="10" fill="#93A1B1">
                          {week.label}
                        </text>
                      ))}
                      <path d={planned} fill="none" stroke="#94A3B8" strokeWidth="2" strokeDasharray="4 4" />
                      <path d={actual} fill="none" stroke="#2F6FED" strokeWidth="2.6" strokeLinecap="round" />
                      {actualWeeks.map((week, index) => (
                        <circle key={week.label} cx={x(index)} cy={y(week.actual ?? 0)} r="3.4" fill="#fff" stroke="#2F6FED" strokeWidth="2" />
                      ))}
                    </>
                  );
                })()}
              </svg>
            )}
          </article>

          {type !== "line" && (
            <article className="ws-card">
              <div className="ws-card-head">
                <div>
                  <h3>Données</h3>
                  <p className="ws-card-sub">Le détail derrière le graphique</p>
                </div>
              </div>
              <div className="ws-chart-table-wrap">
                <table className="ws-mini-table">
                  <thead>
                    <tr>
                      <th>{dimensionLabel}</th>
                      <th>Tâches</th>
                      <th>Budget</th>
                      <th>Avancement</th>
                    </tr>
                  </thead>
                  <tbody>
                    {grouped.map((item) => (
                      <tr key={item.key}>
                        <td>
                          <span className="ws-dot" style={{ background: item.color }} />
                          {item.label}
                        </td>
                        <td>{item.count}</td>
                        <td>
                          {formatEuro(
                            data.tasks
                              .filter((task) =>
                                dimension === "status"
                                  ? task.status === item.key
                                  : dimension === "assignee"
                                    ? task.assignee === item.key
                                    : task.tag === item.key,
                              )
                              .reduce((sum, task) => sum + task.budget, 0),
                          )}
                        </td>
                        <td>
                          <span className="ws-progress ws-progress--cell">
                            <span
                              style={{
                                width: `${
                                  data.tasks
                                    .filter((task) =>
                                      dimension === "status"
                                        ? task.status === item.key
                                        : dimension === "assignee"
                                          ? task.assignee === item.key
                                          : task.tag === item.key,
                                    )
                                    .reduce((sum, task, _i, arr) => sum + task.progress / Math.max(arr.length, 1), 0)
                                }%`,
                                background: "#2F6FED",
                              }}
                            />
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </article>
          )}

          <div className="ws-chart-kpis">
            <div className="ws-chart-kpi">
              <span>Avancement moyen</span>
              <strong>{Math.round(data.tasks.reduce((sum, task) => sum + task.progress, 0) / data.tasks.length)} %</strong>
            </div>
            <div className="ws-chart-kpi">
              <span>Budget total</span>
              <strong>{formatEuro(data.tasks.reduce((sum, task) => sum + task.budget, 0))}</strong>
            </div>
            <div className="ws-chart-kpi">
              <span>Tâches à risque</span>
              <strong>{data.tasks.filter((task) => task.status !== "done" && task.progress < 40).length}</strong>
            </div>
            <div className="ws-chart-kpi">
              <span>Personnes impliquées</span>
              <strong>{data.members.length}</strong>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
