import {
  DEFAULT_MEMBERS,
  STATUS_META,
  daysBetween,
  formatEuro,
  memberById,
  type FormulaField,
  type Member,
  type Task,
} from "./workspace-data";

type Value = number | string | boolean | null;

interface EvalContext {
  task: Task;
  tasks: Task[];
  members: Member[];
}

function fieldValue(task: Task, name: string, members: Member[]): Value {
  const key = name.trim().toLowerCase();
  switch (key) {
    case "nom":
    case "tâche":
    case "tache":
    case "titre":
      return task.title;
    case "statut":
      return STATUS_META[task.status].label;
    case "priorité":
    case "priorite":
      return task.priority;
    case "assigné":
    case "assigne":
    case "assigné à":
      return memberById(task.assignee, members).name;
    case "tag":
    case "étiquette":
    case "etiquette":
      return task.tag;
    case "début":
    case "debut":
      return task.start;
    case "fin":
      return task.end;
    case "avancement":
      return task.progress;
    case "budget":
      return task.budget;
    case "durée":
    case "duree":
      return daysBetween(task.start, task.end) + 1;
    case "notes":
      return task.notes;
    default:
      return null;
  }
}

class Parser {
  private pos = 0;
  constructor(
    private tokens: Token[],
    private ctx: EvalContext,
  ) {}

  parse(): Value {
    const value = this.or();
    if (this.peek().type !== "eof") {
      throw new Error("Unexpected token");
    }
    return value;
  }

  private peek(): Token {
    return this.tokens[this.pos] ?? { type: "eof", value: "" };
  }

  private next(): Token {
    return this.tokens[this.pos++] ?? { type: "eof", value: "" };
  }

  private match(...values: string[]): boolean {
    const token = this.peek();
    if (token.type === "op" && values.includes(token.value)) {
      this.pos++;
      return true;
    }
    return false;
  }

  private or(): Value {
    let left = this.and();
    while (this.match("||")) {
      const right = this.and();
      left = Boolean(left) || Boolean(right);
    }
    return left;
  }

  private and(): Value {
    let left = this.equality();
    while (this.match("&&")) {
      const right = this.equality();
      left = Boolean(left) && Boolean(right);
    }
    return left;
  }

  private equality(): Value {
    let left = this.comparison();
    while (this.peek().type === "op" && ["==", "!="].includes(this.peek().value)) {
      const op = this.next().value;
      const right = this.comparison();
      left = op === "==" ? left === right : left !== right;
    }
    return left;
  }

  private comparison(): Value {
    let left = this.additive();
    while (this.peek().type === "op" && ["<", ">", "<=", ">="].includes(this.peek().value)) {
      const op = this.next().value;
      const right = this.additive();
      if (op === "<") left = (left as number) < (right as number);
      else if (op === ">") left = (left as number) > (right as number);
      else if (op === "<=") left = (left as number) <= (right as number);
      else left = (left as number) >= (right as number);
    }
    return left;
  }

  private additive(): Value {
    let left = this.multiplicative();
    while (this.peek().type === "op" && ["+", "-"].includes(this.peek().value)) {
      const op = this.next().value;
      const right = this.multiplicative();
      if (op === "+") {
        if (typeof left === "string" || typeof right === "string") {
          left = `${left ?? ""}${right ?? ""}`;
        } else {
          left = Number(left) + Number(right);
        }
      } else {
        left = Number(left) - Number(right);
      }
    }
    return left;
  }

  private multiplicative(): Value {
    let left = this.unary();
    while (this.peek().type === "op" && ["*", "/", "%"].includes(this.peek().value)) {
      const op = this.next().value;
      const right = this.unary();
      if (op === "*") left = Number(left) * Number(right);
      else if (op === "/") left = Number(left) / Number(right);
      else left = Number(left) % Number(right);
    }
    return left;
  }

  private unary(): Value {
    if (this.match("!")) return !Boolean(this.unary());
    if (this.match("-")) return -Number(this.unary());
    if (this.match("+")) return Number(this.unary());
    return this.primary();
  }

  private primary(): Value {
    const token = this.peek();
    if (token.type === "number") {
      this.next();
      return Number(token.value);
    }
    if (token.type === "string") {
      this.next();
      return token.value;
    }
    if (token.type === "field") {
      this.next();
      return fieldValue(this.ctx.task, token.value, this.ctx.members);
    }
    if (token.type === "identifier") {
      this.next();
      const name = token.value.toUpperCase();
      if (name === "TRUE") return true;
      if (name === "FALSE") return false;
      if (name === "TODAY") return new Date().toISOString().slice(0, 10);
      if (this.peek().type === "op" && this.peek().value === "(") {
        this.next();
        const args: Value[] = [];
        if (!(this.peek().type === "op" && this.peek().value === ")")) {
          args.push(this.or());
          while (this.match(",")) args.push(this.or());
        }
        if (!this.match(")")) throw new Error("Missing )");
        return this.call(name, args);
      }
      // Bare field names such as Budget or Avancement are accepted too.
      const bare = fieldValue(this.ctx.task, token.value, this.ctx.members);
      return bare !== null ? bare : token.value;
    }
    if (this.match("(")) {
      const value = this.or();
      if (!this.match(")")) throw new Error("Missing )");
      return value;
    }
    throw new Error(`Unexpected ${token.value || token.type}`);
  }

