"use strict";
/* Admin portal bootstrap and router. */
async function route() {
  const h = location.hash || "#/";
  if (window.cleanup) { window.cleanup(); window.cleanup = null; }
  const m = h.match(/^#\/rev\/(.+)$/);
  try {
    if (m) await reviewView(m[1]);
    else if (h.startsWith("#/exams")) await examsAdminView();
    else if (h.startsWith("#/users")) await usersView();
    else await home();
  } catch (e) { view.innerHTML = `<div class="card errs">${esc(e.message)}</div>`; }
}
startPortal({ title: "Administrator sign in", blurb: "Upload PDFs, review and publish exams, manage users.",
  role: "ADMIN", allowRegister: false,
  otherPortal: 'Taking an exam? <a href="/exam/">Go to the exam portal</a>.' }, route);
