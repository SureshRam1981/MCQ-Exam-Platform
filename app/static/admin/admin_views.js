"use strict";
/* Admin portal views: upload, review, publish, users. */
const INFO_CODES = ["NO_EXPLANATION", "OCR_USED", "RENUMBERED"];
const isWarn = (w) => !INFO_CODES.includes(w.code);

const statusBadge = (s) => {
  const cls = { PARSED: "ok", PUBLISHED: "ok", DRAFT: "blue", SUPERSEDED: "", FAILED: "bad",
    RECEIVED: "warn", PROCESSING: "warn" }[s] ?? "";
  return `<span class="badge ${cls}">${esc(s)}</span>`;
};

/* ---------------- Home: upload + imports ---------------- */
async function home() {
  view.innerHTML = `
    <div class="page-head"><div><h1>Imports</h1>
    <p>Upload a PDF of questions, review the parsed draft, fix anything flagged, then publish.</p></div></div>
    <div class="card">
      <h2>1. Upload a PDF</h2>
      <div class="drop" id="drop">
        <span class="icon">📄</span>
        <p><strong>Drop a PDF here</strong> or <button id="pick">choose a file</button></p>
        <input type="file" id="file" accept="application/pdf" hidden>
        <div id="upstat" class="muted"></div>
      </div>
    </div>
    <div class="card"><h2>2. Your imports</h2><div id="list">Loading…</div></div>`;
  const drop = $("#drop"), file = $("#file");
  $("#pick").onclick = () => file.click();
  file.onchange = () => file.files[0] && upload(file.files[0]);
  drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("over"); };
  drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove("over");
    e.dataTransfer.files[0] && upload(e.dataTransfer.files[0]); };
  await renderList();
}

async function upload(f) {
  const st = $("#upstat");
  st.textContent = `Uploading ${f.name}…`;
  const fd = new FormData(); fd.append("file", f);
  try {
    const r = await api("/imports", { method: "POST", body: fd });
    st.textContent = `Uploaded. Parsing in the background…`;
    await waitForParse(r.import_id, st);
  } catch (e) {
    st.textContent = "";
    if (e.code === "DUPLICATE_UPLOAD") toast("That PDF was already imported — see the list below.", true);
    else toast(e.message, true);
  }
}

/* Parsing runs in a worker process; poll until it finishes (or give up and let the list refresh). */
async function waitForParse(importId, st) {
  for (let i = 0; i < 240; i++) {
    const info = await api(`/imports/${importId}`);
    if (info.status === "PARSED") {
      toast("Parsed. Opening review…");
      const list = await api("/imports");
      const me = list.find((x) => x.import_id === importId);
      location.hash = me?.revisions.length ? `#/rev/${me.revisions[0].revision_id}` : "#/";
      return;
    }
    if (info.status === "FAILED") { st.textContent = ""; toast("Parsing failed. See the import list.", true);
      await renderList(); return; }
    await new Promise((r) => setTimeout(r, 1500));
    if (!document.body.contains(st)) return;  // user navigated away
  }
  st.textContent = "Still processing; it will appear in the list below when ready.";
}

