"use client";

import { useMemo, useState } from "react";
import { useWorkspace } from "../workspace-context";
import { WIcon } from "../ws-icons";
import {
  QUOTE_STATUS_META,
  STATUS_META,
  addDays,
  formatEuro,
  formatShort,
  quoteTotal,
  uid,
  type Client,
  type Product,
  type Quote,
  type QuoteStatus,
} from "@/lib/workspace-data";

const TODAY = "2026-11-27";
type CrmTab = "clients" | "products" | "quotes";

const EMPTY_CLIENT = {
  name: "",
  contact: "",
  email: "",
  phone: "",
  city: "",
  segment: "PME",
};

const EMPTY_PRODUCT = {
  name: "",
  category: "Logiciel",
  price: 0,
  unit: "forfait",
  description: "",
};

export function CrmView() {
  const {
    data,
    setView,
    openTask,
    notify,
    addClient,
    deleteClient,
    addProduct,
    deleteProduct,
    addQuote,
    updateQuote,
    deleteQuote,
  } = useWorkspace();

  const [tab, setTab] = useState<CrmTab>("clients");
  const [clientFormOpen, setClientFormOpen] = useState(false);
  const [productFormOpen, setProductFormOpen] = useState(false);
  const [quoteFormOpen, setQuoteFormOpen] = useState(false);
  const [clientDraft, setClientDraft] = useState(EMPTY_CLIENT);
  const [productDraft, setProductDraft] = useState(EMPTY_PRODUCT);
  const [quoteDraft, setQuoteDraft] = useState({ clientId: data.clients[0]?.id ?? "", title: "" });
  const [selectedQuoteId, setSelectedQuoteId] = useState<string | null>(data.quotes[0]?.id ?? null);
  const [lineProduct, setLineProduct] = useState(data.products[0]?.id ?? "");
  const [query, setQuery] = useState("");

  const selectedQuote = data.quotes.find((quote) => quote.id === selectedQuoteId) ?? null;
  const acceptedRevenue = data.quotes
    .filter((quote) => quote.status === "accepté")
    .reduce((sum, quote) => sum + quoteTotal(quote), 0);
  const pending = data.quotes.filter((quote) => quote.status === "envoyé").length;
  const pipeline = data.quotes
    .filter((quote) => quote.status === "envoyé" || quote.status === "brouillon")
    .reduce((sum, quote) => sum + quoteTotal(quote), 0);

  const filteredClients = useMemo(() => {
    if (!query.trim()) return data.clients;
    const term = query.trim().toLowerCase();
    return data.clients.filter(
      (client) =>
        client.name.toLowerCase().includes(term) ||
        client.contact.toLowerCase().includes(term) ||
        client.city.toLowerCase().includes(term),
    );
  }, [data.clients, query]);
  const filteredProducts = useMemo(() => {
    if (!query.trim()) return data.products;
    const term = query.trim().toLowerCase();
    return data.products.filter(
      (product) =>
        product.name.toLowerCase().includes(term) ||
        product.category.toLowerCase().includes(term),
    );
  }, [data.products, query]);
  const filteredQuotes = useMemo(() => {
    if (!query.trim()) return data.quotes;
    const term = query.trim().toLowerCase();
    return data.quotes.filter((quote) => {
      const client = data.clients.find((entry) => entry.id === quote.clientId);
      return (
        quote.number.toLowerCase().includes(term) ||
        quote.title.toLowerCase().includes(term) ||
        (client?.name ?? "").toLowerCase().includes(term)
      );
    });
  }, [data.clients, data.quotes, query]);

  const tasksFor = (field: "clientId" | "productId" | "quoteId", id: string) =>
    data.tasks.filter((task) => task[field] === id);

  const submitClient = () => {
    if (!clientDraft.name.trim()) {
      notify("Donnez un nom au client.");
      return;
    }
    const colors = ["#d8d3f0", "#d5e2f2", "#f2d7e2", "#cfe3d4", "#f2d6c1"];
    const client: Client = {
      id: uid("c"),
      ...clientDraft,
      name: clientDraft.name.trim(),
      color: colors[data.clients.length % colors.length],
    };
    addClient(client);
    setClientDraft(EMPTY_CLIENT);
    setClientFormOpen(false);
    notify(`Client « ${client.name} » créé.`);
  };

  const submitProduct = () => {
    if (!productDraft.name.trim()) {
      notify("Donnez un nom au produit.");
      return;
    }
    const product: Product = {
      id: uid("pr"),
      ...productDraft,
      name: productDraft.name.trim(),
      price: Math.max(0, Number(productDraft.price) || 0),
    };
    addProduct(product);
    setProductDraft(EMPTY_PRODUCT);
    setProductFormOpen(false);
    setLineProduct(product.id);
    notify(`Produit « ${product.name} » créé.`);
  };

  const submitQuote = () => {
    if (!quoteDraft.clientId) {
      notify("Choisissez un client.");
      return;
    }
    const quote: Quote = {
      id: uid("q"),
      number: `GP-2026-${String(44 + data.quotes.length).padStart(3, "0")}`,
      clientId: quoteDraft.clientId,
      title: quoteDraft.title.trim() || "Nouveau devis",
      status: "brouillon",
      date: TODAY,
      validUntil: addDays(TODAY, 30),
      lines: [],
      notes: "",
    };
    addQuote(quote);
    setSelectedQuoteId(quote.id);
    setQuoteDraft({ clientId: data.clients[0]?.id ?? "", title: "" });
    setQuoteFormOpen(false);
    setTab("quotes");
    notify(`Devis ${quote.number} créé.`);
  };

  const addLine = () => {
    if (!selectedQuote || !lineProduct) return;
    const product = data.products.find((entry) => entry.id === lineProduct);
    if (!product) return;
    updateQuote(selectedQuote.id, {
      lines: [
        ...selectedQuote.lines,
        {
          id: uid("ql"),
          productId: product.id,
          label: product.name,
          qty: 1,
          unitPrice: product.price,
          discount: 0,
        },
      ],
    });
  };

  return (
    <div className="ws-view ws-crm">
      <div className="ws-view-head">
        <div>
          <h2>Gestion Plus</h2>
          <p>
            Reliez vos étapes à un client, un produit ou un devis. Les données restent dans le
            projet.
          </p>
          <span className="ws-live-pill">
            <i />
            {data.clients.length} clients · {data.quotes.length} devis ·{" "}
            {data.tasks.filter((task) => task.clientId || task.quoteId).length} tâches reliées
          </span>
        </div>
        <div className="ws-view-actions">
          <button type="button" className="ws-btn ws-btn--ghost" onClick={() => setView("kanban")}>
            <WIcon name="board" size={16} />
            Voir les tâches
          </button>
          <button
            type="button"
            className="ws-btn ws-btn--primary"
            onClick={() => {
              if (tab === "clients") setClientFormOpen(true);
              else if (tab === "products") setProductFormOpen(true);
              else setQuoteFormOpen(true);
            }}
          >
            <WIcon name="plus" size={16} />
            {tab === "clients" ? "Nouveau client" : tab === "products" ? "Nouveau produit" : "Nouveau devis"}
          </button>
        </div>
      </div>

      <div className="ws-crm-stats">
        <article>
          <span className="ws-crm-stat-icon is-green">
            <WIcon name="euro" size={18} />
          </span>
          <div>
            <strong>{formatEuro(acceptedRevenue)}</strong>
            <small>devis acceptés</small>
          </div>
        </article>
        <article>
          <span className="ws-crm-stat-icon is-orange">
            <WIcon name="fileEuro" size={18} />
          </span>
          <div>
            <strong>{formatEuro(pipeline)}</strong>
            <small>{pending} devis en attente</small>
          </div>
        </article>
        <article>
          <span className="ws-crm-stat-icon is-blue">
            <WIcon name="building" size={18} />
          </span>
          <div>
            <strong>{data.clients.length}</strong>
            <small>clients actifs</small>
          </div>
        </article>
        <article>
          <span className="ws-crm-stat-icon is-purple">
            <WIcon name="box" size={18} />
          </span>
          <div>
            <strong>{data.products.length}</strong>
            <small>produits et services</small>
          </div>
        </article>
      </div>

      <div className="ws-crm-tabs">
        <div className="ws-crm-tabbar" role="tablist" aria-label="Données Gestion Plus">
          {[
            { id: "clients" as const, label: "Clients", count: data.clients.length, icon: "building" },
            { id: "products" as const, label: "Produits", count: data.products.length, icon: "box" },
            { id: "quotes" as const, label: "Devis", count: data.quotes.length, icon: "fileEuro" },
          ].map((entry) => (
            <button
              type="button"
              role="tab"
              aria-selected={tab === entry.id}
              key={entry.id}
              className={tab === entry.id ? "is-active" : ""}
              onClick={() => {
                setTab(entry.id);
                setQuery("");
              }}
            >
              <WIcon name={entry.icon} size={15} />
              {entry.label}
              <span>{entry.count}</span>
            </button>
          ))}
        </div>
        <div className="ws-field-search ws-crm-search">
          <WIcon name="search" size={15} />
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Rechercher…"
            aria-label="Rechercher dans Gestion Plus"
          />
        </div>
      </div>

      {tab === "clients" && (
        <div className="ws-crm-clients">
          {filteredClients.map((client) => {
            const linked = tasksFor("clientId", client.id);
            const quotes = data.quotes.filter((quote) => quote.clientId === client.id);
            const revenue = quotes
              .filter((quote) => quote.status === "accepté")
              .reduce((sum, quote) => sum + quoteTotal(quote), 0);
            return (
              <article className="ws-card ws-crm-client" key={client.id}>
                <div className="ws-crm-client-head">
                  <span className="ws-avatar ws-avatar--xl" style={{ background: client.color }}>
                    {client.name
                      .split(" ")
                      .map((part) => part[0])
                      .slice(0, 2)
                      .join("")}
                  </span>
                  <div>
                    <h3>{client.name}</h3>
                    <span className="ws-crm-segment">{client.segment}</span>
                  </div>
                  <button
                    type="button"
                    className="ws-icon-btn"
                    aria-label={`Supprimer ${client.name}`}
                    onClick={() => {
                      if (window.confirm(`Supprimer le client « ${client.name} » ? Les tâches seront détachées.`)) {
                        deleteClient(client.id);
                        notify("Client supprimé.");
                      }
                    }}
                  >
                    <WIcon name="trash" size={15} />
                  </button>
                </div>
                <dl className="ws-crm-client-facts">
                  <div>
                    <dt>Contact</dt>
                    <dd>{client.contact || "—"}</dd>
                  </div>
                  <div>
                    <dt>Ville</dt>
                    <dd>{client.city || "—"}</dd>
                  </div>
                  <div>
                    <dt>E-mail</dt>
                    <dd>
                      {client.email ? <a href={`mailto:${client.email}`}>{client.email}</a> : "—"}
                    </dd>
                  </div>
                </dl>
                <div className="ws-crm-client-stats">
                  <span>
                    <strong>{linked.length}</strong> tâche{linked.length > 1 ? "s" : ""} liée{linked.length > 1 ? "s" : ""}
                  </span>
                  <span>
                    <strong>{quotes.length}</strong> devis
                  </span>
                  <span>
                    <strong>{formatEuro(revenue)}</strong> signés
                  </span>
                </div>
                {linked.length > 0 && (
                  <div className="ws-crm-linked">
                    {linked.slice(0, 3).map((task) => (
                      <button type="button" key={task.id} onClick={() => openTask(task.id)}>
                        <span className="ws-dot" style={{ background: STATUS_META[task.status].color }} />
                        {task.title}
                        <span>{task.progress} %</span>
                      </button>
                    ))}
                  </div>
                )}
              </article>
            );
          })}
          {filteredClients.length === 0 && (
            <p className="ws-crm-empty">
              <WIcon name="building" size={18} />
              Aucun client ne correspond. Créez-en un pour relier vos tâches.
            </p>
          )}
        </div>
      )}

      {tab === "products" && (
        <div className="ws-card ws-crm-products">
          <table>
            <thead>
              <tr>
                <th>Produit / service</th>
                <th>Catégorie</th>
                <th>Prix</th>
                <th>Unité</th>
                <th>Tâches</th>
                <th aria-label="Actions" />
              </tr>
            </thead>
            <tbody>
              {filteredProducts.map((product) => {
                const linked = tasksFor("productId", product.id);
                return (
                  <tr key={product.id}>
                    <td>
                      <strong>{product.name}</strong>
                      <small>{product.description}</small>
                    </td>
                    <td>
                      <span className="ws-crm-tag">{product.category}</span>
                    </td>
                    <td>{formatEuro(product.price)}</td>
                    <td>{product.unit}</td>
                    <td>
                      {linked.length}
                      {linked.length > 0 && (
                        <span className="ws-crm-product-tasks">
                          {linked.slice(0, 2).map((task) => (
                            <button key={task.id} type="button" onClick={() => openTask(task.id)}>
                              {task.title}
                            </button>
                          ))}
                        </span>
                      )}
                    </td>
                    <td>
                      <button
                        type="button"
                        className="ws-icon-btn"
                        aria-label={`Supprimer ${product.name}`}
                        onClick={() => {
                          if (window.confirm(`Supprimer le produit « ${product.name} » ?`)) {
                            deleteProduct(product.id);
                            notify("Produit supprimé.");
                          }
                        }}
                      >
                        <WIcon name="trash" size={15} />
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {filteredProducts.length === 0 && (
            <p className="ws-crm-empty">
              <WIcon name="box" size={18} />
              Aucun produit. Ajoutez votre première offre.
            </p>
          )}
        </div>
      )}

      {tab === "quotes" && (
        <div className="ws-crm-quotes">
          <div className="ws-card ws-crm-quote-list">
            <div className="ws-crm-quote-list-head">
              <strong>{filteredQuotes.length} devis</strong>
              <span>{formatEuro(pipeline)} en cours</span>
            </div>
            {filteredQuotes.map((quote) => {
              const client = data.clients.find((entry) => entry.id === quote.clientId);
              const meta = QUOTE_STATUS_META[quote.status];
              return (
                <button
                  type="button"
                  key={quote.id}
                  className={`ws-crm-quote-row${selectedQuoteId === quote.id ? " is-active" : ""}`}
                  onClick={() => setSelectedQuoteId(quote.id)}
                >
                  <span className="ws-crm-quote-number">{quote.number}</span>
                  <span className="ws-crm-quote-copy">
                    <strong>{quote.title}</strong>
                    <small>
                      {client?.name ?? "Client supprimé"} · valable jusqu'au {formatShort(quote.validUntil)}
                    </small>
                  </span>
                  <span className="ws-crm-quote-total">{formatEuro(quoteTotal(quote))}</span>
                  <span className="ws-crm-status" style={{ color: meta.color, background: meta.soft }}>
                    {meta.label}
                  </span>
                </button>
              );
            })}
            {filteredQuotes.length === 0 && (
              <p className="ws-crm-empty">
                <WIcon name="fileEuro" size={18} />
                Aucun devis pour l'instant.
              </p>
            )}
          </div>

          {selectedQuote ? (
            <article className="ws-card ws-crm-quote-detail">
              <div className="ws-crm-quote-detail-head">
                <div>
                  <span className="ws-crm-quote-number">{selectedQuote.number}</span>
                  <h3>{selectedQuote.title}</h3>
                  <p>
                    {data.clients.find((client) => client.id === selectedQuote.clientId)?.name ?? "Client supprimé"}
                  </p>
                </div>
                <select
                  value={selectedQuote.status}
                  className="ws-crm-status-select"
                  aria-label="Statut du devis"
                  onChange={(event) =>
                    updateQuote(selectedQuote.id, { status: event.target.value as QuoteStatus })
                  }
                >
                  {(Object.keys(QUOTE_STATUS_META) as QuoteStatus[]).map((status) => (
                    <option value={status} key={status}>
                      {QUOTE_STATUS_META[status].label}
                    </option>
                  ))}
                </select>
              </div>

              <div className="ws-crm-quote-dates">
                <label>
                  <span>Émis le</span>
                  <input
                    type="date"
                    value={selectedQuote.date}
                    onChange={(event) => updateQuote(selectedQuote.id, { date: event.target.value })}
                  />
                </label>
                <label>
                  <span>Valable jusqu'au</span>
                  <input
                    type="date"
                    value={selectedQuote.validUntil}
                    onChange={(event) => updateQuote(selectedQuote.id, { validUntil: event.target.value })}
                  />
                </label>
                <label>
                  <span>Client</span>
                  <select
                    value={selectedQuote.clientId}
                    onChange={(event) => updateQuote(selectedQuote.id, { clientId: event.target.value })}
                  >
                    {data.clients.map((client) => (
                      <option value={client.id} key={client.id}>
                        {client.name}
                      </option>
                    ))}
                  </select>
                </label>
              </div>

              <div className="ws-crm-lines">
                <div className="ws-crm-lines-head">
                  <span>Prestation</span>
                  <span>Qté</span>
                  <span>Prix unitaire</span>
                  <span>Remise</span>
                  <span>Total</span>
                  <span />
                </div>
                {selectedQuote.lines.map((line) => (
                  <div className="ws-crm-line" key={line.id}>
                    <span className="ws-crm-line-label">
                      {line.label}
                      <small>{line.productId}</small>
                    </span>
                    <input
                      type="number"
                      min={1}
                      value={line.qty}
                      aria-label={`Quantité ${line.label}`}
                      onChange={(event) =>
                        updateQuote(selectedQuote.id, {
                          lines: selectedQuote.lines.map((item) =>
                            item.id === line.id
                              ? { ...item, qty: Math.max(1, Number(event.target.value) || 1) }
                              : item,
                          ),
                        })
                      }
                    />
                    <input
                      type="number"
                      min={0}
                      step={100}
                      value={line.unitPrice}
                      aria-label={`Prix ${line.label}`}
                      onChange={(event) =>
                        updateQuote(selectedQuote.id, {
                          lines: selectedQuote.lines.map((item) =>
                            item.id === line.id
                              ? { ...item, unitPrice: Math.max(0, Number(event.target.value) || 0) }
                              : item,
                          ),
                        })
                      }
                    />
                    <input
                      type="number"
                      min={0}
                      max={100}
                      value={line.discount}
                      aria-label={`Remise ${line.label}`}
                      onChange={(event) =>
                        updateQuote(selectedQuote.id, {
                          lines: selectedQuote.lines.map((item) =>
                            item.id === line.id
                              ? { ...item, discount: Math.min(100, Math.max(0, Number(event.target.value) || 0)) }
                              : item,
                          ),
                        })
                      }
                    />
                    <span className="ws-crm-line-total">
                      {formatEuro(line.qty * line.unitPrice * (1 - line.discount / 100))}
                    </span>
                    <button
                      type="button"
                      className="ws-icon-btn"
                      aria-label={`Retirer ${line.label}`}
                      onClick={() =>
                        updateQuote(selectedQuote.id, {
                          lines: selectedQuote.lines.filter((item) => item.id !== line.id),
                        })
                      }
                    >
                      <WIcon name="close" size={14} />
                    </button>
                  </div>
                ))}
                <div className="ws-crm-line-add">
                  <select
                    value={lineProduct}
                    onChange={(event) => setLineProduct(event.target.value)}
                    aria-label="Produit à ajouter"
                  >
                    {data.products.map((product) => (
                      <option value={product.id} key={product.id}>
                        {product.name} · {formatEuro(product.price)}
                      </option>
                    ))}
                  </select>
                  <button type="button" className="ws-btn ws-btn--ghost ws-btn--sm" onClick={addLine}>
                    <WIcon name="plus" size={14} />
                    Ajouter une ligne
                  </button>
                </div>
                <div className="ws-crm-quote-total-row">
                  <span>Total HT</span>
                  <strong>{formatEuro(quoteTotal(selectedQuote))}</strong>
                </div>
              </div>

              <label className="ws-form-field">
                <span>Notes du devis</span>
                <textarea
                  rows={3}
                  value={selectedQuote.notes}
                  onChange={(event) => updateQuote(selectedQuote.id, { notes: event.target.value })}
                  placeholder="Conditions, options, points à valider…"
                />
              </label>

              <div className="ws-crm-quote-foot">
                <div>
                  {data.tasks.filter((task) => task.quoteId === selectedQuote.id).map((task) => (
                    <button
                      type="button"
                      key={task.id}
                      className="ws-crm-task-chip"
                      onClick={() => openTask(task.id)}
                    >
                      <WIcon name="link" size={12} />
                      {task.title}
                    </button>
                  ))}
                </div>
                <button
                  type="button"
                  className="ws-btn ws-btn--danger-text ws-btn--sm"
                  onClick={() => {
                    if (window.confirm(`Supprimer le devis ${selectedQuote.number} ?`)) {
                      deleteQuote(selectedQuote.id);
                      setSelectedQuoteId(null);
                      notify("Devis supprimé.");
                    }
                  }}
                >
                  <WIcon name="trash" size={14} />
                  Supprimer
                </button>
              </div>
            </article>
          ) : (
            <article className="ws-card ws-crm-quote-detail ws-crm-empty-detail">
              <WIcon name="fileEuro" size={26} />
              <h3>Sélectionnez un devis</h3>
              <p>Choisissez un devis à gauche pour voir ses lignes, son statut et les tâches liées.</p>
            </article>
          )}
        </div>
      )}

      {clientFormOpen && (
        <div
          className="ws-modal-scrim"
          role="dialog"
          aria-modal="true"
          aria-label="Nouveau client"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setClientFormOpen(false);
          }}
        >
          <form
            className="ws-modal ws-crm-form"
            onSubmit={(event) => {
              event.preventDefault();
              submitClient();
            }}
          >
            <div className="ws-task-modal-top">
              <div className="ws-task-modal-breadcrumb">
                <WIcon name="building" size={15} />
                Nouveau client
              </div>
              <button type="button" className="ws-icon-btn" aria-label="Fermer" onClick={() => setClientFormOpen(false)}>
                <WIcon name="close" size={18} />
              </button>
            </div>
            <div className="ws-crm-form-body">
              <label className="ws-form-field">
                <span>Nom de la société</span>
                <input
                  value={clientDraft.name}
                  autoFocus
                  onChange={(event) => setClientDraft((current) => ({ ...current, name: event.target.value }))}
                  placeholder="Atelier, groupe, collectivité…"
                />
              </label>
              <label className="ws-form-field">
                <span>Contact</span>
                <input
                  value={clientDraft.contact}
                  onChange={(event) => setClientDraft((current) => ({ ...current, contact: event.target.value }))}
                  placeholder="Prénom Nom"
                />
              </label>
              <label className="ws-form-field">
                <span>E-mail</span>
                <input
                  type="email"
                  value={clientDraft.email}
                  onChange={(event) => setClientDraft((current) => ({ ...current, email: event.target.value }))}
                  placeholder="contact@exemple.fr"
                />
              </label>
              <label className="ws-form-field">
                <span>Téléphone</span>
                <input
                  value={clientDraft.phone}
                  onChange={(event) => setClientDraft((current) => ({ ...current, phone: event.target.value }))}
                  placeholder="01 00 00 00 00"
                />
              </label>
              <label className="ws-form-field">
                <span>Ville</span>
                <input
                  value={clientDraft.city}
                  onChange={(event) => setClientDraft((current) => ({ ...current, city: event.target.value }))}
                  placeholder="Paris"
                />
              </label>
              <label className="ws-form-field">
                <span>Segment</span>
                <select
                  value={clientDraft.segment}
                  onChange={(event) => setClientDraft((current) => ({ ...current, segment: event.target.value }))}
                >
                  {["PME", "Grand compte", "Agence", "Studio", "Coopérative", "Secteur public"].map((segment) => (
                    <option value={segment} key={segment}>
                      {segment}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <div className="ws-task-modal-foot">
              <span />
              <div className="ws-task-foot-actions">
                <button type="button" className="ws-btn ws-btn--ghost" onClick={() => setClientFormOpen(false)}>
                  Annuler
                </button>
                <button type="submit" className="ws-btn ws-btn--primary">
                  Créer le client
                </button>
              </div>
            </div>
          </form>
        </div>
      )}

      {productFormOpen && (
        <div
          className="ws-modal-scrim"
          role="dialog"
          aria-modal="true"
          aria-label="Nouveau produit"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setProductFormOpen(false);
          }}
        >
          <form
            className="ws-modal ws-crm-form"
            onSubmit={(event) => {
              event.preventDefault();
              submitProduct();
            }}
          >
            <div className="ws-task-modal-top">
              <div className="ws-task-modal-breadcrumb">
                <WIcon name="box" size={15} />
                Nouveau produit ou service
              </div>
              <button type="button" className="ws-icon-btn" aria-label="Fermer" onClick={() => setProductFormOpen(false)}>
                <WIcon name="close" size={18} />
              </button>
            </div>
            <div className="ws-crm-form-body">
              <label className="ws-form-field">
                <span>Nom</span>
                <input
                  value={productDraft.name}
                  autoFocus
                  onChange={(event) => setProductDraft((current) => ({ ...current, name: event.target.value }))}
                  placeholder="Licence, formation, accompagnement…"
                />
              </label>
              <label className="ws-form-field">
                <span>Catégorie</span>
                <select
                  value={productDraft.category}
                  onChange={(event) => setProductDraft((current) => ({ ...current, category: event.target.value }))}
                >
                  {["Logiciel", "Service", "Formation", "Conseil", "Autre"].map((category) => (
                    <option value={category} key={category}>
                      {category}
                    </option>
                  ))}
                </select>
              </label>
              <label className="ws-form-field">
                <span>Prix (€)</span>
                <input
                  type="number"
                  min={0}
                  step={100}
                  value={productDraft.price}
                  onChange={(event) =>
                    setProductDraft((current) => ({ ...current, price: Number(event.target.value) }))
                  }
                />
              </label>
              <label className="ws-form-field">
                <span>Unité</span>
                <input
                  value={productDraft.unit}
                  onChange={(event) => setProductDraft((current) => ({ ...current, unit: event.target.value }))}
                  placeholder="forfait, an, session…"
                />
              </label>
              <label className="ws-form-field ws-form-field--wide">
                <span>Description</span>
                <textarea
                  rows={3}
                  value={productDraft.description}
                  onChange={(event) =>
                    setProductDraft((current) => ({ ...current, description: event.target.value }))
                  }
                  placeholder="Ce que comprend l'offre"
                />
              </label>
            </div>
            <div className="ws-task-modal-foot">
              <span />
              <div className="ws-task-foot-actions">
                <button type="button" className="ws-btn ws-btn--ghost" onClick={() => setProductFormOpen(false)}>
                  Annuler
                </button>
                <button type="submit" className="ws-btn ws-btn--primary">
                  Créer le produit
                </button>
              </div>
            </div>
          </form>
        </div>
      )}

      {quoteFormOpen && (
        <div
          className="ws-modal-scrim"
          role="dialog"
          aria-modal="true"
          aria-label="Nouveau devis"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setQuoteFormOpen(false);
          }}
        >
          <form
            className="ws-modal ws-crm-form"
            onSubmit={(event) => {
              event.preventDefault();
              submitQuote();
            }}
          >
            <div className="ws-task-modal-top">
              <div className="ws-task-modal-breadcrumb">
                <WIcon name="fileEuro" size={15} />
                Nouveau devis
              </div>
              <button type="button" className="ws-icon-btn" aria-label="Fermer" onClick={() => setQuoteFormOpen(false)}>
                <WIcon name="close" size={18} />
              </button>
            </div>
            <div className="ws-crm-form-body">
              <label className="ws-form-field">
                <span>Client</span>
                <select
                  value={quoteDraft.clientId}
                  onChange={(event) => setQuoteDraft((current) => ({ ...current, clientId: event.target.value }))}
                >
                  {data.clients.map((client) => (
                    <option value={client.id} key={client.id}>
                      {client.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="ws-form-field">
                <span>Objet</span>
                <input
                  value={quoteDraft.title}
                  onChange={(event) => setQuoteDraft((current) => ({ ...current, title: event.target.value }))}
                  placeholder="Déploiement, formation, audit…"
                />
              </label>
              <p className="ws-crm-form-hint">
                Le devis est créé en brouillon avec les dates du jour. Ajoutez ensuite les lignes
                et le statut depuis le détail.
              </p>
            </div>
            <div className="ws-task-modal-foot">
              <span />
              <div className="ws-task-foot-actions">
                <button type="button" className="ws-btn ws-btn--ghost" onClick={() => setQuoteFormOpen(false)}>
                  Annuler
                </button>
                <button type="submit" className="ws-btn ws-btn--primary">
                  Créer le devis
                </button>
              </div>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
