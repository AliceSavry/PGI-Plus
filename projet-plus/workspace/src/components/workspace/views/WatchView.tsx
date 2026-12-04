"use client";

import { useMemo, useState } from "react";
import { useWorkspace } from "../workspace-context";
import { WIcon } from "../ws-icons";
import {
  WATCH_STATUS_META,
  formatShort,
  uid,
  type WatchFeed,
  type WatchItem,
  type WatchStatus,
} from "@/lib/workspace-data";
import { fetchFeed } from "@/lib/rss";

const STATUS_ORDER: WatchStatus[] = ["inbox", "reading", "kept", "archived"];

const METHOD_STEPS = [
  {
    key: "collect",
    title: "Collecter",
    icon: "rss",
    text: "Choisissez des sources fiables et regroupez-les dans un seul flux. Mieux vaut cinq sources suivies qu'un océan d'alertes.",
  },
  {
    key: "sort",
    title: "Trier",
    icon: "filter",
    text: "Chaque matin, parcourez la boîte de réception et écarter ce qui ne concerne ni vos clients, ni votre marché, ni vos méthodes.",
  },
  {
    key: "qualify",
    title: "Qualifier",
    icon: "star",
    text: "Notez la pertinence de 1 à 3, ajoutez une étiquette et résumez l'idée en une phrase pour vous-même ou pour l'équipe.",
  },
  {
    key: "share",
    title: "Diffuser",
    icon: "share",
    text: "Partagez uniquement ce qui change une décision : un lien, trois lignes de contexte et l'action proposée.",
  },
  {
    key: "archive",
    title: "Archiver",
    icon: "check",
    text: "Clôturez chaque sujet : conservé, traité ou sans suite. La veille est utile quand elle laisse une trace courte et retrouvable.",
  },
] as const;

const FEED_COLORS = ["#2F6FED", "#B03A87", "#1B9A68", "#F5821F", "#6C5CE7", "#0A7B77"];

function statusPosition(value: WatchStatus): number {
  return STATUS_ORDER.indexOf(value);
}

