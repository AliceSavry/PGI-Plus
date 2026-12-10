/* Risk Plus — shared data, workbook rules and persistence for the browser edition. */
(function () {
  "use strict";

  const DATA = window.RISK_DATA;
  const STORAGE = "riskplus.web.v2";
  const STATUSES = DATA.lists.question_statuses.values.slice();
  const ACTION_STATUSES = DATA.lists.action_statuses.values.slice();
  const SCOPES = [
    { key: "ISO 9001", bit: 1, color: "#2563eb", soft: "#eff6ff" },
    { key: "ISO 14001", bit: 2, color: "#059669", soft: "#ecfdf5" },
    { key: "ISO 45001", bit: 4, color: "#d97706", soft: "#fffbeb" },
    { key: "MASE", bit: 8, color: "#7c3aed", soft: "#f5f3ff" },
  ];
  const THEMES = ["Tronc commun", "Qualité", "Environnement", "Santé et sécurité", "Organisation SSE"];
  const THEME_INFO = {
    "Tronc commun": { color: "#475569", soft: "#f1f5f9" },
    "Qualité": { color: "#2563eb", soft: "#eff6ff" },
    "Environnement": { color: "#059669", soft: "#ecfdf5" },
    "Santé et sécurité": { color: "#d97706", soft: "#fffbeb" },
    "Organisation SSE": { color: "#7c3aed", soft: "#f5f3ff" },
  };
  const STATUS_INFO = {
    "Conforme": { fg: "#15803d", bg: "#dcfce7", cls: "green", left: "conforme" },
    "NC mineure": { fg: "#b45309", bg: "#ffedd5", cls: "amber", left: "nc-mineure" },
    "NC majeure": { fg: "#b91c1c", bg: "#fee2e2", cls: "red", left: "nc-majeure" },
    "Amélioration": { fg: "#0369a1", bg: "#e0f2fe", cls: "blue", left: "amelioration" },
    "Non évalué": { fg: "#64748b", bg: "#f1f5f9", cls: "grey", left: "non-evalue" },
    "Non applicable": { fg: "#475569", bg: "#e2e8f0", cls: "grey", left: "non-applicable" },
  };
  const LEVEL_STYLE = {
    "Critique": { cls: "red", bar: "#b91c1c", rank: 4, soft: "#fee2e2" },
    "Majeur": { cls: "amber", bar: "#ea580c", rank: 3, soft: "#ffedd5" },
    "Important": { cls: "amber", bar: "#eab308", rank: 2, soft: "#fef9c3" },
    "Faible": { cls: "green", bar: "#84cc16", rank: 1, soft: "#ecfccb" },
    "Mineur": { cls: "green", bar: "#10b981", rank: 0, soft: "#d1fae5" },
    "Non coté": { cls: "grey", bar: "#94a3b8", rank: 0, soft: "#f1f5f9" },
  };
  const DUERP_BANDS = DATA.legal.severity_bands;
  const CRITICALITY_BANDS = DATA.scales.criticality_bands.rows;
  const CATEGORIES = DATA.scales.categories.rows;
  const DUERP_FAMILIES = [
    "Risques de chute (hauteur, plain-pied)", "Équipements de travail et machines",
    "Risques routiers et déplacements", "Risques chimiques et produits dangereux",
    "Risques biologiques", "Risques électriques", "Incendie et explosion",
    "Bruit et vibrations", "Ambiances thermiques et éclairage",
    "Ergonomie, manutention et TMS", "Risques psychosociaux",
    "Organisation et charge de travail", "Travail sur écran",
    "Risques liés aux tiers et à la violence", "Télétravail", "Autres risques spécifiques",
  ];

  const clone = (value) => JSON.parse(JSON.stringify(value));

  function todayFR() {
    const d = new Date();
    return String(d.getDate()).padStart(2, "0") + "/" + String(d.getMonth() + 1).padStart(2, "0") + "/" + d.getFullYear();
  }
  function todayISO() {
    const d = new Date();
    return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
  }
  function parseFR(text) {
    if (!text) return null;
    const m = String(text).trim().match(/^(\d{1,2})[\/.-](\d{1,2})[\/.-](\d{4})$/);
    if (m) return new Date(Number(m[3]), Number(m[2]) - 1, Number(m[1]));
    const iso = String(text).trim().match(/^(\d{4})-(\d{2})-(\d{2})$/);
    if (iso) return new Date(Number(iso[1]), Number(iso[2]) - 1, Number(iso[3]));
    return null;
  }
  function frDate(iso) {
    if (!iso) return "";
    const m = String(iso).match(/^(\d{4})-(\d{2})-(\d{2})/);
    return m ? m[3] + "/" + m[2] + "/" + m[1] : iso;
  }
  function pct(value) { return value === null || value === undefined ? "—" : Math.round(value * 100) + " %"; }
  function number(value) { return Number(value || 0).toLocaleString("fr-FR"); }
  function cloneSeed() {
    const seed = clone(DATA.workspace);
    return normalizeWorkspace(seed);
  }
  function load() {
    try {
      const raw = localStorage.getItem(STORAGE);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && Array.isArray(parsed.dossiers) && parsed.dossiers.length) return normalizeWorkspace(parsed);
      }
    } catch (error) {
      console.warn("Risk Plus: sauvegarde locale illisible", error);
    }
    return cloneSeed();
  }
  let state = load();
  let lastSaved = null;

  function normalizeWorkspace(ws) {
    ws.version = 1;
    if (!Array.isArray(ws.dossiers)) ws.dossiers = [];
    ws.dossiers.forEach(normalizeDossier);
    if (!ws.dossiers.some((d) => d.id === ws.active)) ws.active = ws.dossiers[0] ? ws.dossiers[0].id : null;
    return ws;
  }
  function normalizeDossier(d) {
    if (!d.state) d.state = {};
    const s = d.state;
    s.version = 1;
    s.meta = Object.assign({
      entreprise: d.name || "", activite: d.sector || "", etudiant: d.owner || "",
      date: d.created || todayFR(), scopes: 15, include_examples: true, effectif: d.effectif || 0,
      site: d.site || "", siret: "", client: d.client || "",
    }, s.meta || {});
    s.meta.scopes = Number(s.meta.scopes == null ? 15 : s.meta.scopes);
    s.audit = Array.isArray(s.audit) ? s.audit : [];
    while (s.audit.length < DATA.questions.length) s.audit.push({ status: "Non évalué", finding: "" });
    s.audit = s.audit.slice(0, DATA.questions.length).map((entry) => ({
      status: STATUSES.includes(entry && entry.status) ? entry.status : "Non évalué",
      finding: String((entry && entry.finding) || ""),
    }));
    s.bilan = Object.assign({ works: "", improve: "", verify: "", proposals: "" }, s.bilan || {});
    s.risks = Array.isArray(s.risks) ? s.risks : [];
    s.risks.forEach((r) => {
      r.id = Number(r.id || 0);
      r.frequency = r.frequency == null ? null : Number(r.frequency);
      r.social = r.social == null ? null : Number(r.social);
      r.economic = r.economic == null ? null : Number(r.economic);
      r.environmental = r.environmental == null ? null : Number(r.environmental);
      r.control = r.control == null ? null : Number(r.control);
      ["title", "category", "situation", "scenario", "controls_text", "plan", "owner", "deadline"].forEach((k) => { r[k] = String(r[k] || ""); });
    });
    s.next_risk_id = Math.max(Number(s.next_risk_id || 0), ...s.risks.map((r) => r.id + 1), 1);
    s.actions = Array.isArray(s.actions) ? s.actions : [];
    while (s.actions.length < 3) s.actions.push({ question: null, text: "", owner: "", deadline: "", progress: "À faire" });
    s.actions.forEach((a) => {
      a.question = a.question == null ? null : String(a.question);
      a.text = String(a.text || ""); a.owner = String(a.owner || ""); a.deadline = String(a.deadline || "");
      a.progress = ACTION_STATUSES.includes(a.progress) ? a.progress : "À faire";
    });
    s.duerp = normalizeDuerp(s.duerp, s);
    s.objectives = Array.isArray(s.objectives) ? s.objectives : [];
    s.objectives.forEach((o, i) => normalizeObjective(o, i + 1));
    return d;
  }
  function normalizeDuerp(raw, parent) {
    const base = raw && typeof raw === "object" ? raw : {};
    base.version = 1;
    base.method = String(base.method || "Fréquence d'exposition × gravité (1 à 5), puis criticité de 1 à 25.");
    base.pilot = String(base.pilot || "");
    base.last_update = String(base.last_update || "");
    base.update_reason = String(base.update_reason || "");
    base.units = Array.isArray(base.units) ? base.units : [];
    base.units.forEach((u) => {
      u.id = Number(u.id || 0); u.name = String(u.name || "Unité"); u.effectif = Number(u.effectif || 0);
      u.activities = String(u.activities || ""); u.locations = String(u.locations || "");
    });
    base.next_unit_id = Math.max(Number(base.next_unit_id || 0), ...base.units.map((u) => u.id + 1), 1);
    base.risks = Array.isArray(base.risks) ? base.risks : [];
    base.risks.forEach((r) => {
      r.id = Number(r.id || 0); r.unit_id = Number(r.unit_id || (base.units[0] ? base.units[0].id : 0));
      ["family", "title", "situation", "sex_impact", "existing", "prevention", "owner", "deadline", "status"].forEach((k) => { r[k] = String(r[k] || ""); });
      ["frequency", "gravity", "residual_frequency", "residual_gravity"].forEach((k) => { r[k] = r[k] == null ? null : Number(r[k]); });
      r.c2p = Boolean(r.c2p);
      if (!r.status) r.status = "À évaluer";
    });
    base.next_risk_id = Math.max(Number(base.next_risk_id || 0), ...base.risks.map((r) => r.id + 1), 1);
    base.actions = Array.isArray(base.actions) ? base.actions : [];
    base.actions.forEach((a) => {
      a.id = Number(a.id || 0); a.risk_id = Number(a.risk_id || 0);
      ["measure", "kind", "owner", "deadline", "budget", "indicator", "status", "conditions", "resources"].forEach((k) => { a[k] = String(a[k] || ""); });
      if (!a.status) a.status = "À faire";
    });
    base.next_action_id = Math.max(Number(base.next_action_id || 0), ...base.actions.map((a) => a.id + 1), 1);
    base.participation = Object.assign({ workers_done: false, workers_date: "", workers_method: "", workers_people: "" }, base.participation || {});
    base.cse = Object.assign({ exists: false, consulted: false, date: "", notes: "" }, base.cse || {});
    base.spst = Object.assign({ name: "", transmitted: false, date: "", notes: "" }, base.spst || {});
    base.access = Object.assign({ poster: false, location: "", digital: false, notes: "" }, base.access || {});
    base.c2p = Object.assign({ exposed: 0, proportion: "", notes: "" }, base.c2p || {});
    base.sex_method = String(base.sex_method || "");
    base.principles = base.principles && typeof base.principles === "object" ? base.principles : {};
    DATA.legal.principles.forEach((p) => {
      if (!base.principles[p.key]) base.principles[p.key] = { status: "Non examiné", note: "" };
    });
    base.versions = Array.isArray(base.versions) ? base.versions : [];
    base.updates = Array.isArray(base.updates) ? base.updates : [];
    base.deposit = Object.assign({ status: "En attente du portail", date: "", reference: "" }, base.deposit || {});
    return base;
  }
  function normalizeObjective(o, fallbackId) {
    o.id = Number(o.id || fallbackId);
    o.title = String(o.title || "Objectif");
    o.created = String(o.created || todayFR());
    o.owner = String(o.owner || "");
    o.priority = String(o.priority || "Moyenne");
    o.status = ["Brouillon", "En cours", "Atteint", "Abandonné"].includes(o.status) ? o.status : "Brouillon";
    o.manual_progress = Math.max(0, Math.min(100, Number(o.manual_progress || 0)));
    o.notes = String(o.notes || "");
    o.s = Object.assign({ result: "", scope: "", audience: "", single: false }, o.s || {});
    o.m = Object.assign({ indicator: "", unit: "", baseline: "", target: "", current: "", source: "", frequency: "Mensuelle" }, o.m || {});
    o.a = Object.assign({ obstacles: "", confidence: 3, done_before: false, means_ready: false, milestones: [] }, o.a || {});
    o.r = Object.assign({ resources: "", people: "", budget: "", time: "", confirmed: false }, o.r || {});
    o.t = Object.assign({ start: o.created, deadline: "" }, o.t || {});
    o.reviews = Array.isArray(o.reviews) ? o.reviews : [];
    return o;
  }
  function save(workspace = state) {
    try {
      localStorage.setItem(STORAGE, JSON.stringify(workspace));
      lastSaved = new Date();
      return true;
    } catch (error) {
      console.warn("Risk Plus: sauvegarde impossible", error);
      return false;
    }
  }
  function resetDemo() { state = cloneSeed(); save(); return state; }
  function importWorkspace(text) {
    const parsed = JSON.parse(text);
    if (!parsed || !Array.isArray(parsed.dossiers) || !parsed.dossiers.length) throw new Error("Ce fichier ne contient pas de dossiers Risk Plus.");
    const restored = normalizeWorkspace(parsed);
    if (!save(restored)) throw new Error("Le stockage sur cet appareil est indisponible ou plein.");
    state = restored;
    return state;
  }
  function exportText() { return JSON.stringify(state, null, 1); }

  function dossier() { return state.dossiers.find((d) => d.id === state.active) || state.dossiers[0]; }
  function ds() { return dossier().state; }
  function activeScopes() { return SCOPES.filter((s) => (Number(ds().meta.scopes) & s.bit) !== 0); }
  function scopeSummary() {
    const active = activeScopes();
    if (!active.length) return "Aucun périmètre";
    if (active.length === 1) return active[0].key;
    return active.length + " périmètres · " + active[0].key + " +" + (active.length - 1);
  }
  function isActive(q) {
    const scopes = Number(ds().meta.scopes);
    if (!scopes) return false;
    return SCOPES.some((s) => (scopes & s.bit) && q.frameworks.includes(s.key));
  }
  function validStatus(status) { return STATUSES.includes(status); }
  function documented(entry) { return validStatus(entry.status) && entry.status !== "Non évalué" && String(entry.finding || "").trim().length > 0; }
  function evaluated(entry) { return validStatus(entry.status) && entry.status !== "Non évalué" && entry.status !== "Non applicable"; }
  function docState(entry) {
    if (!entry || entry.status === "Non évalué" || !entry.status) return { label: "À évaluer", cls: "grey" };
    if (!validStatus(entry.status)) return { label: "Statut invalide", cls: "red" };
    if (String(entry.finding || "").trim()) return { label: "Documenté", cls: "green" };
    if (entry.status === "Non applicable") return { label: "Justifier l’exclusion", cls: "red" };
    return { label: "Ajouter un constat", cls: "amber" };
  }

  function metrics(d) {
    const s = d.state;
    const scopes = Number(s.meta.scopes);
    const counts = {}; STATUSES.forEach((st) => { counts[st] = 0; });
    const themes = THEMES.map((t) => ({ theme: t, planned: 0, documented: 0, na: 0, evaluated: 0, conform: 0, improvement: 0, ncMinor: 0, ncMajor: 0 }));
    let planned = 0, documentedN = 0, naN = 0, evaluatedN = 0;
    DATA.questions.forEach((q, i) => {
      const active = SCOPES.some((sc) => (scopes & sc.bit) && q.frameworks.includes(sc.key));
      if (!active) return;
      planned += 1;
      const entry = s.audit[i] || { status: "Non évalué", finding: "" };
      const isDoc = documented(entry);
      const isEval = evaluated(entry);
      const isNa = entry.status === "Non applicable" && isDoc;
      if (isDoc) documentedN += 1;
      if (isNa) naN += 1;
      if (isEval) evaluatedN += 1;
      counts[entry.status] = (counts[entry.status] || 0) + 1;
      const t = themes.find((x) => x.theme === q.theme) || themes[0];
      t.planned += 1; t.documented += isDoc ? 1 : 0; t.evaluated += isEval ? 1 : 0; t.na += isNa ? 1 : 0;
      if (entry.status === "Conforme") t.conform += 1;
      if (entry.status === "Amélioration") t.improvement += 1;
      if (entry.status === "NC mineure") t.ncMinor += 1;
      if (entry.status === "NC majeure") t.ncMajor += 1;
    });
    themes.forEach((t) => {
      t.toComplete = Math.max(0, t.planned - t.documented);
      t.progress = t.planned - t.na > 0 ? t.evaluated / (t.planned - t.na) : null;
      t.docRate = t.planned ? t.documented / t.planned : null;
      t.lecture = t.planned === 0 ? "Non prévu pour ce périmètre" : (t.evaluated + t.na < t.planned ? "À poursuivre" : (t.documented < t.planned ? "Constats à compléter" : "Questions documentées"));
    });
    const frameworks = SCOPES.map((sc) => {
      const rows = DATA.questions.filter((q) => q.frameworks.includes(sc.key));
      const f = { key: sc.key, planned: 0, evaluated: 0, documented: 0, conform: 0, improvement: 0, ncMinor: 0, ncMajor: 0 };
      rows.forEach((q) => {
        const i = DATA.questions.indexOf(q); const entry = s.audit[i] || {};
        f.planned += 1;
        if (evaluated(entry)) f.evaluated += 1;
        if (documented(entry)) f.documented += 1;
        if (entry.status === "Conforme") f.conform += 1;
        if (entry.status === "Amélioration") f.improvement += 1;
        if (entry.status === "NC mineure") f.ncMinor += 1;
        if (entry.status === "NC majeure") f.ncMajor += 1;
      });
      f.progress = f.planned ? f.evaluated / f.planned : null;
      f.points = f.evaluated ? (f.conform + f.improvement) / f.evaluated : null;
      return f;
    });
    const notEvaluated = Math.max(0, planned - evaluatedN - naN);
    const denom = Math.max(0, planned - naN);
    return {
      planned, documented: documentedN, na: naN, evaluated: evaluatedN, notEvaluated,
      progress: denom ? evaluatedN / denom : null,
      conformity: evaluatedN ? (counts["Conforme"] + counts["Amélioration"]) / evaluatedN : null,
      points: evaluatedN ? (counts["Conforme"] + counts["Amélioration"]) / evaluatedN : null,
      counts, themes, frameworks,
      ncMinor: counts["NC mineure"], ncMajor: counts["NC majeure"],
      nc: counts["NC mineure"] + counts["NC majeure"],
      actionsProposed: s.actions.filter((a) => String(a.text || "").trim()).length,
      risksTotal: s.risks.length,
      priority: priorityIndices(s.risks, s.meta.include_examples !== false),
    };
  }

  function riskGravity(r) {
    const vals = [r.social, r.economic, r.environmental];
    if (vals.some((v) => v === null || v === undefined || v === "")) return null;
    const nums = vals.map(Number);
    if (nums.some((v) => v < 0 || v > 5)) return null;
    const max = Math.max(...nums);
    const high = nums.filter((v) => v >= 3).length;
    const bonus = max < 5 && high >= 2 ? 1 : 0;
    return Math.min(5, max + bonus);
  }
  function riskCriticality(r) {
    const g = riskGravity(r);
    if (r.frequency === null || r.frequency === undefined || r.frequency === "" || g === null) return null;
    return Number(r.frequency) * g;
  }
  function riskLevel(c) {
    if (c === null || c === undefined || c <= 0) return { label: "Non coté", ...LEVEL_STYLE["Non coté"], exact: false };
    const band = CRITICALITY_BANDS.find((b) => c >= b.min);
    if (!band) return { label: "Non coté", ...LEVEL_STYLE["Non coté"], exact: false };
    return { label: band.label, ...LEVEL_STYLE[band.label], exact: c >= band.min && c <= band.max };
  }
  function riskPriority(r) {
    const c = riskCriticality(r); const m = r.control;
    if (c === null || m === null) return null;
    return (c / 25) * ((5 - Number(m)) / 5);
  }
  function riskSortKey(r) {
    const g = riskGravity(r); const m = r.control;
    if (g === null || m === null) return 999;
    return 6 * Number(m) + 5 - g;
  }
  function isExample(r) { return String(r.title || "").startsWith("EX1 :") || String(r.title || "").startsWith("EX2 :"); }
  function riskAdmissible(r, includeExamples) {
    if (!String(r.title || "").trim()) return false;
    if (![1, 2, 3, 4, 5].includes(Number(r.frequency))) return false;
    if (![0, 1, 2, 3, 4, 5].includes(Number(r.control))) return false;
    const g = riskGravity(r);
    if (g === null || g < 0 || g > 5) return false;
    return includeExamples !== false || !isExample(r);
  }
  function priorityIndices(risks, includeExamples) {
    const candidates = [];
    risks.forEach((r, i) => { if (riskAdmissible(r, includeExamples)) candidates.push({ i, key: riskSortKey(r) }); });
    candidates.sort((a, b) => a.key - b.key || a.i - b.i);
    return candidates.slice(0, 12).map((x) => x.i);
  }
  function riskRank(d, riskId) {
    const pi = priorityIndices(d.state.risks, d.state.meta.include_examples !== false);
    for (let k = 0; k < pi.length; k++) if (d.state.risks[pi[k]].id === riskId) return k + 1;
    return null;
  }
  function riskRef(rank) { return "R" + String(rank).padStart(2, "0"); }

  function duerpScore(f, g) {
    if (f === null || f === undefined || f === "" || g === null || g === undefined || g === "") return null;
    const fn = Number(f), gn = Number(g);
    if (!(fn >= 1 && fn <= 5 && gn >= 1 && gn <= 5)) return null;
    return fn * gn;
  }
  function duerpLevel(score) {
    if (!score) return { label: "Non coté", fg: "#6F7F91", bg: "#F1F5F9", bar: "#94A3B8" };
    const band = DUERP_BANDS.find((b) => score >= b.min && score <= b.max) || DUERP_BANDS[DUERP_BANDS.length - 1];
    return band;
  }
  function duerpStats(d) {
    const s = d.state; const du = s.duerp;
    const risks = du.risks || [];
    const counts = {}; DUERP_BANDS.forEach((b) => { counts[b.label] = 0; });
    let high = 0, unscored = 0, sum = 0;
    risks.forEach((r) => {
      const score = duerpScore(r.frequency, r.gravity);
      if (!score) { unscored += 1; return; }
      sum += score;
      const level = duerpLevel(score);
      counts[level.label] = (counts[level.label] || 0) + 1;
      if (score >= 10) high += 1;
    });
    const actions = du.actions || [];
    const doneActions = actions.filter((a) => a.status === "Réalisée").length;
    const open = actions.filter((a) => a.status !== "Réalisée" && a.status !== "Abandonnée").length;
    const now = new Date();
    const late = actions.filter((a) => {
      if (a.status === "Réalisée" || a.status === "Abandonnée") return false;
      const due = parseFR(a.deadline);
      return due && due < now;
    }).length;
    const units = du.units || [];
    const unitsCovered = units.filter((u) => risks.some((r) => r.unit_id === u.id)).length;
    const allScored = risks.length > 0 && unscored === 0;
    const everyRiskAction = risks.length > 0 && risks.every((r) => String(r.prevention || "").trim() || actions.some((a) => a.risk_id === r.id));
    const everyUnitRisk = units.length > 0 && unitsCovered === units.length;
    const effectif = Number(s.meta.effectif || 0);
    const items = [
      { key: "duerp", label: "DUERP établi, daté et identifié", detail: "Dernière mise à jour : " + (du.last_update || "non renseignée") + ".", source: "L4121-3 ; R4121-1", status: risks.length && du.last_update ? "done" : "todo" },
      { key: "inventory", label: "Inventaire par unité de travail", detail: unitsCovered + "/" + units.length + " unité(s) couverte(s) par au moins un risque.", source: "R4121-1", status: everyUnitRisk ? "done" : "todo" },
      { key: "scored", label: "Tous les risques sont cotés", detail: risks.length - unscored + "/" + risks.length + " risque(s) coté(s) fréquence × gravité.", source: "L4121-3 ; R4121-1", status: allScored ? "done" : "todo" },
      { key: "actions", label: "Actions de prévention et de protection définies", detail: actions.length + " action(s) au registre, " + open + " encore ouverte(s).", source: "L4121-3-1 III", status: everyRiskAction ? "done" : "todo" },
      { key: "update", label: "Mise à jour du DUERP", detail: effectif >= 11 ? "Mise à jour annuelle attendue ; dernière le " + (du.last_update || "—") + "." : "Mise à jour au moins annuelle recommandée.", source: "R4121-2", status: du.last_update ? "done" : "todo" },
      { key: "workers", label: "Travailleurs associés à l’élaboration", detail: du.participation.workers_done ? "Fait le " + du.participation.workers_date + "." : "Participation des travailleurs à organiser.", source: "L4121-3 ; L4121-3-1", status: du.participation.workers_done ? "done" : "todo" },
      { key: "cse", label: "Consultation du CSE", detail: effectif >= 11 ? (du.cse.consulted ? "Consulté le " + du.cse.date + "." : "Consultation requise.") : "Pas de CSE obligatoire sous 11 salariés.", source: "L4121-3 ; R4121-3", status: effectif >= 11 ? (du.cse.consulted ? "done" : "todo") : "na" },
      { key: "spst", label: "DUERP transmis au service de prévention et de santé au travail", detail: du.spst.transmitted ? "Transmis le " + du.spst.date + "." : "Transmission à faire.", source: "L4121-3-1 VI", status: du.spst.transmitted ? "done" : "todo" },
      { key: "access", label: "DUERP accessible aux travailleurs", detail: du.access.poster || du.access.digital ? (du.access.location || "Accès dématérialisé prévu.") : "Affichage ou accès numérique à définir.", source: "R4121-4", status: du.access.poster || du.access.digital ? "done" : "todo" },
      { key: "retention", label: "Versions conservées (40 ans)", detail: (du.versions || []).length + " version(s) enregistrée(s).", source: "L4121-3-1 V ; R4121-4", status: (du.versions || []).length ? "done" : "todo" },
      { key: "c2p", label: "Expositions et proportion de salariés (C2P)", detail: Number(du.c2p.exposed || 0) + " salarié(s) exposé(s)" + (du.c2p.proportion ? " (" + du.c2p.proportion + ")." : " ; proportion à finaliser."), source: "R4121-1-1", status: Number(du.c2p.exposed || 0) > 0 && du.c2p.proportion ? "done" : "todo" },
      { key: "portal", label: "Dépôt dématérialisé sur le portail numérique", detail: "Statut : " + (du.deposit.status || "en attente du portail") + ".", source: "L4121-3-1 V", status: du.deposit.status === "Déposé" ? "done" : "watch" },
    ];
    const doneItems = items.filter((i) => i.status === "done").length;
    const applicable = items.filter((i) => i.status !== "na").length;
    return {
      risks: risks.length, units: units.length, unitsCovered, counts, high, unscored,
      actions: actions.length, done: doneActions, open, late, allScored, everyRiskAction, everyUnitRisk,
      items, compliance: applicable ? doneItems / applicable : null,
      average: risks.length ? sum / risks.length : null,
    };
  }
  function duerpActionForRisk(d, riskId) { return (d.state.duerp.actions || []).find((a) => a.risk_id === riskId); }
  function duerpUnitName(d, unitId) { const u = (d.state.duerp.units || []).find((x) => x.id === unitId); return u ? u.name : "Unité non renseignée"; }
  function duerpRiskRef(d, riskId) {
    const i = (d.state.duerp.risks || []).findIndex((r) => r.id === riskId);
    return i >= 0 ? "DR" + String(i + 1).padStart(2, "0") : "DR—";
  }

  function objectiveProgress(o) {
    if (o.status === "Atteint") return 1;
    if (o.status === "Abandonné") return 0;
    return Math.max(0, Math.min(1, Number(o.manual_progress || 0) / 100));
  }
  function objectiveChecks(o) {
    const checks = {};
    checks.S = Boolean(String(o.s.result || "").trim().length >= 12 && String(o.s.scope || "").trim() && String(o.s.audience || "").trim());
    checks.M = Boolean(String(o.m.indicator || "").trim() && String(o.m.target || "").trim() && String(o.m.baseline || "").trim());
    checks.A = Boolean(String(o.a.obstacles || "").trim() && Number(o.a.confidence || 0) >= 3 && o.a.means_ready);
    checks.R = Boolean(String(o.r.resources || "").trim() && String(o.r.people || "").trim());
    checks.T = Boolean(String(o.t.deadline || "").trim());
    return checks;
  }
  function objectiveValid(o) {
    const c = objectiveChecks(o);
    return Object.values(c).every(Boolean);
  }
  function objectivesStats(d) {
    const list = d.state.objectives || [];
    const active = list.filter((o) => o.status !== "Abandonné");
    const progress = active.length ? active.reduce((sum, o) => sum + objectiveProgress(o), 0) / active.length : null;
    return { count: list.length, active: active.length, achieved: list.filter((o) => o.status === "Atteint").length, progress };
  }
  function qualityIndex(d) {
    const m = metrics(d); const o = objectivesStats(d);
    const actionsDone = d.state.actions.filter((a) => a.progress === "Réalisée").length;
    const actionRate = m.actionsProposed ? actionsDone / m.actionsProposed : null;
    const components = [
      { label: "Avancement du diagnostic", value: m.progress, weight: .35 },
      { label: "Conformité des points évalués", value: m.conformity, weight: .20 },
      { label: "Avancement des objectifs SMART", value: o.progress, weight: .25 },
      { label: "Actions réalisées", value: actionRate, weight: .20 },
    ];
    const weight = components.filter((c) => c.value !== null).reduce((s, c) => s + c.weight, 0);
    return { index: weight ? components.filter((c) => c.value !== null).reduce((s, c) => s + c.value * c.weight, 0) / weight : 0, components, metrics: m, objectives: o };
  }
  function entityGroups() {
    const groups = {};
    state.dossiers.forEach((d) => {
      const key = d.entity_id || d.name;
      if (!groups[key]) groups[key] = { id: key, name: d.entity_name || d.name, kind: d.kind || "entreprise", site: d.site || "", sector: d.sector || "", owner: d.owner || "", diagnostics: [] };
      groups[key].diagnostics.push(d);
    });
    return Object.values(groups).map((g) => {
      g.diagnostics.sort((a, b) => String(b.diagnostic_date || "").localeCompare(String(a.diagnostic_date || "")));
      g.latest = g.diagnostics[0];
      g.count = g.diagnostics.length;
      g.summary = dossierSummary(g.latest);
      return g;
    }).sort((a, b) => String(b.latest.diagnostic_date || "").localeCompare(String(a.latest.diagnostic_date || "")));
  }
  function dossierSummary(d) {
    const m = metrics(d); const du = duerpStats(d);
    return {
      quality: m.progress, evaluated: m.evaluated, planned: m.planned, conformity: m.conformity,
      nc: m.nc, risks: du.risks, high: du.high, critical: du.counts["Critique"] || 0,
      compliance: du.compliance, actions: du.actions, objectives: (d.state.objectives || []).length,
    };
  }
  function workspaceTotals() {
    const active = state.dossiers.filter((d) => !d.archived);
    let risks = 0, high = 0, actions = 0;
    active.forEach((d) => { const s = dossierSummary(d); risks += s.risks; high += s.high; actions += s.actions; });
    return { dossiers: active.length, diagnostics: active.length, entities: entityGroups().length, risks, high, actions };
  }

  function searchAll(query) {
    const q = String(query || "").trim().toLowerCase();
    if (!q) return [];
    const groups = [];
    const dossierHits = state.dossiers.filter((d) => [d.name, d.entity_name, d.client, d.site, d.sector, d.code, d.diagnostic_label].join(" ").toLowerCase().includes(q)).slice(0, 6);
    if (dossierHits.length) groups.push({ label: "Dossiers et diagnostics", items: dossierHits.map((d) => ({ title: d.name, sub: (d.diagnostic_label || "") + " · " + (d.site || ""), action: "open-dossier:" + d.id })) });
    const risks = ds().risks.filter((r) => [r.title, r.situation, r.category, r.owner].join(" ").toLowerCase().includes(q)).slice(0, 6);
    if (risks.length) groups.push({ label: "Risques qualité", items: risks.map((r) => ({ title: r.title, sub: (r.category || "") + " · criticité " + (riskCriticality(r) || "—"), action: "open-risk:" + r.id })) });
    const drisks = ds().duerp.risks.filter((r) => [r.title, r.situation, r.family, r.owner].join(" ").toLowerCase().includes(q)).slice(0, 6);
    if (drisks.length) groups.push({ label: "Risques DUERP", items: drisks.map((r) => ({ title: r.title, sub: (r.family || "") + " · " + duerpRiskRef(dossier(), r.id), action: "open-drerp:" + r.id })) });
    const questions = DATA.questions.map((question, index) => ({ question, index })).filter(({ question }) => isActive(question) && (question.question + " " + question.tip).toLowerCase().includes(q)).slice(0, 6);
    if (questions.length) groups.push({ label: "Questions du diagnostic", items: questions.map(({ question, index }) => ({ title: question.question.replace(/^Q\d+ — /, ""), sub: question.code + " · " + question.theme, action: "open-question:" + index })) });
    return groups;
  }

  function reportHTML() {
    const d = dossier(); const m = metrics(d); const du = duerpStats(d); const o = objectivesStats(d); const qi = qualityIndex(d);
    const esc = (t) => String(t == null ? "" : t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
    const priority = m.priority.map((i, rank) => {
      const r = d.state.risks[i]; const c = riskCriticality(r); const l = riskLevel(c);
      return "<tr><td>R" + String(rank + 1).padStart(2, "0") + "</td><td><b>" + esc(r.title) + "</b><br><span class='muted'>" + esc(r.category) + "</span></td><td>" + (c || "—") + "</td><td>" + esc(l.label) + "</td><td>" + esc(r.owner || "—") + "</td></tr>";
    }).join("");
    const actions = d.state.actions.filter((a) => String(a.text || "").trim()).map((a) => "<tr><td>" + esc(a.text) + "</td><td>" + esc(a.owner) + "</td><td>" + esc(a.deadline) + "</td><td>" + esc(a.progress) + "</td></tr>").join("");
    return "<!doctype html><html lang='fr'><head><meta charset='utf-8'><title>Risk Plus — " + esc(d.name) + "</title><style>body{font-family:Segoe UI,Arial,sans-serif;color:#1d2b3a;margin:38px;line-height:1.45}h1{font-size:26px;margin:0 0 4px}h2{font-size:17px;margin:26px 0 8px;border-bottom:1px solid #dce3eb;padding-bottom:5px}.muted{color:#6f7f91;font-size:11px}.kpi{display:inline-block;border:1px solid #dce3eb;border-radius:8px;padding:10px 16px;margin:4px 8px 4px 0}.kpi b{display:block;font-size:23px;font-weight:400}table{border-collapse:collapse;width:100%;font-size:12px}th,td{border-bottom:1px solid #e6ebf1;padding:7px 8px;text-align:left;vertical-align:top}th{background:#f8fafc;font-size:10px;text-transform:uppercase;color:#6f7f91}.note{background:#fff6df;border:1px solid #f5dfae;padding:10px 12px;border-radius:7px;font-size:11px}.foot{margin-top:32px;color:#94a3b8;font-size:10px}</style></head><body>" +
      "<h1>Risk Plus — " + esc(d.name) + "</h1><div class='muted'>" + esc(d.diagnostic_label || "") + " · " + esc(d.site || "") + " · " + esc(d.sector || "") + " · " + esc(d.owner || "") + "</div>" +
      "<h2>Synthèse</h2><div class='kpi'><b>" + pct(m.progress) + "</b>avancement du diagnostic</div><div class='kpi'><b>" + pct(m.conformity) + "</b>points satisfaits</div><div class='kpi'><b>" + m.nc + "</b>non-conformités</div><div class='kpi'><b>" + m.priority.length + "</b>risques prioritaires</div><div class='kpi'><b>" + pct(du.compliance) + "</b>conformité DUERP</div>" +
      "<p class='muted'>Indice qualité : " + pct(qi.index) + " · " + m.evaluated + "/" + m.planned + " questions évaluées · " + o.count + " objectif(s).</p>" +
      "<h2>Risques prioritaires</h2><table><tr><th>Rang</th><th>Risque</th><th>Criticité</th><th>Niveau</th><th>Responsable</th></tr>" + (priority || "<tr><td colspan='5'>Aucun risque admissible.</td></tr>") + "</table>" +
      "<h2>Plan d’actions qualité</h2><table><tr><th>Action</th><th>Responsable</th><th>Échéance</th><th>Avancement</th></tr>" + (actions || "<tr><td colspan='4'>Aucune action proposée.</td></tr>") + "</table>" +
      "<h2>DUERP</h2><p>" + du.risks + " risque(s), " + du.high + " à criticité élevée, " + du.actions + " action(s) de prévention. " + du.items.filter((i) => i.status === "done").length + "/" + du.items.filter((i) => i.status !== "na").length + " points de conformité documentés.</p>" +
      "<h2>Bilan</h2><p><b>Ce qui fonctionne :</b> " + esc(d.state.bilan.works || "—") + "</p><p><b>Ce qui peut être amélioré :</b> " + esc(d.state.bilan.improve || "—") + "</p><p><b>Ce qu’il reste à vérifier :</b> " + esc(d.state.bilan.verify || "—") + "</p><p><b>Propositions prioritaires :</b> " + esc(d.state.bilan.proposals || "—") + "</p>" +
      "<p class='note'>" + esc(DATA.legal.disclaimer) + "</p><p class='foot'>Généré par Risk Plus le " + todayFR() + ".</p></body></html>";
  }

  window.RP = {
    DATA, STORAGE, STATUSES, ACTION_STATUSES, SCOPES, THEMES, THEME_INFO, STATUS_INFO, LEVEL_STYLE,
    DUERP_BANDS, CRITICALITY_BANDS, CATEGORIES, DUERP_FAMILIES,
    get state() { return state; }, set state(v) { state = v; },
    get lastSaved() { return lastSaved; },
    clone, todayFR, todayISO, parseFR, frDate, pct, number,
    normalizeWorkspace, normalizeDossier, normalizeDuerp, normalizeObjective,
    load, save, resetDemo, importWorkspace, exportText,
    dossier, ds, activeScopes, scopeSummary, isActive, validStatus, documented, evaluated, docState,
    metrics, riskGravity, riskCriticality, riskLevel, riskPriority, riskSortKey, isExample, riskAdmissible,
    priorityIndices, riskRank, riskRef, duerpScore, duerpLevel, duerpStats, duerpActionForRisk,
    duerpUnitName, duerpRiskRef, objectiveProgress, objectiveChecks, objectiveValid, objectivesStats,
    qualityIndex, entityGroups, dossierSummary, workspaceTotals, searchAll, reportHTML,
  };
})();
