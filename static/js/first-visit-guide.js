(function () {
  'use strict';
  const dialog = document.getElementById('firstVisitGuide');
  if (!dialog) return;
  const params = new URLSearchParams(location.search);
  const reopen = params.get('tour') === '1';
  if (!reopen && params.get('welcome') !== '1') return;

  const paths = {
    find: { label: 'Find study material' },
    exam: { label: 'Prepare for an exam' },
    share: { label: 'Share or sell my notes' },
    teach: { label: 'Teach or share with a class' }
  };
  const el = id => document.getElementById('visitGuide' + id);
  const body = el('Body'), next = el('Next'), back = el('Back'), skip = el('Skip');
  const error = el('Error'), later = el('Later');
  const step = 1;
  let path = null, busy = false, previousFocus = null, opened = false;
  const track = (name, props) => {
    try { window.AbhiHubAnalytics?.track(name, props || {}); } catch (_) {}
  };
  function cleanUrl() {
    const url = new URL(location.href);
    if (url.searchParams.get('welcome') === '1') url.searchParams.delete('welcome');
    if (url.searchParams.get('tour') === '1') url.searchParams.delete('tour');
    history.replaceState(history.state, '', url.pathname + url.search + url.hash);
  }
  function render(focusHeading) {
    body.replaceChildren();
    error.hidden = true;
    later.hidden = true;
    el('Progress').textContent = 'Step ' + step + ' of 4';
    el('Bar').value = step;
    back.hidden = true;
    next.textContent = 'Next';
    next.disabled = step === 1 && !path;
    const heading = document.createElement('h2');
    heading.id = 'visitGuideTitle';
    heading.tabIndex = -1;
    heading.textContent = 'Welcome to AbhiHub';
    body.appendChild(heading);
    const p = document.createElement('p');
    p.textContent = 'Find papers, notes and study tools for your course.';
    if (step === 1) {
      body.appendChild(p);
      const question = document.createElement('p');
      question.textContent = 'What do you want to do first?';
      question.style.fontWeight = '700';
      body.appendChild(question);
      const choices = document.createElement('div');
      choices.className = 'visit-guide-choices';
      choices.setAttribute('role', 'group');
      choices.setAttribute('aria-label', 'Choose your first action');
      Object.entries(paths).forEach(([key, item]) => {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'visit-guide-choice';
        button.textContent = item.label;
        button.setAttribute('aria-pressed', String(path === key));
        button.onclick = () => {
          if (path !== key) track('path_chosen', { path: key });
          path = key;
          choices.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b === button)));
          next.disabled = false;
        };
        choices.appendChild(button);
      });
      body.appendChild(choices);
      const hint = document.createElement('p');
      hint.className = 'visit-guide-hint';
      hint.textContent = 'Next opens the real feature. Search may open a free paper and use a document view.';
      body.appendChild(hint);
    }
    track('step_viewed', { step, ...(path ? { path } : {}) });
    if (focusHeading) heading.focus({ preventScroll: true });
  }
  function close() {
    dialog.close();
    window.OverlayManager?.release('first-visit-guide');
    if (previousFocus && previousFocus !== document.body && previousFocus.isConnected) previousFocus.focus();
    else {
      const greeting = document.getElementById('homeGreeting');
      if (greeting) { greeting.tabIndex = -1; greeting.focus({ preventScroll: true }); }
    }
  }
  async function save(status) {
    if (busy) return;
    busy = true;
    next.disabled = back.disabled = skip.disabled = true;
    error.hidden = true;
    try {
      const token = document.querySelector('meta[name="csrf-token"]')?.content ||
        document.querySelector('input[name="csrf_token"]')?.value || '';
      const response = await fetch(dialog.dataset.endpoint, {
        method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'XMLHttpRequest', 'X-CSRFToken': token },
        body: JSON.stringify({ status, path })
      });
      const result = await response.json();
      if (!response.ok || !result.success) throw new Error('Save failed');
      track(status === 'completed' ? 'guide_completed' : 'guide_skipped', path ? { path } : {});
      close();
    } catch (_) {
      error.textContent = 'Couldn’t save your progress. Please try again.';
      error.hidden = false;
      later.hidden = false;
    } finally {
      busy = false;
      next.disabled = step === 1 && !path;
      back.disabled = skip.disabled = false;
    }
  }
  next.onclick = () => {
    if (busy || !path) return;
    let subjects = [];
    try { subjects = JSON.parse(dialog.dataset.subjects || '[]'); } catch (_) {}
    let host = window;
    try {
      if (path === 'find' && window.self !== window.top && window.parent.AbhiHubGuideSearch) host = window.parent;
    } catch (_) {}
    const live = host.AbhiHubLiveGuide;
    if (!live || (path === 'find' && !host.AbhiHubGuideSearch)) {
      showUnavailable();
      return;
    }
    close();
    if (!live.start(path, subjects, dialog.dataset.endpoint, {
      exam: dialog.dataset.study, share: dialog.dataset.upload, teach: dialog.dataset.channel
    })) {
      window.OverlayManager?.acquire('first-visit-guide');
      dialog.showModal();
      showUnavailable();
    }
  };
  function showUnavailable() {
    error.textContent = 'The live walkthrough is unavailable right now. Please try again.';
    error.hidden = false;
  }
  skip.onclick = () => save('skipped');
  later.onclick = () => { if (!busy) close(); };
  dialog.addEventListener('cancel', event => { event.preventDefault(); if (!busy) save('skipped'); });

  function show() {
    if (opened) return;
    const legacy = Array.from(document.querySelectorAll('.popup-overlay, .modal.show, .popup.show'))
      .some(node => node.getClientRects().length && getComputedStyle(node).visibility !== 'hidden' &&
        getComputedStyle(node).display !== 'none' && getComputedStyle(node).opacity !== '0');
    if (legacy || document.querySelector('dialog[open]') || window.OverlayManager?.isBlocking()) {
      setTimeout(queue, 400);
      return;
    }
    opened = true;
    previousFocus = document.activeElement;
    window.OverlayManager?.acquire('first-visit-guide');
    dialog.showModal();
    cleanUrl();
    track('guide_opened');
    render(true);
  }
  function queue() { show(); }
  async function init() {
    if (!reopen) {
      try {
        const response = await fetch(dialog.dataset.endpoint, { credentials: 'same-origin' });
        const data = await response.json();
        if (response.ok && data.success && ['completed', 'skipped'].includes(data.progress?.guide_status)) {
          cleanUrl();
          return;
        }
      } catch (_) {}
    }
    queue();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init, { once: true });
  else init();
})();
