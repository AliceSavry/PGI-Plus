/* ============================================================
   Import from Notion, Word, PDF and PowerPoint.
   Everything runs in the browser: no upload, no account.
   - Notion: Markdown, HTML or the exported .zip archive
   - Word: .docx (Office Open XML)
   - PDF: text layer (best effort, no OCR)
   - PowerPoint: .pptx (titles and body text, notes)
   ============================================================ */

import { escapeText, type SlideLayout } from "./presentation-data";

export type ImportSource = "notion" | "word" | "pdf" | "pptx";
export type ImportBlock =
  | { kind: "heading"; level: number; text: string }
  | { kind: "paragraph"; text: string }
  | { kind: "bullet"; text: string }
  | { kind: "quote"; text: string }
  | { kind: "code"; text: string }
  | { kind: "table"; rows: string[][] };

export interface ImportedSlide {
  title: string;
  bodyHtml: string;
  alt: string;
  layout: SlideLayout;
  notes: string;
}

export interface ImportResult {
  source: ImportSource;
  title: string;
  blocks: ImportBlock[];
  slides: ImportedSlide[];
  note: string;
  details: string;
}

const MAX_BYTES = 40 * 1024 * 1024;

/* ------------------------------------------------------------
   Entry point
   ------------------------------------------------------------ */

export async function parseImportFile(file: File): Promise<ImportResult> {
  if (file.size > MAX_BYTES) {
    throw new Error("Ce fichier dépasse 40 Mo. Exportez-le en plusieurs parties.");
  }
  const name = file.name.toLowerCase();
  const extension = name.includes(".") ? name.slice(name.lastIndexOf(".") + 1) : "";

  if (extension === "doc") {
    throw new Error(
      "Le format Word 97-2003 (.doc) n'est pas pris en charge. Ouvrez le fichier dans Word ou LibreOffice, puis enregistrez-le au format .docx.",
    );
  }
  if (extension === "ppt") {
    throw new Error(
      "Le format PowerPoint 97-2003 (.ppt) n'est pas pris en charge. Enregistrez le fichier au format .pptx.",
    );
  }
  if (extension === "pptx" || extension === "ppsx") {
    return parsePptx(file);
  }
  if (extension === "pdf") {
    return parsePdf(file);
  }
  if (extension === "docx") {
    return parseDocx(file);
  }
  if (["md", "markdown", "txt", "html", "htm", "zip", "csv"].includes(extension)) {
    return parseNotion(file, extension);
  }
  if (extension === "json") {
    return parseNotion(file, extension);
  }
  throw new Error(
    "Format non reconnu. Formats acceptés : .zip, .md, .html et .csv (Notion), .docx (Word), .pdf (PDF) et .pptx (PowerPoint).",
  );
}

export function importSourceLabel(source: ImportSource): string {
  switch (source) {
    case "notion":
      return "Notion";
    case "word":
      return "Word";
    case "pdf":
      return "PDF";
    case "pptx":
      return "PowerPoint";
  }
}

/* ------------------------------------------------------------
   ZIP (Notion exports, .docx and .pptx are ZIP archives)
   ------------------------------------------------------------ */

interface ZipEntry {
  name: string;
  bytes: Uint8Array;
}

async function inflate(bytes: Uint8Array, format: "deflate-raw" | "deflate"): Promise<Uint8Array> {
  const Ctor = (
    globalThis as unknown as {
      DecompressionStream?: new (format: string) => {
        readable: ReadableStream<Uint8Array>;
        writable: WritableStream<Uint8Array>;
      };
    }
  ).DecompressionStream;
  if (!Ctor) {
    throw new Error(
      "Votre navigateur ne sait pas décompresser les fichiers .zip/.docx/.pptx. Utilisez une version récente de Chrome, Edge ou Firefox.",
    );
  }
  const stream = new Blob([bytes as unknown as BlobPart])
    .stream()
    .pipeThrough(new Ctor(format) as unknown as TransformStream<Uint8Array, Uint8Array>);
  return new Uint8Array(await new Response(stream).arrayBuffer());
}

async function unzip(bytes: Uint8Array): Promise<ZipEntry[]> {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const decoder = new TextDecoder("utf-8");
  let eocd = -1;
  const lowest = Math.max(0, bytes.length - 65557);
  for (let offset = bytes.length - 22; offset >= lowest; offset -= 1) {
    if (view.getUint32(offset, true) === 0x06054b50) {
      eocd = offset;
      break;
    }
  }
  if (eocd < 0) throw new Error("Ce fichier .zip est illisible ou incomplet.");
  const count = view.getUint16(eocd + 10, true);
  let cursor = view.getUint32(eocd + 16, true);
  const entries: ZipEntry[] = [];
  let totalBytes = 0;
  const MAX_ENTRY_BYTES = 25 * 1024 * 1024;
  const MAX_TOTAL_BYTES = 80 * 1024 * 1024;
  for (let index = 0; index < count && cursor < bytes.length; index += 1) {
    if (view.getUint32(cursor, true) !== 0x02014b50) break;
    const method = view.getUint16(cursor + 10, true);
    const compressedSize = view.getUint32(cursor + 20, true);
    const uncompressedSize = view.getUint32(cursor + 24, true);
    const nameLength = view.getUint16(cursor + 28, true);
    const extraLength = view.getUint16(cursor + 30, true);
    const commentLength = view.getUint16(cursor + 32, true);
    const localOffset = view.getUint32(cursor + 42, true);
    const name = decoder.decode(bytes.subarray(cursor + 46, cursor + 46 + nameLength));
    const localNameLength = view.getUint16(localOffset + 26, true);
    const localExtraLength = view.getUint16(localOffset + 28, true);
    const dataStart = localOffset + 30 + localNameLength + localExtraLength;
    const dataEnd = compressedSize ? dataStart + compressedSize : bytes.length;
    const raw = bytes.subarray(dataStart, dataEnd);
    const tooBig =
      entries.length >= 2000 ||
      uncompressedSize > MAX_ENTRY_BYTES ||
      totalBytes + uncompressedSize > MAX_TOTAL_BYTES;
    try {
      if (!tooBig && method === 0) {
        entries.push({ name, bytes: raw });
        totalBytes += raw.length;
      } else if (!tooBig && method === 8) {
        const inflated = await inflate(raw, "deflate-raw");
        entries.push({ name, bytes: inflated });
        totalBytes += inflated.length;
      }
    } catch {
      /* one unreadable member must not stop the import */
    }
    cursor += 46 + nameLength + extraLength + commentLength;
  }
  return entries;
}