async function renderList() {
  const list = await api("/imports");
  clearTimeout(renderList.t);
  if (list.some((i) => ["RECEIVED", "PROCESSING"].includes(i.status)))
    renderList.t = setTimeout(() => { if ($("#list")) renderList().catch(() => {}); }, 3000);
  if (!list.length) { $("#list").innerHTML = `<div class="empty"><div class="icon">🗂️</div><strong>Nothing imported yet</strong><p>Upload your first PDF above.</p></div>`; return; }
  $("#list").innerHTML = `<div class="table-wrap"><table><thead><tr><th>File</th><th>Pages</th><th>Parse</th><th>Revisions</th></tr></thead><tbody>
    ${list.map((i) => `<tr><td><strong>${esc(i.filename)}</strong><div class="muted">${esc(new Date(i.created_at + "Z").toLocaleString())}</div></td>
      <td>${i.page_count ?? "–"}</td><td>${statusBadge(i.status)}</td>
      <td>${i.revisions.map((r) => `<a class="btn" href="#/rev/${r.revision_id}">Revision ${r.number} ${statusBadge(r.status)}</a>`).join(" ") || "–"}
        <button data-reparse="${i.import_id}" title="Discard the draft and parse the same PDF again">Re-parse</button>
        <button class="danger" data-delete="${i.import_id}" data-name="${esc(i.filename)}" title="Remove this file and everything built from it">Delete</button></td></tr>`).join("")}
    </tbody></table></div>`;
  $("#list").querySelectorAll("[data-delete]").forEach((b) => (b.onclick = async () => {
    const name = b.dataset.name, id = b.dataset.delete;
    if (!confirm(`Delete "${name}"?\n\nThis removes the uploaded file, its parsed questions and its exams. You can then upload the same file or a different one.`)) return;
    b.disabled = true; b.textContent = "Deleting…";
    try {
      await api(`/imports/${id}`, { method: "DELETE" });
    } catch (e) {
      if (e.code === "HAS_ATTEMPTS") {
        const sure = confirm(`${e.message}\n\nDelete everything including those attempts and scores? This cannot be undone.`);
        if (!sure) { b.disabled = false; b.textContent = "Delete"; return; }
        try { await api(`/imports/${id}?force=true`, { method: "DELETE" }); }
        catch (e2) { toast(e2.message, true); b.disabled = false; b.textContent = "Delete"; return; }
      } else { toast(e.message, true); b.disabled = false; b.textContent = "Delete"; return; }
    }
    toast("Deleted. You can upload a file again."); await renderList();
  }));
  $("#list").querySelectorAll("[data-reparse]").forEach((b) => (b.onclick = async () => {
    const hasPub = b.closest("tr").textContent.includes("PUBLISHED");
    if (!confirm(hasPub ? "A published exam exists and will be kept. Create a new draft by parsing the PDF again?"
      : "Discard this draft (including your edits) and parse the PDF again?")) return;
    b.disabled = true; b.textContent = "Parsing…";
    try { await api(`/imports/${b.dataset.reparse}/reparse`, { method: "POST" }); toast("Re-parse queued."); await renderList(); }
    catch (e) { toast(e.message, true); b.disabled = false; b.textContent = "Re-parse"; }
  }));
}

/* ---------------- Revision review ---------------- */
let state = { rev: null, data: null, filter: "all" };

async function reviewView(revId) {
  view.innerHTML = "Loading…";
  try { state.data = await api(`/exam-revisions/${revId}/draft`); }
  catch (e) { view.innerHTML = `<div class="card">${esc(e.message)}</div>`; return; }
  state.rev = revId; state.filter = "all";
  renderReview();
}

const TYPE_LABEL = { SINGLE_SELECT: "Single", MULTI_SELECT: "Multi", MATRIX: "Matrix", UNKNOWN: "Unknown" };

function answerText(q) {
  if (q.type === "MATRIX") return q.matrix_rows.map((r) => r.choices.find((c) => c.is_correct)?.key ?? "?").join(" | ");
  return q.options.filter((o) => o.is_correct).map((o) => o.key).join(", ") || "—";
}

function needsAttention(q) {
  return q.validation_errors.length > 0 || q.warnings.some(isWarn) || q.type === "UNKNOWN";
}

