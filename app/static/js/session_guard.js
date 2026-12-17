/* Auto-logout guard: signs user out when leaving/closing the site and reopening it. */
(() => {
  const body = document.body;
  if (!body) return;

  const nonce = body.dataset.qmAuthNonce || '';
  const isBootstrap = body.dataset.qmAuthBootstrap === '1';
  const autoLogoutUrl = body.dataset.qmAutoLogoutUrl || '/auth/auto-logout';
  const loginUrl = body.dataset.qmLoginUrl || '/auth/login';
  const csrfToken = body.dataset.qmCsrf || '';

  if (!nonce && !autoLogoutUrl) return;

  const NONCE_KEY = 'qm_tab_nonce';
  const INTERNAL_KEY = 'qm_internal_nav';
  const LEFT_KEY = 'qm_left_site';

  if (isBootstrap && nonce) {
    try {
      sessionStorage.setItem(NONCE_KEY, nonce);
      sessionStorage.removeItem(INTERNAL_KEY);
      sessionStorage.removeItem(LEFT_KEY);
    } catch (_) {}
  }

  let loggingOut = false;
  function performAutoLogout() {
    if (loggingOut) return;
    loggingOut = true;
    document.documentElement.style.visibility = 'hidden';
    try {
      sessionStorage.removeItem(NONCE_KEY);
      sessionStorage.removeItem(INTERNAL_KEY);
      sessionStorage.removeItem(LEFT_KEY);
    } catch (_) {}
    fetch(autoLogoutUrl, {
      method: 'POST',
      headers: {
        'X-CSRFToken': csrfToken,
        'Content-Type': 'application/json',
      },
      credentials: 'same-origin',
      body: '{}',
    })
      .catch(() => {})
      .finally(() => {
        window.location.replace(loginUrl);
      });
  }

  function validateSessionState(fromBfCache) {
    if (!body.dataset.qmAuthenticated) return;
    let navType = '';
    try {
      const entries = performance.getEntriesByType && performance.getEntriesByType('navigation');
      navType = entries && entries[0] ? entries[0].type : '';
    } catch (_) {}

    let stored = '';
    let leftSite = '';
    let wasInternal = '';
    try {
      stored = sessionStorage.getItem(NONCE_KEY) || '';
      leftSite = sessionStorage.getItem(LEFT_KEY) || '';
      wasInternal = sessionStorage.getItem(INTERNAL_KEY) || '';
      sessionStorage.removeItem(INTERNAL_KEY);
      sessionStorage.removeItem(LEFT_KEY);
    } catch (_) {}

    // New tab / closed tab / closed browser & reopened -> no matching tab nonce.
    if (!nonce || !stored || stored !== nonce) {
      performAutoLogout();
      return;
    }

    // Returned via URL bar/bookmark/Back after leaving to another site (excluding explicit reloads).
    if (leftSite === '1' && !wasInternal && (fromBfCache || navType !== 'reload')) {
      performAutoLogout();
    }
  }

  validateSessionState(false);

  let internalNav = false;
  function markInternalNavigation() {
    internalNav = true;
    try {
      sessionStorage.setItem(INTERNAL_KEY, '1');
      sessionStorage.removeItem(LEFT_KEY);
    } catch (_) {}
    setTimeout(() => {
      internalNav = false;
    }, 3000);
  }

  document.addEventListener(
    'click',
    (e) => {
      const link = e.target && e.target.closest ? e.target.closest('a[href]') : null;
      if (!link) return;
      if (link.target && link.target !== '_self') return;
      const href = link.getAttribute('href') || '';
      if (!href || href.startsWith('#') || href.startsWith('javascript:')) return;
      try {
        const dest = new URL(link.href, window.location.origin);
        if (dest.origin === window.location.origin) {
          markInternalNavigation();
        }
      } catch (_) {}
    },
    true
  );

  document.addEventListener('submit', () => markInternalNavigation(), true);

  if (typeof HTMLFormElement !== 'undefined' && HTMLFormElement.prototype.submit) {
    const origFormSubmit = HTMLFormElement.prototype.submit;
    HTMLFormElement.prototype.submit = function wrappedSubmit() {
      markInternalNavigation();
      return origFormSubmit.apply(this, arguments);
    };
  }

  document.addEventListener('keydown', (e) => {
    const key = (e.key || '').toUpperCase();
    if (key === 'F5' || ((e.ctrlKey || e.metaKey) && key === 'R')) {
      markInternalNavigation();
    }
  });

  window.addEventListener('pagehide', () => {
    if (!body.dataset.qmAuthenticated || loggingOut) return;
    if (!internalNav) {
      try {
        sessionStorage.setItem(LEFT_KEY, '1');
      } catch (_) {}
    }
  });

  window.addEventListener('pageshow', (e) => {
    if (e.persisted) {
      validateSessionState(true);
    }
  });
})();