function textOf(bytes: Uint8Array): string {
  return new TextDecoder("utf-8").decode(bytes);
}

/* ------------------------------------------------------------
   Markdown and HTML → blocks
   ------------------------------------------------------------ */

function clean(value: string): string {
  return value
    .replace(/\u00a0/g, " ")
    .replace(/[\t ]+/g, " ")
    .replace(/\s+$/gm, "")
    .trim();
}

function stripInlineMarkdown(value: string): string {
  return clean(
    value
      .replace(/!\[([^\]]*)\]\([^)]*\)/g, "$1")
      .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
      .replace(/<\/?[^>]+>/g, "")
      .replace(/\*\*([^*]+)\*\*/g, "$1")
      .replace(/__([^_]+)__/g, "$1")
      .replace(/(^|\W)\*([^*]+)\*/g, "$1$2")
      .replace(/(^|\W)_([^_]+)_/g, "$1$2")
      .replace(/`([^`]+)`/g, "$1")
      .replace(/~~([^~]+)~~/g, "$1"),
  );
}

function markdownToBlocks(markdown: string): ImportBlock[] {
  const blocks: ImportBlock[] = [];
  const lines = markdown.replace(/\r\n?/g, "\n").split("\n");
  let paragraph: string[] = [];
  let code: string[] | null = null;

  const flushParagraph = () => {
    if (!paragraph.length) return;
    const text = clean(paragraph.join(" "));
    if (text) blocks.push({ kind: "paragraph", text });
    paragraph = [];
  };

  for (let index = 0; index < lines.length; index += 1) {
    const raw = lines[index];
    const line = raw.trimEnd();
    const trimmed = line.trim();

    if (code) {
      if (trimmed.startsWith("```")) {
        const text = code.join("\n").trim();
        if (text) blocks.push({ kind: "code", text });
        code = null;
      } else {
        code.push(raw);
      }
      continue;
    }
    if (trimmed.startsWith("```")) {
      flushParagraph();
      code = [];
      continue;
    }
    if (!trimmed) {
      flushParagraph();
      continue;
    }
    if (/^---+$/.test(trimmed) || /^\*\*\*+$/.test(trimmed)) {
      flushParagraph();
      continue;
    }
    // Pipe table
    if (trimmed.startsWith("|") && trimmed.endsWith("|") && index + 1 < lines.length) {
      const next = lines[index + 1].trim();
      if (/^\|?[\s:|-]+\|?$/.test(next) && next.includes("-")) {
        flushParagraph();
        const rows: string[][] = [];
        const readRow = (value: string) =>
          value
            .replace(/^\|/, "")
            .replace(/\|$/, "")
            .split("|")
            .map((cell) => stripInlineMarkdown(cell));
        rows.push(readRow(trimmed));
        index += 2;
        while (index < lines.length && lines[index].trim().startsWith("|")) {
          rows.push(readRow(lines[index].trim()));
          index += 1;
        }
        index -= 1;
        blocks.push({ kind: "table", rows });
        continue;
      }
    }

    const heading = trimmed.match(/^(#{1,6})\s+(.*)$/);
    if (heading) {
      flushParagraph();
      const text = stripInlineMarkdown(heading[2]).replace(/[#*_]+$/g, "");
      if (text) blocks.push({ kind: "heading", level: heading[1].length, text });
      continue;
    }
    const quote = trimmed.match(/^>\s?(.*)$/);
    if (quote) {
      flushParagraph();
      const text = stripInlineMarkdown(quote[1]);
      if (text) blocks.push({ kind: "quote", text });
      continue;
    }
    const checkbox = trimmed.match(/^[-*+]\s+\[[ xX]\]\s+(.*)$/);
    if (checkbox) {
      flushParagraph();
      blocks.push({ kind: "bullet", text: stripInlineMarkdown(checkbox[1]) });
      continue;
    }
    const bullet = trimmed.match(/^[-*+•]\s+(.*)$/);
    if (bullet) {
      flushParagraph();
      blocks.push({ kind: "bullet", text: stripInlineMarkdown(bullet[1]) });
      continue;
    }
    const numbered = trimmed.match(/^\d+[.)]\s+(.*)$/);
    if (numbered) {
      flushParagraph();
      blocks.push({ kind: "bullet", text: stripInlineMarkdown(numbered[1]) });
      continue;
    }
    if (/^\|.*\|$/.test(trimmed)) {
      flushParagraph();
      const rows = [trimmed.replace(/^\|/, "").replace(/\|$/, "").split("|").map(stripInlineMarkdown)];
      blocks.push({ kind: "table", rows });
      continue;
    }
    if (/^<!--/.test(trimmed)) continue;
    paragraph.push(trimmed);
  }
  flushParagraph();
  if (code) {
    const text = code.join("\n").trim();
    if (text) blocks.push({ kind: "code", text });
  }
  return blocks;
}

function directText(element: Element): string {
  const clone = element.cloneNode(true) as Element;
  clone.querySelectorAll("ul, ol, table, pre").forEach((node) => node.remove());
  return clean(clone.textContent ?? "");
}

function htmlToBlocks(html: string): ImportBlock[] {
  const doc = new DOMParser().parseFromString(html, "text/html");
  doc.querySelectorAll("script, style, noscript, svg, iframe, nav, aside").forEach((node) => {
    node.remove();
  });
  const blocks: ImportBlock[] = [];

  const walk = (element: Element) => {
    const tag = element.tagName.toLowerCase();
    if (/^h[1-6]$/.test(tag)) {
      const text = clean(element.textContent ?? "");
      if (text) blocks.push({ kind: "heading", level: Number(tag[1]), text });
      return;
    }
    if (tag === "p") {
      const text = clean(element.textContent ?? "");
      if (text) blocks.push({ kind: "paragraph", text });
      return;
    }
    if (tag === "li") {
      const text = directText(element);
      if (text) blocks.push({ kind: "bullet", text });
      element.querySelectorAll(":scope > ul, :scope > ol").forEach((list) => {
        Array.from(list.children).forEach((child) => {
          if (child.tagName.toLowerCase() === "li") walk(child);
        });
      });
      return;
    }
    if (tag === "blockquote") {
      const text = clean(element.textContent ?? "");
      if (text) blocks.push({ kind: "quote", text });
      return;
    }
    if (tag === "pre") {
      const text = (element.textContent ?? "").replace(/\s+$/, "");
      if (text.trim()) blocks.push({ kind: "code", text: text.trim() });
      return;
    }
    if (tag === "table") {
      const rows: string[][] = [];
      element.querySelectorAll("tr").forEach((row) => {
        const cells = Array.from(row.querySelectorAll("th, td")).map((cell) =>
          clean(cell.textContent ?? ""),
        );
        if (cells.some(Boolean)) rows.push(cells);
      });
      if (rows.length) blocks.push({ kind: "table", rows });
      return;
    }
    if (["ul", "ol", "div", "section", "article", "main", "body", "header", "footer", "figure"].includes(tag)) {
      Array.from(element.children).forEach((child) => walk(child));
      return;
    }
    const text = clean(element.textContent ?? "");
    if (text) blocks.push({ kind: "paragraph", text });
  };

  const root = doc.body ?? doc.documentElement;
  if (root) Array.from(root.children).forEach((child) => walk(child));
  return blocks;
}

/* ------------------------------------------------------------
   Notion (Markdown / HTML / exported ZIP / CSV)
   ------------------------------------------------------------ */

function fileTitle(name: string): string {
  return name
    .replace(/\\/g, "/")
    .split("/")
    .pop()!
    .replace(/\.[^.]+$/, "")
    .replace(/\s*[0-9a-f]{20,}$/i, "")
    .replace(/[_]+/g, " ")
    .trim();
}

function parseCsv(text: string): string[][] {
  const firstLine = text.split(/\r?\n/, 1)[0] ?? "";
  const candidates: { separator: string; count: number }[] = [
    { separator: ";", count: (firstLine.match(/;/g) ?? []).length },
    { separator: ",", count: (firstLine.match(/,/g) ?? []).length },
    { separator: "\t", count: (firstLine.match(/\t/g) ?? []).length },
  ].sort((a, b) => b.count - a.count);
  const separator = candidates[0].count > 0 ? candidates[0].separator : ",";
  const rows: string[][] = [];
  let row: string[] = [];
  let field = "";
  let quoted = false;
  for (let index = 0; index < text.length; index += 1) {
    const char = text[index];
    if (quoted) {
      if (char === '"' && text[index + 1] === '"') {
        field += '"';
        index += 1;
      } else if (char === '"') {
        quoted = false;
      } else {
        field += char;
      }
      continue;
    }
    if (char === '"') {
      quoted = true;
    } else if (char === separator) {
      row.push(field.trim());
      field = "";
    } else if (char === "\n") {
      row.push(field.trim());
      field = "";
      if (row.some(Boolean)) rows.push(row);
      row = [];
    } else if (char !== "\r") {
      field += char;
    }
  }
  row.push(field.trim());
  if (row.some(Boolean)) rows.push(row);
  return rows.slice(0, 500);
}

async function parseNotion(file: File, extension: string): Promise<ImportResult> {
  let title = fileTitle(file.name);
  let blocks: ImportBlock[] = [];
  let note = "";

  if (extension === "zip") {
    const entries = await unzip(new Uint8Array(await file.arrayBuffer()));
    const pages = entries
      .filter(
        (entry) =>
          /\.(md|html?|txt|csv)$/i.test(entry.name) && !entry.name.startsWith("__MACOSX"),
      )
      .sort((a, b) => a.name.localeCompare(b.name, "fr"));
    if (!pages.length) {
      throw new Error(
        "Cette archive ne contient aucune page Notion lisible (.md, .html ou .csv). Depuis Notion, utilisez « Exporter → Markdown & CSV » puis déposez le .zip obtenu.",
      );
    }
    for (const page of pages) {
      const text = textOf(page.bytes);
      const pageBlocks = /\.csv$/i.test(page.name)
        ? [{ kind: "table" as const, rows: parseCsv(text) }].filter(
            (block) => block.rows.length > 0,
          )
        : /\.html?$/i.test(page.name)
          ? htmlToBlocks(text)
          : markdownToBlocks(text);
      if (!pageBlocks.length) continue;
      blocks.push({ kind: "heading", level: 1, text: fileTitle(page.name) });
      blocks.push(...pageBlocks);
    }
    note = `${pages.length} page${pages.length > 1 ? "s" : ""} Notion lue${pages.length > 1 ? "s" : ""} depuis l'archive (texte et tableaux CSV).`;
    const firstHeading = blocks.find((block) => block.kind === "heading");
    if (firstHeading && firstHeading.kind === "heading") title = firstHeading.text;
  } else if (extension === "html" || extension === "htm") {
    const html = await file.text();
    blocks = htmlToBlocks(html);
    const doc = new DOMParser().parseFromString(html, "text/html");
    const pageTitle = clean(doc.title ?? "").replace(/\s*[—|-]\s*Notion.*$/i, "");
    if (pageTitle) title = pageTitle;
    note = "Page HTML Notion convertie en texte structuré.";
  } else if (extension === "csv") {
    const rows = parseCsv(await file.text());
    blocks = rows.length ? [{ kind: "table", rows }] : [];
    note = `Tableau CSV : ${rows.length} ligne${rows.length > 1 ? "s" : ""}.`;
  } else if (extension === "json") {
    const parsed = JSON.parse(await file.text()) as {
      title?: string;
      pages?: { title?: string; blocks?: ImportBlock[] }[];
    };
    if (Array.isArray(parsed.pages)) {
      for (const page of parsed.pages) {
        const pageBlocks = Array.isArray(page.blocks) ? page.blocks : [];
        if (!pageBlocks.length) continue;
        blocks.push({ kind: "heading", level: 1, text: page.title || "Page" });
        blocks.push(...pageBlocks);
      }
    }
    if (parsed.title) title = parsed.title;
    note = "Export JSON Projet Plus relu.";
  } else {
    const text = await file.text();
    blocks = markdownToBlocks(text);
    note = "Texte Markdown / Notion converti en document structuré.";
  }

  if (!blocks.length) {
    throw new Error(
      "Aucun texte n'a été trouvé dans ce fichier. Vérifiez qu'il s'agit bien d'une exportation Notion (.zip, .md ou .html).",
    );
  }
  const firstContent = blocks.find(
    (block) => block.kind === "paragraph" || block.kind === "bullet",
  );
  return {
    source: "notion",
    title,
    blocks,
    slides: blocksToSlides(blocks, title),
    note:
      note ||
      "Contenu Notion importé. Les bases de données Notion arrivent ici sous forme de tableau.",
    details: firstContent && "text" in firstContent ? firstContent.text.slice(0, 180) : "",
  };
}

/* ------------------------------------------------------------
   Word .docx
   ------------------------------------------------------------ */

function local(node: Node): string {
  const name = (node as Element).localName || node.nodeName || "";
  return name.split(":").pop()!.toLowerCase();
}

function attrValue(element: Element, name: string): string {
  for (const attribute of Array.from(element.attributes)) {
    if (local(attribute) === name) return attribute.value;
  }
  return "";
}

function childByName(element: Element, name: string): Element | null {
  const wanted = name.toLowerCase();
  for (const child of Array.from(element.children)) {
    if (local(child) === wanted) return child;
  }
  return null;
}

function docxParagraphText(paragraph: Element): string {
  let output = "";
  const walk = (node: Node) => {
    if (node.nodeType === Node.TEXT_NODE) {
      output += node.nodeValue ?? "";
      return;
    }
    if (node.nodeType !== Node.ELEMENT_NODE) return;
    const name = local(node);
    if (name === "deltext") return;
    if (name === "tab") {
      output += "\t";
      return;
    }
    if (name === "br" || name === "cr") {
      output += "\n";
      return;
    }
    if (name === "t") {
      output += node.textContent ?? "";
      return;
    }
    if (name === "noBreakHyphen") {
      output += "-";
      return;
    }
    Array.from(node.childNodes).forEach(walk);
  };
  Array.from(paragraph.childNodes).forEach(walk);
  return output.replace(/\u00a0/g, " ").replace(/[ \t]+/g, " ").trim();
}

async function parseDocx(file: File): Promise<ImportResult> {
  const entries = await unzip(new Uint8Array(await file.arrayBuffer()));
  const documentEntry = entries.find((entry) => entry.name === "word/document.xml");
  if (!documentEntry) throw new Error("Ce fichier .docx ne contient pas de document Word lisible.");
  const xml = new DOMParser().parseFromString(textOf(documentEntry.bytes), "application/xml");
  if (xml.querySelector("parsererror")) throw new Error("Le document Word est endommagé.");
  const body = xml.getElementsByTagNameNS("*", "body")[0];
  if (!body) throw new Error("Le document Word est vide.");

  const blocks: ImportBlock[] = [];
  let title = fileTitle(file.name);

  const readParagraph = (paragraph: Element): ImportBlock | null => {
    const text = docxParagraphText(paragraph);
    if (!text) return null;
    const properties = childByName(paragraph, "pPr");
    const styleElement = properties ? childByName(properties, "pStyle") : null;
    const style = styleElement ? attrValue(styleElement, "val").toLowerCase() : "";
    const numbering = properties ? childByName(properties, "numPr") : null;
    const headingMatch = style.match(/^(heading|titre)\s*([1-6])$/i);
    if (headingMatch) {
      return { kind: "heading", level: Number(headingMatch[2]), text };
    }
    if (style === "title" || style === "titre") {
      return { kind: "heading", level: 1, text };
    }
    if (/quote|citation/.test(style)) {
      return { kind: "quote", text };
    }
    if (numbering) {
      return { kind: "bullet", text };
    }
    return { kind: "paragraph", text };
  };

  for (const node of Array.from(body.children)) {
    const tag = local(node);
    if (tag === "p") {
      const block = readParagraph(node);
      if (block) blocks.push(block);
    } else if (tag === "tbl") {
      const rows: string[][] = [];
      for (const row of Array.from(node.children)) {
        if (local(row) !== "tr") continue;
        const cells: string[] = [];
        for (const cell of Array.from(row.children)) {
          if (local(cell) !== "tc") continue;
          const text = Array.from(cell.querySelectorAll("*"))
            .filter((element) => local(element) === "p")
            .map((paragraph) => docxParagraphText(paragraph))
            .filter(Boolean)
            .join(" ");
          cells.push(clean(text));
        }
        if (cells.some(Boolean)) rows.push(cells);
      }
      if (rows.length) blocks.push({ kind: "table", rows });
    } else if (tag === "sdt") {
      const content = node.getElementsByTagNameNS("*", "sdtContent")[0];
      if (!content) continue;
      for (const child of Array.from(content.children)) {
        if (local(child) === "p") {
          const block = readParagraph(child);
          if (block) blocks.push(block);
        }
      }
    }
  }

  const firstHeading = blocks.find((block) => block.kind === "heading");
  if (firstHeading && firstHeading.kind === "heading") title = firstHeading.text;
  if (!blocks.length) throw new Error("Le document Word ne contient aucun texte lisible.");

  return {
    source: "word",
    title,
    blocks,
    slides: blocksToSlides(blocks, title),
    note: "Texte, titres, listes et tableaux Word repris. Les images et la mise en page avancée ne sont pas importées.",
    details: `${blocks.length} bloc${blocks.length > 1 ? "s" : ""} de texte · ${Math.round(file.size / 1024)} Ko`,
  };
}

/* ------------------------------------------------------------
   PDF — text layer only
   ------------------------------------------------------------ */

function latin1(bytes: Uint8Array): string {
  let output = "";
  const chunk = 8192;
  for (let index = 0; index < bytes.length; index += chunk) {
    output += String.fromCharCode(...bytes.subarray(index, index + chunk));
  }
  return output;
}

function pdfBytes(value: string): Uint8Array {
  const bytes = new Uint8Array(value.length);
  for (let index = 0; index < value.length; index += 1) {
    bytes[index] = value.charCodeAt(index) & 0xff;
  }
  return bytes;
}

function decodePdfBytes(bytes: Uint8Array): string {
  if (bytes.length >= 2 && bytes[0] === 0xfe && bytes[1] === 0xff) {
    let output = "";
    for (let index = 2; index + 1 < bytes.length; index += 2) {
      output += String.fromCharCode((bytes[index] << 8) | bytes[index + 1]);
    }
    return output;
  }
  try {
    return new TextDecoder("windows-1252").decode(bytes);
  } catch {
    return latin1(bytes);
  }
}

function decodePdfLiteral(raw: string): string {
  const bytes: number[] = [];
  for (let index = 0; index < raw.length; index += 1) {
    const char = raw[index];
    if (char !== "\\") {
      bytes.push(raw.charCodeAt(index) & 0xff);
      continue;
    }
    const next = raw[index + 1];
    if (next === undefined) break;
    index += 1;
    if (next === "n") bytes.push(10);
    else if (next === "r") bytes.push(13);
    else if (next === "t") bytes.push(9);
    else if (next === "b") bytes.push(8);
    else if (next === "f") bytes.push(12);
    else if (next === "(" || next === ")" || next === "\\") bytes.push(next.charCodeAt(0));
    else if (next === "\n") {
      /* escaped line break: nothing */
    } else if (next === "\r") {
      if (raw[index + 1] === "\n") index += 1;
    } else if (/[0-7]/.test(next)) {
      let octal = next;
      for (let extra = 0; extra < 2 && /[0-7]/.test(raw[index + 1] ?? ""); extra += 1) {
        index += 1;
        octal += raw[index];
      }
      bytes.push(parseInt(octal, 8) & 0xff);
    } else {
      bytes.push(next.charCodeAt(0));
    }
  }
  return decodePdfBytes(new Uint8Array(bytes));
}

function readPdfString(text: string, start: number): { value: string; next: number } {
  let index = start + 1;
  let depth = 1;
  let raw = "";
  while (index < text.length) {
    const char = text[index];
    if (char === "\\") {
      raw += char + (text[index + 1] ?? "");
      index += 2;
      continue;
    }
    if (char === "(") depth += 1;
    if (char === ")") {
      depth -= 1;
      if (depth === 0) {
        index += 1;
        break;
      }
    }
    raw += char;
    index += 1;
  }
  return { value: decodePdfLiteral(raw), next: index };
}

function readPdfHex(text: string, start: number): { value: string; next: number } {
  const end = text.indexOf(">", start);
  if (end < 0) return { value: "", next: text.length };
  let hex = text.slice(start + 1, end).replace(/[^0-9a-fA-F]/g, "");
  if (hex.length % 2) hex += "0";
  const bytes = new Uint8Array(hex.length / 2);
  for (let index = 0; index < bytes.length; index += 1) {
    bytes[index] = parseInt(hex.slice(index * 2, index * 2 + 2), 16);
  }
  return { value: decodePdfBytes(bytes), next: end + 1 };
}

function readPdfArray(text: string, start: number): { value: string; next: number } {
  let index = start + 1;
  let output = "";
  let pendingGap = 0;
  while (index < text.length) {
    const char = text[index];
    if (char === "]") {
      index += 1;
      break;
    }
    if (char === "(") {
      const result = readPdfString(text, index);
      if (pendingGap <= -120 && output && !/\s$/.test(output)) output += " ";
      pendingGap = 0;
      output += result.value;
      index = result.next;
      continue;
    }
    if (char === "<" && text[index + 1] !== "<") {
      const result = readPdfHex(text, index);
      if (pendingGap <= -120 && output && !/\s$/.test(output)) output += " ";
      pendingGap = 0;
      output += result.value;
      index = result.next;
      continue;
    }
    const number = text.slice(index).match(/^-?\d+(\.\d+)?/);
    if (number) {
      pendingGap = Number(number[0]);
      index += number[0].length;
      continue;
    }
    index += 1;
  }
  return { value: output, next: index };
}

function extractPdfLines(content: string): { text: string; size: number }[] {
  const lines: { text: string; size: number }[] = [];
  let line = "";
  let lineSize = 0;
  let fontSize = 11;
  let lastNumber = 0;

  const flush = () => {
    const text = line.replace(/\s+/g, " ").trim();
    if (text) lines.push({ text, size: lineSize || fontSize });
    line = "";
    lineSize = 0;
  };

  const append = (value: string) => {
    if (!value) return;
    if (!line) lineSize = fontSize;
    line += value;
  };

  let index = 0;
  while (index < content.length) {
    const char = content[index];
    if (char === "(") {
      const result = readPdfString(content, index);
      append(result.value);
      index = result.next;
      continue;
    }
    if (char === "<" && content[index + 1] !== "<") {
      const result = readPdfHex(content, index);
      append(result.value);
      index = result.next;
      continue;
    }
    if (char === "[") {
      const result = readPdfArray(content, index);
      append(result.value);
      index = result.next;
      continue;
    }
    if (char === "/") {
      index += 1;
      while (index < content.length && !/[\s()<>[\]{}/%]/.test(content[index])) index += 1;
      continue;
    }
    if (char === "%") {
      while (index < content.length && content[index] !== "\n") index += 1;
      continue;
    }
    if (/[0-9.+-]/.test(char)) {
      const number = content.slice(index).match(/^[+-]?\d*\.?\d+/);
      if (number) {
        lastNumber = Number(number[0]);
        index += number[0].length;
        continue;
      }
      index += 1;
      continue;
    }
    if (/[A-Za-z*'"]/.test(char)) {
      let operator = char;
      index += 1;
      while (index < content.length && /[A-Za-z*'"]/.test(content[index])) {
        operator += content[index];
        index += 1;
      }
      if (operator === "Tf") fontSize = lastNumber > 0 ? lastNumber : fontSize;
      if (operator === "T*" || operator === "Td" || operator === "TD" || operator === "ET" || operator === "BT") {
        flush();
      }
      if (operator === "'" || operator === '"') flush();
      continue;
    }
    index += 1;
  }
  flush();
  return lines;
}

function median(values: number[]): number {
  if (!values.length) return 11;
  const sorted = [...values].sort((a, b) => a - b);
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2
    ? sorted[middle]
    : (sorted[middle - 1] + sorted[middle]) / 2;
}

function pdfLinesToBlocks(lines: { text: string; size: number }[]): ImportBlock[] {
  const blocks: ImportBlock[] = [];
  const bodySize = median(lines.map((line) => line.size)) || 11;
  let buffer = "";

  const flushParagraph = () => {
    const text = clean(buffer);
    if (text) blocks.push({ kind: "paragraph", text });
    buffer = "";
  };

  for (const line of lines) {
    const text = line.text.trim();
    if (!text) continue;
    if (/^(\d{1,3}|page\s+\d+\s*(sur|\/)\s*\d+)$/i.test(text)) continue;
    const isHeading = line.size >= bodySize * 1.35 && text.length <= 140;
    if (isHeading) {
      flushParagraph();
      blocks.push({ kind: "heading", level: line.size >= bodySize * 1.9 ? 1 : 2, text });
      continue;
    }
    if (/^[•▪◦·–—-]\s*/.test(text)) {
      flushParagraph();
      blocks.push({ kind: "bullet", text: text.replace(/^[•▪◦·–—-]\s*/, "") });
      continue;
    }
    buffer = buffer ? `${buffer} ${text}` : text;
    if (/[.!?»]$/.test(text) || buffer.length > 900) {
      const cleaned = clean(buffer);
      if (cleaned) blocks.push({ kind: "paragraph", text: cleaned });
      buffer = "";
    }
  }
  flushParagraph();
  return blocks;
}

async function parsePdf(file: File): Promise<ImportResult> {
  const bytes = new Uint8Array(await file.arrayBuffer());
  const raw = latin1(bytes);
  if (!raw.startsWith("%PDF") && raw.indexOf("%PDF") < 0) {
    throw new Error("Ce fichier n'est pas un PDF valide.");
  }
  const collected: Uint8Array[] = [];
  const objectPattern = /(\d+)\s+\d+\s+obj\b([\s\S]*?)endobj/g;
  let match: RegExpExecArray | null;
  while ((match = objectPattern.exec(raw)) && collected.length < 200) {
    const body = match[2];
    if (/\/Subtype\s*\/Image/.test(body)) continue;
    const streamIndex = body.indexOf("stream");
    if (streamIndex < 0) continue;
    let start = streamIndex + 6;
    if (body[start] === "\r") start += 1;
    if (body[start] === "\n") start += 1;
    const end = body.lastIndexOf("endstream");
    if (end <= start) continue;
    let data = body.slice(start, end);
    while (data.endsWith("\n") || data.endsWith("\r")) data = data.slice(0, -1);
    if (!data) continue;
    const filter = (body.match(/\/Filter\s*(\[[^\]]*\]|\/\w+)/)?.[1] ?? "").trim();
    if (filter && !/FlateDecode/.test(filter)) continue;
    const streamBytes = pdfBytes(data);
    try {
      collected.push(filter ? await inflate(streamBytes, "deflate") : streamBytes);
    } catch {
      /* a damaged stream is skipped, the rest of the PDF still reads */
    }
  }
  if (!collected.length) {
    throw new Error(
      "Aucun texte n'a pu être lu dans ce PDF. S'il s'agit d'un document scanné (photos de pages), il faut d'abord le passer à un logiciel d'OCR.",
    );
  }
  const lines: { text: string; size: number }[] = [];
  for (const stream of collected) {
    const content = latin1(stream);
    if (!content.includes("BT") && !content.includes("Tj") && !content.includes("TJ")) continue;
    lines.push(...extractPdfLines(content));
    lines.push({ text: "", size: 11 });
  }
  const blocks = pdfLinesToBlocks(lines);
  if (!blocks.length) {
    throw new Error(
      "Ce PDF ne contient pas de couche de texte lisible. Les pages scannées (images) nécessitent un OCR avant l'import.",
    );
  }
  const firstHeading = blocks.find((block) => block.kind === "heading");
  const title =
    firstHeading && firstHeading.kind === "heading" ? firstHeading.text : fileTitle(file.name);
  return {
    source: "pdf",
    title,
    blocks,
    slides: blocksToSlides(blocks, title),
    note: "Le texte du PDF a été repris avec ses titres et paragraphes. La mise en page, les colonnes et les images ne sont pas reprises ; un PDF scanné sans OCR ne peut pas être importé.",
    details: `${blocks.length} bloc${blocks.length > 1 ? "s" : ""} · ${Math.round(file.size / 1024)} Ko`,
  };
}

/* ------------------------------------------------------------
   PowerPoint .pptx
   ------------------------------------------------------------ */

async function parsePptx(file: File): Promise<ImportResult> {
  const entries = await unzip(new Uint8Array(await file.arrayBuffer()));
  const slideEntries = entries
    .filter((entry) => /^ppt\/slides\/slide\d+\.xml$/i.test(entry.name))
    .sort((a, b) => {
      const numberA = Number(a.name.match(/(\d+)\.xml$/)?.[1] ?? 0);
      const numberB = Number(b.name.match(/(\d+)\.xml$/)?.[1] ?? 0);
      return numberA - numberB;
    });
  if (!slideEntries.length) {
    throw new Error("Ce fichier .pptx ne contient aucune diapositive lisible.");
  }
  const notesByName = new Map<string, Uint8Array>();
  for (const entry of entries) {
    const note = entry.name.match(/^ppt\/notesSlides\/(notesSlide\d+)\.xml$/i);
    if (note) notesByName.set(note[1].toLowerCase(), entry.bytes);
  }

  const slides: ImportedSlide[] = [];
  const blocks: ImportBlock[] = [];

  for (let index = 0; index < slideEntries.length; index += 1) {
    const xml = new DOMParser().parseFromString(textOf(slideEntries[index].bytes), "application/xml");
    const paragraphs = Array.from(xml.getElementsByTagNameNS("*", "p"))
      .map((paragraph) =>
        Array.from(paragraph.getElementsByTagNameNS("*", "t"))
          .map((node) => node.textContent ?? "")
          .join("")
          .replace(/\u00a0/g, " ")
          .trim(),
      )
      .filter(Boolean);
    const title = paragraphs[0] || `Diapositive ${index + 1}`;
    const bodyLines = paragraphs.slice(1);

    let notes = "";
    const noteEntry = notesByName.get(`notesslide${index + 1}`);
    if (noteEntry) {
      const noteXml = new DOMParser().parseFromString(textOf(noteEntry), "application/xml");
      notes = Array.from(noteXml.getElementsByTagNameNS("*", "p"))
        .map((paragraph) =>
          Array.from(paragraph.getElementsByTagNameNS("*", "t"))
            .map((node) => node.textContent ?? "")
            .join("")
            .trim(),
        )
        .filter((value) => value && !/^\d+$/.test(value))
        .join("\n");
    }

    const layout: SlideLayout =
      index === 0 && bodyLines.length <= 3
        ? "cover"
        : bodyLines.length === 0
          ? "section"
          : "bullets";
    slides.push({
      title,
      alt: layout === "cover" ? bodyLines.join("\n") : "",
      bodyHtml:
        layout === "bullets"
          ? `<ul>${bodyLines.map((line) => `<li>${escapeText(line)}</li>`).join("")}</ul>`
          : "",
      layout,
      notes,
    });
    blocks.push({ kind: "heading", level: 1, text: title });
    bodyLines.forEach((line) => blocks.push({ kind: "bullet", text: line }));
  }

  return {
    source: "pptx",
    title: fileTitle(file.name),
    blocks,
    slides,
    note: "Les textes, titres et notes des diapositives PowerPoint ont été repris. Les thèmes, images, formes et animations ne sont pas convertis ; les diapositives sont réhabillées avec un thème Projet Plus.",
    details: `${slides.length} diapositive${slides.length > 1 ? "s" : ""} · ${Math.round(file.size / 1024)} Ko`,
  };
}

/* ------------------------------------------------------------
   Blocks → document HTML / slide deck
   ------------------------------------------------------------ */

export function blocksToPageHtml(blocks: ImportBlock[]): string {
  const html: string[] = [];
  let list: string[] = [];
  const flushList = () => {
    if (!list.length) return;
    html.push(`<ul>${list.map((item) => `<li>${escapeText(item)}</li>`).join("")}</ul>`);
    list = [];
  };
  for (const block of blocks) {
    if (block.kind !== "bullet") flushList();
    switch (block.kind) {
      case "heading":
        html.push(
          `<h${Math.min(4, Math.max(2, block.level + 1))}>${escapeText(block.text)}</h${Math.min(
            4,
            Math.max(2, block.level + 1),
          )}>`,
        );
        break;
      case "paragraph":
        html.push(`<p>${escapeText(block.text)}</p>`);
        break;
      case "bullet":
        list.push(block.text);
        break;
      case "quote":
        html.push(`<blockquote>${escapeText(block.text)}</blockquote>`);
        break;
      case "code":
        html.push(
          `<pre>${block.text
            .split("\n")
            .map((line) => escapeText(line))
            .join("<br>")}</pre>`,
        );
        break;
      case "table":
        html.push(
          `<table><thead><tr>${(block.rows[0] ?? [])
            .map((cell) => `<th>${escapeText(cell)}</th>`)
            .join("")}</tr></thead><tbody>${block.rows
            .slice(1)
            .map(
              (row) =>
                `<tr>${row.map((cell) => `<td>${escapeText(cell)}</td>`).join("")}</tr>`,
            )
            .join("")}</tbody></table>`,
        );
        break;
    }
  }
  flushList();
  return html.join("\n");
}

interface Section {
  title: string;
  lines: { text: string; bullet: boolean }[];
  quote: boolean;
}

export function blocksToSlides(blocks: ImportBlock[], fallbackTitle: string): ImportedSlide[] {
  const sections: Section[] = [];
  let current: Section = { title: fallbackTitle, lines: [], quote: false };
  let sawHeading = false;

  const startSection = (title: string) => {
    if (current.lines.length || current.title !== fallbackTitle || sawHeading) {
      sections.push(current);
    }
    current = { title, lines: [], quote: false };
  };

  for (const block of blocks) {
    switch (block.kind) {
      case "heading": {
        if (block.level <= 2) {
          if (current.lines.length === 0 && !sawHeading) {
            current.title = block.text;
          } else {
            startSection(block.text);
          }
          sawHeading = true;
        } else {
          current.lines.push({ text: block.text, bullet: false });
        }
        break;
      }
      case "paragraph":
        current.lines.push({ text: block.text, bullet: false });
        break;
      case "bullet":
        current.lines.push({ text: block.text, bullet: true });
        break;
      case "quote":
        current.quote = true;
        current.lines.push({ text: block.text, bullet: false });
        break;
      case "code":
        block.text
          .split("\n")
          .filter(Boolean)
          .slice(0, 8)
          .forEach((line) => current.lines.push({ text: line, bullet: false }));
        break;
      case "table": {
        const header = block.rows[0] ?? [];
        block.rows.slice(1, 9).forEach((row) => {
          const line = row
            .map((cell, index) => (header[index] ? `${header[index]} : ${cell}` : cell))
            .join(" · ");
          if (line.trim()) current.lines.push({ text: line, bullet: true });
        });
        break;
      }
    }
  }
  if (current.lines.length || !sections.length) sections.push(current);

  const slides: ImportedSlide[] = [];
  for (const section of sections) {
    const chunks: { text: string; bullet: boolean }[][] = [];
    let chunk: { text: string; bullet: boolean }[] = [];
    let length = 0;
    for (const line of section.lines) {
      const weight = line.text.length + 16;
      if (chunk.length >= 7 || length + weight > 520) {
        chunks.push(chunk);
        chunk = [];
        length = 0;
      }
      chunk.push(line);
      length += weight;
    }
    if (chunk.length) chunks.push(chunk);
    if (!chunks.length) chunks.push([]);

    chunks.forEach((lines, index) => {
      const isFirstSlide = slides.length === 0;
      const bullets = lines.filter((line) => line.bullet);
      const paragraphs = lines.filter((line) => !line.bullet);
      const title = index === 0 ? section.title : `${section.title} (suite)`;
      let bodyHtml = "";
      let alt = "";
      let layout: SlideLayout = "bullets";

      if (!lines.length) {
        layout = isFirstSlide ? "cover" : "section";
      } else if (section.quote && lines.length === 1 && paragraphs.length === 1) {
        layout = "quote";
        bodyHtml = `<p>${escapeText(paragraphs[0].text)}</p>`;
      } else if (isFirstSlide && lines.length <= 3 && bullets.length === 0) {
        layout = "cover";
        alt = lines.map((line) => line.text).join("\n");
      } else {
        if (paragraphs.length) {
          bodyHtml += paragraphs.map((line) => `<p>${escapeText(line.text)}</p>`).join("");
        }
        if (bullets.length) {
          bodyHtml += `<ul>${bullets
            .map((line) => `<li>${escapeText(line.text)}</li>`)
            .join("")}</ul>`;
        }
      }

      slides.push({ title, bodyHtml, alt, layout, notes: "" });
    });
  }
  return slides.slice(0, 60);
}

export function blocksToDeckTitle(blocks: ImportBlock[], fallback: string): string {
  const heading = blocks.find((block) => block.kind === "heading");
  return heading && heading.kind === "heading" ? heading.text : fallback;
}
