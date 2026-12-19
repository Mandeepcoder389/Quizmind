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

  const normPath = (p) => (p || '/').replace(/\/+$/, '') || '/';
  const rawPath = normPath(window.location.pathname);
  // Map detail/result/certificate sub-routes to their owning sidebar section.
  let activeLookupPath = rawPath;
  if (
    rawPath.startsWith('/quizzes/result/') ||
    rawPath.startsWith('/quizzes/certificates/') ||
    /^\/quizzes\/attempt\/\d+\/certificate(\.pdf)?$/.test(rawPath)
  ) {
    activeLookupPath = '/quizzes/results';
  } else if (rawPath.startsWith('/dashboard/profile/')) {
    activeLookupPath = '/dashboard/profile';
  }

  const navLinks = Array.from(document.querySelectorAll('.side-nav a'));
  let bestLink = null;
  let bestScore = -1;
  navLinks.forEach((link) => {
    link.classList.remove('active');
    link.removeAttribute('aria-current');
    try {
      const target = normPath(new URL(link.href, window.location.origin).pathname);
      if (target === activeLookupPath) {
        const score = 10000 + target.length;
        if (score > bestScore) {
          bestScore = score;
          bestLink = link;
        }
      } else if (
        target !== '/' &&
        target !== '/dashboard' &&
        activeLookupPath.startsWith(target + '/')
      ) {
        const score = target.length;
        if (score > bestScore) {
          bestScore = score;
          bestLink = link;
        }
      }
    } catch (_) {}
  });
  if (bestLink) {
    bestLink.classList.add('active');
    bestLink.setAttribute('aria-current', 'page');
  }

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

  // Auto-dismiss transient success/info flash banners (e.g., "Signed in with Google.")
  document.querySelectorAll('.flash.success, .flash.info').forEach((flashEl) => {
    window.setTimeout(() => {
      flashEl.classList.add('is-fading');
      window.setTimeout(() => {
        const wrap = flashEl.closest('.flash-wrap');
        flashEl.remove();
        if (wrap && !wrap.querySelector('.flash')) {
          wrap.remove();
        }
      }, 420);
    }, 3200);
  });
})();