export function WatchView() {
  const {
    data,
    addWatchFeed,
    removeWatchFeed,
    updateWatchItem,
    addWatchItem,
    addWatchItems,
    removeWatchItem,
    notify,
  } = useWorkspace();

  const [query, setQuery] = useState("");
  const [tagFilter, setTagFilter] = useState("all");
  const [feedFilter, setFeedFilter] = useState("all");
  const [dragOver, setDragOver] = useState<WatchStatus | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [feedFormOpen, setFeedFormOpen] = useState(false);
  const [itemFormOpen, setItemFormOpen] = useState(false);
  const [methodOpen, setMethodOpen] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [syncMessage, setSyncMessage] = useState("");
  const [feedDraft, setFeedDraft] = useState({ name: "", url: "", category: "Produit" });
  const [itemDraft, setItemDraft] = useState({
    title: "",
    url: "",
    feedId: data.watchFeeds[0]?.id ?? "",
    excerpt: "",
    tags: "",
  });
  const [tagDraft, setTagDraft] = useState("");

  const items = data.watchItems;
  const selected = items.find((item) => item.id === selectedId) ?? null;
  const tags = useMemo(
    () => Array.from(new Set(items.flatMap((item) => item.tags))).sort(),
    [items],
  );

  const filtered = useMemo(() => {
    return items.filter((item) => {
      if (feedFilter !== "all" && item.feedId !== feedFilter) return false;
      if (tagFilter !== "all" && !item.tags.includes(tagFilter)) return false;
      if (query.trim()) {
        const term = query.trim().toLowerCase();
        return (
          item.title.toLowerCase().includes(term) ||
          item.excerpt.toLowerCase().includes(term) ||
          item.source.toLowerCase().includes(term)
        );
      }
      return true;
    });
  }, [feedFilter, items, query, tagFilter]);

  const counts = STATUS_ORDER.map((status) => ({
    status,
    count: items.filter((item) => item.status === status).length,
  }));
  const kept = counts.find((item) => item.status === "kept")?.count ?? 0;
  const archived = counts.find((item) => item.status === "archived")?.count ?? 0;
  const curated = kept + archived;
  const progress = items.length ? Math.round((curated / items.length) * 100) : 0;
  const unread = (counts.find((item) => item.status === "inbox")?.count ?? 0) +
    (counts.find((item) => item.status === "reading")?.count ?? 0);

  const importFromFeed = async (feed: WatchFeed): Promise<number> => {
    const parsed = await fetchFeed(feed.url);
    const fresh: WatchItem[] = parsed.entries.map((entry) => ({
      id: uid("wi"),
      feedId: feed.id,
      source: feed.name,
      title: entry.title,
      url: entry.link,
      excerpt: entry.excerpt || "Ouvrez l'article pour en lire davantage.",
      publishedAt: entry.publishedAt,
      tags: [feed.category],
      status: "inbox",
      relevance: 1,
      notes: "",
      createdAt: Date.now(),
    }));
    addWatchItems(fresh);
    return fresh.length;
  };

  const refreshFeed = async (feed: WatchFeed) => {
    setSyncing(true);
    setSyncMessage(`Lecture de « ${feed.name} »…`);
    try {
      const count = await importFromFeed(feed);
      setSyncMessage(
        count
          ? `${count} article${count > 1 ? "s" : ""} importé${count > 1 ? "s" : ""} depuis « ${feed.name} ».`
          : `« ${feed.name} » est déjà à jour.`,
      );
      notify(count ? "Nouveaux articles ajoutés à la veille." : "Aucun nouvel article.");
    } catch {
      setSyncMessage(
        `Le flux « ${feed.name} » n'a pas répondu. Vérifiez l'adresse ou réessayez plus tard ; vos articles restent disponibles.`,
      );
    } finally {
      setSyncing(false);
    }
  };

  const refreshAll = async () => {
    if (!data.watchFeeds.length) {
      notify("Ajoutez d'abord un flux RSS.");
      return;
    }
    setSyncing(true);
    setSyncMessage("Lecture des flux en cours…");
    const results = await Promise.allSettled(data.watchFeeds.map((feed) => importFromFeed(feed)));
    const imported = results.reduce(
      (sum, result) => sum + (result.status === "fulfilled" ? result.value : 0),
      0,
    );
    const failed = results.filter((result) => result.status === "rejected").length;
    setSyncing(false);
    setSyncMessage(
      imported
        ? `${imported} nouvel${imported > 1 ? "aux" : ""} article${imported > 1 ? "s" : ""} importé${imported > 1 ? "s" : ""}${failed ? ` · ${failed} flux indisponible${failed > 1 ? "s" : ""}` : ""}.`
        : failed
          ? "Les flux n'ont pas répondu (réseau ou CORS). Les articles de démonstration restent affichés."
          : "Tous les flux sont déjà à jour.",
    );
    notify(imported ? "Veille actualisée." : "Aucun nouvel article.");
  };

  const submitFeed = () => {
    if (!feedDraft.name.trim() || !/^https:\/\//i.test(feedDraft.url.trim())) {
      notify("Indiquez un nom et une adresse de flux commençant par https.");
      return;
    }
    const feed: WatchFeed = {
      id: uid("wf"),
      name: feedDraft.name.trim(),
      url: feedDraft.url.trim(),
      category: feedDraft.category.trim() || "Divers",
      color: FEED_COLORS[data.watchFeeds.length % FEED_COLORS.length],
      createdAt: Date.now(),
    };
    addWatchFeed(feed);
    setFeedDraft({ name: "", url: "", category: "Produit" });
    setFeedFormOpen(false);
    setFeedFilter(feed.id);
    notify(`Flux « ${feed.name} » ajouté.`);
    void refreshFeed(feed);
  };

  const submitItem = () => {
    if (!itemDraft.title.trim()) return;
    const feed = data.watchFeeds.find((entry) => entry.id === itemDraft.feedId);
    addWatchItem({
      id: uid("wi"),
      feedId: feed?.id ?? data.watchFeeds[0]?.id ?? "",
      source: feed?.name ?? "Veille manuelle",
      title: itemDraft.title.trim(),
      url: itemDraft.url.trim(),
      excerpt: itemDraft.excerpt.trim(),
      publishedAt: new Date().toISOString().slice(0, 10),
      tags: itemDraft.tags
        .split(",")
        .map((tag) => tag.trim())
        .filter(Boolean),
      status: "inbox",
      relevance: 2,
      notes: "",
      createdAt: Date.now(),
    });
    setItemDraft({ title: "", url: "", feedId: data.watchFeeds[0]?.id ?? "", excerpt: "", tags: "" });
    setItemFormOpen(false);
    notify("Article ajouté à la boîte de réception.");
  };

  const moveItem = (item: WatchItem, direction: -1 | 1) => {
    const nextIndex = Math.min(
      STATUS_ORDER.length - 1,
      Math.max(0, statusPosition(item.status) + direction),
    );
    updateWatchItem(item.id, { status: STATUS_ORDER[nextIndex] });
  };

  const feedOf = (item: WatchItem) =>
    data.watchFeeds.find((feed) => feed.id === item.feedId);

  return (
    <div className="ws-view ws-watch">
      <div className="ws-view-head">
        <div>
          <h2>Veille &amp; curation</h2>
          <p>
            Recevez vos flux RSS, triez ce qui compte et transformez chaque article en décision.
          </p>
          <span className="ws-live-pill">
            <i />
            {unread} article{unread > 1 ? "s" : ""} à traiter · {progress} % de la veille qualifiée
          </span>
        </div>
        <div className="ws-view-actions">
          <button type="button" className="ws-btn ws-btn--ghost" onClick={() => setMethodOpen((value) => !value)}>
            <WIcon name="sparkles" size={16} />
            Méthode de curation
          </button>
          <button type="button" className="ws-btn ws-btn--ghost" onClick={refreshAll} disabled={syncing}>
            <WIcon name="refresh" size={16} />
            {syncing ? "Actualisation…" : "Actualiser les flux"}
          </button>
          <button type="button" className="ws-btn ws-btn--primary" onClick={() => setItemFormOpen((value) => !value)}>
            <WIcon name="plus" size={16} />
            Ajouter une veille
          </button>
        </div>
      </div>

      <div className="ws-watch-stats">
        <article>
          <span className="ws-watch-stat-icon is-blue">
            <WIcon name="rss" size={18} />
          </span>
          <div>
            <strong>{data.watchFeeds.length}</strong>
            <small>flux suivis</small>
          </div>
        </article>
        <article>
          <span className="ws-watch-stat-icon is-orange">
            <WIcon name="clock" size={18} />
          </span>
          <div>
            <strong>{unread}</strong>
            <small>à trier ou qualifier</small>
          </div>
        </article>
        <article>
          <span className="ws-watch-stat-icon is-green">
            <WIcon name="star" size={18} />
          </span>
          <div>
            <strong>{kept}</strong>
            <small>articles retenus</small>
          </div>
        </article>
        <article>
          <span className="ws-watch-stat-icon is-purple">
            <WIcon name="check" size={18} />
          </span>
          <div>
            <strong>{progress} %</strong>
            <small>veille qualifiée</small>
          </div>
        </article>
      </div>

      {methodOpen && (
        <section className="ws-card ws-watch-method">
          <div className="ws-card-head">
            <div>
              <h3>La méthode de curation en 5 temps</h3>
              <p className="ws-card-sub">
                Une routine courte, répétable, qui produit des décisions plutôt que du bruit.
              </p>
            </div>
            <span className="ws-badge ws-badge--orange">{progress} %</span>
          </div>
          <ol className="ws-watch-method-steps">
            {METHOD_STEPS.map((step, index) => (
              <li key={step.key}>
                <span className="ws-watch-method-number">{index + 1}</span>
                <span className="ws-watch-method-icon">
                  <WIcon name={step.icon} size={17} />
                </span>
                <strong>{step.title}</strong>
                <p>{step.text}</p>
              </li>
            ))}
          </ol>
          <div className="ws-watch-method-foot">
            <span>
              <WIcon name="info" size={15} />
              Rythme conseillé : 15 minutes chaque matin, une revue d'équipe le vendredi.
            </span>
            <span>
              {counts[0].count} à trier · {counts[1].count} à qualifier · {counts[2].count} retenus
            </span>
          </div>
        </section>
      )}

      {itemFormOpen && (
        <form
          className="ws-watch-new"
          onSubmit={(event) => {
            event.preventDefault();
            submitItem();
          }}
        >
          <div className="ws-watch-new-head">
            <strong>Nouvel article de veille</strong>
            <button type="button" className="ws-icon-btn" aria-label="Fermer" onClick={() => setItemFormOpen(false)}>
              <WIcon name="close" size={16} />
            </button>
          </div>
          <div className="ws-watch-new-grid">
            <label>
              <span>Titre</span>
              <input
                value={itemDraft.title}
                onChange={(event) => setItemDraft((current) => ({ ...current, title: event.target.value }))}
                placeholder="Ce que dit l'article"
                autoFocus
              />
            </label>
            <label>
              <span>Source</span>
              <select
                value={itemDraft.feedId}
                onChange={(event) => setItemDraft((current) => ({ ...current, feedId: event.target.value }))}
              >
                {data.watchFeeds.map((feed) => (
                  <option key={feed.id} value={feed.id}>
                    {feed.name}
                  </option>
                ))}
                {!data.watchFeeds.length && <option value="">Veille manuelle</option>}
              </select>
            </label>
            <label className="is-wide">
              <span>Adresse</span>
              <input
                value={itemDraft.url}
                onChange={(event) => setItemDraft((current) => ({ ...current, url: event.target.value }))}
                placeholder="https://…"
              />
            </label>
            <label className="is-wide">
              <span>Résumé / angle</span>
              <textarea
                rows={2}
                value={itemDraft.excerpt}
                onChange={(event) => setItemDraft((current) => ({ ...current, excerpt: event.target.value }))}
                placeholder="Pourquoi cet article compte pour votre projet"
              />
            </label>
            <label>
              <span>Étiquettes (séparées par des virgules)</span>
              <input
                value={itemDraft.tags}
                onChange={(event) => setItemDraft((current) => ({ ...current, tags: event.target.value }))}
                placeholder="UX, Pilotage"
              />
            </label>
          </div>
          <div className="ws-watch-new-actions">
            <button type="button" className="ws-btn ws-btn--ghost" onClick={() => setItemFormOpen(false)}>
              Annuler
            </button>
            <button type="submit" className="ws-btn ws-btn--primary" disabled={!itemDraft.title.trim()}>
              Ajouter à la veille
            </button>
          </div>
        </form>
      )}

      {syncMessage && (
        <div className={`ws-watch-sync${syncing ? " is-loading" : ""}`}>
          <WIcon name={syncing ? "refresh" : "info"} size={15} />
          {syncMessage}
        </div>
      )}

      <div className="ws-watch-layout">
        <aside className="ws-watch-side">
          <section className="ws-card ws-watch-feeds">
            <div className="ws-card-head">
              <div>
                <h3>
                  <WIcon name="rss" size={16} />
                  Flux RSS
                </h3>
                <p className="ws-card-sub">Vos sources d'information</p>
              </div>
              <button
                type="button"
                className="ws-icon-btn"
                aria-label="Ajouter un flux"
                onClick={() => setFeedFormOpen((value) => !value)}
              >
                <WIcon name="plus" size={16} />
              </button>
            </div>

            {feedFormOpen && (
              <form
                className="ws-watch-feed-form"
                onSubmit={(event) => {
                  event.preventDefault();
                  submitFeed();
                }}
              >
                <input
                  value={feedDraft.name}
                  onChange={(event) => setFeedDraft((current) => ({ ...current, name: event.target.value }))}
                  placeholder="Nom du flux"
                  aria-label="Nom du flux"
                />
                <input
                  value={feedDraft.url}
                  onChange={(event) => setFeedDraft((current) => ({ ...current, url: event.target.value }))}
                  placeholder="https://exemple.fr/rss"
                  aria-label="Adresse du flux RSS"
                />
                <div className="ws-watch-feed-form-row">
                  <input
                    value={feedDraft.category}
                    onChange={(event) => setFeedDraft((current) => ({ ...current, category: event.target.value }))}
                    placeholder="Catégorie"
                    aria-label="Catégorie du flux"
                  />
                  <button type="submit" className="ws-btn ws-btn--primary ws-btn--sm">
                    Ajouter
                  </button>
                </div>
              </form>
            )}

            <div className="ws-watch-feed-list">
              <button
                type="button"
                className={`ws-watch-feed${feedFilter === "all" ? " is-active" : ""}`}
                onClick={() => setFeedFilter("all")}
              >
                <span className="ws-watch-feed-dot" style={{ background: "#14263D" }} />
                <span className="ws-watch-feed-copy">
                  <strong>Tous les flux</strong>
                  <small>{items.length} article{items.length > 1 ? "s" : ""}</small>
                </span>
              </button>
              {data.watchFeeds.map((feed) => {
                const feedItems = items.filter((item) => item.feedId === feed.id);
                return (
                  <div className={`ws-watch-feed-row${feedFilter === feed.id ? " is-active" : ""}`} key={feed.id}>
                    <button type="button" className="ws-watch-feed" onClick={() => setFeedFilter(feed.id)}>
                      <span className="ws-watch-feed-dot" style={{ background: feed.color }} />
                      <span className="ws-watch-feed-copy">
                        <strong>{feed.name}</strong>
                        <small>
                          {feed.category} · {feedItems.length} article{feedItems.length > 1 ? "s" : ""}
                        </small>
                      </span>
                    </button>
                    <div className="ws-watch-feed-actions">
                      <button
                        type="button"
                        aria-label={`Actualiser ${feed.name}`}
                        title="Actualiser ce flux"
                        onClick={() => void refreshFeed(feed)}
                        disabled={syncing}
                      >
                        <WIcon name="refresh" size={13} />
                      </button>
                      <button
                        type="button"
                        aria-label={`Supprimer ${feed.name}`}
                        title="Supprimer ce flux"
                        onClick={() => {
                          if (window.confirm(`Supprimer le flux « ${feed.name} » ? Les articles restent dans la veille.`)) {
                            removeWatchFeed(feed.id);
                            if (feedFilter === feed.id) setFeedFilter("all");
                          }
                        }}
                      >
                        <WIcon name="trash" size={13} />
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          </section>

          <section className="ws-card ws-watch-routine">
            <div className="ws-card-head">
              <div>
                <h3>Votre routine</h3>
                <p className="ws-card-sub">La règle des 3 minutes</p>
              </div>
              <span className="ws-badge ws-badge--orange">
                {Math.max(0, 15 - Math.round((progress / 100) * 15))} min
              </span>
            </div>
            <ul>
              <li>
                <span className="ws-watch-routine-dot" />
                Ouvrir la boîte de réception et supprimer ce qui ne sert pas.
              </li>
              <li>
                <span className="ws-watch-routine-dot" />
                Qualifier les articles qui touchent un client ou une décision.
              </li>
              <li>
                <span className="ws-watch-routine-dot" />
                Partager un résumé de trois lignes dans le compte-rendu de la semaine.
              </li>
            </ul>
            <div className="ws-watch-progress">
              <span style={{ width: `${progress}%` }} />
            </div>
            <small>{curated} article{curated > 1 ? "s" : ""} clôturé{curated > 1 ? "s" : ""} sur {items.length}</small>
          </section>
        </aside>

        <div className="ws-watch-main">
          <div className="ws-watch-toolbar">
            <div className="ws-field-search">
              <WIcon name="search" size={15} />
              <input
                type="search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Rechercher dans la veille…"
                aria-label="Rechercher dans la veille"
              />
            </div>
            <label className="ws-select">
              <WIcon name="tag" size={14} />
              <select value={tagFilter} onChange={(event) => setTagFilter(event.target.value)} aria-label="Filtrer par étiquette">
                <option value="all">Toutes les étiquettes</option>
                {tags.map((tag) => (
                  <option value={tag} key={tag}>
                    {tag}
                  </option>
                ))}
              </select>
            </label>
            <span className="ws-toolbar-count">{filtered.length} article{filtered.length > 1 ? "s" : ""}</span>
          </div>

          <div className="ws-watch-board">
            {STATUS_ORDER.map((status) => {
              const meta = WATCH_STATUS_META[status];
              const columnItems = filtered.filter((item) => item.status === status);
              return (
                <section
                  className={`ws-watch-col${dragOver === status ? " is-dragover" : ""}`}
                  key={status}
                  onDragOver={(event) => {
                    event.preventDefault();
                    setDragOver(status);
                  }}
                  onDragLeave={(event) => {
                    if (!event.currentTarget.contains(event.relatedTarget as Node)) setDragOver(null);
                  }}
                  onDrop={(event) => {
                    event.preventDefault();
                    const id = event.dataTransfer.getData("text/plain");
                    if (id) {
                      updateWatchItem(id, { status });
                      setDragOver(null);
                    }
                  }}
                >
                  <header>
                    <span className="ws-dot" style={{ background: meta.color }} />
                    <h3>{meta.label}</h3>
                    <span className="ws-watch-col-count">{columnItems.length}</span>
                  </header>
                  <p className="ws-watch-col-hint">
                    {status === "inbox" && "Fraîchement reçu, pas encore lu."}
                    {status === "reading" && "Lu, en cours de qualification."}
                    {status === "kept" && "Utile : à partager ou à garder."}
                    {status === "archived" && "Traité, la trace reste disponible."}
                  </p>
                  <div className="ws-watch-col-body">
                    {columnItems.length === 0 && (
                      <div className="ws-watch-empty">
                        <WIcon name="rss" size={16} />
                        <span>Déposez un article ici.</span>
                      </div>
                    )}
                    {columnItems.map((item) => {
                      const feed = feedOf(item);
                      return (
                        <article
                          className="ws-watch-card"
                          key={item.id}
                          draggable
                          onDragStart={(event) => {
                            event.dataTransfer.setData("text/plain", item.id);
                            event.dataTransfer.effectAllowed = "move";
                          }}
                          onDoubleClick={() => setSelectedId(item.id)}
                        >
                          <div className="ws-watch-card-meta">
                            <span className="ws-watch-feed-dot" style={{ background: feed?.color ?? "#6F7F91" }} />
                            <span>{item.source}</span>
                            <span>·</span>
                            <span>{formatShort(item.publishedAt)}</span>
                          </div>
                          <h4>
                            <button type="button" onClick={() => setSelectedId(item.id)}>
                              {item.title}
                            </button>
                          </h4>
                          {item.excerpt && <p>{item.excerpt}</p>}
                          <div className="ws-watch-card-tags">
                            {item.tags.map((tag) => (
                              <span key={tag}>{tag}</span>
                            ))}
                          </div>
                          <div className="ws-watch-card-foot">
                            <span className={`ws-watch-relevance is-${item.relevance}`} title={`Pertinence ${item.relevance}/3`}>
                              <i />
                              <i />
                              <i />
                            </span>
                            <span className="ws-watch-card-actions">
                              <button
                                type="button"
                                aria-label="Reculer d'une étape"
                                disabled={status === "inbox"}
                                onClick={() => moveItem(item, -1)}
                              >
                                <WIcon name="chevronLeft" size={13} />
                              </button>
                              <button
                                type="button"
                                aria-label="Avancer d'une étape"
                                disabled={status === "archived"}
                                onClick={() => moveItem(item, 1)}
                              >
                                <WIcon name="chevronRight" size={13} />
                              </button>
                              {item.url && (
                                <a
                                  href={item.url}
                                  target="_blank"
                                  rel="noreferrer"
                                  aria-label="Ouvrir l'article"
                                  title="Ouvrir l'article"
                                >
                                  <WIcon name="external" size={13} />
                                </a>
                              )}
                            </span>
                          </div>
                        </article>
                      );
                    })}
                  </div>
                </section>
              );
            })}
          </div>
        </div>
      </div>

      {selected && (
        <div
          className="ws-modal-scrim"
          role="dialog"
          aria-modal="true"
          aria-labelledby="watch-editor-title"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setSelectedId(null);
          }}
        >
          <div className="ws-modal ws-watch-editor">
            <div className="ws-task-modal-top">
              <div className="ws-task-modal-breadcrumb">
                <WIcon name="rss" size={15} />
                Fiche de veille
              </div>
              <button type="button" className="ws-icon-btn" aria-label="Fermer" onClick={() => setSelectedId(null)}>
                <WIcon name="close" size={18} />
              </button>
            </div>
            <div className="ws-watch-editor-body">
              <div className="ws-watch-editor-meta">
                <span className="ws-watch-feed-dot" style={{ background: feedOf(selected)?.color ?? "#6F7F91" }} />
                {selected.source} · publié le {formatShort(selected.publishedAt)}
              </div>
              <h3 id="watch-editor-title">{selected.title}</h3>
              <p className="ws-watch-editor-excerpt">{selected.excerpt}</p>
              <div className="ws-watch-editor-grid">
                <label className="ws-form-field">
                  <span>Statut de curation</span>
                  <select
                    value={selected.status}
                    onChange={(event) =>
                      updateWatchItem(selected.id, { status: event.target.value as WatchStatus })
                    }
                  >
                    {STATUS_ORDER.map((status) => (
                      <option value={status} key={status}>
                        {WATCH_STATUS_META[status].label}
                      </option>
                    ))}
                  </select>
                </label>
                <div className="ws-form-field">
                  <span>Pertinence</span>
                  <div className="ws-watch-editor-stars">
                    {[1, 2, 3].map((value) => (
                      <button
                        type="button"
                        key={value}
                        aria-label={`Pertinence ${value}`}
                        className={selected.relevance >= value ? "is-on" : ""}
                        onClick={() =>
                          updateWatchItem(selected.id, { relevance: value as 1 | 2 | 3 })
                        }
                      >
                        <WIcon name="star" size={17} />
                      </button>
                    ))}
                  </div>
                </div>
                <label className="ws-form-field is-wide">
                  <span>Étiquettes</span>
                  <div className="ws-watch-tag-edit">
                    {selected.tags.map((tag) => (
                      <span key={tag}>
                        {tag}
                        <button
                          type="button"
                          aria-label={`Retirer ${tag}`}
                          onClick={() =>
                            updateWatchItem(selected.id, {
                              tags: selected.tags.filter((value) => value !== tag),
                            })
                          }
                        >
                          <WIcon name="close" size={11} />
                        </button>
                      </span>
                    ))}
                    <input
                      value={tagDraft}
                      onChange={(event) => setTagDraft(event.target.value)}
                      placeholder="Ajouter une étiquette"
                      onKeyDown={(event) => {
                        if (event.key === "Enter" && tagDraft.trim()) {
                          event.preventDefault();
                          updateWatchItem(selected.id, {
                            tags: Array.from(new Set([...selected.tags, tagDraft.trim()])),
                          });
                          setTagDraft("");
                        }
                      }}
                    />
                  </div>
                </label>
                <label className="ws-form-field is-wide">
                  <span>Note de curation</span>
                  <textarea
                    rows={5}
                    value={selected.notes}
                    placeholder="Ce que cela change, pour qui, et la prochaine action…"
                    onChange={(event) => updateWatchItem(selected.id, { notes: event.target.value })}
                  />
                </label>
              </div>
            </div>
            <div className="ws-task-modal-foot">
              <button
                type="button"
                className="ws-btn ws-btn--danger-text"
                onClick={() => {
                  if (window.confirm("Supprimer cet article de la veille ?")) {
                    removeWatchItem(selected.id);
                    setSelectedId(null);
                  }
                }}
              >
                <WIcon name="trash" size={15} />
                Supprimer
              </button>
              <div className="ws-task-foot-actions">
                {selected.url && (
                  <a className="ws-btn ws-btn--ghost" href={selected.url} target="_blank" rel="noreferrer">
                    <WIcon name="external" size={15} />
                    Lire l&apos;article
                  </a>
                )}
                <button type="button" className="ws-btn ws-btn--primary" onClick={() => setSelectedId(null)}>
                  Terminer
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
