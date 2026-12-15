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
  view.innerHTML = `<div class="auth-wrap"><div class="auth-card"><div class="logo">G</div>
    <h1>${esc(portal.title)}</h1><p class="sub">${esc(portal.blurb)}</p>
    ${message ? `<p class="errs">${esc(message)}</p>` : ""}
    <form id="lf"><label>Email</label><input type="text" id="lf-email" autocomplete="username" required>
    <label>Password</label><input type="password" id="lf-pass" autocomplete="current-password" required>
    <label id="lf-name-l" hidden>Your name</label><input type="text" id="lf-name" hidden autocomplete="name">
    <p class="errs" id="lf-err"></p>
    <button class="primary" id="lf-go" type="submit">Sign in</button>
    ${cfg.self_registration && portal.allowRegister ? '<div class="alt"><span class="muted" id="lf-q">New here?</span> <button type="button" class="link" id="lf-toggle">Create an account</button></div>' : ""}</form>
    ${portal.otherPortal ? `<p class="muted alt">${portal.otherPortal}</p>` : ""}</div></div>`;
  let registering = false;
  const t = $("#lf-toggle");
  if (t) t.onclick = () => { registering = !registering;
    $("#lf-name").hidden = $("#lf-name-l").hidden = !registering;
    $("#lf-go").textContent = registering ? "Register" : "Sign in";
    $("#lf-q").textContent = registering ? "Already registered?" : "New here?";
    t.textContent = registering ? "Sign in instead" : "Create an account"; };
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
  const initials = (me.display_name || me.email || "?").trim().split(/\s+/).map((w) => w[0]).slice(0, 2).join("").toUpperCase();
  $("#userbox").innerHTML = `<span class="who"><span class="avatar">${esc(initials)}</span>
    <span>${esc(me.display_name)} · ${esc(me.role.toLowerCase())}</span></span>
    <button id="pw">Password</button> <button id="lo">Sign out</button>`;
  $("#lo").onclick = logout;
  $("#pw").onclick = changePassword;
  window.me = me;
  const mark = () => document.querySelectorAll("#mainnav a[data-r]").forEach((a) => {
    const h = location.hash || "#/", r = a.dataset.r;
    const on = r === "home" ? !/^#\/(exams|users)/.test(h) : h.startsWith("#/" + r);
    on ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current");
  });
  window.addEventListener("hashchange", () => { mark(); route(); });
  mark(); route();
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
