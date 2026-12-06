// StudentPay front end: plain JavaScript, hash routing, JSON API with the encrypted session cookie.
const $app = document.getElementById("app");
const $toast = document.getElementById("toast");
let me = null;

const esc = (v) =>
  String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const rm = (cents) => `RM ${(cents / 100).toLocaleString("en-MY", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const fmtDate = (iso) => new Date(iso.length === 10 ? `${iso}T00:00` : iso).toLocaleDateString("en-MY", { day: "numeric", month: "short", year: "numeric" });
const todayIso = () => new Date().toISOString().slice(0, 10);

async function api(path, { method = "GET", body } = {}) {
  const res = await fetch(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
    credentials: "same-origin",
  });
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && path !== "/api/login") {
    const wasSignedIn = me !== null;
    me = null;
    renderLogin(wasSignedIn ? "Your session has ended. Please sign in again." : "");
    throw new Error("unauthorised");
  }
  if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
  return data;
}

function toast(msg) {
  $toast.textContent = msg;
  $toast.hidden = false;
  clearTimeout(toast.t);
  toast.t = setTimeout(() => ($toast.hidden = true), 2600);
}

const icons = {
  logo: '<svg viewBox="0 0 32 32" width="18" height="18"><path d="M16 7 4 13l12 6 12-6zM9 16v5c0 2 3.5 4 7 4s7-2 7-4v-5l-7 3.5z" fill="white"/></svg>',
  fees: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 10h18M7 15h4"/></svg>',
  receipt: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6M9 12h6"/></svg>',
  user: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/></svg>',
  lock: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="10.5" width="16" height="10" rx="2"/><path d="M8 10.5V7a4 4 0 0 1 8 0v3.5"/></svg>',
};

function shell(active, inner) {
  const link = (href, key, icon, label) => `<a href="${href}" ${active === key ? 'aria-current="page"' : ""}>${icons[icon]}${label}</a>`;
  $app.innerHTML = `
    <div class="shell">
      <aside class="sidebar">
        <div class="brand"><span class="brand-mark">${icons.logo}</span>StudentPay</div>
        <nav class="nav" aria-label="Main">
          ${link("#/", "fees", "fees", "Fees")}
          ${link("#/receipts", "receipts", "receipt", "Receipts")}
          ${link("#/account", "account", "user", "Account")}
        </nav>
        <div class="sidebar-foot">
          <div class="who small"><strong>${esc(me.name)}</strong><span class="muted">${esc(me.id)}</span></div>
          <button class="link small" id="logout" style="justify-self:start">Sign out</button>
        </div>
      </aside>
      <main class="main" id="main">${inner}</main>
    </div>
    <div class="conn" id="conn"></div>`;
  document.getElementById("logout").onclick = async () => {
    await api("/api/logout", { method: "POST" }).catch(() => {});
    me = null;
    location.hash = "#/";
    renderLogin();
  };
  showConnection();
}

async function showConnection() {
  const el = document.getElementById("conn");
  const c = await api("/api/connection").catch(() => null);
  if (!el || !c) return;
  el.innerHTML = c.encrypted
    ? `<span class="badge ok" title="${esc(c.cipher || "")}">${icons.lock} Encrypted${c.protocol ? ` · ${esc(c.protocol)}` : ""}</span>`
    : '<span class="badge danger">Not encrypted (HTTP)</span>';
}

const loading = '<div class="empty">Loading…</div>';

// ---------- sign in / register ----------
function renderLogin(message = "", mode = "login") {
  const isLogin = mode === "login";
  $app.innerHTML = `
    <div class="login-wrap">
      <div class="card card-pad login">
        <div class="brand"><span class="brand-mark">${icons.logo}</span>StudentPay</div>
        <p class="muted" style="margin:0 0 18px">${isLogin ? "Sign in to pay your fees" : "Create your student account"}</p>
        <form class="form" id="auth-form" novalidate>
          <label>Student ID <input name="student_id" placeholder="S1001" autocomplete="username" required autofocus></label>
          ${isLogin ? "" : '<label>Full name <input name="name" autocomplete="name" required></label>'}
          <label>Password <input name="password" type="password" autocomplete="${isLogin ? "current-password" : "new-password"}" required></label>
          <p class="error" id="auth-error">${esc(message)}</p>
          <button class="primary" type="submit">${isLogin ? "Sign in" : "Create account"}</button>
        </form>
        <p class="small" style="margin:14px 0 0">${isLogin ? 'New student? <button class="link" id="switch">Create an account</button>' : 'Already registered? <button class="link" id="switch">Sign in</button>'}</p>
        ${isLogin ? '<p class="hint" style="margin:14px 0 0">Demo account: <span class="mono">S1001</span> / <span class="mono">password123</span>. All data is fake.</p>' : ""}
      </div>
    </div>`;
  document.getElementById("switch").onclick = () => renderLogin("", isLogin ? "register" : "login");
  const form = document.getElementById("auth-form");
  form.onsubmit = async (e) => {
    e.preventDefault();
    const btn = form.querySelector("button[type=submit]");
    btn.disabled = true;
    const body = Object.fromEntries(new FormData(form));
    try {
      if (!isLogin) await api("/api/register", { method: "POST", body });
      const { student } = await api("/api/login", { method: "POST", body: { student_id: body.student_id, password: body.password } });
      me = student;
      if (!isLogin) toast("Account created");
      route();
    } catch (err) {
      document.getElementById("auth-error").textContent = err.message;
    } finally {
      btn.disabled = false;
    }
  };
}

// ---------- fees ----------
async function renderFees() {
  shell("fees", `
    <div class="page-head"><div><h1>Fees</h1><p class="muted">${esc(me.programme)}</p></div></div>
    <div id="fees">${loading}</div>
    <dialog id="pay-dialog" aria-labelledby="pay-title">
      <div class="card-head"><h2 id="pay-title">Pay invoice</h2></div>
      <form class="form" id="pay-form">
        <div><div class="muted small" id="pay-desc"></div><div class="total" id="pay-amount"></div></div>
        <fieldset class="cards" style="border:0;padding:0;margin:0">
          <legend class="small muted" style="margin-bottom:8px">Pay with a saved card (test cards only)</legend>
          <label class="card-option"><input type="radio" name="card" value="test-4242" checked> Visa •••• 4242 <span class="badge" style="margin-left:auto">Test</span></label>
          <label class="card-option"><input type="radio" name="card" value="test-1881"> Mastercard •••• 1881 <span class="badge" style="margin-left:auto">Test</span></label>
        </fieldset>
        <div class="secure-box small"><strong>${icons.lock} Your card token is encrypted for the payment provider</strong>
          <span>The provider's public key wraps the token before it leaves StudentPay.</span></div>
        <p class="error" id="pay-error"></p>
        <div class="actions"><button type="button" id="pay-cancel">Cancel</button><button class="primary" type="submit" id="pay-go">Pay now</button></div>
      </form>
    </dialog>`);
  const invoices = await api("/api/invoices");
  const unpaid = invoices.filter((i) => i.status !== "paid");
  const total = unpaid.reduce((n, i) => n + i.amount_cents, 0);
  const nextDue = unpaid.map((i) => i.due_date).sort()[0];
  document.getElementById("fees").innerHTML = `
    <div class="grid grid-3" style="margin-bottom:16px">
      <div class="card card-pad stat"><div class="label">Outstanding</div><div class="value">${rm(total)}</div></div>
      <div class="card card-pad stat"><div class="label">Unpaid invoices</div><div class="value">${unpaid.length}</div></div>
      <div class="card card-pad stat"><div class="label">Next due</div><div class="value" style="font-size:1.4rem">${nextDue ? fmtDate(nextDue) : "—"}</div></div>
    </div>
    <section class="card">
      <div class="card-head"><h2>Invoices</h2></div>
      ${invoices.length ? `<table><thead><tr><th>Description</th><th>Due</th><th>Amount</th><th>Status</th><th></th></tr></thead><tbody>
        ${invoices.map((i) => `<tr>
          <td><strong>${esc(i.description)}</strong></td>
          <td>${fmtDate(i.due_date)}${i.status !== "paid" && i.due_date < todayIso() ? ' <span class="badge danger">Overdue</span>' : ""}</td>
          <td class="amount">${rm(i.amount_cents)}</td>
          <td>${i.status === "paid" ? '<span class="badge ok">Paid</span>' : '<span class="badge warn">Unpaid</span>'}</td>
          <td style="text-align:right">${i.status === "paid" ? '<a class="small" href="#/receipts">Receipt</a>' : `<button class="primary" data-pay="${esc(i.id)}">Pay</button>`}</td>
        </tr>`).join("")}</tbody></table>` : '<div class="empty">No invoices.</div>'}
    </section>`;
  const dlg = document.getElementById("pay-dialog");
  let current = null;
  document.querySelectorAll("[data-pay]").forEach((b) => {
    b.onclick = () => {
      current = invoices.find((i) => i.id === b.dataset.pay);
      document.getElementById("pay-desc").textContent = current.description;
      document.getElementById("pay-amount").textContent = rm(current.amount_cents);
      document.getElementById("pay-error").textContent = "";
      dlg.showModal();
    };
  });
  document.getElementById("pay-cancel").onclick = () => dlg.close();
  document.getElementById("pay-form").onsubmit = async (e) => {
    e.preventDefault();
    const btn = document.getElementById("pay-go");
    btn.disabled = true;
    try {
      await api(`/api/invoices/${encodeURIComponent(current.id)}/pay`, { method: "POST", body: { card: new FormData(e.target).get("card") } });
      dlg.close();
      toast("Payment received. Receipt saved.");
      renderFees();
    } catch (err) {
      document.getElementById("pay-error").textContent = err.message;
    } finally {
      btn.disabled = false;
    }
  };
}

// ---------- receipts ----------
async function renderReceipts() {
  shell("receipts", `<div class="page-head"><div><h1>Receipts</h1><p class="muted">Every receipt is signed so it can't be altered.</p></div></div><section class="card" id="rc">${loading}</section>`);
  const [payments, invoices] = await Promise.all([api("/api/payments"), api("/api/invoices")]);
  const desc = new Map(invoices.map((i) => [i.id, i.description]));
  document.getElementById("rc").innerHTML = payments.length
    ? `<table><thead><tr><th>Date</th><th>For</th><th>Card</th><th>Amount</th><th>Signature</th></tr></thead><tbody>
      ${payments.map((p) => `<tr>
        <td>${fmtDate(p.created_at)}<div class="small muted mono">${esc(p.receipt_id.slice(0, 12))}</div></td>
        <td>${esc(desc.get(p.invoice_id) || "Invoice")}</td>
        <td>•••• ${esc(p.card_last4)}</td>
        <td class="amount">${rm(p.amount_cents)}</td>
        <td>${p.signature_valid ? '<span class="badge ok">Verified</span>' : '<span class="badge danger">Invalid</span>'}
          <div class="small muted mono" title="Card token as stored: RSA-wrapped for the payment provider">${esc(p.wrapped_token_preview)}</div></td>
      </tr>`).join("")}</tbody></table>`
    : '<div class="empty">No payments yet.</div>';
}

