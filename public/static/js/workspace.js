(() => {
  const toggle = document.getElementById('sidebarToggle');
  const sidebar = document.getElementById('appSidebar');
  if (toggle && sidebar) {
    toggle.addEventListener('click', () => sidebar.classList.toggle('open'));
    document.addEventListener('click', (e) => {
      if (window.innerWidth <= 900 && !sidebar.contains(e.target) && !toggle.contains(e.target)) {
        sidebar.classList.remove('open');
      }
    });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') sidebar.classList.remove('open');
    });
  }

  document.querySelectorAll('[data-user-menu]').forEach((wrap) => {
    const btn = wrap.querySelector('[data-user-menu-btn]');
    const panel = wrap.querySelector('[data-user-menu-panel]');
    if (!btn || !panel) return;

    function closeMenu() {
      panel.hidden = true;
      btn.setAttribute('aria-expanded', 'false');
    }

    btn.addEventListener('click', (e) => {
      e.stopPropagation();
      const willOpen = panel.hidden;
      panel.hidden = !willOpen;
      btn.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
    });

    document.addEventListener('click', (e) => {
      if (!wrap.contains(e.target)) closeMenu();
    });

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') closeMenu();
    });
  });

  const path = window.location.pathname;
  document.querySelectorAll('.side-nav a').forEach((link) => {
    try {
      const target = new URL(link.href, window.location.origin).pathname;
      if (
        target === path ||
        (target !== '/dashboard/' &&
          target !== '/dashboard' &&
          path.startsWith(target.replace(/\/$/, '') + '/'))
      ) {
        link.classList.add('active');
        link.setAttribute('aria-current', 'page');
      }
    } catch (_) {}
  });

  const form = document.getElementById('assistantForm');
  const submit = document.getElementById('assistantSubmit');
  if (form && submit) {
    form.addEventListener('submit', () => {
      if (form.reportValidity()) {
        submit.disabled = true;
        submit.innerHTML = 'Working… <span class="qm-spinner" aria-hidden="true"></span>';
      }
    });
  }
})();
