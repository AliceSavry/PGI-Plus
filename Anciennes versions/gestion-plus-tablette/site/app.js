/* Gestion Plus — interface navigateur.
   Même dossier JSON que l'application de bureau, servie par webapp.py. */
(() => {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  const state = {
    boot: null,
    view: "dashboard",
    params: {},
    partners: [],
    items: [],
    documents: [],
    commitments: [],
    stock: null,
    assistant: null,
    assistantHistory: [],
    partnerFilters: {},
    itemFilters: {},
    docFilters: {},
    loading: false,
  };

  const MONTHS = ["janv.", "févr.", "mars", "avr.", "mai", "juin",
                  "juil.", "août", "sept.", "oct.", "nov.", "déc."];
  const eur2 = new Intl.NumberFormat("fr-FR", {
    style: "currency", currency: "EUR", minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  const eur3 = new Intl.NumberFormat("fr-FR", {
    style: "currency", currency: "EUR", minimumFractionDigits: 3,
    maximumFractionDigits: 3,
  });
  const numFmt = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 4 });

  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, ch => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[ch]));
  }
  function money(v, three) {
    const n = Number(v || 0);
    return (three ? eur3 : eur2).format(Number.isFinite(n) ? n : 0);
  }
  function num(v) {
    const n = Number(v || 0);
    return numFmt.format(Number.isFinite(n) ? n : 0);
  }
  // Valeur d'un <input type="number"> : point décimal, jamais la virgule
  // française (un navigateur refuserait « 418,8 »).
  function numInput(v, digits = 5) {
    const n = Number(v || 0);
    const safe = Number.isFinite(n) ? n : 0;
    return safe.toFixed(digits).replace(/\.?0+$/, "") || "0";
  }
  function dateFr(value) {
    if (!value) return "—";
    const raw = String(value).slice(0, 10);
    const parts = raw.split("-");
    if (parts.length !== 3) return esc(value);
    return `${parts[2]}/${parts[1]}/${parts[0]}`;
  }
  function today() {
    const d = new Date();
    const p = n => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
  }
  function debounce(fn, ms) {
    let timer = null;
    return (...args) => {
      clearTimeout(timer);
      timer = setTimeout(() => fn(...args), ms);
    };
  }

  function toast(message, kind = "success") {
    const root = $("#toasts");
    const el = document.createElement("div");
    el.className = `toast ${kind === "error" ? "error" : kind === "success" ? "success" : ""}`;
    el.textContent = message;
    root.appendChild(el);
    setTimeout(() => el.remove(), 4600);
  }

  function setLoading(flag) {
    state.loading = flag;
    const view = $("#view");
    if (flag) view.innerHTML = `<div class="empty"><span class="spinner"></span><div style="margin-top:9px">Chargement…</div></div>`;
  }

  function downloadSelectionCsv(filename, headers, rows) {
    const escapeCell = value => {
      const text = value === null || value === undefined ? "" : String(value);
      return /[;"\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
    };
    const lines = [headers, ...rows].map(row => row.map(escapeCell).join(";"));
    const blob = new Blob(["\ufeff" + lines.join("\r\n")], { type: "text/csv;charset=utf-8" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    setTimeout(() => { URL.revokeObjectURL(link.href); link.remove(); }, 500);
  }

  async function api(path, options = {}) {
    const init = { method: options.method || "GET", headers: {} };
    if (options.body !== undefined) {
      init.headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(options.body);
    }
    const response = await fetch(path, init);
    let payload = {};
    try { payload = await response.json(); } catch (e) { payload = {}; }
    if (!response.ok || payload.ok === false) {
      const error = new Error(payload.error || `Erreur ${response.status}`);
      error.payload = payload;
      error.status = response.status;
      throw error;
    }
    return payload;
  }

  function modal({ title, subtitle = "", body = "", footer = "", wide = false,
                   narrow = false, onClose = null }) {
    closeModal();
    const root = $("#modal-root");
    root.innerHTML = `
      <div class="modal-backdrop">
        <div class="modal ${wide ? "wide" : ""} ${narrow ? "narrow" : ""}" role="dialog" aria-modal="true">
          <div class="modal-head">
            <div><h2>${esc(title)}</h2>${subtitle ? `<p>${esc(subtitle)}</p>` : ""}</div>
            <button class="modal-close" aria-label="Fermer">×</button>
          </div>
          <div class="modal-body">${body}</div>
          ${footer ? `<div class="modal-foot">${footer}</div>` : ""}
        </div>
      </div>`;
    const backdrop = $(".modal-backdrop", root);
    backdrop.addEventListener("click", (event) => {
      if (event.target === backdrop) {
        closeModal();
        if (onClose) onClose();
      }
    });
    $(".modal-close", root).addEventListener("click", () => {
      closeModal();
      if (onClose) onClose();
    });
    document.addEventListener("keydown", escClose, { once: true });
    return $(".modal", root);
  }

  function escClose(event) {
    if (event.key === "Escape") closeModal();
  }

  function closeModal() {
    $("#modal-root").innerHTML = "";
  }

  function confirmAction({ title, message, confirmLabel = "Valider le document",
                           subtitle = "" }) {
    return new Promise((resolve) => {
      let settled = false;
      const finish = (value) => {
        if (settled) return;
        settled = true;
        closeModal();
        resolve(value);
      };
      modal({
        title,
        subtitle,
        body: `<p style="white-space:pre-line;line-height:1.55">${esc(message)}</p>
               <div class="notice" style="margin-top:12px">Cette validation est un acte
               définitif : elle attribue le numéro définitif et scelle la pièce.</div>`,
        footer: `<button class="secondary-button" data-cancel>Annuler</button>
                 <button class="primary-button" data-confirm>${esc(confirmLabel)}</button>`,
        onClose: () => finish(false),
      });
      $("[data-confirm]").addEventListener("click", () => finish(true));
      $("[data-cancel]").addEventListener("click", () => finish(false));
      document.addEventListener("keydown", function onEscape(event) {
        if (event.key === "Escape") {
          document.removeEventListener("keydown", onEscape);
          finish(false);
        }
      });
    });
  }

  function matchFieldFilters(row, filters, mapping = {}) {
    for (const [key, value] of Object.entries(filters || {})) {
      const needle = String(value || "").trim().toLocaleLowerCase("fr");
      if (!needle) continue;
      const raw = mapping[key] ? mapping[key](row) : row[key];
      if (!String(raw == null ? "" : raw).toLocaleLowerCase("fr").includes(needle)) {
        return false;
      }
    }
    return true;
  }

  function openFieldFilters({ title, fields, current = {}, onApply }) {
    const body = `<div class="form-grid two">${fields.map(field => `
      <div class="field"><label>${esc(field.label)}</label>
        <input data-field-filter="${esc(field.key)}" value="${esc(current[field.key] || "")}"
               placeholder="${esc(field.placeholder || "")}"></div>`).join("")}</div>`;
    modal({
      title,
      subtitle: "Chaque champ est comparé au texte saisi, sans tenir compte de la casse.",
      body,
      footer: `<button class="secondary-button" data-cancel>Annuler</button>
               <button class="secondary-button" id="clear-field-filters">Tout effacer</button>
               <button class="primary-button" id="apply-field-filters">Appliquer les filtres</button>`,
      wide: true,
    });
    $("[data-cancel]").addEventListener("click", closeModal);
    $("#clear-field-filters").addEventListener("click", () => {
      onApply({});
      closeModal();
    });
    $("#apply-field-filters").addEventListener("click", () => {
      const values = {};
      $$("[data-field-filter]").forEach(input => {
        if (input.value.trim()) values[input.dataset.fieldFilter] = input.value.trim();
      });
      onApply(values);
      closeModal();
    });
  }

  function fieldFilterBadge(filters) {
    const count = Object.values(filters || {}).filter(v => String(v || "").trim()).length;
    return count ? `Filtres par champ (${count})` : "Filtres par champ";
  }

  function formError(message) {
    const box = $(".modal-error");
    if (box) {
      box.textContent = message;
      box.classList.remove("hidden");
    } else {
      const body = $(".modal-body");
      if (body) body.insertAdjacentHTML("afterbegin", `<div class="modal-error">${esc(message)}</div>`);
    }
  }

  function clearFormError() {
    $$(".modal-error").forEach(el => el.classList.add("hidden"));
  }

  async function withForm(button, fn) {
    const old = button.textContent;
    button.disabled = true;
    button.textContent = "Enregistrement…";
    clearFormError();
    try {
      await fn();
    } catch (error) {
      formError(error.message || String(error));
    } finally {
      button.disabled = false;
      button.textContent = old;
    }
  }

  function options(values, selected, placeholder = null) {
    const list = [];
    if (placeholder !== null) list.push(`<option value="">${esc(placeholder)}</option>`);
    for (const value of values || []) {
      if (typeof value === "object") {
        const v = String(value.value ?? value.id ?? "");
        const label = value.label ?? value.name ?? v;
        list.push(`<option value="${esc(v)}" ${String(selected ?? "") === v ? "selected" : ""}>${esc(label)}</option>`);
      } else {
        list.push(`<option value="${esc(value)}" ${String(selected ?? "") === String(value) ? "selected" : ""}>${esc(value)}</option>`);
      }
    }
    return list.join("");
  }

  function vatOptions(selected) {
    return options((state.boot?.lookups?.vat_rates || [20, 10, 5.5, 2.1, 0]).map(r => ({
      value: r, label: `${num(r)} %`,
    })), selected);
  }

  function statusBadge(row) {
    if (row.archived) return `<span class="badge grey">Archivé</span>`;
    if (row.active_state === 2) return `<span class="badge red">Bloqué</span>`;
    if (row.active_state === 1) return `<span class="badge amber">En sommeil</span>`;
    if (row.is_prospect) return `<span class="badge blue">Prospect</span>`;
    return `<span class="badge green">Actif</span>`;
  }

  function docBadge(row) {
    if (row.validated) return `<span class="badge green">Validée</span>`;
    if (row.sealed) return `<span class="badge blue">Transférée</span>`;
    return `<span class="badge grey">Brouillon</span>`;
  }

  function setCrumbs(html) {
    $("#crumbs").innerHTML = html;
  }

  function setActiveNav(view) {
    $$(".nav-item[data-view]").forEach(el => {
      el.classList.toggle("active", el.dataset.view === view);
    });
    const groups = { clients: "sales", "documents-sale": "sales", cgv: "sales",
                     commitments: "sales",
                     suppliers: "purchases", "documents-purchase": "purchases",
                     "commitments-supplier": "purchases", items: "products", stock: "products" };
    const group = groups[view];
    if (group) {
      const el = $(`#nav-${group}`);
      if (el && !el.parentElement.classList.contains("open")) {
        el.parentElement.classList.add("open");
      }
    }
  }

  /* ------------------------------------------------------------------ */
  /* navigation                                                          */
  /* ------------------------------------------------------------------ */
  function navigate(view, params = {}) {
    if (!view) return;
    state.view = view;
    state.params = params;
    setActiveNav(view);
    document.body.classList.remove("nav-open");
    window.scrollTo({ top: 0, behavior: "instant" });
    renderCurrent();
  }

  function renderCurrent() {
    const view = state.view;
    if (view === "dashboard") return renderDashboard();
    if (view === "assistant") return renderAssistant();
    if (view === "suite") return renderSuite();
    if (view === "clients") return renderPartners("customer");
    if (view === "suppliers") return renderPartners("supplier");
    if (view === "colleagues") return renderColleagues();
    if (view === "items") return renderItems();
    if (view === "documents-sale") return renderDocuments("sale", state.params.types || "");
    if (view === "cgv") return renderCgv();
    if (view === "documents-purchase") return renderDocuments("purchase", state.params.types || "");
    if (view === "commitments") return renderCommitments("customer", state.params.status || "open");
    if (view === "commitments-supplier") return renderCommitments("supplier", state.params.status || "open");
    if (view === "stock") return renderStock();
    if (view === "settings") return renderSettings(state.params.tab || "company");
    return renderDashboard();
  }

  function initNav() {
    // Menu latéral : largeur mémorisée, repli en rail d'icônes et poignée de
    // redimensionnement. Le menu défile indépendamment (indispensable sur un
    // MacBook où la hauteur visible est plus courte que la liste des entrées).
    const NAV_KEY = "gestionplus.nav.v1";
    const navPrefs = { width: 218, collapsed: false };
    try {
      const saved = JSON.parse(localStorage.getItem(NAV_KEY) || "{}");
      if (saved && typeof saved === "object") {
        if (Number(saved.width)) navPrefs.width = Number(saved.width);
        navPrefs.collapsed = Boolean(saved.collapsed);
      }
    } catch (error) { /* stockage indisponible : on garde les valeurs par défaut */ }
    navPrefs.width = Math.max(200, Math.min(360, navPrefs.width || 218));

    const mobileNav = () => window.matchMedia("(max-width: 860px)").matches;
    const sidebar = $("#sidebar");

    function saveNavPrefs() {
      try { localStorage.setItem(NAV_KEY, JSON.stringify(navPrefs)); } catch (error) { /* ignore */ }
    }

    function applyNavPrefs() {
      const mobile = mobileNav();
      const width = mobile ? 0 : (navPrefs.collapsed ? 64 : navPrefs.width);
      document.documentElement.style.setProperty("--sidebar", `${width}px`);
      sidebar.classList.toggle("collapsed", !mobile && navPrefs.collapsed);
      document.body.classList.toggle("nav-collapsed", !mobile && navPrefs.collapsed);
    }

    // Libellés complets en infobulle, indispensables quand le menu est replié.
    $$(".nav-item, .nav-parent").forEach(el => {
      const label = el.querySelector("span:not(.nav-icon)");
      if (label && !el.title) el.title = label.textContent.trim();
    });

    $$(".nav-parent").forEach(btn => {
      btn.addEventListener("click", () => {
        const group = btn.closest(".nav-group");
        if (!group) return;
        if (!mobileNav() && navPrefs.collapsed) {
          navPrefs.collapsed = false;
          applyNavPrefs();
          saveNavPrefs();
          group.classList.add("open");
          return;
        }
        group.classList.toggle("open");
      });
    });
    $$(".nav-item[data-view]").forEach(btn => {
      btn.addEventListener("click", () => navigate(btn.dataset.view));
    });
    $("#nav-collapse").addEventListener("click", () => {
      navPrefs.collapsed = true;
      applyNavPrefs();
      saveNavPrefs();
      toast("Menu replié : le contenu gagne de la place.");
    });
    $("#nav-expand").addEventListener("click", () => {
      navPrefs.collapsed = false;
      if (navPrefs.width < 210) navPrefs.width = 218;
      applyNavPrefs();
      saveNavPrefs();
    });
    $("#nav-wide").addEventListener("click", () => {
      navPrefs.collapsed = false;
      navPrefs.width = Math.max(300, navPrefs.width);
      $$(".nav-group").forEach(group => group.classList.add("open"));
      applyNavPrefs();
      saveNavPrefs();
      toast("Menu développé : toutes les rubriques sont ouvertes.");
    });

    const resizer = $("#nav-resizer");
    let drag = null;
    resizer.addEventListener("pointerdown", event => {
      if (mobileNav()) return;
      drag = { x: event.clientX, width: sidebar.getBoundingClientRect().width };
      document.body.classList.add("nav-resizing");
      try { resizer.setPointerCapture(event.pointerId); } catch (error) { /* ignore */ }
      event.preventDefault();
    });
    resizer.addEventListener("pointermove", event => {
      if (!drag) return;
      navPrefs.width = Math.max(200, Math.min(360, drag.width + event.clientX - drag.x));
      navPrefs.collapsed = false;
      applyNavPrefs();
    });
    const endDrag = () => {
      if (!drag) return;
      drag = null;
      document.body.classList.remove("nav-resizing");
      saveNavPrefs();
    };
    resizer.addEventListener("pointerup", endDrag);
    resizer.addEventListener("pointercancel", endDrag);
    resizer.addEventListener("dblclick", () => {
      navPrefs.width = 218;
      navPrefs.collapsed = false;
      applyNavPrefs();
      saveNavPrefs();
    });
    window.addEventListener("resize", applyNavPrefs);
    applyNavPrefs();

    $("#mobile-menu").addEventListener("click", () => {
      document.body.classList.toggle("nav-open");
    });
    $("#side-shade").addEventListener("click", () => document.body.classList.remove("nav-open"));
    $("#refresh").addEventListener("click", () => refreshAll());
    $("#new-sale").addEventListener("click", () => openNewDocument("sale", 1));
    $("#open-settings").addEventListener("click", () => navigate("settings"));
    $("#side-backup").addEventListener("click", () => window.gestionPlusFiles.saveCopy());
    $("#download-json").addEventListener("click", () => {
      window.gestionPlusFiles.saveCopy();
    });
    $("#quick-menu").addEventListener("click", (event) => {
      event.stopPropagation();
      $("#quick-panel").classList.toggle("hidden");
    });
    document.addEventListener("click", (event) => {
      const panel = $("#quick-panel");
      if (!panel.classList.contains("hidden") && !panel.contains(event.target)
          && event.target.id !== "quick-menu") {
        panel.classList.add("hidden");
      }
    });
    $$("#quick-panel [data-quick]").forEach(btn => {
      btn.addEventListener("click", () => {
        $("#quick-panel").classList.add("hidden");
        const what = btn.dataset.quick;
        if (what === "quote") openNewDocument("sale", 1);
        else if (what === "order") openNewDocument("sale", 4);
        else if (what === "invoice") openNewDocument("sale", 2);
        else if (what === "customer") openPartnerForm(null, "customer");
        else if (what === "supplier") openPartnerForm(null, "supplier");
        else if (what === "item") openItemForm(null);
        else if (what === "payment") navigate("commitments");
        else if (what === "inventory") openInventoryForm();
        else if (what === "backup") window.gestionPlusFiles.saveCopy();
      });
    });
    const search = $("#global-search");
    search.addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        event.preventDefault();
        const q = search.value.trim();
        if (q.length >= 2) openSearch(q);
      }
    });
  }

  async function refreshAll() {
    try {
      await loadBootstrap();
      renderCurrent();
    } catch (error) {
      toast(error.message, "error");
    }
  }

  async function loadBootstrap() {
    const payload = await api("./api/bootstrap");
    state.boot = payload.data;
    $("#company-name").textContent = state.boot.company.name || "Dossier";
    $("#company-exercise").textContent = state.boot.exercise?.year ? `· Exercice ${state.boot.exercise.year}` : "";
    $("#dossier-path").textContent = state.boot.dossier_path || "Dossier local";
    $("#count-clients").textContent = state.boot.counts?.clients ?? "";
    $("#sync-state").textContent = `Base locale · ${state.boot.counts?.documents || 0} pièce(s)`;
  }

  /* ------------------------------------------------------------------ */
  /* dashboard                                                           */
  /* ------------------------------------------------------------------ */
  /* ------------------------------------------------------------------ */
  /* Assistant : questions en langage naturel, calculées dans le dossier */
  /* ------------------------------------------------------------------ */
  const ASSISTANT_SUGGESTIONS = [
    "Quel est mon chiffre d'affaires de l'exercice ?",
    "Quels sont mes 5 meilleurs clients ?",
    "Quelles factures sont échues ?",
    "Quels articles sont sous le seuil de réapprovisionnement ?",
    "Quel est le montant de TVA collectée ?",
    "Quels clients n'ont pas commandé depuis un an ?",
  ];

  function assistantResultHtml(data) {
    const cards = (data.cards || []).map(card => `
      <div class="kpi">
        <div class="kpi-label">${esc(card.label)}</div>
        <div class="kpi-value">${esc(card.value)}</div>
        <div class="kpi-foot">${esc(card.hint || "")}</div>
      </div>`).join("");
    const rows = (data.rows || []).map(row => `<tr>
        <td class="main-cell">${esc(row.label)}</td>
        <td class="num">${esc(row.value)}</td>
        <td class="small muted">${esc(row.detail || "")}</td>
      </tr>`).join("");
    const actions = (data.actions || []).map(action =>
      `<button class="secondary-button" data-assistant-go="${esc(action.web_view)}">${esc(action.label)}</button>`).join(" ");
    return `
      ${cards ? `<div class="kpi-grid">${cards}</div>` : ""}
      <section class="card">
        <div class="card-head"><div>
          <h2>${esc(data.title || "Réponse")}</h2>
          <p>${esc(data.basis || "")}</p>
        </div></div>
        <div class="card-body" style="padding-top:10px">
          <p class="assistant-answer">${esc(data.answer || "")}</p>
          ${rows ? `<div class="table-wrap"><table class="data-table">
            <thead><tr><th>Élément</th><th class="right">Valeur</th><th>Détail</th></tr></thead>
            <tbody>${rows}</tbody></table></div>` : ""}
          ${actions ? `<div class="page-actions" style="margin-top:12px">${actions}</div>` : ""}
        </div>
      </section>`;
  }

  async function renderAssistant(question = "") {
    const previous = state.assistant;
    setCrumbs(`Accueil <span class="muted">/</span> <strong>Assistant</strong>`);
    $("#view").innerHTML = `
      <div class="page-head">
        <div class="page-title">
          <h1>Assistant</h1>
          <p>Posez une question sur l'activité du dossier. Les réponses sont calculées dans le dossier, sans service externe.</p>
        </div>
        <div class="page-actions"><span class="badge green">Local · aucun service externe</span></div>
      </div>
      <section class="card" style="margin-bottom:14px">
        <div class="card-body" style="padding-top:15px">
          <div class="field">
            <label for="assistant-q">Votre question</label>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              <input id="assistant-q" style="flex:1 1 420px" value="${esc(question)}"
                     placeholder="Ex. : quel est mon chiffre d'affaires ce trimestre ?">
              <button class="primary-button" id="assistant-ask">Demander</button>
            </div>
          </div>
          <div class="assistant-chips" id="assistant-examples"></div>
        </div>
      </section>
      <div id="assistant-result">${previous ? assistantResultHtml(previous) : ""}</div>
      <section class="card" style="margin-top:14px">
        <div class="card-head"><div><h2>Questions récentes</h2>
          <p>Cliquez pour reposer une question.</p></div></div>
        <div class="card-body" id="assistant-history"></div>
      </section>`;
    const input = $("#assistant-q");
    const bindResult = () => {
      $$("#assistant-result [data-assistant-go]").forEach(el => {
        el.addEventListener("click", () => navigate(el.dataset.assistantGo));
      });
    };
    const renderHistory = () => {
      const rows = state.assistantHistory || [];
      const box = $("#assistant-history");
      if (!box) return;
      if (!rows.length) {
        box.innerHTML = `<div class="empty">Aucune question posée pour le moment.</div>`;
        return;
      }
      box.innerHTML = `<div class="assistant-chips">${rows.map((text, index) =>
        `<button class="assistant-chip" data-assistant-history="${index}">↺ ${esc(text)}</button>`).join("")}</div>`;
      $$("#assistant-history [data-assistant-history]").forEach(el => {
        el.addEventListener("click", () => ask(rows[Number(el.dataset.assistantHistory)]));
      });
    };
    const ask = async (text) => {
      const value = String(text === undefined ? (input.value || "") : text).trim();
      if (!value) {
        toast("Saisissez d'abord une question.", "error");
        return;
      }
      input.value = value;
      $("#assistant-result").innerHTML =
        `<div class="empty"><span class="spinner"></span><div style="margin-top:9px">Calcul…</div></div>`;
      try {
        const payload = await api("./api/assistant", {
          method: "POST", body: { question: value },
        });
        const data = payload.data || {};
        state.assistant = data;
        state.assistantHistory = [value,
          ...(state.assistantHistory || []).filter(item => item !== value)].slice(0, 6);
        $("#assistant-result").innerHTML = assistantResultHtml(data);
        bindResult();
        renderHistory();
      } catch (error) {
        $("#assistant-result").innerHTML = "";
        toast(error.message || "Réponse impossible.", "error");
      }
    };
    $("#assistant-ask").addEventListener("click", () => ask());
    input.addEventListener("keydown", event => {
      if (event.key === "Enter") {
        event.preventDefault();
        ask();
      }
    });
    const examples = $("#assistant-examples");
    ASSISTANT_SUGGESTIONS.forEach(text => {
      const chip = document.createElement("button");
      chip.className = "assistant-chip";
      chip.textContent = text;
      chip.addEventListener("click", () => ask(text));
      examples.appendChild(chip);
    });
    bindResult();
    renderHistory();
    if (!previous) input.focus();
  }

  async function renderDashboard() {
    setLoading(true);
    try {
      if (!state.boot) await loadBootstrap();
      const b = state.boot;
      const k = b.kpis || {};
      const max = Math.max(1, ...(k.monthly || []), ...(k.monthly_prev || []));
      const bars = (k.monthly || []).map((value, i) => {
        const prev = (k.monthly_prev || [])[i] || 0;
        return `<div class="bar-col" title="${esc(MONTHS[i])} : ${money(value)} — ${k.previous} : ${money(prev)}">
          <span class="cur" style="height:${Math.max(2, value / max * 100)}%"></span>
          <span style="height:${Math.max(2, prev / max * 100)}%"></span>
        </div>`;
      }).join("");
      const labels = MONTHS.map(m => `<span>${m}</span>`).join("");
      const topMax = Math.max(1, ...(b.top_clients || []).map(x => x.value || 0));
      const top = (b.top_clients || []).map(row => `
        <div class="rank-row">
          <div class="rank-top"><b>${esc(row.name)}</b><span>${money(row.value)}</span></div>
          <div class="rank-bar"><i style="width:${Math.max(2, row.value / topMax * 100)}%"></i></div>
        </div>`).join("") || `<div class="empty">Aucun client facturé sur l'exercice.</div>`;

      const quotes = b.dashboard?.quotes || [];
      const orders = b.dashboard?.orders || [];
      const late = b.dashboard?.late || [];
      const low = b.dashboard?.low || [];
      const recentDocs = [...quotes, ...orders].slice(0, 5);

      setCrumbs(`Accueil <span class="muted">/</span> <strong>Tableau de bord</strong>`);
      $("#view").innerHTML = `
        <div class="page-head">
          <div class="page-title">
            <h1>Tableau de bord</h1>
            <p>Bonjour Administrateur · activité de l'exercice ${b.exercise?.year || ""}</p>
          </div>
          <div class="page-actions">
            <button class="secondary-button" data-dash="month">Ce mois</button>
            <button class="secondary-button" data-dash="quarter">Ce trimestre</button>
            <button class="secondary-button" data-dash="year">Cette année</button>
          </div>
        </div>

        <div class="kpi-grid">
          ${kpiCard("Chiffre d'affaires net HT", money(k.ca), `${k.delta >= 0 ? "+" : ""}${num(k.delta)} % vs ${k.previous}`, "chart")}
          ${kpiCard("Marge brute", money(k.margin), `${num(k.margin_rate)} % du CA`, "margin")}
          ${kpiCard("Encours client", money(k.unpaid), `${money(k.late)} échu(s)`, "wallet")}
          ${kpiCard("Devis en cours", String(k.quotes || 0), `${k.orders || 0} commande(s) à livrer`, "quote")}
        </div>

        <div class="dash-grid">
          <section class="card">
            <div class="card-head">
              <div><h2>Évolution du chiffre d'affaires net HT</h2>
              <p>Factures et avoirs validés · exercice ${b.exercise?.year || ""}</p></div>
              <div class="chart-legend"><span><i class="legend-dot cur"></i>${b.exercise?.year || ""}</span><span><i class="legend-dot prev"></i>${k.previous || ""}</span></div>
            </div>
            <div class="chart-wrap">
              <div class="bars">${bars}</div>
              <div class="bar-labels">${labels}</div>
            </div>
          </section>
          <section class="card">
            <div class="card-head"><div><h2>Meilleurs clients</h2><p>Chiffre d'affaires HT de l'exercice</p></div>
              <button class="link-button" data-go="clients">Tout voir</button></div>
            <div class="card-body">${top}</div>
          </section>
        </div>

        <div class="two-col">
          <section class="card">
            <div class="card-head"><div><h2>Documents de vente</h2><p>Devis, commandes et livraisons à traiter</p></div>
              <button class="link-button" data-go="documents-sale">Tout voir</button></div>
            <div class="table-wrap">
              <table class="list-table">
                <thead><tr><th>Type</th><th>Numéro</th><th>Client</th><th class="right">Total TTC</th></tr></thead>
                <tbody>
                  ${recentDocs.map(d => `<tr class="clickable" data-doc="${esc(d.id)}">
                    <td><span class="badge ${d.type === 1 ? "blue" : d.type === 4 ? "amber" : "grey"}">${esc(d.type_label)}</span></td>
                    <td class="main-cell">${esc(d.number)}</td>
                    <td>${esc(d.partner_name)}</td>
                    <td class="num">${money(d.total_ttc)}</td>
                  </tr>`).join("") || `<tr><td colspan="4" class="empty">Aucune pièce en cours.</td></tr>`}
                </tbody>
              </table>
            </div>
          </section>
          <section class="card">
            <div class="card-head"><div><h2>Échéances & alertes</h2><p>Retards, stocks bas et actions utiles</p></div>
              <button class="link-button" data-go="commitments">Échéancier</button></div>
            <div class="card-body">
              ${late.slice(0, 4).map(c => `<div class="rank-row">
                <div class="rank-top"><span><i class="alert-dot red"></i><b>${esc(c.partner_name)}</b> · ${esc(c.doc_number)}</span>
                <span>${money(c.remaining)}</span></div>
                <div class="small muted" style="margin-top:4px">Échéance ${dateFr(c.due_date)} · ${c.days_late} jour(s) de retard</div>
              </div>`).join("") || `<div class="rank-row"><div class="rank-top"><span><i class="alert-dot green"></i>Aucune échéance échue.</span></div></div>`}
              ${low.length ? `<div class="form-section" style="margin-top:8px;padding-top:10px">
                <div class="small muted" style="margin-bottom:5px">Articles sous le seuil</div>
                ${low.slice(0, 4).map(it => `<div class="rank-row"><div class="rank-top"><span><i class="alert-dot amber"></i>${esc(it.caption)}</span><span>${num(it.real_stock)} / ${num(it.reorder_level)}</span></div></div>`).join("")}
              </div>` : ""}
              <div class="form-section" style="margin-top:4px;padding-top:10px">
                <div class="rank-top"><span class="muted small">Valeur du stock</span><b>${money(k.stock_value)}</b></div>
              </div>
            </div>
          </section>
        </div>
        <section class="card" style="margin-top:18px">
          <div class="card-head"><div><h2>Les logiciels de la suite</h2>
            <p>Tableur · Document · Présentation</p></div></div>
          <div class="card-body">
            <p class="muted" style="margin:0">Le tableur, le traitement de texte et les
            diaporamas sont intégrés au dossier dans l'application de bureau. Leurs noms
            sont rappelés ici et dans l'aide.</p>
          </div>
        </section>`;

      $$("#view [data-doc]").forEach(el => el.addEventListener("click", () => openDocument(el.dataset.doc)));
      $$("#view [data-go]").forEach(el => el.addEventListener("click", () => navigate(el.dataset.go)));
    } catch (error) {
      $("#view").innerHTML = `<div class="empty"><strong>Impossible d'afficher le tableau de bord</strong>${esc(error.message)}</div>`;
    }
  }

  function kpiCard(label, value, foot, iconName) {
    const icons = {
      chart: `<path d="M4 19V5M4 19h16M8 15l3-4 3 2 4-6"/>`,
      margin: `<path d="M4 6h16v12H4zM8 10h2M14 10h2M8 14h8"/>`,
      wallet: `<path d="M4 7h16v12H4zM4 7l2-3h11l2 3M15 12h3"/>`,
      quote: `<path d="M6 3h9l4 4v14H6zM15 3v5h5M9 12h7M9 16h5"/>`,
    };
    return `<div class="kpi">
      <div class="kpi-label"><span class="kpi-icon"><svg viewBox="0 0 24 24">${icons[iconName] || icons.chart}</svg></span>${esc(label)}</div>
      <div class="kpi-value">${value}</div>
      <div class="kpi-foot">${foot}</div>
      <svg class="kpi-spark" viewBox="0 0 80 30"><path d="M2 23 L14 18 L24 21 L34 12 L44 15 L55 9 L66 12 L78 5" fill="none" stroke="#ef8b2c" stroke-width="1.6"/></svg>
    </div>`;
  }

  /* ------------------------------------------------------------------ */
  /* Suite Plus : dossiers liés entre logiciels                          */
  /* ------------------------------------------------------------------ */
  function suiteConfirm(title, message, confirmLabel) {
    return new Promise((resolve) => {
      let settled = false;
      const finish = (value) => {
        if (settled) return;
        settled = true;
        closeModal();
        resolve(value);
      };
      modal({
        title,
        body: `<p style="white-space:pre-line;line-height:1.55">${esc(message)}</p>`,
        footer: `<button class="secondary-button" data-cancel>Annuler</button>
                 <button class="primary-button" data-confirm>${esc(confirmLabel)}</button>`,
        onClose: () => finish(false),
      });
      $("[data-confirm]").addEventListener("click", () => finish(true));
      $("[data-cancel]").addEventListener("click", () => finish(false));
    });
  }

  async function suiteSyncAll() {
    try {
      const payload = await api("./api/suite/sync", { method: "POST", body: {} });
      toast("Dossiers synchronisés.");
      return payload;
    } catch (error) {
      toast(error.message, "error");
      return null;
    }
  }

  function openSuiteLinkModal(softwares, code) {
    const priority = ["projet", "risk", "compta", "paie", "crm", "other", "gestion"];
    const softwareOptions = (softwares || []).map(row => ({
      value: row.key, label: `${row.label} — ${row.family}`,
    })).sort((a, b) => priority.indexOf(a.value) - priority.indexOf(b.value));
    modal({
      title: "Lier un dossier de la suite",
      subtitle: "Le même dossier d'entreprise, reconnu par les autres logiciels.",
      body: `<div class="status-banner info" style="margin-bottom:12px">
               Gestion Plus écrit une carte de dossier commune à côté du dossier choisi,
               puis partage les fiches clients et fournisseurs.
             </div>
             <div class="form-grid two">
               <div class="field span2"><label>Logiciel</label>
                 <select id="suite-software">${options(softwareOptions)}</select></div>
               <div class="field span2" id="suite-custom-field" style="display:none">
                 <label>Nom du logiciel (si absent de la liste)</label>
                 <input id="suite-custom" placeholder="Ex. Projet Plus, Risk Plus…">
               </div>
               <div class="field span2"><label>Dossier de l'autre logiciel (fichier ou répertoire)</label>
                 <input id="suite-path" placeholder="C:\\...\\dossier.json ou C:\\...\\Projet Plus">
                 <span class="hint">Chemin du dossier sur cet ordinateur, ou dossier partagé.</span></div>
               <div class="field span2"><label>Nom affiché dans Gestion Plus</label>
                 <input id="suite-label" placeholder="Laissez vide pour reprendre le nom du dossier"></div>
               <div class="field span2"><label class="checkline">
                 <input type="checkbox" id="suite-share" checked>
                 Partager les fiches clients et fournisseurs</label></div>
             </div>
             <div class="notice" id="suite-link-note" style="margin-top:10px">
               Le code commun du dossier est ${esc(code)} : il sera repris dans la carte du dossier choisi.
             </div>`,
      footer: `<button class="secondary-button" data-cancel>Annuler</button>
               <button class="primary-button" id="suite-link-submit">Lier ce dossier</button>`,
      wide: true,
    });
    const select = $("#suite-software");
    const customField = $("#suite-custom-field");
    const custom = $("#suite-custom");
    const path = $("#suite-path");
    const label = $("#suite-label");
    const share = $("#suite-share");
    const note = $("#suite-link-note");
    const submit = $("#suite-link-submit");
    const refresh = () => {
      customField.style.display = select.value === "other" ? "" : "none";
      const text = path.value.trim();
      note.textContent = text
        ? "Vérification du dossier choisi au moment de la liaison."
        : `Le code commun du dossier est ${code} : il sera repris dans la carte du dossier choisi.`;
    };
    select.addEventListener("change", refresh);
    path.addEventListener("input", refresh);
    refresh();
    $("[data-cancel]").addEventListener("click", closeModal);
    submit.addEventListener("click", async () => {
      const body = {
        software: select.value,
        custom_software: custom.value.trim(),
        path: path.value.trim(),
        label: label.value.trim(),
        share_partners: share.checked,
      };
      if (!body.path) {
        formError("Choisissez le dossier de l'autre logiciel.");
        return;
      }
      if (body.software === "other" && !body.custom_software) {
        formError("Indiquez le nom du logiciel à relier.");
        return;
      }
      submit.disabled = true;
      submit.textContent = "Liaison…";
      try {
        await api("./api/suite/links", { method: "POST", body });
        closeModal();
        toast("Dossier lié et carte commune écrite.");
        navigate("suite");
      } catch (error) {
        const payload = error.payload || {};
        if (payload.code_conflict) {
          const adopt = await suiteConfirm(
            "Code commun différent",
            `Le dossier choisi porte déjà le code ${payload.code_conflict}.\n\n`
            + "Adopter ce code pour les deux dossiers ? Les cartes des autres "
            + "dossiers liés seront mises à jour, sans toucher aux données.",
            "Adopter ce code");
          if (adopt) {
            try {
              await api("./api/suite/links", {
                method: "POST", body: { ...body, adopt_code: true },
              });
              closeModal();
              toast("Dossier lié avec le code commun existant.");
              navigate("suite");
            } catch (retryError) {
              formError(retryError.message);
            }
          }
        } else {
          formError(error.message);
        }
      } finally {
        if (submit) {
          submit.disabled = false;
          submit.textContent = "Lier ce dossier";
        }
      }
    });
  }

  function openSuiteCodeModal(current) {
    modal({
      title: "Code du dossier commun",
      subtitle: "Ce code identifie le même dossier dans tous les logiciels de la suite.",
      body: `<div class="form-grid one">
               <div class="field"><label>Code commun</label>
                 <input id="suite-new-code" value="${esc(current)}">
                 <span class="hint">3 à 40 lettres, chiffres ou tirets.</span></div>
             </div>
             <div class="notice" style="margin-top:10px">
               Les cartes des dossiers liés recevront le nouveau code. Les données
               de chaque logiciel ne sont pas modifiées.
             </div>`,
      footer: `<button class="secondary-button" data-cancel>Annuler</button>
               <button class="primary-button" id="suite-code-save">Enregistrer le code</button>`,
    });
    $("[data-cancel]").addEventListener("click", closeModal);
    $("#suite-code-save").addEventListener("click", async () => {
      const code = $("#suite-new-code").value.trim().toUpperCase();
      try {
        await api("./api/suite/code", { method: "POST", body: { code, cascade: true } });
        closeModal();
        toast(`Code ${code} enregistré.`);
        navigate("suite");
      } catch (error) {
        formError(error.message);
      }
    });
  }

  async function renderSuite() {
    setLoading(true);
    try {
      const payload = await api("./api/suite");
      const data = payload.data || {};
      const code = data.code || "";
      const links = data.links || [];
      const counts = data.counts || {};
      const statusBadge = (row) => {
        if (row.status === "linked") return `<span class="badge green">Lié</span>`;
        if (row.status === "missing") return `<span class="badge red">Introuvable</span>`;
        if (row.status === "other_code") return `<span class="badge amber">Autre code</span>`;
        return `<span class="badge blue">Carte à créer</span>`;
      };
      const contentText = (row) => {
        const bits = [];
        if (row.projects) bits.push(`${row.projects} projet(s)`);
        if (row.risks) bits.push(`${row.risks} risque(s)`);
        if (row.partners) bits.push(`${row.partners} tiers`);
        if (row.documents) bits.push(`${row.documents} pièce(s)`);
        return bits.join(" · ") || "—";
      };
      const rowsHtml = links.map(row => `<tr>
        <td class="main-cell">${esc(row.software_label)}</td>
        <td>${esc(row.label)}</td>
        <td>${esc(row.company || "—")}</td>
        <td>${esc(contentText(row))}</td>
        <td class="small muted" title="${esc(row.path)}"
            style="max-width:280px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(row.path)}</td>
        <td>${statusBadge(row)}</td>
        <td class="small muted">${esc(row.last_sync_text)}</td>
        <td style="white-space:nowrap">
          <button class="link-button" data-suite-sync="${esc(row.id)}">Synchroniser</button>
          <button class="link-button" data-suite-unlink="${esc(row.id)}"
                  data-suite-label="${esc(row.label)}">Délier</button>
        </td>
      </tr>`).join("") || `<tr><td colspan="8" class="empty">
        Aucun dossier lié pour le moment. Commencez par « Lier un dossier ».</td></tr>`;

      setCrumbs(`Accueil <span class="muted">/</span> <strong>Suite Plus · Dossiers liés</strong>`);
      $("#view").innerHTML = `
        <div class="page-head">
          <div class="page-title">
            <h1>Suite Plus · Dossiers liés</h1>
            <p>Un seul dossier d'entreprise, reconnu par Gestion Plus, Projet Plus, Risk Plus et les logiciels suivants.</p>
          </div>
          <div class="page-actions">
            <button class="secondary-button" id="suite-sync-all">Synchroniser tout</button>
            <button class="primary-button" id="suite-add">+ Lier un dossier</button>
          </div>
        </div>

        <section class="card" style="margin-bottom:12px">
          <div class="card-body" style="padding-top:14px;display:flex;gap:18px;align-items:flex-start;flex-wrap:wrap">
            <div style="flex:1 1 360px;min-width:260px">
              <div class="small muted" style="letter-spacing:.06em;font-weight:700">CODE COMMUN DU DOSSIER</div>
              <div id="suite-code" style="font-family:ui-monospace,Consolas,monospace;font-size:24px;font-weight:700;color:var(--navy);margin:4px 0 3px">${esc(code)}</div>
              <div class="small muted" style="max-width:640px;line-height:1.5">
                Ce code est écrit dans la carte de chaque dossier lié. Un logiciel futur
                peut le lire sans dépendre de Gestion Plus.
              </div>
            </div>
            <div style="display:flex;gap:7px;flex-wrap:wrap">
              <button class="secondary-button" id="suite-copy">Copier</button>
              <button class="secondary-button" id="suite-change-code">Changer…</button>
            </div>
          </div>
          <div class="card-body" style="display:flex;gap:22px;flex-wrap:wrap;padding-top:0">
            <div><div class="small muted">Dossiers liés</div><b style="font-size:18px">${esc(counts.links || 0)}</b></div>
            <div><div class="small muted">Prêts</div><b style="font-size:18px;color:var(--green)">${esc(counts.linked || 0)}</b></div>
            <div><div class="small muted">À rebrancher</div><b style="font-size:18px;color:${counts.missing ? "var(--red)" : "var(--muted)"}">${esc(counts.missing || 0)}</b></div>
            <div><div class="small muted">Tiers du dossier</div><b style="font-size:18px">${esc(counts.partners || 0)}</b></div>
          </div>
        </section>

        <section class="card" style="margin-bottom:12px">
          <div class="card-head">
            <div><h2>Dossiers des autres logiciels</h2>
            <p>Chaque lien écrit une carte commune et partage les fiches clients et fournisseurs.</p></div>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr>
                <th>Logiciel</th><th>Dossier</th><th>Entreprise</th><th>Contenu</th>
                <th>Fichier / répertoire</th><th>État</th><th>Dernière synchro</th><th></th>
              </tr></thead>
              <tbody>${rowsHtml}</tbody>
            </table>
          </div>
        </section>

        <section class="card">
          <div class="card-body" style="padding-top:14px">
            <div class="small" style="line-height:1.6;color:#6f7f93">
              <b>Comment cela marche.</b> Chaque dossier dépose à côté de lui une carte
              « dossier-suite.json » (ou « &lt;nom&gt;.suite.json ») avec le code commun.
              Les fiches clients et fournisseurs sont partagées dans
              « partage-gestion.json ». Les autres logiciels lisent ces fichiers JSON ;
              un logiciel à venir n'a qu'à écrire sa propre carte et son propre partage.
            </div>
          </div>
        </section>`;

      $("#suite-add").addEventListener("click", () => openSuiteLinkModal(data.softwares || [], code));
      $("#suite-copy").addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(code);
          toast(`Code ${code} copié.`);
        } catch (error) {
          toast(`Code du dossier : ${code}`);
        }
      });
      $("#suite-change-code").addEventListener("click", () => openSuiteCodeModal(code));
      $("#suite-sync-all").addEventListener("click", async () => {
        const result = await suiteSyncAll();
        if (result) navigate("suite");
      });
      $$("#view [data-suite-sync]").forEach(button => {
        button.addEventListener("click", async () => {
          try {
            await api(`./api/suite/links/${encodeURIComponent(button.dataset.suiteSync)}/sync`,
                      { method: "POST", body: {} });
            toast("Dossier synchronisé.");
            navigate("suite");
          } catch (error) {
            toast(error.message, "error");
          }
        });
      });
      $$("#view [data-suite-unlink]").forEach(button => {
        button.addEventListener("click", async () => {
          const ok = await suiteConfirm(
            "Délier ce dossier",
            `Délier « ${button.dataset.suiteLabel} » ?\n\n`
            + "Le dossier et sa carte restent intacts sur le disque ; seul le lien "
            + "disparaît de Gestion Plus.",
            "Délier");
          if (!ok) return;
          try {
            await api(`./api/suite/links/${encodeURIComponent(button.dataset.suiteUnlink)}`,
                      { method: "DELETE" });
            toast("Dossier délié.");
            navigate("suite");
          } catch (error) {
            toast(error.message, "error");
          }
        });
      });
    } catch (error) {
      $("#view").innerHTML = `<div class="empty"><strong>Dossiers liés indisponibles</strong>${esc(error.message)}</div>`;
    }
  }

  /* ------------------------------------------------------------------ */
  /* tiers                                                               */
  /* ------------------------------------------------------------------ */
  function openClientImport() {
    closeModal();
    modal({
      title: "Importer des clients",
      subtitle: "Excel, CSV, Notion ou copier-coller — correspondance des colonnes et contrôle des doublons",
      wide: true,
      body: `
        <div class="form-section">
          <h3>1 · Fichier Excel ou collage</h3>
          <p class="small muted">Choisissez le classeur exporté (.xlsx), un CSV, ou collez les lignes depuis Excel, Notion ou GridCraft. La feuille « Clients » est reconnue automatiquement, même si le classeur commence par une synthèse du dossier. Rien n'est enregistré avant votre confirmation.</p>
          <div id="ci-drop" style="border:1.5px dashed #c9d3df;border-radius:12px;padding:16px;text-align:center;background:#fbfdff;margin-bottom:10px">
            <input type="file" id="ci-file" accept=".xlsx,.xlsm,.csv,.tsv,.txt" style="display:none">
            <button class="primary-button" id="ci-choose-file" type="button">Choisir un fichier Excel</button>
            <div class="small muted" style="margin-top:6px">ou glissez-déposez le fichier ici</div>
          </div>
          <textarea id="ci-text" rows="6" style="width:100%;font-family:ui-monospace,Consolas,monospace;font-size:12px" placeholder="Code;Nom;Adresse;Code postal;Ville;E-mail;Téléphone"></textarea>
          <div style="display:flex;gap:10px;margin-top:8px;align-items:center;flex-wrap:wrap">
            <label class="checkline"><input type="checkbox" id="ci-header" checked> La première ligne contient les titres</label>
            <button class="secondary-button" id="ci-example">Voir un exemple</button>
            <span class="small muted" id="ci-source">Choisissez un fichier ou collez vos lignes.</span>
          </div>
        </div>
        <div id="ci-result"></div>`,
      footer: `<button class="secondary-button" id="ci-close">Fermer</button>
               <button class="primary-button" id="ci-analyze">Analyser</button>`,
    });
    const importState = { headers: [], mapping: {}, preview: null, text: "", file: null };
    const importFooter = $(".modal-foot", $("#modal-root"));
    const exampleRows = [
      ["Code client", "Nom ou raison sociale", "Prénom du contact", "Adresse", "Code postal", "Ville", "E-mail", "Téléphone", "SIRET"],
      ["CLI900", "Atelier des Lilas", "Claire", "12 rue des Tilleuls", "44000", "Nantes", "contact@atelier-des-lilas.example", "02 40 00 00 00", "73282932000074"],
      ["CLI901", "Studio Mistral", "Lucas", "8 avenue du Port", "13002", "Marseille", "lucas@studio-mistral.example", "04 91 00 00 00", ""],
    ];
    $("#ci-close").onclick = closeModal;
    $("#ci-example").onclick = () => {
      importState.file = null;
      $("#ci-text").value = exampleRows.map(row => row.join(";")).join("\n");
      $("#ci-source").textContent = "Exemple chargé : cliquez sur « Analyser ».";
    };
    $("#ci-analyze").onclick = () => loadPreview(true);
    $("#ci-choose-file").onclick = () => $("#ci-file").click();
    $("#ci-file").onchange = (event) => {
      const file = event.target.files && event.target.files[0];
      if (file) previewFile(file);
    };
    const drop = $("#ci-drop");
    ["dragenter", "dragover"].forEach(name => drop.addEventListener(name, event => {
      event.preventDefault();
      drop.style.background = "#eef5ff";
      drop.style.borderColor = "#5b8def";
    }));
    ["dragleave", "drop"].forEach(name => drop.addEventListener(name, event => {
      event.preventDefault();
      drop.style.background = "#fbfdff";
      drop.style.borderColor = "#c9d3df";
    }));
    drop.addEventListener("drop", event => {
      const file = event.dataTransfer && event.dataTransfer.files && event.dataTransfer.files[0];
      if (file) previewFile(file);
    });
    $("#ci-text").addEventListener("input", () => {
      if ($("#ci-text").value.trim()) importState.file = null;
    });
    $("#ci-header").onchange = () => loadPreview(false);

    function currentOptions() {
      return {
        policy: $("#ci-policy") ? $("#ci-policy").value : "update",
        prospects: $("#ci-prospects") ? $("#ci-prospects").checked : false,
        private_individual: $("#ci-private") ? $("#ci-private").checked : false,
      };
    }

    function fileToBase64(file) {
      return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result || "").split(",", 2)[1] || "");
        reader.onerror = () => reject(new Error("Le fichier n'a pas pu être lu."));
        reader.readAsDataURL(file);
      });
    }

    async function previewFile(file) {
      try {
        importState.file = { name: file.name, b64: await fileToBase64(file) };
        await loadFilePreview(true);
      } catch (error) {
        toast(error.message, "error");
      }
    }

    async function loadPreview(first) {
      if (importState.file) return loadFilePreview(first);
      const text = $("#ci-text").value.trim();
      if (!text) {
        toast("Choisissez un fichier Excel ou collez les lignes de votre liste.", "error");
        return;
      }
      const options = currentOptions();
      const body = {
        text,
        has_header: $("#ci-header").checked,
        policy: options.policy,
        prospects: options.prospects,
        private_individual: options.private_individual,
      };
      if (!first) body.mapping = importState.mapping;
      $("#ci-source").textContent = "Analyse en cours…";
      try {
        const payload = await api("./api/partners/import/preview", { method: "POST", body });
        importState.text = text;
        applyImportPreview(payload);
        $("#ci-source").textContent = `${(payload.summary || {}).rows || 0} ligne(s) lue(s) · séparateur ${payload.delimiter === "\t" ? "tabulation" : payload.delimiter}`;
      } catch (error) {
        $("#ci-source").textContent = error.message;
        toast(error.message, "error");
      }
    }

    async function loadFilePreview(first) {
      if (!importState.file) return loadPreview(first);
      const options = currentOptions();
      const body = {
        file_b64: importState.file.b64,
        filename: importState.file.name,
        has_header: $("#ci-header").checked,
        policy: options.policy,
        prospects: options.prospects,
        private_individual: options.private_individual,
      };
      if (!first) body.mapping = importState.mapping;
      $("#ci-source").textContent = "Lecture du fichier…";
      try {
        const payload = await api("./api/partners/import/file/preview", { method: "POST", body });
        importState.text = "";
        applyImportPreview(payload);
        $("#ci-source").textContent = `${importState.file.name} · ${(payload.summary || {}).rows || 0} ligne(s) lue(s) · ${(payload.notes || []).slice(-1)[0] || "feuille Clients"}`;
      } catch (error) {
        $("#ci-source").textContent = error.message;
        toast(error.message, "error");
      }
    }

    function applyImportPreview(payload) {
      importState.headers = payload.headers || [];
      importState.mapping = payload.mapping || {};
      importState.preview = payload;
      renderImportPreview(payload);
    }

    function renderImportPreview(payload) {
      const summary = payload.summary || {};
      const fields = payload.fields || [];
      const optionsFor = selected => fields.map(field =>
        `<option value="${esc(field.key)}" ${field.key === selected ? "selected" : ""}>${esc(field.label)}</option>`).join("");
      const mappingRows = (payload.headers || []).map((header, index) => {
        const selected = (payload.mapping || {})[String(index)] || "";
        const sample = ((payload.sample || [])[0] || [])[index] || "";
        return `<tr>
          <td><b>Colonne ${index + 1} · ${esc(header || "(sans titre)")}</b><span class="sub">Exemple : ${esc(String(sample).slice(0, 70) || "(vide)")}</span></td>
          <td><select data-ci-map="${index}" style="min-width:230px">
            <option value="" ${selected ? "" : "selected"}>Ignorer</option>
            ${optionsFor(selected)}
          </select></td>
        </tr>`;
      }).join("");
      const duplicates = (payload.entries || []).filter(entry => (entry.duplicates || []).length);
      const errors = (payload.entries || []).filter(entry => (entry.errors || []).length || (entry.warnings || []).length);
      const duplicateRows = duplicates.map(entry => `<tr>
        <td>${entry.row}</td><td>${esc(entry.name || "")}</td>
        <td>${esc((entry.duplicates[0] || {}).name || "")} (${esc((entry.duplicates[0] || {}).partner_id || "")})</td>
        <td>${esc(entry.duplicate_kind || "")}</td>
        <td>${entry.action === "update" ? "Mise à jour" : entry.action === "skip" ? "Ignorée" : "Nouvelle fiche (forcée)"}</td>
      </tr>`).join("");
      const errorRows = errors.map(entry => `<tr>
        <td>${entry.row}</td><td>${esc(entry.name || "")}</td>
        <td>${esc([...(entry.errors || []), ...(entry.warnings || [])].join(" "))}</td>
      </tr>`).join("");
      const count = Number(summary.new || 0) + Number(summary.updates || 0);
      const policyOptions = (payload.policies || []).map(policy =>
        `<option value="${esc(policy.key)}" ${policy.key === currentOptions().policy ? "selected" : ""}>${esc(policy.label)}</option>`).join("");
      $("#ci-result").innerHTML = `
        <div class="form-section" style="margin-top:14px">
          <h3>2 · Associer les colonnes</h3>
          <p class="small muted">Choisissez « Ignorer » pour ne pas reprendre une colonne. Le nom ou la raison sociale est obligatoire. Une cellule vide conserve la valeur déjà enregistrée.</p>
          <div class="table-wrap"><table class="data-table"><tbody>${mappingRows}</tbody></table></div>
          <div class="form-row" style="margin-top:10px;align-items:center;gap:12px;flex-wrap:wrap">
            <label class="checkline">Doublons <select id="ci-policy" style="min-width:220px">${policyOptions}</select></label>
            <label class="checkline"><input type="checkbox" id="ci-prospects"> Créer les nouvelles fiches en prospect</label>
            <label class="checkline"><input type="checkbox" id="ci-private"> Fiches de particuliers (sans contrôle SIRET)</label>
          </div>
        </div>
        <div class="form-section" style="margin-top:12px">
          <h3>3 · Vérification</h3>
          <p><b>${summary.rows || 0} ligne(s) lue(s) · ${summary.new || 0} nouvelle(s) fiche(s) · ${summary.updates || 0} mise(s) à jour · ${summary.skipped || 0} ignorée(s) · ${summary.errors || 0} en erreur</b></p>
          ${(payload.warnings || []).length ? `<p class="small" style="color:#a8641f">${esc(payload.warnings.join(" · "))}</p>` : ""}
          ${payload.fatal ? `<p class="small" style="color:#b5483b">${esc(payload.warnings.join(" "))}</p>` : ""}
          ${duplicateRows ? `<h4>Doublons détectés</h4><div class="table-wrap"><table class="data-table"><thead><tr><th>Ligne</th><th>Nom importé</th><th>Fiche existante</th><th>Ressemblance</th><th>Traitement</th></tr></thead><tbody>${duplicateRows}</tbody></table></div>` : ""}
          ${errorRows ? `<h4>Lignes ignorées ou à corriger</h4><div class="table-wrap"><table class="data-table"><thead><tr><th>Ligne</th><th>Nom</th><th>Raison</th></tr></thead><tbody>${errorRows}</tbody></table></div>` : ""}
          <p class="small muted" style="margin-top:10px">Cochez l'avertissement dans la barre du bas pour activer l'import. Rien n'est écrit avant ce geste.</p>
        </div>`;
      importFooter.innerHTML = `
        <label class="checkline left" style="font-size:11.5px"><input type="checkbox" id="ci-accept"> J'ai lu l'avertissement et je confirme l'import (${count} fiche(s))</label>
        <button class="secondary-button" id="ci-recheck">Vérifier à nouveau</button>
        <button class="secondary-button" id="ci-close-bottom">Fermer</button>
        <button class="primary-button" id="ci-import" disabled>Importer ${count} fiche(s)</button>`;
      $$("[data-ci-map]").forEach(select => {
        select.addEventListener("change", () => {
          importState.mapping[String(select.dataset.ciMap)] = select.value;
        });
      });
      $("#ci-close-bottom").onclick = closeModal;
      $("#ci-recheck").onclick = () => loadPreview(false);
      $("#ci-policy").onchange = () => loadPreview(false);
      $("#ci-prospects").onchange = () => loadPreview(false);
      $("#ci-private").onchange = () => loadPreview(false);
      $("#ci-accept").onchange = (event) => {
        $("#ci-import").disabled = !event.target.checked || count <= 0;
      };
      $("#ci-import").onclick = async () => {
        if (!$("#ci-accept").checked) {
          toast("Cochez l'avertissement avant d'importer.", "error");
          return;
        }
        const options = currentOptions();
        try {
          const body = {
            text: importState.text,
            has_header: $("#ci-header").checked,
            mapping: importState.mapping,
            policy: options.policy,
            prospects: options.prospects,
            private_individual: options.private_individual,
            confirmed: true,
          };
          if (importState.file) {
            body.file_b64 = importState.file.b64;
            body.filename = importState.file.name;
          }
          const response = await api("./api/partners/import/apply", {
            method: "POST",
            body,
          });
          const result = response.result || {};
          toast(result.message || "Import terminé.");
          closeModal();
          renderPartners("customer");
        } catch (error) {
          toast(error.message, "error");
        }
      };
    }
  }

  async function renderPartners(kind) {
    setLoading(true);
    try {
      const seg = kind === "customer"
        ? `<div class="segmented">
             <button data-seg="all" class="${state.params.prospects ? "" : "active"}">Tous</button>
             <button data-seg="prospects" class="${state.params.prospects ? "active" : ""}">Prospects</button>
           </div>`
        : "";
      setCrumbs(`<span class="muted">${kind === "customer" ? "Clients | Ventes" : "Fournisseurs | Achats"}</span> <span class="muted">/</span> <strong>${kind === "customer" ? "Clients | Prospects" : "Fournisseurs"}</strong>`);
      $("#view").innerHTML = `
        <div class="page-head">
          <div class="page-title">
            <h1>${kind === "customer" ? "Clients | Prospects" : "Fournisseurs"}</h1>
            <p>${kind === "customer" ? "Fiches clients, prospects et conditions commerciales" : "Fiches fournisseurs et conditions d'achat"}</p>
          </div>
          <div class="page-actions">
            ${kind === "customer" ? `<button class="secondary-button" id="import-partners">Importer une liste</button>` : ""}
            <button class="secondary-button" id="filter-partners">Filtres par champ</button>
            <button class="secondary-button" id="export-partners">Exporter Excel</button>
            <button class="primary-button" id="add-partner">+ ${kind === "customer" ? "Nouveau client" : "Nouveau fournisseur"}</button>
          </div>
        </div>
        <div class="card">
          <div class="table-toolbar">
            ${seg}
            <div class="search-field grow">
              <svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>
              <input id="partner-search" placeholder="Rechercher par code, nom, ville, SIRET…" value="${esc(state.params.q || "")}">
            </div>
            <label class="checkline"><input type="checkbox" id="show-archived" ${state.params.archived ? "checked" : ""}> Afficher les archives</label>
            <span class="small muted" id="partner-count"></span>
          </div>
          <div class="table-toolbar" id="partner-selection" style="display:none;background:#fff7ec">
            <span class="small"><strong id="partner-selected-count">0</strong> sélectionnée(s) · total
              <strong id="partner-selected-total">0,00 €</strong></span>
            <select id="partner-bulk-status" style="max-width:170px">
              <option value="1">En sommeil</option>
              <option value="2">Bloqué</option>
              <option value="0">Actif</option>
            </select>
            <button class="secondary-button" id="partner-bulk-apply">Appliquer le statut</button>
            <button class="secondary-button" id="partner-bulk-export">Exporter la sélection</button>
            <button class="secondary-button" id="partner-bulk-delete" style="color:#b5483b">Supprimer la sélection</button>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr>
                <th style="width:30px"><input type="checkbox" id="partner-all"></th>
                <th>Code</th><th>Nom</th><th>Statut</th><th>Ville</th>
                <th>SIRET / TVA</th><th>Condition</th>
                <th class="right">Encours</th><th class="right">Remise</th><th></th>
              </tr></thead>
              <tbody id="partner-rows"><tr><td colspan="10" class="empty"><span class="spinner"></span></td></tr></tbody>
            </table>
          </div>
        </div>`;

      const load = async () => {
        const params = new URLSearchParams({
          kind,
          q: state.params.q || "",
          archived: state.params.archived ? "1" : "0",
          prospects: state.params.prospects ? "1" : "0",
        });
        const payload = await api(`./api/partners?${params}`);
        state.partners = payload.data.partners;
        renderPartnerRows();
      };
      const renderPartnerRows = () => {
        const filtered = state.partners.filter(p => matchFieldFilters(p, state.partnerFilters, {
          condition: p => `${p.payment_term || ""} ${p.settlement_mode || ""}`,
          siret: p => `${p.siret || ""} ${p.vat_number || ""}`,
        }));
        $("#partner-count").textContent = `${filtered.length} fiche(s)`;
        $("#partner-rows").innerHTML = filtered.map(p => `
          <tr data-partner="${esc(p.id)}">
            <td><input type="checkbox" class="partner-check" value="${esc(p.id)}" data-balance="${Number(p.balance) || 0}"></td>
            <td class="code">${esc(p.id)}</td>
            <td><span class="name">${esc(p.name)}</span><span class="sub">${esc(p.email || p.contact || "")}${p.is_private_individual ? " · Client particulier" : ""}</span></td>
            <td>${statusBadge(p)}</td>
            <td>${esc(p.city || "—")}</td>
            <td><span class="small">${esc(p.siret || "—")}</span><span class="sub">${esc(p.vat_number || "")}</span></td>
            <td>${esc(p.payment_term || p.settlement_mode || "—")}</td>
            <td class="num">${kind === "customer" ? money(p.balance) : "—"}${p.exceed > 0 ? `<span class="sub" style="color:#b5483b">dépassement ${money(p.exceed)}</span>` : ""}</td>
            <td class="num">${num(p.discount)} %</td>
            <td class="actions"><button class="row-menu" title="Modifier" data-edit="${esc(p.id)}">✎</button></td>
          </tr>`).join("") || `<tr><td colspan="10" class="empty"><strong>Aucune fiche</strong>Créez une fiche ou modifiez la recherche.</td></tr>`;
        $$("#partner-rows tr[data-partner]").forEach(row => {
          row.addEventListener("click", (event) => {
            if (event.target.closest("input")) return;
            if (event.target.closest("[data-edit]")) {
              openPartnerForm(row.dataset.partner, kind);
            } else {
              openPartnerForm(row.dataset.partner, kind);
            }
          });
        });
        const selected = () => $$("#partner-rows .partner-check").filter(box => box.checked);
        const refreshSelection = () => {
          const boxes = selected();
          const total = boxes.reduce((sum, box) => sum + Number(box.dataset.balance || 0), 0);
          $("#partner-selection").style.display = boxes.length ? "" : "none";
          $("#partner-selected-count").textContent = boxes.length;
          $("#partner-selected-total").textContent = money(total);
          $("#partner-all").checked = boxes.length > 0 && boxes.length === $$("#partner-rows .partner-check").length;
        };
        $$("#partner-rows .partner-check").forEach(box => box.addEventListener("change", refreshSelection));
        $("#partner-all").onchange = (event) => {
          $$("#partner-rows .partner-check").forEach(box => { box.checked = event.target.checked; });
          refreshSelection();
        };
        $("#partner-bulk-apply").onclick = async () => {
          const boxes = selected();
          if (!boxes.length) return;
          const active_state = Number($("#partner-bulk-status").value);
          for (const box of boxes) {
            await api(`./api/partners/${encodeURIComponent(box.value)}/status`, {
              method: "POST", body: { active_state },
            });
          }
          toast(`${boxes.length} fiche(s) mises à jour.`);
          await load();
        };
        $("#partner-bulk-export").onclick = () => {
          const boxes = selected();
          const rows = boxes.map(box => state.partners.find(p => p.id === box.value)).filter(Boolean);
          downloadSelectionCsv("clients-selection.csv",
            ["Code", "Nom", "Statut", "Ville", "SIRET", "Encours"],
            rows.map(p => [p.id, p.name, p.status || "", p.city || "", p.siret || "", p.balance || 0]));
        };
        $("#partner-bulk-delete").onclick = async () => {
          const boxes = selected();
          if (!boxes.length) return;
          if (!window.confirm(`Supprimer définitivement ${boxes.length} fiche(s) ?\n\nLes fiches utilisées par des documents ou des règlements seront archivées, jamais effacées.`)) return;
          try {
            const response = await api("./api/partners/bulk-delete", {
              method: "POST",
              body: { ids: boxes.map(box => box.value), confirmed: true },
            });
            toast(response.message || `${boxes.length} fiche(s) traitée(s).`);
            await load();
          } catch (error) {
            toast(error.message, "error");
          }
        };
      };
      $("#add-partner").addEventListener("click", () => openPartnerForm(null, kind));
      if (kind === "customer") {
        $("#import-partners").addEventListener("click", () => openClientImport());
      }
      $("#export-partners").addEventListener("click", () => {
        window.location.href = `./api/export/xlsx?table=${kind === "customer" ? "customers" : "partners"}`;
      });
      $("#filter-partners").addEventListener("click", () => openFieldFilters({
        title: `Filtres par champ — ${kind === "customer" ? "Clients" : "Fournisseurs"}`,
        fields: [
          { key: "id", label: "Code" }, { key: "name", label: "Nom" },
          { key: "family", label: "Famille" }, { key: "status", label: "Statut" },
          { key: "city", label: "Ville" }, { key: "siret", label: "SIRET / TVA" },
          { key: "condition", label: "Condition de règlement" },
          { key: "account", label: "Compte" }, { key: "subsidiary", label: "Compte auxiliaire" },
        ],
        current: state.partnerFilters,
        onApply: values => {
          state.partnerFilters = values;
          $("#filter-partners").textContent = fieldFilterBadge(values);
          renderPartnerRows();
        },
      }));
      $("#filter-partners").textContent = fieldFilterBadge(state.partnerFilters);
      $("#show-archived").addEventListener("change", (event) => {
        state.params.archived = event.target.checked;
        load().catch(error => toast(error.message, "error"));
      });
      $$("#view [data-seg]").forEach(btn => btn.addEventListener("click", () => {
        state.params.prospects = btn.dataset.seg === "prospects";
        $$("#view [data-seg]").forEach(x => x.classList.toggle("active", x === btn));
        load().catch(error => toast(error.message, "error"));
      }));
      const search = $("#partner-search");
      search.addEventListener("input", debounce(() => {
        state.params.q = search.value;
        load().catch(error => toast(error.message, "error"));
      }, 220));
      await load();
    } catch (error) {
      $("#view").innerHTML = `<div class="empty"><strong>Erreur</strong>${esc(error.message)}</div>`;
    }
  }

  function linkedItemRowHtml(row = {}) {
    const items = state.boot?.lookups?.items || [];
    const price = row.price === null || row.price === undefined || row.price === ""
      ? "" : numInput(row.price);
    return `<tr class="linked-item-row">
      <td><select data-link="item_id">${options(items, row.item_id || "", "— Choisir un article —")}</select></td>
      <td><input data-link="reference" value="${esc(row.reference || "")}" placeholder="Réf. client" maxlength="60"></td>
      <td><input data-link="price" type="number" step="0.00001" min="0" value="${price}" placeholder="Tarif normal"></td>
      <td><input data-link="discount" type="number" step="0.01" min="0" max="100" value="${numInput(row.discount || 0)}"></td>
      <td><input data-link="note" value="${esc(row.note || "")}" placeholder="Note (facultatif)"></td>
      <td><button class="remove-linked" type="button" title="Retirer la liaison">×</button></td>
    </tr>`;
  }

  function collectLinkedItems(form) {
    const rows = [];
    $$(".linked-item-row", form).forEach(row => {
      const itemId = row.querySelector('[data-link="item_id"]').value;
      if (!itemId) return;
      const priceText = row.querySelector('[data-link="price"]').value.trim();
      rows.push({
        item_id: itemId,
        reference: row.querySelector('[data-link="reference"]').value.trim(),
        price: priceText === "" ? null : Number(priceText.replace(",", ".")),
        discount: Number(row.querySelector('[data-link="discount"]').value.replace(",", ".")) || 0,
        note: row.querySelector('[data-link="note"]').value.trim(),
      });
    });
    return rows;
  }

  function bindLinkedItems(form) {
    const tbody = $("#linked-item-rows", form);
    if (!tbody) return;
    $("#add-linked-item", form)?.addEventListener("click", () => {
      tbody.insertAdjacentHTML("beforeend", linkedItemRowHtml());
    });
    tbody.addEventListener("click", (event) => {
      if (event.target.classList.contains("remove-linked")) {
        event.target.closest(".linked-item-row").remove();
      }
    });
  }

  async function openPartnerForm(partnerId, kind) {
    let partner = null;
    try {
      if (partnerId) {
        const payload = await api(`./api/partners/${encodeURIComponent(partnerId)}`);
        partner = payload.partner;
        kind = partner.kind || kind;
      }
    } catch (error) {
      toast(error.message, "error");
      return;
    }
    const p = partner || { kind, active_state: 0, country: "France",
                           settlement_mode: "Virement", payment_term: "30 jours à réception" };
    const body = `
      <form id="partner-form" autocomplete="off">
        <div class="form-grid three">
          <div class="field"><label>Code tiers <span class="req">*</span></label>
            <input name="id" value="${esc(p.id || "")}" ${partner ? "readonly" : ""} required maxlength="20" placeholder="CLI004"></div>
          <div class="field span2"><label>Nom / Raison sociale <span class="req">*</span></label>
            <input name="name" value="${esc(p.name || "")}" required maxlength="60"></div>
          <div class="field"><label>Type</label>
            <select name="kind"><option value="customer" ${kind === "customer" ? "selected" : ""}>Client</option><option value="supplier" ${kind === "supplier" ? "selected" : ""}>Fournisseur</option></select></div>
          <div class="field"><label>Statut</label>
            <select name="active_state">
              <option value="0" ${Number(p.active_state || 0) === 0 ? "selected" : ""}>Actif</option>
              <option value="1" ${Number(p.active_state || 0) === 1 ? "selected" : ""}>En sommeil</option>
              <option value="2" ${Number(p.active_state || 0) === 2 ? "selected" : ""}>Bloqué</option>
            </select></div>
          <div class="field"><label>Prospect</label><label class="checkline" style="padding-top:7px"><input type="checkbox" name="is_prospect" ${p.is_prospect ? "checked" : ""}> Fiche prospect</label></div>
          <div class="field"><label>Client particulier</label><label class="checkline" style="padding-top:7px"><input type="checkbox" name="is_private_individual" ${p.is_private_individual ? "checked" : ""}> Aucun SIRET exigé</label></div>
          <div class="field"><label>SIRET</label><input name="siret" value="${esc(p.siret || "")}" maxlength="14" placeholder="14 chiffres (facultatif si particulier)"></div>
          <div class="field"><label>N° TVA intracommunautaire</label><input name="vat_number" value="${esc(p.vat_number || "")}" maxlength="20"></div>
          <div class="field"><label>Code NAF / APE</label><input name="naf" value="${esc(p.naf || "")}" maxlength="10"></div>
          <div class="field"><label>Forme juridique</label>
            <input name="legal_form" value="${esc(p.legal_form || "SARL")}" list="partner-legal-form-list" maxlength="60" placeholder="Ex. SCOP, SCIC, forme libre…">
            <datalist id="partner-legal-form-list">${(state.boot?.lookups?.legal_forms || ["SARL", "SAS", "Autre"]).map(v => `<option value="${esc(v)}">`).join("")}</datalist>
            <span class="small muted">Choisissez dans la liste ou saisissez une forme non pré-enregistrée.</span></div>
        </div>

        <div class="form-section"><h3>Coordonnées</h3>
          <div class="form-grid three">
            <div class="field span2"><label>Adresse</label><input name="address1" value="${esc(p.address1 || "")}"></div>
            <div class="field"><label>Complément</label><input name="address2" value="${esc(p.address2 || "")}"></div>
            <div class="field"><label>Code postal</label><input name="zip" value="${esc(p.zip || "")}" maxlength="10"></div>
            <div class="field"><label>Ville</label><input name="city" value="${esc(p.city || "")}"></div>
            <div class="field"><label>Pays</label><input name="country" value="${esc(p.country || "France")}"></div>
            <div class="field"><label>E-mail</label><input name="email" type="email" value="${esc(p.email || "")}"></div>
            <div class="field"><label>Téléphone</label><input name="phone" value="${esc(p.phone || "")}"></div>
            <div class="field"><label>Contact</label><input name="contact" value="${esc(p.contact || "")}"></div>
          </div>
        </div>

        <div class="form-section"><h3>Facturation & conditions</h3>
          <div class="form-grid three">
            <div class="field"><label>Famille de tiers</label>
              <input name="family" value="${esc(p.family || "")}" list="partner-family-list" placeholder="Aucune">
              <datalist id="partner-family-list">${(state.boot?.lookups?.family_names || []).map(f => `<option value="${esc(f)}">`).join("")}</datalist></div>
            <div class="field"><label>Remise client (%)</label><input name="discount" type="number" step="0.01" min="0" max="100" value="${numInput(p.discount || 0)}"></div>
            <div class="field"><label>Escompte (%)</label><input name="financial_discount" type="number" step="0.01" min="0" max="100" value="${numInput(p.financial_discount || 0)}"></div>
            <div class="field"><label>Mode de règlement</label>
              <select name="settlement_mode">${options(state.boot?.lookups?.payment_modes || ["Virement"], p.settlement_mode)}</select></div>
            <div class="field"><label>Condition de paiement</label>
              <select name="payment_term">${options(state.boot?.lookups?.payment_terms || ["30 jours à réception"], p.payment_term)}</select></div>
            <div class="field"><label>Jour de paiement (le X du mois)</label>
              <input name="payment_day" type="number" min="0" max="31" step="1" value="${numInput(p.payment_day || 0)}">
              <span class="small muted">Third.PaymentDate : 0 = non défini. Sert aux conditions « Le jour de paiement du tiers ».</span></div>
            <div class="field"><label>Commercial</label>
              <select name="colleague">${options((state.boot?.lookups?.colleagues || []).map(c => c.label), p.colleague || "", "Aucun")}</select></div>
            <div class="field"><label>Encours autorisé</label><input name="allowed_amount" type="number" step="0.01" min="0" value="${numInput(p.allowed_amount || 0)}"></div>
            <div class="field"><label>Encours initial reporté</label><input name="initial_amount" type="number" step="0.01" value="${numInput(p.initial_amount || 0)}"></div>
            <div class="field"><label>Retard de paiement : délai (jours)</label><input name="due_commitments_x_days" type="number" min="0" max="3650" value="${numInput(p.due_commitments_x_days ?? 5)}"></div>
            <div class="field"><label>Contrôle</label><label class="checkline" style="padding-top:7px"><input type="checkbox" name="check_exceed_commitment_date" ${p.check_exceed_commitment_date ? "checked" : ""}> Contrôler le retard de paiement</label></div>
            <div class="field"><label>Catégorie tarifaire</label>
              <select name="price_list">${options(state.boot?.lookups?.price_lists || ["Tarif général"], p.price_list || "Tarif général")}</select></div>
            <div class="field"><label>Compte collectif</label><input name="account" value="${esc(p.account || "")}" maxlength="20"></div>
            <div class="field"><label>Compte auxiliaire</label><input name="subsidiary" value="${esc(p.subsidiary || "")}" maxlength="20"></div>
            <div class="field span2"><label>Notes</label><textarea name="notes">${esc(p.notes || "")}</textarea></div>
          </div>
        </div>

        ${kind === "customer" ? `<div class="form-section">
          <div class="card-head" style="padding:0 0 8px">
            <div><h3 style="margin:0">Articles liés <span class="muted">(optionnel)</span></h3>
              <p class="small muted" style="margin:3px 0 0">Proposez en priorité certains articles à ce client, avec sa référence et un prix négocié. Le reste du catalogue reste disponible : aucune obligation.</p></div>
            <button type="button" class="secondary-button" id="add-linked-item">+ Lier un article</button>
          </div>
          <div class="table-wrap"><table class="data-table" id="linked-items-table">
            <thead><tr><th>Article</th><th>Référence client</th><th>Prix négocié HT</th><th>Remise %</th><th>Note</th><th></th></tr></thead>
            <tbody id="linked-item-rows">${(p.linked_items || []).map(linkedItemRowHtml).join("")}</tbody>
          </table></div>
          <p class="small muted" style="margin:8px 0 0">Prix vide = tarif général. Les articles liés apparaissent en tête des lignes de devis, commandes, bons de livraison et factures de ce client.</p>
        </div>` : ""}
      </form>`;
    const footer = `
      <button class="secondary-button" data-cancel>Annuler</button>
      <button class="primary-button" id="save-partner">${partner ? "Enregistrer" : "Créer la fiche"}</button>`;
    modal({
      title: partner ? `${partner.id} — ${partner.name}` : `Nouveau ${kind === "customer" ? "client" : "fournisseur"}`,
      subtitle: partner ? "Fiche tiers · les conditions sont reprises sur les pièces" : "Renseignez l'identité et les conditions commerciales",
      body, footer, wide: true,
    });
    $("[data-cancel]").addEventListener("click", closeModal);
    bindLinkedItems($("#partner-form"));
    $("#save-partner").addEventListener("click", (event) => withForm(event.currentTarget, async () => {
      const form = $("#partner-form");
      const data = Object.fromEntries(new FormData(form).entries());
      data.is_prospect = !!form.querySelector('[name="is_prospect"]').checked;
      data.is_private_individual = !!form.querySelector('[name="is_private_individual"]').checked;
      data.active_state = Number(data.active_state || 0);
      // La liaison article ↔ client est une possibilité : une liste vide
      // laisse simplement le catalogue complet disponible.
      data.linked_items = JSON.stringify(collectLinkedItems(form));
      data.discount = Number(String(data.discount).replace(",", ".")) || 0;
      data.financial_discount = Number(String(data.financial_discount).replace(",", ".")) || 0;
      data.allowed_amount = Number(String(data.allowed_amount).replace(",", ".")) || 0;
      data.initial_amount = Number(String(data.initial_amount).replace(",", ".")) || 0;
      data.payment_day = Math.max(0, Math.min(31,
        Number(String(data.payment_day).replace(",", ".")) || 0));
      data.check_exceed_commitment_date = form.querySelector('[name="check_exceed_commitment_date"]').checked ? 1 : 0;
      data.due_commitments_x_days = Math.max(0, Math.min(3650,
        Number(String(data.due_commitments_x_days).replace(",", ".")) || 0));
      if (partner) data.partner_id = partner.id;
      const payload = await api("./api/partners", { method: "POST", body: data });
      closeModal();
      toast(payload.message || "Fiche enregistrée.");
      await loadBootstrap();
      renderCurrent();
    }));
  }

  /* ------------------------------------------------------------------ */
  /* intervenants                                                        */
  /* ------------------------------------------------------------------ */
  async function renderColleagues() {
    setLoading(true);
    try {
      setCrumbs(`<span class="muted">Ressources</span> <span class="muted">/</span> <strong>Intervenants</strong>`);
      const payload = await api("./api/colleagues");
      const data = payload.data || {};
      const colleagues = data.colleagues || [];
      $("#view").innerHTML = `
        <div class="page-head">
          <div class="page-title"><h1>Intervenants</h1><p>Formateurs, commerciaux et techniciens proposés dans l'agenda, les tiers et les pièces</p></div>
          <div class="page-actions">
            <button class="secondary-button" id="colleague-options">Options des intervenants</button>
            <button class="secondary-button" id="colleague-planning">Planification</button>
            <button class="primary-button" id="add-colleague">+ Nouvel intervenant</button>
          </div>
        </div>
        <div class="kpi-grid">
          <div class="kpi-card"><span class="kpi-label">Intervenants</span><strong class="kpi-value">${colleagues.length}</strong><span class="kpi-foot">${colleagues.filter(c => c.active).length} actif(s)</span></div>
          <div class="kpi-card"><span class="kpi-label">Fonctions proposées</span><strong class="kpi-value">${(data.roles || []).length}</strong><span class="kpi-foot">modifiables dans Options & listes</span></div>
          <div class="kpi-card"><span class="kpi-label">Équipes</span><strong class="kpi-value">${(data.teams || []).length}</strong><span class="kpi-foot">${esc((data.teams || []).slice(0, 3).join(" · "))}</span></div>
        </div>
        <div class="card">
          <div class="card-head"><div><h2>Référentiel des intervenants</h2><p>Une fiche utilisée se désactive au lieu d'être supprimée</p></div>
            <div class="table-toolbar"><input id="colleague-search" placeholder="Rechercher un nom, une fonction…"><span class="muted" id="colleague-count"></span></div></div>
          <div class="table-wrap"><table class="data-table" id="colleague-table">
            <thead><tr><th>Code</th><th>Nom</th><th>Fonction</th><th>Équipe</th><th>Contact</th><th>Actif</th><th>Utilisé sur</th><th></th></tr></thead>
            <tbody id="colleague-rows"></tbody>
          </table></div>
        </div>`;
      const draw = () => {
        const q = ($("#colleague-search")?.value || "").trim().toLowerCase();
        const rows = colleagues.filter(c => !q ||
          `${c.id} ${c.name} ${c.role} ${c.team} ${c.email} ${c.phone}`.toLowerCase().includes(q));
        $("#colleague-count").textContent = `${rows.length} intervenant(s)`;
        $("#colleague-rows").innerHTML = rows.map(c => {
          const usage = c.usage || {};
          return `<tr data-colleague="${esc(c.id)}">
            <td class="code">${esc(c.id)}</td>
            <td><span class="name">${esc(c.name)}</span><span class="sub">${esc(c.email || c.notes || "")}</span></td>
            <td>${esc(c.role || "—")}</td>
            <td>${esc(c.team || "—")}</td>
            <td><span class="small">${esc(c.email || "—")}</span><span class="sub">${esc(c.phone || "")}</span></td>
            <td><span class="badge ${c.active ? "green" : "grey"}">${c.active ? "Actif" : "Inactif"}</span></td>
            <td><span class="small">${usage.planning || 0} créneau(x) · ${usage.documents || 0} pièce(s) · ${usage.partners || 0} tiers</span></td>
            <td class="actions"><button class="row-menu" title="Modifier" data-edit="${esc(c.id)}">✎</button></td>
          </tr>`;
        }).join("") || `<tr><td colspan="8" class="empty"><strong>Aucun intervenant</strong>Créez une fiche pour commencer.</td></tr>`;
        $$("#colleague-rows tr[data-colleague]").forEach(row => {
          row.addEventListener("click", () => {
            const colleague = colleagues.find(c => c.id === row.dataset.colleague);
            if (colleague) openColleagueForm(colleague);
          });
        });
      };
      draw();
      $("#colleague-search").addEventListener("input", debounce(draw, 150));
      $("#add-colleague").addEventListener("click", () => openColleagueForm(null));
      $("#colleague-options").addEventListener("click", () => navigate("settings", { tab: "options" }));
      $("#colleague-planning").addEventListener("click", () => toast("La planification détaillée est dans l'application de bureau."));
    } catch (error) {
      $("#view").innerHTML = `<div class="empty"><strong>Erreur</strong>${esc(error.message)}</div>`;
    }
  }

  function openColleagueForm(colleague) {
    const c = colleague || { id: "", name: "", role: "", team: "", email: "", phone: "", mobile: "", active: true, notes: "" };
    const roles = state.boot?.lookups?.colleague_roles || ["Formateur"];
    const teams = state.boot?.lookups?.colleague_teams || ["Formation"];
    const body = `
      <form id="colleague-form" autocomplete="off">
        <div class="form-grid three">
          <div class="field"><label>Code intervenant</label><input name="id" value="${esc(c.id || "")}" maxlength="20" placeholder="généré si vide"></div>
          <div class="field span2"><label>Nom et prénom <span class="req">*</span></label><input name="name" value="${esc(c.name || "")}" required maxlength="80"></div>
          <div class="field"><label>Fonction</label><select name="role">${options(roles, c.role || roles[0])}</select></div>
          <div class="field"><label>Équipe / pôle</label><select name="team">${options(teams, c.team || teams[0])}</select></div>
          <div class="field"><label>Actif</label><label class="checkline" style="padding-top:8px"><input type="checkbox" name="active" ${c.active !== false ? "checked" : ""}> Proposé dans les listes</label></div>
          <div class="field"><label>E-mail</label><input name="email" type="email" value="${esc(c.email || "")}"></div>
          <div class="field"><label>Téléphone</label><input name="phone" value="${esc(c.phone || "")}"></div>
          <div class="field"><label>Mobile</label><input name="mobile" value="${esc(c.mobile || "")}"></div>
          <div class="field span3"><label>Notes internes</label><textarea name="notes">${esc(c.notes || "")}</textarea></div>
        </div>
        <div class="notice" style="margin-top:12px">La fonction et l'équipe sont des listes modifiables : bouton « Options des intervenants ».</div>
      </form>`;
    modal({
      title: colleague ? `Fiche intervenant — ${c.name}` : "Nouvel intervenant",
      subtitle: "Formateurs, commerciaux et techniciens proposés dans l'agenda et sur les pièces",
      body,
      footer: `<button class="secondary-button" data-cancel>Annuler</button><button class="primary-button" id="save-colleague">Enregistrer</button>`,
      wide: true,
    });
    $("[data-cancel]").addEventListener("click", closeModal);
    $("#save-colleague").addEventListener("click", (event) => withForm(event.currentTarget, async () => {
      const form = $("#colleague-form");
      const data = Object.fromEntries(new FormData(form).entries());
      data.active = !!form.querySelector('[name="active"]').checked;
      if (colleague) data.colleague_id = colleague.id;
      const result = await api("./api/colleagues", { method: "POST", body: data });
      closeModal();
      toast(result.message || "Intervenant enregistré.");
      await loadBootstrap();
      renderColleagues();
    }));
  }

  /* ------------------------------------------------------------------ */
  /* articles                                                            */
  /* ------------------------------------------------------------------ */
  async function renderItems() {
    setLoading(true);
    try {
      setCrumbs(`<span class="muted">Produits | Stocks</span> <span class="muted">/</span> <strong>Articles</strong>`);
      $("#view").innerHTML = `
        <div class="page-head">
          <div class="page-title"><h1>Articles</h1><p>Biens, services et nomenclatures · prix, TVA, stock et marges</p></div>
          <div class="page-actions">
            <button class="secondary-button" id="filter-items">Filtres par champ</button>
            <button class="secondary-button" id="export-items">Exporter Excel</button>
            <button class="primary-button" id="add-item">+ Nouvel article</button>
          </div>
        </div>
        <div class="card">
          <div class="table-toolbar">
            <div class="search-field grow">
              <svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>
              <input id="item-search" placeholder="Rechercher un code, un libellé, une famille…" value="${esc(state.params.q || "")}">
            </div>
            <label class="checkline"><input type="checkbox" id="show-item-archived" ${state.params.archived ? "checked" : ""}> Afficher les archives</label>
            <span class="small muted" id="item-count"></span>
          </div>
          <div class="table-toolbar" id="item-selection" style="display:none;background:#fff7ec">
            <span class="small"><strong id="item-selected-count">0</strong> sélectionné(s) · valeur en stock
              <strong id="item-selected-total">0,00 €</strong></span>
            <button class="secondary-button" id="item-bulk-sleep">Mettre en sommeil</button>
            <button class="secondary-button" id="item-bulk-active">Réactiver</button>
            <button class="secondary-button" id="item-bulk-export">Exporter la sélection</button>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th style="width:30px"><input type="checkbox" id="item-all"></th>
                <th>Code</th><th>Libellé</th><th>Type</th><th>Sélection</th><th>Famille</th>
                <th class="right">PA HT</th><th class="right">PV HT</th><th class="right">TVA</th>
                <th class="right">Stock réel</th><th class="right">Seuil</th><th></th></tr></thead>
              <tbody id="item-rows"><tr><td colspan="12" class="empty"><span class="spinner"></span></td></tr></tbody>
            </table>
          </div>
        </div>`;
      const load = async () => {
        const params = new URLSearchParams({ q: state.params.q || "",
          archived: state.params.archived ? "1" : "0" });
        const payload = await api(`./api/items?${params}`);
        state.items = payload.data.items;
        const filtered = state.items.filter(it => matchFieldFilters(it, state.itemFilters));
        $("#item-count").textContent = `${filtered.length} article(s)`;
        $("#item-rows").innerHTML = filtered.map(it => `
          <tr data-item="${esc(it.id)}">
            <td><input type="checkbox" class="item-check" value="${esc(it.id)}" data-value="${Number(it.stock_value) || 0}"></td>
            <td class="code">${esc(it.id)}</td>
            <td><span class="name">${esc(it.caption)}</span><span class="sub">${esc(it.barcode || it.description || "")}</span></td>
            <td><span class="badge ${it.type === 1 ? "blue" : "grey"}">${esc(it.type_label)}</span></td>
            <td><span class="badge ${it.usage === "sale" ? "green" : it.usage === "purchase" ? "blue" : "grey"}">${esc(it.usage_short || it.usage_label || "Achat + vente")}</span></td>
            <td>${esc(it.family || "—")}${it.subfamily ? `<span class="sub">${esc(it.subfamily)}</span>` : ""}</td>
            <td class="num">${money(it.purchase_price)}</td>
            <td class="num">${money(it.sale_price_ht)}</td>
            <td class="num">${num(it.vat_rate)} %</td>
            <td class="num ${it.low_stock ? "movement-out" : ""}">${it.manage_stock ? num(it.real_stock) : "—"}</td>
            <td class="num">${it.manage_stock ? num(it.reorder_level) : "—"}</td>
            <td class="actions"><button class="row-menu" data-edit="${esc(it.id)}">✎</button></td>
          </tr>`).join("") || `<tr><td colspan="12" class="empty"><strong>Aucun article</strong>Créez votre premier article.</td></tr>`;
        $$("#item-rows tr[data-item]").forEach(row => {
          row.addEventListener("click", (event) => {
            if (event.target.closest("input")) return;
            openItemForm(row.dataset.item);
          });
        });
        const selectedItems = () => $$("#item-rows .item-check").filter(box => box.checked);
        const refreshItemSelection = () => {
          const boxes = selectedItems();
          const total = boxes.reduce((sum, box) => sum + Number(box.dataset.value || 0), 0);
          $("#item-selection").style.display = boxes.length ? "" : "none";
          $("#item-selected-count").textContent = boxes.length;
          $("#item-selected-total").textContent = money(total);
          $("#item-all").checked = boxes.length > 0 && boxes.length === $$("#item-rows .item-check").length;
        };
        $$("#item-rows .item-check").forEach(box => box.addEventListener("change", refreshItemSelection));
        $("#item-all").onchange = (event) => {
          $$("#item-rows .item-check").forEach(box => { box.checked = event.target.checked; });
          refreshItemSelection();
        };
        const applyItemStatus = async (active_state) => {
          const ids = selectedItems().map(box => box.value);
          if (!ids.length) return;
          await api("./api/items/status", { method: "POST", body: { ids, active_state } });
          toast(`${ids.length} article(s) mis à jour.`);
          await load();
        };
        $("#item-bulk-sleep").onclick = () => applyItemStatus(1);
        $("#item-bulk-active").onclick = () => applyItemStatus(0);
        $("#item-bulk-export").onclick = () => {
          const rows = selectedItems().map(box => state.items.find(it => it.id === box.value)).filter(Boolean);
          downloadSelectionCsv("articles-selection.csv",
            ["Code", "Libellé", "Type", "Famille", "PV HT", "TVA", "Stock réel", "Valeur stock"],
            rows.map(it => [it.id, it.caption, it.type_label, it.family || "",
              it.sale_price_ht, it.vat_rate, it.real_stock, it.stock_value]));
        };
      };
      $("#add-item").addEventListener("click", () => openItemForm(null));
      $("#export-items").addEventListener("click", () => { window.location.href = "./api/export/xlsx?table=items"; });
      $("#filter-items").addEventListener("click", () => openFieldFilters({
        title: "Filtres par champ — Articles",
        fields: [
          { key: "id", label: "Code" }, { key: "caption", label: "Libellé" },
          { key: "type_label", label: "Type" }, { key: "usage_short", label: "Sélection" },
          { key: "family", label: "Famille" }, { key: "barcode", label: "Code-barres" },
        ],
        current: state.itemFilters,
        onApply: values => {
          state.itemFilters = values;
          $("#filter-items").textContent = fieldFilterBadge(values);
          load().catch(error => toast(error.message, "error"));
        },
      }));
      $("#filter-items").textContent = fieldFilterBadge(state.itemFilters);
      $("#show-item-archived").addEventListener("change", (event) => {
        state.params.archived = event.target.checked;
        load().catch(error => toast(error.message, "error"));
      });
      const search = $("#item-search");
      search.addEventListener("input", debounce(() => {
        state.params.q = search.value;
        load().catch(error => toast(error.message, "error"));
      }, 220));
      await load();
    } catch (error) {
      $("#view").innerHTML = `<div class="empty"><strong>Erreur</strong>${esc(error.message)}</div>`;
    }
  }

  async function openItemForm(itemId) {
    let item = null;
    try {
      if (itemId) item = (await api(`./api/items/${encodeURIComponent(itemId)}`)).item;
    } catch (error) {
      toast(error.message, "error");
      return;
    }
    const it = item || { type: 0, vat_rate: 20, manage_stock: true, unit: "U", family: "Divers" };
    const body = `
      <form id="item-form" autocomplete="off">
        <div class="form-grid three">
          <div class="field"><label>Code article <span class="req">*</span></label>
            <input name="id" value="${esc(it.id || "")}" ${item ? "readonly" : ""} required maxlength="40"></div>
          <div class="field span2"><label>Libellé <span class="req">*</span></label>
            <input name="caption" value="${esc(it.caption || "")}" required maxlength="80"></div>
          <div class="field"><label>Type d'article</label>
            <select name="type">
              <option value="0" ${Number(it.type) === 0 ? "selected" : ""}>Bien</option>
              <option value="1" ${Number(it.type) === 1 ? "selected" : ""}>Service</option>
              <option value="2" ${Number(it.type) === 2 ? "selected" : ""}>Nomenclature commerciale</option>
              <option value="3" ${Number(it.type) === 3 ? "selected" : ""}>Nomenclature de fabrication</option>
            </select></div>
          <div class="field"><label>Sélection dans</label>
            <select name="usage">
              ${(state.boot?.lookups?.item_usages || [
                { value: "both", label: "Achats et ventes" },
                { value: "sale", label: "Ventes uniquement" },
                { value: "purchase", label: "Achats uniquement" },
              ]).map(u => `<option value="${esc(u.value)}" ${(it.usage || "both") === u.value ? "selected" : ""}>${esc(u.label)}</option>`).join("")}
            </select></div>
          <div class="field"><label>Famille</label>
            <input name="family" value="${esc(it.family || "")}" list="item-family-list">
            <datalist id="item-family-list">${(state.boot?.lookups?.item_families || []).map(f => `<option value="${esc(f)}">`).join("")}</datalist></div>
          <div class="field"><label>Sous-famille</label><input name="subfamily" value="${esc(it.subfamily || "")}"></div>
          <div class="field"><label>Unité</label>
            <select name="unit">
              ${(state.boot?.lookups?.units || [{ value: "U", label: "Unité" }]).map(u => (
                `<option value="${esc(u.value)}" ${String(it.unit || "U") === u.value ? "selected" : ""}>${esc(u.value)} — ${esc(u.label)}</option>`
              )).join("")}
            </select></div>
          <div class="field"><label>Prix d'achat HT</label><input name="purchase_price" type="number" step="0.00001" value="${numInput(it.purchase_price || 0)}"></div>
          <div class="field"><label>Prix de vente HT</label><input name="sale_price_ht" type="number" step="0.00001" value="${numInput(it.sale_price_ht || 0)}"></div>
          <div class="field"><label>Prix de vente TTC</label><input name="sale_price_ttc" id="item-price-ttc" type="number" step="0.00001" value="${numInput((Number(it.sale_price_ht) || 0) * (1 + (Number(it.vat_rate) || 0) / 100))}"><small>saisir le TTC remplit le HT</small></div>
          <div class="field"><label>Taux de TVA</label><select name="vat_rate">${vatOptions(it.vat_rate)}</select></div>
          <div class="field"><label>Frais généraux (%)</label><input name="charge_rate" type="number" step="0.01" value="${numInput(it.charge_rate || 0)}"></div>
          <div class="field"><label>Taux de marge (%)</label><input name="margin_rate" type="number" step="0.01" value="${numInput(it.margin_rate || 0)}"></div>
        </div>

        <div class="form-section"><h3>Stock</h3>
          <div class="form-grid three">
            <div class="field"><label>Gestion</label><label class="checkline" style="padding-top:8px"><input type="checkbox" name="manage_stock" ${it.manage_stock !== false ? "checked" : ""}> Géré en stock</label></div>
            <div class="field"><label>Stock négatif</label><label class="checkline" style="padding-top:8px"><input type="checkbox" name="allow_negative" ${it.allow_negative ? "checked" : ""}> Autoriser</label></div>
            <div class="field"><label>Emplacement</label><input name="location" value="${esc(it.location || "")}"></div>
            <div class="field"><label>Stock réel</label><input value="${num(it.real_stock || 0)}" readonly></div>
            <div class="field"><label>Seuil de réapprovisionnement</label><input name="reorder_level" type="number" step="0.001" value="${numInput(it.reorder_level || 0)}"></div>
            <div class="field"><label>PUMP</label><input value="${money(it.pump || 0)}" readonly></div>
          </div>
        </div>

        <div class="form-section"><h3>Facturation & description</h3>
          <div class="form-grid three">
            <div class="field"><label>Code-barres</label><input name="barcode" value="${esc(it.barcode || "")}"></div>
            <div class="field"><label>Éco-contribution DEEE</label><input name="ecotax_deee" type="number" step="0.0001" value="${numInput(it.ecotax_deee || 0)}"></div>
            <div class="field"><label>Éco-contribution</label><input name="ecotax" type="number" step="0.0001" value="${numInput(it.ecotax || 0)}"></div>
            <div class="field span3"><label>Description commerciale</label><textarea name="description">${esc(it.description || "")}</textarea></div>
          </div>
        </div>

        <div class="form-section"><h3>Clients liés</h3>
          ${(it.linked_customers || []).length ? `<div class="table-wrap"><table class="data-table">
            <thead><tr><th>Client</th><th>Référence client</th><th class="right">Prix négocié HT</th><th class="right">Remise</th></tr></thead>
            <tbody>${(it.linked_customers || []).map(row => `<tr>
              <td>${esc(row.id)} — ${esc(row.name)}</td>
              <td>${esc(row.reference || "—")}</td>
              <td class="right">${row.price == null ? "Tarif général" : money(row.price)}</td>
              <td class="right">${num(row.discount || 0)} %</td>
            </tr>`).join("")}</tbody>
          </table></div>` : `<p class="small muted" style="margin:0">Aucun client lié. La liaison facultative se crée depuis la fiche client, onglet « Articles liés » : l'article reste disponible pour tous les autres clients.</p>`}
        </div>
      </form>`;
    const footer = `<button class="secondary-button" data-cancel>Annuler</button>
      <button class="primary-button" id="save-item">${item ? "Enregistrer" : "Créer l'article"}</button>`;
    modal({ title: item ? `${item.id} — ${item.caption}` : "Nouvel article",
            subtitle: "Prix, TVA, stock et marges", body, footer, wide: true });
    $("[data-cancel]").addEventListener("click", closeModal);
    // Saisie HT ou TTC : l'autre montant suit le taux de TVA.
    const itemForm = $("#item-form");
    const priceHt = itemForm.querySelector('[name="sale_price_ht"]');
    const priceTtc = itemForm.querySelector('[name="sale_price_ttc"]');
    const vatField = itemForm.querySelector('[name="vat_rate"]');
    let priceDriver = null;
    const priceFactor = () => 1 + (Number(vatField.value.replace(",", ".")) || 0) / 100;
    priceHt.addEventListener("input", () => {
      priceDriver = "ht";
      priceTtc.value = ((Number(priceHt.value.replace(",", ".")) || 0) * priceFactor()).toFixed(5);
    });
    priceTtc.addEventListener("input", () => {
      priceDriver = "ttc";
      const factor = priceFactor();
      priceHt.value = ((Number(priceTtc.value.replace(",", ".")) || 0) / factor).toFixed(5);
    });
    vatField.addEventListener("change", () => {
      priceTtc.value = ((Number(priceHt.value.replace(",", ".")) || 0) * priceFactor()).toFixed(5);
    });
    $("#save-item").addEventListener("click", (event) => withForm(event.currentTarget, async () => {
      const form = $("#item-form");
      const data = Object.fromEntries(new FormData(form).entries());
      data.manage_stock = form.querySelector('[name="manage_stock"]').checked;
      data.allow_negative = form.querySelector('[name="allow_negative"]').checked;
      for (const key of ["purchase_price", "sale_price_ht", "sale_price_ttc", "vat_rate",
                         "charge_rate", "margin_rate", "reorder_level", "ecotax", "ecotax_deee"]) {
        data[key] = Number(String(data[key]).replace(",", ".")) || 0;
      }
      data.type = Number(data.type || 0);
      data.unece = data.unit;
      if (priceDriver === "ttc") data.fixed_mode = "PV TTC";
      else if (priceDriver === "ht") data.fixed_mode = "PV HT";
      if (item) data.item_id = item.id;
      const payload = await api("./api/items", { method: "POST", body: data });
      closeModal();
      toast(payload.message || "Article enregistré.");
      await loadBootstrap();
      renderCurrent();
    }));
  }

  /* ------------------------------------------------------------------ */
  /* documents                                                           */
  /* ------------------------------------------------------------------ */
  const SALE_TABS = [
    { label: "Toutes", types: "" },
    { label: "Devis", types: "1" },
    { label: "Commandes", types: "4" },
    { label: "Livraisons", types: "6,8" },
    { label: "Factures", types: "2,7,10" },
    { label: "Avoirs", types: "9,11" },
  ];
  const PURCHASE_TABS = [
    { label: "Toutes", types: "" },
    { label: "Demandes", types: "20" },
    { label: "Commandes", types: "21" },
    { label: "Réceptions", types: "22" },
    { label: "Factures", types: "23,25" },
    { label: "Avoirs", types: "24,26" },
  ];

  async function renderCgv() {
    setLoading(true);
    try {
      const payload = await api("./api/cgv");
      const cgv = payload.data;
      setCrumbs(`<span class="muted">Clients | Ventes</span> <span class="muted">/</span> <strong>CGV</strong>`);
      $("#view").innerHTML = `
        <div class="page-head"><div class="page-title">
          <h1>Conditions générales de vente</h1>
          <p>Rédigez, exportez en Word et joignez les CGV à l'impression des factures et devis.</p>
        </div><div class="page-actions">
          <a class="secondary-button" href="./api/cgv/docx">Exporter en Word</a>
          <button class="primary-button" id="save-cgv">Enregistrer</button>
        </div></div>
        <div class="card"><div class="card-body">
          <div class="field"><label>Titre</label><input id="cgv-title" value="${esc(cgv.title)}"></div>
          <div class="field" style="margin-top:10px"><label>Texte des CGV</label>
            <textarea id="cgv-text" rows="22" class="mono">${esc(cgv.text)}</textarea></div>
          <label class="checkline" style="margin-top:10px">
            <input type="checkbox" id="cgv-attach" ${cgv.attach_by_default ? "checked" : ""}>
            Joindre les CGV par défaut à l'impression
          </label>
          <div class="notice" style="margin-top:10px">Version ${esc(cgv.version)} · ${esc((cgv.updated || "—").replace("T", " ").slice(0, 16))} — les jetons {{societe.nom}}, {{societe.siret}}… sont remplacés à l'export et à l'impression.</div>
        </div></div>`;
      $("#save-cgv").addEventListener("click", async (event) => {
        event.currentTarget.disabled = true;
        try {
          const payload = await api("./api/cgv", { method: "POST", body: {
            title: $("#cgv-title").value,
            text: $("#cgv-text").value,
            attach_by_default: $("#cgv-attach").checked,
          }});
          toast(payload.message || "CGV enregistrées.");
          renderCgv();
        } catch (error) {
          toast(error.message, "error");
          event.currentTarget.disabled = false;
        }
      });
    } catch (error) {
      toast(error.message, "error");
    } finally {
      setLoading(false);
    }
  }

  async function renderDocuments(flow, types) {
    setLoading(true);
    try {
      const tabs = flow === "sale" ? SALE_TABS : PURCHASE_TABS;
      const activeType = state.params.types ?? types ?? "";
      setCrumbs(`<span class="muted">${flow === "sale" ? "Clients | Ventes" : "Fournisseurs | Achats"}</span> <span class="muted">/</span> <strong>${flow === "sale" ? "Documents de vente" : "Documents d'achat"}</strong>`);
      $("#view").innerHTML = `
        <div class="page-head">
          <div class="page-title"><h1>${flow === "sale" ? "Documents de vente" : "Documents d'achat"}</h1>
            <p>${flow === "sale" ? "Devis, commandes, bons de livraison, factures et avoirs" : "Demandes de prix, commandes, réceptions, factures et avoirs"}</p></div>
          <div class="page-actions">
            <button class="secondary-button" id="filter-docs">Filtres par champ</button>
            <button class="secondary-button" id="export-docs">Exporter Excel</button>
            <button class="primary-button" id="add-doc">+ Nouvelle pièce</button>
          </div>
        </div>
        <div class="card">
          <div class="table-toolbar">
            <div class="segmented">${tabs.map(t => `<button data-types="${t.types}" class="${String(activeType) === t.types ? "active" : ""}">${t.label}</button>`).join("")}</div>
            <div class="search-field grow">
              <svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>
              <input id="doc-search" placeholder="Rechercher un numéro, un tiers…" value="${esc(state.params.q || "")}">
            </div>
            <span class="small muted" id="doc-count"></span>
          </div>
          <div class="table-toolbar" id="doc-selection" style="display:none;background:#fff7ec">
            <span class="small"><strong id="doc-selected-count">0</strong> pièce(s) · total TTC
              <strong id="doc-selected-total">0,00 €</strong></span>
            ${flow === "sale" ? `<button class="secondary-button" id="doc-bulk-reminder">Relancer la sélection</button>` : ""}
            <button class="secondary-button" id="doc-bulk-export">Exporter la sélection</button>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th style="width:30px"><input type="checkbox" id="doc-all"></th>
                <th>Type</th><th>Numéro</th><th>Date</th><th>Tiers</th>
                <th class="right">HT</th><th class="right">TVA</th><th class="right">TTC</th>
                <th>État</th><th>RFE</th><th></th></tr></thead>
              <tbody id="doc-rows"><tr><td colspan="11" class="empty"><span class="spinner"></span></td></tr></tbody>
            </table>
          </div>
        </div>`;
      const load = async () => {
        const params = new URLSearchParams({ flow, types: state.params.types ?? "",
          q: state.params.q || "" });
        const payload = await api(`./api/documents?${params}`);
        state.documents = payload.data.documents;
        const filtered = state.documents.filter(d => matchFieldFilters(d, state.docFilters, {
          date: d => dateFr(d.date),
        }));
        $("#doc-count").textContent = `${filtered.length} pièce(s)`;
        $("#doc-rows").innerHTML = filtered.map(d => `
          <tr data-doc="${esc(d.id)}">
            <td><input type="checkbox" class="doc-check" value="${esc(d.id)}" data-total="${Number(d.total_ttc) || 0}" data-number="${esc(d.number)}" data-partner="${esc(d.partner_name || "")}" data-date="${esc(d.date || "")}"></td>
            <td><span class="badge ${d.type === 1 ? "blue" : d.type === 2 ? "green" : d.type === 9 ? "red" : "grey"}">${esc(d.type_label)}</span></td>
            <td class="code">${esc(d.number)}</td>
            <td class="nowrap">${dateFr(d.date)}</td>
            <td><span class="name">${esc(d.partner_name || "—")}</span><span class="sub">${esc(d.partner_id)}</span></td>
            <td class="num">${money(d.total_ht)}</td>
            <td class="num">${money(d.vat)}</td>
            <td class="num">${money(d.total_ttc)}</td>
            <td>${docBadge(d)}</td>
            <td><span class="small muted">${esc(d.rfe_status)}</span></td>
            <td class="actions"><button class="row-menu" title="Ouvrir">›</button></td>
          </tr>`).join("") || `<tr><td colspan="11" class="empty"><strong>Aucune pièce</strong>Créez un devis ou une facture.</td></tr>`;
        $$("#doc-rows tr[data-doc]").forEach(row => {
          row.addEventListener("click", (event) => {
            if (event.target.closest("input")) return;
            openDocument(row.dataset.doc);
          });
        });
        const selectedDocs = () => $$("#doc-rows .doc-check").filter(box => box.checked);
        const refreshDocSelection = () => {
          const boxes = selectedDocs();
          const total = boxes.reduce((sum, box) => sum + Number(box.dataset.total || 0), 0);
          $("#doc-selection").style.display = boxes.length ? "" : "none";
          $("#doc-selected-count").textContent = boxes.length;
          $("#doc-selected-total").textContent = money(total);
          $("#doc-all").checked = boxes.length > 0 && boxes.length === $$("#doc-rows .doc-check").length;
        };
        $$("#doc-rows .doc-check").forEach(box => box.addEventListener("change", refreshDocSelection));
        $("#doc-all").onchange = (event) => {
          $$("#doc-rows .doc-check").forEach(box => { box.checked = event.target.checked; });
          refreshDocSelection();
        };
        $("#doc-bulk-export").onclick = () => {
          const boxes = selectedDocs();
          downloadSelectionCsv("pieces-selection.csv",
            ["Type", "Numéro", "Date", "Tiers", "TTC"],
            boxes.map(box => {
              const doc = state.documents.find(d => d.id === box.value) || {};
              return [doc.type_label || "", doc.number || "", dateFr(doc.date), doc.partner_name || "", doc.total_ttc || 0];
            }));
        };
        const reminderButton = $("#doc-bulk-reminder");
        if (reminderButton) reminderButton.onclick = () => {
          const boxes = selectedDocs();
          if (!boxes.length) return;
          const total = boxes.reduce((sum, box) => sum + Number(box.dataset.total || 0), 0);
          const partners = [...new Set(boxes.map(box => box.dataset.partner).filter(Boolean))];
          const lines = boxes.map(box =>
            `<tr><td>${esc(box.dataset.number)}</td><td>${dateFr(box.dataset.date)}</td><td style="text-align:right">${money(Number(box.dataset.total || 0))}</td></tr>`).join("");
          const win = window.open("", "_blank");
          if (!win) { toast("Autorisez les fenêtres surgissantes pour imprimer la relance.", "error"); return; }
          win.document.write(`<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>Relance groupée</title>
            <style>body{font-family:Georgia,serif;margin:48px;color:#1b2733} table{width:100%;border-collapse:collapse;margin:14px 0}
            th,td{border-bottom:1px solid #d7dee7;padding:6px;text-align:left} h1{font-size:20px}</style></head><body>
            <h1>Relance de factures impayées</h1>
            <p>À l'attention de ${esc(partners.join(", ") || "notre client")},</p>
            <p>Sauf erreur de notre part, les factures suivantes restent impayées :</p>
            <table><thead><tr><th>Facture</th><th>Date</th><th style="text-align:right">Montant</th></tr></thead>
            <tbody>${lines}</tbody></table>
            <p><strong>Total restant dû : ${money(total)}</strong></p>
            <p>Nous vous remercions de bien vouloir procéder au règlement dans les meilleurs délais.</p>
            <p style="margin-top:28px">Gestion Plus</p>
            <script>window.onload = () => window.print();</script></body></html>`);
          win.document.close();
        };
      };
      $$("#view [data-types]").forEach(btn => btn.addEventListener("click", () => {
        state.params.types = btn.dataset.types;
        $$("#view [data-types]").forEach(x => x.classList.toggle("active", x === btn));
        load().catch(error => toast(error.message, "error"));
      }));
      $("#add-doc").addEventListener("click", () => openNewDocument(flow, flow === "sale" ? 1 : 21));
      $("#export-docs").addEventListener("click", () => { window.location.href = "./api/export/xlsx?table=documents"; });
      $("#filter-docs").addEventListener("click", () => openFieldFilters({
        title: "Filtres par champ — Documents",
        fields: [
          { key: "type_label", label: "Type" }, { key: "number", label: "Numéro" },
          { key: "date", label: "Date" }, { key: "partner_name", label: "Tiers" },
          { key: "partner_id", label: "Code tiers" }, { key: "state", label: "État" },
          { key: "rfe_status", label: "Statut RFE" },
        ],
        current: state.docFilters,
        onApply: values => {
          state.docFilters = values;
          $("#filter-docs").textContent = fieldFilterBadge(values);
          load().catch(error => toast(error.message, "error"));
        },
      }));
      $("#filter-docs").textContent = fieldFilterBadge(state.docFilters);
      const search = $("#doc-search");
      search.addEventListener("input", debounce(() => {
        state.params.q = search.value;
        load().catch(error => toast(error.message, "error"));
      }, 220));
      await load();
    } catch (error) {
      $("#view").innerHTML = `<div class="empty"><strong>Erreur</strong>${esc(error.message)}</div>`;
    }
  }

  function linkedRowsFor(partnerId) {
    return (state.boot?.lookups?.linked_items || {})[partnerId] || [];
  }

  function linkedItemFor(itemId) {
    return linkedRowsFor(state.docPartnerId).find(row => row.item_id === itemId) || null;
  }

  function itemsForFlow(flow) {
    const items = state.boot?.lookups?.items || [];
    const allowed = items.filter(item => !item.usage || item.usage === "both"
      || (flow === "purchase" ? item.usage === "purchase" : item.usage === "sale"));
    if (flow !== "sale") return allowed;
    const order = new Map(linkedRowsFor(state.docPartnerId)
      .map((row, index) => [row.item_id, index]));
    return [...allowed]
      .sort((a, b) => {
        const ai = order.has(a.value) ? order.get(a.value) : 9999;
        const bi = order.has(b.value) ? order.get(b.value) : 9999;
        return ai - bi || String(a.label).localeCompare(String(b.label), "fr");
      })
      .map(item => order.has(item.value)
        ? { ...item, label: `${item.label} · lié` }
        : item);
  }
  function docLineRow(line = {}, index = 0) {
    const items = itemsForFlow(state.docFlow);
    const selected = line.item_id || "";
    const link = linkedItemFor(selected);
    return `<tr class="doc-line" data-index="${index}">
      <td><select class="li-item" data-field="item_id">${options(items, selected, "— Ligne libre —")}</select>
        <input class="li-caption" data-field="caption" placeholder="Libellé de la ligne" value="${esc(line.caption || "")}" style="margin-top:4px">
        <div class="small muted li-link-note">${link ? `Article lié${link.reference ? ` · réf. ${esc(link.reference)}` : ""}${link.price != null ? ` · prix négocié ${money(link.price)}` : ""}` : ""}</div></td>
      <td><input class="li-qty" data-field="qty" type="number" step="0.00001" min="0" value="${numInput(line.qty ?? 1)}"></td>
      <td><input class="li-price" data-field="pu_ht" type="number" step="0.00001" value="${numInput(line.pu_ht ?? 0)}"></td>
      <td><input class="li-disc" data-field="discount" type="number" step="0.01" min="0" max="100" value="${numInput(line.discount ?? 0)}"></td>
      <td><select class="li-vat" data-field="vat_rate">${vatOptions(line.vat_rate ?? 20)}</select></td>
      <td class="li-total">${money((line.qty || 0) * (line.pu_ht || 0) * (1 - (line.discount || 0) / 100))}</td>
      <td><button class="remove-line" type="button" title="Retirer">×</button></td>
    </tr>`;
  }

  function bindDocLineRows() {
    const items = itemsForFlow(state.docFlow);
    const byId = Object.fromEntries(items.map(i => [i.value, i]));
    const table = $("#doc-lines");
    if (!table) return;
    table.addEventListener("change", (event) => {
      const row = event.target.closest(".doc-line");
      if (!row) return;
      if (event.target.classList.contains("li-item")) {
        const item = byId[event.target.value];
        if (item) {
          const link = state.docFlow === "sale" ? linkedItemFor(item.value) : null;
          const unitPrice = link && link.price != null
            ? link.price
            : (state.docFlow === "purchase" ? item.purchase_price : item.price);
          row.querySelector('[data-field="pu_ht"]').value = num(unitPrice);
          if (link) row.querySelector('[data-field="discount"]').value = num(link.discount || 0);
          row.querySelector('[data-field="vat_rate"]').value = String(item.vat_rate);
          if (!row.querySelector('[data-field="caption"]').value) {
            row.querySelector('[data-field="caption"]').value = item.caption
              || item.label.split(" — ").slice(1).join(" — ");
          }
          const note = row.querySelector(".li-link-note");
          if (note) {
            note.textContent = link
              ? `Article lié${link.reference ? ` · réf. ${link.reference}` : ""}${link.price != null ? ` · prix négocié ${money(link.price)}` : ""}`
              : "";
          }
        }
      }
      updateDocLineTotal(row);
    });
    table.addEventListener("input", (event) => {
      const row = event.target.closest(".doc-line");
      if (row) updateDocLineTotal(row);
    });
    table.addEventListener("click", (event) => {
      if (event.target.classList.contains("remove-line")) {
        const rows = $$(".doc-line", table);
        if (rows.length > 1) event.target.closest(".doc-line").remove();
        else toast("Le document doit garder au moins une ligne.", "error");
      }
    });
    $("#add-doc-line")?.addEventListener("click", () => {
      const tbody = $("#doc-lines");
      tbody.insertAdjacentHTML("beforeend", docLineRow({ qty: 1, pu_ht: 0, discount: 0, vat_rate: 20 }, $$(".doc-line", tbody).length));
    });
    $("#doc-form [name='partner_id']")?.addEventListener("change", (event) => {
      state.docPartnerId = event.target.value;
      const available = itemsForFlow(state.docFlow);
      $$(".doc-line .li-item").forEach(select => {
        const current = select.value;
        select.innerHTML = options(available, current, "— Ligne libre —");
      });
      const hint = $("#linked-hint");
      const rows = linkedRowsFor(state.docPartnerId);
      if (hint) {
        hint.textContent = state.docFlow === "sale" && rows.length
          ? `Ce client a ${rows.length} article(s) lié(s) : ils apparaissent en tête et leur prix négocié s'applique. Le catalogue complet reste disponible.`
          : "Aucun article lié à ce client : le catalogue complet reste disponible. La liaison est facultative et se règle dans la fiche client.";
      }
    });
  }

  function updateDocLineTotal(row) {
    const qty = Number(row.querySelector('[data-field="qty"]').value.replace(",", ".")) || 0;
    const pu = Number(row.querySelector('[data-field="pu_ht"]').value.replace(",", ".")) || 0;
    const disc = Number(row.querySelector('[data-field="discount"]').value.replace(",", ".")) || 0;
    row.querySelector(".li-total").textContent = money(qty * pu * (1 - disc / 100));
  }

  function collectDocLines() {
    return $$(".doc-line").map(row => ({
      item_id: row.querySelector('[data-field="item_id"]').value,
      caption: row.querySelector('[data-field="caption"]').value,
      qty: Number(row.querySelector('[data-field="qty"]').value.replace(",", ".")) || 0,
      pu_ht: Number(row.querySelector('[data-field="pu_ht"]').value.replace(",", ".")) || 0,
      discount: Number(row.querySelector('[data-field="discount"]').value.replace(",", ".")) || 0,
      vat_rate: Number(row.querySelector('[data-field="vat_rate"]').value.replace(",", ".")) || 0,
    })).filter(line => line.item_id || line.caption);
  }

  async function openNewDocument(flow, preferredType = null) {
    const types = (state.boot?.lookups?.types?.[flow] || []).filter(t =>
      flow === "sale" ? [1, 2, 4, 6, 9, 10].includes(t.value)
                      : [20, 21, 22, 23, 25].includes(t.value));
    const partners = flow === "sale"
      ? (state.boot?.lookups?.customers || [])
      : (state.boot?.lookups?.suppliers || []);
    if (!partners.length) {
      toast(`Créez d'abord un ${flow === "sale" ? "client" : "fournisseur"}.`, "error");
      openPartnerForm(null, flow === "sale" ? "customer" : "supplier");
      return;
    }
    const selectedType = preferredType || types[0]?.value || (flow === "sale" ? 1 : 21);
    state.docFlow = flow;
    state.docPartnerId = partners[0]?.value || "";
    const body = `
      <form id="doc-form" autocomplete="off">
        <div class="form-grid three">
          <div class="field"><label>Type de pièce</label>
            <select name="type">${options(types, selectedType)}</select></div>
          <div class="field span2"><label>Tiers <span class="req">*</span></label>
            <select name="partner_id">${options(partners, partners[0]?.value)}</select></div>
          <div class="field"><label>Date</label><input name="date" type="date" value="${today()}"></div>
          <div class="field"><label>Mode de règlement</label>
            <select name="payment_mode">${options(state.boot?.lookups?.payment_modes || ["Virement"], "Virement")}</select></div>
          <div class="field"><label>Condition de paiement</label>
            <select name="payment_term">${options(state.boot?.lookups?.payment_terms || ["30 jours à réception"], "30 jours à réception")}</select></div>
        </div>
        <div class="form-section">
          <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px">
            <h3 style="margin:0">Lignes de la pièce</h3>
            <button type="button" class="secondary-button" id="add-doc-line">+ Ajouter une ligne</button>
          </div>
          <div class="table-wrap">
            <table class="line-editor" id="doc-lines"><thead><tr>
              <th>Article / libellé</th><th>Qté</th><th>PU HT</th><th>Remise %</th><th>TVA</th><th class="right">Total HT</th><th></th>
            </tr></thead><tbody>${docLineRow({ qty: 1, pu_ht: partners.length ? 0 : 0, discount: 0, vat_rate: 20 })}</tbody></table>
          </div>
          <p class="small muted" id="linked-hint" style="margin:8px 0 0">${flow === "sale" && linkedRowsFor(state.docPartnerId).length ? `Ce client a ${linkedRowsFor(state.docPartnerId).length} article(s) lié(s) : ils apparaissent en tête et leur prix négocié s'applique. Le catalogue complet reste disponible.` : "Aucun article lié à ce client : le catalogue complet reste disponible. La liaison est facultative et se règle dans la fiche client."}</p>
        </div>
        <div class="form-section">
          <div class="field"><label>Notes / conditions particulières</label><textarea name="notes" placeholder="Conditions, référence, mentions…"></textarea></div>
        </div>
      </form>`;
    const footer = `<button class="secondary-button" data-cancel>Annuler</button>
      <button class="primary-button" id="save-doc">Créer la pièce</button>`;
    modal({ title: "Nouvelle pièce", subtitle: flow === "sale" ? "Vente · le devis reste modifiable jusqu'à validation" : "Achat · la réception mouvemente le stock",
            body, footer, wide: true });
    bindDocLineRows();
    $("[data-cancel]").addEventListener("click", closeModal);
    $("#save-doc").addEventListener("click", (event) => withForm(event.currentTarget, async () => {
      const form = $("#doc-form");
      const data = Object.fromEntries(new FormData(form).entries());
      data.type = Number(data.type);
      data.lines = collectDocLines();
      if (!data.lines.length) throw new Error("Ajoutez au moins une ligne.");
      const payload = await api("./api/documents", { method: "POST", body: data });
      closeModal();
      toast("Pièce créée en brouillon.");
      await loadBootstrap();
      openDocument(payload.data.document.id);
      if (state.view.startsWith("documents") || state.view === "dashboard") renderCurrent();
    }));
  }

  async function openDocument(docId) {
    let detail;
    try {
      detail = (await api(`./api/documents/${encodeURIComponent(docId)}`)).data;
    } catch (error) {
      toast(error.message, "error");
      return;
    }
    const d = detail.document;
    const lineRows = detail.lines.map(line => `
      <tr>
        <td><b>${esc(line.caption || line.item_id || "Ligne libre")}</b>${line.description ? `<span class="sub">${esc(line.description)}</span>` : ""}${line.purchase_nature ? ` <span class="badge blue">${esc(line.purchase_nature)}</span>` : ""}${(line.planning_dates || []).map(d => `<span class="sub planning-date">${esc(d)}</span>`).join("")}</td>
        <td class="num">${num(line.qty)} ${esc(line.unit)}</td>
        <td class="num">${money(line.pu_ht)}</td>
        <td class="num">${num(line.discount)} %</td>
        <td class="num">${num(line.vat_rate)} %</td>
        <td class="num">${money(line.amount_ht)}</td>
      </tr>`).join("");
    const vatRows = (detail.totals.vat_breakdown || []).map(row => `
      <tr><td>${num(row.rate ?? row.vat_rate ?? 0)} %</td><td class="right">${money(row.base_before_discount ?? row.base ?? 0, true)}</td><td class="right">− ${money(row.footer_discount ?? 0, true)}</td><td class="right">− ${money(row.financial_discount ?? 0, true)}</td><td class="right">${money(row.base ?? row.amount_ht ?? 0, true)}</td><td class="right">${money(row.amount ?? row.vat ?? 0, true)}</td></tr>`).join("");
    const breakdownRows = (detail.totals.breakdown || []).map(row => {
      if (row.kind === "section") {
        return `<tr class="breakdown-section"><td colspan="2">${esc(row.label)}</td></tr>`;
      }
      const value = Number(row.value || 0);
      const bold = row.kind === "subtotal" || row.kind === "total";
      return `<tr class="${row.kind === "total" ? "grand" : (bold ? "subtotal" : "")}"><td style="padding-left:${10 + (Number(row.level) || 0) * 14}px">${esc(row.label)}</td><td class="right" style="${value < 0 ? "color:#b42318" : ""}">${value < 0 ? "− " : ""}${money(Math.abs(value), true)}</td></tr>`;
    }).join("");
    const targets = (detail.targets || []).map(t => `<option value="${t.value}">${esc(t.label)}</option>`).join("");
    const actions = [];
    if (detail.can_validate) actions.push(`<button class="primary-button" data-act="validate">Valider</button>`);
    if (detail.can_revalidate) actions.push(`<button class="secondary-button" data-act="validate">Valider à nouveau</button>`);
    if (targets) actions.push(`<select id="target-type" style="max-width:170px;padding:6px;border:1px solid #ccd9e7;border-radius:7px">${targets}</select><button class="secondary-button" data-act="transform">Transformer</button>`);
    if (detail.can_deliver) actions.push(`<button class="secondary-button" data-act="deliver">Livrer / réceptionner</button>`);
    if (detail.can_credit) actions.push(`<button class="secondary-button" data-act="credit">Avoir total</button>`);
    if (detail.can_edit) actions.push(`<button class="secondary-button" data-act="refresh">Mettre à jour depuis les fiches</button>`);
    if (detail.can_devalidate) actions.push(`<button class="secondary-button" data-act="devalidate">Supprimer / dévalider</button>`);
    actions.push(`<a class="secondary-button" href="./api/documents/${encodeURIComponent(d.id)}/pdf" target="_blank" rel="noopener">PDF</a>`);
    if (detail.document.flow === "sale") {
      actions.push(`<button class="secondary-button" data-act="cgv">${detail.document.attach_cgv ? "CGV jointes ✓" : "Joindre les CGV"}</button>`);
    }

    const nextLine = detail.can_edit ? `
      <div class="form-section">
        <h3>Ajouter une ligne</h3>
        <div class="form-grid three" id="detail-line-form">
          <div class="field span2"><label>Article</label>
            <select id="detail-item">${options(itemsForFlow(detail.document.flow), "", "— Choisir —")}</select></div>
          <div class="field"><label>Quantité</label><input id="detail-qty" type="number" step="0.00001" value="1"></div>
          <div class="field"><label>PU HT</label><input id="detail-pu" type="number" step="0.00001" value="0"></div>
          <div class="field"><label>Remise %</label><input id="detail-disc" type="number" step="0.01" value="0"></div>
          <div class="field"><label>TVA</label><select id="detail-vat">${vatOptions(20)}</select></div>
          ${detail.document.flow === "purchase" ? `<div class="field"><label>Nature de l'achat</label>
            <select id="detail-nature">
              <option value="">Matière première / marchandise</option>
              <option value="Immobilisation">Immobilisation (compte 218000)</option>
              <option value="Consommation">Consommation (compte 606000)</option>
            </select></div>` : ""}
        </div>
        <div style="margin-top:9px"><button class="secondary-button" id="add-detail-line">Ajouter la ligne</button></div>
      </div>` : "";

    const body = `
      <div class="doc-head">
        <div>
          <div class="doc-title"><h2>${esc(d.type_label)} ${esc(d.number)}</h2>${docBadge(d)}</div>
          <div class="doc-meta"><span>${esc(d.partner_name || "—")}</span><span>Date ${dateFr(detail.date)}</span>
            ${detail.due_date ? `<span>Échéance ${dateFr(detail.due_date)}</span>` : ""}
            ${detail.delivery_date ? `<span>Livraison ${dateFr(detail.delivery_date)}</span>` : ""}
            <span>${esc(detail.payment_term || "")}</span>
            ${d.sealed ? `<span class="badge blue">Scellée</span>` : ""}</div>
        </div>
        <div class="doc-actions">${actions.join("")}</div>
      </div>
      <div class="doc-grid">
        <div>
          <div class="panel-box">
            <div class="panel-box-head">Lignes · ${detail.lines.length}</div>
            <div class="table-wrap">
              <table class="data-table" style="min-width:0">
                <thead><tr><th>Désignation</th><th class="right">Qté</th><th class="right">PU HT</th><th class="right">Remise</th><th class="right">TVA</th><th class="right">Montant HT</th></tr></thead>
                <tbody>${lineRows || `<tr><td colspan="6" class="empty">Aucune ligne.</td></tr>`}</tbody>
              </table>
            </div>
          </div>
          ${nextLine}
          <div class="doc-history">
            <div class="panel-box-head" style="background:transparent;border:0;padding-left:0">Historique</div>
            <ul class="timeline">
              ${(detail.history || []).map(h => `<li><b>${esc(h.action)}</b><small>${esc(h.date)} · ${esc(h.user || "Administrateur")}</small>${h.detail ? `<div class="small muted">${esc(h.detail)}</div>` : ""}</li>`).join("") || `<li><b>Création</b><small>${dateFr(detail.date)}</small></li>`}
              ${(detail.validation_history || []).map(h => `<li><b>${esc(h.action)}</b><small>${esc(h.at || "")}</small></li>`).join("")}
            </ul>
          </div>
        </div>
        <div>
          <div class="panel-box">
            <div class="panel-box-head">Récapitulatif</div>
            <div class="panel-box-body">
              <table class="totals">
                ${breakdownRows || `<tr><td>Total HT</td><td>${money(detail.totals.amount_ht, true)}</td></tr><tr><td>TVA</td><td>${money(detail.totals.vat, true)}</td></tr><tr class="grand"><td>Net à payer TTC</td><td>${money(detail.totals.net_to_pay || detail.totals.amount_ttc, true)}</td></tr>`}
                <tr><td class="muted">Marge brute</td><td class="muted">${money(detail.totals.margin, true)}</td></tr>
              </table>
              ${vatRows ? `<div class="form-section" style="margin-top:10px;padding-top:9px"><div class="panel-box-head" style="padding:0 0 6px;border:0;background:transparent">Ventilation TVA</div><div class="table-wrap"><table class="totals"><tr class="muted"><td>Taux</td><td class="right">Base HT</td><td class="right">Remise</td><td class="right">Escompte</td><td class="right">Net fin.</td><td class="right">TVA</td></tr>${vatRows}</table></div></div>` : ""}
            </div>
          </div>
          <div class="panel-box" style="margin-top:12px">
            <div class="panel-box-head">Informations</div>
            <div class="panel-box-body">
              <table class="totals">
                <tr><td>Mode de règlement</td><td>${esc(detail.payment_mode || "—")}</td></tr>
                <tr><td>Référence</td><td>${esc(detail.reference || "—")}</td></tr>
                <tr><td>Catégorie RFE</td><td>${esc(detail.operation_category || "—")}</td></tr>
                <tr><td>Statut RFE</td><td>${esc(d.rfe_status || "—")}</td></tr>
                <tr><td>Origine</td><td>${esc(detail.origin_number || "—")}</td></tr>
              </table>
              ${detail.notes ? `<div class="form-section" style="margin-top:8px;padding-top:9px"><div class="small muted">${esc(detail.notes)}</div></div>` : ""}
            </div>
          </div>
        </div>
      </div>`;
    const footer = `<button class="secondary-button" data-cancel>Fermer</button>`;
    modal({ title: `${d.type_label} · ${d.number}`, subtitle: "Fiche commerciale", body, footer, wide: true });
    $("[data-cancel]").addEventListener("click", closeModal);

    const reload = async () => { closeModal(); await loadBootstrap(); await openDocument(d.id); renderCurrent(); };
    $$(".doc-actions [data-act]").forEach(btn => btn.addEventListener("click", async () => {
      const act = btn.dataset.act;
      btn.disabled = true;
      try {
        if (act === "validate") {
          const again = Boolean(d.validation_state);
          const ok = await confirmAction({
            title: again ? "Valider à nouveau la pièce" : "Valider le document",
            subtitle: `${d.type_label} · ${d.number}`,
            message: again
              ? `La pièce ${d.type_label} ${d.number} est déjà validée et scellée.\n\nEnregistrer une nouvelle validation ? Le numéro, les lignes et les montants restent inchangés.`
              : `Valider ${d.type_label} ${d.number} ?\n\nNet à payer : ${money(detail.totals?.net_to_pay ?? d.total_ttc ?? 0)}\n\nLe numéro deviendra définitif et le document sera scellé (anti-fraude).`,
            confirmLabel: again ? "Valider à nouveau" : "Valider le document",
          });
          if (!ok) return;
          const payload = await api(`./api/documents/${encodeURIComponent(d.id)}/validate`, { method: "POST", body: {} });
          toast(payload.message || "Pièce validée.");
        } else if (act === "cgv") {
          const joined = !detail.document.attach_cgv;
          await api(`./api/documents/${encodeURIComponent(d.id)}`, {
            method: "PUT", body: { attach_cgv: joined },
          });
          toast(joined ? "CGV jointes : le PDF les imprimera avec la pièce."
                       : "CGV retirées de l'impression.");
          await reload();
        } else if (act === "devalidate") {
          modal({
            title: "Suppression impossible — pièce validée et scellée",
            subtitle: `${d.type_label} · ${d.number}`,
            body: `<div class="notice" style="background:#FDECEC;border-color:#F3C7C7;color:#8E2B2B">
                ${esc(d.type_label)} ${esc(d.number)} a reçu son numéro définitif.
                La conformité anti-fraude interdit sa suppression.<br><br>
                Une dévalidation exceptionnelle par code développeur est possible :
                elle rouvre la pièce, retire son échéance et conserve le motif dans
                l'historique.
              </div>
              <div class="form-grid two" style="margin-top:12px">
                <div class="field span2"><label>Motif de la dévalidation (obligatoire)</label>
                  <input id="deval-reason" autocomplete="off" placeholder="Ex. erreur de saisie, doublon…"></div>
                <div class="field span2"><label>Code développeur</label>
                  <input id="deval-code" type="password" autocomplete="off"></div>
              </div>
              <div class="small muted" style="margin-top:6px">Le code n'est accepté que depuis cette fenêtre, ouverte par le bouton Supprimer.</div>
              <div class="modal-error hidden" id="deval-error"></div>`,
            footer: `<button class="secondary-button" data-cancel>Annuler</button>
                     <button class="primary-button" id="deval-submit" style="background:#D64545">Dévalider et déverrouiller</button>`,
            wide: true,
          });
          $("[data-cancel]").addEventListener("click", closeModal);
          $("#deval-submit").addEventListener("click", async (event) => {
            const button = event.currentTarget;
            button.disabled = true;
            try {
              const payload = await api(`./api/documents/${encodeURIComponent(d.id)}/devalidate`, {
                method: "POST",
                body: { reason: $("#deval-reason").value, code: $("#deval-code").value },
              });
              toast(payload.message || "Pièce dévalidée et déverrouillée.");
              closeModal();
              await loadBootstrap();
              await openDocument(d.id);
              renderCurrent();
            } catch (error) {
              formError(error.message);
              button.disabled = false;
            }
          });
          $("#deval-reason").focus();
          return;
        } else if (act === "transform") {
          const target = Number($("#target-type").value);
          const targetLabel = $("#target-type").selectedOptions[0]?.textContent || "la nouvelle pièce";
          const ok = await confirmAction({
            title: "Transformer le document",
            subtitle: `${d.type_label} · ${d.number}`,
            message: d.validation_state
              ? `Créer ${targetLabel} depuis ${d.type_label} ${d.number} ?\n\nLa nouvelle pièce restera un brouillon à vérifier et à valider vous-même.`
              : `La transformation en ${targetLabel} va d'abord valider et sceller ${d.type_label} ${d.number}.\n\nLa nouvelle pièce restera un brouillon à vérifier et à valider vous-même.`,
            confirmLabel: d.validation_state ? "Transformer" : "Valider le document",
          });
          if (!ok) return;
          const payload = await api(`./api/documents/${encodeURIComponent(d.id)}/transform`, { method: "POST", body: { target_type: target } });
          toast(payload.message || "Pièce transformée.");
          closeModal();
          await loadBootstrap();
          await openDocument(payload.detail.document.id);
          renderCurrent();
          return;
        } else if (act === "deliver") {
          if (!d.validation_state) {
            const ok = await confirmAction({
              title: "Générer le bon de livraison",
              subtitle: `${d.type_label} · ${d.number}`,
              message: `Générer le bon de livraison va d'abord valider et sceller ${d.type_label} ${d.number}.\n\nLe bon restera un brouillon à vérifier et à valider vous-même.`,
              confirmLabel: "Valider le document",
            });
            if (!ok) return;
          }
          const payload = await api(`./api/documents/${encodeURIComponent(d.id)}/deliver`, { method: "POST", body: {} });
          toast(payload.message || "Bon créé.");
          closeModal();
          await loadBootstrap();
          await openDocument(payload.detail.document.id);
          renderCurrent();
          return;
        } else if (act === "credit") {
          const payload = await api(`./api/documents/${encodeURIComponent(d.id)}/transform`, { method: "POST", body: { target_type: 9 } });
          toast(payload.message || "Avoir créé.");
          closeModal();
          await loadBootstrap();
          await openDocument(payload.detail.document.id);
          renderCurrent();
          return;
        } else if (act === "refresh") {
          const payload = await api(`./api/documents/${encodeURIComponent(d.id)}/refresh`, { method: "POST", body: {} });
          toast(payload.message || "Pièce mise à jour depuis les fiches.");
          closeModal();
          await loadBootstrap();
          await openDocument(d.id);
          renderCurrent();
          return;
        }
        await reload();
      } catch (error) {
        toast(error.message, "error");
      } finally {
        btn.disabled = false;
      }
    }));

    if ($("#add-detail-line")) {
      const itemSelect = $("#detail-item");
      itemSelect.addEventListener("change", () => {
        const item = (state.boot?.lookups?.items || []).find(i => i.value === itemSelect.value);
        if (item) {
          const unitPrice = detail.document.flow === "purchase" ? item.purchase_price : item.price;
          $("#detail-pu").value = num(unitPrice);
          $("#detail-vat").value = String(item.vat_rate);
        }
      });
      $("#add-detail-line").addEventListener("click", (event) => withForm(event.currentTarget, async () => {
        const line = {
          item_id: itemSelect.value,
          qty: Number($("#detail-qty").value.replace(",", ".")) || 0,
          pu_ht: Number($("#detail-pu").value.replace(",", ".")) || 0,
          discount: Number($("#detail-disc").value.replace(",", ".")) || 0,
          vat_rate: Number($("#detail-vat").value.replace(",", ".")) || 0,
          purchase_nature: $("#detail-nature") ? $("#detail-nature").value : "",
        };
        if (!line.item_id) throw new Error("Choisissez un article.");
        await api(`./api/documents/${encodeURIComponent(d.id)}/lines`, { method: "POST", body: line });
        toast("Ligne ajoutée.");
        await reload();
      }));
    }
  }

  /* ------------------------------------------------------------------ */
  /* échéancier / règlements                                             */
  /* ------------------------------------------------------------------ */
  async function renderCommitments(kind, status) {
    setLoading(true);
    try {
      setCrumbs(`<span class="muted">${kind === "customer" ? "Clients | Ventes" : "Fournisseurs | Achats"}</span> <span class="muted">/</span> <strong>Échéancier ${kind === "customer" ? "clients" : "fournisseurs"}</strong>`);
      $("#view").innerHTML = `
        <div class="page-head">
          <div class="page-title"><h1>Échéancier ${kind === "customer" ? "clients" : "fournisseurs"}</h1>
            <p>Suivi des échéances, retards et règlements</p></div>
          <div class="page-actions">
            <button class="primary-button" id="pay-selected">Saisir un règlement</button>
          </div>
        </div>
        <div class="card">
          <div class="table-toolbar">
            <div class="segmented">
              <button data-status="open" class="${status === "open" ? "active" : ""}">Non réglées</button>
              <button data-status="late" class="${status === "late" ? "active" : ""}">Impayés</button>
              <button data-status="all" class="${status === "all" ? "active" : ""}">Toutes</button>
            </div>
            <span class="small muted" id="commit-count"></span>
            <div class="grow"></div>
            <span class="small muted">Total sélectionné</span>
            <strong id="commit-total">0,00 €</strong>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th style="width:30px"><input type="checkbox" id="commit-all"></th>
                <th>Échéance</th><th>Document</th><th>Tiers</th><th>Mode</th>
                <th class="right">Montant</th><th class="right">Réglé</th><th class="right">Restant</th><th>Retard</th><th></th></tr></thead>
              <tbody id="commit-rows"><tr><td colspan="10" class="empty"><span class="spinner"></span></td></tr></tbody>
            </table>
          </div>
        </div>`;
      const load = async () => {
        const payload = await api(`./api/commitments?kind=${kind}&status=${status}`);
        state.commitments = payload.data.commitments;
        $("#commit-count").textContent = `${state.commitments.length} échéance(s)`;
        $("#commit-rows").innerHTML = state.commitments.map(c => `
          <tr data-commit="${esc(c.id)}">
            <td><input type="checkbox" class="commit-check" value="${esc(c.id)}" data-remaining="${c.remaining}"></td>
            <td class="${c.is_late ? "movement-out" : ""}">${dateFr(c.due_date)}</td>
            <td class="code">${esc(c.doc_number || "—")}</td>
            <td><span class="name">${esc(c.partner_name)}</span><span class="sub">${esc(c.partner_id)}</span></td>
            <td>${esc(c.mode || "—")}</td>
            <td class="num">${money(c.amount)}</td>
            <td class="num">${money(c.paid)}</td>
            <td class="num"><b>${money(c.remaining)}</b></td>
            <td>${c.days_late > 0 ? `<span class="badge red">${c.days_late} j</span>` : `<span class="badge green">À jour</span>`}</td>
            <td class="actions"><button class="row-menu" data-open-doc="${esc(c.doc_id)}" title="Ouvrir la pièce">›</button></td>
          </tr>`).join("") || `<tr><td colspan="10" class="empty"><strong>Aucune échéance</strong>Les factures validées alimentent cet échéancier.</td></tr>`;
        $$("#commit-rows .commit-check").forEach(cb => cb.addEventListener("change", updateCommitTotal));
        $$("#commit-rows [data-open-doc]").forEach(btn => btn.addEventListener("click", (event) => {
          event.stopPropagation();
          openDocument(btn.dataset.openDoc);
        }));
        updateCommitTotal();
      };
      const updateCommitTotal = () => {
        const checked = $$(".commit-check:checked");
        const total = checked.reduce((sum, cb) => sum + Number(cb.dataset.remaining || 0), 0);
        $("#commit-total").textContent = money(total);
        return { ids: checked.map(cb => cb.value), total };
      };
      $("#commit-all").addEventListener("change", (event) => {
        $$(".commit-check").forEach(cb => { cb.checked = event.target.checked; });
        updateCommitTotal();
      });
      $("#pay-selected").addEventListener("click", () => {
        const checked = $$(".commit-check:checked");
        if (!checked.length) { toast("Sélectionnez au moins une échéance.", "error"); return; }
        openPaymentForm(checked.map(cb => cb.value));
      });
      $$("#view [data-status]").forEach(btn => btn.addEventListener("click", () => {
        navigate(kind === "customer" ? "commitments" : "commitments-supplier", { status: btn.dataset.status });
      }));
      await load();
    } catch (error) {
      $("#view").innerHTML = `<div class="empty"><strong>Erreur</strong>${esc(error.message)}</div>`;
    }
  }

  async function openPaymentForm(commitmentIds) {
    let selected = state.commitments.filter(c => commitmentIds.includes(c.id));
    if (!selected.length) {
      const payload = await api("./api/commitments?kind=customer&status=open");
      selected = payload.data.commitments.filter(c => commitmentIds.includes(c.id));
    }
    if (!selected.length) { toast("Échéance introuvable.", "error"); return; }
    const total = selected.reduce((sum, c) => sum + Number(c.remaining || 0), 0);
    const body = `
      <form id="payment-form">
        <div class="status-banner info"><span class="banner-icon">i</span><div>
          ${selected.length} échéance(s) · restant dû <b>${money(total)}</b><br>
          ${selected.map(c => `${esc(c.doc_number)} — ${esc(c.partner_name)} — ${money(c.remaining)}`).join("<br>")}
        </div></div>
        <div class="form-grid two">
          <div class="field"><label>Montant encaissé / décaissé</label>
            <input name="amount" type="number" step="0.01" min="0.01" value="${numInput(total)}" required></div>
          <div class="field"><label>Mode de règlement</label>
            <select name="mode">${options(state.boot?.lookups?.payment_modes || ["Virement"], "Virement")}</select></div>
          <div class="field"><label>Date</label><input name="date" type="date" value="${today()}"></div>
          <div class="field"><label>Référence</label><input name="reference" placeholder="N° chèque, virement…"></div>
        </div>
      </form>`;
    const footer = `<button class="secondary-button" data-cancel>Annuler</button>
      <button class="primary-button" id="save-payment">Enregistrer le règlement</button>`;
    modal({ title: "Saisir un règlement", subtitle: "Le montant est réparti sur les échéances les plus anciennes",
            body, footer });
    $("[data-cancel]").addEventListener("click", closeModal);
    $("#save-payment").addEventListener("click", (event) => withForm(event.currentTarget, async () => {
      const data = Object.fromEntries(new FormData($("#payment-form")).entries());
      data.amount = Number(String(data.amount).replace(",", "."));
      data.commitment_ids = selected.map(c => c.id);
      const payload = await api("./api/payments", { method: "POST", body: data });
      closeModal();
      toast(payload.message || "Règlement enregistré.");
      await loadBootstrap();
      renderCurrent();
    }));
  }

  /* ------------------------------------------------------------------ */
  /* stock                                                               */
  /* ------------------------------------------------------------------ */
  async function renderStock() {
    setLoading(true);
    try {
      const payload = await api("./api/stock");
      state.stock = payload.data;
      const items = state.stock.items || [];
      const movements = state.stock.movements || [];
      const total = items.reduce((sum, it) => sum + Number(it.stock_value || 0), 0);
      const low = items.filter(it => it.low_stock && it.manage_stock);
      setCrumbs(`<span class="muted">Produits | Stocks</span> <span class="muted">/</span> <strong>Stocks & mouvements</strong>`);
      $("#view").innerHTML = `
        <div class="page-head">
          <div class="page-title"><h1>Stocks & mouvements</h1><p>Stock réel, PUMP, seuils et journal des mouvements</p></div>
          <div class="page-actions">
            <button class="secondary-button" id="export-stock">Exporter les articles</button>
            <button class="primary-button" id="new-inventory">+ Inventaire</button>
          </div>
        </div>
        <div class="kpi-grid">
          ${kpiCard("Valeur du stock", money(total), `${items.length} article(s) suivis`, "margin")}
          ${kpiCard("Articles sous le seuil", String(low.length), low.slice(0, 3).map(x => esc(x.caption)).join(" · ") || "Aucune alerte", "chart")}
          ${kpiCard("Mouvements récents", String(movements.length), "Bons de livraison, retours et réceptions", "quote")}
          ${kpiCard("Dernier inventaire", state.stock.inventories?.[0]?.number || "—", state.stock.inventories?.[0] ? `${dateFr(state.stock.inventories[0].date)} · ${state.stock.inventories[0].changed} écart(s)` : "Aucun inventaire", "wallet")}
        </div>
        <div class="stock-split">
          <section class="card">
            <div class="card-head"><div><h2>Articles en stock</h2><p>Stock réel et valeur au PUMP</p></div></div>
            <div class="table-wrap">
              <table class="data-table">
                <thead><tr><th>Article</th><th>Type</th><th class="right">Stock réel</th><th class="right">Réservé</th><th class="right">Stock virtuel</th><th class="right">Seuil</th><th class="right">PUMP</th><th class="right">Valeur</th></tr></thead>
                <tbody>${items.map(it => `<tr data-item="${esc(it.id)}">
                  <td><span class="name">${esc(it.caption)}</span><span class="sub">${esc(it.id)} · ${esc(it.location || "")}</span></td>
                  <td><span class="badge ${it.low_stock ? "red" : "grey"}">${it.manage_stock ? (it.low_stock ? "Sous seuil" : "En stock") : "Service"}</span></td>
                  <td class="num">${it.manage_stock ? num(it.real_stock) : "—"}</td>
                  <td class="num">${it.manage_stock ? num(it.reserved_stock || 0) : "—"}</td>
                  <td class="num">${it.manage_stock ? num(it.virtual_stock) : "—"}</td>
                  <td class="num">${it.manage_stock ? num(it.reorder_level) : "—"}</td>
                  <td class="num">${money(it.pump)}</td>
                  <td class="num">${money(it.stock_value)}</td>
                </tr>`).join("") || `<tr><td colspan="8" class="empty">Aucun article.</td></tr>`}</tbody>
              </table>
            </div>
          </section>
          <section class="card">
            <div class="card-head"><div><h2>Mouvements</h2><p>Journal du stock · 120 derniers</p></div></div>
            <div class="table-wrap">
              <table class="data-table" style="min-width:0">
                <thead><tr><th>Date</th><th>Article</th><th class="right">Qté</th><th>Source</th></tr></thead>
                <tbody>${movements.map(m => `<tr>
                  <td class="nowrap">${dateFr(m.date)}</td>
                  <td><span class="name">${esc(m.caption || m.item_id)}</span><span class="sub">${esc(m.document || "")}</span></td>
                  <td class="num ${m.qty >= 0 ? "movement-in" : "movement-out"}">${m.qty >= 0 ? "+" : ""}${num(m.qty)}</td>
                  <td><span class="small">${esc(m.source || m.type || "")}</span></td>
                </tr>`).join("") || `<tr><td colspan="4" class="empty">Aucun mouvement.</td></tr>`}</tbody>
              </table>
            </div>
          </section>
        </div>
        <div class="card" style="margin-top:14px">
          <div class="card-head"><div><h2>Derniers inventaires</h2><p>Inventaires initiaux et périodiques validés</p></div></div>
          <div class="table-wrap"><table class="data-table" style="min-width:0">
            <thead><tr><th>Numéro</th><th>Date</th><th>Type</th><th class="right">Écarts</th><th class="right">Valeur</th></tr></thead>
            <tbody>${(state.stock.inventories || []).map(inv => `<tr><td class="code">${esc(inv.number)}</td><td>${dateFr(inv.date)}</td><td>${esc(inv.kind)}</td><td class="num">${inv.changed}</td><td class="num">${money(inv.value)}</td></tr>`).join("") || `<tr><td colspan="5" class="empty">Aucun inventaire validé.</td></tr>`}</tbody>
          </table></div>
        </div>`;
      $$("#view [data-item]").forEach(row => row.addEventListener("click", () => openItemForm(row.dataset.item)));
      $("#new-inventory").addEventListener("click", () => openInventoryForm());
      $("#export-stock").addEventListener("click", () => { window.location.href = "./api/export/xlsx?table=items"; });
    } catch (error) {
      $("#view").innerHTML = `<div class="empty"><strong>Erreur</strong>${esc(error.message)}</div>`;
    }
  }

  async function openInventoryForm() {
    if (!state.stock) {
      try { state.stock = (await api("./api/stock")).data; } catch (error) { toast(error.message, "error"); return; }
    }
    const items = state.stock.items || [];
    const body = `
      <form id="inventory-form">
        <div class="form-grid three">
          <div class="field"><label>Date d'inventaire</label><input name="date" type="date" value="${today()}"></div>
          <div class="field"><label>Type</label><select name="kind"><option>Périodique</option><option>Initial</option></select></div>
          <div class="field"><label>Dépôt</label><input name="storehouse" value="Dépôt principal"></div>
        </div>
        <div class="form-grid two" style="margin-top:8px">
          <label class="checkline"><input type="checkbox" name="transfer"> Transférer les variations en comptabilité</label>
          <div class="small muted">Un inventaire non validé ne modifie jamais le stock. La validation écrit les écarts.</div>
        </div>
        <div class="form-section">
          <h3>Feuille de comptage</h3>
          <div class="table-wrap" style="max-height:360px;overflow:auto">
            <table class="line-editor">
              <thead><tr><th>Article</th><th class="right">Stock actuel</th><th>Nouveau stock</th><th class="right">Écart</th></tr></thead>
              <tbody>${items.map(it => `<tr class="inventory-line" data-item="${esc(it.id)}" data-old="${it.real_stock}">
                <td><b>${esc(it.caption)}</b><span class="sub">${esc(it.id)}</span></td>
                <td class="right">${num(it.real_stock)}</td>
                <td><input class="inv-new" type="number" step="0.001" value="${numInput(it.real_stock)}"></td>
                <td class="right inv-delta">0</td>
              </tr>`).join("") || `<tr><td colspan="4" class="empty">Aucun article.</td></tr>`}</tbody>
            </table>
          </div>
        </div>
      </form>`;
    const footer = `<button class="secondary-button" data-cancel>Annuler</button>
      <button class="primary-button" id="save-inventory">Valider l'inventaire</button>`;
    modal({ title: "Nouvel inventaire", subtitle: "Les écarts sont appliqués au stock réel et tracés au journal",
            body, footer, wide: true });
    $("[data-cancel]").addEventListener("click", closeModal);
    const refreshDelta = () => {
      $$(".inventory-line").forEach(row => {
        const oldQty = Number(row.dataset.old || 0);
        const newQty = Number(row.querySelector(".inv-new").value.replace(",", ".")) || 0;
        row.querySelector(".inv-delta").textContent = num(newQty - oldQty);
      });
    };
    $$(".inventory-line .inv-new").forEach(input => input.addEventListener("input", refreshDelta));
    $("#save-inventory").addEventListener("click", (event) => withForm(event.currentTarget, async () => {
      const form = $("#inventory-form");
      const data = Object.fromEntries(new FormData(form).entries());
      data.transfer = form.querySelector('[name="transfer"]').checked;
      data.lines = $$(".inventory-line").map(row => ({
        item_id: row.dataset.item,
        new_qty: Number(row.querySelector(".inv-new").value.replace(",", ".")) || 0,
      }));
      const payload = await api("./api/inventory", { method: "POST", body: data });
      closeModal();
      toast(`Inventaire ${payload.record.number} validé · ${payload.changed} écart(s).`);
      state.stock = null;
      await loadBootstrap();
      renderCurrent();
    }));
  }

  /* ------------------------------------------------------------------ */
  /* paramètres                                                          */
  /* ------------------------------------------------------------------ */
  async function renderSettings(tab) {
    setLoading(true);
    try {
      if (!state.boot) await loadBootstrap();
      const b = state.boot;
      const c = b.company;
      const display = b.settings?.display || { amount_decimals: 3, price_decimals: 5, quantity_decimals: 5 };
      setCrumbs(`<span class="muted">Configuration</span> <span class="muted">/</span> <strong>Paramètres</strong>`);
      const tabs = [
        ["company", "Société"], ["display", "Format des nombres"],
        ["options", "Options & listes"], ["data", "Données & exports"],
      ];
      const pageTitle = tab === "options" ? "Options &amp; listes" : "Paramètres";
      const pageSubtitle = tab === "options"
        ? "Toutes les valeurs proposées dans les fiches, modifiables ici"
        : "Société, mentions légales et données du dossier";
      $("#view").innerHTML = `
        <div class="page-head"><div class="page-title"><h1>${pageTitle}</h1>
          <p>${pageSubtitle}</p></div>
          <div class="page-actions"><span class="badge green">Base portable</span></div>
        </div>
        <div class="settings-tabs">${tabs.map(([key, label]) => `<button data-tab="${key}" class="${tab === key ? "active" : ""}">${label}</button>`).join("")}</div>
        <div id="settings-content"></div>`;
      $$("#view [data-tab]").forEach(btn => btn.addEventListener("click", () => {
        navigate("settings", { tab: btn.dataset.tab });
      }));
      if (tab === "company") {
        $("#settings-content").innerHTML = `
          <div class="settings-grid">
            <div class="card"><div class="card-head"><div><h2>Identification de la société</h2><p>Ces informations figurent sur toutes les pièces</p></div></div>
              <div class="card-body">
                <form id="company-form">
                  <div class="form-grid three">
                    <div class="field span2"><label>Raison sociale <span class="req">*</span></label><input name="name" value="${esc(c.name || "")}" required></div>
                    <div class="field"><label>Forme juridique</label>
                      <input name="legal_form" value="${esc(c.legal_form || "SARL")}" list="company-legal-form-list" maxlength="60" placeholder="Ex. SCOP, SCIC, forme libre…">
                      <datalist id="company-legal-form-list">${(state.boot?.lookups?.legal_forms || ["SARL", "SAS", "Autre"]).map(v => `<option value="${esc(v)}">`).join("")}</datalist>
                      <span class="small muted">Choisissez dans la liste ou saisissez une forme non pré-enregistrée.</span></div>
                    <div class="field"><label>SIRET</label><input name="siret" value="${esc(c.siret || "")}" maxlength="14"></div>
                    <div class="field"><label>N° TVA intracommunautaire</label><input name="vat_number" value="${esc(c.vat_number || "")}"></div>
                    <div class="field"><label>Code NAF / APE</label><input name="naf" value="${esc(c.naf || "")}"></div>
                    <div class="field"><label>N° NDA (déclaration d'activité)</label><input name="nda" value="${esc(c.nda || "")}"></div>
                    <div class="field"><label>N° NOVA (services à la personne)</label><input name="nova" value="${esc(c.nova || "")}"></div>
                    <div class="field"><label>RCS / ville d'immatriculation</label><input name="rcs" value="${esc(c.rcs || "")}" placeholder="Vide pour une micro-entreprise, une EI ou une BNC"></div>
                    <div class="field"><label>Capital social</label><input name="capital" value="${esc(c.capital || "")}"></div>
                    <div class="field span2"><label>Adresse</label><input name="address1" value="${esc(c.address1 || "")}"></div>
                    <div class="field"><label>Complément</label><input name="address2" value="${esc(c.address2 || "")}"></div>
                    <div class="field"><label>Code postal</label><input name="zip" value="${esc(c.zip || "")}"></div>
                    <div class="field"><label>Ville</label><input name="city" value="${esc(c.city || "")}"></div>
                    <div class="field"><label>Pays (ISO)</label><input name="country" maxlength="3" value="${esc(c.country || "FR")}"></div>
                    <div class="field"><label>Téléphone</label><input name="phone" value="${esc(c.phone || "")}"></div>
                    <div class="field"><label>E-mail</label><input name="email" value="${esc(c.email || "")}"></div>
                    <div class="field"><label>Site web</label><input name="website" value="${esc(c.website || "")}"></div>
                    <div class="field"><label>IBAN</label><input name="iban" value="${esc(c.iban || "")}"></div>
                    <div class="field"><label>BIC</label><input name="bic" value="${esc(c.bic || "")}"></div>
                  </div>
                  <div class="form-grid" style="margin-top:10px">
                    <div class="field span2"><label>En-tête libre des documents</label>
                      <textarea name="doc_header_text" rows="3" placeholder="Assurance décennale, NDA, mention particulière…">${esc(c.doc_header_text || "")}</textarea>
                      <span class="small muted">Imprimé sous l'identité de l'entreprise.</span></div>
                    <div class="field span2"><label>Pied de page libre des documents</label>
                      <textarea name="doc_footer_text" rows="3" placeholder="Mention de pied de page, coordonnées de l'assureur…">${esc(c.doc_footer_text || "")}</textarea>
                      <span class="small muted">Imprimé avec les mentions, au-dessus du pied fixe.</span></div>
                  </div>
                  <div style="margin-top:14px;display:flex;justify-content:flex-end"><button class="primary-button" id="save-company" type="button">Enregistrer les paramètres</button></div>
                </form>
              </div>
            </div>
            <aside class="settings-side">
              <div class="card"><div class="card-head"><div><h2>Exercice</h2></div></div><div class="card-body">
                <table class="totals">
                  <tr><td>Début</td><td>${dateFr(b.exercise?.start)}</td></tr>
                  <tr><td>Fin</td><td>${dateFr(b.exercise?.end)}</td></tr>
                  <tr><td>Exercice</td><td>${b.exercise?.year || ""}</td></tr>
                </table>
              </div></div>
              <div class="card"><div class="card-head"><div><h2>Dossier</h2></div></div><div class="card-body">
                <div class="notice">${esc(b.dossier_path || "")}</div>
                <div class="notice" style="margin-top:8px">Le même fichier est lu par l'application de bureau et par cette interface. Aucun serveur SQL n'est nécessaire.</div>
              </div></div>
            </aside>
          </div>`;
        $("#save-company").addEventListener("click", (event) => withForm(event.currentTarget, async () => {
          const data = Object.fromEntries(new FormData($("#company-form")).entries());
          const payload = await api("./api/settings/company", { method: "POST", body: data });
          toast("Paramètres société enregistrés.");
          await loadBootstrap();
          renderSettings("company");
        }));
      } else if (tab === "display") {
        $("#settings-content").innerHTML = `
          <div class="settings-grid">
            <div class="card"><div class="card-head"><div><h2>Format des nombres</h2><p>Choisissez la précision affichée dans le dossier</p></div></div>
              <div class="card-body">
                <form id="display-form">
                  <div class="form-grid three">
                    <div class="field"><label>Montants (0 à 3)</label><input name="amount_decimals" type="number" min="0" max="3" value="${display.amount_decimals}"></div>
                    <div class="field"><label>Prix unitaires (0 à 5)</label><input name="price_decimals" type="number" min="0" max="5" value="${display.price_decimals}"></div>
                    <div class="field"><label>Quantités (0 à 5)</label><input name="quantity_decimals" type="number" min="0" max="5" value="${display.quantity_decimals}"></div>
                  </div>
                  <div class="status-banner info" style="margin-top:14px"><span class="banner-icon">i</span><div>Les calculs internes gardent 8 décimales. Ces réglages ne changent que l'affichage et les exports.</div></div>
                  <div style="margin-top:12px;display:flex;justify-content:flex-end"><button class="primary-button" id="save-display" type="button">Appliquer</button></div>
                </form>
              </div>
            </div>
            <aside class="settings-side"><div class="card"><div class="card-head"><div><h2>TVA & paiement</h2></div></div><div class="card-body">
              <table class="totals"><tr><td>Paiement de la TVA</td><td>${esc(b.settings?.vat_payment_mode || "Débits")}</td></tr>
              <tr><td>Devise</td><td>EUR</td></tr><tr><td>Pays</td><td>France</td></tr></table>
              <div class="notice" style="margin-top:9px">Modifiable dans la fiche société de l'application de bureau.</div>
            </div></div></aside>
          </div>`;
        $("#save-display").addEventListener("click", (event) => withForm(event.currentTarget, async () => {
          const data = Object.fromEntries(new FormData($("#display-form")).entries());
          for (const key in data) data[key] = Number(data[key]);
          await api("./api/settings/display", { method: "POST", body: data });
          toast("Format des nombres appliqué.");
          await loadBootstrap();
          renderSettings("display");
        }));
      } else if (tab === "options") {
        renderOptionLists();
      } else {
        $("#settings-content").innerHTML = `
          <div class="settings-grid">
            <div class="card"><div class="card-head"><div><h2>Sauvegarde et exports</h2><p>Enregistrez un fichier pour rouvrir votre dossier sur cet appareil ou sur un autre</p></div></div>
              <div class="card-body">
                <div class="data-actions">
                  <button class="secondary-button" id="settings-backup">Enregistrer une copie</button>
                  <button class="secondary-button" id="csv-all">Exporter toutes les bases (Excel)</button>
                  <button class="secondary-button" id="csv-partners">Exporter les tiers (Excel)</button>
                  <button class="secondary-button" id="csv-items">Exporter les articles (Excel)</button>
                  <button class="secondary-button" id="csv-docs">Exporter les pièces (Excel)</button>
                  <button class="secondary-button" id="csv-commitments">Exporter l'échéancier (Excel)</button>
                </div>
                <div class="form-section"><h3>Export FEC</h3>
                  <div class="form-grid two">
                    <div class="field"><label>Du</label><input id="fec-start" type="date" value="${esc(b.exercise?.start || "")}"></div>
                    <div class="field"><label>Au</label><input id="fec-end" type="date" value="${esc(b.exercise?.end || "")}"></div>
                  </div>
                  <div style="margin-top:9px"><button class="primary-button" id="fec-export">Télécharger le FEC</button></div>
                  <div class="notice" style="margin-top:8px">Format DGFiP : 18 colonnes séparées par une barre verticale, dates aaaaMMjj.</div>
                </div>
              </div>
            </div>
            <aside class="settings-side">
              <div class="card"><div class="card-head"><div><h2>État du dossier</h2></div></div><div class="card-body">
                <table class="totals">
                  <tr><td>Clients</td><td>${b.counts?.clients || 0}</td></tr>
                  <tr><td>Fournisseurs</td><td>${b.counts?.suppliers || 0}</td></tr>
                  <tr><td>Articles</td><td>${b.counts?.items || 0}</td></tr>
                  <tr><td>Pièces</td><td>${b.counts?.documents || 0}</td></tr>
                  <tr><td>Échéances ouvertes</td><td>${b.counts?.open_commitments || 0}</td></tr>
                </table>
                <div class="notice" style="margin-top:9px">Sauvegarde locale : un fichier JSON et les pièces jointes du dossier.</div>
              </div></div>
              <div class="card"><div class="card-head"><div><h2>Application de bureau</h2></div></div><div class="card-body">
                <div class="notice">Cette interface web est un accès au même dossier. Pour les fonctions avancées (planification, Document, Tableur, modèles d'impression), utilisez l'application de bureau.</div>
              </div></div>
            </aside>
          </div>`;
        $("#settings-backup").addEventListener("click", () => window.gestionPlusFiles.saveCopy());
        $("#csv-partners").addEventListener("click", () => { window.location.href = "./api/export/xlsx?table=partners"; });
        $("#csv-items").addEventListener("click", () => { window.location.href = "./api/export/xlsx?table=items"; });
        $("#csv-docs").addEventListener("click", () => { window.location.href = "./api/export/xlsx?table=documents"; });
        $("#csv-commitments").addEventListener("click", () => { window.location.href = "./api/export/xlsx?table=commitments"; });
        $("#csv-all").addEventListener("click", () => { window.location.href = "./api/export/xlsx?table=all"; });
        $("#fec-export").addEventListener("click", () => {
          const start = $("#fec-start").value;
          const end = $("#fec-end").value;
          window.location.href = `./api/export/fec?start=${encodeURIComponent(start)}&end=${encodeURIComponent(end)}`;
        });
      }
    } catch (error) {
      $("#view").innerHTML = `<div class="empty"><strong>Erreur</strong>${esc(error.message)}</div>`;
    }
  }

  function optionCard(list) {
    const values = (list.values || []).map((value, index) => `
      <div class="option-value">
        <span class="option-index">${index + 1}</span>
        <span class="option-label"><strong>${esc(value.label)}</strong>${list.units ? ` <span class="muted">(${esc(value.value)})</span>` : ""}</span>
        <span class="option-used muted">${value.used ? `${value.used} fiche(s)` : ""}</span>
        <span class="option-actions">
          <button type="button" title="Monter" data-opt-action="up" data-list="${esc(list.name)}" data-value="${esc(value.value)}">↑</button>
          <button type="button" title="Descendre" data-opt-action="down" data-list="${esc(list.name)}" data-value="${esc(value.value)}">↓</button>
          <button type="button" title="Renommer" data-opt-action="rename" data-list="${esc(list.name)}" data-value="${esc(value.value)}" data-label="${esc(value.label)}">Renommer</button>
          <button type="button" class="danger-link" title="Supprimer" data-opt-action="delete" data-list="${esc(list.name)}" data-value="${esc(value.value)}">Supprimer</button>
        </span>
      </div>`).join("");
    return `
      <div class="card option-card" data-option-card="${esc(list.name)}">
        <div class="card-head">
          <div><h2>${esc(list.label)}</h2><p>${esc(list.description)}</p></div>
          <span class="badge ${list.modified ? "orange" : "green"}">${list.modified ? "Personnalisée" : "Par défaut"}</span>
        </div>
        <div class="card-body">
          <div class="option-usage">Proposée dans : <strong>${esc(list.usage || "—")}</strong></div>
          <div class="option-values">${values || '<div class="muted">Aucune valeur.</div>'}</div>
          <div class="option-add">
            ${list.units ? `<input data-opt-input="code" placeholder="Code (1 à 3 car.)" maxlength="3" style="width:110px">` : ""}
            <input data-opt-input="label" placeholder="${list.units ? "Libellé de l'unité" : "Nouvelle option"}" style="flex:1;min-width:180px">
            <button type="button" class="primary-button" data-opt-action="add" data-list="${esc(list.name)}">Ajouter</button>
            <button type="button" class="secondary-button" data-opt-action="reset" data-list="${esc(list.name)}">Réinitialiser</button>
          </div>
        </div>
      </div>`;
  }

  function renderOptionLists() {
    const lists = state.boot?.lookups?.option_lists || [];
    setCrumbs(`<span class="muted">Configuration</span> <span class="muted">/</span> <strong>Options & listes</strong>`);
    $("#settings-content").innerHTML = `
      <div class="option-intro">
        <div>
          <h2>Toutes les valeurs proposées dans les fiches</h2>
          <p>Ajoutez, renommez, réordonnez ou retirez une option. Un renommage met à jour les fiches déjà saisies ; une option utilisée ne peut pas être supprimée.</p>
        </div>
        <span class="badge orange">${lists.reduce((total, list) => total + list.values.length, 0)} options</span>
      </div>
      <div id="option-lists-root" class="option-grid">${lists.map(optionCard).join("")}</div>`;
    $("#option-lists-root").addEventListener("click", handleOptionAction);
  }

  async function handleOptionAction(event) {
    const button = event.target.closest("[data-opt-action]");
    if (!button) return;
    const listName = button.dataset.list;
    const card = button.closest("[data-option-card]");
    const action = button.dataset.optAction;
    const list = (state.boot?.lookups?.option_lists || []).find(item => item.name === listName);
    if (!list) return;
    let payload = { action };
    if (action === "add") {
      const labelInput = card.querySelector('[data-opt-input="label"]');
      const codeInput = card.querySelector('[data-opt-input="code"]');
      if (list.units) {
        payload.code = (codeInput?.value || "").trim().toUpperCase();
        payload.label = (labelInput?.value || "").trim();
        if (!payload.code || !payload.label) { toast("Renseignez le code et le libellé.", "error"); return; }
      } else {
        payload.value = (labelInput?.value || "").trim();
        if (!payload.value) { toast("Saisissez une valeur.", "error"); return; }
      }
    } else if (action === "rename") {
      const oldLabel = button.dataset.label || button.dataset.value;
      if (list.units) {
        payload.value = button.dataset.value;
        payload.code = (prompt("Code d'unité (1 à 3 caractères)", button.dataset.value) || "").trim().toUpperCase();
        if (!payload.code) return;
        payload.label = (prompt("Libellé de l'unité", oldLabel) || "").trim();
        if (!payload.label) return;
      } else {
        payload.value = button.dataset.value;
        payload.new = (prompt("Nouveau libellé", oldLabel) || "").trim();
        if (!payload.new || payload.new === payload.value) return;
      }
    } else if (action === "delete") {
      if (!confirm(`Retirer « ${button.dataset.value} » de cette liste ?`)) return;
      payload.value = button.dataset.value;
    } else if (action === "up" || action === "down") {
      payload.value = button.dataset.value;
      payload.direction = action === "up" ? -1 : 1;
    } else if (action === "reset") {
      if (!confirm("Rétablir les valeurs d'origine ? Les options encore utilisées seront conservées.")) return;
    }
    button.disabled = true;
    try {
      const result = await api(`./api/options/${encodeURIComponent(listName)}`, {
        method: "POST", body: payload,
      });
      toast(result.message || "Option enregistrée.");
      await loadBootstrap();
      renderOptionLists();
    } catch (error) {
      toast(error.message, "error");
      button.disabled = false;
    }
  }

  async function makeBackup() {
    try {
      const payload = await api("./api/backup", { method: "POST", body: {} });
      toast(`Sauvegarde créée : ${payload.path}`);
    } catch (error) {
      toast(error.message, "error");
    }
  }

  /* ------------------------------------------------------------------ */
  /* recherche                                                           */
  /* ------------------------------------------------------------------ */
  async function openSearch(q) {
    try {
      const payload = await api(`./api/search?q=${encodeURIComponent(q)}`);
      const data = payload.data;
      const body = `
        <div class="form-section" style="margin-top:0;padding-top:0">
          <h3>Tiers · ${data.partners.length}</h3>
          <div class="rank-list">${data.partners.map(p => `<div class="rank-row clickable" data-search-partner="${esc(p.id)}" style="cursor:pointer">
            <div class="rank-top"><span><b>${esc(p.name)}</b> · ${esc(p.id)}</span><span>${p.kind === "customer" ? "Client" : "Fournisseur"}</span></div>
            <div class="small muted">${esc(p.city || "")} ${esc(p.email || "")}</div>
          </div>`).join("") || `<div class="empty">Aucun tiers.</div>`}</div>
        </div>
        <div class="form-section"><h3>Articles · ${data.items.length}</h3>
          <div class="rank-list">${data.items.map(it => `<div class="rank-row clickable" data-search-item="${esc(it.id)}" style="cursor:pointer">
            <div class="rank-top"><span><b>${esc(it.caption)}</b> · ${esc(it.id)}</span><span>${money(it.sale_price_ht)}</span></div>
            <div class="small muted">${esc(it.type_label)} · stock ${num(it.real_stock)}</div>
          </div>`).join("") || `<div class="empty">Aucun article.</div>`}</div>
        </div>
        <div class="form-section"><h3>Pièces · ${data.documents.length}</h3>
          <div class="rank-list">${data.documents.map(d => `<div class="rank-row clickable" data-search-doc="${esc(d.id)}" style="cursor:pointer">
            <div class="rank-top"><span><b>${esc(d.number)}</b> · ${esc(d.type_label)}</span><span>${money(d.total_ttc)}</span></div>
            <div class="small muted">${esc(d.partner_name)} · ${dateFr(d.date)}</div>
          </div>`).join("") || `<div class="empty">Aucune pièce.</div>`}</div>
        </div>`;
      modal({ title: `Recherche « ${q} »`, subtitle: "Résultats dans le dossier", body,
              footer: `<button class="secondary-button" data-cancel>Fermer</button>` });
      $("[data-cancel]").addEventListener("click", closeModal);
      $$("#modal-root [data-search-partner]").forEach(el => el.addEventListener("click", () => {
        closeModal();
        openPartnerForm(el.dataset.searchPartner, "customer");
      }));
      $$("#modal-root [data-search-item]").forEach(el => el.addEventListener("click", () => {
        closeModal();
        openItemForm(el.dataset.searchItem);
      }));
      $$("#modal-root [data-search-doc]").forEach(el => el.addEventListener("click", () => {
        closeModal();
        openDocument(el.dataset.searchDoc);
      }));
    } catch (error) {
      toast(error.message, "error");
    }
  }

  /* ------------------------------------------------------------------ */
  /* démarrage                                                           */
  /* ------------------------------------------------------------------ */
  async function boot() {
    initNav();
    try {
      await loadBootstrap();
      $("#boot").classList.add("hidden");
      $("#app").classList.remove("hidden");
      navigate("dashboard");
    } catch (error) {
      $("#boot").innerHTML = `<div class="boot-mark">GP</div><div><strong>Gestion Plus</strong><span>${esc(error.message)}</span></div>`;
    }
  }

  boot();
})();
