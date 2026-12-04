/* Lecteur direct de flux RSS et Atom qui autorisent l’accès depuis une application. */

export interface FeedEntry {
  title: string;
  link: string;
  excerpt: string;
  publishedAt: string;
}

export interface ParsedFeed {
  title: string;
  entries: FeedEntry[];
}

function textOf(node: Element | null): string {
  if (!node) return "";
  const value = node.textContent ?? "";
  return value.replace(/\s+/g, " ").trim();
}

function stripMarkup(value: string): string {
  return value
    .replace(/<script[\s\S]*?<\/script>/gi, " ")
    .replace(/<style[\s\S]*?<\/style>/gi, " ")
    .replace(/<[^>]+>/g, " ")
    .replace(/&nbsp;/gi, " ")
    .replace(/&amp;/gi, "&")
    .replace(/&quot;/gi, '"')
    .replace(/&#39;|&apos;/gi, "'")
    .replace(/&lt;/gi, "<")
    .replace(/&gt;/gi, ">")
    .replace(/\s+/g, " ")
    .trim();
}

function toDate(value: string): string {
  if (!value) return new Date().toISOString().slice(0, 10);
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return new Date().toISOString().slice(0, 10);
  return date.toISOString().slice(0, 10);
}

export function parseFeed(xml: string): ParsedFeed {
  const parser = new DOMParser();
  const doc = parser.parseFromString(xml, "text/xml");
  if (doc.querySelector("parsererror")) throw new Error("Flux illisible");
  const channel = doc.querySelector("channel");
  const title = textOf(channel?.querySelector("title") ?? doc.querySelector("feed > title"));
  const nodes = Array.from(doc.querySelectorAll("item, entry"));
  const entries = nodes.slice(0, 40).map((node) => {
    const linkNode = node.querySelector("link");
    const link =
      textOf(linkNode).startsWith("http")
        ? textOf(linkNode)
        : linkNode?.getAttribute("href") ?? textOf(node.querySelector("guid"));
    const description = textOf(
      node.querySelector("description") ??
        node.querySelector("summary") ??
        node.querySelector("content"),
    );
    const date = textOf(
      node.querySelector("pubDate") ??
        node.querySelector("published") ??
        node.querySelector("updated") ??
        node.querySelector("dc\\:date"),
    );
    return {
      title: stripMarkup(textOf(node.querySelector("title"))) || "Sans titre",
      link: link.startsWith("http") ? link : "",
      excerpt: stripMarkup(description).slice(0, 280),
      publishedAt: toDate(date),
    };
  });
  return {
    title: stripMarkup(title) || "Flux RSS",
    entries: entries.filter((entry) => entry.title),
  };
}

function parseJsonFeed(payload: unknown): ParsedFeed {
  const data = payload as {
    status?: string;
    feed?: { title?: string };
    items?: { title?: string; link?: string; description?: string; pubDate?: string }[];
  };
  if (!data || !Array.isArray(data.items)) throw new Error("Réponse inattendue");
  return {
    title: stripMarkup(data.feed?.title ?? "") || "Flux RSS",
    entries: data.items.slice(0, 40).map((entry) => ({
      title: stripMarkup(entry.title ?? "") || "Sans titre",
      link: entry.link ?? "",
      excerpt: stripMarkup(entry.description ?? "").slice(0, 280),
      publishedAt: toDate(entry.pubDate ?? ""),
    })),
  };
}

export async function fetchFeed(url: string): Promise<ParsedFeed> {
  const feed = new URL(url);
  if (feed.protocol !== "https:" || feed.username || feed.password) {
    throw new Error("Utilisez l’adresse HTTPS d’un flux public.");
  }
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), 7000);
  try {
    const response = await fetch(feed, {
      credentials: "omit",
      referrerPolicy: "no-referrer",
      signal: controller.signal,
      headers: {
        Accept:
          "application/rss+xml, application/atom+xml, application/xml, application/json, text/xml, */*",
      },
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const text = await response.text();
    if (!text.trim()) throw new Error("Réponse vide");
    const trimmed = text.trim();
    const parsed = trimmed.startsWith("{")
      ? parseJsonFeed(JSON.parse(trimmed))
      : parseFeed(text);
    if (!parsed.entries.length) throw new Error("Aucun article lisible");
    return parsed;
  } finally {
    window.clearTimeout(timer);
  }
}