function renderReview() {
  const d = state.data, isDraft = d.status === "DRAFT";
  const qs = d.questions;
  const inc = qs.filter((q) => q.included).length;
  const attn = qs.filter(needsAttention).length;
  const f = state.filter;
  const shown = qs.filter((q) =>
    f === "all" ? true : f === "attn" ? needsAttention(q) : f === "excluded" ? !q.included :
    f === "invalid" ? q.validation_errors.length : q.type === f);
  const filters = [["all", `All (${qs.length})`], ["attn", `Needs attention (${attn})`],
    ["invalid", "Blocking errors"], ["excluded", "Excluded"],
    ["SINGLE_SELECT", "Single"], ["MULTI_SELECT", "Multi"], ["MATRIX", "Matrix"]];

  view.innerHTML = `
    <p><a href="#/">← All imports</a></p>
    <div class="page-head"><div><h1>Review &amp; publish</h1>
      <span class="muted">${qs.length} questions · ${inc} included · </span>${statusBadge(d.status)}
      ${d.publishable ? '<span class="badge ok">Ready to publish</span>' : '<span class="badge warn">Not ready</span>'}</div>
      ${d.status === "PUBLISHED" ? `<div class="row"><a class="btn primary" href="/exam/" target="_blank" rel="noopener">Open exam portal →</a><button id="newrev">Create new revision to edit</button></div>` : ""}</div>
    ${d.revision_problems.length ? `<div class="card errs">${d.revision_problems.map(esc).join("<br>")}</div>` : ""}
    ${isDraft ? publishCard(d) : `<div class="card muted">This revision is ${esc(d.status.toLowerCase())} and read-only.</div>`}
    <div class="card"><div class="filters">${filters.map(([k, l]) =>
      `<button data-f="${k}" class="${f === k ? "active" : ""}">${l}</button>`).join("")}</div>
    <table><thead><tr><th>#</th><th>Type</th><th>Question</th><th>Answer</th><th>Status</th><th></th></tr></thead><tbody>
    ${shown.map((q) => `<tr>
      <td>${q.number}</td><td>${TYPE_LABEL[q.type] ?? q.type}</td>
      <td class="qprompt">${esc(q.prompt.slice(0, 170))}${q.prompt.length > 170 ? "…" : ""}
        <div class="muted">Page ${q.pages.join("–")}</div>
        ${q.validation_errors.map((e) => `<div class="errs">⛔ ${esc(e)}</div>`).join("")}
        ${q.warnings.filter(isWarn).map((w) => `<div class="warns">⚠ ${esc(w.message)}</div>`).join("")}
        ${q.warnings.filter((w) => w.code === "OCR_USED").map((w) => `<div class="muted">ℹ ${esc(w.message)}</div>`).join("")}
        ${q.images.length ? `<div class="muted">🖼 ${q.images.length} image(s)</div>` : ""}</td>
      <td>${esc(answerText(q))}</td>
      <td>${q.included ? '<span class="badge ok">Included</span>' : '<span class="badge">Excluded</span>'}</td>
      <td style="white-space:nowrap">${isDraft ? `<button data-edit="${q.question_id}">Edit</button>
        <button data-toggle="${q.question_id}">${q.included ? "Exclude" : "Include"}</button>` :
        `<button data-edit="${q.question_id}">View</button>`}</td></tr>`).join("")}
    </tbody></table>${shown.length ? "" : '<p class="muted">No questions match this filter.</p>'}</div>`;

  view.querySelectorAll("[data-f]").forEach((b) => (b.onclick = () => { state.filter = b.dataset.f; renderReview(); }));
  view.querySelectorAll("[data-edit]").forEach((b) => (b.onclick = () => openEditor(b.dataset.edit)));
  view.querySelectorAll("[data-toggle]").forEach((b) => (b.onclick = () => toggleInclude(b.dataset.toggle)));
  const nr = $("#newrev"); if (nr) nr.onclick = newRevision;
  const pb = $("#publish"); if (pb) pb.onclick = publish;
}

function publishCard(d) {
  const title = (state.title ?? "").trim() || "My Exam";
  return `<div class="card"><h2>Publish</h2>
    <div class="row">
      <div style="width:170px"><label>Exam number</label><input type="text" id="p-num" value="${esc(state.num ?? d.exam_number ?? "")}" placeholder="e.g. AZ-104"></div>
      <div style="flex:2;min-width:220px"><label>Exam name</label><input type="text" id="p-title" value="${esc(title)}"></div>
      <div style="width:150px"><label>Duration (minutes)</label><input type="number" id="p-dur" min="1" max="1440" value="${state.dur ?? 120}"></div>
      <div style="width:150px"><label>Max attempts</label><input type="number" id="p-att" min="1" max="10" value="10"></div>
    </div>
    <label style="font-weight:400"><input type="checkbox" id="p-ok"> I have reviewed this draft, including every flagged question.</label>
    <p><button class="primary" id="publish">Publish exam</button>
    <span class="muted">Publishing freezes this revision. Later edits create a new revision.</span></p></div>`;
}

