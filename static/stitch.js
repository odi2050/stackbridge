(() => {
  const root = document.documentElement;
  const theme = document.getElementById('toggle-theme');
  const sidebar = document.getElementById('collapse-sidebar');
  try {
    root.classList.toggle('dark', localStorage.getItem('stackbridge-theme') === 'dark');
    root.classList.toggle('sidebar-collapsed', localStorage.getItem('stackbridge-sidebar') === 'collapsed');
  } catch (_) {}
  if (sidebar) sidebar.setAttribute('aria-expanded', String(!root.classList.contains('sidebar-collapsed')));
  theme?.addEventListener('click', () => {
    const dark = root.classList.toggle('dark');
    try { localStorage.setItem('stackbridge-theme', dark ? 'dark' : 'light'); } catch (_) {}
  });
  sidebar?.addEventListener('click', () => {
    const collapsed = root.classList.toggle('sidebar-collapsed');
    sidebar.setAttribute('aria-expanded', String(!collapsed));
    try { localStorage.setItem('stackbridge-sidebar', collapsed ? 'collapsed' : 'expanded'); } catch (_) {}
  });
  document.querySelectorAll('form[data-confirm]').forEach(form => form.addEventListener('submit', event => {
    if (!confirm(form.dataset.confirm)) event.preventDefault();
  }));
})();
