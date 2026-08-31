async function api(url, opts) {
  const token = window.MULTI_NETBOOT_TOKEN;
  const headers = Object.assign({}, (opts && opts.headers) || {});
  if (token) headers["X-Multi-Netboot-Token"] = token;
  const resp = await fetch(url, Object.assign({}, opts, {headers}));
  const text = await resp.text();
  let data;
  try { data = JSON.parse(text); } catch { data = {detail: text}; }
  if (!resp.ok) {
    flash(data.detail || resp.statusText, false);
    return null;
  }
  return data;
}

function flash(msg, ok) {
  const el = document.getElementById("flash");
  if (!el) return;
  el.classList.remove("d-none", "alert-success", "alert-danger");
  el.classList.add(ok ? "alert-success" : "alert-danger");
  el.textContent = typeof msg === "string" ? msg : JSON.stringify(msg);
}

document.addEventListener("DOMContentLoaded", () => {
  const toggle = document.getElementById("theme-toggle");
  if (localStorage.getItem("mn-dark") === "1") {
    document.body.classList.add("dark-mode");
  }
  if (toggle) {
    toggle.addEventListener("click", (e) => {
      e.preventDefault();
      document.body.classList.toggle("dark-mode");
      localStorage.setItem("mn-dark", document.body.classList.contains("dark-mode") ? "1" : "0");
    });
  }
  document.querySelectorAll("[data-daemon-action]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const site = btn.dataset.site;
      const action = btn.dataset.daemonAction;
      const name = btn.dataset.name || "";
      const r = await api(`/api/v1/sites/${site}/daemons/${action}`, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({names: name ? [name] : [], dry_run: false}),
      });
      if (r) location.reload();
    });
  });
});
