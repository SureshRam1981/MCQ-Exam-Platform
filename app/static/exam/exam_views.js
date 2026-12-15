"use strict";
/* Exam-taking screens: catalogue/history, timed attempt, results. Uses helpers from app.js. */

const fmtDur = (s) => { s = Math.max(0, Math.round(s)); const h = Math.floor(s / 3600),
  m = Math.floor((s % 3600) / 60), x = s % 60;
  return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(x).padStart(2, "0"); };
const fmtDate = (iso) => (iso ? new Date(iso).toLocaleString() : "–");

const imgs = (list) => (list || []).map((u) => `<img src="${u}" alt="Question image" style="max-width:100%;border:1px solid var(--line);border-radius:8px;margin:8px 0;background:#fff">`).join("");

/* ---------------- Catalogue + history ---------------- */
async function examsView() {
  view.innerHTML = "Loading…";
  const [exams, hist] = await Promise.all([api("/exams"), api("/attempts")]);
  view.innerHTML = `<div class="page-head"><div><h1>Your exams</h1>
    <p>Timed, auto-saved and scored when you submit. Refreshing never resets the timer.</p></div>
    ${exams.length > 4 ? '<input type="text" id="exam-q" placeholder="Search by exam number or name…" style="width:300px;max-width:100%">' : ""}</div>
    ${exams.length ? `<div class="exam-grid">${exams.map((e) => `<div class="card exam-card" data-q="${esc((e.exam_number ?? "") + " " + e.title).toLowerCase()}">
      <div>${e.exam_number ? `<span class="badge blue num">${esc(e.exam_number)}</span>` : ""}
        ${e.active_attempt_id ? '<span class="badge warn">In progress</span>' : ""}
        <h2>${esc(e.title)}</h2>
        <div class="facts"><span>📝 ${e.question_count} questions</span><span>⏱ ${Math.round(e.duration_seconds / 60)} min</span></div></div>
      <div><div class="row spread muted" style="margin-bottom:6px"><span>Attempts used</span><span>${e.attempts_used} of ${e.max_attempts}</span></div>
        <div class="meter"><i style="width:${Math.min(100, 100 * e.attempts_used / e.max_attempts)}%"></i></div></div>
      ${e.active_attempt_id
        ? `<button class="primary" data-start="${e.exam_id}">Resume attempt →</button>`
        : e.attempts_remaining > 0 ? `<button class="primary" data-start="${e.exam_id}">Start exam →</button>`
          : `<span class="badge bad">No attempts left</span>`}</div>`).join("")}</div>`
      : `<div class="card empty"><div class="icon">📭</div><strong>No exams assigned yet</strong>
        <p>Ask your administrator to give you access to an exam.</p></div>`}
    <div class="card"><h2>Attempt history</h2>${hist.length ? `<div class="table-wrap"><table><thead><tr><th>Exam</th><th>Attempt</th>
      <th>Started</th><th>Status</th><th>Score</th><th></th></tr></thead><tbody>${hist.map((h) => `<tr>
      <td>${h.exam_number ? `<span class="badge num">${esc(h.exam_number)}</span> ` : ""}${esc(h.title)}</td><td>#${h.attempt_number}</td><td>${esc(fmtDate(h.started_at))}</td>
      <td>${h.status === "IN_PROGRESS" ? '<span class="badge blue">In progress</span>'
        : h.status === "EXPIRED" ? '<span class="badge warn">Auto-submitted</span>' : '<span class="badge ok">Submitted</span>'}</td>
      <td>${h.score_percent == null ? "–" : `<strong>${h.score_percent}%</strong> <span class="muted">(${h.correct_count}/${h.total_questions})</span>`}</td>
      <td>${h.status === "IN_PROGRESS" ? `<a class="btn" href="#/attempt/${h.attempt_id}">Resume</a>`
        : `<a class="btn" href="#/result/${h.attempt_id}">View result</a>`}</td></tr>`).join("")}</tbody></table></div>`
      : '<p class="muted">No attempts yet.</p>'}</div>`;
  const q = $("#exam-q");
  if (q) q.oninput = () => view.querySelectorAll(".exam-card").forEach((c) =>
    (c.style.display = c.dataset.q.includes(q.value.toLowerCase()) ? "" : "none"));
  view.querySelectorAll("[data-start]").forEach((b) => (b.onclick = async () => {
    b.disabled = true;
    try { const r = await api(`/exams/${b.dataset.start}/attempts`, { method: "POST" });
      location.hash = `#/attempt/${r.attempt_id}`; }
    catch (e) { toast(e.message, true); b.disabled = false; }
  }));
}

