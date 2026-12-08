/* Risk Plus — browser edition: events, editing, persistence and PWA. */
(function () {
  "use strict";
  const RP = window.RP;
  const UI = window.UI;

  const view = {
    page: "dashboard",
    theme: "Tous",
    status: "Tous",
    diagSearch: "",
    showOut: false,
    riskSearch: "",
    riskCategory: "Toutes",
    includeExamples: true,
    duerpTab: "overview",
    globalQuery: "",
    searchResults: null,
    modal: null,
    toast: null,
    sidebarOpen: false,
  };
  let toastTimer = null;
  let saveTimer = null;
  let installPrompt = null;

  const KNOWN_PAGES = ["dashboard", "diagnostic", "risks", "priority", "matrix", "actions", "duerp", "objectives", "bilan", "guide", "dossiers"];
  function setHash(page) {
    try { history.replaceState(null, "", "#" + page); } catch (error) { location.hash = page; }
  }
  function parseHash() {
    const page = (location.hash || "").replace(/^#\/?/, "").split("?")[0];
    if (page && KNOWN_PAGES.includes(page)) view.page = page;
  }
  function render() {
    const app = document.getElementById("app");
    app.innerHTML = UI.render(view);
    if (view.modal) document.body.classList.add("modal-open");
    else document.body.classList.remove("modal-open");
  }
  function scrollTop() {
    const main = document.getElementById("main");
    if (main) main.scrollTop = 0;
  }
  function rerenderPreserveFocus(id) {
    const active = document.activeElement;
    const start = active && typeof active.selectionStart === "number" ? active.selectionStart : null;
    const end = active && typeof active.selectionEnd === "number" ? active.selectionEnd : null;
    const y = (document.getElementById("main") || {}).scrollTop || 0;
    render();
    const main = document.getElementById("main");
    if (main) main.scrollTop = y;
    const el = typeof id === "string" ? document.getElementById(id) : active;
    if (el && el.focus) {
      el.focus();
      if (start != null && el.setSelectionRange) {
        try { el.setSelectionRange(start, end); } catch (error) { /* type=search */ }
      }
    }
  }
  function scheduleSave() {
    clearTimeout(saveTimer);
    saveTimer = setTimeout(function () { RP.save(); }, 250);
  }
  function notify(text, kind) {
    view.toast = { text: text, kind: kind || "success" };
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { view.toast = null; render(); }, 2600);
    render();
  }
  function commit(message) {
    RP.save();
    notify(message || "Enregistré");
  }
  function download(name, text, mime) {
    if (window.RiskPlusAndroid) {
      window.RiskPlusAndroid.postMessage(JSON.stringify({name, text}));
      return;
    }
    const blob = new Blob([text], { type: mime || "application/octet-stream" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = name;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 4000);
  }
  function fileStamp() {
    return new Date().toISOString().slice(0, 10);
  }
  function uid(prefix) {
    return prefix + "-" + Math.random().toString(36).slice(2, 10);
  }
  function emptyState(source, copy) {
    const meta = Object.assign({}, source ? source.state.meta : {}, {
      date: RP.todayFR(), scopes: source ? source.state.meta.scopes : 15,
      entreprise: source ? source.name : "", client: source ? source.client : "",
      site: source ? source.site : "", activite: source ? source.sector : "",
      etudiant: source ? source.owner : "", effectif: source ? source.effectif : 0,
    });
    const s = {
      version: 1, meta: meta, bilan: { works: "", improve: "", verify: "", proposals: "" },
      audit: RP.DATA.questions.map(function () { return { status: "Non évalué", finding: "" }; }),
      risks: [], actions: [{ question: null, text: "", owner: "", deadline: "", progress: "À faire" }, { question: null, text: "", owner: "", deadline: "", progress: "À faire" }, { question: null, text: "", owner: "", deadline: "", progress: "À faire" }],
      next_risk_id: 1, duerp: emptyDuerp(meta), objectives: [],
    };
    if (source && copy && copy.objectives) {
      s.objectives = source.state.objectives.filter(function (o) { return o.status !== "Atteint" && o.status !== "Abandonné"; }).map(function (o) { return RP.clone(o); });
      s.objectives.forEach(function (o, i) { RP.normalizeObjective(o, i + 1); });
    }
    if (source && copy && copy.risks) { s.risks = RP.clone(source.state.risks); s.next_risk_id = Math.max(1, ...s.risks.map(function (r) { return r.id + 1; })); }
    if (source && copy && copy.duerp) { s.duerp = RP.clone(source.state.duerp); }
    return RP.normalizeDossier({ id: "", state: s }).state;
  }
  function emptyDuerp(meta) {
    return {
      version: 1,
      method: "Fréquence d’exposition × gravité (1 à 5), puis criticité de 1 à 25.",
      pilot: meta.etudiant || "", last_update: "", update_reason: "",
      units: [{ id: 1, name: "Unité principale", effectif: Number(meta.effectif || 0), activities: "", locations: "" }],
      next_unit_id: 2, risks: [], next_risk_id: 1, actions: [], next_action_id: 1,
      participation: { workers_done: false, workers_date: "", workers_method: "", workers_people: "" },
      cse: { exists: false, consulted: false, date: "", notes: "" },
      spst: { name: "", transmitted: false, date: "", notes: "" },
      access: { poster: false, location: "", digital: false, notes: "" },
      c2p: { exposed: 0, proportion: "", notes: "" }, sex_method: "",
      principles: {}, versions: [], updates: [],
      deposit: { status: "En attente du portail", date: "", reference: "" },
    };
  }

  /* ---------------------------------------------------------------- actions */
  const actions = {
    nav: function (el) {
      view.page = el.dataset.page || "dashboard";
      view.modal = null;
      view.sidebarOpen = false;
      setHash(view.page);
      render();
      scrollTop();
    },
    "toggle-sidebar": function () { view.sidebarOpen = !view.sidebarOpen; render(); },
    "close-tab": function () { actions.nav({ dataset: { page: "dashboard" } }); },
    "open-modal": function (el) {
      const type = el.dataset.modal;
      if (type === "scope" || type === "shortcuts" || type === "guide-objectives") view.modal = { type: type };
      else if (type === "new-unit") view.modal = { type: "new-unit" };
      else view.modal = { type: type };
      render();
    },
    "close-modal": function () { view.modal = null; render(); },
    "modal-back": function (el, event) { if (event.target === el) { view.modal = null; render(); } },
    save: function () { RP.save(); notify("Diagnostic enregistré", "success"); },
    "export-json": async function () {
      const name = "risk-plus-" + fileStamp() + ".json";
      const text = RP.exportText();
      const mime = "application/json";
      if (!window.RiskPlusAndroid && navigator.canShare) {
        const share = { files: [new File([text], name, { type: mime })] };
        if (navigator.canShare(share)) {
          try {
            await navigator.share(share);
            return;
          } catch (error) {
            if (error.name === "AbortError") return;
          }
        }
      }
      download(name, text, mime);
      notify("Copie envoyée aux téléchargements de l’appareil.");
    },
    "import-json": function () { view.modal = { type: "import" }; render(); },
    "check-update": function () { window.RiskPlusAndroid?.postMessage(JSON.stringify({ action: "check-update" })); },
    "install-app": function () {
      if (installPrompt) {
        installPrompt.prompt();
        installPrompt.userChoice.finally(function () { installPrompt = null; });
      } else if (window.matchMedia && window.matchMedia("(display-mode: standalone)").matches) {
        notify("Risk Plus est déjà installé.");
      } else {
        notify("Dans Chrome, ouvrez le menu ⋮ puis choisissez « Installer Risk Plus ».", "warn");
      }
    },
    "export-report": function () {
      const d = RP.dossier();
      download("risk-plus-rapport-" + (d.name || "dossier").replace(/[^a-zA-Z0-9_-]+/g, "-").toLowerCase() + "-" + fileStamp() + ".html", RP.reportHTML(), "text/html;charset=utf-8");
      notify("Rapport HTML téléchargé");
    },
    "duerp-tab": function (el) { view.duerpTab = el.dataset.tab || "overview"; render(); },
    "new-duerp-version": function () {
      const du = RP.ds().duerp;
      const label = "Version " + ((du.versions || []).length + 1);
      du.versions.push({ label: label, date: RP.todayFR(), reason: "Mise à jour depuis l’application", author: RP.dossier().owner || "", file: "" });
      du.updates.push({ date: RP.todayFR(), reason: "Mise à jour depuis l’application", author: RP.dossier().owner || "", notes: "" });
      du.last_update = RP.todayFR();
      du.update_reason = "Mise à jour depuis l’application";
      commit(label + " enregistrée");
    },
    "new-diagnostic": function (el) {
      const source = RP.state.dossiers.find(function (d) { return d.id === el.dataset.id; }) || RP.dossier();
      view.modal = { type: "new-diagnostic", source: source };
      render();
    },
    "new-dossier": function () { view.modal = { type: "new-dossier" }; render(); },
    "open-dossier": function (el) {
      RP.state.active = el.dataset.id;
      RP.save();
      view.page = "dashboard";
      view.modal = null;
      setHash("dashboard");
      render();
      scrollTop();
    },
    "add-risk": function () {
      view.modal = { type: "risk", data: { title: "", category: "", situation: "", frequency: null, scenario: "", social: null, economic: null, environmental: null, control: null, controls_text: "", plan: "", owner: "", deadline: "" } };
      render();
    },
    "edit-risk": function (el, event) {
      event.stopPropagation();
      const risk = RP.ds().risks.find(function (r) { return String(r.id) === String(el.dataset.id); });
      if (risk) { view.modal = { type: "risk", data: RP.clone(risk) }; render(); }
    },
    "delete-risk": function (el, event) {
      event.stopPropagation();
      const d = RP.dossier();
      const risk = d.state.risks.find(function (r) { return String(r.id) === String(el.dataset.id); });
      if (!risk) return;
      if (!confirm("Supprimer le risque « " + risk.title + " » ?")) return;
      d.state.risks = d.state.risks.filter(function (r) { return r.id !== risk.id; });
      commit("Risque supprimé");
    },
    "add-drisk": function () {
      const d = RP.dossier();
      view.modal = { type: "drisk", data: { title: "", family: "", unit_id: d.state.duerp.units[0] ? d.state.duerp.units[0].id : 0, situation: "", frequency: null, gravity: null, sex_impact: "Tous concernés", existing: "", prevention: "", residual_frequency: null, residual_gravity: null, owner: "", deadline: "", status: "À évaluer", c2p: false } };
      render();
    },
    "edit-drisk": function (el, event) {
      event.stopPropagation();
      const risk = RP.ds().duerp.risks.find(function (r) { return String(r.id) === String(el.dataset.id); });
      if (risk) { view.modal = { type: "drisk", data: RP.clone(risk) }; render(); }
    },
    "add-action": function () {
      const s = RP.ds();
      if (s.actions.length >= 10) { notify("Le plan est limité à 10 actions.", "warn"); return; }
      const index = s.actions.findIndex(function (a) { return !a.text.trim() && !a.owner && !a.deadline; });
      let action;
      if (index >= 0) { action = s.actions[index]; view.modal = { type: "action", data: Object.assign({ index: index }, action) }; }
      else { action = { question: null, text: "", owner: "", deadline: "", progress: "À faire" }; s.actions.push(action); view.modal = { type: "action", data: Object.assign({ index: s.actions.length - 1 }, action) }; }
      render();
    },
    "remove-action": function (el) {
      const index = Number(el.dataset.index);
      const s = RP.ds();
      if (!s.actions[index]) return;
      if (!confirm("Supprimer cette action ?")) return;
      if (s.actions.length <= 3) {
        s.actions[index] = { question: null, text: "", owner: "", deadline: "", progress: "À faire" };
      } else {
        s.actions.splice(index, 1);
      }
      commit("Action supprimée");
    },
    "add-daction": function () {
      const s = RP.ds();
      const risk = s.duerp.risks[0];
      view.modal = { type: "daction", data: { risk_id: risk ? risk.id : 0, measure: "", kind: "Prévention", owner: "", deadline: "", budget: "", indicator: "", status: "À faire", conditions: "", resources: "" } };
      render();
    },
    "edit-daction": function (el, event) {
      event.stopPropagation();
      const action = RP.ds().duerp.actions.find(function (a) { return String(a.id) === String(el.dataset.id); });
      if (action) { view.modal = { type: "daction", data: RP.clone(action) }; render(); }
    },
    "add-objective": function () {
      const s = RP.ds();
      const id = Math.max(0, ...s.objectives.map(function (o) { return Number(o.id || 0); })) + 1;
      const objective = RP.normalizeObjective({
        id: id, title: "Nouvel objectif", created: RP.todayFR(), owner: RP.dossier().owner || "", priority: "Moyenne", status: "Brouillon", manual_progress: 0,
        s: { result: "", scope: "", audience: "", single: false },
        m: { indicator: "", unit: "", baseline: "", target: "", current: "", source: "", frequency: "Mensuelle" },
        a: { obstacles: "", confidence: 3, done_before: false, means_ready: false, milestones: [] },
        r: { resources: "", people: "", budget: "", time: "", confirmed: false },
        t: { start: RP.todayFR(), deadline: "" }, reviews: [],
      }, id);
      s.objectives.push(objective);
      view.modal = { type: "objective", data: RP.clone(objective) };
      render();
    },
    "edit-objective": function (el) {
      const objective = RP.ds().objectives.find(function (o) { return String(o.id) === String(el.dataset.id); });
      if (objective) { view.modal = { type: "objective", data: RP.clone(objective) }; render(); }
    },
    theme: function (el) { view.theme = el.dataset.theme; render(); },
    "filter-status": function (el) { view.status = el.value; render(); },
    "diag-search": function (el) {
      view.diagSearch = el.value;
      rerenderPreserveFocus(el.id || null);
    },
    "show-out": function () { view.showOut = !view.showOut; render(); },
    "reset-filters": function () { view.theme = "Tous"; view.status = "Tous"; view.diagSearch = ""; view.showOut = false; render(); },
    "risk-search": function (el) { view.riskSearch = el.value; rerenderPreserveFocus(el.id || null); },
    "risk-category": function (el) { view.riskCategory = el.value; render(); },
    "include-examples": function () {
      RP.ds().meta.include_examples = !RP.ds().meta.include_examples;
      view.includeExamples = RP.ds().meta.include_examples;
      RP.save();
      render();
    },
    "global-search": function (el) {
      view.globalQuery = el.value;
      const groups = RP.searchAll(el.value);
      view.searchResults = el.value.trim() ? groups : null;
      rerenderPreserveFocus("global-search");
    },
    "search-open": function (el) {
      const target = String(el.dataset.target || "");
      const parts = target.split(":");
      const kind = parts[0]; const value = parts.slice(1).join(":");
      view.modal = null; view.searchResults = null;
      if (kind === "open-dossier") {
        RP.state.active = value; RP.save(); view.page = "dashboard";
      } else if (kind === "open-risk") {
        view.page = "risks";
        const risk = RP.ds().risks.find(function (r) { return String(r.id) === value; });
        if (risk) view.modal = { type: "risk", data: RP.clone(risk) };
      } else if (kind === "open-drerp") {
        view.page = "duerp"; view.duerpTab = "evaluation";
        const risk = RP.ds().duerp.risks.find(function (r) { return String(r.id) === value; });
        if (risk) view.modal = { type: "drisk", data: RP.clone(risk) };
      } else if (kind === "open-question") {
        view.page = "diagnostic"; view.diagSearch = RP.DATA.questions[Number(value)] ? RP.DATA.questions[Number(value)].code : "";
      }
      setHash(view.page);
      render(); scrollTop();
    },
    toast: function (el) { notify(el.dataset.text || "Information", "warn"); },
    "import-file": function (el) {
      const file = el.files && el.files[0];
      if (!file) return;
      const form = el.closest("form");
      const area = form.elements.json;
      const submit = document.querySelector('[data-action="submit-form"][data-form="import"]');
      const reader = new FileReader();
      area.value = "";
      submit.disabled = true;
      el.disabled = true;
      reader.onload = function () { area.value = String(reader.result || ""); };
      reader.onerror = function () { if (form.isConnected) notify("Ce fichier n’a pas pu être lu.", "warn"); };
      reader.onloadend = function () { submit.disabled = false; el.disabled = false; };
      reader.readAsText(file);
    },
    "submit-form": function (el) { submit(el.dataset.form); },
  };

  /* ---------------------------------------------------------------- forms */
  function formData(form) {
    const data = {};
    new FormData(form).forEach(function (value, key) {
      if (data[key] !== undefined) { if (!Array.isArray(data[key])) data[key] = [data[key]]; data[key].push(value); }
      else data[key] = value;
    });
    return data;
  }
  function numberOrNull(value) { return value === "" || value == null ? null : Number(value); }
  function submit(name) {
    const form = name ? document.querySelector('form[data-form="' + name + '"]') : document.getElementById("modal-form");
    if (!form) return;
    const data = formData(form);
    if (name === "scope") {
      const selected = Array.isArray(data.scope) ? data.scope : (data.scope ? [data.scope] : []);
      if (!selected.length) { notify("Choisissez au moins un périmètre.", "warn"); return; }
      let bits = 0; RP.SCOPES.forEach(function (sc) { if (selected.includes(sc.key)) bits |= sc.bit; });
      RP.ds().meta.scopes = bits;
      view.modal = null; commit("Périmètre mis à jour");
      return;
    }
    if (name === "risk") {
      const s = RP.ds();
      const id = data.id ? Number(data.id) : Math.max(0, ...s.risks.map(function (r) { return r.id; })) + 1;
      const risk = {
        id: id, title: String(data.title || "").trim(), category: data.category, situation: data.situation, frequency: numberOrNull(data.frequency),
        scenario: data.scenario, social: numberOrNull(data.social), economic: numberOrNull(data.economic), environmental: numberOrNull(data.environmental),
        control: numberOrNull(data.control), controls_text: data.controls_text, plan: data.plan, owner: data.owner, deadline: data.deadline,
      };
      if (!risk.title) { notify("Donnez un intitulé au risque.", "warn"); return; }
      if (data.id) { const i = s.risks.findIndex(function (r) { return r.id === id; }); if (i >= 0) s.risks[i] = risk; else s.risks.push(risk); }
      else s.risks.push(risk);
      s.next_risk_id = Math.max(s.next_risk_id, id + 1);
      view.modal = null; commit("Risque enregistré");
      return;
    }
    if (name === "drisk") {
      const du = RP.ds().duerp;
      const id = data.id ? Number(data.id) : Math.max(0, ...du.risks.map(function (r) { return r.id; })) + 1;
      const risk = {
        id: id, unit_id: Number(data.unit_id), family: data.family, title: String(data.title || "").trim(), situation: data.situation,
        frequency: numberOrNull(data.frequency), gravity: numberOrNull(data.gravity), sex_impact: data.sex_impact, existing: data.existing,
        prevention: data.prevention, residual_frequency: numberOrNull(data.residual_frequency), residual_gravity: numberOrNull(data.residual_gravity),
        owner: data.owner, deadline: data.deadline, status: data.status, c2p: data.c2p === "on",
      };
      if (!risk.title) { notify("Donnez un intitulé au risque.", "warn"); return; }
      if (data.id) { const i = du.risks.findIndex(function (r) { return r.id === id; }); if (i >= 0) du.risks[i] = risk; else du.risks.push(risk); }
      else du.risks.push(risk);
      du.next_risk_id = Math.max(du.next_risk_id, id + 1);
      view.modal = null; commit("Risque DUERP enregistré");
      return;
    }
    if (name === "action") {
      const s = RP.ds();
      const index = Number(data.index);
      const action = { question: data.question || null, text: data.text, owner: data.owner, deadline: data.deadline, progress: data.progress };
      if (s.actions[index]) s.actions[index] = action;
      else s.actions.push(action);
      view.modal = null; commit("Action enregistrée");
      return;
    }
    if (name === "daction") {
      const du = RP.ds().duerp;
      const id = data.id ? Number(data.id) : du.next_action_id;
      const action = { id: id, risk_id: Number(data.risk_id), measure: data.measure, kind: data.kind, owner: data.owner, deadline: data.deadline, budget: data.budget, indicator: data.indicator, status: data.status, conditions: data.conditions, resources: data.resources };
      if (data.id) { const i = du.actions.findIndex(function (a) { return a.id === id; }); if (i >= 0) du.actions[i] = action; else du.actions.push(action); }
      else du.actions.push(action);
      du.next_action_id = Math.max(du.next_action_id, id + 1);
      view.modal = null; commit("Action de prévention enregistrée");
      return;
    }
    if (name === "objective") {
      const s = RP.ds();
      const id = data.id ? Number(data.id) : Math.max(0, ...s.objectives.map(function (o) { return o.id; })) + 1;
      let objective = s.objectives.find(function (o) { return o.id === id; });
      if (!objective) { objective = {}; s.objectives.push(objective); }
      Object.assign(objective, {
        id: id, title: String(data.title || "").trim() || "Objectif", owner: data.owner, priority: data.priority, status: data.status,
        manual_progress: Math.max(0, Math.min(100, Number(data.manual_progress || 0))), notes: data.notes,
        s: { result: data.s_result, scope: data.s_scope, audience: data.s_audience, single: true },
        m: { indicator: data.m_indicator, unit: data.m_unit, baseline: data.m_baseline, target: data.m_target, current: data.m_current, source: "", frequency: data.m_frequency },
        a: Object.assign({}, objective.a || {}, { obstacles: data.a_obstacles, confidence: Number(data.a_confidence || 3), means_ready: data.a_means === "on", done_before: data.a_before === "on" }),
        r: { resources: data.r_resources, people: data.r_people, budget: data.r_budget, time: data.r_time, confirmed: true },
        t: { start: data.t_start, deadline: data.t_deadline },
      });
      RP.normalizeObjective(objective, id);
      view.modal = null; commit("Objectif enregistré");
      return;
    }
    if (name === "new-diagnostic") {
      const source = RP.state.dossiers.find(function (d) { return d.id === data.source; });
      if (!source) return;
      const label = String(data.label || "").trim() || "Diagnostic " + new Date().getFullYear();
      const date = data.date ? RP.frDate(data.date) : RP.todayFR();
      const same = RP.state.dossiers.filter(function (d) { return (d.entity_id || d.name) === (source.entity_id || source.name); });
      const id = uid("dos");
      const dossier = {
        id: id, name: source.name, kind: source.kind, client: source.client, entity: source.entity,
        code: source.code, sector: source.sector, effectif: source.effectif, site: source.site, owner: source.owner,
        created: RP.todayFR(), updated: RP.todayFR(), archived: false, sample: false,
        entity_id: source.entity_id || uid("ent"), entity_name: source.entity_name || source.name,
        diagnostic_label: label, diagnostic_date: data.date || RP.todayISO(), previous_id: source.id,
        diagnostic_number: Math.max(0, ...same.map(function (d) { return Number(d.diagnostic_number || 1); })) + 1,
        state: emptyState(source, { objectives: data.copy_objectives === "on", risks: data.copy_risks === "on", duerp: data.copy_duerp === "on" }),
      };
      RP.state.dossiers.push(RP.normalizeDossier(dossier));
      RP.state.active = id;
      view.modal = null; view.page = "dashboard";
      commit("Diagnostic daté créé");
      return;
    }
    if (name === "new-dossier") {
      const seedSource = data.seed === "demo" ? RP.state.dossiers.find(function (d) { return d.id === "dos-boulangerie"; }) : null;
      const id = uid("dos");
      const dossier = {
        id: id, name: String(data.name || "").trim(), kind: data.kind, client: data.client || data.name, entity: data.entity || "",
        code: data.code || "", sector: data.sector || "", effectif: Number(data.effectif || 0), site: data.site || "",
        owner: data.owner || "", created: RP.todayFR(), updated: RP.todayFR(), archived: false, sample: false,
        entity_id: uid("ent"), entity_name: data.name.trim(), diagnostic_label: "Diagnostic " + new Date().getFullYear(),
        diagnostic_date: RP.todayISO(), previous_id: null, diagnostic_number: 1,
        state: emptyState(seedSource || null, seedSource ? { objectives: true, risks: true, duerp: true } : null),
      };
      if (seedSource) { dossier.name = data.name.trim(); dossier.state.meta.entreprise = data.name.trim(); }
      RP.state.dossiers.push(RP.normalizeDossier(dossier));
      RP.state.active = id;
      view.modal = null; view.page = "dashboard";
      commit("Entité créée");
      return;
    }
    if (name === "new-unit") {
      const du = RP.ds().duerp;
      du.units.push({ id: du.next_unit_id, name: String(data.name || "").trim(), effectif: Number(data.effectif || 0), activities: data.activities, locations: data.locations });
      du.next_unit_id += 1;
      view.modal = null; commit("Unité ajoutée");
      return;
    }
    if (name === "import") {
      try {
        RP.importWorkspace(data.json);
        view.modal = null; view.page = "dashboard";
        notify("Copie ouverte et enregistrée sur cet appareil.");
      } catch (error) {
        notify("Import impossible : " + error.message, "warn");
      }
    }
  }

  /* ---------------------------------------------------------------- direct changes */
  function onInput(event) {
    const el = event.target;
    const action = el.dataset.action;
    if (!action) return;
    if (action === "q-finding") {
      const i = Number(el.dataset.index);
      RP.ds().audit[i].finding = el.value;
      scheduleSave();
      const card = el.closest(".q-card");
      if (card) {
        const doc = RP.docState(RP.ds().audit[i]);
        const badge = card.querySelector(".q-docstate");
        if (badge) badge.innerHTML = '<span class="badge ' + doc.cls + '">' + doc.label + "</span>";
      }
    } else if (action === "action-text") {
      RP.ds().actions[Number(el.dataset.index)].text = el.value; scheduleSave();
    } else if (action === "action-owner") {
      RP.ds().actions[Number(el.dataset.index)].owner = el.value; scheduleSave();
    } else if (action === "action-deadline") {
      RP.ds().actions[Number(el.dataset.index)].deadline = el.value; scheduleSave();
    } else if (action === "bilan") {
      RP.ds().bilan[el.dataset.key] = el.value; scheduleSave();
    } else if (action === "action-progress" || action === "daction-status" || action === "q-status" || action === "risk-category" || action === "filter-status") {
      /* handled on change */
    } else if (action === "diag-search") {
      actions["diag-search"](el);
    } else if (action === "risk-search") {
      actions["risk-search"](el);
    } else if (action === "global-search") {
      actions["global-search"](el);
    }
  }
  function onChange(event) {
    const el = event.target;
    const action = el.dataset.action;
    if (!action) return;
    if (action === "q-status") {
      const i = Number(el.dataset.index);
      RP.ds().audit[i].status = el.value;
      RP.save();
      const y = (document.getElementById("main") || {}).scrollTop || 0;
      render();
      const main = document.getElementById("main"); if (main) main.scrollTop = y;
    } else if (action === "action-progress") {
      RP.ds().actions[Number(el.dataset.index)].progress = el.value;
      commit("Avancement mis à jour");
    } else if (action === "daction-status") {
      const a = RP.ds().duerp.actions.find(function (x) { return String(x.id) === String(el.dataset.id); });
      if (a) a.status = el.value;
      commit("Action mise à jour");
    } else if (action === "q-finding") {
      RP.save();
      const y = (document.getElementById("main") || {}).scrollTop || 0;
      render();
      const main = document.getElementById("main"); if (main) main.scrollTop = y;
    } else if (action === "filter-status") {
      view.status = el.value; render();
    } else if (action === "risk-category") {
      view.riskCategory = el.value; render();
    } else if (action === "import-file") {
      actions["import-file"](el);
    }
  }
  function onClick(event) {
    const el = event.target.closest("[data-action]");
    if (!el) return;
    const action = el.dataset.action;
    if (action === "modal-back") { actions["modal-back"](el, event); return; }
    const tag = el.tagName;
    if (tag === "SELECT" || tag === "TEXTAREA" || (tag === "INPUT" && el.type !== "checkbox")) return;
    const fn = actions[action];
    if (fn) { event.preventDefault(); fn(el, event); }
  }
  function onSubmit(event) {
    const form = event.target.closest("form[data-form]");
    if (!form) return;
    event.preventDefault();
    submit(form.dataset.form);
  }
  function onKeydown(event) {
    if (event.key === "Escape") {
      if (view.modal) { view.modal = null; render(); }
      else if (view.searchResults) { view.searchResults = null; render(); }
      else if (view.sidebarOpen) { view.sidebarOpen = false; render(); }
      return;
    }
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") {
      event.preventDefault(); RP.save(); notify("Diagnostic enregistré");
      return;
    }
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
      event.preventDefault();
      const input = document.getElementById("global-search"); if (input) { input.focus(); input.select(); }
      return;
    }
    if (event.key === "?" && !/input|textarea|select/i.test((event.target.tagName || ""))) {
      view.modal = { type: "shortcuts" }; render();
    }
    if (event.key === "Enter" && event.target.id === "global-search") {
      const query = event.target.value.trim();
      if (!query) return;
      const groups = RP.searchAll(query);
      if (groups.length === 1 && groups[0].items.length === 1) {
        actions["search-open"]({ dataset: { target: groups[0].items[0].action } });
      } else {
        view.modal = { type: "search", query: query, groups: groups };
        view.searchResults = null;
        render();
      }
    }
  }

  function init() {
    parseHash();
    view.includeExamples = RP.ds().meta.include_examples !== false;
    document.addEventListener("click", onClick);
    document.addEventListener("input", onInput);
    document.addEventListener("change", onChange);
    document.addEventListener("submit", onSubmit);
    document.addEventListener("keydown", onKeydown);
    window.addEventListener("hashchange", function () {
      parseHash(); render(); scrollTop();
    });
    window.addEventListener("beforeinstallprompt", function (event) {
      event.preventDefault();
      installPrompt = event;
    });
    window.addEventListener("appinstalled", function () {
      installPrompt = null;
      notify("Risk Plus a été installé.");
    });
    render();
    if (!window.RiskPlusAndroid && "serviceWorker" in navigator && /^https?:$/.test(location.protocol)) {
      navigator.serviceWorker.register("./sw.js")
        .then((registration) => watchForAppUpdate(registration, "Risk Plus"))
        .catch(function () { /* offline through the file itself */ });
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
