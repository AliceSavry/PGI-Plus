/* Risk Plus — presentation for the browser edition. */
(function () {
  "use strict";
  const RP = window.RP;
  const esc = (value) => String(value == null ? "" : value).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const nl2br = (value) => esc(value).replace(/\n/g, "<br>");
  const pct = RP.pct;
  const num = RP.number;

  const PATHS = {
    grid: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
    home: '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V21h14V9.5"/><path d="M9.5 21v-6h5v6"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    left: '<path d="M15 18l-6-6 6-6"/>',
    right: '<path d="M9 18l6-6-6-6"/>',
    sliders: '<path d="M4 6h7M15 6h5M4 12h3M11 12h9M4 18h9M17 18h3"/><circle cx="13" cy="6" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="15" cy="18" r="2"/>',
    download: '<path d="M12 3v12"/><path d="m7 11 5 5 5-5"/><path d="M4 20h16"/>',
    help: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 1 1 4.2 1.8c-.9.8-1.7 1.3-1.7 2.7"/><path d="M12 17.5h.01"/>',
    user: '<circle cx="12" cy="8" r="3.5"/><path d="M4.5 21c.7-4 3.6-6 7.5-6s6.8 2 7.5 6"/>',
    users: '<circle cx="9" cy="8" r="3"/><path d="M3 20c.5-3.5 2.7-5.5 6-5.5s5.5 2 6 5.5"/><path d="M16 5.5a3 3 0 0 1 0 5.8M18 14.5c2.2.5 3.5 2.2 3.8 5"/>',
    alert: '<path d="M12 3 2.8 20h18.4L12 3Z"/><path d="M12 9v5"/><path d="M12 17.5h.01"/>',
    shield: '<path d="M12 3 4.5 6v6c0 4.5 3 7.7 7.5 9 4.5-1.3 7.5-4.5 7.5-9V6L12 3Z"/><path d="m8.5 12 2.4 2.4 4.6-4.8"/>',
    layers: '<path d="m12 3 9 5-9 5-9-5 9-5Z"/><path d="m3 12 9 5 9-5"/><path d="m3 16 9 5 9-5"/>',
    clipboard: '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4V2.8h6V4"/><path d="M8.5 9h7M8.5 13h7M8.5 17h4"/>',
    star: '<path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2-5.6-3-5.6 3 1.1-6.2L3 9.6l6.2-.9L12 3Z"/>',
    target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.2"/>',
    book: '<path d="M4 4.5A2.5 2.5 0 0 1 6.5 2H20v18H6.5A2.5 2.5 0 0 0 4 22V4.5Z"/><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/>',
    folder: '<path d="M3 6.5A2.5 2.5 0 0 1 5.5 4H10l2 2h6.5A2.5 2.5 0 0 1 21 8.5V18a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6.5Z"/>',
    file: '<path d="M6 2h8l5 5v15H6V2Z"/><path d="M14 2v6h5"/><path d="M9 13h6M9 17h6"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    check: '<path d="m4 12 5 5L20 6"/>',
    checkCircle: '<circle cx="12" cy="12" r="9"/><path d="m8 12 2.7 2.7L16.5 9"/>',
    x: '<path d="M6 6l12 12M18 6 6 18"/>',
    menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
    save: '<path d="M4 4h13l3 3v13H4V4Z"/><path d="M8 4v6h8V4M8 20v-6h8v6"/>',
    printer: '<path d="M6 9V3h12v6"/><rect x="3" y="9" width="18" height="8" rx="2"/><path d="M6 17h12v4H6z"/>',
    trash: '<path d="M4 7h16"/><path d="M9 7V4h6v3"/><path d="M6 7l1 14h10l1-14"/><path d="M10 11v6M14 11v6"/>',
    edit: '<path d="M4 20h4L20 8l-4-4L4 16v4Z"/><path d="m14 6 4 4"/>',
    refresh: '<path d="M20 11a8 8 0 0 0-14.8-3.5L3 10"/><path d="M3 5v5h5"/><path d="M4 13a8 8 0 0 0 14.8 3.5L21 14"/><path d="M21 19v-5h-5"/>',
    link: '<path d="M10 13a5 5 0 0 0 7 0l2-2a5 5 0 0 0-7-7l-1 1"/><path d="M14 11a5 5 0 0 0-7 0l-2 2a5 5 0 0 0 7 7l1-1"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6"/><path d="M12 7.5h.01"/>',
    filter: '<path d="M3 5h18l-7 8v6l-4-2v-4L3 5Z"/>',
    chart: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
    gauge: '<path d="M4 18a8 8 0 1 1 16 0"/><path d="m12 14 3-4"/><circle cx="12" cy="15" r="2"/>',
    building: '<path d="M4 21V4h10v17"/><path d="M14 9h6v12"/><path d="M7 8h3M7 12h3M7 16h3M17 13h1M17 17h1"/><path d="M2 21h20"/>',
    globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18a14 14 0 0 1 0-18Z"/>',
    lock: '<rect x="4" y="10" width="16" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/>',
    calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M8 3v4M16 3v4M3 10h18"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    flag: '<path d="M5 21V3"/><path d="M5 4h12l-2 4 2 4H5"/>',
    message: '<path d="M4 4h16v12H9l-5 4V4Z"/><path d="M8 9h8M8 12h5"/>',
    award: '<circle cx="12" cy="9" r="5"/><path d="m8.5 13-2 8 5.5-3 5.5 3-2-8"/>',
    sparkles: '<path d="m12 3 1.5 4.5L18 9l-4.5 1.5L12 15l-1.5-4.5L6 9l4.5-1.5L12 3Z"/><path d="m19 15 .8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8L19 15Z"/>',
    more: '<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>',
    paperclip: '<path d="m20 11-8.5 8.5a5 5 0 0 1-7-7L13 4a3.5 3.5 0 0 1 5 5l-8.5 8.5a2 2 0 0 1-3-3L14 7"/>',
  };
  function icon(name, size, cls) {
    const path = PATHS[name] || PATHS.info;
    return '<svg class="' + (cls || "") + '" width="' + (size || 16) + '" height="' + (size || 16) + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + path + "</svg>";
  }

  function levelBadge(level) {
    return '<span class="badge ' + (level.cls || "grey") + '">' + esc(level.label) + "</span>";
  }
  function scorePill(criticality) {
    const level = RP.riskLevel(criticality);
    return '<span class="score-pill" style="background:' + level.soft + ";color:" + level.bar + '"><b>' + (criticality == null ? "—" : criticality) + "</b><small>/25</small></span>";
  }
  function statusBadge(status) {
    const info = RP.STATUS_INFO[status] || { cls: "grey" };
    return '<span class="badge ' + info.cls + '">' + esc(status) + "</span>";
  }
  function progressBar(frac, cls) {
    const v = frac == null ? 0 : Math.max(0, Math.min(1, frac));
    return '<div class="bar ' + (cls || "") + '"><span style="width:' + Math.round(v * 100) + '%"></span></div>';
  }
  function pageHead(title, subtitle, actions) {
    return '<div class="page-head"><div><h1 class="page-title">' + esc(title) + '</h1><div class="page-sub">' + subtitle + "</div></div>" + (actions ? '<div class="page-actions">' + actions + "</div>" : "") + "</div>";
  }
  function optionList(values, current, emptyLabel) {
    let html = emptyLabel ? '<option value="">' + esc(emptyLabel) + "</option>" : "";
    values.forEach((v) => {
      const value = typeof v === "object" ? v.value : v;
      const label = typeof v === "object" ? v.label : v;
      html += '<option value="' + esc(value) + '"' + (String(value) === String(current) ? " selected" : "") + ">" + esc(label) + "</option>";
    });
    return html;
  }
  function numberSelect(min, max, current, labels) {
    let html = '<option value="">Non renseigné</option>';
    for (let n = min; n <= max; n++) {
      const label = labels && labels[n] ? n + " — " + labels[n] : String(n);
      html += '<option value="' + n + '"' + (String(current) === String(n) ? " selected" : "") + ">" + esc(label) + "</option>";
    }
    return html;
  }
  const scales = RP.DATA.scales;
  const freqLabels = {};
  scales.frequencies.rows.forEach((r) => { freqLabels[r[0]] = r[1]; });
  const gravLabels = {};
  scales.gravities.rows.forEach((r) => { gravLabels[r[0]] = r[1]; });
  const controlLabels = {};
  scales.control.rows.forEach((r) => { controlLabels[r[0]] = r[1]; });
  const impactLabels = { 0: "Aucun", 1: "Négligeable", 2: "Faible", 3: "Significative", 4: "Grave", 5: "Catastrophique" };

  /* ---------------------------------------------------------------- shell */
  function topbar(view) {
    const d = RP.dossier();
    const current = d ? d.name + " · " + (d.diagnostic_label || "Diagnostic") : "Aucun dossier";
    return '<header class="topbar">' +
      '<button class="icon-btn menu-btn" data-action="toggle-sidebar" aria-label="Ouvrir la navigation">' + icon("menu", 19) + "</button>" +
      '<div class="brand"><div class="brand-mark">R+</div><div><div class="brand-title">Risk Plus</div><div class="brand-sub">QUALITÉ &amp; RISQUES</div></div></div>' +
      '<div class="top-sep"></div>' +
      '<div class="top-nav"><button class="icon-btn" data-action="nav" data-page="dashboard" title="Tableau de bord">' + icon("grid", 17) + '</button><button class="icon-btn" data-action="nav" data-page="dossiers" title="Dossiers et entités">' + icon("folder", 17) + "</button></div>" +
      '<div class="top-dossier" title="' + esc(current) + '">' + icon("file", 15) + '<span class="td-name">' + esc(d ? d.name : "Aucun dossier") + '</span><span class="td-dot">·</span><span class="td-date">' + esc(d ? d.diagnostic_label : "") + "</span></div>" +
      '<div class="top-search"><span class="search-icon">' + icon("search", 15) + '</span><input id="global-search" type="search" autocomplete="off" placeholder="Rechercher un dossier, un risque…" value="' + esc(view.globalQuery || "") + '" data-action="global-search" aria-label="Recherche globale">' + (view.searchResults ? searchResults(view) : "") + "</div>" +
      '<div class="top-right">' +
      '<span class="save-state"><span class="save-dot"></span>Enregistré</span>' +
      '<button class="icon-btn hide-sm" data-action="export-json" title="Exporter les données">' + icon("download", 17) + "</button>" +
      '<button class="icon-btn hide-sm" data-action="nav" data-page="guide" title="Guide et échelles">' + icon("help", 17) + "</button>" +
      '<button class="icon-btn hide-sm" data-action="open-modal" data-modal="shortcuts" title="Raccourcis">' + icon("message", 17) + "</button>" +
      '<div class="avatar" title="' + esc(d ? d.owner || "Utilisateur" : "Utilisateur") + '">' + esc((d && d.owner ? d.owner : "Risk Plus").split(/\s+/).map((x) => x[0]).join("").slice(0, 2).toUpperCase()) + "</div>" +
      "</div></header>";
  }
  function tabbar(view) {
    const page = PAGES.find((p) => p.key === view.page) || PAGES[0];
    return '<div class="tabbar"><div class="tab active">' + esc(page.label) + '<button class="close" data-action="close-tab" title="Fermer l’onglet">×</button></div><button class="icon-btn" style="color:#94a3b8" data-action="nav" data-page="dossiers" title="Nouvel onglet">' + icon("plus", 15) + '</button><div class="scope">Périmètre : <b>&nbsp;' + esc(RP.scopeSummary()) + "</b></div></div>";
  }
  const PAGES = [
    { key: "dashboard", label: "Tableau de bord", section: "Navigation", icon: "grid" },
    { key: "diagnostic", label: "Diagnostic qualité", section: "Diagnostic qualité", icon: "clipboard" },
    { key: "risks", label: "Analyse des risques", section: "Diagnostic qualité", icon: "alert" },
    { key: "priority", label: "Risques prioritaires", section: "Diagnostic qualité", icon: "star" },
    { key: "matrix", label: "Matrice de criticité", section: "Diagnostic qualité", icon: "grid" },
    { key: "actions", label: "Plan d’actions", section: "Diagnostic qualité", icon: "layers" },
    { key: "duerp", label: "DUERP", section: "Santé & sécurité", icon: "shield" },
    { key: "objectives", label: "Objectifs SMART", section: "Pilotage", icon: "target" },
    { key: "bilan", label: "Mon bilan", section: "Pilotage", icon: "chart" },
    { key: "guide", label: "Guide & échelles", section: "Références", icon: "book" },
    { key: "dossiers", label: "Dossiers & entités", section: "Gestion", icon: "folder" },
  ];
  function sidebar(view) {
    const m = RP.metrics(RP.dossier()); const du = RP.duerpStats(RP.dossier()); const obj = RP.objectivesStats(RP.dossier());
    const counts = {
      diagnostic: m.evaluated + "/" + m.planned,
      risks: String(RP.ds().risks.length),
      priority: String(m.priority.length),
      matrix: "",
      actions: String(m.actionsProposed),
      duerp: String(du.risks),
      objectives: String(obj.count),
      dossiers: String(RP.state.dossiers.length),
    };
    let html = '<aside class="sidebar' + (view.sidebarOpen ? " open" : "") + '" id="sidebar">';
    let lastSection = "";
    PAGES.forEach((p) => {
      if (p.section !== lastSection) {
        html += '<div class="nav-label">' + esc(p.section) + "</div>";
        lastSection = p.section;
      }
      html += '<button class="nav-item' + (view.page === p.key ? " active" : "") + '" data-action="nav" data-page="' + p.key + '">' + icon(p.icon, 16) + "<span>" + esc(p.label) + "</span>" + (counts[p.key] ? '<span class="count">' + counts[p.key] + "</span>" : "") + "</button>";
    });
    const installed = window.RiskPlusAndroid || navigator.standalone || matchMedia("(display-mode: standalone)").matches;
    html += '<div class="sidebar-foot"><div class="local-card"><div class="local-title"><span class="local-dot"></span>Données locales</div><div class="local-sub">Sauvegarde automatique sur cet appareil</div><button class="local-btn" data-action="export-json">Enregistrer une copie</button><button class="local-btn" style="margin-top:5px" data-action="nav" data-page="dossiers">Nouveau diagnostic daté</button>';
    html += '<button class="local-btn" style="margin-top:5px" data-action="import-json">Ouvrir une copie</button>';
    html += '<button class="local-btn" style="margin-top:5px" ' + (window.RiskPlusAndroid ? 'data-action="check-update"' : 'data-check-update') + '>Vérifier la mise à jour</button>';
    if (!installed) html += '<button class="local-btn" style="margin-top:5px" data-action="install-app">Installer Risk Plus</button>';
    html += '</div><div class="version">Risk Plus 2.0.6</div></div></aside>';
    return html;
  }
  function searchResults(view) {
    const groups = view.searchResults || [];
    if (!groups.length) return '<div class="search-results"><div class="sr-empty">Aucun résultat.</div></div>';
    let html = '<div class="search-results">';
    groups.forEach((g) => {
      html += '<div class="sr-group"><div class="sr-label">' + esc(g.label) + "</div>";
      g.items.forEach((item) => { html += '<button class="sr-item" data-action="search-open" data-target="' + esc(item.action) + '">' + esc(item.title) + "<small>" + esc(item.sub) + "</small></button>"; });
      html += "</div>";
    });
    return html + "</div>";
  }
  function toastHTML(toast) {
    if (!toast) return "";
    return '<div class="toast ' + (toast.kind || "") + '">' + icon(toast.kind === "warn" ? "alert" : "checkCircle", 15) + esc(toast.text) + "</div>";
  }

  function render(view) {
    const content = renderPage(view);
    return topbar(view) + tabbar(view) + '<div class="shell">' + sidebar(view) + '<main class="main" id="main">' + content + "</main></div>" + (view.modal ? modalHTML(view) : "") + toastHTML(view.toast);
  }

  /* ---------------------------------------------------------------- dashboard */
  function dashboard(view) {
    const d = RP.dossier(); const s = d.state; const m = RP.metrics(d); const du = RP.duerpStats(d); const o = RP.objectivesStats(d); const qi = RP.qualityIndex(d);
    const priorities = m.priority.map((i, rank) => ({ risk: s.risks[i], rank: rank + 1 }));
    const critical = priorities.filter((x) => RP.riskLevel(RP.riskCriticality(x.risk)).label === "Critique").length;
    const major = priorities.filter((x) => RP.riskLevel(RP.riskCriticality(x.risk)).label === "Majeur").length;
    const counts = m.counts;
    const totalCount = Object.values(counts).reduce((a, b) => a + b, 0);
    const colors = { "Conforme": "#1b9a68", "NC mineure": "#f97316", "NC majeure": "#d64545", "Amélioration": "#0ea5e9", "Non évalué": "#cbd5e1", "Non applicable": "#94a3b8" };
    let cursor = 0; const segments = [];
    Object.keys(counts).forEach((k) => {
      if (!counts[k]) return;
      const start = cursor / totalCount * 360; cursor += counts[k];
      segments.push(colors[k] + " " + start.toFixed(1) + "deg " + (cursor / totalCount * 360).toFixed(1) + "deg");
    });
    const donut = "conic-gradient(" + (segments.length ? segments.join(",") : "#e7edf5 0deg 360deg") + ")";
    const themeRows = m.themes.map((t) => {
      const info = RP.THEME_INFO[t.theme];
      return '<div class="theme-row"><span class="theme-dot" style="background:' + info.color + '"></span><span class="theme-name">' + esc(t.theme) + '</span><span class="theme-state">' + (t.planned ? (t.progress >= 1 ? '<span class="badge green">Terminé</span>' : (t.evaluated || t.na ? '<span class="badge amber">' + (t.documented < t.planned ? "Constats à compléter" : "À poursuivre") + "</span>" : '<span class="badge grey">À poursuivre</span>')) : '<span class="badge grey">Non prévu</span>') + '</span><span class="theme-bar">' + progressBar(t.progress) + '</span><span class="theme-count">' + t.evaluated + "/" + t.planned + " · " + pct(t.progress) + "</span></div>";
    }).join("");
    const legend = Object.keys(counts).map((k) => '<div class="legend-row"><span class="legend-dot" style="background:' + colors[k] + '"></span><span>' + esc(k) + '</span><b>' + counts[k] + "</b></div>").join("");
    const frameworkRows = m.frameworks.map((f) => {
      const info = RP.SCOPES.find((x) => x.key === f.key);
      return '<div class="theme-row framework-row"><span class="theme-dot" style="background:' + info.color + '"></span><span class="theme-name">' + esc(f.key) + "</span>" + progressBar(f.points, "") + '<span class="theme-count">' + f.evaluated + " éval. · " + pct(f.points) + "</span></div>";
    }).join("");
    const topRisks = priorities.slice(0, 4).map(({ risk, rank }) => {
      const c = RP.riskCriticality(risk); const level = RP.riskLevel(c);
      return '<div class="mini-row"><span class="rank-no">R' + String(rank).padStart(2, "0") + "</span>" + scorePill(c) + '<div style="min-width:0;flex:1"><div class="mini-title">' + esc(risk.title) + '</div><div class="mini-sub">' + esc(risk.category || "Risque") + " · maîtrise " + (risk.control == null ? "—" : risk.control + "/5") + '</div></div><span class="badge ' + level.cls + '">' + esc(level.label) + "</span></div>";
    }).join("");
    const banner = '<div class="card banner"><div class="banner-icon" style="background:' + (du.compliance >= .8 ? "var(--green-soft)" : "var(--amber-soft)") + ";color:" + (du.compliance >= .8 ? "var(--green)" : "var(--amber)") + '">' + icon("shield", 19) + '</div><div class="banner-main"><div class="banner-title">DUERP — Document unique <span class="badge ' + (du.risks ? "orange" : "grey") + '">' + (du.risks ? "Mise à jour annuelle" : "À construire") + '</span></div><div class="banner-sub">' + du.units + " unité(s) de travail · " + du.risks + " risque(s) · dernière mise à jour : " + esc(s.duerp.last_update || "non renseignée") + '</div></div><div class="banner-stats"><div class="banner-stat"><b style="color:var(--red)">' + du.high + '</b><small>Criticité élevée</small></div><div class="banner-stat"><b style="color:var(--green)">' + pct(du.compliance) + '</b><small>Conforme</small></div><div class="banner-stat"><b>' + du.done + "/" + du.actions + '</b><small>Actions</small></div></div><button class="primary" data-action="nav" data-page="duerp">Ouvrir le DUERP</button></div>';
    return '<div class="page">' + pageHead("Tableau de bord", "Bonjour " + esc(d.owner || "à vous") + ", qualité, risques et DUERP en un coup d’œil", '<button class="secondary" data-action="open-modal" data-modal="scope">' + icon("sliders", 14) + 'Périmètre</button><button class="secondary" data-action="export-json">' + icon("download", 14) + 'Exporter</button><button class="primary" data-action="nav" data-page="diagnostic">' + icon("checkCircle", 14) + "Continuer le diagnostic</button>") +
      '<div class="kpis">' +
      '<div class="card kpi"><div class="kpi-top"><div class="kpi-icon orange">' + icon("gauge", 17) + '</div><div class="kpi-label">Avancement global</div></div><div class="kpi-value">' + pct(m.progress) + '</div><div class="kpi-foot">' + m.evaluated + " questions évaluées sur " + m.planned + '</div><div style="margin-top:8px">' + progressBar(m.progress) + "</div></div>" +
      '<div class="card kpi"><div class="kpi-top"><div class="kpi-icon green">' + icon("checkCircle", 17) + '</div><div class="kpi-label">Points satisfaits</div></div><div class="kpi-value">' + pct(m.conformity) + '</div><div class="kpi-foot">' + (counts["Conforme"] || 0) + " conformes · " + (counts["Amélioration"] || 0) + " améliorations</div></div>" +
      '<div class="card kpi"><div class="kpi-top"><div class="kpi-icon red">' + icon("alert", 17) + '</div><div class="kpi-label">Non-conformités</div></div><div class="kpi-value" style="color:var(--red)">' + m.nc + '</div><div class="kpi-foot">' + m.ncMajor + " majeure(s) · " + m.ncMinor + " mineure(s)</div></div>" +
      '<div class="card kpi"><div class="kpi-top"><div class="kpi-icon violet">' + icon("star", 17) + '</div><div class="kpi-label">Risques prioritaires</div></div><div class="kpi-value" style="color:var(--red)">' + m.priority.length + '</div><div class="kpi-foot">' + critical + " critique(s) · " + major + " majeur(s)</div></div>" +
      "</div>" + banner +
      '<div class="two-col wide-left"><div class="card section-card"><div class="card-head"><div><div class="card-title">Avancement par thème</div><div class="card-sub">Les 25 questions communes sont comptées une seule fois.</div></div><div style="margin-left:auto"><button class="link" data-action="nav" data-page="diagnostic">Ouvrir le diagnostic →</button></div></div>' + themeRows + '<div class="divider"></div><div class="small muted">' + m.documented + " constat(s) documenté(s) · " + (m.planned - m.evaluated) + " question(s) restent à documenter ou à justifier.</div></div>" +
      '<div class="card section-card"><div class="card-title">Répartition des statuts</div><div class="card-sub" style="margin-bottom:12px">sur les questions du périmètre choisi</div><div class="donut-wrap"><div class="donut" style="background:' + donut + '"><div class="donut-center"><b>' + pct(m.progress) + '</b><span>avancement</span></div></div><div class="legend">' + legend + '</div></div><div class="divider"></div><div class="small muted">Un statut alimente la synthèse dès qu’il est posé ; un constat est requis pour documenter la réponse.</div></div></div>' +
      '<div class="two-col"><div class="card section-card"><div class="card-head"><div class="card-title">Points satisfaits par référentiel</div><div style="margin-left:auto"><button class="link" data-action="nav" data-page="guide">Voir le guide →</button></div></div><div class="card-sub" style="margin-bottom:8px">Conformes et améliorations parmi les questions évaluées.</div>' + frameworkRows + "</div>" +
      '<div class="card section-card"><div class="card-head"><div class="card-title">Risques prioritaires</div><div style="margin-left:auto"><button class="link" data-action="nav" data-page="priority">Tout voir →</button></div></div><div class="card-sub" style="margin-bottom:4px">Maîtrise croissante, puis gravité décroissante.</div>' + (topRisks || '<div class="empty" style="padding:18px">Aucun risque prioritaire pour le moment.</div>') + "</div></div>" +
      '<div class="notice orange" style="margin-top:14px">' + icon("sparkles", 15) + '<div><b>Votre diagnostic progresse.</b> ' + (m.priority.length ? "Les risques prioritaires sont classés selon les règles du classeur ; le DUERP est mis à jour le " + esc(s.duerp.last_update || "—") + "." : "Ajoutez un risque dans l’analyse des risques pour alimenter les priorités et le DUERP.") + "</div></div>" +
      "</div>";
  }

  /* ---------------------------------------------------------------- diagnostic */
  function diagnostic(view) {
    const d = RP.dossier(); const m = RP.metrics(d); const s = d.state;
    const themes = ["Tous"].concat(RP.THEMES);
    let tabs = themes.map((t) => {
      const count = t === "Tous" ? m.planned : (m.themes.find((x) => x.theme === t) || {}).planned || 0;
      return '<button class="filter-tab' + (view.theme === t ? " active" : "") + '" data-action="theme" data-theme="' + esc(t) + '">' + esc(t) + '<span class="n">' + count + "</span></button>";
    }).join("");
    const rows = [];
    RP.DATA.questions.forEach((q, index) => {
      const active = RP.isActive(q);
      if (!active && !view.showOut) return;
      if (view.theme !== "Tous" && q.theme !== view.theme) return;
      const entry = s.audit[index] || { status: "Non évalué", finding: "" };
      if (view.status !== "Tous" && entry.status !== view.status) return;
      if (view.diagSearch && !(q.question + " " + q.tip).toLowerCase().includes(view.diagSearch.toLowerCase())) return;
      const info = RP.THEME_INFO[q.theme] || RP.THEME_INFO["Tronc commun"];
      const doc = RP.docState(entry);
      rows.push('<div class="card q-card status-' + (RP.STATUS_INFO[entry.status] || {}).left + '" data-qcard="' + index + '"' + (active ? "" : ' style="opacity:.55"') + '>' +
        '<div class="q-top"><span class="q-code">' + esc(q.code) + '</span><span class="q-theme" style="background:' + info.soft + ";color:" + info.color + '">' + esc(q.theme) + '</span><span class="q-frameworks">' + esc(q.frameworks) + "</span></div>" +
        '<div class="q-title">' + esc(q.question.replace(/^Q\d+ — /, "")) + "</div>" +
        '<div class="q-tip"><b>Où chercher ?</b> ' + esc(q.tip) + "</div>" +
        '<div class="q-bottom"><div><label class="small muted" for="status-' + index + '">Statut</label><select class="select" id="status-' + index + '" data-action="q-status" data-index="' + index + '">' + optionList(RP.STATUSES, entry.status) + '</select><div class="q-docstate"><span class="badge ' + doc.cls + '">' + esc(doc.label) + "</span></div></div>" +
        '<div><label class="small muted" for="finding-' + index + '">Mon constat / ma preuve / ma justification</label><textarea class="textarea q-finding" id="finding-' + index + '" data-action="q-finding" data-index="' + index + '" placeholder="Décrivez un exemple concret, une observation ou le document consulté…">' + esc(entry.finding) + "</textarea></div></div></div>");
    });
    const statusOptions = ["Tous"].concat(RP.STATUSES);
    return '<div class="page">' + pageHead("Diagnostic qualité", "Observer les pratiques, coter chaque point et documenter les constats", '<button class="secondary" data-action="open-modal" data-modal="scope">' + icon("sliders", 14) + 'Périmètre</button><button class="secondary" data-action="export-report">' + icon("printer", 14) + 'Rapport</button><button class="primary" data-action="save">' + icon("save", 14) + "Enregistrer</button>") +
      '<div class="card" style="padding:11px 14px;margin-bottom:12px"><div class="row" style="flex-wrap:wrap"><span class="badge outline">' + m.planned + " questions prévues</span><span class=\"badge green\">" + m.evaluated + " évaluées</span><span class=\"badge amber\">" + m.documented + " documentées</span><span class=\"badge grey\">" + m.na + " exclusions justifiées</span><span class=\"badge grey\">" + m.notEvaluated + " non évaluées</span><div class=\"spacer\"></div><span class=\"small muted\">Périmètre : <b style=\"color:var(--text)\">" + esc(RP.scopeSummary()) + "</b></span></div></div>" +
      '<div class="card filters"><div class="filter-tabs">' + tabs + '</div><div class="filter-row" style="flex:1 0 100%"><select class="select" data-action="filter-status" style="max-width:170px">' + optionList(statusOptions, view.status) + '</select><label class="checkline"><input type="checkbox" data-action="show-out"' + (view.showOut ? " checked" : "") + ">Afficher hors périmètre</label><div class=\"searchbox\"><span class=\"icon\">" + icon("search", 14) + '</span><input class="input" id="diag-search" type="search" data-action="diag-search" placeholder="Rechercher dans les questions…" value="' + esc(view.diagSearch || "") + '"></div><button class="link" data-action="reset-filters">Réinitialiser les filtres</button></div></div>' +
      '<div class="card" style="padding:10px 13px;margin-bottom:12px"><div class="row"><div><b class="small">Documents joints au diagnostic</b> <span class="badge grey">0 document</span></div><div class="spacer"></div><button class="secondary" data-action="toast" data-text="Les pièces jointes se gèrent dans la version de bureau.">Joindre un document</button></div><div class="small muted" style="margin-top:4px">Aucun document joint pour l’instant. Joignez une procédure, un certificat ou une photo dans la version de bureau.</div></div>' +
      '<div class="q-list" id="question-list">' + (rows.length ? rows.join("") : '<div class="card empty"><div class="empty-icon">' + icon("search", 20) + '</div><b>Aucune question ne correspond aux filtres.</b><span>Changez le thème, le statut ou le texte recherché.</span></div>') + "</div></div>";
  }

  /* ---------------------------------------------------------------- risks */
  function risks(view) {
    const d = RP.dossier(); const m = RP.metrics(d);
    const categories = ["Toutes"].concat(RP.CATEGORIES);
    const filtered = d.state.risks.filter((r) => {
      if (view.riskCategory && view.riskCategory !== "Toutes" && r.category !== view.riskCategory) return false;
      if (view.riskSearch && !(r.title + " " + r.situation + " " + r.owner + " " + r.category).toLowerCase().includes(view.riskSearch.toLowerCase())) return false;
      return true;
    });
    const rows = filtered.map((r) => {
      const c = RP.riskCriticality(r); const level = RP.riskLevel(c); const rank = RP.riskRank(d, r.id);
      return '<tr class="clickable" data-action="edit-risk" data-id="' + r.id + '"><td><div class="risk-title">' + (rank ? '<span class="badge orange" style="margin-right:5px">R' + String(rank).padStart(2, "0") + "</span>" : "") + esc(r.title) + '</div><div class="risk-sub">' + esc(r.category || "Catégorie non renseignée") + (r.owner ? " · " + esc(r.owner) : "") + '</div></td><td>' + (r.frequency == null ? "—" : r.frequency) + '</td><td>' + (RP.riskGravity(r) == null ? "—" : RP.riskGravity(r)) + '</td><td>' + scorePill(c) + '</td><td>' + levelBadge(level) + '</td><td>' + (r.control == null ? "—" : r.control + "/5") + '</td><td><button class="link" data-action="edit-risk" data-id="' + r.id + '">Modifier</button> <button class="link" style="color:var(--red)" data-action="delete-risk" data-id="' + r.id + '">Supprimer</button></td></tr>';
    }).join("");
    return '<div class="page">' + pageHead("Analyse des risques", "Identifier, coter et hiérarchiser les risques de l’entreprise", '<button class="secondary" data-action="nav" data-page="priority">' + icon("star", 14) + 'Risques prioritaires</button><button class="primary" data-action="add-risk">' + icon("plus", 14) + "Nouveau risque</button>") +
      '<div class="stat-strip"><div class="card stat-box"><div class="v">' + m.risksTotal + '</div><div class="l">Risques au registre</div></div><div class="card stat-box"><div class="v" style="color:var(--red)">' + m.priority.length + '</div><div class="l">Risques prioritaires</div></div><div class="card stat-box"><div class="v">' + m.frameworks.length + '</div><div class="l">Référentiels suivis</div></div><div class="card stat-box"><div class="v">' + m.evaluated + "/" + m.planned + '</div><div class="l">Questions évaluées</div></div><div class="card stat-box"><div class="v">' + m.actionsProposed + '</div><div class="l">Actions proposées</div></div></div>' +
      '<div class="card filters"><div class="searchbox" style="max-width:340px"><span class="icon">' + icon("search", 14) + '</span><input class="input" id="risk-search" type="search" data-action="risk-search" placeholder="Rechercher un risque, un responsable…" value="' + esc(view.riskSearch || "") + '"></div><select class="select" data-action="risk-category" style="max-width:220px">' + optionList(categories, view.riskCategory || "Toutes") + '</select><div class="spacer"></div><span class="small muted">' + filtered.length + " risque(s) affiché(s)</span></div>" +
      '<div class="card table-wrap"><table class="table"><thead><tr><th>Risque</th><th>Fréq.</th><th>Grav.</th><th>Criticité</th><th>Niveau</th><th>Maîtrise</th><th></th></tr></thead><tbody>' + (rows || '<tr><td colspan="7"><div class="empty"><b>Aucun risque ne correspond.</b><span>Ajoutez un risque ou modifiez les filtres.</span></div></td></tr>') + "</tbody></table></div>" +
      '<div class="notice info" style="margin-top:12px">' + icon("info", 15) + "<div><b>Règle de cotation :</b> la gravité globale est le maximum des impacts social, économique et environnemental. Si au moins deux impacts atteignent 3 et que le maximum est inférieur à 5, un point de co-gravité est ajouté (plafond 5). La criticité est fréquence × gravité, sur 25.</div></div></div>";
  }

  /* ---------------------------------------------------------------- priority */
  function priority(view) {
    const d = RP.dossier(); const s = d.state; const include = view.includeExamples !== false;
    const idxs = RP.priorityIndices(s.risks, include);
    const rows = idxs.map((idx, rank) => {
      const r = s.risks[idx]; const c = RP.riskCriticality(r); const level = RP.riskLevel(c);
      return '<div class="rank-row"><div class="rank-no">R' + String(rank + 1).padStart(2, "0") + "</div>" + scorePill(c) + '<div style="flex:1;min-width:0"><div class="risk-title">' + esc(r.title) + '</div><div class="risk-sub">' + esc(r.category || "Sans catégorie") + " · maîtrise " + (r.control == null ? "—" : r.control + "/5") + " · " + esc(r.owner || "responsable non désigné") + '</div><div class="row" style="margin-top:4px;gap:6px;flex-wrap:wrap"><span class="chip">Fréquence ' + (r.frequency == null ? "—" : r.frequency) + '</span><span class="chip">Gravité ' + (RP.riskGravity(r) == null ? "—" : RP.riskGravity(r)) + "</span>" + (r.deadline ? '<span class="chip">Échéance ' + esc(r.deadline) + "</span>" : "") + "</div></div>" + levelBadge(level) + '<button class="link" data-action="edit-risk" data-id="' + r.id + '">Ouvrir</button></div>';
    }).join("");
    const total = s.risks.length;
    const admissible = s.risks.filter((r) => RP.riskAdmissible(r, include)).length;
    const excluded = s.risks.filter((r) => RP.isExample(r)).length;
    return '<div class="page">' + pageHead("Risques prioritaires", "Les douze risques admissibles, classés par maîtrise croissante puis gravité décroissante", '<label class="checkline" style="margin-right:6px"><input type="checkbox" data-action="include-examples"' + (include ? " checked" : "") + ">Inclure les exemples</label><button class=\"primary\" data-action=\"add-risk\">" + icon("plus", 14) + "Nouveau risque</button>") +
      '<div class="stat-strip"><div class="card stat-box"><div class="v">' + total + '</div><div class="l">Risques au registre</div></div><div class="card stat-box"><div class="v">' + admissible + '</div><div class="l">Risques admissibles</div></div><div class="card stat-box"><div class="v">' + idxs.length + '</div><div class="l">Rangs retenus (max. 12)</div></div><div class="card stat-box"><div class="v">' + excluded + '</div><div class="l">Exemples disponibles</div></div><div class="card stat-box"><div class="v">' + (include ? "Inclus" : "Exclus") + '</div><div class="l">Exemples dans le classement</div></div></div>' +
      '<div class="notice orange" style="margin-bottom:12px">' + icon("star", 15) + "<div><b>Règle du classeur :</b> la clé de tri est 6 × maîtrise + 5 − gravité. Les douze premiers risques admissibles sont retenus. Les codes R01 à R12 sont des rangs, pas des identifiants de registre.</div></div>" +
      '<div class="card section-card"><div class="card-head"><div><div class="card-title">Classement des risques prioritaires</div><div class="card-sub">Un risque sans fréquence, gravité ou maîtrise n’est pas admissible.</div></div><div style="margin-left:auto"><button class="link" data-action="nav" data-page="matrix">Voir la matrice →</button></div></div><div class="rank-list">' + (rows || '<div class="empty"><b>Aucun risque admissible.</b><span>Ajoutez un risque coté dans l’analyse des risques.</span></div>') + "</div></div>" +
      '<div class="two-col" style="margin-top:14px"><div class="card section-card"><div class="card-title">Comment lire ce classement</div><div class="small muted" style="margin-top:6px">Un risque très grave mais bien maîtrisé peut passer après un risque modéré mal maîtrisé : la maîtrise pèse davantage que la gravité dans la clé de tri. La criticité reste visible pour ne pas perdre l’information de gravité.</div></div><div class="card section-card"><div class="card-title">Prochaines étapes</div><div class="small muted" style="margin-top:6px">Pour chaque risque retenu, définissez une action de prévention, un responsable et une échéance. Les actions alimentent ensuite le DUERP et le plan d’actions qualité.</div><div style="margin-top:10px"><button class="secondary" data-action="nav" data-page="actions">Ouvrir le plan d’actions</button></div></div></div></div>';
  }

  /* ---------------------------------------------------------------- matrix */
  function matrix(view) {
    const d = RP.dossier(); const s = d.state;
    const risks = s.risks;
    const priority = RP.priorityIndices(risks, s.meta.include_examples !== false);
    const rankById = {};
    priority.forEach((idx, rank) => { rankById[risks[idx].id] = rank + 1; });
    const cellRisks = (f, g) => risks.filter((r) => Number(r.frequency) === f && RP.riskGravity(r) === g);
    let grid = "";
    for (let g = 5; g >= 1; g--) {
      for (let f = 1; f <= 5; f++) {
        const c = f * g; const level = RP.riskLevel(c); const items = cellRisks(f, g);
        const chips = items.slice(0, 3).map((r) => {
          const rank = rankById[r.id];
          return '<button class="mchip" data-action="edit-risk" data-id="' + r.id + '" title="' + esc(r.title) + '">' + (rank ? "R" + String(rank).padStart(2, "0") : "•") + " " + esc(String(r.title).slice(0, 18)) + "</button>";
        }).join("");
        const more = items.length > 3 ? '<span class="mcount">+' + (items.length - 3) + "</span>" : (items.length ? '<span class="mcount">' + items.length + "</span>" : "");
        grid += '<div class="mcell" style="background:' + level.soft + ";border-color:" + level.bar + '33" title="Fréquence ' + f + " × gravité " + g + " = " + c + '"><span class="mcount">' + (items.length ? items.length : "") + "</span>" + chips + "</div>";
      }
    }
    const xAxis = [1, 2, 3, 4, 5].map((f) => '<span><b>' + f + "</b><br>" + esc(freqLabels[f] || "") + "</span>").join("");
    const yAxis = [5, 4, 3, 2, 1].map((g) => '<span><b>' + g + "</b> " + esc(gravLabels[g] || "") + "</span>").join("");
    const rankRows = priority.map((idx, rank) => {
      const r = risks[idx]; const c = RP.riskCriticality(r); const level = RP.riskLevel(c);
      return '<div class="rank-row"><div class="rank-no">R' + String(rank + 1).padStart(2, "0") + "</div>" + scorePill(c) + '<div style="flex:1;min-width:0"><div class="risk-title">' + esc(r.title) + '</div><div class="risk-sub">' + esc(r.category || "Sans catégorie") + " · fréquence " + r.frequency + " · gravité " + RP.riskGravity(r) + '</div></div><span class="badge ' + level.cls + '">' + esc(level.label) + "</span></div>";
    }).join("");
    const legend = ["Critique", "Majeur", "Important", "Faible", "Mineur"].map((label) => {
      const style = RP.LEVEL_STYLE[label];
      return '<span class="chip"><span class="legend-dot" style="background:' + style.bar + '"></span>' + label + "</span>";
    }).join("") + '<span class="chip"><span class="legend-dot" style="background:#94a3b8"></span>Non coté</span>';
    return '<div class="page">' + pageHead("Matrice de criticité", "Fréquence en abscisse, gravité en ordonnée : chaque case indique la criticité et les risques qui s’y trouvent", '<button class="secondary" data-action="export-report">' + icon("printer", 14) + 'Rapport</button><button class="primary" data-action="add-risk">' + icon("plus", 14) + "Nouveau risque</button>") +
      '<div class="card section-card"><div class="card-head"><div><div class="card-title">Matrice 5 × 5</div><div class="card-sub">Cliquez sur une pastille pour ouvrir la fiche du risque.</div></div><div style="margin-left:auto"><button class="link" data-action="nav" data-page="priority">Voir le classement →</button></div></div><div class="matrix-wrap"><div><div class="axis-title">Gravité</div><div class="matrix-axis-y">' + yAxis + '</div></div><div class="matrix-main"><div class="matrix-x">' + xAxis + '</div><div class="matrix">' + grid + '</div><div class="axis-title" style="text-align:center">Fréquence</div></div></div><div class="matrix-legend">' + legend + "</div></div>" +
      '<div class="two-col" style="margin-top:14px"><div class="card section-card"><div class="card-title">Les douze rangs prioritaires</div><div class="card-sub" style="margin-bottom:6px">R01 à R12 sont des rangs de priorité, pas des identifiants du registre.</div><div class="rank-list">' + (rankRows || '<div class="empty" style="padding:18px">Aucun rang retenu.</div>') + "</div></div><div class=\"card section-card\"><div class=\"card-title\">Bandes de criticité du classeur</div><div class=\"small muted\" style=\"margin:6px 0 10px\">Les bandes du classeur couvrent les produits réellement atteignables avec une fréquence de 1 à 5 et une gravité de 0 à 5.</div>" + RP.CRITICALITY_BANDS.map((b) => { const style = RP.LEVEL_STYLE[b.label]; return '<div class="theme-row" style="grid-template-columns:14px 100px 1fr 70px"><span class="theme-dot" style="background:' + style.bar + '"></span><span class="theme-name">' + b.label + '</span><div class="bar" style="background:#eef2f7"><span style="width:' + Math.round(b.max / 25 * 100) + "%;background:" + style.bar + '"></span></div><span class="theme-count">' + b.min + (b.min === b.max ? "" : "–" + b.max) + "</span></div>"; }).join("") + "</div></div></div>";
  }

  /* ---------------------------------------------------------------- actions */
  function actions(view) {
    const d = RP.dossier(); const s = d.state;
    const cards = s.actions.map((a, i) => {
      const late = a.progress !== "Réalisée" && RP.parseFR(a.deadline) && RP.parseFR(a.deadline) < new Date();
      return '<div class="card action-card" style="border-left-color:' + (a.progress === "Réalisée" ? "var(--green)" : late ? "var(--red)" : "var(--orange)") + '"><div class="action-top"><span class="action-no">' + (i + 1) + '</span><span class="action-question">' + (a.question ? "Question liée : " + esc(a.question) : "Aucune question liée") + '</span>' + (late ? '<span class="badge red">En retard</span>' : "") + '<button class="link" style="color:var(--red);margin-left:auto" data-action="remove-action" data-index="' + i + '">Supprimer</button></div><div class="action-grid"><div><label class="small muted">Action proposée</label><textarea class="textarea" data-action="action-text" data-index="' + i + '" placeholder="Décrivez une amélioration réaliste…">' + esc(a.text) + '</textarea></div><div><label class="small muted">Responsable proposé</label><input class="input" data-action="action-owner" data-index="' + i + '" value="' + esc(a.owner) + '" placeholder="Nom ou fonction"></div><div><label class="small muted">Échéance proposée</label><input class="input" data-action="action-deadline" data-index="' + i + '" value="' + esc(a.deadline) + '" placeholder="JJ/MM/AAAA"></div><div><label class="small muted">Avancement</label><select class="select" data-action="action-progress" data-index="' + i + '">' + optionList(RP.ACTION_STATUSES, a.progress) + "</select></div></div></div>";
    }).join("");
    const done = s.actions.filter((a) => a.progress === "Réalisée").length;
    const doing = s.actions.filter((a) => a.progress === "En cours").length;
    const todo = s.actions.filter((a) => a.progress === "À faire").length;
    const late = s.actions.filter((a) => a.progress !== "Réalisée" && RP.parseFR(a.deadline) && RP.parseFR(a.deadline) < new Date()).length;
    return '<div class="page">' + pageHead("Plan d’actions", "Proposez deux ou trois améliorations réalistes, avec un responsable et une échéance", '<button class="secondary" data-action="export-report">' + icon("printer", 14) + 'Exporter</button><button class="primary" data-action="add-action">' + icon("plus", 14) + "Ajouter une action</button>") +
      '<div class="stat-strip"><div class="card stat-box"><div class="v">' + s.actions.filter((a) => a.text.trim()).length + '</div><div class="l">Actions proposées</div></div><div class="card stat-box"><div class="v">' + todo + '</div><div class="l">À faire</div></div><div class="card stat-box"><div class="v" style="color:var(--orange-dark)">' + doing + '</div><div class="l">En cours</div></div><div class="card stat-box"><div class="v" style="color:var(--green)">' + done + '</div><div class="l">Réalisées</div></div><div class="card stat-box"><div class="v" style="color:var(--red)">' + late + '</div><div class="l">En retard</div></div></div>' +
      '<div class="notice orange" style="margin-bottom:12px">' + icon("sparkles", 15) + "<div><b>Une action peut améliorer une pratique déjà en place.</b> Le constat est repris depuis le diagnostic. « À vérifier » signale une action incomplète ou une échéance dépassée.</div></div>" +
      (cards || '<div class="card empty"><b>Aucune action pour l’instant.</b><span>Ajoutez une première action pour démarrer le plan.</span></div>') +
      '<div class="row" style="justify-content:space-between;margin-top:12px"><button class="secondary" data-action="add-action">' + icon("plus", 14) + 'Ajouter une autre action</button><span class="small muted">' + s.actions.filter((a) => a.text.trim()).length + " action(s) proposée(s) · " + s.actions.length + " / 10 emplacement(s)</span></div></div>";
  }

  /* ---------------------------------------------------------------- DUERP */
  function duerp(view) {
    const d = RP.dossier(); const s = d.state; const du = duerpData(d); const stats = RP.duerpStats(d);
    const tab = view.duerpTab || "overview";
    const tabs = [["overview", "Vue d’ensemble"], ["evaluation", "Évaluation des risques " + stats.risks], ["actions", "Prévention " + stats.actions], ["compliance", "Conformité & preuves " + pct(stats.compliance)]];
    let body = "";
    if (tab === "overview") {
      const unitCards = du.units.map((u) => {
        const risks = du.risks.filter((r) => r.unit_id === u.id);
        const high = risks.filter((r) => (RP.duerpScore(r.frequency, r.gravity) || 0) >= 10).length;
        return '<div class="card" style="padding:12px 14px;margin-bottom:9px"><div class="row"><div><div class="risk-title">' + esc(u.name) + '</div><div class="risk-sub">' + esc(u.activities || "Activités non renseignées") + '</div></div><div style="margin-left:auto;text-align:right"><b>' + risks.length + '</b> risque(s)<br><span class="small ' + (high ? "badge red" : "muted") + '">' + high + " élevé(s)</span></div></div></div>";
      }).join("");
      const top = du.risks.slice().sort((a, b) => (RP.duerpScore(b.frequency, b.gravity) || 0) - (RP.duerpScore(a.frequency, a.gravity) || 0)).slice(0, 5).map((r) => {
        const sc = RP.duerpScore(r.frequency, r.gravity); const level = RP.duerpLevel(sc);
        return '<div class="mini-row"><span class="score-pill" style="background:' + level.bg + ";color:" + level.fg + '"><b>' + (sc || "—") + '</b><small>/25</small></span><div style="min-width:0;flex:1"><div class="mini-title">' + esc(r.title) + '</div><div class="mini-sub">' + esc(RP.duerpUnitName(d, r.unit_id)) + " · " + esc(r.family) + '</div></div><span class="badge" style="background:' + level.bg + ";color:" + level.fg + '">' + esc(level.label) + "</span></div>";
      }).join("");
      const principles = RP.DATA.legal.principles.map((p) => {
        const st = du.principles[p.key] || { status: "Non examiné" };
        const cls = st.status === "En place" ? "green" : st.status === "À améliorer" ? "amber" : st.status === "Non applicable" ? "grey" : "grey";
        return '<div class="theme-row" style="grid-template-columns:22px 1fr 95px"><span class="small muted">' + p.number + '</span><span class="theme-name">' + esc(p.label) + '</span><span class="badge ' + cls + '">' + esc(st.status) + "</span></div>";
      }).join("");
      body = '<div class="two-col wide-left"><div><div class="card section-card" style="margin-bottom:14px"><div class="card-head"><div><div class="card-title">Suivi de conformité du DUERP</div><div class="card-sub">Chaque point renvoie à un article du Code du travail.</div></div><div style="margin-left:auto"><button class="link" data-action="duerp-tab" data-tab="compliance">Tout voir →</button></div></div><div class="compliance-big"><span class="pct">' + pct(stats.compliance) + "</span>" + progressBar(stats.compliance) + '</div><div class="small muted" style="margin-top:6px">Un pourcentage de points documentés, pas une certification légale.</div><div class="divider"></div><div class="grid4"><div><div class="kicker">Effectif</div><b>' + Number(s.meta.effectif || 0) + ' salarié(s)</b></div><div><div class="kicker">Mise à jour annuelle</div><b>' + (s.meta.effectif >= 11 ? "Oui" : "Recommandée") + '</b></div><div><div class="kicker">CSE</div><b>' + (s.meta.effectif >= 11 ? "Consultation requise" : "Non requis") + '</b></div><div><div class="kicker">Conservation</div><b>40 ans</b></div></div></div>' +
        '<div class="card section-card"><div class="card-head"><div><div class="card-title">Unités de travail</div><div class="card-sub">L’inventaire du DUERP couvre chaque unité de travail.</div></div><div style="margin-left:auto"><button class="link" data-action="open-modal" data-modal="new-unit">+ Unité</button></div></div>' + (unitCards || '<div class="empty" style="padding:18px">Aucune unité de travail.</div>') + "</div>" +
        '<div class="card section-card" style="margin-top:14px"><div class="card-head"><div><div class="card-title">Risques les plus élevés</div><div class="card-sub">Fréquence × gravité, du plus critique au moins critique.</div></div><div style="margin-left:auto"><button class="link" data-action="duerp-tab" data-tab="evaluation">Tout voir →</button></div></div>' + (top || '<div class="empty" style="padding:18px">Aucun risque évalué.</div>') + "</div></div>" +
        '<div><div class="card section-card" style="margin-bottom:14px"><div class="card-title">Chiffres clés</div><div class="grid2" style="margin-top:9px"><div><div class="kicker">Risques</div><div class="kpi-value" style="font-size:26px">' + stats.risks + '</div><div class="small muted">' + stats.units + " unités</div></div><div><div class=\"kicker\">Criticité élevée</div><div class=\"kpi-value\" style=\"font-size:26px;color:var(--red)\">" + stats.high + '</div><div class="small muted">score ≥ 10</div></div><div><div class="kicker">Actions</div><div class="kpi-value" style="font-size:26px">' + stats.actions + '</div><div class="small muted">' + stats.done + " réalisée(s)</div></div><div><div class=\"kicker\">En retard</div><div class=\"kpi-value\" style=\"font-size:26px;color:" + (stats.late ? "var(--red)" : "var(--text)") + '">' + stats.late + "</div><div class=\"small muted\">action(s)</div></div></div></div>" +
        '<div class="card section-card"><div class="card-head"><div class="card-title">Neuf principes de prévention</div><div style="margin-left:auto"><button class="link" data-action="duerp-tab" data-tab="compliance">Évaluer →</button></div></div><div class="card-sub" style="margin-bottom:6px">L4121-2</div>' + principles + "</div></div></div>";
    } else if (tab === "evaluation") {
      const rows = du.risks.slice().sort((a, b) => (RP.duerpScore(b.frequency, b.gravity) || 0) - (RP.duerpScore(a.frequency, a.gravity) || 0)).map((r) => {
        const sc = RP.duerpScore(r.frequency, r.gravity); const level = RP.duerpLevel(sc); const residual = RP.duerpScore(r.residual_frequency, r.residual_gravity);
        return '<tr class="clickable" data-action="edit-drisk" data-id="' + r.id + '"><td><span class="badge grey">' + esc(RP.duerpRiskRef(d, r.id)) + '</span></td><td><div class="risk-title">' + esc(r.title) + '</div><div class="risk-sub">' + esc(RP.duerpUnitName(d, r.unit_id)) + " · " + esc(r.family) + '</div></td><td>' + (r.frequency == null ? "—" : r.frequency) + '</td><td>' + (r.gravity == null ? "—" : r.gravity) + '</td><td><span class="badge" style="background:' + level.bg + ";color:" + level.fg + '">' + (sc || "—") + " · " + esc(level.label) + '</span></td><td>' + (residual || "—") + '</td><td>' + esc(r.status) + "</td><td>" + esc(r.owner || "—") + '</td><td><button class="link" data-action="edit-drisk" data-id="' + r.id + '">Modifier</button></td></tr>';
      }).join("");
      body = '<div class="card table-wrap"><table class="table"><thead><tr><th>Réf.</th><th>Risque</th><th>Fréq.</th><th>Grav.</th><th>Criticité</th><th>Résiduel</th><th>Statut</th><th>Responsable</th><th></th></tr></thead><tbody>' + (rows || '<tr><td colspan="9"><div class="empty"><b>Aucun risque DUERP.</b><span>Ajoutez un risque pour commencer l’évaluation.</span></div></td></tr>') + "</tbody></table></div>";
    } else if (tab === "actions") {
      const rows = du.actions.map((a) => {
        const late = a.status !== "Réalisée" && a.status !== "Abandonnée" && RP.parseFR(a.deadline) && RP.parseFR(a.deadline) < new Date();
        return '<tr class="clickable" data-action="edit-daction" data-id="' + a.id + '"><td><span class="badge grey">' + esc(RP.duerpRiskRef(d, a.risk_id)) + '</span></td><td><div class="risk-title">' + esc(a.measure) + '</div><div class="risk-sub">' + esc(a.kind || "Prévention") + (a.indicator ? " · indicateur : " + esc(a.indicator) : "") + '</div></td><td>' + esc(a.owner || "—") + '</td><td>' + esc(a.deadline || "—") + (late ? ' <span class="badge red">En retard</span>' : "") + '</td><td>' + esc(a.budget || "—") + '</td><td><select class="select" style="min-width:120px" data-action="daction-status" data-id="' + a.id + '">' + optionList(["À faire", "En cours", "Réalisée", "Abandonnée"], a.status) + "</select></td><td>" + esc(a.status) + '</td><td><button class="link" data-action="edit-daction" data-id="' + a.id + '">Modifier</button></td></tr>';
      }).join("");
      body = '<div class="row" style="justify-content:flex-end;margin-bottom:10px"><button class="primary" data-action="add-daction">' + icon("plus", 14) + "Nouvelle action de prévention</button></div>" +
        '<div class="card table-wrap"><table class="table"><thead><tr><th>Risque</th><th>Mesure</th><th>Responsable</th><th>Échéance</th><th>Budget</th><th>Avancement</th><th></th></tr></thead><tbody>' + (rows || '<tr><td colspan="7"><div class="empty"><b>Aucune action de prévention.</b><span>Chaque risque coté devrait avoir au moins une mesure.</span></div></td></tr>') + "</tbody></table></div>";
    } else {
      body = '<div class="two-col wide-left"><div class="card section-card"><div class="card-head"><div><div class="card-title">Obligations et preuves</div><div class="card-sub">Chaque point renvoie à un article du Code du travail ; les points « à faire » restent visibles.</div></div></div><div class="compliance-big" style="margin-bottom:12px"><span class="pct">' + pct(stats.compliance) + "</span>" + progressBar(stats.compliance) + '</div><div class="checklist">' + stats.items.map((item) => {
        const cls = item.status === "done" ? "done" : item.status === "na" ? "na" : "todo";
        const iconName = item.status === "done" ? "check" : item.status === "na" ? "x" : "clock";
        return '<div class="check-item"><span class="check-mark ' + cls + '">' + icon(iconName, 12) + '</span><div class="check-body"><div class="check-title">' + esc(item.label) + ' <span class="check-source">' + esc(item.source) + '</span></div><div class="check-detail">' + esc(item.detail) + '</div></div><span class="badge ' + (item.status === "done" ? "green" : item.status === "na" ? "grey" : item.status === "watch" ? "amber" : "red") + '">' + (item.status === "done" ? "Documenté" : item.status === "na" ? "Non applicable" : item.status === "watch" ? "En veille" : "À faire") + "</span></div>";
      }).join("") + "</div></div>" +
        '<div><div class="card section-card" style="margin-bottom:14px"><div class="card-title">Effectif et obligations</div><div class="small muted" style="margin:6px 0 10px">Les seuils appliqués par l’application.</div>' + [["Effectif", Number(s.meta.effectif || 0) + " salarié(s)"], ["CSE et mise à jour annuelle", "dès 11 salariés"], ["Programme annuel détaillé", "dès 50 salariés"], ["Conservation des versions", "40 ans"], ["Dépôt numérique", s.duerp.deposit.status || "en attente du portail"]].map(([k, v]) => '<div class="theme-row" style="grid-template-columns:1fr auto"><span class="theme-name">' + esc(k) + '</span><span class="small muted">' + esc(v) + "</span></div>").join("") + "</div>" +
        '<div class="card section-card"><div class="card-title">Versions conservées</div><div class="card-sub">40 ans · L4121-3-1 V ; R4121-4</div><div class="mini-list" style="margin-top:8px">' + ((du.versions || []).length ? du.versions.slice().reverse().map((v) => '<div class="mini-row"><span class="badge blue">' + esc(v.label) + '</span><div style="flex:1"><div class="mini-title">' + esc(v.date || "date non renseignée") + '</div><div class="mini-sub">' + esc(v.reason || "") + '</div></div></div>').join("") : '<div class="small muted">Aucune version enregistrée.</div>') + '</div><button class="secondary" style="margin-top:10px" data-action="new-duerp-version">' + icon("refresh", 14) + 'Enregistrer une version</button></div></div></div>' + '<div class="notice info" style="margin-top:12px">' + icon("info", 15) + "<div>" + esc(RP.DATA.legal.disclaimer) + "</div></div>";
    }
    return '<div class="page">' + pageHead("DUERP", "Document unique · " + esc(d.name) + " · " + Number(s.meta.effectif || 0) + " salarié(s) · mise à jour " + esc(du.last_update || "non renseignée"), '<button class="secondary" data-action="export-report">' + icon("download", 14) + 'Exporter le DUERP</button><button class="primary" data-action="add-drisk">' + icon("plus", 14) + "Nouveau risque</button>") +
      '<div class="subtabs">' + tabs.map(([key, label]) => '<button class="subtab' + (tab === key ? " active" : "") + '" data-action="duerp-tab" data-tab="' + key + '">' + esc(label) + "</button>").join("") + "</div>" + body + "</div>";
  }
  function duerpData(d) { return d.state.duerp; }

  /* ---------------------------------------------------------------- objectives */
  function objectives(view) {
    const d = RP.dossier(); const list = d.state.objectives || []; const stats = RP.objectivesStats(d);
    const cards = list.map((o) => {
      const checks = RP.objectiveChecks(o); const progress = RP.objectiveProgress(o);
      const ok = Object.values(checks).filter(Boolean).length;
      const statusCls = o.status === "Atteint" ? "green" : o.status === "Abandonné" ? "grey" : o.status === "En cours" ? "blue" : "amber";
      return '<div class="card obj-card"><div class="obj-top"><div style="flex:1;min-width:0"><div class="obj-title">' + esc(o.title) + '</div><div class="obj-meta">' + esc(o.owner || "Responsable non désigné") + " · échéance " + esc(o.t.deadline || "non définie") + " · priorité " + esc(o.priority) + '</div><div class="smart">' + ["S", "M", "A", "R", "T"].map((letter) => '<span class="' + (checks[letter] ? "ok" : "") + '" title="Critère ' + letter + '">' + letter + "</span>").join("") + '<span style="width:auto;padding:0 6px;background:transparent;color:var(--muted);font-weight:500">' + ok + "/5</span></div></div><span class=\"badge " + statusCls + '">' + esc(o.status) + '</span><button class="icon-btn" style="color:var(--muted)" data-action="edit-objective" data-id="' + o.id + '" title="Modifier">' + icon("edit", 15) + "</button></div>" +
        '<div class="obj-progress">' + progressBar(progress, o.status === "Atteint" ? "green" : "") + "<b>" + Math.round(progress * 100) + "%</b></div>" +
        '<div class="row" style="margin-top:8px;gap:6px;flex-wrap:wrap"><span class="chip">Indicateur : ' + esc(o.m.indicator || "à définir") + '</span><span class="chip">Cible : ' + esc(o.m.target || "—") + " " + esc(o.m.unit || "") + '</span><span class="chip">' + (o.reviews.length ? o.reviews.length + " revue(s)" : "Aucune revue") + "</span></div></div>";
    }).join("");
    return '<div class="page">' + pageHead("Objectifs SMART", "Transformer les priorités en objectifs mesurables, suivis et révisables", '<button class="secondary" data-action="open-modal" data-modal="guide-objectives">' + icon("help", 14) + 'Méthode</button><button class="primary" data-action="add-objective">' + icon("plus", 14) + "Nouvel objectif</button>") +
      '<div class="stat-strip"><div class="card stat-box"><div class="v">' + stats.count + '</div><div class="l">Objectifs</div></div><div class="card stat-box"><div class="v">' + stats.active + '</div><div class="l">En cours</div></div><div class="card stat-box"><div class="v" style="color:var(--green)">' + stats.achieved + '</div><div class="l">Atteints</div></div><div class="card stat-box"><div class="v">' + pct(stats.progress) + '</div><div class="l">Avancement moyen</div></div><div class="card stat-box"><div class="v">' + list.filter((o) => RP.objectiveValid(o)).length + '</div><div class="l">Validés S/M/A/R/T</div></div></div>' +
      '<div class="notice orange" style="margin-bottom:12px">' + icon("target", 15) + "<div><b>Un objectif utile se vérifie.</b> Renseignez le résultat attendu, l’indicateur, la cible, les moyens et l’échéance. Les cinq lettres restent visibles pour repérer ce qui manque.</div></div>" +
      (cards || '<div class="card empty"><div class="empty-icon">' + icon("target", 20) + '</div><b>Aucun objectif SMART.</b><span>Créez un objectif à partir d’une priorité du diagnostic.</span></div>') + "</div>";
  }

  /* ---------------------------------------------------------------- dossiers */
  function dossiers(view) {
    const totals = RP.workspaceTotals();
    const groups = RP.entityGroups();
    const cards = RP.state.dossiers.map((d) => {
      const summary = RP.dossierSummary(d); const active = d.id === RP.state.active;
      const group = groups.find((g) => g.diagnostics.some((x) => x.id === d.id));
      const previous = group ? group.diagnostics.filter((x) => x.id !== d.id && String(x.diagnostic_date || "") < String(d.diagnostic_date || "")).sort((a, b) => String(b.diagnostic_date || "").localeCompare(String(a.diagnostic_date || "")))[0] : null;
      const delta = previous ? (summary.quality || 0) - (RP.dossierSummary(previous).quality || 0) : null;
      return '<div class="card" style="padding:15px 16px;border-color:' + (active ? "var(--orange)" : "var(--border)") + ';box-shadow:' + (active ? "0 0 0 1px var(--orange-soft), var(--shadow)" : "var(--shadow)") + '"><div class="row" style="align-items:flex-start"><div style="flex:1;min-width:0"><div class="risk-title" style="font-size:13.5px">' + esc(d.name) + '</div><div class="risk-sub">' + esc(d.code || "") + " · " + esc(d.sector || "") + " · " + esc(d.site || "") + '</div><div class="row" style="gap:5px;margin-top:7px;flex-wrap:wrap"><span class="badge ' + (d.kind === "formation" ? "amber" : "blue") + '">' + esc({ entreprise: "Entreprise", entite: "Entité / site", client: "Client / mission", formation: "Dossier fictif" }[d.kind] || d.kind) + '</span><span class="badge grey">' + esc(d.diagnostic_label || "Diagnostic") + '</span><span class="badge orange">' + esc(d.diagnostic_date || "") + '</span>' + (active ? '<span class="badge green">Ouvert</span>' : "") + (d.sample ? '<span class="badge grey">Exemple</span>' : "") + "</div></div>" + (d.archived ? '<span class="badge grey">Archivé</span>' : "") + "</div>" +
        '<div class="grid3" style="margin:12px 0 10px"><div><div class="kicker">Avancement</div><b>' + pct(summary.quality) + '</b><div class="small muted">' + summary.evaluated + "/" + summary.planned + " évaluées</div></div><div><div class=\"kicker\">DUERP</div><b>" + summary.risks + ' risques</b><div class="small muted">' + summary.high + " à criticité élevée</div></div><div><div class=\"kicker\">Objectifs</div><b>" + summary.objectives + '</b><div class="small muted">' + (delta == null ? "Pas d’historique" : (delta >= 0 ? "+" : "") + Math.round(delta * 100) + " pts vs diagnostic antérieur") + "</div></div></div>" +
        '<div class="row" style="justify-content:flex-end"><button class="secondary" data-action="new-diagnostic" data-id="' + esc(d.id) + '">' + icon("plus", 14) + 'Nouveau diagnostic</button><button class="secondary" data-action="export-json">' + icon("download", 14) + 'Exporter</button><button class="primary" data-action="open-dossier" data-id="' + esc(d.id) + '">Ouvrir</button></div></div>';
    }).join("");
    return '<div class="page">' + pageHead("Dossiers & entités", "Une entité, plusieurs diagnostics datés : l’historique reste intact", '<button class="secondary" data-action="import-json">' + icon("folder", 14) + 'Importer</button><button class="primary" data-action="new-dossier">' + icon("plus", 14) + "Nouvelle entité</button>") +
      '<div class="stat-strip"><div class="card stat-box"><div class="v">' + totals.entities + '</div><div class="l">Entités suivies</div></div><div class="card stat-box"><div class="v">' + totals.diagnostics + '</div><div class="l">Diagnostics</div></div><div class="card stat-box"><div class="v">' + totals.risks + '</div><div class="l">Risques DUERP</div></div><div class="card stat-box"><div class="v">' + totals.high + '</div><div class="l">À criticité élevée</div></div><div class="card stat-box"><div class="v">' + totals.actions + '</div><div class="l">Actions de prévention</div></div></div>' +
      '<div class="notice orange" style="margin-bottom:12px">' + icon("info", 15) + "<div><b>Les données restent dans votre navigateur.</b> Exportez régulièrement une copie pour changer d’ordinateur ou archiver un diagnostic. Les dossiers d’exemple peuvent être modifiés ou supprimés.</div></div>" +
      '<div class="dossier-grid">' + (cards || '<div class="card empty"><b>Aucun dossier.</b><span>Créez une entité pour démarrer.</span></div>') + "</div>" +
      '<div class="card section-card" style="margin-top:14px"><div class="card-head"><div><div class="card-title">Historique des diagnostics</div><div class="card-sub">Les diagnostics d’une même entité sont conservés séparément.</div></div><div style="margin-left:auto"><span class="badge grey">' + RP.state.dossiers.length + " diagnostic(s)</span></div></div><div class=\"table-wrap\"><table class=\"table\"><thead><tr><th>Entité</th><th>Diagnostic</th><th>Date</th><th>Qualité</th><th>Évaluées</th><th>Risques</th><th>Objectifs</th><th></th></tr></thead><tbody>" + RP.state.dossiers.map((d) => { const sm = RP.dossierSummary(d); return '<tr><td><b>' + esc(d.name) + '</b><div class="risk-sub">' + esc(d.site || "") + '</div></td><td>' + esc(d.diagnostic_label || "") + '</td><td>' + esc(RP.frDate(d.diagnostic_date || "")) + '</td><td>' + pct(sm.quality) + '</td><td>' + sm.evaluated + "/" + sm.planned + '</td><td>' + sm.risks + '</td><td>' + sm.objectives + '</td><td><button class="link" data-action="open-dossier" data-id="' + esc(d.id) + '">Ouvrir</button></td></tr>'; }).join("") + "</tbody></table></div></div></div>";
  }

  /* ---------------------------------------------------------------- bilan */
  function bilan(view) {
    const d = RP.dossier(); const qi = RP.qualityIndex(d); const m = qi.metrics; const o = qi.objectives;
    const components = qi.components.map((c) => '<div class="theme-row" style="grid-template-columns:1fr 1fr 54px"><span class="theme-name">' + esc(c.label) + "</span>" + progressBar(c.value) + '<span class="theme-count">' + pct(c.value) + "</span></div>").join("");
    return '<div class="page">' + pageHead("Mon bilan", "Ce qui fonctionne, ce qui doit progresser et les priorités à retenir après le diagnostic", '<button class="secondary" data-action="save">' + icon("save", 14) + 'Enregistrer</button><button class="primary" data-action="export-report">' + icon("printer", 14) + "Exporter le rapport</button>") +
      '<div class="two-col wide-left"><div class="card section-card"><div class="card-title">Mon bilan</div><div class="card-sub" style="margin-bottom:10px">Quelques phrases suffisent. Le bilan est repris dans le rapport exporté.</div>' +
      '<div class="field"><label>Ce qui fonctionne bien</label><textarea class="textarea" data-action="bilan" data-key="works" placeholder="Points satisfaits, pratiques solides, exemples observés…">' + esc(d.state.bilan.works) + "</textarea></div>" +
      '<div class="field"><label>Ce qui peut être amélioré</label><textarea class="textarea" data-action="bilan" data-key="improve" placeholder="Non-conformités, fragilités, améliorations repérées…">' + esc(d.state.bilan.improve) + "</textarea></div>" +
      '<div class="field"><label>Ce qu’il me reste à vérifier</label><textarea class="textarea" data-action="bilan" data-key="verify" placeholder="Informations manquantes, personnes à interroger, documents à consulter…">' + esc(d.state.bilan.verify) + "</textarea></div>" +
      '<div class="field"><label>Mes deux ou trois propositions prioritaires</label><textarea class="textarea" data-action="bilan" data-key="proposals" placeholder="Actions concrètes, responsables et échéances…">' + esc(d.state.bilan.proposals) + "</textarea></div></div>" +
      '<div><div class="card section-card" style="margin-bottom:14px"><div class="card-title">Synthèse express</div><div class="card-sub" style="margin-bottom:8px">Quelques chiffres à garder en tête.</div><div class="theme-row" style="grid-template-columns:1fr auto"><span class="theme-name">Indice qualité</span><b>' + pct(qi.index) + '</b></div><div class="theme-row" style="grid-template-columns:1fr auto"><span class="theme-name">Avancement</span><b>' + pct(m.progress) + '</b></div><div class="theme-row" style="grid-template-columns:1fr auto"><span class="theme-name">Questions évaluées</span><b>' + m.evaluated + "/" + m.planned + '</b></div><div class="theme-row" style="grid-template-columns:1fr auto"><span class="theme-name">Points satisfaits</span><b style="color:var(--green)">' + pct(m.conformity) + '</b></div><div class="theme-row" style="grid-template-columns:1fr auto"><span class="theme-name">Non-conformités</span><b style="color:var(--red)">' + m.nc + '</b></div><div class="theme-row" style="grid-template-columns:1fr auto"><span class="theme-name">Objectifs SMART</span><b>' + o.count + '</b></div></div>' +
      '<div class="card section-card" style="margin-bottom:14px"><div class="card-title">Composantes de l’indice</div><div class="small muted" style="margin:4px 0 6px">Chaque composante ne compte que si elle est renseignée.</div>' + components + "</div>" +
      '<div class="card section-card"><div class="card-title">Pour un bilan utile</div><div class="small" style="margin-top:7px;line-height:1.8">✓ Appuyez chaque constat sur un exemple précis.<br>✓ Distinguez ce qui est observé de ce qui reste à vérifier.<br>✓ Reliez vos propositions aux non-conformités et aux risques.<br>✓ Gardez deux ou trois priorités, pas une liste trop longue.</div><button class="secondary" style="margin-top:10px" data-action="export-report">' + icon("download", 14) + "Exporter le rapport HTML</button></div></div></div></div>";
  }

  /* ---------------------------------------------------------------- guide */
  function guide(view) {
    const s = RP.DATA.scales;
    return '<div class="page">' + pageHead("Guide & échelles", "Mode d’emploi, échelles de cotation et référentiels du classeur", '<button class="secondary" data-action="open-modal" data-modal="shortcuts">' + icon("message", 14) + 'Raccourcis</button><button class="primary" data-action="nav" data-page="diagnostic">Continuer le diagnostic</button>') +
      '<div class="two-col wide-left"><div class="card section-card"><div class="card-title">Chercher une preuve</div><div class="card-sub" style="margin-bottom:7px">Observation, entretien précis ou document accessible.</div><div class="small" style="line-height:1.8">✓ Une preuve peut être une observation, un entretien précis ou un document. Précisez si la pratique est écrite, habituelle ou observée ponctuellement.<br>✓ Si vous ne trouvez pas l’information, laissez « Non évalué » et demandez à votre tuteur qui pourrait vous aider.<br>✓ Une PME non certifiée peut déjà appliquer des pratiques proches de celles attendues par les référentiels. Les rapprochements servent à les reconnaître.</div></div>' +
      '<div class="card section-card"><div class="card-title">Les étapes du diagnostic</div><div class="small muted" style="margin:5px 0 7px">D’après la feuille Consignes du classeur.</div>' + ["Choisissez un périmètre avec votre enseignant. Il comprend 50 questions : 25 communes et 25 dans le thème spécifique.", "Les questions du périmètre choisi restent en couleur ; les autres sont grisées. Lisez la question et les pistes pour trouver l’information.", "Observez une situation, interrogez une personne ou consultez un document accessible. Notez un exemple précis.", "Choisissez un statut : il apparaît dans la synthèse. Renseignez le constat pour documenter votre réponse ou justifier une exclusion.", "Dans « Plan d’actions », proposez deux ou trois améliorations réalistes avec un responsable et une échéance."].map((step, i) => '<div class="row" style="align-items:flex-start;padding:5px 0"><span class="rank-no" style="flex:0 0 24px;width:24px;padding:2px 0">' + (i + 1) + '</span><span class="small">' + esc(step) + "</span></div>").join("") + "</div></div>" +
      '<div class="card section-card" style="margin-bottom:14px"><div class="card-title">Échelles de cotation</div><div class="card-sub">Les libellés et définitions sont repris du classeur.</div>' +
      '<div class="grid2" style="margin-top:10px"><div><div class="kicker" style="margin-bottom:4px">Fréquence</div><table class="table">' + s.frequencies.rows.map((r) => '<tr><td style="width:30px"><b>' + r[0] + "</b></td><td><b>" + esc(r[1]) + '</b><div class="risk-sub">' + esc(r[2]) + "</div></td></tr>").join("") + "</table></div>" +
      '<div><div class="kicker" style="margin-bottom:4px">Gravité</div><table class="table">' + s.gravities.rows.map((r) => '<tr><td style="width:30px"><b>' + r[0] + "</b></td><td><b>" + esc(r[1]) + '</b><div class="risk-sub">' + esc(r[2]) + "</div></td></tr>").join("") + "</table></div></div>" +
      '<div style="margin-top:12px"><div class="kicker" style="margin-bottom:4px">Maîtrise</div><table class="table">' + s.control.rows.map((r) => '<tr><td style="width:30px"><b>' + r[0] + "</b></td><td><b>" + esc(r[1]) + '</b><div class="risk-sub">' + esc(r[2]) + "</div></td></tr>").join("") + "</table></div></div>" +
      '<div class="two-col"><div class="card section-card"><div class="card-title">Périmètres et référentiels</div><div class="card-sub" style="margin-bottom:6px">Le classeur active les questions selon quatre drapeaux.</div>' + RP.SCOPES.map((sc) => '<div class="theme-row" style="grid-template-columns:14px 100px 1fr 42px"><span class="theme-dot" style="background:' + sc.color + '"></span><span class="theme-name">' + esc(sc.key) + "</span><span class=\"small muted\">" + esc({ "ISO 9001": "Qualité du travail, besoins des clients et amélioration.", "ISO 14001": "Prise en compte des impacts sur l’environnement.", "ISO 45001": "Prévention des risques et santé-sécurité au travail.", "MASE": "Organisation et amélioration des pratiques SSE." }[sc.key]) + '</span><span class="theme-count">' + (Number(RP.ds().meta.scopes) & sc.bit ? "Actif" : "—") + "</span></div>").join("") + "</div>" +
      '<div class="card section-card"><div class="card-title">Objectifs de l’activité 2.3</div><div class="card-sub">Feuille masquée Feuil8, conservée pour ne rien perdre du document.</div><div class="small" style="line-height:1.9;margin-top:7px">✓ T.2.3.1. Identification des risques<br>✓ T.2.3.2. Conduite d’une veille relative à la réglementation et à la certification<br>✓ T.2.3.3. Identification des obligations légales<br>✓ T.2.3.4. Analyse, évaluation des risques et alertes éventuelles des dirigeants de la PME<br>✓ T.2.3.5. Proposition d’actions correctrices<br>✓ T.2.3.6. Mise en œuvre, diffusion et suivi des actions validées</div></div></div>' +
      '<div class="notice info" style="margin-top:14px">' + icon("info", 15) + "<div>Votre diagnostic porte sur les questions et les situations étudiées. Il ne permet pas d’affirmer que toute l’entreprise respecte une norme ou est certifiée.</div></div></div>";
  }

  /* ---------------------------------------------------------------- modals */
  function modalHTML(view) {
    const m = view.modal || {};
    const data = m.data || {};
    let title = ""; let sub = ""; let body = ""; let foot = ""; let wide = false; let form = ""; let save = "Enregistrer";
    if (m.type === "scope") {
      title = "Périmètre du diagnostic"; sub = "Choisissez les référentiels à suivre. Le nombre de questions actives change avec le périmètre.";
      body = '<form data-form="scope" id="modal-form"><div class="small muted" style="margin-bottom:10px">Le classeur active une question si son référentiel est coché. Avec les quatre périmètres, le diagnostic porte sur 125 questions.</div>' + RP.SCOPES.map((sc) => '<label class="checkline" style="padding:8px 10px;border:1px solid var(--border);border-radius:7px;margin-bottom:7px"><input type="checkbox" name="scope" value="' + sc.key + '"' + (Number(RP.ds().meta.scopes) & sc.bit ? " checked" : "") + '><span><b>' + sc.key + '</b><br><span class="small muted">' + esc({ "ISO 9001": "Qualité du travail, besoins des clients et amélioration.", "ISO 14001": "Prise en compte des impacts sur l’environnement.", "ISO 45001": "Prévention des risques et santé-sécurité au travail.", "MASE": "Organisation et amélioration des pratiques SSE." }[sc.key]) + "</span></span></label>").join("") + "</form>";
      foot = '<button class="secondary" data-action="close-modal">Annuler</button><button class="primary" data-action="submit-form" data-form="scope">Appliquer le périmètre</button>';
    } else if (m.type === "shortcuts") {
      title = "Raccourcis et navigation"; sub = "Tout se fait aussi à la souris ; ces raccourcis font gagner du temps.";
      body = '<div class="small" style="line-height:2">' + [["Ctrl+S", "Enregistrer le diagnostic en cours."], ["Ctrl+K", "Aller à la recherche globale."], ["Échap", "Fermer une fenêtre, un aperçu ou le panneau de recherche."], ["Entrée", "Ouvrir la recherche globale depuis le champ du bandeau."], ["Tab", "Passer au champ de saisie suivant."], ["?", "Ouvrir ce panneau d’aide."]].map(([k, v]) => '<div class="row" style="justify-content:space-between;border-bottom:1px solid #f0f3f7;padding:4px 0"><b>' + k + '</b><span class="muted">' + v + "</span></div>").join("") + "</div>";
      foot = '<button class="primary" data-action="close-modal">Fermer</button>';
    } else if (m.type === "guide-objectives") {
      title = "La méthode SMART"; sub = "Cinq critères pour rendre un objectif vérifiable.";
      body = '<div class="small" style="line-height:1.7"><p><b>S — Spécifique.</b> Un résultat précis, un périmètre et un public.</p><p><b>M — Mesurable.</b> Un indicateur, une valeur de départ et une cible.</p><p><b>A — Atteignable.</b> Les moyens sont prêts, les obstacles sont identifiés, la confiance est d’au moins 3/5.</p><p><b>R — Réaliste.</b> Des ressources, des personnes et un budget.</p><p><b>T — Temporel.</b> Une date de début et une échéance.</p><p class="muted">Un objectif incomplet reste en brouillon ; l’application montre les lettres manquantes.</p></div>';
      foot = '<button class="primary" data-action="close-modal">J’ai compris</button>';
    } else if (m.type === "risk") {
      const r = data; wide = true;
      title = r.id ? "Modifier le risque" : "Nouveau risque"; sub = "La criticité se calcule automatiquement à partir de la fréquence et des impacts.";
      body = '<form data-form="risk" id="modal-form"><input type="hidden" name="id" value="' + (r.id || "") + '">' +
        '<div class="field"><label>Intitulé du risque</label><input class="input" name="title" required value="' + esc(r.title) + '" placeholder="Ex. : dépendance à un client majeur"></div>' +
        '<div class="grid2"><div class="field"><label>Catégorie</label><select class="select" name="category">' + optionList(RP.CATEGORIES, r.category, "Choisir une catégorie") + '</select></div><div class="field"><label>Responsable</label><input class="input" name="owner" value="' + esc(r.owner) + '" placeholder="Nom ou fonction"></div></div>' +
        '<div class="field"><label>Situation observée</label><textarea class="textarea" name="situation" placeholder="Ce qui se passe aujourd’hui, avec un exemple concret…">' + esc(r.situation) + "</textarea></div>" +
        '<div class="field"><label>Scénario et conséquences</label><textarea class="textarea" name="scenario" placeholder="Ce qui pourrait arriver et les conséquences…">' + esc(r.scenario) + "</textarea></div>" +
        '<div class="grid3"><div class="field"><label>Fréquence (1 à 5)</label><select class="select" name="frequency">' + numberSelect(1, 5, r.frequency, freqLabels) + '</select></div><div class="field"><label>Maîtrise (0 à 5)</label><select class="select" name="control">' + numberSelect(0, 5, r.control, controlLabels) + '</select></div><div class="field"><label>Échéance</label><input class="input" name="deadline" value="' + esc(r.deadline) + '" placeholder="JJ/MM/AAAA ou 6 mois"></div></div>' +
        '<div class="kicker" style="margin:4px 0 6px">Impacts (0 à 5)</div><div class="grid3"><div class="field"><label>Social</label><select class="select" name="social">' + numberSelect(0, 5, r.social, impactLabels) + '</select></div><div class="field"><label>Économique</label><select class="select" name="economic">' + numberSelect(0, 5, r.economic, impactLabels) + '</select></div><div class="field"><label>Environnemental</label><select class="select" name="environmental">' + numberSelect(0, 5, r.environmental, impactLabels) + "</select></div></div>" +
        '<div class="field"><label>Mesures de maîtrise existantes</label><textarea class="textarea" name="controls_text" placeholder="Ce qui est déjà en place, son efficacité…">' + esc(r.controls_text) + "</textarea></div>" +
        '<div class="field"><label>Plan de prévention proposé</label><textarea class="textarea" name="plan" placeholder="Actions concrètes pour réduire le risque…">' + esc(r.plan) + "</textarea></div></form>";
      foot = '<button class="secondary" data-action="close-modal">Annuler</button><button class="primary" data-action="submit-form" data-form="risk">' + (r.id ? "Mettre à jour" : "Créer le risque") + "</button>";
    } else if (m.type === "drisk") {
      const r = data; wide = true;
      title = r.id ? "Modifier le risque DUERP" : "Nouveau risque DUERP"; sub = "Fréquence d’exposition × gravité, puis criticité de 1 à 25.";
      const units = RP.ds().duerp.units.map((u) => ({ value: u.id, label: u.name }));
      body = '<form data-form="drisk" id="modal-form"><input type="hidden" name="id" value="' + (r.id || "") + '">' +
        '<div class="grid2"><div class="field"><label>Unité de travail</label><select class="select" name="unit_id">' + optionList(units, r.unit_id, "Choisir une unité") + '</select></div><div class="field"><label>Famille de risque</label><select class="select" name="family">' + optionList(RP.DUERP_FAMILIES, r.family, "Choisir une famille") + "</select></div></div>" +
        '<div class="field"><label>Intitulé du risque</label><input class="input" name="title" required value="' + esc(r.title) + '" placeholder="Ex. : manutention répétée des sacs"></div>' +
        '<div class="field"><label>Situation d’exposition</label><textarea class="textarea" name="situation" placeholder="Qui est exposé, comment et dans quelles conditions…">' + esc(r.situation) + "</textarea></div>" +
        '<div class="grid3"><div class="field"><label>Fréquence (1 à 5)</label><select class="select" name="frequency">' + numberSelect(1, 5, r.frequency, freqLabels) + '</select></div><div class="field"><label>Gravité (1 à 5)</label><select class="select" name="gravity">' + numberSelect(1, 5, r.gravity, gravLabels) + '</select></div><div class="field"><label>Impact différencié</label><select class="select" name="sex_impact">' + optionList(["Non différencié", "Surtout les femmes", "Surtout les hommes", "Tous concernés"], r.sex_impact) + "</select></div></div>" +
        '<div class="field"><label>Mesures existantes</label><textarea class="textarea" name="existing">' + esc(r.existing) + "</textarea></div>" +
        '<div class="field"><label>Prévention proposée</label><textarea class="textarea" name="prevention">' + esc(r.prevention) + "</textarea></div>" +
        '<div class="grid4"><div class="field"><label>Fréq. résiduelle</label><select class="select" name="residual_frequency">' + numberSelect(1, 5, r.residual_frequency, freqLabels) + '</select></div><div class="field"><label>Grav. résiduelle</label><select class="select" name="residual_gravity">' + numberSelect(1, 5, r.residual_gravity, gravLabels) + '</select></div><div class="field"><label>Responsable</label><input class="input" name="owner" value="' + esc(r.owner) + '"></div><div class="field"><label>Échéance</label><input class="input" name="deadline" value="' + esc(r.deadline) + '" placeholder="JJ/MM/AAAA"></div></div>' +
        '<div class="grid2"><div class="field"><label>Statut</label><select class="select" name="status">' + optionList(["À évaluer", "À traiter", "Action définie", "Maîtrisé", "Vérifié"], r.status) + '</select></div><div class="field"><label>Exposition C2P</label><label class="checkline" style="margin-top:8px"><input type="checkbox" name="c2p"' + (r.c2p ? " checked" : "") + ">Ce risque relève du compte professionnel de prévention</label></div></div></form>";
      foot = '<button class="secondary" data-action="close-modal">Annuler</button><button class="primary" data-action="submit-form" data-form="drisk">' + (r.id ? "Mettre à jour" : "Créer le risque") + "</button>";
    } else if (m.type === "action") {
      const a = data;
      title = a.id ? "Modifier l’action" : "Nouvelle action"; sub = "Une action relie une question du diagnostic à un responsable et à une échéance.";
      body = '<form data-form="action" id="modal-form"><input type="hidden" name="index" value="' + (a.index == null ? "" : a.index) + '">' +
        '<div class="field"><label>Question du diagnostic liée</label><select class="select" name="question">' + optionList(RP.DATA.questions.map((q) => ({ value: q.code, label: q.code + " — " + q.question.replace(/^Q\d+ — /, "").slice(0, 90) })), a.question, "Aucune question liée") + "</select></div>" +
        '<div class="field"><label>Action proposée</label><textarea class="textarea" name="text" placeholder="Décrivez une amélioration réaliste…">' + esc(a.text) + "</textarea></div>" +
        '<div class="grid3"><div class="field"><label>Responsable</label><input class="input" name="owner" value="' + esc(a.owner) + '"></div><div class="field"><label>Échéance</label><input class="input" name="deadline" value="' + esc(a.deadline) + '" placeholder="JJ/MM/AAAA"></div><div class="field"><label>Avancement</label><select class="select" name="progress">' + optionList(RP.ACTION_STATUSES, a.progress) + "</select></div></div></form>";
      foot = '<button class="secondary" data-action="close-modal">Annuler</button><button class="primary" data-action="submit-form" data-form="action">Enregistrer</button>';
    } else if (m.type === "daction") {
      const a = data;
      title = a.id ? "Modifier l’action de prévention" : "Nouvelle action de prévention"; sub = "Mesure, conditions d’exécution, indicateur et ressources.";
      const risks = RP.ds().duerp.risks.map((r) => ({ value: r.id, label: RP.duerpRiskRef(RP.dossier(), r.id) + " — " + r.title.slice(0, 70) }));
      body = '<form data-form="daction" id="modal-form"><input type="hidden" name="id" value="' + (a.id || "") + '">' +
        '<div class="field"><label>Risque concerné</label><select class="select" name="risk_id">' + optionList(risks, a.risk_id, "Choisir un risque") + "</select></div>" +
        '<div class="field"><label>Mesure de prévention</label><textarea class="textarea" name="measure">' + esc(a.measure) + "</textarea></div>" +
        '<div class="grid3"><div class="field"><label>Type</label><select class="select" name="kind">' + optionList(["Prévention", "Protection", "Formation", "Organisation", "Technique"], a.kind) + '</select></div><div class="field"><label>Responsable</label><input class="input" name="owner" value="' + esc(a.owner) + '"></div><div class="field"><label>Échéance</label><input class="input" name="deadline" value="' + esc(a.deadline) + '" placeholder="JJ/MM/AAAA"></div></div>' +
        '<div class="grid3"><div class="field"><label>Budget</label><input class="input" name="budget" value="' + esc(a.budget) + '" placeholder="Ex. : 1 200 €"></div><div class="field"><label>Indicateur</label><input class="input" name="indicator" value="' + esc(a.indicator) + '"></div><div class="field"><label>Statut</label><select class="select" name="status">' + optionList(["À faire", "En cours", "Réalisée", "Abandonnée"], a.status) + "</select></div></div>" +
        '<div class="field"><label>Conditions d’exécution</label><textarea class="textarea" name="conditions">' + esc(a.conditions) + "</textarea></div>" +
        '<div class="field"><label>Ressources</label><textarea class="textarea" name="resources">' + esc(a.resources) + "</textarea></div></form>";
      foot = '<button class="secondary" data-action="close-modal">Annuler</button><button class="primary" data-action="submit-form" data-form="daction">Enregistrer</button>';
    } else if (m.type === "objective") {
      const o = data; wide = true;
      title = o.id ? "Modifier l’objectif SMART" : "Nouvel objectif SMART"; sub = "Les cinq critères restent visibles dans la fiche ; ils se calculent à partir des champs.";
      body = '<form data-form="objective" id="modal-form"><input type="hidden" name="id" value="' + (o.id || "") + '">' +
        '<div class="grid2"><div class="field"><label>Intitulé de l’objectif</label><input class="input" name="title" required value="' + esc(o.title) + '"></div><div class="field"><label>Responsable</label><input class="input" name="owner" value="' + esc(o.owner) + '"></div></div>' +
        '<div class="grid3"><div class="field"><label>Priorité</label><select class="select" name="priority">' + optionList(["Haute", "Moyenne", "Basse"], o.priority) + '</select></div><div class="field"><label>Statut</label><select class="select" name="status">' + optionList(["Brouillon", "En cours", "Atteint", "Abandonné"], o.status) + '</select></div><div class="field"><label>Avancement manuel (%)</label><input class="input" type="number" min="0" max="100" name="manual_progress" value="' + Number(o.manual_progress || 0) + '"></div></div>' +
        '<div class="divider"></div><div class="kicker">S — Spécifique</div><div class="field"><label>Résultat attendu</label><textarea class="textarea" name="s_result" style="min-height:58px">' + esc(o.s.result) + '</textarea></div><div class="grid2"><div class="field"><label>Périmètre</label><input class="input" name="s_scope" value="' + esc(o.s.scope) + '"></div><div class="field"><label>Public concerné</label><input class="input" name="s_audience" value="' + esc(o.s.audience) + '"></div></div>' +
        '<div class="divider"></div><div class="kicker">M — Mesurable</div><div class="grid3"><div class="field"><label>Indicateur</label><input class="input" name="m_indicator" value="' + esc(o.m.indicator) + '"></div><div class="field"><label>Unité</label><input class="input" name="m_unit" value="' + esc(o.m.unit) + '"></div><div class="field"><label>Fréquence de mesure</label><select class="select" name="m_frequency">' + optionList(["Mensuelle", "Trimestrielle", "Semestrielle", "Annuelle"], o.m.frequency) + '</select></div></div><div class="grid3"><div class="field"><label>Valeur de départ</label><input class="input" name="m_baseline" value="' + esc(o.m.baseline) + '"></div><div class="field"><label>Cible</label><input class="input" name="m_target" value="' + esc(o.m.target) + '"></div><div class="field"><label>Valeur actuelle</label><input class="input" name="m_current" value="' + esc(o.m.current) + '"></div></div>' +
        '<div class="divider"></div><div class="kicker">A — Atteignable</div><div class="field"><label>Obstacles et parade</label><textarea class="textarea" name="a_obstacles" style="min-height:58px">' + esc(o.a.obstacles) + '</textarea></div><div class="grid3"><div class="field"><label>Confiance (1 à 5)</label><input class="input" type="number" min="1" max="5" name="a_confidence" value="' + Number(o.a.confidence || 3) + '"></div><div class="field"><label class="checkline" style="margin-top:18px"><input type="checkbox" name="a_means"' + (o.a.means_ready ? " checked" : "") + '>Moyens prêts</label></div><div class="field"><label class="checkline" style="margin-top:18px"><input type="checkbox" name="a_before"' + (o.a.done_before ? " checked" : "") + '>Déjà fait ailleurs</label></div></div>' +
        '<div class="divider"></div><div class="kicker">R — Réaliste</div><div class="field"><label>Ressources</label><textarea class="textarea" name="r_resources" style="min-height:52px">' + esc(o.r.resources) + '</textarea></div><div class="grid3"><div class="field"><label>Personnes</label><input class="input" name="r_people" value="' + esc(o.r.people) + '"></div><div class="field"><label>Budget</label><input class="input" name="r_budget" value="' + esc(o.r.budget) + '"></div><div class="field"><label>Temps</label><input class="input" name="r_time" value="' + esc(o.r.time) + '"></div></div>' +
        '<div class="divider"></div><div class="kicker">T — Temporel</div><div class="grid3"><div class="field"><label>Début</label><input class="input" name="t_start" value="' + esc(o.t.start) + '" placeholder="JJ/MM/AAAA"></div><div class="field"><label>Échéance</label><input class="input" name="t_deadline" value="' + esc(o.t.deadline) + '" placeholder="JJ/MM/AAAA"></div><div class="field"><label>Notes</label><input class="input" name="notes" value="' + esc(o.notes) + '"></div></div></form>';
      foot = '<button class="secondary" data-action="close-modal">Annuler</button><button class="primary" data-action="submit-form" data-form="objective">' + (o.id ? "Mettre à jour" : "Créer l’objectif") + "</button>";
    } else if (m.type === "new-diagnostic") {
      const src = m.source || RP.dossier();
      title = "Nouveau diagnostic daté"; sub = "Le diagnostic actuel n’est jamais écrasé : il reste dans l’historique de l’entité.";
      body = '<form data-form="new-diagnostic" id="modal-form"><input type="hidden" name="source" value="' + esc(src.id) + '"><div class="field"><label>Libellé du diagnostic</label><input class="input" name="label" value="Diagnostic ' + new Date().getFullYear() + '" required></div><div class="field"><label>Date</label><input class="input" type="date" name="date" value="' + RP.todayISO() + '"></div><div class="small muted" style="margin-bottom:8px">Ce qui est repris du diagnostic actuel :</div><label class="checkline"><input type="checkbox" name="copy_objectives" checked>Les objectifs encore en cours</label><label class="checkline" style="margin-top:6px"><input type="checkbox" name="copy_risks">Les risques du registre</label><label class="checkline" style="margin-top:6px"><input type="checkbox" name="copy_duerp">Le DUERP complet</label><div class="notice info" style="margin-top:12px">' + icon("info", 14) + "<div>Le diagnostic démarre vierge pour l’audit qualité : 125 questions à évaluer. Les objectifs repris gardent leur historique.</div></div></form>";
      foot = '<button class="secondary" data-action="close-modal">Annuler</button><button class="primary" data-action="submit-form" data-form="new-diagnostic">Créer le diagnostic</button>';
    } else if (m.type === "new-dossier") {
      title = "Nouvelle entité"; sub = "Créez une entreprise, une entité, un client ou un dossier fictif.";
      body = '<form data-form="new-dossier" id="modal-form"><div class="field"><label>Nom</label><input class="input" name="name" required placeholder="Ex. : Boulangerie Martin"></div><div class="grid2"><div class="field"><label>Type</label><select class="select" name="kind">' + optionList([{ value: "entreprise", label: "Entreprise" }, { value: "entite", label: "Entité / site" }, { value: "client", label: "Client / mission" }, { value: "formation", label: "Dossier fictif" }], "entreprise") + '</select></div><div class="field"><label>Code dossier</label><input class="input" name="code" placeholder="DOS-005"></div></div><div class="grid2"><div class="field"><label>Client</label><input class="input" name="client"></div><div class="field"><label>Entité / site</label><input class="input" name="entity"></div></div><div class="grid2"><div class="field"><label>Secteur</label><input class="input" name="sector" placeholder="Ex. : Boulangerie-pâtisserie"></div><div class="field"><label>Effectif</label><input class="input" type="number" name="effectif" min="0" value="0"></div></div><div class="grid2"><div class="field"><label>Site</label><input class="input" name="site" placeholder="Ville"></div><div class="field"><label>Responsable</label><input class="input" name="owner"></div></div><div class="field"><label>Point de départ</label><select class="select" name="seed"><option value="empty">Diagnostic vierge</option><option value="demo">Reprendre le contenu de démonstration</option></select></div></form>';
      foot = '<button class="secondary" data-action="close-modal">Annuler</button><button class="primary" data-action="submit-form" data-form="new-dossier">Créer l’entité</button>';
    } else if (m.type === "new-unit") {
      title = "Nouvelle unité de travail"; sub = "L’inventaire du DUERP doit couvrir chaque unité de travail.";
      body = '<form data-form="new-unit" id="modal-form"><div class="field"><label>Nom de l’unité</label><input class="input" name="name" required placeholder="Ex. : Atelier, boutique, livraison…"></div><div class="grid2"><div class="field"><label>Effectif</label><input class="input" type="number" min="0" name="effectif" value="0"></div><div class="field"><label>Lieux</label><input class="input" name="locations" placeholder="Atelier, chambre froide…"></div></div><div class="field"><label>Activités</label><textarea class="textarea" name="activities" placeholder="Ce qui est réalisé dans cette unité…"></textarea></div></form>';
      foot = '<button class="secondary" data-action="close-modal">Annuler</button><button class="primary" data-action="submit-form" data-form="new-unit">Créer l’unité</button>';
    } else if (m.type === "import") {
      title = "Ouvrir une copie"; sub = "Choisissez votre sauvegarde Risk Plus dans Fichiers ou dans Téléchargements.";
      body = '<form data-form="import" id="modal-form"><div class="field"><label for="risk-copy-file">Fichier de sauvegarde</label><input id="risk-copy-file" class="input" type="file" accept=".json,application/json" data-action="import-file"></div><details><summary>Coller le contenu de la copie</summary><div class="field"><label for="risk-copy-json">Contenu JSON</label><textarea id="risk-copy-json" class="textarea" name="json" style="min-height:180px;font-family:ui-monospace,Consolas,monospace;font-size:11px"></textarea></div></details><div class="notice info">' + icon("info", 14) + "<div>La copie remplace les dossiers actuellement ouverts. Enregistrez d’abord une copie si vous souhaitez les conserver.</div></div></form>";
      foot = '<button class="secondary" data-action="close-modal">Annuler</button><button class="primary" data-action="submit-form" data-form="import">Ouvrir la copie</button>';
    } else if (m.type === "search") {
      title = "Résultats de recherche"; sub = "Dossiers, risques et questions qui correspondent à « " + esc(m.query || "") + " ».";
      const groups = m.groups || [];
      body = groups.length ? groups.map((g) => '<div style="margin-bottom:10px"><div class="kicker" style="margin-bottom:4px">' + esc(g.label) + "</div>" + g.items.map((item) => '<button class="sr-item" style="border-bottom:1px solid #f0f3f7;border-radius:0" data-action="search-open" data-target="' + esc(item.action) + '">' + esc(item.title) + "<small>" + esc(item.sub) + "</small></button>").join("") + "</div>").join("") : '<div class="empty">Aucun résultat.</div>';
      foot = '<button class="primary" data-action="close-modal">Fermer</button>';
    } else {
      title = "Risk Plus"; body = '<div class="empty">Panneau inconnu.</div>'; foot = '<button class="primary" data-action="close-modal">Fermer</button>';
    }
    return '<div class="modal-back" data-action="modal-back"><div class="modal' + (wide ? " wide" : "") + '" role="dialog" aria-modal="true"><div class="modal-head"><div><div class="modal-title">' + esc(title) + '</div><div class="modal-sub">' + sub + '</div></div><button class="modal-close" data-action="close-modal" aria-label="Fermer">' + icon("x", 15) + '</button></div><div class="modal-body">' + body + '</div><div class="modal-foot">' + foot + "</div></div></div>";
  }

  /* ---------------------------------------------------------------- page dispatch */
  const RENDERERS = { dashboard, diagnostic, risks, priority, matrix, actions, duerp, objectives, dossiers, bilan, guide };
  function renderPage(view) { return (RENDERERS[view.page] || dashboard)(view); }

  window.UI = {
    render: function (view) {
      const content = renderPage(view);
      return topbar(view) + tabbar(view) + '<div class="shell">' + sidebar(view) + '<main class="main" id="main">' + content + "</main></div>" + (view.modal ? modalHTML(view) : "") + toastHTML(view.toast);
    },
    icon, esc, pct, num, levelBadge, scorePill, statusBadge, progressBar, optionList, numberSelect,
    freqLabels, gravLabels, controlLabels, impactLabels, modalHTML, renderPage,
  };
})();
