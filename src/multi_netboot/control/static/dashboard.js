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