async function refresh() { state.data = await api(`/exam-revisions/${state.rev}/draft`); renderReview(); }

async function toggleInclude(id) {
  const q = state.data.questions.find((x) => x.question_id === id);
  try { await api(`/draft-questions/${id}`, json("PATCH", { included: !q.included })); await refresh(); }
  catch (e) { toast(e.message, true); }
}

async function publish() {
  const body = { exam_number: $("#p-num").value.trim() || null, title: $("#p-title").value.trim(), duration_seconds: Math.round(Number($("#p-dur").value) * 60),
    max_attempts: Number($("#p-att").value), confirm_reviewed: $("#p-ok").checked };
  state.title = body.title; state.num = body.exam_number; state.dur = Number($("#p-dur").value);
  try {
    await api(`/exam-revisions/${state.rev}/publish`, json("POST", body));
    toast("Published!"); await refresh();
  } catch (e) {
    if (e.code === "PUBLICATION_BLOCKED") {
      const n = Object.keys(e.details.questions || {}).length;
      state.filter = "invalid"; renderReview();
      toast(`Blocked: ${n} included question(s) have errors${e.details.revision?.length ? " and the exam settings are invalid" : ""}.`, true);
    } else toast(e.message, true);
  }
}

async function newRevision() {
  try {
    const r = await api(`/exams/${state.data.exam_id}/revisions`, { method: "POST" });
    toast("New draft revision created."); location.hash = `#/rev/${r.revision_id}`;
  } catch (e) { toast(e.message, true); }
}

