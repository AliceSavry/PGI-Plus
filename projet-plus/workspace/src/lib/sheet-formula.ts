/**
 * A small spreadsheet formula evaluator for the free-form GridCraft sheets.
 * It supports cell references, ranges and the everyday aggregate functions,
 * without ever calling eval() on user input.
 */

export type CellMap = Record<string, string>;

export function columnName(index: number): string {
  let name = "";
  let value = index;
  while (value >= 0) {
    name = String.fromCharCode(65 + (value % 26)) + name;
    value = Math.floor(value / 26) - 1;
  }
  return name;
}

export function cellAddress(col: number, row: number): string {
  return `${columnName(col)}${row + 1}`;
}

function parseAddress(address: string): { col: number; row: number } | null {
  const match = /^([A-Z]+)(\d+)$/.exec(address.toUpperCase());
  if (!match) return null;
  let col = 0;
  for (const char of match[1]) col = col * 26 + (char.charCodeAt(0) - 64);
  const row = Number(match[2]) - 1;
  if (row < 0) return null;
  return { col: col - 1, row };
}

function formatNumber(value: number): string {
  if (!Number.isFinite(value)) return "#ERREUR";
  return new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 2 }).format(value);
}

/** Values used inside a formula: a scalar or a rectangular range of scalars. */
type FormulaValue = number | string | (number | string)[];

class FormulaParser {
  private index = 0;
  private readonly tokens: string[];

  constructor(
    private readonly source: string,
    private readonly resolve: (address: string) => FormulaValue,
  ) {
    this.tokens = this.tokenize(source);
  }

  private tokenize(text: string): string[] {
    const tokens: string[] = [];
    let index = 0;
    while (index < text.length) {
      const char = text[index];
      if (/\s/.test(char)) {
        index += 1;
        continue;
      }
      if (/[0-9]/.test(char) || (char === "." && /[0-9]/.test(text[index + 1] ?? ""))) {
        let number = "";
        while (index < text.length && /[0-9.,]/.test(text[index])) {
          number += text[index];
          index += 1;
        }
        tokens.push(number.replace(",", "."));
        continue;
      }
      if (/[A-Za-zÀ-ÿ]/.test(char)) {
        let name = "";
        while (index < text.length && /[A-Za-zÀ-ÿ0-9_.]/.test(text[index])) {
          name += text[index];
          index += 1;
        }
        tokens.push(name.toUpperCase());
        continue;
      }
      if ("+-*/^(),:%".includes(char)) {
        tokens.push(char);
        index += 1;
        continue;
      }
      throw new Error(`Caractère inattendu : ${char}`);
    }
    return tokens;
  }

  parse(): FormulaValue {
    const value = this.expression();
    if (this.index < this.tokens.length) throw new Error("Formule incomplète");
    return value;
  }

  private peek(): string | undefined {
    return this.tokens[this.index];
  }

  private take(): string {
    const token = this.tokens[this.index];
    this.index += 1;
    return token;
  }

  private expression(): FormulaValue {
    let value = this.term();
    while (this.peek() === "+" || this.peek() === "-") {
      const operator = this.take();
      const right = this.term();
      value = apply(operator, value, right);
    }
    return value;
  }

  private term(): FormulaValue {
    let value = this.power();
    while (this.peek() === "*" || this.peek() === "/") {
      const operator = this.take();
      const right = this.power();
      value = apply(operator, value, right);
    }
    return value;
  }

  private power(): FormulaValue {
    let value = this.unary();
    if (this.peek() === "^") {
      this.take();
      value = Math.pow(toNumber(value), toNumber(this.power()));
    }
    return value;
  }

  private unary(): FormulaValue {
    if (this.peek() === "-") {
      this.take();
      return -toNumber(this.unary());
    }
    if (this.peek() === "+") {
      this.take();
      return this.unary();
    }
    return this.primary();
  }

  private primary(): FormulaValue {
    const token = this.peek();
    if (token === undefined) throw new Error("Formule incomplète");
    if (token === "(") {
      this.take();
      const value = this.expression();
      if (this.take() !== ")") throw new Error("Parenthèse fermante manquante");
      return value;
    }
    if (/^\d+(?:\.\d+)?$/.test(token)) {
      this.take();
      return Number(token);
    }
    if (/^[A-Z]+\d+$/.test(token)) {
      this.take();
      if (this.peek() === ":") {
        this.take();
        const end = this.take();
        return this.range(token, end);
      }
      return this.resolve(token);
    }
    if (/^[A-ZÀ-ÿ_.]+$/.test(token)) {
      this.take();
      if (this.take() !== "(") throw new Error("Arguments manquants");
      const args: FormulaValue[] = [];
      if (this.peek() !== ")") {
        while (this.index < this.tokens.length) {
          args.push(this.expression());
          if (this.peek() === ",") {
            this.take();
            continue;
          }
          break;
        }
      }
      if (this.take() !== ")") throw new Error("Parenthèse fermante manquante");
      return callFunction(token, args);
    }
    throw new Error(`Jeton inattendu : ${token}`);
  }

