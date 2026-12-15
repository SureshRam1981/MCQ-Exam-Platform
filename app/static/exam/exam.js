"use strict";
/* Candidate portal bootstrap and router. */
function showAdminLink() {
  if (window.me?.role === "ADMIN") $("#portal-links").innerHTML = '<a href="/admin/">Admin portal</a>';
}

async function route() {
  showAdminLink();
  const h = location.hash || "#/";
  if (window.cleanup) { window.cleanup(); window.cleanup = null; }
  const at = h.match(/^#\/attempt\/(.+)$/), rs = h.match(/^#\/result\/(.+)$/);
  try {
    if (at) await attemptView(at[1]);
    else if (rs) await resultView(rs[1]);
    else await examsView();
  } catch (e) { view.innerHTML = `<div class="card errs">${esc(e.message)}</div>`; }
}
startPortal({ title: "Sign in to take an exam", blurb: "Use the account your administrator created for you.",
  allowRegister: true,
  otherPortal: 'Administrator? <a href="/admin/">Go to the admin portal</a>.' }, route);
