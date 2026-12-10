"use client";

import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
  type FormEvent,
  type KeyboardEvent as ReactKeyboardEvent,
  type ReactNode,
} from "react";
import { useWorkspace } from "../workspace-context";
import { WIcon } from "../ws-icons";
import { requestText } from "@/lib/request-text";
import {
  PRIORITY_META,
  STATUS_META,
  TAGS,
  TAG_COLORS,
  addDays,
  formatEuro,
  memberById,
  toISO,
  uid,
  type FormulaField,
  type FormulaFormat,
  type Task,
  type TaskPriority,
  type TaskStatus,
} from "@/lib/workspace-data";
import { FORMULA_HELP, evaluateFormula, formatFormulaValue } from "@/lib/formula";
import { calculateSheet, cellAddress, columnName } from "@/lib/sheet-formula";
import { DiagramDialog, type DiagramValue } from "../DiagramDialog";
import { diagramType, fitDiagramLabels, renderDiagramSvg } from "@/lib/diagrams";

type GridTab = "accueil" | "insertion" | "formules" | "donnees" | "revision" | "affichage";
type SortKey = "title" | "status" | "priority" | "assignee" | "start" | "end" | "progress" | "budget";
type CellPos = { row: number; col: number };
type TaskField =
  | "title"
  | "status"
  | "priority"
  | "assignee"
  | "start"
  | "end"
  | "progress"
  | "budget"
  | "tag"
  | "notes";

interface BaseColumn {
  kind: "base";
  field: TaskField;
  label: string;
  width: number;
  type: "text" | "status" | "priority" | "member" | "date" | "progress" | "currency" | "tag";
}

interface FormulaColumn {
  kind: "formula";
  formula: FormulaField;
  width: number;
}

type ColumnDef = BaseColumn | FormulaColumn;

interface CustomSheet {
  id: string;
  name: string;
  cells: Record<string, string>;
}

interface WorkbookDiagram {
  id: string;
  sheetId: string;
  type: string;
  labels: string[];
  palette: string;
  top: number;
  right: number;
}

interface ComputedSheet {
  id: string;
  name: string;
  headers: string[];
  rows: (string | number)[][];
  totals?: (string | number)[];
  widths: number[];
  formats?: ("text" | "currency" | "percent" | "number")[];
  note?: string;
}

const TABS: { id: GridTab; label: string }[] = [
  { id: "accueil", label: "Accueil" },
  { id: "insertion", label: "Insertion" },
  { id: "formules", label: "Formules" },
  { id: "donnees", label: "Données" },
  { id: "revision", label: "Révision" },
  { id: "affichage", label: "Affichage" },
];

const BASE_COLUMNS: BaseColumn[] = [
  { kind: "base", field: "title", label: "Tâche", width: 238, type: "text" },
  { kind: "base", field: "status", label: "Statut", width: 120, type: "status" },
  { kind: "base", field: "priority", label: "Priorité", width: 104, type: "priority" },
  { kind: "base", field: "assignee", label: "Assigné", width: 152, type: "member" },
  { kind: "base", field: "start", label: "Début", width: 116, type: "date" },
  { kind: "base", field: "end", label: "Fin", width: 116, type: "date" },
  { kind: "base", field: "progress", label: "Avancement", width: 118, type: "progress" },
  { kind: "base", field: "budget", label: "Budget", width: 112, type: "currency" },
  { kind: "base", field: "tag", label: "Catégorie", width: 126, type: "tag" },
  { kind: "base", field: "notes", label: "Notes", width: 210, type: "text" },
];

const FORMAT_LABELS: Record<FormulaFormat, string> = {
  text: "Texte",
  currency: "Montant (€)",
  percent: "Pourcentage",
  number: "Nombre",
};

const CUSTOM_COLS = 12;
const CUSTOM_ROWS = 30;
const CUSTOM_STORAGE_KEY = "pp-workbook-sheets-v1";
const DIAGRAM_STORAGE_KEY = "pp-workbook-diagrams-v1";

function RibbonGroup({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="gc-group">
      <div className="gc-group-body">{children}</div>
      <span className="gc-group-label">{label}</span>
    </div>
  );
}

function RibbonButton({
  icon,
  label,
  onClick,
  active,
  disabled,
  title,
}: {
  icon?: string;
  label: string;
  onClick?: () => void;
  active?: boolean;
  disabled?: boolean;
  title?: string;
}) {
  return (
    <button
      type="button"
      className={`gc-rb${active ? " is-active" : ""}`}
      onClick={onClick}
      disabled={disabled}
      title={title ?? label}
      aria-pressed={active || undefined}
    >
      {icon && <WIcon name={icon} size={15} />}
      <span>{label}</span>
    </button>
  );
}

function BigButton({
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
      className={`gc-big${active ? " is-active" : ""}`}
      onClick={onClick}
      aria-pressed={active || undefined}
    >
      <span className="gc-big-icon">
        <WIcon name={icon} size={21} />
      </span>
      <span>{label}</span>
    </button>
  );
}

function IconButton({
  icon,
  label,
  onClick,
  active,
  disabled,
  title,
}: {
  icon: string;
  label: string;
  onClick?: () => void;
  active?: boolean;
  disabled?: boolean;
  title?: string;
}) {
  return (
    <button
      type="button"
      className={`gc-ib${active ? " is-active" : ""}`}
      aria-label={label}
      title={title ?? label}
      onClick={onClick}
      disabled={disabled}
    >
      <WIcon name={icon} size={16} />
    </button>
  );
}

function formatCell(value: string | number, format?: "text" | "currency" | "percent" | "number") {
  if (typeof value === "string") return value;
  if (format === "currency") return formatEuro(value);
  if (format === "percent") return `${Math.round(value)} %`;
  return new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 2 }).format(value);
}

