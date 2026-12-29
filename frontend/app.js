const state = {
  cases: [],
  documents: [],
  review: [],
  tasks: [],
  contradictions: [],
  contacts: [],
  settings: null,
};

const $ = (id) => document.getElementById(id);

let bannerTimer;

function showBanner(msg, isError = false) {
  const el = $("banner");
  el.textContent = msg;
  el.classList.toggle("error", isError);
  el.hidden = false;
  clearTimeout(bannerTimer);
  bannerTimer = setTimeout(() => { el.hidden = true; }, isError ? 15000 : 5000);
}

async function api(path, options = {}) {
  const res = await fetch(`/api/v1${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    let message = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      if (data?.error?.message) message = data.error.message;
    } catch {}
    throw new Error(message);
  }
  return res.json();
}

function initTheme() {
  const root = document.documentElement;
  const system = window.matchMedia("(prefers-color-scheme: dark)");
  let theme = "neutral";
  let mode = "system";
  try {
    theme = localStorage.getItem("dap-theme") || theme;
    mode = localStorage.getItem("dap-mode") || mode;
  } catch {
    showBanner("Darstellung kann nicht dauerhaft gespeichert werden.", true);
  }
  if (!["neutral", "ocean"].includes(theme) || !["system", "light", "dark"].includes(mode)) {
    showBanner("Gespeicherte Darstellung ungültig; Standard wird verwendet.", true);
    if (!["neutral", "ocean"].includes(theme)) theme = "neutral";
    if (!["system", "light", "dark"].includes(mode)) mode = "system";
  }
  const apply = () => {
    root.dataset.theme = theme;
    root.dataset.mode = mode === "system" ? (system.matches ? "dark" : "light") : mode;
    root.style.colorScheme = root.dataset.mode;
    $("theme-select").value = theme;
    $("mode-select").value = mode;
  };
  const save = (key, value) => {
    try { localStorage.setItem(key, value); }
    catch { showBanner("Darstellung geändert, aber nicht dauerhaft gespeichert.", true); }
  };
  apply();
  system.addEventListener("change", () => { if (mode === "system") apply(); });
  $("theme-select").addEventListener("change", (e) => {
    theme = e.target.value;
    apply();
    save("dap-theme", theme);
  });
  $("mode-select").addEventListener("change", (e) => {
    mode = e.target.value;
    apply();
    save("dap-mode", mode);
  });
}

function initTabs() {
  document.querySelectorAll(".tabs button").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tabs button").forEach((b) => b.setAttribute("aria-selected", "false"));
      document.querySelectorAll(".panel").forEach((p) => p.classList.remove("active"));
      btn.setAttribute("aria-selected", "true");
      $(`tab-${btn.dataset.tab}`).classList.add("active");
    });
  });
}

async function refreshAll() {
  try {
    const [health, settings, cases, docs, review, tasks, contradictions, contacts] = await Promise.all([
      api("/health"),
      api("/settings"),
      api("/cases"),
      api("/documents"),
      api("/review/queue"),
      api("/tasks"),
      api("/contradictions"),
      api("/contacts"),
    ]);
    state.settings = settings;
    state.cases = cases.items;
    state.documents = docs.items;
    state.review = review.items;
    state.tasks = tasks.items;
    state.contradictions = contradictions.items;
    state.contacts = contacts.items;
    if (settings.secret_store_error) showBanner(settings.secret_store_error, true);

    $("health-status").textContent =
      `Status: ${health.status} · Port: ${health.port} · KI: ${health.ai_provider} (${health.ai_enabled_globally ? "an" : "aus"}) · OCR: ${health.ocr.available ? "verfügbar" : "fehlt"} · Watch-Ordner: ${health.watch_dir || "nicht gesetzt"}`;
    $("stat-cases").textContent = state.cases.length;
    $("stat-docs").textContent = state.documents.length;
    $("stat-review").textContent = state.review.length;
    $("stat-tasks").textContent = state.tasks.filter((t) => !["done", "cancelled"].includes(t.status)).length;
    $("stat-contradictions").textContent = state.contradictions.filter((c) => c.status === "open").length;

    renderSettingsForm();
    renderCaseSelects();
    renderCases();
    renderDocuments();
    renderReview();
    renderTasks();
    renderContradictions();
    renderContacts();
  } catch (err) {
    showBanner(`Fehler beim Laden: ${err.message}`, true);
  }
}

function renderSettingsForm() {
  const s = state.settings;
  if (!s) return;
  $("opt-port").value = s.port;
  $("opt-watch-dir").value = s.watch_dir;
  $("opt-watch-interval").value = s.watch_interval_seconds;
  $("opt-auto-extract").checked = s.auto_extract;
  $("opt-auto-tasks").checked = s.auto_create_direct_deadline_tasks;
  $("opt-ocr-enabled").checked = s.ocr_enabled;
  $("opt-ocr-lang").value = s.ocr_language;
  $("opt-tesseract-path").value = s.tesseract_path;
  $("opt-ai-provider").value = s.ai_provider;
  $("opt-ai-enabled").checked = s.ai_enabled_globally;
  $("opt-foundry-endpoint").value = s.foundry_endpoint;
  $("opt-foundry-deployment").value = s.foundry_deployment;
  $("opt-foundry-instructions").value = s.foundry_custom_instructions || "";
  $("opt-ai-debug-log").checked = Boolean(s.ai_debug_log);
  $("opt-foundry-key").value = "";
  $("opt-foundry-key-status").textContent = s.has_foundry_api_key ? "Verfügbar (Umgebung oder Schlüsselbund)" : "Nicht verfügbar";
  $("opt-paperless-enabled").checked = s.paperless_enabled;
  $("opt-paperless-url").value = s.paperless_url;
  $("opt-paperless-tags").value = s.paperless_tag_ids || "";
  $("opt-paperless-paths").value = s.paperless_storage_path_ids || "";
  $("opt-paperless-token").value = "";
  $("opt-paperless-token-status").textContent = s.has_paperless_token ? "Verfügbar (Umgebung oder Schlüsselbund)" : "Nicht verfügbar";

  // Dynamically show/hide actions based on configured options
  const canScan = Boolean(s.watch_dir && s.watch_dir.trim());
  ["quick-scan-btn", "settings-scan-btn"].forEach((id) => {
    const btn = $(id);
    if (!btn) return;
    btn.hidden = !canScan;
    btn.disabled = !canScan;
    btn.title = canScan ? "Eingangsordner jetzt scannen" : "Bitte zuerst einen Eingangsordner in den Einstellungen hinterlegen.";
  });

  const canPaperless = Boolean(s.paperless_enabled && s.paperless_url && s.paperless_url.trim() && s.has_paperless_token);
  ["quick-paperless-btn", "settings-paperless-btn"].forEach((id) => {
    const btn = $(id);
    if (!btn) return;
    btn.hidden = !canPaperless;
    btn.disabled = !canPaperless;
    btn.title = canPaperless
      ? "Synchronisiert Dokumente anhand der gespeicherten Tag-/Speicherpfad-Filter"
      : "Bitte Paperless in den Einstellungen aktivieren sowie URL und API-Token speichern.";
  });

  const canTestAi = Boolean(s.ai_provider !== "none" && s.foundry_endpoint && s.has_foundry_api_key);
  const aiBtn = $("settings-ai-test-btn");
  if (aiBtn) {
    aiBtn.hidden = !canTestAi;
    aiBtn.disabled = !canTestAi;
    aiBtn.title = canTestAi
      ? "Testet die Erreichbarkeit der KI-API"
      : "Bitte KI-Provider, Endpoint und API-Key in den Einstellungen hinterlegen.";
  }
}

function renderCaseSelects() {
  const options = ['<option value="">Kein Vorgang</option>']
    .concat(state.cases.map((c) => `<option value="${c.id}">${escapeHtml(c.title)}</option>`))
    .join("");
  $("import-case").innerHTML = options;
  $("task-case").innerHTML = options;
  if ($("paperless-target-case")) $("paperless-target-case").innerHTML = options;
}

function escapeHtml(str) {
  return String(str ?? "").replace(/[&<>"']/g, (m) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[m]);
}

function renderCases() {
  const ul = $("cases-list");
  if (!state.cases.length) {
    ul.innerHTML = "<li>Noch keine Vorgänge angelegt.</li>";
    return;
  }
  ul.innerHTML = state.cases.map((c) => `
    <li>
      <div>
        <strong>${escapeHtml(c.title)}</strong>
        <span class="badge">${escapeHtml(c.category)}</span>
        <span class="badge">${escapeHtml(c.status)}</span>
        <span class="badge">KI: ${c.ai_processing_allowed ? "erlaubt" : "gesperrt"}</span>
      </div>
      <div>
        <button type="button" class="primary" onclick="indexCase('${c.id}')">Indexieren</button>
        <button type="button" onclick="toggleCaseAi('${c.id}', ${c.ai_processing_allowed ? 0 : 1})">KI ${c.ai_processing_allowed ? "sperren" : "freigeben"}</button>
        <a href="/api/v1/cases/${c.id}/export.ics"><button type="button">ICS-Export</button></a>
        <button type="button" class="danger" onclick="deleteCase('${c.id}')">Löschen</button>
      </div>
    </li>
  `).join("");
}

function renderDocuments() {
  const ul = $("documents-list");
  if (!state.documents.length) {
    ul.innerHTML = "<li>Noch keine Dokumente importiert.</li>";
    return;
  }
  ul.innerHTML = state.documents.map((d) => {
    const caseOptions = ['<option value="">Kein Vorgang</option>']
      .concat(state.cases.map((c) => `<option value="${c.id}" ${d.case_id === c.id ? "selected" : ""}>${escapeHtml(c.title)}</option>`))
      .join("");
    return `
    <li>
      <div class="doc-title-area" style="cursor:pointer;" onmouseenter="previewDocText('${d.id}', '${escapeHtml(d.filename).replace(/'/g, "\\'")}', false)" onmouseleave="hideDocPreviewIfUnpinned()" onclick="previewDocText('${d.id}', '${escapeHtml(d.filename).replace(/'/g, "\\'")}', true)">
        <strong>${escapeHtml(d.filename)}</strong>
        <span class="badge">${escapeHtml(d.status)}</span>
        <span class="badge">${escapeHtml(d.source_type)}</span>
        <span class="hint">Seiten: ${d.source_type === "paperless" ? "unbekannt" : d.page_count} · Hover/Klick für Text</span>
      </div>
      <div class="form-row" style="margin:0;">
        <select onchange="assignDocCase('${d.id}', this.value)" aria-label="Vorgang zuordnen">${caseOptions}</select>
        <button type="button" onclick="reextractDoc('${d.id}')">Extrahieren</button>
        <button type="button" class="danger" onclick="deleteDoc('${d.id}')">Löschen</button>
      </div>
    </li>`;
  }).join("");
}

const CONTACT_LABELS = {
  name: "Name",
  organization: "Organisation",
  phone: "Telefon",
  fax: "Fax",
  email: "E-Mail",
  address: "Anschrift",
};

function renderContacts() {
  const ul = $("contacts-list");
  if (!state.contacts.length) {
    ul.innerHTML = "<li>Keine Kontakte vorhanden.</li>";
    return;
  }
  ul.innerHTML = state.contacts.map((c) => {
    const source = state.documents.find((d) => d.id === c.document_id);
    return `
    <li style="align-items:flex-start;">
      <div style="flex:1;min-width:260px;">
        <div class="form-row">
          ${Object.entries(CONTACT_LABELS).map(([field, label]) => `
            <input id="ct-${field}-${c.id}" type="text" value="${escapeHtml(c[field] || "")}" placeholder="${label}" aria-label="${label}" />`).join("")}
        </div>
        ${source
          ? `<button type="button" onclick="previewContactSource('${c.id}')">Dokumenttext anzeigen</button>
             <span class="hint">Quelle: ${escapeHtml(source.filename)} · Genaue Fundstelle nicht gespeichert</span>`
          : `<span class="hint">${c.document_id ? "Quelldokument nicht verfügbar." : "Keine Dokumentquelle zugeordnet."}</span>`}
      </div>
      <div style="display:flex;gap:0.35rem;flex-wrap:wrap;">
        <button type="button" class="primary" onclick="saveContact('${c.id}')">Speichern</button>
        <a href="/api/v1/contacts/${c.id}/export.vcf"><button type="button">vCard</button></a>
        <button type="button" class="danger" onclick="deleteContact('${c.id}')">Löschen</button>
      </div>
    </li>
  `;
  }).join("");
}

window.previewContactSource = (id) => {
  const contact = state.contacts.find((c) => c.id === id);
  const source = state.documents.find((d) => d.id === contact?.document_id);
  if (!source) {
    showBanner("Quelldokument nicht verfügbar.", true);
    return;
  }
  previewDocText(source.id, source.filename, true);
};

window.saveContact = async (id) => {
  const body = Object.fromEntries(
    Object.keys(CONTACT_LABELS).map((field) => [field, $(`ct-${field}-${id}`).value])
  );
  try {
    await api(`/contacts/${id}`, { method: "PATCH", body: JSON.stringify(body) });
    showBanner("Kontakt gespeichert.");
    await refreshAll();
  } catch (err) {
    showBanner(err.message, true);
  }
};

window.deleteContact = async (id) => {
  if (!confirm("Kontakt wirklich löschen?")) return;
  try {
    await api(`/contacts/${id}`, { method: "DELETE" });
    await refreshAll();
  } catch (err) {
    showBanner(err.message, true);
  }
};

$("contact-add-btn").addEventListener("click", async () => {
  try {
    await api("/contacts", { method: "POST", body: JSON.stringify({}) });
    await refreshAll();
  } catch (err) {
    showBanner(err.message, true);
  }
});

function renderReview() {
  const ul = $("review-list");
  if (!state.review.length) {
    ul.innerHTML = "<li>Keine offenen Prüfungen.</li>";
    return;
  }
  const filterMode = ($("review-filter") && $("review-filter").value) || "all";
  const visible = state.review.filter((r) => {
    if (filterMode === "hints") return r.is_form_hint;
    if (filterMode === "dated") return r.claim_type === "deadline" && Boolean(r.normalized_value);
    return !r.is_form_hint;
  });
  const hiddenCount = filterMode === "all" ? state.review.length - visible.length : 0;
  const hiddenNote = hiddenCount
    ? `<li class="hint">${hiddenCount} allgemeine Ausfüllhinweise ausgeblendet (Filter „Nur Ausfüllhinweise“).</li>`
    : "";
  if (!visible.length) {
    ul.innerHTML = hiddenNote || `<li class="hint">${filterMode === "dated" ? "Keine offenen Aufgaben mit Zieldatum. Wähle Filter 'Alle offenen Aussagen', um alle Aussagen zu sehen." : "Keine offenen Prüfungen."}</li>`;
    return;
  }
  const sortMode = ($("review-sort") && $("review-sort").value) || "document";
  const sorted = [...visible].sort((a, b) => {
    if (sortMode === "deadline") {
      const ad = a.claim_type === "deadline" ? 0 : 1;
      const bd = b.claim_type === "deadline" ? 0 : 1;
      if (ad !== bd) return ad - bd;
      return (a.normalized_value || "9999-12-31").localeCompare(b.normalized_value || "9999-12-31");
    }
    if (sortMode === "date") {
      return (a.normalized_value || "9999-12-31").localeCompare(b.normalized_value || "9999-12-31");
    }
    const fc = String(a.filename || "").localeCompare(String(b.filename || ""));
    if (fc !== 0) return fc;
    return (a.page_number || 0) - (b.page_number || 0);
  });

  ul.innerHTML = sorted.map((r) => `
    <li style="align-items:flex-start;">
      <div style="flex:1;min-width:260px;">
        <div style="display:flex;align-items:center;gap:0.4rem;flex-wrap:wrap;margin-bottom:0.3rem;">
          <input type="checkbox" class="review-cb" value="${r.id}" aria-label="Eintrag markieren" />
          <span class="badge ${escapeHtml(r.origin_category)}">${escapeHtml(r.origin_category)}</span>
          <span class="badge ${r.claim_type === "deadline" ? "conflict" : ""}">${escapeHtml(r.claim_type)}</span>
          <span class="hint" style="cursor:pointer;text-decoration:underline;"
            onmouseenter="previewDocText('${r.document_id}', '${escapeHtml(r.filename).replace(/'/g, "\\'")}', false, '${escapeHtml(r.raw_text.slice(0, 80)).replace(/'/g, "\\'")}')"
            onmouseleave="hideDocPreviewIfUnpinned()"
            onclick="previewDocText('${r.document_id}', '${escapeHtml(r.filename).replace(/'/g, "\\'")}', true, '${escapeHtml(r.raw_text.slice(0, 80)).replace(/'/g, "\\'")}')">
            Quelle: ${escapeHtml(r.filename)} · ${r.source_type === "paperless" || r.page_number == null ? "Seite unbekannt" : `Seite ${r.page_number}`} (Hover/Klick)
          </span>
        </div>
        ${r.line_hint === "ai_unverified" ? `<div class="hint">⚠ KI-Text steht nicht wörtlich im Dokument – vor Übernahme prüfen.</div>` : ""}
        <div class="form-row" style="margin:0.25rem 0;">
          <input id="rv-title-${r.id}" type="text" value="${escapeHtml(r.suggested_title || r.raw_text)}" style="flex:1;min-width:220px;" aria-label="Aufgabentitel" />
          <input id="rv-due-${r.id}" type="date" value="${escapeHtml(r.normalized_value || "")}" aria-label="Zieldatum" />
          ${r.suggested_date ? `<button type="button" onclick="document.getElementById('rv-due-${r.id}').value='${escapeHtml(r.suggested_date)}'">Vorschlag übernehmen: ${escapeHtml(r.suggested_date.split("-").reverse().join("."))}</button>
          <span class="hint">Aus unvollständiger Angabe abgeleitet – bitte im Dokument prüfen.</span>` : ""}
        </div>
      </div>
      <div style="display:flex;gap:0.35rem;flex-wrap:wrap;">
        <button type="button" class="primary" onclick="reviewClaim('${r.id}', 'confirmed', true)">Bestätigen + Aufgabe</button>
        <button type="button" onclick="reviewClaim('${r.id}', 'rejected', false)">Ablehnen</button>
        <button type="button" class="danger" onclick="deleteClaim('${r.id}')">Löschen</button>
      </div>
    </li>
  `).join("") + hiddenNote;
}

function renderTasks() {
  const ul = $("tasks-list");
  if (!state.tasks.length) {
    ul.innerHTML = "<li>Keine Aufgaben vorhanden.</li>";
    return;
  }
  const sortedTasks = [...state.tasks].sort((a, b) => {
    const ad = a.due_date || "9999-12-31";
    const bd = b.due_date || "9999-12-31";
    return ad.localeCompare(bd);
  });
  ul.innerHTML = sortedTasks.map((t) => `
    <li>
      <div>
        ${t.due_date ? '<span class="badge conflict">Stichtag</span>' : ""}
        ${t.source_claim_id && !t.confirmed_by_user ? '<span class="badge">Ungeprüft</span>' : ""}
        <span class="badge ${escapeHtml(t.origin_category)}">${escapeHtml(t.origin_category)}</span>
        <span class="badge">${escapeHtml(t.status)}</span>
        <strong>${escapeHtml(t.title)}</strong>
        <span class="hint">${t.due_date ? `Fällig: ${escapeHtml(t.due_date)}` : "Kein Datum"}</span>
      </div>
      <div>
        <button type="button" class="primary" onclick="openTaskDetails('${t.id}')">Details / Notizen</button>
        ${t.status !== "done"
          ? `<button type="button" onclick="setTaskStatus('${t.id}', 'done')">Erledigen</button>`
          : `<button type="button" onclick="setTaskStatus('${t.id}', 'open')">Wieder öffnen</button>`}
        <button type="button" class="danger" onclick="deleteTask('${t.id}')">Löschen</button>
      </div>
    </li>
  `).join("");
}

function renderContradictions() {
  const ul = $("contradictions-list");
  if (!state.contradictions.length) {
    ul.innerHTML = "<li>Keine Widersprüche erkannt.</li>";
    return;
  }
  ul.innerHTML = state.contradictions.map((c) => `
    <li>
      <div>
        <span class="badge conflict">Konflikt</span>
        <strong>${escapeHtml(c.summary)}</strong>
      </div>
      <span class="badge">${escapeHtml(c.status)}</span>
    </li>
  `).join("");
}

const discardedDatesHint = (res) =>
  res.ai_dates_discarded
    ? ` ${res.ai_dates_discarded} unbelegte KI-Datumswerte verworfen – bitte Fristen im Dokument prüfen.`
    : "";

window.indexCase = async (caseId) => {
  try {
    showBanner("Vorgang wird indexiert...");
    const res = await api(`/cases/${caseId}/index`, { method: "POST", body: JSON.stringify({}) });
    showBanner(
      `Indexiert: ${res.documents_indexed} Dokument(e), ${res.claims_created} Claims (${res.ai_claims_created} KI), ${res.auto_tasks_created} Auto-Aufgaben, ${res.contacts_created} neue Kontakte. KI: ${[...new Set(res.ai_statuses)].join(", ") || "nicht ausgeführt"}.${discardedDatesHint(res)}${res.ai_errors.length ? ` KI bei ${res.ai_errors.length} Dokument(en) fehlgeschlagen (nur Regel-Ergebnisse gespeichert): ${res.ai_errors[0]}` : ""}`,
      res.ai_errors.length > 0
    );
    await refreshAll();
  } catch (err) {
    showBanner(err.message, true);
  }
};

window.toggleCaseAi = async (id, nextVal) => {
  await api(`/cases/${id}`, { method: "PATCH", body: JSON.stringify({ ai_processing_allowed: nextVal }) });
  showBanner(nextVal ? "KI für diesen Vorgang freigegeben." : "KI für diesen Vorgang gesperrt.");
  await refreshAll();
};

let ocrPinned = false;
let ocrRequest = 0;

window.previewDocText = async (id, filename, pin, highlightSnippet = "") => {
  if (ocrPinned && !pin) return;
  const request = ++ocrRequest;
  const overlay = $("ocr-overlay");
  const titleEl = $("ocr-overlay-title");
  const bodyEl = $("ocr-overlay-body");
  const pdfLink = $("ocr-open-pdf");
  const docMeta = state.documents.find((d) => d.id === id);
  if (docMeta && docMeta.source_type === "paperless" && docMeta.external_id) {
    pdfLink.href = `/api/v1/documents/${id}/paperless-pdf`;
    pdfLink.hidden = false;
  } else {
    pdfLink.hidden = true;
  }
  if (pin) ocrPinned = true;
  titleEl.textContent = `${pin ? "OCR (fixiert): " : "OCR-Vorschau: "}${filename}`;
  bodyEl.textContent = "Lade erkannten Text...";
  overlay.hidden = false;
  try {
    const res = await api(`/documents/${id}/text`);
    if (request !== ocrRequest) return;
    if (!res.pages.length) {
      bodyEl.textContent = "Noch kein extrahierter Text vorhanden.";
      return;
    }
    const fullText = res.pages
      .map((p) => `--- ${docMeta?.source_type === "paperless" ? "Dokumenttext, Seite unbekannt" : `Seite ${p.page_number}`} (${p.method}, Qualität: ${p.quality_score ?? "-"}) ---\n${p.text_content}`)
      .join("\n\n");
    const needle = String(highlightSnippet || "").trim();
    if (needle) {
      const escapedFull = escapeHtml(fullText);
      const escapedNeedle = escapeHtml(needle);
      const idx = escapedFull.toLowerCase().indexOf(escapedNeedle.toLowerCase());
      if (idx !== -1) {
        bodyEl.innerHTML =
          escapedFull.slice(0, idx) +
          `<mark id="ocr-hit" style="background:#fde047;color:#111;padding:0.1rem 0.2rem;border-radius:3px;">${escapedFull.slice(idx, idx + escapedNeedle.length)}</mark>` +
          escapedFull.slice(idx + escapedNeedle.length);
        const hit = document.getElementById("ocr-hit");
        if (hit) hit.scrollIntoView({ block: "center" });
        return;
      }
    }
    bodyEl.textContent = fullText;
  } catch (err) {
    if (request === ocrRequest) bodyEl.textContent = `Fehler: ${err.message}`;
  }
};

window.hideDocPreviewIfUnpinned = () => {
  if (!ocrPinned) {
    ocrRequest++;
    $("ocr-overlay").hidden = true;
  }
};

$("ocr-overlay-close").addEventListener("click", () => {
  ocrRequest++;
  ocrPinned = false;
  $("ocr-overlay").hidden = true;
});

window.assignDocCase = async (docId, caseId) => {
  try {
    await api(`/documents/${docId}/assign`, {
      method: "POST",
      body: JSON.stringify({ case_id: caseId || null }),
    });
    showBanner(caseId ? "Dokument dem Vorgang zugeordnet." : "Vorgangszuordnung entfernt.");
    await refreshAll();
  } catch (err) {
    showBanner(err.message, true);
  }
};

window.reextractDoc = async (docId) => {
  try {
    const res = await api(`/documents/${docId}/extract`, { method: "POST", body: JSON.stringify({}) });
    showBanner(`Extraktion fertig: ${res.claims_created} Claims, KI: ${res.ai_status} (${res.ai_claims_created} KI-Claims).${discardedDatesHint(res)}${res.ai_error ? ` ${res.ai_error}` : ""}`, Boolean(res.ai_error));
    await refreshAll();
  } catch (err) {
    showBanner(err.message, true);
  }
};

window.deleteCase = async (id) => {
  if (!confirm("Diesen Vorgang mit Dokumenten, Aufgaben und Anhängen wirklich löschen?")) return;
  await api(`/cases/${id}`, { method: "DELETE" });
  showBanner("Vorgang inkl. Dokumenten gelöscht.");
  await refreshAll();
};

window.deleteDoc = async (id) => {
  if (!confirm("Dieses Dokument mit Text, Aussagen und daraus entstandenen Aufgaben und Anhängen wirklich löschen?")) return;
  await api(`/documents/${id}`, { method: "DELETE" });
  showBanner("Dokument gelöscht.");
  await refreshAll();
};

window.deleteClaim = async (id) => {
  if (!confirm("Diesen Prüf-Eintrag und daraus entstandene Aufgaben und Anhänge wirklich löschen?")) return;
  await api(`/claims/${id}`, { method: "DELETE" });
  showBanner("Prüf-Eintrag gelöscht.");
  await refreshAll();
};

window.deleteTask = async (id) => {
  if (!confirm("Diese Aufgabe und ihre Anhänge wirklich löschen?")) return;
  await api(`/tasks/${id}`, { method: "DELETE" });
  showBanner("Aufgabe gelöscht.");
  await refreshAll();
};

window.openTaskDetails = async (taskId) => {
  const task = state.tasks.find((t) => t.id === taskId);
  if (!task) return;
  $("td-id").value = task.id;
  $("td-title").value = task.title || "";
  $("td-due").value = task.due_date || "";
  $("td-priority").value = task.priority || "medium";
  $("td-status").value = task.status || "open";
  $("td-desc").value = task.description || "";
  $("task-overlay").hidden = false;
  await loadTaskAttachments(taskId);
};

async function loadTaskAttachments(taskId) {
  const ul = $("td-att-list");
  try {
    const res = await api(`/tasks/${taskId}/attachments`);
    if (!res.items.length) {
      ul.innerHTML = "<li class='hint'>Noch keine Anhänge vorhanden.</li>";
      return;
    }
    ul.innerHTML = res.items.map((a) => `
      <li>
        <a href="/api/v1/attachments/${a.id}" target="_blank" rel="noopener">${escapeHtml(a.filename)}</a>
        <span class="hint">${escapeHtml(String(a.created_at || "").slice(0, 10))}</span>
      </li>
    `).join("");
  } catch (err) {
    ul.innerHTML = `<li class='hint'>Fehler: ${escapeHtml(err.message)}</li>`;
  }
}

$("task-overlay-close").addEventListener("click", () => { $("task-overlay").hidden = true; });
$("td-save-btn").addEventListener("click", async () => {
  const taskId = $("td-id").value;
  if (!taskId) return;
  try {
    await api(`/tasks/${taskId}`, {
      method: "PATCH",
      body: JSON.stringify({
        title: $("td-title").value.trim(),
        due_date: $("td-due").value.trim() || null,
        priority: $("td-priority").value,
        status: $("td-status").value,
        description: $("td-desc").value,
        reason: "Details/Notizen in der UI aktualisiert",
      }),
    });
    showBanner("Aufgabendetails & Notizen gespeichert.");
    await refreshAll();
  } catch (err) {
    showBanner(err.message, true);
  }
});
$("td-att-upload-btn").addEventListener("click", async () => {
  const taskId = $("td-id").value;
  const fileInput = $("td-att-file");
  const file = fileInput.files && fileInput.files[0];
  if (!taskId || !file) {
    showBanner("Bitte zuerst eine Datei auswählen.", true);
    return;
  }
  try {
    const b64 = await fileToBase64(file);
    await api(`/tasks/${taskId}/attachments`, {
      method: "POST",
      body: JSON.stringify({ filename: file.name, content_base64: b64 }),
    });
    fileInput.value = "";
    showBanner("Anhang gespeichert.");
    await loadTaskAttachments(taskId);
  } catch (err) {
    showBanner(err.message, true);
  }
});

window.editTask = async (id, currentTitle, currentDue) => {
  const newTitle = prompt("Aufgabentitel:", currentTitle);
  if (newTitle === null) return;
  const newDue = prompt("Fälligkeitsdatum (JJJJ-MM-TT, leer für kein Datum):", currentDue);
  if (newDue === null) return;
  try {
    await api(`/tasks/${id}`, {
      method: "PATCH",
      body: JSON.stringify({
        title: newTitle.trim() || currentTitle,
        due_date: newDue.trim() || null,
        reason: "Manuell in der UI bearbeitet",
      }),
    });
    showBanner("Aufgabe aktualisiert.");
    await refreshAll();
  } catch (err) {
    showBanner(err.message, true);
  }
};

window.reviewClaim = async (id, decision, createTask) => {
  const titleEl = $(`rv-title-${id}`);
  const dueEl = $(`rv-due-${id}`);
  const payload = { decision, create_task: createTask };
  if (createTask) {
    if (titleEl && titleEl.value.trim()) payload.task_title = titleEl.value.trim();
    if (dueEl) payload.due_date = dueEl.value.trim() || null;
  }
  await api(`/claims/${id}/review`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
  showBanner(decision === "confirmed" ? "Aussage bestätigt und Aufgabe angelegt." : "Aussage abgelehnt.");
  await refreshAll();
};

$("review-sort").addEventListener("change", renderReview);
$("review-filter").addEventListener("change", renderReview);
$("review-select-all").addEventListener("change", (e) => {
  document.querySelectorAll(".review-cb").forEach((cb) => { cb.checked = e.target.checked; });
});
$("review-delete-selected-btn").addEventListener("click", async () => {
  const ids = Array.from(document.querySelectorAll(".review-cb:checked")).map((cb) => cb.value);
  if (!ids.length) {
    showBanner("Bitte zuerst Einträge markieren.", true);
    return;
  }
  if (!confirm(`${ids.length} markierte Einträge und zugehörige Aufgaben und Anhänge wirklich löschen?`)) return;
  const res = await api("/claims/bulk-delete", { method: "POST", body: JSON.stringify({ claim_ids: ids }) });
  $("review-select-all").checked = false;
  showBanner(`${res.deleted} Einträge gelöscht.`);
  await refreshAll();
});
$("review-clear-all-btn").addEventListener("click", async () => {
  if (!confirm("Alle offenen Prüfungen und zugehörige Aufgaben und Anhänge wirklich löschen?")) return;
  const res = await api("/review/queue", { method: "DELETE" });
  $("review-select-all").checked = false;
  showBanner(`Review-Queue geleert (${res.deleted} Einträge entfernt).`);
  await refreshAll();
});

window.setTaskStatus = async (id, status) => {
  const reason = status === "open" ? "Manuell wieder geöffnet" : "Status aktualisiert";
  try {
    await api(`/tasks/${id}`, { method: "PATCH", body: JSON.stringify({ status, reason }) });
    showBanner("Aufgabenstatus aktualisiert.");
    await refreshAll();
  } catch (err) {
    showBanner(err.message, true);
  }
};

async function runDirectoryScan() {
  try {
    const res = await api("/imports/directory", { method: "POST", body: JSON.stringify({}) });
    await refreshAll();
    showBanner(
      `Scan: ${res.imported} neu importiert, ${res.duplicates} Duplikate, ${res.errors.length} Fehler.${res.errors.length ? ` ${res.errors.join("; ")}` : ""}`,
      res.errors.length > 0
    );
  } catch (err) {
    showBanner(err.message, true);
  }
}

async function loadPaperlessPreview() {
  try {
    const q = encodeURIComponent(($("paperless-search").value || "").trim());
    const res = await api(`/imports/paperless/preview?query=${q}`);
    const picker = $("paperless-picker");
    picker.hidden = false;
    const ul = $("paperless-preview-list");
    if (!res.items.length) {
      ul.innerHTML = "<li>Keine passenden Dokumente in Paperless gefunden.</li>";
      return;
    }
    ul.innerHTML = res.items.map((it) => `
      <li>
        <label style="display:flex;align-items:center;gap:0.5rem;">
          <input type="checkbox" class="pl-doc-cb" value="${escapeHtml(it.external_id)}" ${it.already_imported ? "disabled" : ""} />
          <span>
            <strong>${escapeHtml(it.title)}</strong>
            <span class="hint">(${escapeHtml(it.filename)}${it.document_date ? ` · ${escapeHtml(String(it.document_date).slice(0, 10))}` : ""})</span>
            ${it.already_imported ? '<span class="badge direct">Bereits importiert</span>' : ""}
          </span>
        </label>
      </li>
    `).join("");
    showBanner(`${res.items.length} Dokument(e) in Paperless gefunden. Bitte gewünschte auswählen.`);
  } catch (err) {
    showBanner(err.message, true);
  }
}

async function importSelectedPaperless() {
  const ids = Array.from(document.querySelectorAll(".pl-doc-cb:checked")).map((cb) => cb.value);
  if (!ids.length) {
    showBanner("Bitte mindestens ein Paperless-Dokument auswählen.", true);
    return;
  }
  try {
    const res = await api("/imports/paperless", {
      method: "POST",
      body: JSON.stringify({
        document_ids: ids,
        case_id: $("paperless-target-case").value || null,
      }),
    });
    showBanner(`Paperless: ${res.imported} neu importiert, ${res.duplicates} Duplikate.`);
    await refreshAll();
    await loadPaperlessPreview();
  } catch (err) {
    showBanner(err.message, true);
  }
}

async function testAiConnection() {
  try {
    const res = await api("/ai/test", { method: "POST", body: JSON.stringify({}) });
    showBanner(res.message, !res.ok);
  } catch (err) {
    showBanner(err.message, true);
  }
}

$("quick-scan-btn").addEventListener("click", runDirectoryScan);
$("settings-scan-btn").addEventListener("click", runDirectoryScan);
$("quick-paperless-btn").addEventListener("click", async () => {
  try {
    const res = await api("/imports/paperless", { method: "POST", body: JSON.stringify({}) });
    showBanner(`Paperless-Sync (Filter aktiv): ${res.imported} neu importiert, ${res.duplicates} Duplikate.`);
    await refreshAll();
  } catch (err) {
    showBanner(err.message, true);
  }
});
$("settings-paperless-btn").addEventListener("click", loadPaperlessPreview);
$("paperless-refresh-btn").addEventListener("click", loadPaperlessPreview);
$("paperless-import-selected-btn").addEventListener("click", importSelectedPaperless);
$("settings-ai-test-btn").addEventListener("click", testAiConnection);
$("settings-ai-log-btn").addEventListener("click", async () => {
  const request = ++ocrRequest;
  try {
    const res = await api("/ai/debug-log");
    if (request !== ocrRequest) return;
    ocrPinned = true;
    const overlay = $("ocr-overlay");
    $("ocr-overlay-title").textContent = "KI-Debug-Log (letzte 100 Einträge)";
    $("ocr-open-pdf").hidden = true;
    $("ocr-overlay-body").textContent = res.lines.length
      ? res.lines.join("\n")
      : "Noch keine KI-Debug-Einträge vorhanden.";
    overlay.hidden = false;
  } catch (err) {
    showBanner(err.message, true);
  }
});

$("shutdown-btn").addEventListener("click", async () => {
  if (!confirm("Anwendung wirklich vollständig beenden?")) return;
  try {
    await api("/shutdown", { method: "POST", body: JSON.stringify({}) });
  } catch {}
  showBanner("Anwendung wurde beendet. Du kannst dieses Browser-Fenster jetzt schließen.");
});

$("settings-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const payload = {
      port: Number($("opt-port").value),
      watch_dir: $("opt-watch-dir").value.trim(),
      watch_interval_seconds: Number($("opt-watch-interval").value),
      auto_extract: $("opt-auto-extract").checked,
      auto_create_direct_deadline_tasks: $("opt-auto-tasks").checked,
      ocr_enabled: $("opt-ocr-enabled").checked,
      ocr_language: $("opt-ocr-lang").value.trim() || "deu",
      tesseract_path: $("opt-tesseract-path").value.trim() || "tesseract",
      ai_provider: $("opt-ai-provider").value,
      ai_enabled_globally: $("opt-ai-enabled").checked,
      foundry_endpoint: $("opt-foundry-endpoint").value.trim(),
      foundry_deployment: $("opt-foundry-deployment").value.trim() || "gpt-4o-mini",
      foundry_custom_instructions: $("opt-foundry-instructions").value.trim(),
      ai_debug_log: $("opt-ai-debug-log").checked,
      paperless_enabled: $("opt-paperless-enabled").checked,
      paperless_url: $("opt-paperless-url").value.trim(),
      paperless_tag_ids: $("opt-paperless-tags").value.trim(),
      paperless_storage_path_ids: $("opt-paperless-paths").value.trim(),
    };
    const foundryKey = $("opt-foundry-key").value.trim();
    const paperlessToken = $("opt-paperless-token").value.trim();
    if (foundryKey) payload.foundry_api_key = foundryKey;
    if (paperlessToken) payload.paperless_token = paperlessToken;

    await api("/settings", { method: "PATCH", body: JSON.stringify(payload) });
    showBanner("Einstellungen gespeichert; eingegebene Zugangsdaten liegen im System-Schlüsselbund.");
    await refreshAll();
  } catch (err) {
    showBanner(err.message, true);
  }
});

$("case-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/cases", {
      method: "POST",
      body: JSON.stringify({ title: $("case-title").value, category: $("case-category").value }),
    });
    $("case-title").value = "";
    showBanner("Vorgang angelegt.");
    await refreshAll();
  } catch (err) {
    showBanner(err.message, true);
  }
});

function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1] || "");
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

$("import-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const fileInput = $("import-file");
    const file = fileInput.files && fileInput.files[0];
    const payload = { case_id: $("import-case").value || null };
    if (file) {
      payload.filename = file.name;
      payload.content_base64 = await fileToBase64(file);
    } else {
      payload.filename = $("import-filename").value || "dokument.txt";
      payload.content = $("import-content").value;
    }
    const res = await api("/imports/local", { method: "POST", body: JSON.stringify(payload) });
    fileInput.value = "";
    showBanner(res.created
      ? `Importiert (${res.extraction ? res.extraction.claims_created : 0} Claims, ${res.extraction ? res.extraction.auto_tasks_created : 0} Auto-Aufgaben).`
      : (res.extraction ? "Vorher fehlgeschlagenes Dokument erneut verarbeitet." : "Duplikat erkannt – keine neuen Aufgaben erzeugt."));
    await refreshAll();
  } catch (err) {
    showBanner(err.message, true);
  }
});

$("task-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/tasks", {
      method: "POST",
      body: JSON.stringify({
        case_id: $("task-case").value || null,
        title: $("task-title").value,
        due_date: $("task-due").value || null,
        origin_category: $("task-origin").value,
      }),
    });
    $("task-title").value = "";
    $("task-due").value = "";
    showBanner("Aufgabe angelegt.");
    await refreshAll();
  } catch (err) {
    showBanner(err.message, true);
  }
});

const HELP_TOPICS = {
  theme: {
    title: "Theme & Darstellung",
    html: "<p>Wähle ein Farb-Theme und schalte zwischen Light und Dark Mode um. Auswahl wird lokal im Browser gespeichert.</p>",
  },
  case_category: {
    title: "Vorgang & Kategorie",
    html: "<p>Ein Vorgang bündelt Dokumente, Fristen, Aufgaben und Widersprüche. Neue Vorgänge starten immer mit <strong>KI: gesperrt</strong>.</p>",
  },
  import_doc: {
    title: "Dokument importieren",
    html: "<p>Wähle eine Datei (.txt, .md, .pdf) oder füge Text direkt ein. Danach laufen Duplikatprüfung, Extraktion, Widerspruchserkennung und optional Auto-Aufgaben.</p>",
  },
  task_origin: {
    title: "Herkunftskategorien",
    html: "<ul><li><strong>direct:</strong> Steht wörtlich im Dokument.</li><li><strong>derived:</strong> Fachlich abgeleitet.</li><li><strong>ai_recommendation:</strong> Nicht dokumentierte Empfehlung.</li></ul>",
  },
  opt_port: {
    title: "Netzwerk & Start-Port",
    html: "<p>Standard ist <strong>18420</strong> statt 8000, um Konflikte zu vermeiden. Ist der Port belegt, probiert die App automatisch <code>Port + 1</code> (bis +19).</p>",
  },
  opt_watcher: {
    title: "Automatischer Ordner-Import",
    html: "<p>Trage einen lokalen Eingangsordner ein. Alle neuen Dateien werden im angegebenen Intervall automatisch importiert, per SHA-256 dedupliziert und verarbeitet. <code>0</code> = nur manuell.</p>",
  },
  opt_ocr: {
    title: "Lokale OCR (Tesseract) – Installation",
    html: "<p>Für gescannte Seiten muss Tesseract lokal installiert sein:</p><ul><li><strong>Windows-Installer (UB Mannheim):</strong> <a href=\"https://github.com/UB-Mannheim/tesseract/wiki\" target=\"_blank\" rel=\"noopener\">github.com/UB-Mannheim/tesseract/wiki</a></li><li><strong>Offizielle Doku:</strong> <a href=\"https://tesseract-ocr.github.io/\" target=\"_blank\" rel=\"noopener\">tesseract-ocr.github.io</a></li><li>Bei der Installation unter <em>Additional language data</em> unbedingt <strong>German (deu)</strong> aktivieren.</li><li>Standardpfad Windows: <code>C:\\Program Files\\Tesseract-OCR\\tesseract.exe</code></li></ul>",
  },
  opt_ai: {
    title: "KI-Provider & Modellempfehlungen (Skala 0–10)",
    html: null,
  },
  opt_paperless: {
    title: "Paperless-ngx Anbindung",
    html: "<p>Trage die URL deiner Paperless-Instanz und deinen <strong>API-Token</strong> ein. Zugangsdaten benötigen einen verfügbaren System-Schlüsselbund oder eine Umgebungsvariable. Über <strong>Paperless-Dokumente laden</strong> kannst du Dokumente auswählen.</p>",
  },
};

const MODEL_GUIDE = [
  { id: "gpt-5", name: "GPT-5 / GPT-5.1", score: "10/10", fit: "Sehr hoch – komplexe Bescheide, Querverweise & implizite Fristen.", pros: "Herausragende Extraktions- & Schlussfolgerungsqualität auf langen deutschen Texten.", cons: "Höhere Tokenkosten und etwas längere Antwortzeit." },
  { id: "o3", name: "o3 / o4-mini", score: "9/10", fit: "Hoch – besonders stark bei Widersprüchen & Frist-Logik.", pros: "Präzises mehrstufiges Denken bei komplexen Paragraphen.", cons: "Langsamere Reasoning-Latenz, für simple Listen oft überdimensioniert." },
  { id: "gpt-5-mini", name: "GPT-5-mini", score: "9/10", fit: "Sehr ausgewogen für den Produktivalltag.", pros: "Sehr gutes Preis-/Leistungsverhältnis, schnell, starkes JSON-Schema.", cons: "Bei extrem verschachtelten Gutachten leicht hinter GPT-5." },
  { id: "gpt-4.1", name: "GPT-4.1", score: "8/10", fit: "Gut – zuverlässige Struktur-Extraktion (etwas ältere Generation).", pros: "Großes Kontextfenster, stabile Schema-Treue.", cons: "Von neueren GPT-5-Modellen bei Nuancen überholt." },
  { id: "gpt-4o", name: "GPT-4o", score: "8/10", fit: "Gut – bewährt für gemischte Dokumente.", pros: "Breit verfügbar, gute Deutsch-Qualität.", cons: "Kosten höher als neuere mini-Modelle." },
  { id: "gpt-4.1-mini", name: "GPT-4.1-mini", score: "7/10", fit: "Ordentlich für Standard-Schreiben und schnelle Vorsortierung.", pros: "Günstig und schnell.", cons: "Übersieht gelegentlich implizite Fristen oder Querverweise." },
  { id: "gpt-4o-mini", name: "GPT-4o-mini", score: "7/10", fit: "Solider Einstieg für einfache Strukturdaten.", pros: "Sehr niedrige Kosten und schnelle Antwort.", cons: "Bei langen Scans oder mehrdeutigen Fristen fehleranfälliger." },
  { id: "mistral-llama", name: "Mistral Large / Llama 3.3", score: "6/10", fit: "Alternative bei Fokus auf Open-Weights / EU-Hosting.", pros: "Gute Datenhoheit bei lokalem oder EU-Betrieb.", cons: "Strikte JSON-Schema-Treue und Deutsch-Feinheiten schwanken." },
  { id: "gpt-3.5", name: "GPT-3.5-Turbo", score: "3/10", fit: "Nur bedingt geeignet (veraltet).", pros: "Sehr günstig.", cons: "Hohe Fehlerquote bei Fristen, Kontext & strukturierten Ausgaben." },
];

window.showModelDetail = (id) => {
  const m = MODEL_GUIDE.find((x) => x.id === id);
  if (!m) return;
  const ov = $("model-detail-overlay");
  $("model-detail-title").textContent = `${m.name} (${m.score})`;
  $("model-detail-body").innerHTML =
    `<p><strong>Eignung:</strong> ${escapeHtml(m.fit)}</p>` +
    `<p><strong>Vorteile:</strong> ${escapeHtml(m.pros)}</p>` +
    `<p><strong>Nachteile:</strong> ${escapeHtml(m.cons)}</p>`;
  ov.style.top = "8rem";
  ov.style.right = "calc(1.5rem + min(375px, 90vw))";
  ov.hidden = false;
};

$("model-detail-close").addEventListener("click", () => { $("model-detail-overlay").hidden = true; });

function buildModelGuideHtml() {
  const items = MODEL_GUIDE.map(
    (m) => `<li style="cursor:pointer;" onmouseenter="showModelDetail('${m.id}')" onclick="showModelDetail('${m.id}')"><strong>${escapeHtml(m.name)}</strong> – <span class="badge">${m.score}</span></li>`
  ).join("");
  return `<p>Standard ist <code>none</code> (rein lokal). Trage bei Microsoft Foundry deinen <strong>Deployment-Namen</strong> ein. Fahre mit der Maus über ein Modell für Details (Vor-/Nachteile):</p><ul>${items}</ul><p>Danach mit <strong>KI-Verbindung testen</strong> prüfen.</p>`;
}

HELP_TOPICS.opt_ai.html = buildModelGuideHtml();

function initHelpOverlay() {
  const overlay = $("help-overlay");
  const handle = $("help-overlay-handle");
  const titleEl = $("help-overlay-title");
  const bodyEl = $("help-overlay-body");
  const closeBtn = $("help-overlay-close");

  document.querySelectorAll(".help-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const topic = HELP_TOPICS[btn.dataset.help];
      if (!topic) return;
      titleEl.textContent = `Hilfe: ${topic.title}`;
      bodyEl.innerHTML = topic.html;
      overlay.hidden = false;
    });
  });

  closeBtn.addEventListener("click", () => { overlay.hidden = true; });
  overlay.addEventListener("keydown", (e) => {
    if (e.key === "Escape") overlay.hidden = true;
  });

  let dragging = false;
  let offsetX = 0;
  let offsetY = 0;
  handle.addEventListener("pointerdown", (e) => {
    if (e.target === closeBtn) return;
    dragging = true;
    const rect = overlay.getBoundingClientRect();
    offsetX = e.clientX - rect.left;
    offsetY = e.clientY - rect.top;
    overlay.style.right = "auto";
    overlay.style.left = `${rect.left}px`;
    overlay.style.top = `${rect.top}px`;
    handle.setPointerCapture(e.pointerId);
  });
  handle.addEventListener("pointermove", (e) => {
    if (!dragging) return;
    const maxLeft = Math.max(0, window.innerWidth - overlay.offsetWidth);
    const maxTop = Math.max(0, window.innerHeight - 40);
    overlay.style.left = `${Math.min(Math.max(0, e.clientX - offsetX), maxLeft)}px`;
    overlay.style.top = `${Math.min(Math.max(0, e.clientY - offsetY), maxTop)}px`;
  });
  handle.addEventListener("pointerup", () => { dragging = false; });
  handle.addEventListener("pointercancel", () => { dragging = false; });
}

function initQrScanner() {
  const overlay = $("qr-overlay");
  const openBtn = $("qr-open-btn");
  const closeBtn = $("qr-overlay-close");
  const captureBtn = $("qr-capture-btn");
  const fileInput = $("qr-file-input");
  const canvas = $("qr-canvas");
  const statusEl = $("qr-status");
  const resultRow = $("qr-result-row");
  const resultInput = $("qr-result-input");
  const copyBtn = $("qr-copy-btn");
  const openLink = $("qr-open-link");

  function showQrResult(text) {
    resultInput.value = text;
    resultRow.hidden = false;
    if (/^https?:\/\//i.test(text.trim())) {
      openLink.href = text.trim();
      openLink.hidden = false;
    } else {
      openLink.hidden = true;
    }
    statusEl.textContent = "QR-Code erfolgreich erkannt.";
  }

  async function decodeCanvas() {
    if ("BarcodeDetector" in window) {
      try {
        const detector = new BarcodeDetector({ formats: ["qr_code"] });
        const codes = await detector.detect(canvas);
        if (codes.length && codes[0].rawValue) {
          showQrResult(codes[0].rawValue);
          return;
        }
      } catch {}
    }

    if (typeof window.jsQR === "function") {
      try {
        const ctx = canvas.getContext("2d");
        const imageData = ctx.getImageData(0, 0, canvas.width, canvas.height);
        const code = window.jsQR(imageData.data, imageData.width, imageData.height);
        if (code && code.data) {
          showQrResult(code.data);
          return;
        }
        statusEl.textContent = "Kein QR-Code im Bild erkannt. Bitte näher zuschneiden (z. B. Win+Shift+S und Strg+V).";
        return;
      } catch (err) {
        statusEl.textContent = `Fehler beim Erkennen: ${err.message}`;
        return;
      }
    }

    statusEl.textContent = "QR-Decoder konnte nicht geladen werden.";
  }

  async function decodeBlob(blob) {
    const img = new Image();
    img.onload = async () => {
      canvas.width = img.width;
      canvas.height = img.height;
      canvas.getContext("2d").drawImage(img, 0, 0);
      await decodeCanvas();
      URL.revokeObjectURL(img.src);
    };
    img.src = URL.createObjectURL(blob);
  }

  openBtn.addEventListener("click", () => {
    overlay.hidden = !overlay.hidden;
  });
  closeBtn.addEventListener("click", () => {
    overlay.hidden = true;
  });
  copyBtn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(resultInput.value);
      statusEl.textContent = "In die Zwischenablage kopiert.";
    } catch {
      resultInput.select();
      document.execCommand("copy");
      statusEl.textContent = "In die Zwischenablage kopiert.";
    }
  });
  fileInput.addEventListener("change", (e) => {
    const file = e.target.files && e.target.files[0];
    if (file) decodeBlob(file);
  });
  window.addEventListener("paste", (e) => {
    if (overlay.hidden) return;
    const item = Array.from(e.clipboardData?.items || []).find((i) => i.type.startsWith("image/"));
    if (item) {
      const blob = item.getAsFile();
      if (blob) decodeBlob(blob);
    }
  });
  captureBtn.addEventListener("click", async () => {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getDisplayMedia) {
      statusEl.textContent = "Bildschirmaufnahme nicht verfügbar. Nutze Win+Shift+S und Strg+V.";
      return;
    }
    try {
      statusEl.textContent = "Wähle Bildschirm oder Fenster zum Aufnehmen...";
      const stream = await navigator.mediaDevices.getDisplayMedia({ video: true });
      const video = document.createElement("video");
      video.srcObject = stream;
      await video.play();
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      canvas.getContext("2d").drawImage(video, 0, 0);
      stream.getTracks().forEach((t) => t.stop());
      await decodeCanvas();
    } catch (err) {
      statusEl.textContent = `Aufnahme abgebrochen: ${err.message}`;
    }
  });
}

initTheme();
initTabs();
initHelpOverlay();
initQrScanner();
refreshAll();
