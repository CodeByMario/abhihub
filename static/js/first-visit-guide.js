(function () {
  'use strict';
  const dialog = document.getElementById('firstVisitGuide');
  if (!dialog) return;
  const params = new URLSearchParams(location.search);
  const reopen = params.get('tour') === '1';
  if (!reopen && params.get('welcome') !== '1') return;

  const paths = {
    find: { label: 'Find study material', sub: 'Search PYQs, notes and syllabi', icon: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>' },
    exam: { label: 'Prepare for an exam', sub: 'Open Study Kit and exam dates', icon: '<rect x="3" y="4" width="18" height="17" rx="3"/><path d="M8 2v4M16 2v4M3 10h18"/>' },
    share: { label: 'Share or sell my notes', sub: 'Upload files and earn rewards', icon: '<path d="M12 16V4m-5 5 5-5 5 5"/><path d="M5 20h14"/>' },
    teach: { label: 'Teach or share with a class', sub: 'Track reach and views in Creator Hub', icon: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>' }
  };
  const el = id => document.getElementById('visitGuide' + id);
  const body = el('Body'), next = el('Next'), skip = el('Skip');
  const error = el('Error'), later = el('Later');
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
    next.disabled = !path;
    const heading = document.createElement('h2');
    heading.id = 'visitGuideTitle';
    heading.tabIndex = -1;
    heading.textContent = 'Welcome to AbhiHub';
    body.appendChild(heading);
    const p = document.createElement('p');
    p.textContent = 'What do you want to do first?';
    body.appendChild(p);
    const choices = document.createElement('div');
    choices.className = 'visit-guide-choices';
    choices.setAttribute('role', 'group');
    choices.setAttribute('aria-label', 'Choose your first action');
    Object.entries(paths).forEach(([key, item]) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'visit-guide-choice';
      button.setAttribute('aria-pressed', String(path === key));
      button.innerHTML =
        `<span class="visit-guide-ico" aria-hidden="true"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${item.icon}</svg></span>` +
        `<span class="visit-guide-copy"><b>${item.label}</b><small>${item.sub}</small></span>` +
        `<span class="visit-guide-check" aria-hidden="true"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M5 13l4 4L19 7"/></svg></span>`;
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
    hint.textContent = 'Takes ~2 minutes · Leave anytime';
    body.appendChild(hint);
    track('step_viewed', { step: 0 });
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
    next.disabled = skip.disabled = true;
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
      next.disabled = !path;
      skip.disabled = false;
    }
  }
  next.onclick = () => {
    if (busy || !path) return;
    close();
    if (window.AbhiTour?.start(path, dialog.dataset.endpoint)) return;
    window.OverlayManager?.acquire('first-visit-guide');
    dialog.showModal();
    error.textContent = 'The tour is unavailable right now. Please try again.';
    error.hidden = false;
  };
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
    document.querySelector('.abhi-tour-pill')?.remove();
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