/* ---------------- Question editor ---------------- */
function openEditor(id) {
  const q = state.data.questions.find((x) => x.question_id === id);
  const ro = state.data.status !== "DRAFT";
  const dis = ro ? "disabled" : "";
  const isMatrix = q.type === "MATRIX";
  editor.innerHTML = `
    <h2>Question ${q.number} ${ro ? "(read-only)" : ""}</h2>
    ${q.warnings.filter(isWarn).map((w) => `<div class="warns">⚠ ${esc(w.message)}</div>`).join("")}
    ${q.warnings.some((w) => w.code === "OCR_USED") ? '<div class="muted">ℹ Statements were read from the image by OCR — compare with it and fix any typos.</div>' : ""}
    ${q.images.map((u) => `<img src="${u}" alt="Question image" style="max-width:100%;border:1px solid var(--line);border-radius:8px;margin:8px 0">`).join("")}
    <label>Type</label>
    <select id="e-type" ${dis}>${["SINGLE_SELECT", "MULTI_SELECT", "MATRIX"].map((t) =>
      `<option value="${t}" ${q.type === t ? "selected" : ""}>${t.replace("_", " ").toLowerCase()}</option>`).join("")}
      ${q.type === "UNKNOWN" ? '<option value="UNKNOWN" selected>unknown – choose a type</option>' : ""}</select>
    <label>Question text</label><textarea id="e-prompt" ${dis}>${esc(q.prompt)}</textarea>
    <div id="e-body"></div>
    <label>Explanation</label><textarea id="e-expl" ${dis}>${esc(q.explanation ?? "")}</textarea>
    <label style="font-weight:400"><input type="checkbox" id="e-inc" ${q.included ? "checked" : ""} ${dis}> Include in exam</label>
    <p class="errs" id="e-errs"></p>
    <div class="row spread"><button id="e-close">${ro ? "Close" : "Cancel"}</button>
      ${ro ? "" : '<button class="primary" id="e-save">Save changes</button>'}</div>`;
  const draft = {
    options: q.options.map((o) => ({ ...o })),
    rows: q.matrix_rows.map((r) => ({ label: r.label, choices: r.choices.map((c) => c.key).join(", "),
      correct: r.choices.find((c) => c.is_correct)?.key ?? "" })),
  };
  if (!draft.options.length) draft.options = [{ text: "", is_correct: false }, { text: "", is_correct: false }];
  if (!draft.rows.length) draft.rows = [{ label: "", choices: "Yes, No", correct: "Yes" }];
  let type = q.type;
  const paint = () => {
    const el = $("#e-body", editor);
    if (type === "MATRIX") {
      el.innerHTML = `<label>Statements (one row each; choices comma-separated)</label>` + draft.rows.map((r, i) => `
        <div class="mrow"><input type="text" data-r="${i}" data-k="label" value="${esc(r.label)}" placeholder="Statement text" ${dis}>
        <input type="text" data-r="${i}" data-k="choices" value="${esc(r.choices)}" ${dis}>
        <input type="text" data-r="${i}" data-k="correct" value="${esc(r.correct)}" placeholder="Correct" ${dis}>
        ${ro ? "" : `<button data-rdel="${i}" title="Remove">✕</button>`}</div>`).join("") +
        (ro ? "" : `<button id="e-addrow">+ Add statement</button>`);
    } else {
      el.innerHTML = `<label>Options (tick the correct ${type === "MULTI_SELECT" ? "answers" : "answer"})</label>` +
        draft.options.map((o, i) => `<div class="erow"><strong>${String.fromCharCode(65 + i)}</strong>
        <input type="text" data-o="${i}" value="${esc(o.text ?? o.option_text)}" ${dis}>
        <label style="margin:0;font-weight:400"><input type="checkbox" data-oc="${i}" ${o.is_correct ? "checked" : ""} ${dis}> correct</label>
        ${ro ? "" : `<button data-odel="${i}" title="Remove">✕</button>`}</div>`).join("") +
        (ro ? "" : `<button id="e-addopt">+ Add option</button>`);
    }
    el.querySelectorAll("[data-o]").forEach((i) => (i.oninput = () => (draft.options[i.dataset.o].text = i.value)));
    el.querySelectorAll("[data-oc]").forEach((i) => (i.onchange = () => {
      const k = Number(i.dataset.oc);
      if (type === "SINGLE_SELECT" && i.checked) draft.options.forEach((o, j) => (o.is_correct = j === k));
      else draft.options[k].is_correct = i.checked;
      paint(); }));
    el.querySelectorAll("[data-odel]").forEach((b) => (b.onclick = () => { draft.options.splice(b.dataset.odel, 1); paint(); }));
    el.querySelectorAll("[data-r]").forEach((i) => (i.oninput = () => (draft.rows[i.dataset.r][i.dataset.k] = i.value)));
    el.querySelectorAll("[data-rdel]").forEach((b) => (b.onclick = () => { draft.rows.splice(b.dataset.rdel, 1); paint(); }));
    const ao = $("#e-addopt", el); if (ao) ao.onclick = () => { draft.options.push({ text: "", is_correct: false }); paint(); };
    const ar = $("#e-addrow", el); if (ar) ar.onclick = () => { draft.rows.push({ label: "", choices: "Yes, No", correct: "Yes" }); paint(); };
  };
  // options from server use "text"; normalise
  draft.options.forEach((o) => { if (o.text === undefined) o.text = o.option_text ?? ""; });
  paint();
  $("#e-type", editor).onchange = (e) => { type = e.target.value; paint(); };
  $("#e-close", editor).onclick = () => editor.close();
  const save = $("#e-save", editor);
  if (save) save.onclick = async () => {
    const body = { prompt: $("#e-prompt", editor).value, explanation: $("#e-expl", editor).value || null,
      question_type: type === "UNKNOWN" ? undefined : type, included: $("#e-inc", editor).checked };
    if (type === "MATRIX") {
      body.matrix_rows = draft.rows.map((r) => ({ label: r.label.trim(),
        choices: r.choices.split(",").map((s) => s.trim()).filter(Boolean), correct: r.correct.trim() }));
      if (body.matrix_rows.some((r) => !r.label || r.choices.length < 2 || !r.choices.includes(r.correct)))
        { $("#e-errs").textContent = "Each statement needs text, at least two choices, and a correct choice that is one of them."; return; }
    } else if (type !== "UNKNOWN") {
      body.options = draft.options.map((o, i) => ({ key: String.fromCharCode(65 + i), text: o.text.trim(), is_correct: !!o.is_correct }));
    }
    try { await api(`/draft-questions/${id}`, json("PATCH", body)); editor.close(); toast("Saved."); await refresh(); }
    catch (e) { $("#e-errs").textContent = e.message; }
  };
  editor.showModal();
}