/* ---------------- Attempt ---------------- */
async function attemptView(id) {
  view.innerHTML = "Loading…";
  const st = await api(`/attempts/${id}`);
  if (st.status !== "IN_PROGRESS") { location.hash = `#/result/${id}`; return; }

  const qs = st.questions;
  const answers = {};                       // qid -> response object | null
  qs.forEach((q) => (answers[q.question_id] = q.response));
  const pending = new Map();                // qid -> latest unsaved response
  let idx = 0, saveState = "idle", finished = false;
  let deadline = performance.now() + st.remaining_seconds * 1000;

  const isAnswered = (q) => { const a = answers[q.question_id]; return !!a && (a.selected ? a.selected.length > 0 : Object.keys(a.rows || {}).length > 0); };

  const timers = [];
  window.cleanup = () => { finished = true; timers.forEach(clearInterval); timers.length = 0;
    window.onbeforeunload = null; };
  window.onbeforeunload = () => (pending.size ? "Answers are still saving." : undefined);

  view.innerHTML = `
    <div class="examhead">
      <div>${st.exam_number ? `<span class="badge blue num">${esc(st.exam_number)}</span> ` : ""}<strong>${esc(st.title)}</strong>
        <span class="muted"> · attempt #${st.attempt_number}</span></div>
      <div class="row"><span id="savest" class="muted"></span>
        <span id="timer" class="timer">--:--</span>
        <button class="primary" id="submit">Submit exam</button></div></div>
    <div class="exam-layout">
      <div class="card" id="qbox"></div>
      <div class="card"><h2>Questions</h2><div id="palette" class="qnav"></div>
        <div class="legend"><span><i class="a"></i>Answered</span><span><i></i>Not answered</span></div>
        <p id="counts" class="muted" style="margin-top:12px"></p></div></div>`;

  const paintSave = () => {
    const el = $("#savest");
    el.textContent = saveState === "saving" ? "Saving…" : saveState === "saved" ? "All answers saved ✓"
      : saveState === "failed" ? "⚠ Not saved — retrying…" : "";
    el.style.color = saveState === "failed" ? "var(--bad)" : "";
  };
  const paintPalette = () => {
    $("#palette").innerHTML = qs.map((q, i) => {
      const a = isAnswered(q), cur = i === idx;
      return `<button data-i="${i}" class="qbtn${a ? " answered" : ""}${cur ? " current" : ""}" title="Question ${q.number}${pending.has(q.question_id) ? " (unsaved)" : ""}">${i + 1}${pending.has(q.question_id) ? "*" : ""}</button>`;
    }).join("");
    $("#palette").querySelectorAll("[data-i]").forEach((b) => (b.onclick = () => { idx = Number(b.dataset.i); paintQuestion(); }));
    const n = qs.filter(isAnswered).length;
    $("#counts").textContent = `${n} answered · ${qs.length - n} remaining`;
  };

  async function flush() {
    if (finished) return;
    for (const [qid, resp] of [...pending]) {
      saveState = "saving"; paintSave();
      try {
        const body = resp.selected ? { selected: resp.selected } : { rows: resp.rows };
        const r = await api(`/attempts/${id}/responses/${qid}`, json("PUT", body));
        if (pending.get(qid) === resp) pending.delete(qid);   // only clear if not changed meanwhile
        deadline = performance.now() + r.remaining_seconds * 1000;  // resync with server clock
      } catch (e) {
        if (e.code === "ATTEMPT_CLOSED") { toast("Time is up — your exam was submitted.", true); finishAttempt(true); return; }
        if (e.status && e.status < 500 && e.status !== 429) { pending.delete(qid); toast(e.message, true); }
        else { saveState = "failed"; paintSave(); paintPalette(); return; }   // network/server error: keep pending, retry
      }
    }
    saveState = pending.size ? "failed" : "saved"; paintSave(); paintPalette();
  }
  timers.push(setInterval(() => { if (pending.size) flush(); }, 3000));   // retry loop

  function setAnswer(q, resp) {
    answers[q.question_id] = resp;
    pending.set(q.question_id, resp);
    paintPalette(); flush();
  }

  function paintQuestion() {
    const q = qs[idx], a = answers[q.question_id];
    let body = "";
    if (q.type === "MATRIX") {
      // Drag a choice onto a row (or use the dropdown / keyboard). Choices can be reused.
      const all = [...new Set(q.matrix_rows.flatMap((r) => r.choices))];
      const rows = a?.rows || {};
      body = `<p class="muted">Drag an option onto each row, or pick it from the dropdown.</p>
        <div class="palette">${all.map((c) => `<span class="chip" draggable="true" data-chip="${esc(c)}">${esc(c)}</span>`).join("")}</div>
        ${q.matrix_rows.map((r) => `<div class="mrow2"><div class="mlabel">${esc(r.label)}</div>
          <div class="dropt ${rows[r.row_key] ? "filled" : ""}" data-drop="${r.row_key}">${rows[r.row_key]
            ? `<span class="chip fixed">${esc(rows[r.row_key])}</span> <button data-unset="${r.row_key}" title="Clear">✕</button>`
            : '<span class="muted">Drop answer here</span>'}</div>
          <select data-sel="${r.row_key}" aria-label="Answer for ${esc(r.label)}"><option value="">Select…</option>${r.choices.map((c) =>
            `<option value="${esc(c)}" ${rows[r.row_key] === c ? "selected" : ""}>${esc(c)}</option>`).join("")}</select></div>`).join("")}`;
    } else {
      const multi = q.type === "MULTI_SELECT", sel = new Set(a?.selected || []);
      body = (multi ? `<p class="muted">Select ${q.required_selections} answers.</p>` : "") +
        q.options.map((o) => `<label class="optcard">
          <input type="${multi ? "checkbox" : "radio"}" name="opt" value="${esc(o.key)}" ${sel.has(o.key) ? "checked" : ""}>
          <span><span class="key">${esc(o.key)}.</span> ${esc(o.text)}</span></label>`).join("");
    }
    $("#qbox").innerHTML = `<div class="qprogress"><i style="width:${100 * (idx + 1) / qs.length}%"></i></div>
      <div class="row spread"><span class="badge">Question ${idx + 1} of ${qs.length}</span>
        <span class="badge">${q.type === "MULTI_SELECT" ? "Select " + q.required_selections : q.type === "MATRIX" ? "Match answers" : "Select one"}</span></div>
      <p class="qtext">${esc(q.prompt)}</p>${q.type === "MATRIX" && !q.matrix_rows.some((r) => r.label.includes("(see image)")) ? "" : imgs(q.images)}${body}
      <div class="qfoot"><button id="prev" ${idx === 0 ? "disabled" : ""}>← Previous</button>
      <button id="clear">Clear answer</button>
      <button id="next" ${idx === qs.length - 1 ? "disabled" : ""}>Next →</button></div>`;
    $("#prev").onclick = () => { idx--; paintQuestion(); };
    $("#next").onclick = () => { idx++; paintQuestion(); };
    $("#clear").onclick = () => { setAnswer(q, q.type === "MATRIX" ? { rows: {} } : { selected: [] }); paintQuestion(); };
    if (q.type === "MATRIX") {
      const setRow = (rowKey, choice) => {
        const rows = { ...(answers[q.question_id]?.rows || {}) };
        const allowed = q.matrix_rows.find((r) => r.row_key === rowKey)?.choices || [];
        if (choice && !allowed.includes(choice)) { toast("That option isn't available for this row.", true); return; }
        if (choice) rows[rowKey] = choice; else delete rows[rowKey];
        setAnswer(q, { rows }); paintQuestion();
      };
      const box = $("#qbox");
      box.querySelectorAll("[data-chip]").forEach((c) => (c.ondragstart = (e) => {
        e.dataTransfer.setData("text/plain", c.dataset.chip); e.dataTransfer.effectAllowed = "copy"; }));
      box.querySelectorAll("[data-drop]").forEach((t) => {
        t.ondragover = (e) => { e.preventDefault(); t.classList.add("over"); };
        t.ondragleave = () => t.classList.remove("over");
        t.ondrop = (e) => { e.preventDefault(); t.classList.remove("over");
          setRow(t.dataset.drop, e.dataTransfer.getData("text/plain")); };
      });
      // Tap/click a chip, then tap a row (for touch screens without drag support).
      let picked = null;
      box.querySelectorAll("[data-chip]").forEach((c) => (c.onclick = () => {
        picked = c.dataset.chip; box.querySelectorAll("[data-chip]").forEach((x) => x.classList.toggle("picked", x === c)); }));
      box.querySelectorAll("[data-drop]").forEach((t) => (t.onclick = (e) => {
        if (e.target.closest("[data-unset]")) return; if (picked) setRow(t.dataset.drop, picked); }));
      box.querySelectorAll("[data-unset]").forEach((b) => (b.onclick = () => setRow(b.dataset.unset, "")));
      box.querySelectorAll("[data-sel]").forEach((s) => (s.onchange = () => setRow(s.dataset.sel, s.value)));
    } else {
      $("#qbox").querySelectorAll('input[name="opt"]').forEach((i) => (i.onchange = () => {
        const cur = new Set(answers[q.question_id]?.selected || []);
        if (q.type === "SINGLE_SELECT") { cur.clear(); cur.add(i.value); }
        else if (i.checked) {
          if (cur.size >= q.required_selections) { i.checked = false; toast(`You can select only ${q.required_selections}. Untick one first.`, true); return; }
          cur.add(i.value);
        } else cur.delete(i.value);
        setAnswer(q, { selected: [...cur].sort() });
      }));
    }
    paintPalette();
  }

  async function finishAttempt(auto = false) {
    if (finished && !auto) return;
    finished = true; timers.forEach(clearInterval); window.onbeforeunload = null;
    try { await api(`/attempts/${id}/submit`, { method: "POST" }); } catch (e) { toast(e.message, true); }
    location.hash = `#/result/${id}`;
  }

  $("#submit").onclick = async () => {
    await flush();
    if (pending.size) { toast("Some answers haven't saved yet. Check your connection and retry.", true); return; }
    const left = qs.filter((q) => !isAnswered(q)).length;
    if (confirm(left ? `${left} question(s) are unanswered. Submit anyway?` : "Submit your exam now?")) finishAttempt();
  };

  timers.push(setInterval(() => {
    const left = Math.max(0, Math.round((deadline - performance.now()) / 1000));
    const t = $("#timer"); if (!t) return;
    t.textContent = fmtDur(left);
    t.className = "timer " + (left <= 60 ? "bad" : left <= 300 ? "warn" : "");
    if (left === 0 && !finished) { toast("Time is up — submitting your exam.", true); finishAttempt(true); }
  }, 500));

  paintQuestion(); paintSave();
}

