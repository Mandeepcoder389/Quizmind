/* Live Password Strength, Green Checklist & Red Validation Error Controller */
document.addEventListener('DOMContentLoaded', () => {
  const EYE_OPEN = '<i class="fa-regular fa-eye" aria-hidden="true"></i>';
  const EYE_CLOSED = '<i class="fa-regular fa-eye-slash" aria-hidden="true"></i>';

  document.querySelectorAll('[data-pw-toggle]').forEach((btn) => {
    btn.innerHTML = EYE_OPEN;
    btn.addEventListener('click', () => {
      const targetId = btn.getAttribute('data-pw-toggle');
      const input = document.getElementById(targetId);
      if (!input) return;
      const show = input.type === 'password';
      input.type = show ? 'text' : 'password';
      btn.innerHTML = show ? EYE_CLOSED : EYE_OPEN;
      btn.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
      btn.setAttribute('aria-pressed', show ? 'true' : 'false');
    });
  });

  document.querySelectorAll('[data-pw-guard]').forEach((form) => {
    const isOptional = form.getAttribute('data-pw-optional') === 'true';
    const pwInput = form.querySelector('[data-pw-input]');
    const confirmInput = form.querySelector('[data-pw-confirm]');
    const matchNote = form.querySelector('[data-pw-match]');
    const strengthLabel = form.querySelector('[data-pw-strength-label]');
    const strengthFill = form.querySelector('[data-pw-strength-fill]');
    const errorBanner = form.querySelector('[data-pw-error]');
    const ruleItems = {
      len: form.querySelector('[data-pw-rule="len"]'),
      upper: form.querySelector('[data-pw-rule="upper"]'),
      num: form.querySelector('[data-pw-rule="num"]'),
      special: form.querySelector('[data-pw-rule="special"]'),
    };

    if (!pwInput) return;
    if (errorBanner) errorBanner.hidden = true;

    let showValidationErrors = false;

    function evaluatePassword(val) {
      return {
        len: val.length >= 8,
        upper: /[A-Z]/.test(val),
        num: /\d/.test(val),
        special: /[^A-Za-z0-9\s]/.test(val),
      };
    }

    function clearErrorStates() {
      if (errorBanner) {
        errorBanner.hidden = true;
        errorBanner.textContent = '';
      }
      pwInput.classList.remove('is-invalid');
      if (confirmInput) confirmInput.classList.remove('is-invalid');
    }

    function updateUI() {
      const val = pwInput.value || '';
      const checks = evaluatePassword(val);
      let score = 0;
      let missingCount = 0;

      Object.entries(checks).forEach(([key, passed]) => {
        if (passed) {
          score += 1;
        } else {
          missingCount += 1;
        }
        const item = ruleItems[key];
        if (!item) return;
        const markError = showValidationErrors && !passed && (!isOptional || val.length > 0);
        item.classList.toggle('is-met', passed);
        item.classList.toggle('is-error', markError);
        const dot = item.querySelector('.pw-rule-dot');
        if (dot) dot.textContent = passed ? '✓' : (markError ? '✕' : '•');
      });

      if (strengthFill) {
        strengthFill.classList.remove('lvl-1', 'lvl-2', 'lvl-3', 'lvl-4');
        if (val.length > 0) {
          strengthFill.classList.add(`lvl-${Math.max(1, score)}`);
        }
      }

      if (strengthLabel) {
        strengthLabel.classList.remove('lvl-1', 'lvl-2', 'lvl-3', 'lvl-4');
        if (!val.length) {
          strengthLabel.textContent = showValidationErrors && !isOptional ? 'Required' : '';
          if (showValidationErrors && !isOptional) strengthLabel.classList.add('lvl-1');
        } else if (score <= 1) {
          strengthLabel.textContent = 'Weak';
          strengthLabel.classList.add('lvl-1');
        } else if (score === 2) {
          strengthLabel.textContent = 'Fair';
          strengthLabel.classList.add('lvl-2');
        } else if (score === 3) {
          strengthLabel.textContent = 'Good';
          strengthLabel.classList.add('lvl-3');
        } else {
          strengthLabel.textContent = 'Strong';
          strengthLabel.classList.add('lvl-4');
        }
      }

      if (confirmInput && matchNote) {
        const cval = confirmInput.value || '';
        matchNote.classList.remove('is-match', 'is-mismatch');
        if (!cval.length) {
          matchNote.textContent =
            showValidationErrors && val.length > 0 ? 'Please confirm your password' : '';
          if (showValidationErrors && val.length > 0) matchNote.classList.add('is-mismatch');
        } else if (val === cval) {
          matchNote.textContent = '✓ Passwords match';
          matchNote.classList.add('is-match');
          confirmInput.classList.remove('is-invalid');
        } else {
          matchNote.textContent = 'Passwords do not match';
          matchNote.classList.add('is-mismatch');
        }
      }

      if (showValidationErrors) {
        if (isOptional && !val.length && (!confirmInput || !confirmInput.value)) {
          clearErrorStates();
        } else {
          pwInput.classList.toggle('is-invalid', missingCount > 0);
          if (confirmInput) {
            confirmInput.classList.toggle('is-invalid', val !== (confirmInput.value || ''));
          }
        }
      }
    }

    pwInput.addEventListener('input', updateUI);
    if (confirmInput) confirmInput.addEventListener('input', updateUI);

    form.addEventListener('submit', (e) => {
      const val = pwInput.value || '';
      const cval = confirmInput ? (confirmInput.value || '') : val;

      if (isOptional && !val.length && !cval.length) {
        clearErrorStates();
        return;
      }

      const checks = evaluatePassword(val);
      const allPassed = Object.values(checks).every(Boolean);
      if (!allPassed) {
        e.preventDefault();
        showValidationErrors = true;
        updateUI();
        pwInput.focus();
        return;
      }
      if (confirmInput && val !== cval) {
        e.preventDefault();
        showValidationErrors = true;
        updateUI();
        confirmInput.focus();
      }
    });

    updateUI();
  });
});
