/**
 * AbhiHub — net-resilience.js
 * Safe reads: one request for duplicate calls, retry with backoff.
 * Forms: block double submit. Plus back-navigation scroll restore and keyboard access.
 */
(function () {
  'use strict';

  // Only read-only endpoints. Never add one that counts a view or spends a credit.
  var SAFE_GET = /^\/api\/(dashboard\/summary|colleges|branches|departments|subjects|catalog|v2\/suggest)$/;
  var RETRY_STATUS = [502, 503, 504];
  var inFlight = new Map();
  var nativeFetch = window.fetch.bind(window);

  function sleep(ms) { return new Promise(function (done) { setTimeout(done, ms); }); }

  function backoff(attempt, response) {
    var asked = response && Number(response.headers.get('Retry-After'));
    var base = asked ? asked * 1000 : 500 * Math.pow(2, attempt);
    return Math.min(base, 8000) + Math.random() * 400; // jitter: phones must not retry together
  }

  function showRetry() {
    if (document.getElementById('net-retry') || !document.body) return;
    var bar = document.createElement('div');
    bar.id = 'net-retry';
    bar.setAttribute('role', 'alert');
    bar.style.cssText = 'position:fixed;left:16px;right:16px;bottom:88px;z-index:1060;max-width:420px;margin:auto;' +
      'display:flex;gap:12px;align-items:center;justify-content:space-between;padding:12px 16px;' +
      'border-radius:12px;background:#0f172a;color:#fff;font-size:14px';
    var text = document.createElement('span');
    text.textContent = 'Could not load. Check your connection.';
    var button = document.createElement('button');
    button.type = 'button';
    button.textContent = 'Retry';
    button.style.cssText = 'min-height:44px;padding:0 16px;border:0;border-radius:8px;background:#fff;color:#0f172a;font-weight:600';
    button.addEventListener('click', function () { window.location.reload(); });
    bar.append(text, button);
    document.body.appendChild(bar);
  }

  async function getWithRetry(input, init) {
    for (var attempt = 0; ; attempt++) {
      var response = null;
      try {
        response = await nativeFetch(input, init);
        if (RETRY_STATUS.indexOf(response.status) === -1) return response;
      } catch (error) {
        if (error.name === 'AbortError' || attempt >= 2) {
          if (error.name !== 'AbortError') showRetry();
          throw error;
        }
      }
      if (attempt >= 2) { showRetry(); return response; }
      await sleep(backoff(attempt, response));
    }
  }

  window.fetch = function (input, init) {
    var url;
    try { url = new URL(typeof input === 'string' ? input : input.url || input, window.location.origin); }
    catch (e) { return nativeFetch(input, init); }
    var method = String((init && init.method) || (input && input.method) || 'GET').toUpperCase();
    // Calls with their own options (headers, signal) are left untouched by dedupe.
    var plain = typeof input === 'string' && !(init && (init.signal || init.headers));
    if (method !== 'GET' || url.origin !== window.location.origin || !SAFE_GET.test(url.pathname)) {
      return nativeFetch(input, init);
    }
    if (!plain) return getWithRetry(input, init);
    var pending = inFlight.get(url.href);
    if (!pending) {
      pending = getWithRetry(input, init).finally(function () { inFlight.delete(url.href); });
      inFlight.set(url.href, pending);
    }
    return pending.then(function (r) { return r.clone(); });
  };

  // Native form posts only. Forms handled by page JavaScript call preventDefault first.
  window.addEventListener('submit', function (event) {
    var form = event.target;
    if (event.defaultPrevented || String(form.method).toLowerCase() !== 'post' || form.target === '_blank') return;
    if (form.dataset.submitting) { event.preventDefault(); return; }
    form.dataset.submitting = '1';
    var button = event.submitter;
    if (button) button.setAttribute('aria-busy', 'true');
    setTimeout(function () {
      delete form.dataset.submitting;
      if (button) button.removeAttribute('aria-busy');
    }, 8000);
  });

  var scrollKey = 'scroll:' + window.location.pathname + window.location.search;
  window.addEventListener('pagehide', function () {
    try { sessionStorage.setItem(scrollKey, String(window.scrollY)); } catch (e) {}
  });
  window.addEventListener('pageshow', function (event) {
    document.querySelectorAll('form[data-submitting]').forEach(function (f) { delete f.dataset.submitting; });
    document.querySelectorAll('[aria-busy="true"]').forEach(function (b) { b.removeAttribute('aria-busy'); });
    var nav = performance.getEntriesByType('navigation')[0];
    if (event.persisted || !nav || nav.type !== 'back_forward') return;
    try {
      var y = Number(sessionStorage.getItem(scrollKey));
      if (y && window.scrollY === 0) window.scrollTo(0, y);
    } catch (e) {}
  });

  // Make clickable div/span elements reachable and usable from a keyboard.
  function enableKeyboard() {
    document.querySelectorAll('div[onclick], span[onclick], li[onclick]').forEach(function (el) {
      var name = String(el.className) + ' ' + el.id;
      if (/overlay|backdrop|modal/i.test(name) || el.querySelector('a, button, input, select, textarea')) return;
      if (!el.hasAttribute('tabindex')) el.setAttribute('tabindex', '0');
      if (!el.hasAttribute('role')) el.setAttribute('role', 'button');
      el.dataset.keyboardClick = '1';
    });
  }
  document.addEventListener('keydown', function (event) {
    var el = event.target;
    if ((event.key === 'Enter' || event.key === ' ') && el.dataset && el.dataset.keyboardClick) {
      event.preventDefault();
      el.click();
    }
  });
  // Icon-only buttons already carry an aria-label: show it as a tooltip too.
  function addTooltips() {
    document.querySelectorAll('button[aria-label]:not([title]), a[aria-label]:not([title])').forEach(function (el) {
      if (!el.textContent.trim()) el.title = el.getAttribute('aria-label');
    });
  }

  // Fields marked data-autosave keep their text for this tab until the form is sent.
  function draftKey(el) { return 'draft:' + window.location.pathname + ':' + el.id; }
  function restoreDrafts() {
    document.querySelectorAll('[data-autosave][id]').forEach(function (el) {
      try { if (!el.value) el.value = sessionStorage.getItem(draftKey(el)) || ''; } catch (e) {}
    });
  }
  document.addEventListener('input', function (event) {
    var el = event.target;
    if (!el.matches || !el.matches('[data-autosave][id]')) return;
    try { sessionStorage.setItem(draftKey(el), el.value); } catch (e) {}
  });
  function clearDrafts(event) {
    event.target.querySelectorAll('[data-autosave][id]').forEach(function (el) {
      try { sessionStorage.removeItem(draftKey(el)); } catch (e) {}
    });
  }
  document.addEventListener('submit', clearDrafts, true);
  document.addEventListener('reset', clearDrafts, true);

  // Ctrl/Cmd+K. Pages with their own shortcut call preventDefault first and keep it.
  var PAGES = [['Home', '/home'], ['Library', '/library'], ['Upload', '/upload'], ['Leaderboard', '/leaderboard'],
    ['Notifications', '/notifications'], ['Earnings', '/earnings'], ['Settings', '/settings'],
    ['Sign-in devices', '/settings/devices'], ['Help', '/help']];
  var palette;
  function openPalette() {
    if (!palette) {
      palette = document.createElement('dialog');
      palette.setAttribute('aria-label', 'Go to page');
      palette.style.cssText = 'width:min(420px,92vw);padding:12px;border:1px solid #cbd5e1;border-radius:12px';
      var input = document.createElement('input');
      input.placeholder = 'Go to…';
      input.setAttribute('aria-label', 'Search pages');
      input.style.cssText = 'width:100%;box-sizing:border-box;min-height:44px;padding:0 12px';
      var list = document.createElement('div');
      PAGES.forEach(function (page) {
        var link = document.createElement('a');
        link.textContent = page[0];
        link.href = page[1];
        link.style.cssText = 'display:block;padding:10px 12px';
        list.appendChild(link);
      });
      input.addEventListener('input', function () {
        list.querySelectorAll('a').forEach(function (a) {
          a.style.display = a.textContent.toLowerCase().indexOf(input.value.toLowerCase()) > -1 ? 'block' : 'none';
        });
      });
      input.addEventListener('keydown', function (event) {
        if (event.key !== 'Enter') return;
        var first = Array.prototype.find.call(list.children, function (a) { return a.style.display !== 'none'; });
        if (first) first.click();
      });
      palette.append(input, list);
      document.body.appendChild(palette);
    }
    if (!palette.open && palette.showModal) palette.showModal();
  }
  window.addEventListener('keydown', function (event) {
    if (!event.defaultPrevented && (event.ctrlKey || event.metaKey) && String(event.key).toLowerCase() === 'k') {
      event.preventDefault();
      openPalette();
    }
  });

  function enhance() { enableKeyboard(); addTooltips(); restoreDrafts(); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', enhance);
  else enhance();
})();
