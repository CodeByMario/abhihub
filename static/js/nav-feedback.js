/**
 * AbhiHub — Apple HIG Action & Form Feedback Controller
 * - Prevents duplicate form submits while preserving clicked button name/value
 * - Locks buttons immediately, preserves width, shows spinner after 300ms
 * - Supports <input type="submit"> and forms with fields named "action"/"target"
 * - Provides AbhiHubFeedback API for AJAX actions, progress %, and Retry toasts
 */

(function () {
  'use strict';

  const SPINNER_DELAY_MS = 300;
  const buttonTimers = new WeakMap();
  const lastClickedSubmitter = new WeakMap();

  function lockButton(btn) {
    if (!btn) return;
    if (!btn.dataset.abhihubOrigMinWidth) {
      btn.dataset.abhihubOrigMinWidth = btn.style.minWidth || '';
    }
    const rect = btn.getBoundingClientRect();
    if (rect.width > 0) {
      btn.style.minWidth = Math.ceil(rect.width) + 'px';
    }
    btn.dataset.abhihubLocked = '1';
    btn.classList.add('is-loading');
    btn.setAttribute('aria-busy', 'true');

    const prevTimer = buttonTimers.get(btn);
    if (prevTimer) clearTimeout(prevTimer);

    const timer = setTimeout(() => {
      if (btn.dataset.abhihubLocked === '1') {
        btn.classList.add('is-spinner-visible');
      }
    }, SPINNER_DELAY_MS);
    buttonTimers.set(btn, timer);
  }

  function unlockButton(btn) {
    if (!btn) return;
    const timer = buttonTimers.get(btn);
    if (timer) {
      clearTimeout(timer);
      buttonTimers.delete(btn);
    }
    delete btn.dataset.abhihubLocked;
    btn.disabled = false;
    btn.classList.remove('is-loading', 'is-spinner-visible');
    btn.removeAttribute('aria-busy');
    if ('abhihubOrigMinWidth' in btn.dataset) {
      btn.style.minWidth = btn.dataset.abhihubOrigMinWidth;
      delete btn.dataset.abhihubOrigMinWidth;
    }
  }

  function resetAllLocked() {
    document.querySelectorAll('form[data-abhihub-submitting]').forEach((form) => {
      delete form.dataset.abhihubSubmitting;
    });
    document.querySelectorAll('[data-abhihub-locked], .is-loading').forEach((btn) => {
      unlockButton(btn);
    });
  }

  // Track last clicked submitter & block rapid repeat clicks during submit
  document.addEventListener('click', function (e) {
    const btn = e.target.closest('button, input[type="submit"], input[type="image"]');
    if (!btn) return;

    const form = btn.form || btn.closest('form');
    if (!form) return;

    const typeAttr = (btn.getAttribute('type') || '').toLowerCase();
    const isSubmitter =
      (btn.tagName === 'INPUT' && (typeAttr === 'submit' || typeAttr === 'image')) ||
      (btn.tagName === 'BUTTON' && (typeAttr === '' || typeAttr === 'submit'));

    if (!isSubmitter) return;

    if (form.dataset.abhihubSubmitting === '1' || btn.dataset.abhihubLocked === '1') {
      e.preventDefault();
      e.stopImmediatePropagation();
      return;
    }

    lastClickedSubmitter.set(form, btn);
  }, true);

  // Bubble-phase submit listener: respects preventDefault() and HTML5 validation
  document.addEventListener('submit', function (e) {
    const form = e.target;
    if (!form || form.tagName !== 'FORM') return;
    if (e.defaultPrevented) return;
    if (typeof form.checkValidity === 'function' && !form.checkValidity()) return;

    if (form.dataset.abhihubSubmitting === '1') {
      e.preventDefault();
      return;
    }

    // Use getAttribute() so <input name="target"> or <input name="action"> never shadows
    const targetAttr = (form.getAttribute('target') || '').trim().toLowerCase();
    if (targetAttr && targetAttr !== '_self') return;

    form.dataset.abhihubSubmitting = '1';

    const submitter =
      e.submitter ||
      lastClickedSubmitter.get(form) ||
      form.querySelector('button[type="submit"], button:not([type]), input[type="submit"]');

    if (submitter) {
      lockButton(submitter);
      // Defer disabled=true until after browser serializes submitter name & value
      setTimeout(() => {
        if (form.dataset.abhihubSubmitting === '1') {
          submitter.disabled = true;
        }
      }, 0);
    }

    if (window.AbhiHubTransition) {
      window.AbhiHubTransition.start(null, form.getAttribute('action') || '');
    }
  }, false);

  window.addEventListener('pageshow', resetAllLocked);

  // ── Public Feedback API (Toasts with Retry, Button Locking, Progress %) ──
  function showFeedbackToast(message, type, opts) {
    const stack = document.getElementById('abhiToastStack');
    if (stack && opts && typeof opts.retry === 'function') {
      const el = document.createElement('div');
      el.className = 'abhi-toast ' + (type || 'error');
      el.setAttribute('role', 'alert');
      el.innerHTML =
        '<span class="abhi-toast-dot"></span>' +
        '<span style="flex:1;min-width:0;word-break:break-word;"></span>' +
        '<button type="button" class="abhi-toast-retry">Retry</button>' +
        '<button type="button" class="abhi-toast-close" aria-label="Dismiss">&times;</button>';
      el.querySelectorAll('span')[1].textContent = String(message);
      function dismiss() {
        el.classList.add('out');
        setTimeout(() => { if (el.parentNode) el.parentNode.removeChild(el); }, 190);
      }
      el.querySelector('.abhi-toast-retry').addEventListener('click', () => {
        dismiss();
        opts.retry();
      });
      el.querySelector('.abhi-toast-close').addEventListener('click', dismiss);
      stack.appendChild(el);
      setTimeout(dismiss, (opts && opts.duration) || 6000);
      return;
    }
    if (typeof window.showToast === 'function') {
      window.showToast(message, type || 'info', opts && opts.duration);
    }
  }

  window.AbhiHubFeedback = {
    startButton(btn) {
      lockButton(btn);
      if (btn) btn.disabled = true;
      return () => unlockButton(btn);
    },
    stopButton(btn) {
      unlockButton(btn);
    },
    progress(percent) {
      if (window.AbhiHubTransition && typeof window.AbhiHubTransition.setProgress === 'function') {
        window.AbhiHubTransition.setProgress(percent);
      }
    },
    success(msg, opts) {
      showFeedbackToast(msg, 'success', opts);
    },
    info(msg, opts) {
      showFeedbackToast(msg, 'info', opts);
    },
    error(msg, opts) {
      showFeedbackToast(msg, 'error', opts);
    },
    resetAll: resetAllLocked
  };
})();
