/* CameraSecure OpenCV Client Controller */
(() => {
  const cfg = window.cameraSecureConfig;
  if (!cfg || !cfg.enabled) return;

  const examForm = document.getElementById('exam-form');
  const gate = document.getElementById('cs-gate');
  const examQuestionsWrap = document.getElementById('cs-exam-content');
  const examWorkspace = document.getElementById('cs-exam-workspace');
  const setupVideo = document.getElementById('cs-setup-video');
  const setupCanvas = document.getElementById('cs-setup-canvas');
  const previewBox = document.getElementById('cs-preview-box');
  const previewTag = document.getElementById('cs-preview-tag-text');
  const startBtn = document.getElementById('cs-begin-btn');
  const retryBtn = document.getElementById('cs-retry-btn');
  const fallbackBtn = document.getElementById('cs-fallback-btn');

  const checkCamera = document.getElementById('cs-check-camera');
  const checkFace = document.getElementById('cs-check-face');
  const checkFocus = document.getElementById('cs-check-focus');

  const hud = document.getElementById('cs-hud');
  const hudVideo = document.getElementById('cs-hud-video');
  const hudCanvas = document.getElementById('cs-hud-canvas');
  const hudVideoWrap = document.getElementById('cs-hud-video-wrap');
  const hudTrustLabel = document.getElementById('cs-hud-trust');
  const hudTrustFill = document.getElementById('cs-hud-trust-fill');
  const hudViolations = document.getElementById('cs-hud-violations');
  const hudStatus = document.getElementById('cs-hud-status');
  const hudPips = document.getElementById('cs-warning-pips');

  const alertBar = document.getElementById('cs-alert-bar');
  const alertTitle = document.getElementById('cs-alert-title');
  const alertSub = document.getElementById('cs-alert-sub');

  const lockOverlay = document.getElementById('cs-lock-overlay');
  const lockTitle = document.getElementById('cs-lock-title');
  const lockMsg = document.getElementById('cs-lock-msg');
  const resumeFsBtn = document.getElementById('cs-resume-fullscreen');

  const autoSubmitOverlay = document.getElementById('cs-autosubmit-overlay');
  const autoSubmitReason = document.getElementById('cs-autosubmit-reason');
  const toastStack = document.getElementById('cs-toast-stack');

  const submitBtn = document.getElementById('cs-submit-trigger');
  const railSubmitBtn = document.getElementById('cs-rail-submit-trigger');
  const submitModal = document.getElementById('cs-submit-modal');
  const modalSummary = document.getElementById('cs-modal-summary');
  const modalCancel = document.getElementById('cs-modal-cancel');
  const modalConfirm = document.getElementById('cs-modal-confirm');

  const captureCanvas = document.createElement('canvas');
  const captureCtx = captureCanvas.getContext('2d');

  let mediaStream = null;
  let cameraActive = false;
  let calibratedOnce = false;
  let examStarted = false;
  let isSubmitting = false;
  let verifyTimer = null;
  let sampleTimer = null;
  let frameInFlight = false;
  let blurTimer = null;
  let lastToastAt = 0;

  function showToast(message, tone = 'info') {
    if (!toastStack || !message) return;
    const now = Date.now();
    if (now - lastToastAt < 2200 && tone !== 'danger') return;
    lastToastAt = now;
    const el = document.createElement('div');
    el.className = `cs-toast ${tone}`;
    el.textContent = message;
    toastStack.appendChild(el);
    setTimeout(() => el.remove(), 4600);
  }

  function setChecklistState(item, state, text) {
    if (!item) return;
    item.classList.remove('is-pass', 'is-warn');
    if (state === 'pass') item.classList.add('is-pass');
    if (state === 'warn') item.classList.add('is-warn');
    const label = item.querySelector('.cs-check-text');
    if (label && text) label.textContent = text;
    const icon = item.querySelector('.cs-check-icon');
    if (icon) icon.textContent = state === 'pass' ? '✓' : state === 'warn' ? '!' : '•';
  }

  function lockExamScreen(title, message) {
    if (!examStarted || isSubmitting) return;
    if (examWorkspace) examWorkspace.classList.add('is-blurred');
    if (lockTitle && title) lockTitle.textContent = title;
    if (lockMsg && message) lockMsg.textContent = message;
    if (lockOverlay) lockOverlay.classList.add('open');
  }

  function unlockExamScreen() {
    if (examWorkspace) examWorkspace.classList.remove('is-blurred');
    if (lockOverlay) lockOverlay.classList.remove('open');
  }

  async function enterFullscreen() {
    const rootEl = document.documentElement;
    if (!document.fullscreenElement && rootEl.requestFullscreen) {
      try {
        await rootEl.requestFullscreen();
      } catch (_) {
        // Browser may restrict fullscreen in automated/headless contexts.
      }
    }
  }

  function drawFacesOverlay(canvas, video, faces, status) {
    if (!canvas || !video || !video.videoWidth) return;
    canvas.width = video.clientWidth || 320;
    canvas.height = video.clientHeight || 240;
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    if (!faces || !faces.length) return;

    const stroke =
      status === 'clear' || status === 'ready'
        ? '#38d399'
        : status === 'rechecking' || status === 'looking_away' || status === 'head_turned'
        ? '#f59e0b'
        : '#ef4444';

    ctx.lineWidth = 2;
    ctx.strokeStyle = stroke;
    faces.forEach((f) => {
      const x = (1 - (f.x + f.w)) * canvas.width;
      const y = f.y * canvas.height;
      const w = f.w * canvas.width;
      const h = f.h * canvas.height;
      const corner = Math.max(10, Math.min(w, h) * 0.22);

      ctx.beginPath();
      ctx.moveTo(x, y + corner);
      ctx.lineTo(x, y);
      ctx.lineTo(x + corner, y);

      ctx.moveTo(x + w - corner, y);
      ctx.lineTo(x + w, y);
      ctx.lineTo(x + w, y + corner);

      ctx.moveTo(x, y + h - corner);
      ctx.lineTo(x, y + h);
      ctx.lineTo(x + corner, y + h);

      ctx.moveTo(x + w - corner, y + h);
      ctx.lineTo(x + w, y + h);
      ctx.lineTo(x + w, y + h - corner);
      ctx.stroke();
    });
  }

  function captureJpeg(video) {
    if (!video || video.readyState < 2 || !video.videoWidth) return null;
    const targetW = 480;
    const targetH = Math.max(240, Math.round((video.videoHeight / video.videoWidth) * targetW));
    captureCanvas.width = targetW;
    captureCanvas.height = targetH;
    captureCtx.drawImage(video, 0, 0, targetW, targetH);
    return captureCanvas.toDataURL('image/jpeg', 0.72);
  }

  async function postJson(url, body, keepalive = false) {
    const res = await fetch(url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': cfg.csrfToken,
      },
      credentials: 'same-origin',
      keepalive,
      body: JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({}));
    return { ok: res.ok, status: res.status, data };
  }

  function renderWarningPips(count, maxVal) {
    if (!hudPips) return;
    const total = Math.max(1, maxVal || cfg.maxViolations || 3);
    hudPips.innerHTML = '';
    for (let i = 1; i <= total; i += 1) {
      const dot = document.createElement('span');
      dot.className = 'cs-pip';
      if (i <= count) {
        dot.classList.add(count >= total ? 'is-critical' : 'is-active');
      }
      hudPips.appendChild(dot);
    }
  }

  function showWarningBanner(warningNum, maxVal, message) {
    if (!alertBar || !alertTitle || !alertSub) return;
    const total = maxVal || cfg.maxViolations || 3;
    const remaining = Math.max(0, total - warningNum);
    alertBar.hidden = false;
    alertBar.classList.toggle('is-critical', warningNum >= total);
    alertTitle.textContent = `CameraSecure Warning ${warningNum} of ${total}: ${message}`;
    alertSub.textContent =
      remaining > 0
        ? `${remaining} warning${remaining === 1 ? '' : 's'} remaining before automatic submission.`
        : 'Warning limit reached — submitting your assessment now.';
  }

  function updateHud(data) {
    if (!data) return;
    const trust = typeof data.trust_score === 'number' ? data.trust_score : 100;
    const maxVal = data.max_violations || cfg.maxViolations || 3;
    if (hudTrustLabel) hudTrustLabel.textContent = `${trust}%`;
    if (hudTrustFill) {
      hudTrustFill.style.width = `${trust}%`;
      hudTrustFill.style.backgroundColor =
        trust >= 85 ? '#2b9a76' : trust >= 65 ? '#d98218' : '#d93f38';
    }
    if (typeof data.total_violations === 'number') {
      if (hudViolations) {
        hudViolations.textContent = cfg.strictMode
          ? `${data.total_violations} / ${maxVal}`
          : `${data.total_violations}`;
      }
      renderWarningPips(data.total_violations, maxVal);
    }
    if (hudStatus && data.message) {
      hudStatus.textContent = data.message;
    }
    if (hudVideoWrap) {
      hudVideoWrap.classList.remove('state-warning', 'state-danger');
      if (data.status === 'rechecking' || data.status === 'looking_away' || data.status === 'head_turned' || data.status === 'low_light') {
        hudVideoWrap.classList.add('state-warning');
      } else if (
        data.severity === 'high' ||
        data.severity === 'critical' ||
        data.status === 'mobile_phone' ||
        data.status === 'no_face' ||
        data.status === 'multiple_faces' ||
        data.status === 'camera_obstructed' ||
        data.status === 'static_frame'
      ) {
        hudVideoWrap.classList.add('state-danger');
      }
    }
    if (data.should_auto_submit && !isSubmitting && examForm) {
      triggerStrictAutoSubmit(data.auto_submit_reason || data.message || 'Maximum CameraSecure warnings reached.');
    }
  }

  function triggerStrictAutoSubmit(reasonMessage) {
    isSubmitting = true;
    unlockExamScreen();
    stopStreams();
    if (document.fullscreenElement && document.exitFullscreen) {
      document.exitFullscreen().catch(() => {});
    }
    if (autoSubmitReason && reasonMessage) {
      autoSubmitReason.textContent =
        `${reasonMessage} Your selected answers are being saved and submitted automatically.`;
    }
    if (autoSubmitOverlay) {
      autoSubmitOverlay.classList.add('open');
    } else {
      showToast('Integrity violation threshold reached. Submitting assessment automatically.', 'danger');
    }
    let hidden = examForm.querySelector('input[name="proctor_auto_submit"]');
    if (!hidden) {
      hidden = document.createElement('input');
      hidden.type = 'hidden';
      hidden.name = 'proctor_auto_submit';
      examForm.appendChild(hidden);
    }
    hidden.value = '1';
    setTimeout(() => examForm.submit(), 1100);
  }

  async function runCalibrationCheck() {
    if (!cameraActive || examStarted) return;
    const frame = captureJpeg(setupVideo);
    if (!frame) {
      verifyTimer = setTimeout(runCalibrationCheck, 500);
      return;
    }
    try {
      const { ok, data } = await postJson(cfg.verifyUrl, { frame });
      if (!ok) {
        verifyTimer = setTimeout(runCalibrationCheck, 1300);
        return;
      }
      drawFacesOverlay(setupCanvas, setupVideo, data.faces || [], data.status);
      if (data.ready) {
        calibratedOnce = true;
        if (previewBox) previewBox.classList.add('is-ready');
        if (previewTag) previewTag.textContent = 'Face calibrated · Ready';
        setChecklistState(checkFace, 'pass', 'Single centered face verified by OpenCV');
        setChecklistState(checkFocus, 'pass', 'Fullscreen & tab-lock security armed');
        if (startBtn) {
          startBtn.disabled = false;
          startBtn.textContent = 'Enter Fullscreen & Start Assessment →';
        }
        verifyTimer = setTimeout(runCalibrationCheck, 2200);
      } else {
        if (previewBox) previewBox.classList.remove('is-ready');
        if (previewTag) previewTag.textContent = data.message || 'Adjust position...';
        if (!calibratedOnce) {
          setChecklistState(checkFace, 'warn', data.message || 'Center your face in the frame');
          if (startBtn) {
            startBtn.disabled = true;
            startBtn.textContent = 'Calibrating camera...';
          }
        }
        verifyTimer = setTimeout(runCalibrationCheck, 1200);
      }
    } catch (_) {
      verifyTimer = setTimeout(runCalibrationCheck, 1500);
    }
  }

  async function initCamera() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      handleCameraFailure('Webcam API is unavailable in this browser.');
      return;
    }
    try {
      mediaStream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: 'user' },
        audio: false,
      });
      cameraActive = true;
      if (setupVideo) setupVideo.srcObject = mediaStream;
      if (hudVideo) hudVideo.srcObject = mediaStream;
      setChecklistState(checkCamera, 'pass', 'Camera connected and streaming');
      if (previewTag) previewTag.textContent = 'Detecting face...';
      if (retryBtn) retryBtn.hidden = true;
      if (fallbackBtn) fallbackBtn.hidden = true;
      runCalibrationCheck();
    } catch (err) {
      handleCameraFailure(err && err.message ? err.message : 'Camera access was denied.');
    }
  }

  function handleCameraFailure(reason) {
    cameraActive = false;
    setChecklistState(checkCamera, 'warn', 'Camera unavailable or permission denied');
    setChecklistState(checkFace, 'warn', 'OpenCV facial check paused until camera is allowed');
    if (previewTag) previewTag.textContent = 'Camera unavailable';
    if (retryBtn) retryBtn.hidden = false;
    if (!cfg.strictMode && fallbackBtn) {
      fallbackBtn.hidden = false;
    }
    postJson(cfg.eventUrl, {
      event_type: 'camera_denied',
      details: `Camera unavailable during setup: ${reason}`,
    }).then(({ data }) => updateHud(data)).catch(() => {});
  }

  async function sampleActiveFrame() {
    if (!examStarted || isSubmitting) return;
    if (!cameraActive || frameInFlight) {
      sampleTimer = setTimeout(sampleActiveFrame, cfg.sampleIntervalMs);
      return;
    }
    const frame = captureJpeg(hudVideo);
    if (!frame) {
      sampleTimer = setTimeout(sampleActiveFrame, 900);
      return;
    }
    frameInFlight = true;
    try {
      const { ok, data } = await postJson(cfg.frameUrl, { frame });
      if (ok && data) {
        drawFacesOverlay(hudCanvas, hudVideo, data.faces || [], data.status);
        updateHud(data);
        if (data.violation_logged && data.message) {
          const wNum = data.warning_number || data.total_violations || 1;
          const wMax = data.max_violations || cfg.maxViolations || 3;
          showWarningBanner(wNum, wMax, data.message);
          showToast(`Warning ${wNum}/${wMax}: ${data.message}`, data.severity === 'high' || data.severity === 'critical' ? 'danger' : 'warning');
        }
      }
    } catch (_) {
      // Retry next cycle.
    } finally {
      frameInFlight = false;
      if (examStarted && !isSubmitting) {
        sampleTimer = setTimeout(sampleActiveFrame, cfg.sampleIntervalMs);
      }
    }
  }

  async function sendBrowserEvent(eventType, details) {
    if (!examStarted || isSubmitting) return;
    try {
      const { ok, data } = await postJson(cfg.eventUrl, { event_type: eventType, details });
      if (ok && data) {
        updateHud(data);
        if (data.logged) {
          const wNum = data.warning_number || data.total_violations || 1;
          const wMax = data.max_violations || cfg.maxViolations || 3;
          showWarningBanner(wNum, wMax, details);
          showToast(`Warning ${wNum}/${wMax}: ${details}`, 'danger');
        }
      }
    } catch (_) {}
  }

  async function beginExam(withCamera) {
    if (examStarted) return;
    await enterFullscreen();
    examStarted = true;
    clearTimeout(verifyTimer);
    if (gate) gate.hidden = true;
    if (examQuestionsWrap) examQuestionsWrap.classList.remove('cs-exam-locked');
    if (hud) {
      hud.hidden = false;
      if (!withCamera && hudStatus) {
        hudStatus.textContent = 'Browser integrity active (Camera unavailable — flagged).';
      }
    }

    // Prevent accidental Back navigation while the exam is running.
    try {
      window.history.pushState(null, '', window.location.href);
    } catch (_) {}

    if (withCamera) {
      sampleTimer = setTimeout(sampleActiveFrame, 1000);
    }
  }

  function stopStreams() {
    clearTimeout(verifyTimer);
    clearTimeout(sampleTimer);
    clearTimeout(blurTimer);
    if (mediaStream) {
      mediaStream.getTracks().forEach((track) => track.stop());
      mediaStream = null;
    }
  }

  function openSubmitConfirmation() {
    if (!submitModal) return;
    if (modalSummary && cfg.totalQuestions) {
      const answered = new Set();
      document.querySelectorAll('[data-q-radio]').forEach((r) => {
        if (r.checked) answered.add(r.getAttribute('data-q-radio'));
      });
      modalSummary.textContent = `You have answered ${answered.size} of ${cfg.totalQuestions} questions. Once submitted, your answers are locked and fullscreen proctoring will end.`;
    }
    submitModal.classList.add('open');
  }

  if (startBtn) startBtn.addEventListener('click', () => beginExam(true));
  if (retryBtn) retryBtn.addEventListener('click', () => initCamera());
  if (fallbackBtn) fallbackBtn.addEventListener('click', () => beginExam(false));

  if (resumeFsBtn) {
    resumeFsBtn.addEventListener('click', async () => {
      await enterFullscreen();
      if (!document.hidden && document.hasFocus()) {
        unlockExamScreen();
      }
    });
  }

  // Browser lock & integrity monitors while exam is active.
  document.addEventListener('visibilitychange', () => {
    if (document.hidden && examStarted && !isSubmitting) {
      const reason = 'Assessment auto-submitted: you switched to another tab.';
      postJson(
        cfg.eventUrl,
        { event_type: 'tab_switch', details: reason },
        true
      ).catch(() => {});
      triggerStrictAutoSubmit(reason);
    }
  });

  window.addEventListener('blur', () => {
    if (!examStarted || isSubmitting) return;
    clearTimeout(blurTimer);
    blurTimer = setTimeout(() => {
      if (!document.hasFocus() && examStarted && !isSubmitting) {
        lockExamScreen(
          'Window Focus Lost',
          'You moved focus outside the exam window. Click below to return to fullscreen and resume.'
        );
        sendBrowserEvent('window_blur', 'Assessment window lost focus.');
      }
    }, 2000);
  });

  window.addEventListener('focus', () => {
    clearTimeout(blurTimer);
    if (examStarted && !isSubmitting && document.fullscreenElement) {
      unlockExamScreen();
    }
  });

  document.addEventListener('fullscreenchange', () => {
    if (!examStarted || isSubmitting) return;
    if (!document.fullscreenElement) {
      const reason = 'Assessment auto-submitted: you exited fullscreen mode.';
      postJson(
        cfg.eventUrl,
        { event_type: 'fullscreen_exit', details: reason },
        true
      ).catch(() => {});
      triggerStrictAutoSubmit(reason);
    } else if (document.hasFocus()) {
      unlockExamScreen();
    }
  });

  window.addEventListener('popstate', () => {
    if (examStarted && !isSubmitting) {
      try {
        window.history.pushState(null, '', window.location.href);
      } catch (_) {}
      showToast('Navigation is disabled until you submit your assessment.', 'warning');
    }
  });

  ['copy', 'cut', 'paste', 'contextmenu', 'selectstart'].forEach((evtName) => {
    document.addEventListener(evtName, (e) => {
      if (!examStarted || isSubmitting) return;
      e.preventDefault();
    });
  });

  document.addEventListener('keydown', (e) => {
    if (!examStarted || isSubmitting) return;
    const key = (e.key || '').toUpperCase();
    const isDevtools =
      key === 'F12' ||
      (e.ctrlKey && e.shiftKey && ['I', 'J', 'C'].includes(key));
    const isSilentBlock =
      key === 'F11' ||
      key === 'PRINTSCREEN' ||
      (e.ctrlKey && ['U', 'C', 'V', 'X', 'P', 'S', 'T', 'W', 'N'].includes(key));
    if (isDevtools) {
      e.preventDefault();
      sendBrowserEvent('copy_paste', 'Developer tools shortcut blocked during assessment.');
    } else if (isSilentBlock) {
      e.preventDefault();
    }
  });

  if (submitBtn) submitBtn.addEventListener('click', (e) => { e.preventDefault(); openSubmitConfirmation(); });
  if (railSubmitBtn) railSubmitBtn.addEventListener('click', (e) => { e.preventDefault(); openSubmitConfirmation(); });

  if (modalCancel && submitModal) {
    modalCancel.addEventListener('click', () => submitModal.classList.remove('open'));
  }
  if (modalConfirm && examForm) {
    modalConfirm.addEventListener('click', () => {
      isSubmitting = true;
      unlockExamScreen();
      stopStreams();
      if (document.fullscreenElement && document.exitFullscreen) {
        document.exitFullscreen().catch(() => {});
      }
      examForm.submit();
    });
  }

  if (examForm) {
    examForm.addEventListener('submit', () => {
      isSubmitting = true;
      stopStreams();
    });
    const nativeSubmit = examForm.submit.bind(examForm);
    examForm.submit = () => {
      isSubmitting = true;
      stopStreams();
      nativeSubmit();
    };
  }

  window.addEventListener('beforeunload', () => {
    isSubmitting = true;
    stopStreams();
  });

  initCamera();
})();
