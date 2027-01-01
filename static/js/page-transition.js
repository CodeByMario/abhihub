/**
 * AbhiHub — Apple HIG Navigation & Perceived Performance Controller
 * Quiet top progress bar, instant tap feedback (<50ms), BFCache/history recovery,
 * real percentage progress support, and double-navigation prevention.
 */

(function () {
  'use strict';

  let progressTimer = null;
  let slowNoticeTimer = null;
  let isNavigating = false;
  let currentTarget = null;
  let manualProgress = false;

  function isEmbeddedInAppShell() {
    return document.documentElement.classList.contains('app-shell-embedded');
  }

  function isModifiedOrSpecialClick(e) {
    return e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0;
  }

  function shouldIgnoreLink(link, e) {
    if (!link) return true;
    if (e && (e.defaultPrevented || isModifiedOrSpecialClick(e))) return true;
    if (link.hasAttribute('download') || link.hasAttribute('data-no-transition')) return true;

    const targetAttr = (link.getAttribute('target') || '').trim().toLowerCase();
    if (targetAttr && targetAttr !== '_self') return true;

    const rawHref = (link.getAttribute('href') || '').trim();
    if (
      !rawHref ||
      rawHref.startsWith('#') ||
      rawHref.startsWith('javascript:') ||
      rawHref.startsWith('mailto:') ||
      rawHref.startsWith('tel:')
    ) {
      return true;
    }

    try {
      const resolved = new URL(rawHref, window.location.href);
      if (resolved.origin !== window.location.origin) return true;
      // Same-page hash navigation
      if (
        resolved.pathname === window.location.pathname &&
        resolved.search === window.location.search &&
        resolved.hash
      ) {
        return true;
      }
    } catch (_) {
      return true;
    }

    return false;
  }

  const AbhiHubTransition = {
    start(el, destinationUrl) {
      if (isNavigating) return false;
      isNavigating = true;
      manualProgress = false;
      currentTarget = el || null;

      if (currentTarget) {
        currentTarget.classList.add('is-navigating');
        currentTarget.setAttribute('aria-busy', 'true');
      }

      const announcer = document.getElementById('abhihub-live-announcer');
      if (announcer) {
        announcer.textContent = 'Loading page…';
      }

      const bar = document.getElementById('abhihub-progress-bar');
      if (bar && !isEmbeddedInAppShell()) {
        bar.classList.remove('is-finishing');
        bar.classList.add('is-active');
        bar.style.transform = 'scaleX(0.18)';

        let currentScale = 0.18;
        clearInterval(progressTimer);
        progressTimer = setInterval(() => {
          if (manualProgress) return;
          if (currentScale < 0.86) {
            currentScale += (0.9 - currentScale) * 0.12;
            bar.style.transform = `scaleX(${Math.min(currentScale, 0.9)})`;
          }
        }, 160);
      }

      clearTimeout(slowNoticeTimer);
      slowNoticeTimer = setTimeout(() => {
        if (!isNavigating) return;
        const notice = document.getElementById('abhihub-nav-notice');
        if (notice) notice.classList.add('is-visible');
      }, 5500);

      return true;
    },

    /**
     * Set real percentage (0..100) for uploads/downloads when known.
     */
    setProgress(percent) {
      const bar = document.getElementById('abhihub-progress-bar');
      if (!bar || isEmbeddedInAppShell()) return;
      const clamped = Math.max(0, Math.min(100, Number(percent) || 0));
      manualProgress = true;
      clearInterval(progressTimer);
      bar.classList.remove('is-finishing');
      bar.classList.add('is-active');
      bar.style.transform = `scaleX(${clamped / 100})`;
      if (clamped >= 100) {
        setTimeout(() => this.finish(), 180);
      }
    },

    finish() {
      clearInterval(progressTimer);
      clearTimeout(slowNoticeTimer);
      manualProgress = false;

      const bar = document.getElementById('abhihub-progress-bar');
      if (bar) {
        if (bar.classList.contains('is-active')) {
          bar.classList.add('is-finishing');
          bar.style.transform = 'scaleX(1)';
          setTimeout(() => {
            bar.classList.remove('is-active', 'is-finishing');
            bar.style.transform = 'scaleX(0)';
          }, 300);
        } else {
          bar.classList.remove('is-active', 'is-finishing');
          bar.style.transform = 'scaleX(0)';
        }
      }

      if (currentTarget) {
        currentTarget.classList.remove('is-navigating');
        currentTarget.removeAttribute('aria-busy');
        currentTarget = null;
      }

      const notice = document.getElementById('abhihub-nav-notice');
      if (notice) notice.classList.remove('is-visible');

      const announcer = document.getElementById('abhihub-live-announcer');
      if (announcer) announcer.textContent = '';

      isNavigating = false;
    },

    reset() {
      this.finish();
      document.querySelectorAll('.is-navigating').forEach((el) => {
        el.classList.remove('is-navigating');
        el.removeAttribute('aria-busy');
      });
    }
  };

  window.AbhiHubTransition = AbhiHubTransition;

  // Bind dismiss button without inline onclick
  document.addEventListener('DOMContentLoaded', function () {
    const dismissBtn = document.querySelector('#abhihub-nav-notice .notice-cancel');
    if (dismissBtn) {
      dismissBtn.addEventListener('click', function () {
        AbhiHubTransition.reset();
      });
    }
  });

  // Global navigation click delegation (bubble phase so preventDefault() is respected)
  document.addEventListener('click', function (e) {
    const card = e.target.closest('.pcard, [data-nav-card], .resource-card');
    const link = e.target.closest('a[href]');
    const navEl = card || link;
    if (!navEl) return;

    // Ignore explicit action/modal buttons inside a card
    const actionBtn = e.target.closest('[data-action], button, .file-info-icon');
    if (actionBtn && actionBtn !== navEl) return;

    if (navEl.hasAttribute('data-action') && !navEl.getAttribute('href')) return;

    if (link && shouldIgnoreLink(link, e)) return;
    if (!link && card) {
      if (e.defaultPrevented || isModifiedOrSpecialClick(e)) return;
      const href = card.getAttribute('href');
      if (!href || href.startsWith('#') || href.startsWith('javascript:')) return;
    }

    if (isNavigating) {
      e.preventDefault();
      e.stopPropagation();
      return;
    }

    const href = (link && link.href) || navEl.getAttribute('href') || '';
    AbhiHubTransition.start(navEl, href);
  }, false);

  window.addEventListener('load', function () {
    AbhiHubTransition.finish();
  });

  // Always reset on pageshow (handles both BFCache and normal Back/Forward)
  window.addEventListener('pageshow', function () {
    AbhiHubTransition.reset();
  });

  window.addEventListener('pagehide', function () {
    clearTimeout(slowNoticeTimer);
    clearInterval(progressTimer);
  });
})();