  private range(start: string, end: string): FormulaValue {
    const a = parseAddress(start);
    const b = parseAddress(end);
    if (!a || !b) throw new Error("Plage invalide");
    const values: (number | string)[] = [];
    for (let row = Math.min(a.row, b.row); row <= Math.max(a.row, b.row); row += 1) {
      for (let col = Math.min(a.col, b.col); col <= Math.max(a.col, b.col); col += 1) {
        const value = this.resolve(cellAddress(col, row));
        values.push(Array.isArray(value) ? value[0] ?? "" : value);
      }
    }
    return values;
  }
}

function toNumber(value: FormulaValue): number {
  if (Array.isArray(value)) return toNumber(value[0] ?? 0);
  if (typeof value === "number") return value;
  const parsed = Number(String(value).replace(",", "."));
  return Number.isFinite(parsed) ? parsed : 0;
}

function numericValues(value: FormulaValue): number[] {
  const list = Array.isArray(value) ? value : [value];
  return list.map((item) => (typeof item === "number" ? item : Number(String(item).replace(",", ".")))).filter((item) => Number.isFinite(item));
}

function apply(operator: string, left: FormulaValue, right: FormulaValue): number {
  const a = toNumber(left);
  const b = toNumber(right);
  if (operator === "+") return a + b;
  if (operator === "-") return a - b;
  if (operator === "*") return a * b;
  if (operator === "/") return b === 0 ? 0 : a / b;
  return a;
}

function callFunction(name: string, args: FormulaValue[]): FormulaValue {
  const numbers = args.flatMap((value) => numericValues(value));
  if (name === "SOMME" || name === "SUM") return numbers.reduce((sum, item) => sum + item, 0);
  if (name === "MOYENNE" || name === "AVERAGE")
    return numbers.length ? numbers.reduce((sum, item) => sum + item, 0) / numbers.length : 0;
  if (name === "MIN") return numbers.length ? Math.min(...numbers) : 0;
  if (name === "MAX") return numbers.length ? Math.max(...numbers) : 0;
  if (name === "NB" || name === "COUNT") return numbers.length;
  if (name === "NBVAL" || name === "COUNTA") {
    return args.reduce<number>((count, value) => count + (Array.isArray(value) ? value.filter((item) => item !== "").length : value === "" ? 0 : 1), 0);
  }
  if (name === "ABS") return Math.abs(toNumber(args[0] ?? 0));
  if (name === "ARRONDI" || name === "ROUND") {
    const value = toNumber(args[0] ?? 0);
    const digits = Math.trunc(toNumber(args[1] ?? 0));
    const factor = Math.pow(10, digits);
    return Math.round(value * factor) / factor;
  }
  if (name === "PRODUIT" || name === "PRODUCT") return numbers.reduce((product, item) => product * item, 1);
  throw new Error(`Fonction inconnue : ${name}`);
}

export interface SheetCalc {
  raw: CellMap;
  display: CellMap;
  numeric: CellMap;
}

/** Evaluate every cell of a free-form sheet. Circular references show #CIRC!. */
export function calculateSheet(cells: CellMap): SheetCalc {
  const cache = new Map<string, number | string>();
  const visiting = new Set<string>();
  const display: CellMap = {};
  const numeric: CellMap = {};

  const resolve = (address: string): FormulaValue => {
    const key = address.toUpperCase();
    if (cache.has(key)) return cache.get(key) as number | string;
    if (visiting.has(key)) return "#CIRC!";
    const raw = cells[key] ?? "";
    if (!raw.startsWith("=")) {
      const number = raw.trim() !== "" && /^-?\d+(?:[.,]\d+)?$/.test(raw.trim()) ? Number(raw.replace(",", ".")) : null;
      cache.set(key, number ?? raw);
      return number ?? raw;
    }
    visiting.add(key);
    try {
      const parser = new FormulaParser(raw.slice(1), (target) => resolve(target));
      const value = parser.parse();
      const scalar = Array.isArray(value) ? toNumber(value) : value;
      cache.set(key, scalar);
      return scalar;
    } catch {
      cache.set(key, "#ERREUR");
      return "#ERREUR";
    } finally {
      visiting.delete(key);
    }
  };

  for (const key of Object.keys(cells)) {
    const value = resolve(key);
    if (typeof value === "number") {
      numeric[key] = String(value);
      display[key] = formatNumber(value);
    } else {
      display[key] = Array.isArray(value) ? String(value[0] ?? "") : value;
    }
  }

  return { raw: cells, display, numeric };
}
