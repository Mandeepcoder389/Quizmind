/* Email OTP Verification & Role Section Controller */
document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('[data-otp-form]').forEach((form) => {
    const purpose = form.getAttribute('data-otp-form');
    const otpRequired = form.getAttribute('data-otp-required') === 'true';
    const sendUrl = form.getAttribute('data-otp-send-url');
    const verifyUrl = form.getAttribute('data-otp-verify-url');
    const csrfInput = form.querySelector('input[name="csrf_token"]');
    const emailInput = form.querySelector('[data-otp-email]');
    const nameInput = form.querySelector('input[name="full_name"]');
    const roleSelect = form.querySelector('[data-otp-role]');
    const academicIdLabel = form.querySelector('[data-academic-id-label]');
    const academicIdInput = form.querySelector('#reg-academic-id');
    const loginRoleInput = form.querySelector('[data-login-role-input]');
    const card = form.closest('.auth-card');
    const loginTabs = card ? Array.from(card.querySelectorAll('[data-login-role]')) : [];
    const googleSection = card ? card.querySelector('[data-google-login-section]') : null;
    const loginSubtitle = card ? card.querySelector('[data-login-subtitle]') : null;
    const roleHint = form.querySelector('[data-otp-role-hint]');
    const sendBtn = form.querySelector('[data-otp-send]');
    const panel = form.querySelector('[data-otp-panel]');
    const subText = form.querySelector('[data-otp-sub]');
    const digits = Array.from(form.querySelectorAll('[data-otp-digit]'));
    const verifyBtn = form.querySelector('[data-otp-verify]');
    const resendBtn = form.querySelector('[data-otp-resend]');
    const feedback = form.querySelector('[data-otp-feedback]');

    let verifiedEmail = (form.getAttribute('data-otp-verified-email') || '').trim().toLowerCase();
    let resendTimer = null;
    let isSending = false;
    let isVerifying = false;

    function getSelectedRole() {
      if (purpose === 'login' && loginRoleInput) {
        return (loginRoleInput.value || 'student').trim().toLowerCase();
      }
      if (roleSelect) {
        return (roleSelect.value || 'student').trim().toLowerCase();
      }
      return 'student';
    }

    function isRoleOtpRequired() {
      if (!otpRequired) return false;
      if (purpose === 'login' && getSelectedRole() === 'admin') return false;
      return true;
    }

    function syncRegisterLabels() {
      if (!roleSelect) return;
      const isTeacher = getSelectedRole() === 'teacher';
      if (academicIdLabel) {
        academicIdLabel.textContent = isTeacher ? 'Staff ID' : 'Student ID';
      }
      if (academicIdInput) {
        academicIdInput.placeholder = isTeacher ? 'e.g. FAC-2026-12' : 'e.g. STU-2026-041';
      }
    }

    function setRoleHint(msg) {
      if (!roleHint) return;
      roleHint.textContent = msg || '';
      roleHint.hidden = !msg;
    }

    function syncLoginRoleUI(role) {
      const cleanRole = ['student', 'teacher', 'admin'].includes(role) ? role : 'student';
      if (loginRoleInput) loginRoleInput.value = cleanRole;
      loginTabs.forEach((tab) => {
        const active = tab.getAttribute('data-login-role') === cleanRole;
        tab.classList.toggle('is-active', active);
        tab.setAttribute('aria-selected', active ? 'true' : 'false');
      });
      const isAdmin = cleanRole === 'admin';
      if (googleSection) googleSection.hidden = isAdmin;
      if (loginSubtitle) {
        loginSubtitle.textContent = isAdmin
          ? 'Administrator sign-in with your account credentials.'
          : 'Choose your role and verify your email with OTP to continue.';
      }
      if (sendBtn) sendBtn.hidden = !otpRequired || isAdmin;
      if (isAdmin && panel) panel.hidden = true;
      if (emailInput) emailInput.classList.remove('is-invalid');
      setRoleHint('');
    }

    if (purpose === 'login' && loginTabs.length) {
      loginTabs.forEach((tab) => {
        tab.addEventListener('click', () => {
          syncLoginRoleUI(tab.getAttribute('data-login-role'));
        });
      });
      syncLoginRoleUI(getSelectedRole());
    }

    if (purpose === 'register' && roleSelect) {
      roleSelect.addEventListener('change', syncRegisterLabels);
      syncRegisterLabels();
    }

    if (!emailInput || !sendBtn || !panel || !digits.length) return;

    function getCsrfToken() {
      return csrfInput ? csrfInput.value : '';
    }

    function setFeedback(msg, tone = 'error') {
      if (!feedback) return;
      feedback.textContent = msg || '';
      feedback.hidden = !msg;
      feedback.classList.remove('is-error', 'is-ok');
      if (msg) feedback.classList.add(tone === 'ok' ? 'is-ok' : 'is-error');
    }

    function clearDigitsError() {
      digits.forEach((d) => d.classList.remove('is-invalid'));
    }

    function startResendCooldown(seconds) {
      if (!resendBtn) return;
      clearInterval(resendTimer);
      let left = Math.max(1, seconds || 30);
      resendBtn.disabled = true;
      resendBtn.textContent = `Resend in ${left}s`;
      resendTimer = setInterval(() => {
        left -= 1;
        if (left <= 0) {
          clearInterval(resendTimer);
          resendBtn.disabled = false;
          resendBtn.textContent = 'Resend code';
        } else {
          resendBtn.textContent = `Resend in ${left}s`;
        }
      }, 1000);
    }

    function applyVerifiedUI(email) {
      verifiedEmail = email.trim().toLowerCase();
      emailInput.classList.remove('is-invalid');
      panel.hidden = true;
      sendBtn.classList.add('is-verified');
      sendBtn.textContent = '✓ Verified';
      sendBtn.disabled = true;
      setFeedback('', 'ok');
      setRoleHint('');
    }

    function resetVerifiedUI() {
      verifiedEmail = '';
      sendBtn.classList.remove('is-verified');
      sendBtn.textContent = 'Verify email';
      sendBtn.disabled = false;
    }

    async function requestOtp() {
      if (isSending || !isRoleOtpRequired()) return;
      const email = (emailInput.value || '').trim().toLowerCase();
      if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) {
        emailInput.classList.add('is-invalid');
        panel.hidden = false;
        setFeedback('Enter a valid email address first.', 'error');
        emailInput.focus();
        return;
      }
      emailInput.classList.remove('is-invalid');
      setRoleHint('');
      isSending = true;
      sendBtn.disabled = true;
      sendBtn.textContent = 'Sending...';
      if (resendBtn) resendBtn.disabled = true;
      setFeedback('', 'ok');

      try {
        const res = await fetch(sendUrl, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': getCsrfToken(),
          },
          credentials: 'same-origin',
          body: JSON.stringify({
            email,
            purpose,
            role: getSelectedRole(),
            full_name: nameInput ? nameInput.value.trim() : '',
          }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok || !data.ok) {
          panel.hidden = false;
          setFeedback(data.error || 'Could not send verification code.', 'error');
          if (data.retry_after) {
            startResendCooldown(data.retry_after);
          } else if (resendBtn) {
            resendBtn.disabled = false;
            resendBtn.textContent = 'Resend code';
          }
          sendBtn.disabled = false;
          sendBtn.textContent = 'Verify email';
          return;
        }

        if (data.otp_not_required) {
          panel.hidden = true;
          sendBtn.disabled = false;
          sendBtn.textContent = 'Verify email';
          setRoleHint(data.message || 'Email OTP is not required for this account.');
          return;
        }

        if (subText) {
          subText.textContent = `Enter the 6-digit code sent to ${email}.`;
        }
        panel.hidden = false;
        digits.forEach((d) => { d.value = ''; });
        clearDigitsError();
        digits[0].focus();
        setFeedback('Verification code sent. Check your inbox.', 'ok');
        startResendCooldown(data.cooldown || 30);
        sendBtn.disabled = false;
        sendBtn.textContent = 'Verify email';
      } catch (_) {
        panel.hidden = false;
        setFeedback('Network error while sending code. Please try again.', 'error');
        sendBtn.disabled = false;
        sendBtn.textContent = 'Verify email';
      } finally {
        isSending = false;
      }
    }

    async function submitOtpCode() {
      if (isVerifying) return;
      const email = (emailInput.value || '').trim().toLowerCase();
      const code = digits.map((d) => (d.value || '').trim()).join('');
      if (code.length !== 6 || !/^\d{6}$/.test(code)) {
        digits.forEach((d) => {
          if (!/^\d$/.test(d.value || '')) d.classList.add('is-invalid');
        });
        setFeedback('Enter all 6 digits of your verification code.', 'error');
        return;
      }

      isVerifying = true;
      if (verifyBtn) {
        verifyBtn.disabled = true;
        verifyBtn.textContent = 'Verifying...';
      }
      clearDigitsError();

      try {
        const res = await fetch(verifyUrl, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': getCsrfToken(),
          },
          credentials: 'same-origin',
          body: JSON.stringify({ email, purpose, code }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok || !data.ok) {
          digits.forEach((d) => d.classList.add('is-invalid'));
          setFeedback(data.error || 'Invalid verification code.', 'error');
          return;
        }
        clearInterval(resendTimer);
        applyVerifiedUI(email);
      } catch (_) {
        setFeedback('Network error while verifying code. Try again.', 'error');
      } finally {
        isVerifying = false;
        if (verifyBtn) {
          verifyBtn.disabled = false;
          verifyBtn.textContent = 'Verify code';
        }
      }
    }

    sendBtn.addEventListener('click', requestOtp);
    if (resendBtn) resendBtn.addEventListener('click', requestOtp);
    if (verifyBtn) verifyBtn.addEventListener('click', submitOtpCode);

    emailInput.addEventListener('input', () => {
      const current = (emailInput.value || '').trim().toLowerCase();
      if (verifiedEmail && current !== verifiedEmail) {
        resetVerifiedUI();
      }
      if (purpose === 'login') setRoleHint('');
    });

    // 6-digit OTP box auto-advance, backspace, and paste handling.
    digits.forEach((input, idx) => {
      input.addEventListener('input', () => {
        clearDigitsError();
        const cleaned = (input.value || '').replace(/\D/g, '');
        if (cleaned.length > 1) {
          cleaned.slice(0, 6).split('').forEach((ch, offset) => {
            if (digits[offset]) digits[offset].value = ch;
          });
          const nextIdx = Math.min(5, cleaned.length - 1);
          digits[nextIdx].focus();
          if (cleaned.length >= 6) submitOtpCode();
          return;
        }
        input.value = cleaned;
        if (cleaned && idx < digits.length - 1) {
          digits[idx + 1].focus();
        } else if (cleaned && idx === digits.length - 1 && digits.every((d) => /^\d$/.test(d.value))) {
          submitOtpCode();
        }
      });

      input.addEventListener('keydown', (e) => {
        if (e.key === 'Backspace' && !input.value && idx > 0) {
          digits[idx - 1].focus();
          digits[idx - 1].value = '';
        } else if (e.key === 'Enter') {
          e.preventDefault();
          submitOtpCode();
        }
      });

      input.addEventListener('paste', (e) => {
        const pasted = (e.clipboardData || window.clipboardData).getData('text') || '';
        const nums = pasted.replace(/\D/g, '').slice(0, 6);
        if (!nums) return;
        e.preventDefault();
        nums.split('').forEach((ch, offset) => {
          if (digits[offset]) digits[offset].value = ch;
        });
        digits[Math.min(5, nums.length - 1)].focus();
        if (nums.length === 6) submitOtpCode();
      });
    });

    // On register, require email verification before submitting.
    if (purpose === 'register' && otpRequired) {
      form.addEventListener('submit', (e) => {
        const current = (emailInput.value || '').trim().toLowerCase();
        if (verifiedEmail !== current) {
          e.preventDefault();
          emailInput.classList.add('is-invalid');
          panel.hidden = false;
          setFeedback('Click Verify email and enter the 6-digit OTP code before creating an account.', 'error');
          if (!digits[0].value) {
            sendBtn.focus();
          } else {
            digits[0].focus();
          }
        }
      });
    }

    // Restore verified state or auto-open login OTP panel when backend sent a code.
    if (verifiedEmail && verifiedEmail === (emailInput.value || '').trim().toLowerCase() && isRoleOtpRequired()) {
      applyVerifiedUI(verifiedEmail);
    } else if (form.getAttribute('data-otp-auto-open') === 'true' && isRoleOtpRequired()) {
      panel.hidden = false;
      if (subText && emailInput.value) {
        subText.textContent = `Enter the 6-digit code sent to ${emailInput.value.trim().toLowerCase()}.`;
      }
      startResendCooldown(30);
      setTimeout(() => digits[0].focus(), 60);
    }
  });
});