  private call(name: string, args: Value[]): Value {
    switch (name) {
      case "IF":
        return Boolean(args[0]) ? args[1] ?? "" : args[2] ?? "";
      case "AND":
        return args.every((value) => Boolean(value));
      case "OR":
        return args.some((value) => Boolean(value));
      case "NOT":
        return !Boolean(args[0]);
      case "ROUND": {
        const digits = args[1] === undefined ? 0 : Number(args[1]);
        const factor = 10 ** digits;
        return Math.round(Number(args[0]) * factor) / factor;
      }
      case "ABS":
        return Math.abs(Number(args[0]));
      case "MIN":
        return Math.min(...args.map(Number));
      case "MAX":
        return Math.max(...args.map(Number));
      case "CONCAT":
        return args.map((value) => (value === null ? "" : String(value))).join("");
      case "UPPER":
        return String(args[0] ?? "").toUpperCase();
      case "LOWER":
        return String(args[0] ?? "").toLowerCase();
      case "LEN":
        return String(args[0] ?? "").length;
      case "DAYS":
        return daysBetween(String(args[0]), String(args[1]));
      case "BLANK":
        return "";
      default:
        throw new Error(`Unknown function ${name}`);
    }
  }
}

type Token = { type: "number" | "string" | "field" | "identifier" | "op" | "eof"; value: string };

function expandAggregates(expression: string, ctx: EvalContext): string {
  return expression.replace(
    /(SUM|AVERAGE|MIN|MAX|COUNT)\(\s*\{([^}]+)\}\s*\)/gi,
    (_match, fnRaw: string, fieldName: string) => {
      const fn = fnRaw.toUpperCase();
      const raw = ctx.tasks
        .map((task) => fieldValue(task, fieldName, ctx.members))
        .filter((value) => value !== null && value !== "");
      if (fn === "COUNT") return `(${raw.length})`;
      const values = raw
        .map((value) => Number(value))
        .filter((value) => !Number.isNaN(value));
      let result = 0;
      if (fn === "SUM") result = values.reduce((sum, value) => sum + value, 0);
      else if (fn === "AVERAGE") result = values.length ? values.reduce((a, b) => a + b, 0) / values.length : 0;
      else if (fn === "MIN") result = values.length ? Math.min(...values) : 0;
      else if (fn === "MAX") result = values.length ? Math.max(...values) : 0;
      return `(${result})`;
    },
  );
}

function tokenize(input: string): Token[] {
  const tokens: Token[] = [];
  let index = 0;
  while (index < input.length) {
    const char = input[index];
    if (/\s/.test(char)) {
      index++;
      continue;
    }
    if (/[0-9]/.test(char) || (char === "." && /[0-9]/.test(input[index + 1] ?? ""))) {
      let number = "";
      while (index < input.length && /[0-9.]/.test(input[index])) number += input[index++];
      tokens.push({ type: "number", value: number });
      continue;
    }
    if (char === '"' || char === "'") {
      const quote = char;
      index++;
      let value = "";
      while (index < input.length && input[index] !== quote) {
        if (input[index] === "\\" && index + 1 < input.length) {
          index++;
        }
        value += input[index++];
      }
      index++;
      tokens.push({ type: "string", value });
      continue;
    }
    if (char === "{") {
      index++;
      let name = "";
      while (index < input.length && input[index] !== "}") name += input[index++];
      index++;
      tokens.push({ type: "field", value: name });
      continue;
    }
    if (/[A-Za-zÀ-ÖØ-öø-ÿ_]/.test(char)) {
      let name = "";
      while (index < input.length && /[A-Za-zÀ-ÖØ-öø-ÿ0-9_ ]/.test(input[index])) {
        // Only allow spaces inside known field names? Keep it simple: no spaces.
        if (input[index] === " ") break;
        name += input[index++];
      }
      tokens.push({ type: "identifier", value: name });
      continue;
    }
    const two = input.slice(index, index + 2);
    if (["<=", ">=", "==", "!=", "&&", "||"].includes(two)) {
      tokens.push({ type: "op", value: two });
      index += 2;
      continue;
    }
    if (char === "=") {
      tokens.push({ type: "op", value: "==" });
      index++;
      continue;
    }
    if ("+-*/%<>()!,".includes(char)) {
      tokens.push({ type: "op", value: char });
      index++;
      continue;
    }
    if (char === "&") {
      tokens.push({ type: "op", value: "+" });
      index++;
      continue;
    }
    index++;
  }
  tokens.push({ type: "eof", value: "" });
  return tokens;
}

export function evaluateFormula(
  expression: string,
  task: Task,
  tasks: Task[],
  members: Member[] = DEFAULT_MEMBERS,
): Value | string {
  try {
    const expanded = expandAggregates(expression, { task, tasks, members });
    const parser = new Parser(tokenize(expanded), { task, tasks, members });
    return parser.parse();
  } catch {
    return "#ERREUR";
  }
}

export function formatFormulaValue(value: Value | string, formula: FormulaField): string {
  if (value === "#ERREUR") return "#ERREUR";
  if (value === null || value === undefined) return "—";
  if (formula.format === "currency") {
    return formatEuro(Number(value) || 0);
  }
  if (formula.format === "percent") {
    return `${new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 0 }).format(Number(value) || 0)} %`;
  }
  if (formula.format === "number") {
    return new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 2 }).format(Number(value) || 0);
  }
  if (typeof value === "boolean") return value ? "Oui" : "Non";
  return String(value);
}

export const FORMULA_HELP = [
  { label: "Champs", items: ["{Nom}", "{Statut}", "{Priorité}", "{Assigné}", "{Tag}", "{Début}", "{Fin}", "{Avancement}", "{Budget}", "{Durée}"] },
  { label: "Calculs", items: ["SUM({Budget})", "AVERAGE({Avancement})", "MIN({Budget})", "MAX({Budget})", "COUNT({Nom})"] },
  { label: "Fonctions", items: ["IF(condition, oui, non)", "ROUND(nombre, décimales)", "AND(a, b)", "OR(a, b)", "CONCAT(texte, texte)", "DAYS({Début}, {Fin})"] },
];
