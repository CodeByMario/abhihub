/* AbhiHub product tour: the engine. Needs driver.js and steps.js.
 *
 * Policy: auto-offered to new signups only (/home?welcome=1, via the welcome
 * sheet). Anyone can replay it (/home?tour=1). Skipping counts as done.
 *
 * Pages are server rendered, so progress lives in sessionStorage and each page
 * picks it up on load. The tour never drags someone back: if they wander off,
 * it offers "Resume" instead.
 */
(function () {
  'use strict';
  const script = document.currentScript;
  const USER = script?.dataset.user || '';
  const KEY = 'abhihub_tour_v2';
  const TTL = 30 * 60 * 1000;
  const reduced = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const norm = p => new URL(p, location.origin).pathname.replace(/\/+$/, '') || '/';

  let drv = null, pill = null, run = 0, detach = () => {};
  const curtain = window.AbhiTourCurtain;
  const DEPART_MS = 1100;

  function read() {
    try {
      const s = JSON.parse(sessionStorage.getItem(KEY) || 'null');
      return s && s.user === USER && Date.now() - s.at < TTL ? s : null;
    } catch (_) { return null; }
  }
  function write(s) {
    try { s.at = Date.now(); sessionStorage.setItem(KEY, JSON.stringify(s)); return true; }
    catch (_) { return false; }
  }
  function forget() { try { sessionStorage.removeItem(KEY); } catch (_) {} }
  const track = (name, props) => { try { window.AbhiHubAnalytics?.track(name, props); } catch (_) {} };

  function visible(node) {
    if (!node || !node.getClientRects().length) return false;
    const r = node.getBoundingClientRect(), cs = getComputedStyle(node);
    return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.opacity !== '0';
  }
  const find = sel => [...document.querySelectorAll(sel)].find(visible) || null;

  function waitFor(sel, ms, ticket) {
    return new Promise(resolve => {
      const end = Date.now() + ms;
      (function poll() {
        if (ticket !== run) return resolve(null);
        const node = find(sel);
        if (node || Date.now() > end) return resolve(node);
        setTimeout(poll, 100);
      })();
    });
  }

  /* Remove everything on screen. Never records anything. */
  function clear() {
    run++;
    detach(); detach = () => {};
    pill?.remove(); pill = null;
    const d = drv; drv = null;
    d?.destroy();
  }

  function end(status) {
    const s = read();
    clear();
    curtain?.hide();
    forget();
    window.OverlayManager?.release('abhi-tour');
    window.dispatchEvent(new Event('abhihub:tour-ended'));
    if (!s) return;
    track(status === 'completed' ? 'guide_completed' : 'guide_skipped', { path: s.goal });
    // keepalive lets the save finish even if the page changes. A failed save
    // must not trap anyone in the tour, so it fails quietly.
    fetch(s.endpoint, {
      method: 'POST', credentials: 'same-origin', keepalive: true,
      headers: {
        'Content-Type': 'application/json', 'X-Requested-With': 'XMLHttpRequest',
        'X-CSRFToken': document.querySelector('meta[name="csrf-token"]')?.content || ''
      },
      body: JSON.stringify({ status, path: s.goal })
    }).catch(() => {});
  }

  function move(dir) {
    const s = read();
    if (!s) return clear();
    const steps = window.AbhiTourSteps(s.goal);
    const i = s.i + dir;
    if (i >= steps.length) return end('completed');
    if (i < 0) return;
    s.i = i; s.dir = dir; s.tried = null; s.navFrom = null;
    write(s);
    show(true);
  }

  function offerResume() {
    clear();
    curtain?.hide();
    pill = document.createElement('div');
    pill.className = 'abhi-tour-pill';
    pill.setAttribute('role', 'region');
    pill.setAttribute('aria-label', 'Tour paused');
    pill.innerHTML = '<button type="button" class="abhi-tour-resume">Resume tour</button>' +
      '<button type="button" class="abhi-tour-end" aria-label="End tour">\u00d7</button>';
    pill.querySelector('.abhi-tour-resume').onclick = () => show(true);
    pill.querySelector('.abhi-tour-end').onclick = () => end('skipped');
    document.body.appendChild(pill);
    window.OverlayManager?.release('abhi-tour');
  }

  /* travel: true when the person asked to move, so changing page is expected. */
  async function show(travel) {
    clear();
    const ticket = run;
    const s = read();
    if (!s) return;
    const steps = window.AbhiTourSteps(s.goal);
    const step = steps[s.i];
    if (!step) return end('completed');

    if (norm(location.href) !== norm(step.path)) {
      if (travel) {
        const chapters = [...new Set(steps.map(x => x.chapter))];
        const here = steps.find(x => norm(x.path) === norm(location.href));
        s.going = s.i;
        s.trip = {
          from: here ? here.chapter : 'This page', to: step.chapter, path: step.path, why: step.why,
          back: s.dir < 0, stop: chapters.indexOf(step.chapter) + 1, stops: chapters.length
        };
        write(s);
        window.OverlayManager?.acquire('abhi-tour');
        curtain?.show(s.trip);
        // Long enough to read where we are headed, then go.
        setTimeout(() => { if (ticket === run) location.assign(step.path); }, curtain ? DEPART_MS : 0);
        return;
      }
      if (/^\/(login|signup)/.test(location.pathname)) { curtain?.hide(); return forget(); }
      if (s.navFrom != null) {
        const destIdx = steps.findIndex(x => norm(x.path) === norm(location.href));
        s.navFrom = null;
        if (destIdx !== -1) { s.i = destIdx; s.tried = null; write(s); return show(false); }
        write(s);
      }
      // We sent them there and the server redirected: skip that step.
      if (s.going === s.i) { s.going = null; write(s); return move(s.dir || 1); }
      return offerResume();
    }

    window.OverlayManager?.acquire('abhi-tour');
    const node = await waitFor(step.target, 4000, ticket);
    if (ticket !== run) return;
    s.going = null;
    write(s);
    if (!node) {
      if (s.i === 0 && (s.dir || 1) < 0) s.dir = 1;
      return move(s.dir || 1);
    }
    await curtain?.lift();
    if (ticket !== run) return;
    if (s.tried === s.i && s.i < steps.length - 1) {
      setTimeout(() => { if (ticket === run) move(1); }, 650);
      return;
    }
    if (node.isConnected) render(node, step, s, steps);
    else show(false);
  }

  function render(node, step, s, steps) {
    const last = s.i === steps.length - 1;
    const typing = () => /^(input|textarea|select)$/i.test(document.activeElement?.tagName || '');
    const rect = node.getBoundingClientRect();
    node.scrollIntoView({ block: rect.height > innerHeight * 0.6 ? 'start' : 'center', behavior: 'instant' });
    // Phones get a sheet, docked on whichever half the target is not using.
    const r = node.getBoundingClientRect();
    const dockTop = r.top + r.height / 2 > innerHeight / 2;

    drv = window.driver.js.driver({
      animate: !reduced(),
      overlayColor: '#0b1220', overlayOpacity: 0.55,
      stagePadding: 6, stageRadius: 14, popoverOffset: 12,
      allowClose: true, overlayClickBehavior: () => {},
      popoverClass: 'abhi-tour' + (dockTop ? ' abhi-tour-top' : ''),
      onNextClick: () => { if (!typing()) move(1); },
      onPrevClick: () => { if (!typing()) move(-1); },
      onCloseClick: () => end('skipped'),
      onDestroyStarted: () => end('skipped'),
      onPopoverRender: popover => {
        const head = document.createElement('div');
        head.className = 'abhi-tour-kicker';
        head.textContent = step.chapter;
        const bar = document.createElement('div');
        bar.className = 'abhi-tour-bar';
        bar.setAttribute('role', 'progressbar');
        bar.setAttribute('aria-label', 'Tour progress');
        bar.setAttribute('aria-valuemin', '1');
        bar.setAttribute('aria-valuemax', String(steps.length));
        bar.setAttribute('aria-valuenow', String(s.i + 1));
        bar.innerHTML = '<i></i>';
        bar.firstChild.style.width = ((s.i + 1) / steps.length * 100) + '%';
        popover.wrapper.prepend(bar, head);
        if (step.tryIt) {
          const hint = document.createElement('p');
          const done = s.tried === s.i;
          hint.className = 'abhi-tour-try' + (done ? ' done' : '');
          hint.setAttribute('aria-live', 'polite');
          hint.textContent = done ? '\u2713 Nice, that is all there is to it' : (step.tryIt + ' to try it');
          popover.description.after(hint);
        }
      }
    });
    drv.highlight({
      element: node,
      popover: {
        title: step.title,
        description: step.body,
        showButtons: last ? ['previous', 'next', 'close'] : (s.i ? ['previous', 'close'] : ['close']),
        nextBtnText: 'Done',
        prevBtnText: 'Back',
        side: 'bottom', align: 'center'
      }
    });

    let advancing = false;
    const advanceNext = (delay) => {
      if (advancing || last) return;
      advancing = true;
      setTimeout(() => {
        if (!read()) return;
        const openDlg = document.querySelector('dialog[open]:not(#firstVisitGuide)');
        if (openDlg) {
          openDlg.addEventListener('close', () => { if (read()) move(1); }, { once: true });
          return;
        }
        move(1);
      }, delay);
    };

    const markTried = (delay) => {
      if (!step.tryIt) return;
      const cur = read();
      if (cur && cur.i === s.i) { cur.tried = s.i; write(cur); }
      const hint = document.querySelector('.abhi-tour-try');
      if (hint) { hint.textContent = '\u2713 Nice, moving on\u2026'; hint.classList.add('done'); }
      setTimeout(() => {
        if (!drv) return;
        if (visible(node)) drv.refresh();
      }, 220);
      advanceNext(delay || 650);
    };
    const onClick = e => {
      if (!e.isTrusted) return;
      const link = e.target.closest('a[href]');
      if (link) {
        const cur = read();
        if (cur && cur.i === s.i) { cur.navFrom = s.i; cur.tried = s.i; write(cur); }
      }
      if (!e.target.closest('button, a, [role="tab"], input, select, label')) return;
      markTried(link ? 650 : 750);
    };
    const onInteract = e => { if (e.isTrusted) markTried(750); };
    node.addEventListener('click', onClick);
    node.addEventListener('change', onInteract);
    node.addEventListener('submit', onInteract);

    // driver.js ignores arrow keys for single highlights, so handle them here.
    const onKey = e => {
      if (typing() || e.altKey || e.ctrlKey || e.metaKey) return;
      if (e.key === 'ArrowLeft') move(-1);
    };
    document.addEventListener('keyup', onKey);

    // Real search opens above the tour: step aside, come back when it closes.
    const drawer = document.getElementById('abhiSearchDrawer');
    let searching = false;
    const watch = drawer && new MutationObserver(() => {
      if (searching || !drawer.classList.contains('open')) return;
      searching = true;
      watch.disconnect();
      clear();
      window.addEventListener('abhihub:search-closed', () => {
        const cur = read();
        if (!cur) return;
        if (cur.i === s.i) { cur.tried = s.i; write(cur); }
        show(false);
      }, { once: true });
    });
    watch?.observe(drawer, { attributes: true, attributeFilter: ['class'] });
    detach = () => {
      node.removeEventListener('click', onClick);
      node.removeEventListener('change', onInteract);
      node.removeEventListener('submit', onInteract);
      document.removeEventListener('keyup', onKey);
      watch?.disconnect();
    };
    track('step_viewed', { step: s.i + 1, path: s.goal });
  }

  window.AbhiTour = {
    start(goal, endpoint) {
      if (!write({ user: USER, goal, endpoint, i: 0, dir: 1 })) return false;
      track('main_action_clicked', { path: goal });
      show(true);
      return true;
    },
    active: () => !!read(),
    end: () => end('skipped')
  };

  const boot = () => {
    if (new URLSearchParams(location.search).get('tour') === '1' && document.getElementById('firstVisitGuide')) return;
    if (window.driver?.js && read()) show(false);
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot, { once: true });
  else boot();
  // Restored from the back/forward cache: redraw for the step we are on now.
  window.addEventListener('pageshow', e => { if (e.persisted) { clear(); boot(); } });
})();
