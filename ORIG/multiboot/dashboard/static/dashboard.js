function showFlash(message, kind) {
  const el = document.getElementById('flash');
  if (el) {
    el.textContent = message;
    el.className = 'alert alert-' + (kind || 'info');
    el.classList.remove('d-none');
  }
  const wrap = document.getElementById('toast-container');
  if (!wrap) return;
  const toast = document.createElement('div');
  toast.className = 'toast align-items-center text-bg-' + (kind === 'danger' ? 'danger' : kind === 'success' ? 'success' : 'info') + ' border-0';
  toast.setAttribute('role', 'alert');
  toast.innerHTML = '<div class="d-flex"><div class="toast-body">' + message + '</div><button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button></div>';
  wrap.appendChild(toast);
  const t = new bootstrap.Toast(toast, { delay: 4000 });
  t.show();
  toast.addEventListener('hidden.bs.toast', () => toast.remove());
}

async function apiFetch(url, options) {
  const opts = Object.assign({ credentials: 'same-origin' }, options || {});
  return fetch(url, opts);
}

document.addEventListener('DOMContentLoaded', () => {
  const toggle = document.getElementById('theme-toggle');
  if (localStorage.getItem('mb-dark') === '1') {
    document.body.classList.add('dark-mode');
  }
  if (toggle) {
    toggle.addEventListener('click', e => {
      e.preventDefault();
      document.body.classList.toggle('dark-mode');
      localStorage.setItem('mb-dark', document.body.classList.contains('dark-mode') ? '1' : '0');
    });
  }
  document.querySelectorAll('form.mb-ctrl-s').forEach(form => {
    document.addEventListener('keydown', e => {
      if ((e.ctrlKey || e.metaKey) && e.key === 's') {
        e.preventDefault();
        form.requestSubmit();
      }
    });
  });
});