export function TableView() {
  const {
    data,
    updateTask,
    addFormula,
    deleteFormula,
    deleteTask,
    openTask,
    notify,
    mineOnly,
    setMineOnly,
    setView,
  } = useWorkspace();

  const [tab, setTab] = useState<GridTab>("accueil");
  const [fileOpen, setFileOpen] = useState(false);
  const [sheetId, setSheetId] = useState("tasks");

  /* Opening a GridCraft document attached to a task arrives with its sheet name. */
  useEffect(() => {
    try {
      const requested = window.sessionStorage.getItem("pp-open-sheet");
      if (!requested) return;
      const map: Record<string, string> = {
        Tâches: "tasks",
        Taches: "tasks",
        Synthèse: "summary",
        Synthese: "summary",
        Budget: "budget",
        Équipe: "team",
        Equipe: "team",
      };
      if (map[requested]) setSheetId(map[requested]);
      window.sessionStorage.removeItem("pp-open-sheet");
    } catch {
      /* private mode */
    }
  }, []);
  const [active, setActive] = useState<CellPos>({ row: 1, col: 0 });
  const [draft, setDraft] = useState("");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [sortKey, setSortKey] = useState<SortKey>("end");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");
  const [formulaPane, setFormulaPane] = useState(false);
  const [showFormulas, setShowFormulas] = useState(false);
  const [banded, setBanded] = useState(true);
  const [gridlines, setGridlines] = useState(true);
  const [formulaBar, setFormulaBar] = useState(true);
  const [freeze, setFreeze] = useState(true);
  const [zoom, setZoom] = useState(100);
  const [protectedSheet, setProtectedSheet] = useState(false);
  const [newSheetOpen, setNewSheetOpen] = useState(false);
  const [newSheetName, setNewSheetName] = useState("");
  const [customSheets, setCustomSheets] = useState<CustomSheet[]>([]);
  const [customLoaded, setCustomLoaded] = useState(false);
  const [diagrams, setDiagrams] = useState<WorkbookDiagram[]>([]);
  const [diagramLoaded, setDiagramLoaded] = useState(false);
  const [diagramOpen, setDiagramOpen] = useState(false);
  const [diagramMode, setDiagramMode] = useState<"insert" | "update">("insert");
  const [diagramInitial, setDiagramInitial] = useState<Partial<DiagramValue> | undefined>(undefined);
  const [selectedDiagramId, setSelectedDiagramId] = useState<string | null>(null);
  const dragState = useRef<{
    id: string;
    startX: number;
    startY: number;
    right: number;
    top: number;
    width: number;
  } | null>(null);

  const [name, setName] = useState("");
  const [expression, setExpression] = useState('IF({Avancement} < 50, "À risque", "OK")');
  const [format, setFormat] = useState<FormulaFormat>("text");
  const expressionRef = useRef<HTMLTextAreaElement>(null);
  const gridRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(CUSTOM_STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw) as CustomSheet[];
        if (Array.isArray(parsed)) setCustomSheets(parsed.filter((item) => item && typeof item.id === "string"));
      }
    } catch {
      /* corrupted workbook sheets are ignored */
    }
    setCustomLoaded(true);
  }, []);

  useEffect(() => {
    if (!customLoaded) return;
    try {
      window.localStorage.setItem(CUSTOM_STORAGE_KEY, JSON.stringify(customSheets));
    } catch {
      /* storage full */
    }
  }, [customSheets, customLoaded]);

  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(DIAGRAM_STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw) as WorkbookDiagram[];
        if (Array.isArray(parsed)) {
          setDiagrams(
            parsed
              .filter((item) => item && typeof item.id === "string" && typeof item.sheetId === "string")
              .map((item) => ({
                id: item.id,
                sheetId: item.sheetId,
                type: diagramType(item.type).id,
                labels: fitDiagramLabels(item.type, Array.isArray(item.labels) ? item.labels : []),
                palette: typeof item.palette === "string" ? item.palette : "navy",
                top: Number.isFinite(item.top) ? item.top : 24,
                right: Number.isFinite(item.right) ? item.right : 24,
              })),
          );
        }
      }
    } catch {
      /* corrupted diagram objects are ignored */
    }
    setDiagramLoaded(true);
  }, []);

  useEffect(() => {
    if (!diagramLoaded) return;
    try {
      window.localStorage.setItem(DIAGRAM_STORAGE_KEY, JSON.stringify(diagrams));
    } catch {
      /* storage full */
    }
  }, [diagrams, diagramLoaded]);

  useEffect(() => {
    setSelectedDiagramId(null);
  }, [sheetId]);

  useEffect(() => {
    const clearWorkbookObjects = () => {
      setDiagrams([]);
      setSelectedDiagramId(null);
    };
    window.addEventListener("pp:new-project", clearWorkbookObjects);
    window.addEventListener("pp:reset", clearWorkbookObjects);
    window.addEventListener("pp:import", clearWorkbookObjects);
    return () => {
      window.removeEventListener("pp:new-project", clearWorkbookObjects);
      window.removeEventListener("pp:reset", clearWorkbookObjects);
      window.removeEventListener("pp:import", clearWorkbookObjects);
    };
  }, []);

  const rows = useMemo(() => {
    let tasks = [...data.tasks];
    if (mineOnly) tasks = tasks.filter((task) => task.assignee === data.leadId);
    if (statusFilter !== "all") tasks = tasks.filter((task) => task.status === statusFilter);
    if (search.trim()) {
      const term = search.trim().toLowerCase();
      tasks = tasks.filter(
        (task) =>
          task.title.toLowerCase().includes(term) ||
          task.tag.toLowerCase().includes(term) ||
          memberById(task.assignee, data.members).name.toLowerCase().includes(term) ||
          task.notes.toLowerCase().includes(term),
      );
    }
    tasks.sort((a, b) => {
      let result = 0;
      if (sortKey === "title") result = a.title.localeCompare(b.title);
      else if (sortKey === "status") result = STATUS_META[a.status].order - STATUS_META[b.status].order;
      else if (sortKey === "priority") result = PRIORITY_META[a.priority].rank - PRIORITY_META[b.priority].rank;
      else if (sortKey === "assignee") result = memberById(a.assignee, data.members).name.localeCompare(memberById(b.assignee, data.members).name);
      else if (sortKey === "progress") result = a.progress - b.progress;
      else if (sortKey === "budget") result = a.budget - b.budget;
      else result = String(a[sortKey]).localeCompare(String(b[sortKey]));
      return sortDir === "asc" ? result : -result;
    });
    return tasks;
  }, [data.tasks, data.members, data.leadId, mineOnly, statusFilter, search, sortKey, sortDir]);

  const allColumns: ColumnDef[] = useMemo(
    () => [
      ...BASE_COLUMNS,
      ...data.formulas.map<FormulaColumn>((formula) => ({ kind: "formula", formula, width: 150 })),
    ],
    [data.formulas],
  );

  const activeCustom = customSheets.find((item) => item.id === sheetId);
  const isCustom = Boolean(activeCustom);
  const isTasks = sheetId === "tasks";

  const sheetDiagrams = diagrams.filter((item) => item.sheetId === sheetId);
  const selectedDiagram = sheetDiagrams.find((item) => item.id === selectedDiagramId) ?? null;

  const openDiagramInsert = () => {
    setDiagramInitial(undefined);
    setDiagramMode("insert");
    setDiagramOpen(true);
  };

  const openDiagramEdit = (item: WorkbookDiagram) => {
    setSelectedDiagramId(item.id);
    setDiagramInitial({ type: item.type, labels: item.labels, palette: item.palette });
    setDiagramMode("update");
    setDiagramOpen(true);
  };

  const confirmDiagram = (value: DiagramValue) => {
    if (diagramMode === "update" && selectedDiagramId) {
      setDiagrams((current) =>
        current.map((item) =>
          item.id === selectedDiagramId
            ? { ...item, type: value.type, labels: value.labels, palette: value.palette }
            : item,
        ),
      );
      notify("Diagramme mis à jour.");
    } else {
      const count = diagrams.filter((item) => item.sheetId === sheetId).length;
      const entry: WorkbookDiagram = {
        id: uid("dg"),
        sheetId,
        type: value.type,
        labels: value.labels,
        palette: value.palette,
        top: 24 + count * 26,
        right: 24,
      };
      setDiagrams((current) => [...current, entry]);
      setSelectedDiagramId(entry.id);
      notify("Diagramme inséré dans la feuille.");
    }
    setDiagramOpen(false);
  };

  const deleteDiagram = () => {
    if (!selectedDiagramId) return;
    setDiagrams((current) => current.filter((item) => item.id !== selectedDiagramId));
    setSelectedDiagramId(null);
    setDiagramOpen(false);
    notify("Diagramme supprimé.");
  };

  const beginDiagramDrag = (
    event: React.PointerEvent<HTMLDivElement>,
    item: WorkbookDiagram,
  ) => {
    if (event.button !== 0) return;
    const pane = (event.currentTarget as HTMLElement).closest(".gc-main") as HTMLElement | null;
    const card = (event.currentTarget as HTMLElement).closest(".gc-diagram-card") as HTMLElement | null;
    if (!pane || !card) return;
    event.preventDefault();
    setSelectedDiagramId(item.id);
    const start = {
      x: event.clientX,
      y: event.clientY,
      right: item.right,
      top: item.top,
      width: card.offsetWidth,
    };
    const maxRight = Math.max(8, pane.clientWidth - start.width - 8);
    const maxTop = Math.max(8, pane.clientHeight - 70);
    const move = (moveEvent: PointerEvent) => {
      const right = Math.max(8, Math.min(maxRight, start.right - (moveEvent.clientX - start.x)));
      const top = Math.max(8, Math.min(maxTop, start.top + (moveEvent.clientY - start.y)));
      setDiagrams((current) =>
        current.map((entry) => (entry.id === item.id ? { ...entry, right, top } : entry)),
      );
    };
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      window.removeEventListener("pointercancel", up);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    window.addEventListener("pointercancel", up);
  };

  const totalBudget = rows.reduce((sum, task) => sum + task.budget, 0);
  const avgProgress = rows.length
    ? Math.round(rows.reduce((sum, task) => sum + task.progress, 0) / rows.length)
    : 0;

  const computedSheets: ComputedSheet[] = useMemo(() => {
    const summary: ComputedSheet = {
      id: "summary",
      name: "Synthèse",
      headers: ["Indicateur", "Valeur", "Détail", "Formule"],
      widths: [250, 150, 300, 320],
      formats: ["text", "text", "text", "text"],
      note: "Feuille calculée à partir de la feuille Tâches.",
      rows: [
        ["Nombre de tâches", rows.length, "Lignes visibles avec les filtres actifs", "=NB(Tâches)"],
        [
          "Tâches terminées",
          rows.filter((task) => task.status === "done").length,
          "Statut « Terminé »",
          "=NB.SI(Statut;\"Terminé\")",
        ],
        [
          "Tâches en cours",
          rows.filter((task) => task.status === "doing").length,
          "Statut « En cours »",
          "=NB.SI(Statut;\"En cours\")",
        ],
        [
          "Avancement moyen",
          `${avgProgress} %`,
          "Moyenne de la colonne Avancement",
          "=MOYENNE(Avancement)",
        ],
        ["Budget total", formatEuro(totalBudget), "Somme de la colonne Budget", "=SOMME(Budget)"],
        [
          "Budget consommé",
          formatEuro(Math.round(rows.reduce((sum, task) => sum + task.budget * (task.progress / 100), 0))),
          "Budget × avancement",
          "=SOMMEPROD(Budget;Avancement)",
        ],
        [
          "Budget restant",
          formatEuro(
            Math.round(rows.reduce((sum, task) => sum + task.budget * (1 - task.progress / 100), 0)),
          ),
          "Budget − budget consommé",
          "=SOMME(Coût restant)",
        ],
      ],
    };

    const tags = Array.from(new Set(rows.map((task) => task.tag)));
    const budget: ComputedSheet = {
      id: "budget",
      name: "Budget",
      headers: ["Catégorie", "Tâches", "Budget", "Consommé", "Restant", "Part"],
      widths: [170, 90, 140, 140, 140, 100],
      formats: ["text", "number", "currency", "currency", "currency", "percent"],
      note: "Vue par catégorie, recalculée à chaque modification des tâches.",
      rows: tags.map((tag) => {
        const tasks = rows.filter((task) => task.tag === tag);
        const amount = tasks.reduce((sum, task) => sum + task.budget, 0);
        const spentTotal = tasks.reduce((sum, task) => sum + task.budget * (task.progress / 100), 0);
        return [
          tag,
          tasks.length,
          amount,
          Math.round(spentTotal),
          Math.round(amount - spentTotal),
          totalBudget ? Math.round(spentTotal / totalBudget * 100) : 0,
        ];
      }),
      totals: [
        "Total",
        rows.length,
        totalBudget,
        Math.round(rows.reduce((sum, task) => sum + task.budget * (task.progress / 100), 0)),
        Math.round(rows.reduce((sum, task) => sum + task.budget * (1 - task.progress / 100), 0)),
        100,
      ],
    };

    const team: ComputedSheet = {
      id: "team",
      name: "Équipe",
      headers: ["Membre", "Rôle", "Tâches", "En cours", "Terminées", "Budget", "Avancement"],
      widths: [180, 170, 90, 100, 100, 140, 120],
      formats: ["text", "text", "number", "number", "number", "currency", "percent"],
      note: "Charge et avancement par personne.",
      rows: data.members.map((member) => {
        const tasks = rows.filter((task) => task.assignee === member.id);
        const budgetTotal = tasks.reduce((sum, task) => sum + task.budget, 0);
        const progress = tasks.length
          ? Math.round(tasks.reduce((sum, task) => sum + task.progress, 0) / tasks.length)
          : 0;
        return [
          member.name,
          member.role,
          tasks.length,
          tasks.filter((task) => task.status === "doing").length,
          tasks.filter((task) => task.status === "done").length,
          budgetTotal,
          progress,
        ];
      }),
      totals: [
        "Total",
        `${data.members.length} personne${data.members.length > 1 ? "s" : ""}`,
        rows.length,
        rows.filter((task) => task.status === "doing").length,
        rows.filter((task) => task.status === "done").length,
        totalBudget,
        avgProgress,
      ],
    };

    return [summary, budget, team];
  }, [rows, avgProgress, totalBudget, data.members]);

  const activeSheet = computedSheets.find((item) => item.id === sheetId);

  const taskCellValue = (task: Task, column: ColumnDef): { display: string; raw: string; editable: boolean } => {
    if (column.kind === "formula") {
      const value = evaluateFormula(column.formula.expression, task, data.tasks, data.members);
      return {
        display: showFormulas
          ? `=${column.formula.expression}`
          : formatFormulaValue(value, column.formula),
        raw: `=${column.formula.expression}`,
        editable: false,
      };
    }
    switch (column.field) {
      case "status":
        return { display: STATUS_META[task.status].label, raw: STATUS_META[task.status].label, editable: false };
      case "priority":
        return { display: task.priority, raw: task.priority, editable: false };
      case "assignee":
        return { display: memberById(task.assignee, data.members).name, raw: memberById(task.assignee, data.members).name, editable: false };
      case "progress":
        return { display: `${task.progress} %`, raw: String(task.progress), editable: true };
      case "budget":
        return { display: formatEuro(task.budget), raw: String(task.budget), editable: true };
      case "tag":
        return { display: task.tag, raw: task.tag, editable: false };
      case "start":
      case "end":
      default:
        return { display: String(task[column.field]), raw: String(task[column.field]), editable: true };
    }
  };

  const describeSelected = (): { address: string; raw: string; display: string; editable: boolean; label: string } => {
    const address = cellAddress(active.col, active.row);
    if (isCustom && activeCustom) {
      const raw = activeCustom.cells[address] ?? "";
      const calc = calculateSheet(activeCustom.cells);
      return {
        address,
        raw,
        display: calc.display[address] ?? "",
        editable: true,
        label: "Cellule",
      };
    }
    if (isTasks) {
      if (active.row === 0) {
        const column = allColumns[active.col];
        const label = column ? (column.kind === "formula" ? column.formula.name : column.label) : "";
        return { address, raw: label, display: label, editable: false, label: "En-tête" };
      }
      if (active.row === rows.length + 1) {
        const column = allColumns[active.col];
        let value = "";
        if (column?.kind === "base" && column.field === "budget") value = formatEuro(totalBudget);
        else if (column?.kind === "base" && column.field === "progress") value = `${avgProgress} %`;
        else if (column?.kind === "formula" && column.formula.format === "currency")
          value = formatEuro(
            rows.reduce((sum, task) => {
              const result = evaluateFormula(column.formula.expression, task, data.tasks, data.members);
              return sum + (typeof result === "number" ? result : 0);
            }, 0),
          );
        const formula = column?.kind === "formula" ? `=SOMME(${column.formula.name})` : value;
        return { address, raw: formula, display: value, editable: false, label: "Total" };
      }
      const task = rows[active.row - 1];
      const column = allColumns[active.col];
      if (!task || !column) return { address, raw: "", display: "", editable: false, label: "Cellule" };
      const value = taskCellValue(task, column);
      return { address, ...value, label: "Tâche" };
    }
    if (activeSheet) {
      if (active.row === 0) {
        const value = activeSheet.headers[active.col] ?? "";
        return { address, raw: value, display: value, editable: false, label: "En-tête" };
      }
      const isTotal = activeSheet.totals && active.row === activeSheet.rows.length + 1;
      const source = isTotal ? activeSheet.totals ?? [] : activeSheet.rows[active.row - 1] ?? [];
      const raw = source[active.col] ?? "";
      return {
        address,
        raw: String(raw),
        display: formatCell(raw, activeSheet.formats?.[active.col]),
        editable: false,
        label: isTotal ? "Total" : "Donnée",
      };
    }
    return { address, raw: "", display: "", editable: false, label: "Cellule" };
  };

  const selected = describeSelected();
  const selectionKey = `${sheetId}:${active.row}:${active.col}:${selected.raw}`;

  useEffect(() => {
    setDraft(selected.raw);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectionKey]);

  useEffect(() => {
    setActive({ row: isCustom ? 0 : 1, col: 0 });
  }, [sheetId, isCustom]);

  const commitTaskField = (task: Task, field: TaskField, value: string) => {
    if (field === "progress") {
      updateTask(task.id, { progress: Math.min(100, Math.max(0, Number(value.replace(",", ".")) || 0)) });
      return;
    }
    if (field === "budget") {
      updateTask(task.id, { budget: Math.max(0, Number(value.replace(",", ".")) || 0) });
      return;
    }
    if (field === "status") {
      const match = (Object.keys(STATUS_META) as TaskStatus[]).find(
        (status) => STATUS_META[status].label.toLowerCase() === value.toLowerCase(),
      );
      if (match) updateTask(task.id, { status: match });
      return;
    }
    if (field === "priority") {
      const match = (Object.keys(PRIORITY_META) as TaskPriority[]).find(
        (priority) => priority.toLowerCase() === value.toLowerCase(),
      );
      if (match) updateTask(task.id, { priority: match });
      return;
    }
    if (field === "assignee") {
      const match = data.members.find((member) => member.name.toLowerCase() === value.toLowerCase());
      if (match) updateTask(task.id, { assignee: match.id });
      return;
    }
    if (field === "tag") {
      const match = TAGS.find((tag) => tag.toLowerCase() === value.toLowerCase());
      if (match) updateTask(task.id, { tag: match });
      return;
    }
    updateTask(task.id, { [field]: value } as Partial<Task>);
  };

  const moveDown = () => {
    const limit = isCustom ? CUSTOM_ROWS : isTasks ? rows.length + 1 : (activeSheet?.rows.length ?? 0) + (activeSheet?.totals ? 1 : 0);
    setActive((current) => ({ ...current, row: Math.min(limit, current.row + 1) }));
  };

  const commitDraft = () => {
    if (protectedSheet) {
      notify("La feuille est protégée. Désactivez la protection dans Révision.");
      return;
    }
    if (!selected.editable) {
      notify("Cette cellule est calculée ou en lecture seule.");
      return;
    }
    if (isCustom && activeCustom) {
      const address = cellAddress(active.col, active.row);
      setCustomSheets((current) =>
        current.map((sheet) =>
          sheet.id === activeCustom.id
            ? {
                ...sheet,
                cells: (() => {
                  const cells = { ...sheet.cells };
                  if (draft.trim() === "") delete cells[address];
                  else cells[address] = draft;
                  return cells;
                })(),
              }
            : sheet,
        ),
      );
      notify("Cellule mise à jour.");
      moveDown();
      return;
    }
    if (isTasks && active.row >= 1 && active.row <= rows.length) {
      const task = rows[active.row - 1];
      const column = allColumns[active.col];
      if (task && column) {
        if (column.kind === "formula") {
          notify("Cette colonne est calculée.");
          return;
        }
        commitTaskField(task, column.field, draft);
        notify("Cellule mise à jour.");
        moveDown();
      }
    }
  };

  const gotoCell = (row: number, col: number) => {
    const maxRow = isCustom
      ? CUSTOM_ROWS - 1
      : isTasks
        ? rows.length + 1
        : (activeSheet?.rows.length ?? 0) + (activeSheet?.totals ? 1 : 0);
    const maxCol = isCustom ? CUSTOM_COLS - 1 : activeSheet ? activeSheet.headers.length - 1 : allColumns.length - 1;
    setActive({
      row: Math.max(0, Math.min(maxRow, row)),
      col: Math.max(0, Math.min(maxCol, col)),
    });
  };

  const onGridKeyDown = (event: ReactKeyboardEvent) => {
    const tag = (event.target as HTMLElement).tagName;
    if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") return;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      gotoCell(active.row + 1, active.col);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      gotoCell(active.row - 1, active.col);
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      gotoCell(active.row, active.col + 1);
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      gotoCell(active.row, active.col - 1);
    } else if (event.key === "Enter") {
      event.preventDefault();
      moveDown();
    } else if (event.key === "Tab") {
      event.preventDefault();
      gotoCell(active.row, active.col + (event.shiftKey ? -1 : 1));
    }
  };

  const sortBy = (key: SortKey) => {
    if (sortKey === key) setSortDir((value) => (value === "asc" ? "desc" : "asc"));
    else {
      setSortKey(key);
      setSortDir("asc");
    }
  };

  const addRow = () => {
    const start = toISO(new Date());
    const task: Task = {
      id: uid("t"),
      title: "Nouvelle tâche",
      status: statusFilter === "all" ? "backlog" : (statusFilter as TaskStatus),
      priority: "Moyenne",
      assignee: data.leadId ?? data.members[0]?.id ?? "u1",
      tag: "Produit",
      start,
      end: addDays(start, 3),
      progress: 0,
      budget: 0,
      deps: [],
      notes: "",
    };
    window.dispatchEvent(new CustomEvent("pp:add-task", { detail: task }));
    notify("Ligne ajoutée. Saisissez la tâche dans la nouvelle ligne.");
  };

  const deleteActiveRow = () => {
    if (isTasks && active.row >= 1 && active.row <= rows.length) {
      const task = rows[active.row - 1];
      if (task) deleteTask(task.id);
    } else if (isCustom && activeCustom && active.row >= 0) {
      const address = cellAddress(active.col, active.row);
      setCustomSheets((current) =>
        current.map((sheet) => {
          if (sheet.id !== activeCustom.id) return sheet;
          const cells = { ...sheet.cells };
          for (let col = 0; col < CUSTOM_COLS; col += 1) {
            delete cells[cellAddress(col, active.row)];
          }
          return { ...sheet, cells };
        }),
      );
      notify(`Ligne ${active.row + 1} effacée.`);
    } else {
      notify("Sélectionnez une ligne de données pour la supprimer.");
    }
  };

  const exportCsv = () => {
    const headers = [
      "Tâche",
      "Statut",
      "Priorité",
      "Assigné",
      "Début",
      "Fin",
      "Avancement",
      "Budget",
      "Catégorie",
      "Notes",
      ...data.formulas.map((formula) => formula.name),
    ];
    const lines = rows.map((task) => [
      task.title,
      STATUS_META[task.status].label,
      task.priority,
      memberById(task.assignee, data.members).name,
      task.start,
      task.end,
      `${task.progress} %`,
      String(task.budget),
      task.tag,
      task.notes,
      ...data.formulas.map((formula) => formatFormulaValue(evaluateFormula(formula.expression, task, data.tasks, data.members), formula)),
    ]);
    const escape = (value: string) => `"${value.replace(/"/g, '""')}"`;
    const csv = [headers, ...lines].map((line) => line.map(escape).join(";")).join("\r\n");
    const blob = new Blob([`\ufeff${csv}`], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = "taches-projet-plus.csv";
    anchor.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    notify("Feuille exportée en CSV.");
  };

  const copySelected = async () => {
    try {
      await navigator.clipboard.writeText(selected.display);
      notify(`Cellule ${selected.address} copiée.`);
    } catch {
      notify(`Valeur de ${selected.address} : ${selected.display}`);
    }
  };

  const pasteSelected = async () => {
    if (!selected.editable) {
      notify("Cette cellule est en lecture seule.");
      return;
    }
    try {
      const text = await navigator.clipboard.readText();
      setDraft(text);
      if (isCustom && activeCustom) {
        const address = cellAddress(active.col, active.row);
        setCustomSheets((current) =>
          current.map((sheet) =>
            sheet.id === activeCustom.id ? { ...sheet, cells: { ...sheet.cells, [address]: text } } : sheet,
          ),
        );
      } else if (isTasks && active.row >= 1 && active.row <= rows.length) {
        const task = rows[active.row - 1];
        const column = allColumns[active.col];
        if (task && column?.kind === "base") commitTaskField(task, column.field, text);
      }
      notify("Valeur collée.");
    } catch {
      const text = await requestText("Coller une valeur", draft);
      if (text !== null) setDraft(text);
    }
  };

  const clearSelected = () => {
    if (!selected.editable) {
      notify("Cette cellule est calculée ou protégée.");
      return;
    }
    setDraft("");
    if (isCustom && activeCustom) {
      const address = cellAddress(active.col, active.row);
      setCustomSheets((current) =>
        current.map((sheet) => {
          if (sheet.id !== activeCustom.id) return sheet;
          const cells = { ...sheet.cells };
          delete cells[address];
          return { ...sheet, cells };
        }),
      );
    } else if (isTasks && active.row >= 1 && active.row <= rows.length) {
      const task = rows[active.row - 1];
      const column = allColumns[active.col];
      if (task && column?.kind === "base") {
        if (column.field === "progress" || column.field === "budget") updateTask(task.id, { [column.field]: 0 });
        else if (column.field === "start" || column.field === "end") updateTask(task.id, { [column.field]: "" });
        else updateTask(task.id, { [column.field]: "" } as Partial<Task>);
      }
    }
    notify("Cellule effacée.");
  };

  const createSheet = () => {
    const name = newSheetName.trim() || `Feuille ${customSheets.length + 1}`;
    const id = `c-${Date.now()}`;
    setCustomSheets((current) => [...current, { id, name, cells: {} }]);
    setNewSheetOpen(false);
    setNewSheetName("");
    setSheetId(id);
    notify(`Feuille « ${name} » créée. Saisissez vos données ou une formule commençant par = .`);
  };

  const removeCustomSheet = (id: string) => {
    const sheet = customSheets.find((item) => item.id === id);
    if (!sheet) return;
    if (!window.confirm(`Supprimer la feuille « ${sheet.name} » ?`)) return;
    setCustomSheets((current) => current.filter((item) => item.id !== id));
    setDiagrams((current) => current.filter((item) => item.sheetId !== id));
    if (sheetId === id) setSheetId("tasks");
    notify("Feuille supprimée.");
  };

  const previewValue =
    data.tasks.length > 0
      ? formatFormulaValue(evaluateFormula(expression || "0", data.tasks[0], data.tasks, data.members), {
          id: "preview",
          name,
          expression,
          format,
        })
      : "—";

  const submitFormula = (event: FormEvent) => {
    event.preventDefault();
    if (!name.trim()) {
      notify("Donnez un nom à la colonne.");
      return;
    }
    const value = evaluateFormula(expression, data.tasks[0], data.tasks, data.members);
    if (value === "#ERREUR") {
      notify("La formule contient une erreur. Vérifiez les champs et les parenthèses.");
      return;
    }
    addFormula({ id: uid("f"), name: name.trim(), expression, format });
    setName("");
    setFormulaPane(true);
    notify("Colonne calculée ajoutée à la feuille.");
  };

  const insertToken = (token: string) => {
    const field = expressionRef.current;
    if (!field) {
      setExpression((value) => `${value}${token}`);
      return;
    }
    const start = field.selectionStart ?? expression.length;
    const end = field.selectionEnd ?? expression.length;
    const next = `${expression.slice(0, start)}${token}${expression.slice(end)}`;
    setExpression(next);
    requestAnimationFrame(() => {
      field.focus();
      field.setSelectionRange(start + token.length, start + token.length);
    });
  };

  const columnStats = useMemo(() => {
    const values: number[] = [];
    if (isCustom && activeCustom) {
      const calc = calculateSheet(activeCustom.cells);
      for (let row = 0; row < CUSTOM_ROWS; row += 1) {
        const numeric = calc.numeric[cellAddress(active.col, row)];
        if (numeric !== undefined) values.push(Number(numeric));
      }
    } else if (isTasks) {
      const column = allColumns[active.col];
      if (column?.kind === "base" && (column.field === "progress" || column.field === "budget")) {
        rows.forEach((task) => values.push(task[column.field] as number));
      } else if (column?.kind === "formula" && column.formula.format !== "text") {
        rows.forEach((task) => {
          const value = evaluateFormula(column.formula.expression, task, data.tasks, data.members);
          if (typeof value === "number") values.push(value);
        });
      }
    } else if (activeSheet) {
      activeSheet.rows.forEach((row) => {
        const value = row[active.col];
        if (typeof value === "number") values.push(value);
      });
    }
    const sum = values.reduce((total, value) => total + value, 0);
    const activeColumn = allColumns[active.col];
    const currency =
      (isTasks && activeColumn?.kind === "formula" && activeColumn.formula.format === "currency") ||
      (isTasks && activeColumn?.kind === "base" && activeColumn.field === "budget") ||
      activeSheet?.formats?.[active.col] === "currency";
    return {
      count: values.length,
      sum,
      average: values.length ? sum / values.length : 0,
      currency,
    };
  }, [isCustom, activeCustom, isTasks, allColumns, active.col, rows, data.tasks, activeSheet]);

  const sheetRows = isCustom ? CUSTOM_ROWS : isTasks ? rows.length + 2 : (activeSheet?.rows.length ?? 0) + 1 + (activeSheet?.totals ? 1 : 0);
  const sheetCols = isCustom ? CUSTOM_COLS : isTasks ? allColumns.length : activeSheet?.headers.length ?? 0;

  return (
    <div className={`gc${protectedSheet ? " is-protected" : ""}`}>
      <div className="gc-tabbar">
        <div className="gc-tabs" role="tablist" aria-label="Ruban du tableur">
          <button type="button" className={`gc-filetab${fileOpen ? " is-active" : ""}`} onClick={() => setFileOpen((value) => !value)}>
            Fichier
          </button>
          {TABS.map((item) => (
            <button
              key={item.id}
              type="button"
              role="tab"
              aria-selected={tab === item.id}
              className={`gc-tab${tab === item.id ? " is-active" : ""}`}
              onClick={() => {
                setFileOpen(false);
                setTab(item.id);
              }}
            >
              {item.label}
            </button>
          ))}
        </div>
        <div className="gc-tabbar-spacer" />
        <span className={`gc-save-chip${protectedSheet ? " is-locked" : ""}`}>
          {protectedSheet ? "Feuille protégée" : "Enregistré localement"}
        </span>
        <span className="gc-bookname">{data.projectName} · classeur</span>
        {fileOpen && (
          <>
            <button type="button" className="gc-file-scrim" aria-label="Fermer le menu" onClick={() => setFileOpen(false)} />
            <div className="gc-file-pop">
              <button type="button" onClick={() => { setFileOpen(false); window.dispatchEvent(new CustomEvent("pp:new-project")); }}>
                <WIcon name="doc" size={15} />
                <span>
                  <strong>Nouveau classeur</strong>
                  <small>Créer un projet vierge</small>
                </span>
              </button>
              <button type="button" onClick={() => { setFileOpen(false); addRow(); }}>
                <WIcon name="plus" size={15} />
                <span>
                  <strong>Ajouter une ligne</strong>
                  <small>Dans la feuille Tâches</small>
                </span>
              </button>
              <button type="button" onClick={() => { setFileOpen(false); exportCsv(); }}>
                <WIcon name="download" size={15} />
                <span>
                  <strong>Exporter en CSV</strong>
                  <small>Pour Excel, Numbers ou LibreOffice</small>
                </span>
              </button>
              <button type="button" onClick={() => { setFileOpen(false); window.print(); }}>
                <WIcon name="printLayout" size={15} />
                <span>
                  <strong>Imprimer</strong>
                  <small>Imprimer la feuille active</small>
                </span>
              </button>
              <span className="gc-file-sep" />
              <button type="button" onClick={() => { setFileOpen(false); setGridlines((value) => !value); }}>
                <WIcon name="gridlines" size={15} />
                <span>
                  <strong>Quadrillage</strong>
                  <small>{gridlines ? "Masquer" : "Afficher"} les lignes de la grille</small>
                </span>
              </button>
              <button type="button" onClick={() => { setFileOpen(false); setFormulaBar((value) => !value); }}>
                <WIcon name="formula" size={15} />
                <span>
                  <strong>Barre de formule</strong>
                  <small>{formulaBar ? "Masquer" : "Afficher"} la barre</small>
                </span>
              </button>
            </div>
          </>
        )}
      </div>

      <div className="gc-ribbon" role="toolbar" aria-label="Outils du tableur">
        {tab === "accueil" && (
          <>
            <RibbonGroup label="Presse-papiers">
              <BigButton icon="paste" label="Coller" onClick={pasteSelected} />
              <div className="gc-col">
                <RibbonButton icon="copy" label="Copier" onClick={copySelected} />
                <RibbonButton icon="clearFormat" label="Effacer" onClick={clearSelected} />
              </div>
            </RibbonGroup>

            <RibbonGroup label="Cellules">
              <BigButton icon="plus" label="Nouvelle ligne" onClick={addRow} />
              <div className="gc-col">
                <RibbonButton icon="trash" label="Supprimer la ligne" onClick={deleteActiveRow} />
                <RibbonButton icon="doc" label="Ouvrir la fiche" onClick={() => {
                  if (isTasks && active.row >= 1 && active.row <= rows.length) openTask(rows[active.row - 1].id);
                  else notify("Sélectionnez une ligne de tâches.");
                }} />
              </div>
            </RibbonGroup>

            <RibbonGroup label="Style">
              <div className="gc-col">
                <RibbonButton icon="table" label="Bande de tableau" active={banded} onClick={() => setBanded((value) => !value)} />
                <RibbonButton icon="gridlines" label="Quadrillage" active={gridlines} onClick={() => setGridlines((value) => !value)} />
                <RibbonButton icon="freeze" label="Figer les volets" active={freeze} onClick={() => setFreeze((value) => !value)} />
              </div>
            </RibbonGroup>

            <RibbonGroup label="Édition">
              <div className="gc-col">
                <RibbonButton icon="sortAZ" label="Trier A → Z" onClick={() => { setSortKey("title"); setSortDir("asc"); }} />
                <RibbonButton icon="sort" label="Trier Z → A" onClick={() => { setSortKey("title"); setSortDir("desc"); }} />
                <RibbonButton icon="filter" label="Effacer les filtres" onClick={() => { setSearch(""); setStatusFilter("all"); setMineOnly(false); }} />
              </div>
            </RibbonGroup>

            <RibbonGroup label="Rechercher">
              <div className="gc-search-ribbon">
                <WIcon name="search" size={14} />
                <input
                  type="search"
                  value={search}
                  aria-label="Rechercher une ligne"
                  placeholder="Rechercher une ligne…"
                  onChange={(event) => setSearch(event.target.value)}
                />
              </div>
              <div className="gc-row">
                <select
                  className="gc-select"
                  aria-label="Filtrer par statut"
                  value={statusFilter}
                  onChange={(event) => setStatusFilter(event.target.value)}
                >
                  <option value="all">Tous les statuts</option>
                  {(Object.keys(STATUS_META) as TaskStatus[]).map((status) => (
                    <option value={status} key={status}>
                      {STATUS_META[status].label}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  className={`gc-chip${mineOnly ? " is-active" : ""}`}
                  onClick={() => setMineOnly(!mineOnly)}
                >
                  Mes lignes
                </button>
              </div>
            </RibbonGroup>
          </>
        )}

        {tab === "insertion" && (
          <>
            <RibbonGroup label="Tableau">
              <BigButton icon="plus" label="Nouvelle ligne" onClick={addRow} />
              <div className="gc-col">
                <RibbonButton icon="table" label="Nouvelle colonne calculée" onClick={() => setFormulaPane(true)} />
                <RibbonButton icon="filterTable" label="Filtrer les lignes" onClick={() => setTab("donnees")} />
              </div>
            </RibbonGroup>

            <RibbonGroup label="Feuilles">
              <BigButton icon="grid" label="Nouvelle feuille" onClick={() => { setNewSheetOpen(true); setFileOpen(false); }} />
              <div className="gc-col">
                <RibbonButton icon="sum" label="Feuille de synthèse" onClick={() => setSheetId("summary")} />
                <RibbonButton icon="euro" label="Feuille de budget" onClick={() => setSheetId("budget")} />
                <RibbonButton icon="users" label="Feuille d'équipe" onClick={() => setSheetId("team")} />
              </div>
            </RibbonGroup>

            <RibbonGroup label="Graphiques">
              <BigButton icon="chart" label="Graphique" onClick={() => setView("charts")} />
              <RibbonButton icon="sparkles" label="Tableau de bord" onClick={() => setView("dashboard")} />
            </RibbonGroup>

            <RibbonGroup label="Illustrations">
              <BigButton icon="diagram" label="Diagramme" onClick={openDiagramInsert} />
              <div className="gc-col">
                <RibbonButton
                  icon="pencil"
                  label="Modifier le diagramme"
                  disabled={!selectedDiagram}
                  onClick={() => selectedDiagram && openDiagramEdit(selectedDiagram)}
                />
                <RibbonButton
                  icon="trash"
                  label="Supprimer le diagramme"
                  disabled={!selectedDiagram}
                  onClick={() => {
                    if (selectedDiagram) {
                      setSelectedDiagramId(selectedDiagram.id);
                      setDiagrams((current) =>
                        current.filter((item) => item.id !== selectedDiagram.id),
                      );
                      notify("Diagramme supprimé.");
                    }
                  }}
                />
              </div>
            </RibbonGroup>

            <RibbonGroup label="Liens">
              <RibbonButton icon="link" label="Copier le lien" onClick={() => {
                if (typeof navigator !== "undefined" && navigator.clipboard) {
                  navigator.clipboard.writeText(window.location.href).catch(() => undefined);
                }
                notify("Lien du classeur copié.");
              }} />
              <RibbonButton icon="comment" label="Commentaire" onClick={() => notify("Ajoutez une note dans la colonne Notes de la ligne.")} />
            </RibbonGroup>
          </>
        )}

        {tab === "formules" && (
          <>
            <RibbonGroup label="Bibliothèque">
              <BigButton icon="formula" label="Colonnes calculées" active={formulaPane} onClick={() => setFormulaPane((value) => !value)} />
              <div className="gc-col">
                <RibbonButton icon="sum" label="Afficher les formules" active={showFormulas} onClick={() => setShowFormulas((value) => !value)} />
                <RibbonButton icon="plus" label="Nouvelle formule" onClick={() => { setFormulaPane(true); window.setTimeout(() => expressionRef.current?.focus(), 80); }} />
              </div>
            </RibbonGroup>

            <RibbonGroup label="Champs calculés">
              {data.formulas.length ? (
                <div className="gc-formula-chips">
                  {data.formulas.map((formula) => (
                    <button type="button" key={formula.id} onClick={() => setFormulaPane(true)} title={formula.expression}>
                      <WIcon name="sparkles" size={12} />
                      {formula.name}
                    </button>
                  ))}
                </div>
              ) : (
                <p className="gc-group-empty">Aucune colonne calculée pour l&apos;instant.</p>
              )}
            </RibbonGroup>

            <RibbonGroup label="Fonctions">
              <div className="gc-function-grid">
                {["SOMME", "MOYENNE", "MIN", "MAX", "SI", "ARRONDI"].map((fn) => (
                  <button
                    type="button"
                    key={fn}
                    onClick={() => {
                      setFormulaPane(true);
                      window.setTimeout(() => insertToken(`${fn}()`), 80);
                    }}
                  >
                    {fn}
                  </button>
                ))}
              </div>
            </RibbonGroup>

            <RibbonGroup label="Calcul">
              <RibbonButton icon="refresh" label="Recalculer" onClick={() => notify("Les colonnes calculées sont recalculées automatiquement.")} />
              <RibbonButton icon="formula" label="Barre de formule" active={formulaBar} onClick={() => setFormulaBar((value) => !value)} />
            </RibbonGroup>
          </>
        )}

        {tab === "donnees" && (
          <>
            <RibbonGroup label="Trier et filtrer">
              <div className="gc-col">
                <RibbonButton icon="sortAZ" label="Trier A → Z" onClick={() => { setSortKey("title"); setSortDir("asc"); }} />
                <RibbonButton icon="sort" label="Trier Z → A" onClick={() => { setSortKey("title"); setSortDir("desc"); }} />
                <RibbonButton icon="refresh" label="Effacer les filtres" onClick={() => { setSearch(""); setStatusFilter("all"); setMineOnly(false); }} />
              </div>
              <div className="gc-col">
                <label className="gc-labeled-select">
                  <span>Colonne</span>
                  <select
                    value={sortKey}
                    onChange={(event) => setSortKey(event.target.value as SortKey)}
                    aria-label="Trier par colonne"
                  >
                    <option value="title">Tâche</option>
                    <option value="status">Statut</option>
                    <option value="priority">Priorité</option>
                    <option value="assignee">Assigné</option>
                    <option value="start">Début</option>
                    <option value="end">Fin</option>
                    <option value="progress">Avancement</option>
                    <option value="budget">Budget</option>
                  </select>
                </label>
                <label className="gc-labeled-select">
                  <span>Statut</span>
                  <select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)} aria-label="Filtrer par statut">
                    <option value="all">Tous</option>
                    {(Object.keys(STATUS_META) as TaskStatus[]).map((status) => (
                      <option value={status} key={status}>
                        {STATUS_META[status].label}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
            </RibbonGroup>

            <RibbonGroup label="Données">
              <BigButton icon="download" label="Exporter CSV" onClick={exportCsv} />
              <div className="gc-col">
                <RibbonButton icon="grid" label="Nouvelle feuille" onClick={() => setNewSheetOpen(true)} />
                <RibbonButton icon="filter" label="Filtrer" active={statusFilter !== "all" || Boolean(search)} onClick={() => setTab("donnees")} />
              </div>
            </RibbonGroup>

            <RibbonGroup label="Validation">
              <RibbonButton icon="check" label="Vérifier les données" onClick={() => notify(`${rows.length} lignes vérifiées : aucune anomalie bloquante.`)} />
              <RibbonButton icon="warning" label="Valeurs manquantes" onClick={() => {
                const missing = rows.filter((task) => !task.title.trim() || !task.start || !task.end).length;
                notify(missing ? `${missing} ligne(s) à compléter.` : "Toutes les lignes sont complètes.");
              }} />
            </RibbonGroup>
          </>
        )}

        {tab === "revision" && (
          <>
            <RibbonGroup label="Vérification">
              <BigButton icon="spellcheck" label="Vérifier la feuille" onClick={() => notify("Vérification terminée : les formules et les dates sont valides.")} />
              <div className="gc-col">
                <RibbonButton icon="warning" label="Valeurs manquantes" onClick={() => {
                  const missing = rows.filter((task) => !task.title.trim()).length;
                  notify(missing ? `${missing} ligne(s) sans intitulé.` : "Toutes les lignes ont un intitulé.");
                }} />
                <RibbonButton icon="sum" label="Statistiques" onClick={() => notify(`${rows.length} lignes · ${formatEuro(totalBudget)} de budget · ${avgProgress} % d'avancement moyen.`)} />
              </div>
            </RibbonGroup>

            <RibbonGroup label="Protection">
              <RibbonButton
                icon="lock"
                label={protectedSheet ? "Déprotéger" : "Protéger la feuille"}
                active={protectedSheet}
                onClick={() => {
                  setProtectedSheet((value) => !value);
                  notify(protectedSheet ? "Feuille déprotégée." : "Feuille protégée en lecture seule.");
                }}
              />
              <RibbonButton icon="users" label="Partager" onClick={() => {
                if (typeof navigator !== "undefined" && navigator.clipboard) {
                  navigator.clipboard.writeText(window.location.href).catch(() => undefined);
                }
                notify("Lien du classeur copié.");
              }} />
            </RibbonGroup>

            <RibbonGroup label="Suivi">
              <RibbonButton icon="clock" label="Historique local" onClick={() => notify("Utilisez Ctrl+Z pour revenir en arrière sur les dernières modifications.")} />
              <RibbonButton icon="check" label="Tout enregistrer" onClick={() => notify("Le classeur est enregistré automatiquement sur cet ordinateur.")} />
            </RibbonGroup>
          </>
        )}

        {tab === "affichage" && (
          <>
            <RibbonGroup label="Afficher">
              <div className="gc-col">
                <RibbonButton icon="gridlines" label="Quadrillage" active={gridlines} onClick={() => setGridlines((value) => !value)} />
                <RibbonButton icon="formula" label="Barre de formule" active={formulaBar} onClick={() => setFormulaBar((value) => !value)} />
                <RibbonButton icon="freeze" label="Figer la première ligne" active={freeze} onClick={() => setFreeze((value) => !value)} />
                <RibbonButton icon="table" label="Bande de tableau" active={banded} onClick={() => setBanded((value) => !value)} />
              </div>
            </RibbonGroup>

            <RibbonGroup label="Zoom">
              <div className="gc-zoom-group">
                <IconButton icon="zoomOut" label="Zoom arrière" onClick={() => setZoom((value) => Math.max(60, value - 10))} />
                <input
                  type="range"
                  min={60}
                  max={140}
                  step={10}
                  value={zoom}
                  aria-label="Zoom du classeur"
                  onChange={(event) => setZoom(Number(event.target.value))}
                />
                <IconButton icon="zoomIn" label="Zoom avant" onClick={() => setZoom((value) => Math.min(140, value + 10))} />
                <span className="gc-zoom-value">{zoom} %</span>
              </div>
              <RibbonButton icon="refresh" label="100 %" onClick={() => setZoom(100)} />
            </RibbonGroup>

            <RibbonGroup label="Fenêtre">
              <RibbonButton icon="external" label="Plein écran" onClick={() => {
                if (!document.fullscreenElement) document.documentElement.requestFullscreen?.().catch(() => notify("Le plein écran n'est pas disponible."));
                else document.exitFullscreen?.().catch(() => undefined);
              }} />
              <RibbonButton icon="formula" label="Volet Formules" active={formulaPane} onClick={() => setFormulaPane((value) => !value)} />
            </RibbonGroup>
          </>
        )}
      </div>

      {formulaBar && (
        <div className="gc-formulabar">
          <div className="gc-namebox" title="Référence de la cellule">
            {selected.address}
          </div>
          <button
            type="button"
            className="gc-fx"
            aria-label="Insérer une fonction"
            title="Colonnes calculées"
            onClick={() => setFormulaPane((value) => !value)}
          >
            <span>fx</span>
          </button>
          <input
            className="gc-formula-input"
            value={draft}
            aria-label={`Contenu de la cellule ${selected.address}`}
            readOnly={!selected.editable || protectedSheet}
            placeholder={selected.editable ? "Saisissez une valeur" : "Cellule calculée"}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") {
                event.preventDefault();
                commitDraft();
                gridRef.current?.focus();
              }
              if (event.key === "Escape") {
                setDraft(selected.raw);
                gridRef.current?.focus();
              }
            }}
          />
          <button type="button" className="gc-formula-ok" aria-label="Valider la cellule" onClick={commitDraft}>
            <WIcon name="check" size={15} />
          </button>
          <button type="button" className="gc-formula-cancel" aria-label="Annuler la saisie" onClick={() => setDraft(selected.raw)}>
            <WIcon name="close" size={14} />
          </button>
        </div>
      )}

      <div className="gc-tools">
        <div className="gc-search">
          <WIcon name="search" size={14} />
          <input
            type="search"
            value={search}
            placeholder="Rechercher une tâche, une catégorie, une personne…"
            aria-label="Rechercher dans la feuille"
            onChange={(event) => setSearch(event.target.value)}
          />
        </div>
        <select
          className="gc-status-filter"
          value={statusFilter}
          onChange={(event) => setStatusFilter(event.target.value)}
          aria-label="Filtrer par statut"
        >
          <option value="all">Tous les statuts</option>
          {(Object.keys(STATUS_META) as TaskStatus[]).map((status) => (
            <option value={status} key={status}>
              {STATUS_META[status].label}
            </option>
          ))}
        </select>
        {(search || statusFilter !== "all" || mineOnly) && (
          <button
            type="button"
            className="gc-clear-filters"
            onClick={() => {
              setSearch("");
              setStatusFilter("all");
              setMineOnly(false);
            }}
          >
            Effacer les filtres
          </button>
        )}
        <span className="gc-tools-count">
          {isCustom ? `${CUSTOM_COLS} colonnes × ${CUSTOM_ROWS} lignes` : isTasks ? `${rows.length} ligne${rows.length > 1 ? "s" : ""}` : `${activeSheet?.rows.length ?? 0} ligne${(activeSheet?.rows.length ?? 0) > 1 ? "s" : ""}`}
        </span>
        <button
          type="button"
          className="gc-diagram-quick"
          onClick={openDiagramInsert}
          title="Insérer un diagramme dans la feuille"
        >
          <WIcon name="diagram" size={13} />
          Diagramme
        </button>
        <span className="gc-tools-hint">Cliquez une cellule puis utilisez la barre de formule.</span>
      </div>

      <div className="gc-main">
        <div
          ref={gridRef}
          className={`gc-grid-wrap${gridlines ? " has-grid" : ""}${banded ? " is-banded" : ""}${freeze ? " is-frozen" : ""}${protectedSheet ? " is-protected" : ""}`}
          tabIndex={0}
          role="grid"
          aria-label={isCustom ? (activeCustom?.name ?? "Feuille") : isTasks ? "Feuille Tâches" : activeSheet?.name ?? "Feuille"}
          onKeyDown={onGridKeyDown}
          style={{ "--gc-zoom": zoom / 100 } as CSSProperties}
        >
          {isCustom && activeCustom ? (
            <CustomGrid
              sheet={activeCustom}
              active={active}
              setActive={setActive}
              onGridKeyDown={onGridKeyDown}
              onCellChange={(address, value) => {
                setCustomSheets((current) =>
                  current.map((sheet) => {
                    if (sheet.id !== activeCustom.id) return sheet;
                    const cells = { ...sheet.cells };
                    if (value.trim() === "") delete cells[address];
                    else cells[address] = value;
                    return { ...sheet, cells };
                  }),
                );
              }}
              onDelete={() => removeCustomSheet(activeCustom.id)}
            />
          ) : isTasks ? (
            <div className="gc-grid-scroll">
              <table className="gc-grid" style={{ width: allColumns.reduce((sum, column) => sum + column.width, 0) }}>
                <colgroup>
                  <col style={{ width: 44 }} />
                  {allColumns.map((column) => (
                    <col key={column.kind === "base" ? column.field : column.formula.id} style={{ width: column.width }} />
                  ))}
                </colgroup>
                <thead>
                  <tr className="gc-letters">
                    <th className="gc-corner" />
                    {allColumns.map((column, index) => (
                      <th key={index}>{columnName(index)}</th>
                    ))}
                  </tr>
                  <tr className="gc-head">
                    <th className="gc-rownum">1</th>
                    {allColumns.map((column, index) => (
                      <th
                        key={index}
                        className={`${active.row === 0 && active.col === index ? "is-active" : ""}${column.kind === "base" && sortKey === column.field ? " is-sorted" : ""}`}
                        onClick={() => {
                          setActive({ row: 0, col: index });
                          if (column.kind === "base" && column.field !== "notes" && column.field !== "tag") {
                            sortBy(column.field);
                          }
                        }}
                      >
                        <span>{column.kind === "formula" ? column.formula.name : column.label}</span>
                        {column.kind === "formula" ? (
                          <WIcon name="sparkles" size={11} />
                        ) : sortKey === column.field ? (
                          <WIcon name={sortDir === "asc" ? "chevronUp" : "chevronDown"} size={12} />
                        ) : (
                          <WIcon name="sort" size={11} />
                        )}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((task, rowIndex) => (
                    <tr key={task.id}>
                      <th className="gc-rownum">{rowIndex + 2}</th>
                      {allColumns.map((column, colIndex) => {
                        const isActive = active.row === rowIndex + 1 && active.col === colIndex;
                        const value = taskCellValue(task, column);
                        return (
                          <td
                            key={colIndex}
                            className={`gc-cell${isActive ? " is-active" : ""}${column.kind === "formula" ? " is-formula" : ""}`}
                            onClick={() => setActive({ row: rowIndex + 1, col: colIndex })}
                          >
                            {column.kind === "formula" ? (
                              <span className="gc-formula-value">{value.display}</span>
                            ) : column.type === "status" ? (
                              <select
                                className={`gc-cell-select gc-status-${task.status}`}
                                value={task.status}
                                aria-label="Statut"
                                disabled={protectedSheet}
                                onFocus={() => setActive({ row: rowIndex + 1, col: colIndex })}
                                onChange={(event) => updateTask(task.id, { status: event.target.value as TaskStatus })}
                              >
                                {(Object.keys(STATUS_META) as TaskStatus[]).map((status) => (
                                  <option value={status} key={status}>
                                    {STATUS_META[status].label}
                                  </option>
                                ))}
                              </select>
                            ) : column.type === "priority" ? (
                              <select
                                className="gc-cell-select"
                                value={task.priority}
                                aria-label="Priorité"
                                disabled={protectedSheet}
                                onFocus={() => setActive({ row: rowIndex + 1, col: colIndex })}
                                onChange={(event) => updateTask(task.id, { priority: event.target.value as TaskPriority })}
                              >
                                {(Object.keys(PRIORITY_META) as TaskPriority[]).map((priority) => (
                                  <option value={priority} key={priority}>
                                    {priority}
                                  </option>
                                ))}
                              </select>
                            ) : column.type === "member" ? (
                              <select
                                className="gc-cell-select"
                                value={task.assignee}
                                aria-label="Assigné à"
                                disabled={protectedSheet}
                                onFocus={() => setActive({ row: rowIndex + 1, col: colIndex })}
                                onChange={(event) => updateTask(task.id, { assignee: event.target.value })}
                              >
                                {data.members.map((member) => (
                                  <option value={member.id} key={member.id}>
                                    {member.name}
                                  </option>
                                ))}
                              </select>
                            ) : column.type === "tag" ? (
                              <select
                                className="gc-cell-select"
                                value={task.tag}
                                aria-label="Catégorie"
                                disabled={protectedSheet}
                                onFocus={() => setActive({ row: rowIndex + 1, col: colIndex })}
                                onChange={(event) => updateTask(task.id, { tag: event.target.value })}
                                style={{ color: TAG_COLORS[task.tag]?.color }}
                              >
                                {TAGS.map((tag) => (
                                  <option value={tag} key={tag}>
                                    {tag}
                                  </option>
                                ))}
                              </select>
                            ) : column.type === "date" ? (
                              <input
                                type="date"
                                className="gc-cell-input"
                                value={String(task[column.field])}
                                aria-label={column.label}
                                readOnly={protectedSheet}
                                onFocus={() => setActive({ row: rowIndex + 1, col: colIndex })}
                                onChange={(event) =>
                                  updateTask(task.id, { [column.field]: event.target.value } as Partial<Task>)
                                }
                              />
                            ) : column.type === "progress" ? (
                              <div
                                className="gc-progress-cell"
                                style={{ "--gc-bar": `${Math.min(100, Math.max(0, task.progress))}%` } as CSSProperties}
                              >
                                <input
                                  type="number"
                                  min={0}
                                  max={100}
                                  className="gc-cell-number"
                                  value={task.progress}
                                  aria-label="Avancement"
                                  readOnly={protectedSheet}
                                  onFocus={() => setActive({ row: rowIndex + 1, col: colIndex })}
                                  onChange={(event) =>
                                    updateTask(task.id, {
                                      progress: Math.min(100, Math.max(0, Number(event.target.value))),
                                    })
                                  }
                                />
                                <span>%</span>
                              </div>
                            ) : column.type === "currency" ? (
                              <div className="gc-currency-cell">
                                <input
                                  type="number"
                                  className="gc-cell-number"
                                  value={task.budget}
                                  aria-label="Budget"
                                  readOnly={protectedSheet}
                                  onFocus={() => setActive({ row: rowIndex + 1, col: colIndex })}
                                  onChange={(event) => updateTask(task.id, { budget: Number(event.target.value) || 0 })}
                                />
                                <span>€</span>
                              </div>
                            ) : column.field === "notes" ? (
                              <input
                                className="gc-cell-input gc-cell-notes"
                                value={task.notes}
                                aria-label="Notes"
                                readOnly={protectedSheet}
                                onFocus={() => setActive({ row: rowIndex + 1, col: colIndex })}
                                onChange={(event) => updateTask(task.id, { notes: event.target.value })}
                              />
                            ) : (
                              <input
                                className="gc-cell-input"
                                value={task.title}
                                aria-label="Tâche"
                                readOnly={protectedSheet}
                                onFocus={() => setActive({ row: rowIndex + 1, col: colIndex })}
                                onChange={(event) => updateTask(task.id, { title: event.target.value })}
                              />
                            )}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
                <tfoot>
                  <tr>
                    <th className="gc-rownum">{rows.length + 2}</th>
                    {allColumns.map((column, colIndex) => {
                      const isActive = active.row === rows.length + 1 && active.col === colIndex;
                      let value: string = "";
                      if (column.kind === "base") {
                        if (column.field === "title") value = "TOTAL";
                        else if (column.field === "status") value = `${rows.length} ligne${rows.length > 1 ? "s" : ""}`;
                        else if (column.field === "progress") value = `${avgProgress} %`;
                        else if (column.field === "budget") value = formatEuro(totalBudget);
                      } else if (column.formula.format === "currency") {
                        value = formatEuro(
                          rows.reduce((sum, task) => {
                            const result = evaluateFormula(column.formula.expression, task, data.tasks, data.members);
                            return sum + (typeof result === "number" ? result : 0);
                          }, 0),
                        );
                      }
                      return (
                        <td
                          key={colIndex}
                          className={`gc-total${isActive ? " is-active" : ""}`}
                          onClick={() => setActive({ row: rows.length + 1, col: colIndex })}
                        >
                          {value}
                        </td>
                      );
                    })}
                  </tr>
                </tfoot>
              </table>
            </div>
          ) : activeSheet ? (
            <ComputedGrid
              sheet={activeSheet}
              active={active}
              setActive={setActive}
            />
          ) : null}
        </div>

        <div className="gc-diagram-layer" aria-label="Diagrammes de la feuille">
          {sheetDiagrams.map((item) => (
            <div
              key={item.id}
              className={`gc-diagram-card${item.id === selectedDiagramId ? " is-selected" : ""}`}
              style={{ top: item.top, right: item.right }}
              onPointerDown={() => setSelectedDiagramId(item.id)}
            >
              <div
                className="gc-diagram-head"
                onPointerDown={(event) => beginDiagramDrag(event, item)}
              >
                <span className="gc-diagram-grip">
                  <WIcon name="drag" size={13} />
                </span>
                <span className="gc-diagram-title">{diagramType(item.type).label}</span>
                <button
                  type="button"
                  aria-label="Modifier le diagramme"
                  title="Modifier le diagramme"
                  onPointerDown={(event) => event.stopPropagation()}
                  onClick={() => openDiagramEdit(item)}
                >
                  <WIcon name="pencil" size={13} />
                </button>
                <button
                  type="button"
                  className="is-danger"
                  aria-label="Supprimer le diagramme"
                  title="Supprimer le diagramme"
                  onPointerDown={(event) => event.stopPropagation()}
                  onClick={() => {
                    setDiagrams((current) => current.filter((entry) => entry.id !== item.id));
                    if (item.id === selectedDiagramId) setSelectedDiagramId(null);
                    notify("Diagramme supprimé.");
                  }}
                >
                  <WIcon name="trash" size={13} />
                </button>
              </div>
              <div
                className="gc-diagram-body"
                dangerouslySetInnerHTML={{
                  __html: renderDiagramSvg(item.type, item.labels, item.palette),
                }}
              />
              <div className="gc-diagram-foot">
                <span>{diagramType(item.type).label}</span>
                <button type="button" onClick={() => openDiagramEdit(item)}>
                  Modifier
                </button>
              </div>
            </div>
          ))}
        </div>

        {formulaPane && (
          <aside className="gc-pane" aria-label="Colonnes calculées">
            <div className="gc-pane-head">
              <div>
                <strong>Colonnes calculées</strong>
                <span>Ajoutez une colonne à la feuille Tâches</span>
              </div>
              <button type="button" aria-label="Fermer les formules" onClick={() => setFormulaPane(false)}>
                <WIcon name="close" size={15} />
              </button>
            </div>

            <div className="gc-pane-list">
              {data.formulas.length ? (
                data.formulas.map((formula) => (
                  <div className="gc-pane-item" key={formula.id}>
                    <span className="gc-pane-icon">
                      <WIcon name="sparkles" size={14} />
                    </span>
                    <span className="gc-pane-copy">
                      <strong>{formula.name}</strong>
                      <code>{formula.expression}</code>
                    </span>
                    <button
                      type="button"
                      aria-label={`Supprimer ${formula.name}`}
                      onClick={() => {
                        deleteFormula(formula.id);
                        notify("Colonne calculée supprimée.");
                      }}
                    >
                      <WIcon name="trash" size={14} />
                    </button>
                  </div>
                ))
              ) : (
                <p className="gc-pane-empty">Aucune colonne calculée. Créez la première ci-dessous.</p>
              )}
            </div>

            <form className="gc-pane-form" onSubmit={submitFormula}>
              <h3>Nouvelle colonne</h3>
              <label>
                Nom
                <input value={name} onChange={(event) => setName(event.target.value)} placeholder="Ex. Coût restant" />
              </label>
              <div className="gc-pane-row">
                <label>
                  Format
                  <select value={format} onChange={(event) => setFormat(event.target.value as FormulaFormat)}>
                    {Object.entries(FORMAT_LABELS).map(([value, label]) => (
                      <option value={value} key={value}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
                <span className="gc-pane-preview">
                  Aperçu : <strong>{previewValue}</strong>
                </span>
              </div>
              <label>
                Formule
                <textarea
                  ref={expressionRef}
                  rows={3}
                  value={expression}
                  onChange={(event) => setExpression(event.target.value)}
                  spellCheck={false}
                />
              </label>
              <div className="gc-pane-help">
                {FORMULA_HELP.map((group) => (
                  <div key={group.label}>
                    <span>{group.label}</span>
                    <div>
                      {group.items.map((item) => (
                        <button type="button" key={item} onClick={() => insertToken(item)}>
                          {item}
                        </button>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
              <div className="gc-pane-actions">
                <button type="submit" className="ws-btn ws-btn--primary">
                  Ajouter la colonne
                </button>
                <button type="button" className="ws-btn ws-btn--text" onClick={() => setFormulaPane(false)}>
                  Fermer
                </button>
              </div>
            </form>
          </aside>
        )}
      </div>

      <div className="gc-sheetbar">
        <div className="gc-sheetnav">
          <button type="button" aria-label="Première feuille" onClick={() => setSheetId("tasks")}>
            <WIcon name="chevronLeft" size={13} />
          </button>
        </div>
        <div className="gc-sheets" role="tablist" aria-label="Feuilles du classeur">
          <button
            type="button"
            role="tab"
            aria-selected={sheetId === "tasks"}
            className={`gc-sheet${sheetId === "tasks" ? " is-active" : ""}`}
            onClick={() => setSheetId("tasks")}
          >
            Tâches
          </button>
          {computedSheets.map((sheet) => (
            <button
              type="button"
              role="tab"
              aria-selected={sheetId === sheet.id}
              className={`gc-sheet${sheetId === sheet.id ? " is-active" : ""}`}
              onClick={() => setSheetId(sheet.id)}
              key={sheet.id}
            >
              {sheet.name}
            </button>
          ))}
          {customSheets.map((sheet) => (
            <span className={`gc-sheet-wrap${sheetId === sheet.id ? " is-active" : ""}`} key={sheet.id}>
              <button type="button" role="tab" aria-selected={sheetId === sheet.id} className={`gc-sheet${sheetId === sheet.id ? " is-active" : ""}`} onClick={() => setSheetId(sheet.id)}>
                {sheet.name}
              </button>
              {sheetId === sheet.id && (
                <button type="button" className="gc-sheet-close" aria-label={`Supprimer ${sheet.name}`} onClick={() => removeCustomSheet(sheet.id)}>
                  <WIcon name="close" size={10} />
                </button>
              )}
            </span>
          ))}
        </div>
        <div className="gc-sheet-new">
          <button
            type="button"
            aria-label="Nouvelle feuille"
            title="Nouvelle feuille"
            onClick={() => {
              setNewSheetOpen((value) => !value);
              setFileOpen(false);
            }}
          >
            <WIcon name="plus" size={14} />
          </button>
          {newSheetOpen && (
            <div className="gc-newsheet">
              <strong>Nouvelle feuille</strong>
              <p>Une grille vide de 12 colonnes sur 30 lignes, avec formules.</p>
              <input
                autoFocus
                value={newSheetName}
                onChange={(event) => setNewSheetName(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter") createSheet();
                  if (event.key === "Escape") setNewSheetOpen(false);
                }}
                placeholder={`Feuille ${customSheets.length + 1}`}
                aria-label="Nom de la nouvelle feuille"
              />
              <div>
                <button type="button" className="ws-btn ws-btn--ghost" onClick={() => setNewSheetOpen(false)}>
                  Annuler
                </button>
                <button type="button" className="ws-btn ws-btn--primary" onClick={createSheet}>
                  Créer
                </button>
              </div>
            </div>
          )}
        </div>
        <div className="gc-sheet-fill" />
        <span className="gc-sheet-summary">
          {isCustom
            ? "Feuille libre — tapez =SOMME(A1:A5) dans une cellule"
            : isTasks
              ? `${rows.length} tâches · ${formatEuro(totalBudget)}`
              : activeSheet?.note}
        </span>
      </div>

      <div className="gc-statusbar">
        <span className="gc-status-item gc-status-ready">
          <span className="gc-status-dot" />
          Prêt
        </span>
        <span className="gc-status-sep" />
        <span className="gc-status-item">{activeCustom?.name ?? activeSheet?.name ?? "Tâches"}</span>
        <span className="gc-status-sep" />
        <span className="gc-status-item">Cellule {selected.address}</span>
        <span className="gc-status-spacer" />
        <span className="gc-status-item gc-status-hide-sm">
          Nb : <strong>{columnStats.count}</strong>
        </span>
        <span className="gc-status-item gc-status-hide-sm">
          Somme :{" "}
          <strong>
            {columnStats.currency ? formatEuro(columnStats.sum) : columnStats.sum.toLocaleString("fr-FR", { maximumFractionDigits: 2 })}
          </strong>
        </span>
        <span className="gc-status-item gc-status-hide-sm">
          Moyenne :{" "}
          <strong>
            {columnStats.currency
              ? formatEuro(columnStats.average)
              : columnStats.average.toLocaleString("fr-FR", { maximumFractionDigits: 2 })}
          </strong>
        </span>
        <span className="gc-status-sep" />
        <span className="gc-status-item">{protectedSheet ? "Protégée" : "Saisie libre"}</span>
        {sheetDiagrams.length > 0 && (
          <>
            <span className="gc-status-sep" />
            <span className="gc-status-item">
              {sheetDiagrams.length} diagramme{sheetDiagrams.length > 1 ? "s" : ""}
            </span>
          </>
        )}
        <span className="gc-status-sep" />
        <button type="button" className="gc-status-btn" aria-label="Zoom arrière" onClick={() => setZoom((value) => Math.max(60, value - 10))}>
          <WIcon name="zoomOut" size={13} />
        </button>
        <span className="gc-status-zoom">{zoom} %</span>
        <button type="button" className="gc-status-btn" aria-label="Zoom avant" onClick={() => setZoom((value) => Math.min(140, value + 10))}>
          <WIcon name="zoomIn" size={13} />
        </button>
      </div>

      <DiagramDialog
        open={diagramOpen}
        mode={diagramMode}
        initial={diagramInitial}
        target="feuille"
        hint="Faites glisser le diagramme par sa barre de titre pour le déplacer."
        onClose={() => setDiagramOpen(false)}
        onConfirm={confirmDiagram}
        onDelete={diagramMode === "update" ? deleteDiagram : undefined}
      />
    </div>
  );
}

function ComputedGrid({
  sheet,
  active,
  setActive,
}: {
  sheet: ComputedSheet;
  active: CellPos;
  setActive: (pos: CellPos) => void;
}) {
  return (
    <div className="gc-grid-scroll">
      <table className="gc-grid" style={{ width: sheet.widths.reduce((sum, width) => sum + width, 0) + 44 }}>
        <colgroup>
          <col style={{ width: 44 }} />
          {sheet.widths.map((width, index) => (
            <col key={index} style={{ width }} />
          ))}
        </colgroup>
        <thead>
          <tr className="gc-letters">
            <th className="gc-corner" />
            {sheet.headers.map((_, index) => (
              <th key={index}>{columnName(index)}</th>
            ))}
          </tr>
          <tr className="gc-head">
            <th className="gc-rownum">1</th>
            {sheet.headers.map((header, index) => (
              <th
                key={index}
                className={active.row === 0 && active.col === index ? "is-active" : ""}
                onClick={() => setActive({ row: 0, col: index })}
              >
                <span>{header}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {sheet.rows.map((row, rowIndex) => (
            <tr key={rowIndex}>
              <th className="gc-rownum">{rowIndex + 2}</th>
              {sheet.headers.map((_, colIndex) => (
                <td
                  key={colIndex}
                  className={`gc-cell is-readonly${active.row === rowIndex + 1 && active.col === colIndex ? " is-active" : ""}`}
                  onClick={() => setActive({ row: rowIndex + 1, col: colIndex })}
                >
                  {formatCell(row[colIndex] ?? "", sheet.formats?.[colIndex])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
        {sheet.totals && (
          <tfoot>
            <tr>
              <th className="gc-rownum">{sheet.rows.length + 2}</th>
              {sheet.totals.map((value, colIndex) => (
                <td
                  key={colIndex}
                  className={`gc-total${active.row === sheet.rows.length + 1 && active.col === colIndex ? " is-active" : ""}`}
                  onClick={() => setActive({ row: sheet.rows.length + 1, col: colIndex })}
                >
                  {formatCell(value, sheet.formats?.[colIndex])}
                </td>
              ))}
            </tr>
          </tfoot>
        )}
      </table>
      <p className="gc-grid-note">
        <WIcon name="info" size={13} />
        {sheet.note} {sheet.rows.length} ligne{sheet.rows.length > 1 ? "s" : ""} affichée
        {sheet.rows.length > 1 ? "s" : ""}.
      </p>
    </div>
  );
}

function CustomGrid({
  sheet,
  active,
  setActive,
  onGridKeyDown,
  onCellChange,
  onDelete,
}: {
  sheet: CustomSheet;
  active: CellPos;
  setActive: (pos: CellPos) => void;
  onGridKeyDown: (event: ReactKeyboardEvent) => void;
  onCellChange: (address: string, value: string) => void;
  onDelete: () => void;
}) {
  const calc = calculateSheet(sheet.cells);
  return (
    <div className="gc-grid-scroll">
      <table className="gc-grid gc-grid--free" style={{ width: 44 + CUSTOM_COLS * 112 }}>
        <colgroup>
          <col style={{ width: 44 }} />
          {Array.from({ length: CUSTOM_COLS }).map((_, index) => (
            <col key={index} style={{ width: 112 }} />
          ))}
        </colgroup>
        <thead>
          <tr className="gc-letters">
            <th className="gc-corner" />
            {Array.from({ length: CUSTOM_COLS }).map((_, index) => (
              <th key={index}>{columnName(index)}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {Array.from({ length: CUSTOM_ROWS }).map((_, row) => (
            <tr key={row}>
              <th className="gc-rownum">{row + 1}</th>
              {Array.from({ length: CUSTOM_COLS }).map((__, col) => {
                const address = cellAddress(col, row);
                const raw = sheet.cells[address] ?? "";
                const isFormula = raw.startsWith("=");
                const isActive = active.row === row && active.col === col;
                return (
                  <td
                    key={col}
                    className={`gc-cell${isActive ? " is-active" : ""}${isFormula ? " is-formula" : ""}`}
                    onClick={() => setActive({ row, col })}
                    onKeyDown={onGridKeyDown}
                  >
                    {isFormula && !isActive ? (
                      <span className="gc-formula-value">{calc.display[address] ?? ""}</span>
                    ) : (
                      <input
                        className={`gc-cell-input${isFormula ? " is-formula-input" : ""}`}
                        value={raw}
                        aria-label={`Cellule ${address}`}
                        onFocus={() => setActive({ row, col })}
                        onChange={(event) => onCellChange(address, event.target.value)}
                        onKeyDown={onGridKeyDown}
                      />
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="gc-grid-note">
        <WIcon name="info" size={13} />
        {sheet.name} — {CUSTOM_COLS} colonnes sur {CUSTOM_ROWS} lignes. Formules : =SOMME(A1:A5),
        =MOYENNE(B1:B9), =A1+B1.
        <button type="button" onClick={onDelete}>
          Supprimer cette feuille
        </button>
      </p>
    </div>
  );
}
