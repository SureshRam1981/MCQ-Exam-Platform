"use strict";
/* Shared by both portals: API client, auth gate (login/register/logout), small helpers. */
const API = "/api/v1";
const $ = (s, el = document) => el.querySelector(s);
const view = $("#view"), editor = $("#editor");

const esc = (v) => String(v ?? "").replace(/[&<>"']/g,
  (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function toast(msg, isErr = false) {
  const t = $("#toast");
  t.textContent = msg; t.className = "show" + (isErr ? " err" : "");
  clearTimeout(toast.h); toast.h = setTimeout(() => (t.className = ""), 4500);
}

let onSessionLost = null;
async function api(path, opts = {}) {
  const headers = { "X-Requested-With": "gmep", ...(opts.headers || {}) };
  const res = await fetch(API + path, { ...opts, headers, credentials: "same-origin" });
  let body = null;
  try { body = await res.json(); } catch { /* empty */ }
  if (!res.ok) {
    const err = body?.error || {};
    const msg = err.message || (body?.detail ? "Invalid input: " + JSON.stringify(body.detail) : res.statusText);
    const e = new Error(msg); e.status = res.status; e.code = err.code; e.details = err.details;
    if (res.status === 401 && err.code === "NOT_AUTHENTICATED" && onSessionLost) onSessionLost();
    throw e;
  }
  return body;
}
const json = (method, data) => ({ method, headers: { "Content-Type": "application/json" },
  body: JSON.stringify(data) });

/* ---------- auth gate ---------- */
function loginView(portal, cfg, message) {
  window.cleanup?.(); window.cleanup = null;
  $("#userbox").innerHTML = "";
  view.innerHTML = `<div class="card" style="max-width:420px;margin:48px auto">
    <h1>${esc(portal.title)}</h1><p class="muted">${esc(portal.blurb)}</p>
    ${message ? `<p class="errs">${esc(message)}</p>` : ""}
    <form id="lf"><label>Email</label><input type="text" id="lf-email" autocomplete="username" required>
    <label>Password</label><input type="password" id="lf-pass" autocomplete="current-password" required
      style="width:100%;font:inherit;padding:6px 8px;border:1px solid var(--line);border-radius:6px">
    <label id="lf-name-l" hidden>Your name</label><input type="text" id="lf-name" hidden autocomplete="name">
    <p class="errs" id="lf-err"></p>
    <div class="row spread"><button class="primary" id="lf-go" type="submit">Sign in</button>
      ${cfg.self_registration && portal.allowRegister ? '<button type="button" id="lf-toggle">Create an account</button>' : ""}</div></form>
    ${portal.otherPortal ? `<p class="muted" style="margin-top:16px">${portal.otherPortal}</p>` : ""}</div>`;
  let registering = false;
  const t = $("#lf-toggle");
  if (t) t.onclick = () => { registering = !registering;
    $("#lf-name").hidden = $("#lf-name-l").hidden = !registering;
    $("#lf-go").textContent = registering ? "Register" : "Sign in";
    t.textContent = registering ? "I already have an account" : "Create an account"; };
  $("#lf").onsubmit = async (ev) => {
    ev.preventDefault(); $("#lf-go").disabled = true; $("#lf-err").textContent = "";
    try {
      const body = { email: $("#lf-email").value, password: $("#lf-pass").value };
      if (registering) body.display_name = $("#lf-name").value;
      await api(registering ? "/auth/register" : "/auth/login", json("POST", body));
      location.reload();
    } catch (e) { $("#lf-err").textContent = e.message; $("#lf-go").disabled = false; }
  };
}

async function startPortal(portal, route) {
  onSessionLost = () => loginView(portal, portal.cfg || {}, "Your session ended. Please sign in again.");
  let cfg = { self_registration: false };
  try { cfg = await api("/auth/config"); } catch { /* defaults */ }
  portal.cfg = cfg;
  let me;
  try { me = await api("/auth/me"); } catch { loginView(portal, cfg); return; }
  if (portal.role && me.role !== portal.role) {
    $("#userbox").innerHTML = `<button id="lo">Sign out</button>`;
    $("#lo").onclick = logout;
    view.innerHTML = `<div class="card"><h1>Not authorised</h1>
      <p>This portal is for administrators. ${portal.otherPortal || ""}</p></div>`;
    return;
  }
  $("#userbox").innerHTML = `<span class="muted">${esc(me.display_name)} (${esc(me.role.toLowerCase())})</span>
    <button id="pw">Change password</button> <button id="lo">Sign out</button>`;
  $("#lo").onclick = logout;
  $("#pw").onclick = changePassword;
  window.me = me;
  window.addEventListener("hashchange", route);
  route();
}

async function logout() {
  try { await api("/auth/logout", { method: "POST" }); } catch { /* ignore */ }
  location.reload();
}

async function changePassword() {
  const cur = prompt("Current password:"); if (cur == null) return;
  const nw = prompt("New password (at least 10 characters):"); if (nw == null) return;
  try { await api("/auth/password", json("POST", { current_password: cur, new_password: nw }));
    toast("Password changed."); } catch (e) { toast(e.message, true); }
}
