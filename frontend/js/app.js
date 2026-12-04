// shared: login token, API calls, top bar
const TOKEN_KEY = "advisor_token";
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

async function api(path, body) {
  const opt = { headers: { Authorization: "Bearer " + (localStorage.getItem(TOKEN_KEY) || "") } };
  if (body !== undefined) { opt.method = "POST"; opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(body); }
  const r = await fetch(path, opt);
  const d = await r.json();
  if (r.status === 401 && d.login) { location.href = "login.html?next=" + encodeURIComponent(location.pathname.slice(1)); throw new Error("Please sign in"); }
  if (!r.ok || d.error) throw new Error(d.error || r.statusText);
  return d;
}

const PAGES = [["setup.html", "Setup"], ["progress.html", "Remaining courses"], ["plan.html", "Next semester"],
               ["advisor.html", "Advisor chat"], ["home.html", "Course catalog"]];

function topbar(active, signedIn = true) {
  document.body.insertAdjacentHTML("afterbegin", `<header class="top"><div class="bar">
    <a class="logo" href="${signedIn ? "progress.html" : "login.html"}"><i>FC</i><span><b>Course Advisor</b><small>Forman Christian College</small></span></a>
    <nav>${PAGES.map(([h, t]) => `<a href="${h}" class="${h === active ? "on" : ""}">${t}</a>`).join("")}</nav>
    <div class="acct" id="acct"></div></div></header>`);
}

function header(active) {
  topbar(active);
  return api("/api/me").then(d => {
    const name = d.user.name || d.user.username;
    const ini = name.split(/\s+/).map(w => w[0]).join("").slice(0, 2).toUpperCase();
    $("acct").innerHTML = `<span>${esc(name)}</span><span class="av" aria-hidden="true">${esc(ini)}</span><button id="logout">Sign out</button>`;
    $("logout").onclick = async () => { await api("/api/logout", { token: localStorage.getItem(TOKEN_KEY) }).catch(() => {});
      localStorage.removeItem(TOKEN_KEY); location.href = "login.html"; };
    return d;
  });
}

/* "still working" line with a seconds counter, for slow AI answers. Returns a stop() function. */
function waiting(el, text) {
  const t0 = Date.now();
  const draw = () => { const s = Math.round((Date.now() - t0) / 1000);
    el.innerHTML = `<span class="spin"></span>${text} <span class="muted">${s}s · keep this page open</span>`; };
  draw(); const id = setInterval(draw, 1000); return () => clearInterval(id);
}
const busy = (el, text) => el.innerHTML = `<div class="msg info"><span class="spin"></span>${text}</div>`;
const fail = (el, e) => el.innerHTML = `<div class="msg err">${esc(e.message || e)}</div>`;