/* ---------------- Result ---------------- */
async function resultView(id) {
  view.innerHTML = "Loading…";
  let r;
  try { r = await api(`/attempts/${id}/result`); }
  catch (e) { if (e.code === "ATTEMPT_IN_PROGRESS") { location.hash = `#/attempt/${id}`; return; } throw e; }
  let filter = "all";
  const draw = () => {
    const shown = r.review.filter((q) => filter === "all" || (filter === "wrong" && q.answered && !q.is_correct) ||
      (filter === "unanswered" && !q.answered) || (filter === "right" && q.is_correct));
    view.innerHTML = `<p><a href="#/">← Exams &amp; history</a></p>
      <div class="page-head"><div><h1>${esc(r.title)}</h1><p>${r.exam_number ? `<span class="badge blue num">${esc(r.exam_number)}</span> ` : ""}Attempt #${r.attempt_number}</p></div></div>
      ${r.auto_submitted ? '<div class="card warns">Time expired; the exam was submitted automatically with the answers saved so far.</div>' : ""}
      <div class="stats">${[["Score", r.score_percent + "%", r.score_percent >= 70 ? "ok" : "warn"], ["Correct", r.correct_count, "ok"],
        ["Incorrect", r.incorrect_count, "bad"], ["Unanswered", r.unanswered_count, ""], ["Time taken", fmtDur(r.duration_seconds), ""]]
        .map(([l, v, c]) => `<div class="stat ${c}"><div class="l">${l}</div><div class="v">${v}</div></div>`).join("")}</div>
      <div class="card"><div class="filters">${[["all", "All"], ["wrong", "Incorrect"], ["unanswered", "Unanswered"], ["right", "Correct"]]
        .map(([k, l]) => `<button data-f="${k}" class="${filter === k ? "active" : ""}">${l}</button>`).join("")}</div>
      ${shown.map((q) => `<div class="review-item">
        <div class="row"><strong>Q${q.number}</strong>${q.is_correct ? '<span class="badge ok">Correct</span>'
          : q.answered ? '<span class="badge bad">Incorrect</span>' : '<span class="badge">Unanswered</span>'}</div>
        <p style="white-space:pre-wrap">${esc(q.prompt)}</p>${q.type === "MATRIX" && !q.rows.some((x) => x.label.includes("(see image)")) ? "" : imgs(q.images)}
        ${q.type === "MATRIX" ? `<table><thead><tr><th>Statement</th><th>Your answer</th><th>Correct</th></tr></thead><tbody>${q.rows.map((x) =>
          `<tr><td>${esc(x.label)}</td><td class="${x.your_answer === x.correct_answer ? "" : "errs"}">${esc(x.your_answer ?? "—")}</td><td>${esc(x.correct_answer)}</td></tr>`).join("")}</tbody></table>`
        : q.options.map((o) => `<div class="opt ${o.is_correct ? "correct" : ""}">${o.is_correct ? "✔" : o.selected ? "✘" : "&nbsp;&nbsp;"}
          <span ${o.selected && !o.is_correct ? 'class="errs"' : ""}>${esc(o.key)}. ${esc(o.text)}${o.selected ? " <em>(your answer)</em>" : ""}</span></div>`).join("")}
        ${q.explanation ? `<p class="muted"><strong>Explanation:</strong> ${esc(q.explanation)}</p>` : ""}</div>`).join("")
        || '<p class="muted">Nothing in this filter.</p>'}</div>`;
    view.querySelectorAll("[data-f]").forEach((b) => (b.onclick = () => { filter = b.dataset.f; draw(); }));
  };
  draw();
}