/* ---------------- Users ---------------- */
async function usersView() {
  view.innerHTML = "Loading…";
  const users = await api("/admin/users");
  view.innerHTML = `<div class="page-head"><div><h1>Users</h1><p>Candidates sign in at <code>/exam/</code>; administrators use this portal.</p></div></div>
    <div class="card"><h2>Add a user</h2><div class="row">
      <input type="text" id="u-email" placeholder="email"><input type="text" id="u-name" placeholder="display name">
      <input type="password" id="u-pass" placeholder="initial password (10+ chars)">
      <select id="u-role" style="width:auto"><option>CANDIDATE</option><option>ADMIN</option></select>
      <button class="primary" id="u-add">Create</button></div><p class="errs" id="u-err"></p></div>
    <div class="card"><div class="table-wrap"><table><thead><tr><th>Email</th><th>Name</th><th>Role</th><th>Status</th><th>Last sign-in</th><th></th></tr></thead><tbody>
    ${users.map((u) => `<tr><td>${esc(u.email)}</td><td>${esc(u.display_name)}</td><td>${esc(u.role)}</td>
      <td>${u.is_active ? '<span class="badge ok">Active</span>' : '<span class="badge bad">Disabled</span>'}</td>
      <td>${u.last_login_at ? esc(new Date(u.last_login_at).toLocaleString()) : "–"}</td>
      <td><button data-toggle="${u.id}" data-active="${u.is_active}">${u.is_active ? "Disable" : "Enable"}</button>
        <button data-reset="${u.id}">Reset password</button></td></tr>`).join("")}</tbody></table></div></div>`;
  $("#u-add").onclick = async () => {
    try {
      await api("/admin/users", json("POST", { email: $("#u-email").value, display_name: $("#u-name").value,
        password: $("#u-pass").value, role: $("#u-role").value }));
      toast("User created."); await usersView();
    } catch (e) { $("#u-err").textContent = e.message; }
  };
  view.querySelectorAll("[data-toggle]").forEach((b) => (b.onclick = async () => {
    try { await api(`/admin/users/${b.dataset.toggle}`, json("PATCH", { is_active: b.dataset.active !== "true" }));
      await usersView(); } catch (e) { toast(e.message, true); }
  }));
  view.querySelectorAll("[data-reset]").forEach((b) => (b.onclick = async () => {
    const pw = prompt("New password for this user (10+ characters):"); if (!pw) return;
    try { await api(`/admin/users/${b.dataset.reset}`, json("PATCH", { password: pw })); toast("Password reset."); }
    catch (e) { toast(e.message, true); }
  }));
}

/* ---------------- Exams: name, number, access ---------------- */
async function examsAdminView() {
  view.innerHTML = "Loading…";
  const exams = await api("/admin/exams");
  view.innerHTML = `<div class="page-head"><div><h1>Exams &amp; Access</h1>
    <p>Each exam has a number and a name. Choose who may take it: everyone, or only the candidates you assign.</p></div></div>
    <div class="card">${exams.length ? `<div class="table-wrap"><table><thead><tr><th>Number</th><th>Name</th><th>Status</th><th>Access</th><th>Attempts</th><th></th></tr></thead><tbody>
    ${exams.map((e) => `<tr><td>${e.exam_number ? `<span class="badge blue num">${esc(e.exam_number)}</span>` : '<span class="badge warn">No number</span>'}</td><td><strong>${esc(e.title)}</strong></td>
      <td>${e.published_revision ? `<span class="badge ok">Published (rev ${e.published_revision})</span>` : '<span class="badge blue">Draft</span>'}</td>
      <td>${e.access_mode === "ALL" ? '<span class="badge ok">Everyone</span>' : `<span class="badge warn">Assigned: ${e.assigned_count}</span>`}</td>
      <td>${e.attempt_count}</td>
      <td style="white-space:nowrap"><button data-edit="${e.exam_id}">Edit details</button>
        <button class="primary" data-access="${e.exam_id}">Manage access</button>
        ${e.revisions.length ? `<a class="btn" href="#/rev/${e.revisions[e.revisions.length - 1].revision_id}">Open</a>` : ""}</td></tr>`).join("")}
    </tbody></table></div>` : '<div class="empty"><div class="icon">🎓</div><strong>No exams yet</strong><p>Upload a PDF on the Imports page and publish it.</p></div>'}</div>`;
  view.querySelectorAll("[data-edit]").forEach((b) => (b.onclick = async () => {
    const e = exams.find((x) => x.exam_id === b.dataset.edit);
    const num = prompt("Exam number:", e.exam_number ?? ""); if (num === null) return;
    const name = prompt("Exam name:", e.title); if (name === null) return;
    try { await api(`/admin/exams/${e.exam_id}`, json("PATCH", { exam_number: num || undefined, title: name }));
      toast("Saved."); await examsAdminView(); } catch (er) { toast(er.message, true); }
  }));
  view.querySelectorAll("[data-access]").forEach((b) => (b.onclick = () => accessDialog(b.dataset.access)));
}

