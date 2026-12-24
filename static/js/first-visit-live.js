(function () {
  'use strict';
  const key = 'abhihub_live_guide_v1';
  const id = 'abhihubLiveGuide';
  let state = null, timer = null, banner = null, highlighted = null, running = 0;
  const read = () => { try { return JSON.parse(sessionStorage.getItem(key) || 'null'); } catch (_) { return null; } };
  const store = () => { try { sessionStorage.setItem(key, JSON.stringify(state)); return true; } catch (_) { return false; } };
  const clear = () => { try { sessionStorage.removeItem(key); } catch (_) {} };
  const pathOf = url => new URL(url, location.origin).pathname.replace(/\/$/, '');
  function stopTimers() { running++; clearTimeout(timer); }
  function cleanHighlight() {
    highlighted?.classList.remove('abhihub-guide-highlight');
    highlighted = null;
  }
  function highlight(selector) {
    cleanHighlight();
    const node = selector && document.querySelector(selector);
    if (!node || !node.getClientRects().length) return;
    highlighted = node;
    node.classList.add('abhihub-guide-highlight');
    node.scrollIntoView?.({ block: 'nearest', behavior: window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' });
  }
  function element(tag, cls, text) {
    const node = document.createElement(tag);
    node.className = cls;
    if (text) node.textContent = text;
    return node;
  }
  function panel(title, message, step, actionLabel, action, inSearch = false) {
    try { window.AbhiHubAnalytics?.track('step_viewed', { step, path: state.path }); } catch (_) {}
    banner?.remove();
    banner = element('section', 'abhihub-live-guide' + (inSearch ? ' in-search' : ''));
    banner.id = id;
    banner.setAttribute('aria-label', 'Live walkthrough');
    const copy = element('div', 'abhihub-live-copy');
    copy.append(element('span', 'abhihub-live-step', 'Live walkthrough · ' + step + ' of 4'),
      element('strong', '', title), element('p', '', message));
    const controls = element('div', 'abhihub-live-controls');
    const stop = element('button', 'abhihub-live-stop', 'End tour');
    stop.type = 'button';
    stop.onclick = () => finish('skipped');
    controls.appendChild(stop);
    if (actionLabel) {
      const next = element('button', 'abhihub-live-next', actionLabel);
      next.type = 'button';
      next.onclick = action;
      controls.appendChild(next);
    }
    banner.append(copy, controls);
    const drawer = inSearch && document.getElementById('abhiSearchDrawer');
    if (drawer) drawer.prepend(banner);
    else document.body.appendChild(banner);
  }
  async function finish(status) {
    stopTimers();
    const buttons = banner?.querySelectorAll('button') || [];
    buttons.forEach(b => { b.disabled = true; });
    try {
      const token = document.querySelector('meta[name="csrf-token"]')?.content || '';
      const response = await fetch(state.endpoint, {
        method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'XMLHttpRequest', 'X-CSRFToken': token },
        body: JSON.stringify({ status, path: state.path })
      });
      if (!response.ok || !(await response.json()).success) throw new Error('save');
      try { window.AbhiHubAnalytics?.track(status === 'completed' ? 'guide_completed' : 'guide_skipped', { path: state.path }); } catch (_) {}
      const wasSearch = state.phase === 'search' || state.phase === 'opening';
      state = null;
      clear();
      banner?.remove();
      cleanHighlight();
      window.OverlayManager?.release('first-visit-live');
      if (wasSearch) window.closeSearchDrawer?.();
      window.dispatchEvent(new Event('abhihub:live-guide-ended'));
    } catch (_) {
      panel('Couldn’t save the tour', 'Check your connection and try again.', 4, 'Retry', () => finish(status), ['search', 'opening'].includes(state.phase));
    }
  }
  function search(subjects) {
    const api = window.AbhiHubGuideSearch;
    if (!api) {
      panel('Search is unavailable', 'End the tour and try again later.', 2);
      return;
    }
    state.phase = 'search';
    store();
    window.OverlayManager?.acquire('first-visit-live');
    api.open();
    const list = [...new Set([...subjects, 'Data Structures', 'Database', 'Mathematics'])].slice(0, 4);
    const run = ++running;
    let index = 0;
    function trySubject() {
      if (run !== running) return;
      if (index >= list.length) {
        panel('Choose a paper', 'No free match was found. Try another search, then continue.', 2, 'Continue', () => {
          const query = document.getElementById('sdQuery')?.value.trim();
          if (query) waitForPaper(query, 0);
        }, true);
        return;
      }
      const subject = list[index++];
      panel('Searching for a subject', 'Watch the search field fill in automatically.', 2, null, null, true);
      let count = 0;
      function type() {
        if (run !== running) return;
        count = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? subject.length : Math.min(subject.length, count + 2);
        api.type(subject.slice(0, count));
        if (count < subject.length) timer = setTimeout(type, 45);
        else timer = setTimeout(() => waitForPaper(subject, 0), 350);
      }
      type();
    }
    function waitForPaper(subject, tries) {
      if (run !== running) return;
      const item = api.candidate(subject);
      if (item) {
        api.preview?.(subject);
        panel('Opening a paper', item.title + ' is available in your results.', 3, null, null, true);
        const target = pathOf(item.url);
        state.phase = 'opening';
        timer = setTimeout(() => {
          if (run !== running) return;
          state.phase = 'reader'; state.target = target; store();
          if (!api.openCandidate(subject)) { state.phase = 'search'; store(); trySubject(); }
        }, 1200);
      } else if (tries < 24) timer = setTimeout(() => waitForPaper(subject, tries + 1), 350);
      else trySubject();
    }
    const input = document.getElementById('sdQuery');
    if (input) input.oninput = function onUserInput(event) {
      if (!event.isTrusted || !['search', 'opening'].includes(state?.phase)) return;
      stopTimers();
      state.phase = 'search'; store();
      panel('Search paused', 'Enter a subject, then continue to open a free result.', 2, 'Continue', () => {
        const query = document.getElementById('sdQuery')?.value.trim();
        if (query) {
          const candidate = api.candidate(query);
          if (candidate) {
            state.phase = 'reader'; state.target = pathOf(candidate.url); store();
            api.openCandidate(query);
          } else panel('No free match yet', 'Try another subject or choose a result yourself.', 2, 'Continue', () => {
            const q = document.getElementById('sdQuery')?.value.trim();
            if (q) { stopTimers(); search([q]); }
          }, true);
        }
      }, true);
    };
    trySubject();
  }
  const pages = {
    exam: [
      ['Study Kit', 'Your subject materials are collected here.', '#skitKitTitleDisplay'],
      ['Tonight’s plan', 'Use the plan to track revision tasks.', '#skitPlanCount'],
      ['Focus session', 'Start the timer when you are ready.', '#skitTimerDisplay']
    ],
    share: [
      ['Sample file selected', 'A sample file is selected. Continue to review its details.', '#chooseBtn'],
      ['Review details', 'The sample title and subject are filled in for review.', '#titleInput'],
      ['Publish when ready', 'Review your file and submit it yourself.', '#submitBtn']
    ],
    teach: [
      ['Channel details', 'Enter a Channel name and handle in the form.', '#title'],
      ['Your public link', 'Your Channel handle forms the link for your class.', '#live-slug-preview'],
      ['Save your Channel', 'Save when your details are ready.', '#save-btn']
    ]
  };
  function showPageStep() {
    if (state.path === 'find') {
      const reader = document.getElementById('resViewer');
      const readButton = document.getElementById('resReadBtn');
      if (reader && readButton && !document.getElementById('paidPdfPreviewStatus')) {
        if (readButton) readButton.click();
        panel('Paper opened', 'The real reader is ready. Finish the walkthrough when you like.', 4, 'Finish tour', () => finish('completed'));
      } else {
        panel('Paper page opened', 'Access may be limited for this paper. Use the options on the page.', 4, 'Finish tour', () => finish('completed'));
      }
      return;
    }
    if (state.path === 'exam' && document.querySelector('.skl-wrap')) {
      panel('Study Kit access', 'This page shows the available ways to unlock Study Kit.', 2, 'Finish tour', () => finish('completed'));
      return;
    }
    if (state.path === 'share' && !state.sampleReady) {
      const sample = document.getElementById('smp');
      if (sample) {
        sample.click();
        state.sampleReady = true;
        store();
      }
    }
    const stages = pages[state.path];
    if (!stages) return;
    const index = Math.min(2, Math.max(0, state.index || 0));
    const [title, message, selector] = stages[index];
    panel(title, message, index + 2, index === 2 ? 'Finish tour' : 'Next', () => {
      if (index === 2) return finish('completed');
      if (state.path === 'share' && index === 0 && state.sampleReady) {
        document.getElementById('goStep2Btn')?.click();
      }
      state.index = index + 1; store(); showPageStep();
    });
    // File inputs can be hidden behind a visible picker button.
    const target = selector === '#chooseBtn' && state.sampleReady ? document.getElementById('fileCard') : null;
    if (target) {
      cleanHighlight(); highlighted = target; target.classList.add('abhihub-guide-highlight');
    } else highlight(state.path === 'share' && index === 1 ? '#titlePreview' : selector);
  }
  function start(path, subjects, endpoint, destinations) {
    if (!['find', 'exam', 'share', 'teach'].includes(path)) return false;
    if (path === 'find' && !window.AbhiHubGuideSearch) return false;
    state = { path, endpoint, phase: path === 'find' ? 'search' : 'page', index: 0, started: Date.now() };
    if (!store()) return false;
    window.AbhiHubAnalytics?.track('main_action_clicked', { path });
    if (path === 'find') search(subjects.filter(s => typeof s === 'string' && s.trim()).map(s => s.trim()));
    else {
      state.target = pathOf(destinations[path]);
      store();
      location.assign(destinations[path]);
    }
    return true;
  }
  window.AbhiHubLiveGuide = { start };
  window.addEventListener('abhihub:document-opening', event => {
    if (!state || !['search', 'opening'].includes(state.phase)) return;
    stopTimers();
    state.phase = 'reader'; state.target = pathOf(event.detail.url); store();
    if (location.pathname === '/app-shell') {
      banner?.remove();
      window.OverlayManager?.release('first-visit-live');
      state = null;
    }
  });
  window.addEventListener('abhihub:search-closed', () => {
    if (state && ['search', 'opening'].includes(state.phase)) finish('skipped');
  });
  function resume() {
    state = read();
    if (!state || Date.now() - state.started > 15 * 60 * 1000) { clear(); return; }
    if (state.target && pathOf(location.href) === state.target && ['reader', 'page'].includes(state.phase)) {
      window.OverlayManager?.acquire('first-visit-live');
      showPageStep();
    } else if (location.pathname !== '/home') clear();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', resume, { once: true });
  else resume();
})();