// ---------- account ----------
function renderAccount() {
  shell("account", `
    <div class="page-head"><div><h1>Account</h1></div></div>
    <div class="grid grid-2">
      <section class="card card-pad"><h2 style="margin-bottom:14px">Profile</h2>
        <dl class="kv"><dt>Student ID</dt><dd class="mono">${esc(me.id)}</dd><dt>Name</dt><dd>${esc(me.name)}</dd><dt>Programme</dt><dd>${esc(me.programme)}</dd></dl>
      </section>
      <section class="card card-pad"><h2 style="margin-bottom:14px">Change password</h2>
        <form class="form" id="pw-form" novalidate>
          <label>Current password <input name="current" type="password" autocomplete="current-password" required></label>
          <label>New password <input name="new" type="password" autocomplete="new-password" minlength="8" required></label>
          <p class="error" id="pw-error"></p>
          <button class="primary" type="submit" style="justify-self:start">Update password</button>
        </form>
      </section>
    </div>`);
  document.getElementById("pw-form").onsubmit = async (e) => {
    e.preventDefault();
    try {
      await api("/api/password", { method: "POST", body: Object.fromEntries(new FormData(e.target)) });
      e.target.reset();
      document.getElementById("pw-error").textContent = "";
      toast("Password updated");
    } catch (err) {
      document.getElementById("pw-error").textContent = err.message;
    }
  };
}

// ---------- router ----------
async function route() {
  if (!me) {
    me = await api("/api/me").catch(() => null);
    if (!me) return;
  }
  const path = location.hash.replace(/^#/, "") || "/";
  try {
    if (path.startsWith("/receipts")) await renderReceipts();
    else if (path.startsWith("/account")) renderAccount();
    else await renderFees();
  } catch (err) {
    if (err.message !== "unauthorised") {
      const main = document.getElementById("main");
      if (main) main.innerHTML = `<div class="card empty">Something went wrong: ${esc(err.message)}</div>`;
    }
  }
}

window.addEventListener("hashchange", route);
route();