async function accessDialog(examId) {
  const a = await api(`/admin/exams/${examId}/access`);
  const chosen = new Set(a.candidates.filter((c) => c.assigned).map((c) => c.id));
  editor.innerHTML = `<h2>${esc(a.exam_number ?? "")} ${esc(a.title)}</h2>
    <label><input type="radio" name="mode" value="ALL" ${a.access_mode === "ALL" ? "checked" : ""}> Everyone with an account can take this exam</label>
    <label><input type="radio" name="mode" value="ASSIGNED" ${a.access_mode === "ASSIGNED" ? "checked" : ""}> Only the candidates selected below</label>
    <div id="acl" ${a.access_mode === "ALL" ? 'style="opacity:.5"' : ""}>
      <input type="text" id="acl-q" placeholder="Search candidates…" style="width:100%;margin:8px 0">
      <div class="row"><button id="acl-all">Select shown</button><button id="acl-none">Clear shown</button>
        <span class="muted" id="acl-n"></span></div>
      <div id="acl-list" style="max-height:300px;overflow:auto;margin-top:8px"></div></div>
    <p class="errs" id="acl-err"></p>
    <div class="row spread"><button id="acl-cancel">Cancel</button><button class="primary" id="acl-save">Save access</button></div>`;
  const list = $("#acl-list", editor);
  const shown = () => a.candidates.filter((c) => (c.email + " " + c.display_name).toLowerCase().includes($("#acl-q", editor).value.toLowerCase()));
  const paint = () => {
    list.innerHTML = shown().map((c) => `<label style="font-weight:400;display:block"><input type="checkbox" data-u="${c.id}" ${chosen.has(c.id) ? "checked" : ""}>
      ${esc(c.display_name)} <span class="muted">${esc(c.email)}</span></label>`).join("") || '<p class="muted">No candidates found. Create them under Users.</p>';
    list.querySelectorAll("[data-u]").forEach((i) => (i.onchange = () => { i.checked ? chosen.add(i.dataset.u) : chosen.delete(i.dataset.u); count(); }));
    count();
  };
  const count = () => ($("#acl-n", editor).textContent = `${chosen.size} selected`);
  $("#acl-q", editor).oninput = paint;
  $("#acl-all", editor).onclick = () => { shown().forEach((c) => chosen.add(c.id)); paint(); };
  $("#acl-none", editor).onclick = () => { shown().forEach((c) => chosen.delete(c.id)); paint(); };
  editor.querySelectorAll("[name=mode]").forEach((r) => (r.onchange = () =>
    ($("#acl", editor).style.opacity = r.value === "ALL" ? ".5" : "1")));
  $("#acl-cancel", editor).onclick = () => editor.close();
  $("#acl-save", editor).onclick = async () => {
    try {
      await api(`/admin/exams/${examId}/access`, json("PUT", {
        access_mode: editor.querySelector("[name=mode]:checked").value, user_ids: [...chosen] }));
      editor.close(); toast("Access saved."); if (location.hash.startsWith("#/exams")) await examsAdminView();
    } catch (e) { $("#acl-err").textContent = e.message; }
  };
  paint(); editor.showModal();
}
