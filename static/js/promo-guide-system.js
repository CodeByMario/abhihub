/**
 * AbhiHub Unified Promotion & Progressive Guide System
 * Single source of truth for in-app feature announcement popups and 3-step coach-mark guides.
 */
(function () {
  'use strict';

  const PATH = window.location.pathname;
  const BLOCKED_PREFIXES = [
    '/admin', '/login', '/signup', '/logout', '/auth',
    '/checkout', '/payment', '/upload', '/reader', '/exam', '/promotions'
  ];

  const PREF_ENABLED_KEY = 'abhihub_show_promos';
  const SESSION_SHOWN_KEY = 'abhihub_promo_session_shown';
  const WEEKLY_LOG_KEY = 'abhihub_promo_weekly_ts';
  const NOTIFY_KEY = 'abhihub_promo_notify_v1';
  const FEED_CACHE_KEY = 'abhihub_promo_feed_v1';
  const DAY_MS = 86400000;

  function readJson(storage, key, fallback) {
    try {
      const raw = storage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch (_) {
      return fallback;
    }
  }

  function writeJson(storage, key, val) {
    try { storage.setItem(key, JSON.stringify(val)); } catch (_) {}
  }

  function isFlowBlocked() {
    if (BLOCKED_PREFIXES.some(p => PATH.startsWith(p))) return true;
    if (window.OverlayManager && window.OverlayManager.isBlocking()) return true;
    if (document.querySelector('.modal.show, .onboarding-backdrop.active, #abhihub-ad-popup-overlay, dialog[open]')) return true;
    return false;
  }

  function isPromosEnabled() {
    try { return localStorage.getItem(PREF_ENABLED_KEY) !== 'false'; } catch (_) { return true; }
  }

  function getFeatureState(slug) {
    return readJson(localStorage, 'abhihub_promo_state_' + slug, {
      dismissed: false,
      notNowCount: 0,
      lastShown: 0,
      opened: false
    });
  }

  function setFeatureState(slug, patch) {
    const next = Object.assign(getFeatureState(slug), patch);
    writeJson(localStorage, 'abhihub_promo_state_' + slug, next);
    return next;
  }

  function getWeeklyTimestamps() {
    const now = Date.now();
    return readJson(localStorage, WEEKLY_LOG_KEY, []).filter(ts => now - ts < 7 * DAY_MS);
  }

  function recordWeeklyShow() {
    const list = getWeeklyTimestamps();
    list.push(Date.now());
    writeJson(localStorage, WEEKLY_LOG_KEY, list);
    try { sessionStorage.setItem(SESSION_SHOWN_KEY, '1'); } catch (_) {}
  }

  function trackEvent(name, detail) {
    try {
      if (typeof window.gtag === 'function') {
        window.gtag('event', name, detail || {});
      }
    } catch (_) {}
  }

  async function fetchFeed() {
    const cached = readJson(sessionStorage, FEED_CACHE_KEY, null);
    if (cached && (Date.now() - cached.ts) < 300000) return cached.data;
    const res = await fetch('/api/feature-promotions/feed');
    if (!res.ok) return null;
    const data = await res.json();
    if (data && data.success) {
      writeJson(sessionStorage, FEED_CACHE_KEY, { ts: Date.now(), data });
      return data;
    }
    return null;
  }

  function buildMiniPreviewEl(kind, state) {
    const tintMap = {
      study_kit: 'var(--promo-tint-blue, #dcebff)',
      creator_studio: 'var(--promo-tint-mint, #dff5e6)',
      timetable: 'var(--promo-tint-peach, #ffeed8)',
      demand: 'var(--promo-tint-lavender, #ece6fb)',
      ai_ocr: 'var(--promo-tint-indigo, #e5e9ff)',
      chat: 'var(--promo-tint-teal, #dcf4f2)'
    };
    const isPreview = state === 'coming_soon' || state === 'under_development';
    const vis = document.createElement('div');
    vis.className = `promo-vis promo-vis-${kind} is-state-${state} is-animating` + (isPreview ? ' is-preview-state' : '');
    vis.style.background = tintMap[kind] || tintMap.study_kit;
    vis.setAttribute('aria-hidden', 'true');

    const betaBadge = state === 'beta_testing' ? '<span class="promo-sheet-beta">Beta</span>' : '';
    let inner = '';
    if (kind === 'study_kit') {
      inner = `<div class="promo-sheet">${betaBadge}
        <div class="promo-row"><span class="promo-chip sk-c1">PYQs</span><span class="promo-chip sk-c2">Notes</span><span class="promo-chip">Practicals</span><span class="promo-chip">Syllabus</span></div>
        <div class="promo-row"><span class="promo-chip">Toppers</span><span class="promo-chip g sk-payoff">Playlists &#9654;</span></div>
        <div class="promo-bar sk-bar1"></div><div class="promo-bar sk-bar2"></div></div>`;
    } else if (kind === 'creator_studio') {
      inner = `<div class="promo-sheet promo-sheet-split">${betaBadge}
        <div class="promo-side"><div class="promo-side-item cs-s1"></div><div class="promo-side-item cs-s2"></div><div class="promo-side-item cs-s3"></div></div>
        <div class="promo-kpi-tile cs-tile"><div class="promo-kpi-head"><span class="promo-kpi-label">Royalty share</span><span class="promo-kpi-tick cs-tick">&#10003; Paid</span></div>
        <div class="promo-kpi-val">90%</div><div class="promo-kpi-sub">&#8377; paid out in T+9 days</div></div></div>`;
    } else if (kind === 'timetable') {
      inner = `<div class="promo-sheet promo-sheet-grid">${betaBadge}
        <div class="promo-cell tt-1">9:00</div><div class="promo-cell">AI</div>
        <div class="promo-cell tt-2">11:00</div><div class="promo-cell g tt-payoff">Lab</div>
        <div class="promo-cell">2:00</div><div class="promo-cell">NLP</div></div>`;
    } else if (kind === 'demand') {
      inner = `<div class="promo-sheet">${betaBadge}
        <div class="promo-vote dm-top"><b class="dm-badge"><span class="dm-num-a">&#9650; 42</span><span class="dm-num-b">&#9650; 43</span></b>
        <div class="promo-vote-lines"><div class="promo-bar" style="margin:0"></div><div class="promo-bar" style="width:62%"></div><div class="promo-progress"><span class="dm-fill"></span></div></div></div>
        <div class="promo-vote" style="margin-bottom:0"><b>&#9650; 19</b><div class="promo-vote-lines"><div class="promo-bar" style="margin:0;width:78%"></div></div></div></div>`;
    } else if (kind === 'ai_ocr') {
      inner = `<div class="promo-sheet promo-sheet-chat">${betaBadge}
        <div class="promo-bubble ch-q">Explain Q3(b)</div>
        <div class="promo-typing ch-typing"><span></span><span></span><span></span></div>
        <div class="promo-bubble is-blue ch-a">Step 1: Apply Bayes&#8217; rule&#8230;</div></div>`;
    } else {
      inner = `<div class="promo-sheet promo-sheet-chat">${betaBadge}
        <div class="promo-bubble ch-q">Got DL notes?</div>
        <div class="promo-typing ch-typing"><span></span><span></span><span></span></div>
        <div class="promo-bubble is-green ch-a">Shared in Kit &#10003;</div></div>`;
    }
    vis.innerHTML = inner;
    return vis;
  }

  function injectSystemStyles() {
    if (document.getElementById('abhihubPromoSystemStyles')) return;
    const style = document.createElement('style');
    style.id = 'abhihubPromoSystemStyles';
    style.textContent = `
      .abhi-promo-backdrop {
        position: fixed; inset: 0; z-index: 99980;
        background: rgba(0, 0, 0, 0.42);
        backdrop-filter: blur(8px); -webkit-backdrop-filter: blur(8px);
        display: flex; align-items: center; justify-content: center;
        padding: 18px;
        opacity: 0; transition: opacity 220ms ease-out;
      }
      .abhi-promo-backdrop.is-open { opacity: 1; }
      .abhi-promo-dialog {
        width: 100%; max-width: 440px;
        transform: translateY(12px); transition: transform 260ms cubic-bezier(0.22, 1, 0.36, 1);
      }
      .abhi-promo-backdrop.is-open .abhi-promo-dialog { transform: translateY(0); }
      .abhi-promo-muted-row {
        display: flex; justify-content: space-between; align-items: center;
        margin-top: 10px; padding: 0 6px; font-size: 12px; color: rgba(255,255,255,0.85);
      }
      .abhi-promo-muted-btn {
        background: transparent; border: 0; color: inherit; cursor: pointer;
        font: inherit; text-decoration: underline; padding: 4px 6px;
      }
      /* 3-Mark Progressive Coach Marks */
      .abhi-guide-ring {
        position: fixed; z-index: 99985; pointer-events: none;
        border-radius: 12px; box-shadow: 0 0 0 3px #0071e3, 0 0 0 9999px rgba(0, 0, 0, 0.36);
        transition: all 220ms ease-out;
      }
      .abhi-guide-card {
        position: fixed; z-index: 99990; width: min(320px, calc(100vw - 24px));
        background: var(--promo-card, #ffffff); color: var(--promo-text, #1d1d1f);
        border-radius: 18px; padding: 16px 18px;
        box-shadow: 0 16px 40px rgba(0, 0, 0, 0.22);
        font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "Inter", sans-serif;
      }
      .abhi-guide-meta {
        font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.4px;
        color: #0071e3; margin-bottom: 4px;
      }
      .abhi-guide-title { margin: 0 0 4px; font-size: 16px; font-weight: 700; }
      .abhi-guide-text { margin: 0 0 14px; font-size: 13.5px; line-height: 1.45; color: var(--promo-secondary, #515154); }
      .abhi-guide-actions { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
      .abhi-guide-skip {
        background: transparent; border: 0; color: var(--promo-tertiary, #6e6e73);
        font: inherit; font-size: 13px; font-weight: 600; cursor: pointer; min-height: 36px; padding: 0 8px;
      }
      .abhi-guide-next {
        background: #0071e3; color: #fff; border: 0; border-radius: 980px;
        font: inherit; font-size: 13px; font-weight: 600; cursor: pointer; min-height: 36px; padding: 0 16px;
      }
      @media (prefers-reduced-motion: reduce) {
        .abhi-promo-backdrop, .abhi-promo-dialog, .abhi-guide-ring { transition: none !important; }
      }
    `;
    document.head.appendChild(style);
  }

  function pickEligibleFeature(features) {
    const now = Date.now();
    const userProfile = window.__USER_PROFILE__ || {};
    const order = { final_rollout: 0, beta_testing: 1, coming_soon: 2 };
    const sorted = features
      .filter(f => f.state in order)
      .sort((a, b) => order[a.state] - order[b.state]);

    for (const f of sorted) {
      if (f.slug === 'creator-studio' && userProfile.uploads_count === 0) continue;
      const st = getFeatureState(f.slug);
      if (st.dismissed || st.opened) continue;
      if (st.notNowCount >= 2) continue;
      if (st.lastShown && (now - st.lastShown) < 7 * DAY_MS) continue;
      return f;
    }
    return null;
  }

  function showPromoPopup(feature, states) {
    if (window.__ABHIHUB_PROMO_LOCK__) return;
    window.__ABHIHUB_PROMO_LOCK__ = true;
    injectSystemStyles();

    const st = (states && states[feature.state]) || { label: feature.state };
    const canOpen = feature.launch_url && (feature.state === 'final_rollout' || feature.state === 'beta_testing');
    const notifyList = readJson(localStorage, NOTIFY_KEY, []);
    const isNotified = notifyList.includes(feature.slug);

    const backdrop = document.createElement('div');
    backdrop.id = 'abhihubPromoPopup';
    backdrop.className = 'abhi-promo-backdrop';
    backdrop.setAttribute('role', 'dialog');
    backdrop.setAttribute('aria-modal', 'true');
    backdrop.setAttribute('aria-label', `${feature.title}, ${st.label}`);

    const dialog = document.createElement('div');
    dialog.className = 'abhi-promo-dialog';

    const card = document.createElement('article');
    card.className = 'promo-card';
    card.appendChild(buildMiniPreviewEl(feature.preview_kind, feature.state));

    const body = document.createElement('div');
    body.className = 'promo-body';
    body.innerHTML = `
      <div class="promo-meta">
        <span class="promo-status-pill is-${feature.state}">${st.label}</span>
        <span class="promo-ver">${feature.version} &middot; ${feature.date}</span>
      </div>
      <h2>${feature.title}</h2>
      <p class="promo-desc">${feature.short_desc}</p>
      <div class="promo-foot">
        <a class="promo-learn" href="/promotions/${feature.slug}">Learn more &rsaquo;</a>
        <div class="promo-act">
          <button type="button" class="promo-report" data-promo-notnow>Not now</button>
          ${canOpen
            ? `<a class="promo-btn" href="${feature.launch_url}?guide=${encodeURIComponent(feature.slug)}" data-promo-open>Open</a>`
            : `<button type="button" class="promo-btn soft ${isNotified ? 'is-notified' : ''}" data-promo-notify>${isNotified ? 'Notified &#10003;' : 'Notify me'}</button>`}
        </div>
      </div>
    `;
    card.appendChild(body);
    dialog.appendChild(card);

    const mutedRow = document.createElement('div');
    mutedRow.className = 'abhi-promo-muted-row';
    mutedRow.innerHTML = `
      <button type="button" class="abhi-promo-muted-btn" data-promo-disable>Don't show announcements</button>
      <a href="/promotions" style="color:inherit;text-decoration:none;font-weight:600;">What's New &rsaquo;</a>
    `;
    dialog.appendChild(mutedRow);
    backdrop.appendChild(dialog);
    document.body.appendChild(backdrop);

    requestAnimationFrame(() => backdrop.classList.add('is-open'));
    recordWeeklyShow();
    setFeatureState(feature.slug, { lastShown: Date.now() });
    trackEvent('promo_impression', { slug: feature.slug });

    function closePopup(reason) {
      window.__ABHIHUB_PROMO_LOCK__ = false;
      if (window.OverlayManager) {
        if (reason === 'disabled' || reason === 'opened') {
          window.OverlayManager.complete('feature-promo-' + feature.slug);
        } else {
          window.OverlayManager.dismiss('feature-promo-' + feature.slug);
        }
      }
      backdrop.classList.remove('is-open');
      setTimeout(() => backdrop.remove(), 220);
      document.removeEventListener('keydown', onKey);
      if (reason === 'not_now') {
        const cur = getFeatureState(feature.slug);
        setFeatureState(feature.slug, { notNowCount: (cur.notNowCount || 0) + 1 });
        trackEvent('promo_not_now', { slug: feature.slug });
      }
    }

    function onKey(e) {
      if (e.key === 'Escape') closePopup('not_now');
    }
    document.addEventListener('keydown', onKey);

    backdrop.addEventListener('click', e => {
      if (e.target === backdrop) closePopup('not_now');
    });

    body.querySelector('[data-promo-notnow]').onclick = () => closePopup('not_now');
    mutedRow.querySelector('[data-promo-disable]').onclick = () => {
      try { localStorage.setItem(PREF_ENABLED_KEY, 'false'); } catch (_) {}
      setFeatureState(feature.slug, { dismissed: true });
      closePopup('disabled');
    };

    const openBtn = body.querySelector('[data-promo-open]');
    if (openBtn) {
      openBtn.onclick = e => {
        setFeatureState(feature.slug, { opened: true });
        trackEvent('promo_open', { slug: feature.slug });
        if (PATH === feature.launch_url) {
          e.preventDefault();
          closePopup('opened');
          startGuide(feature.slug);
        }
      };
    }

    const notifyBtn = body.querySelector('[data-promo-notify]');
    if (notifyBtn) {
      notifyBtn.onclick = () => {
        const list = readJson(localStorage, NOTIFY_KEY, []);
        const idx = list.indexOf(feature.slug);
        if (idx >= 0) {
          list.splice(idx, 1);
          notifyBtn.classList.remove('is-notified');
          notifyBtn.textContent = 'Notify me';
        } else {
          list.push(feature.slug);
          notifyBtn.classList.add('is-notified');
          notifyBtn.innerHTML = 'Notified &#10003;';
          trackEvent('promo_notify_optin', { slug: feature.slug });
        }
        writeJson(localStorage, NOTIFY_KEY, list);
      };
    }
  }

  async function startGuide(slug) {
    const feed = await fetchFeed();
    if (!feed || !feed.features) return;
    const feature = feed.features.find(f => f.slug === slug);
    if (!feature || !Array.isArray(feature.guide_steps) || !feature.guide_steps.length) return;

    injectSystemStyles();
    const steps = feature.guide_steps.slice(0, 3);
    let idx = 0;

    const ring = document.createElement('div');
    ring.className = 'abhi-guide-ring';
    const card = document.createElement('div');
    card.className = 'abhi-guide-card';
    card.setAttribute('role', 'dialog');
    card.setAttribute('aria-label', `${feature.title} guide`);
    document.body.appendChild(ring);
    document.body.appendChild(card);

    function cleanup() {
      ring.remove();
      card.remove();
      document.removeEventListener('keydown', onKey);
    }

    function onKey(e) {
      if (e.key === 'Escape') {
        trackEvent('guide_skipped', { slug, step: idx + 1 });
        cleanup();
      }
    }
    document.addEventListener('keydown', onKey);

    function renderStep() {
      const step = steps[idx];
      const target = step.selector ? document.querySelector(step.selector) : null;
      if (target && target.offsetParent !== null) {
        const r = target.getBoundingClientRect();
        ring.style.display = 'block';
        ring.style.left = Math.max(4, r.left - 4) + 'px';
        ring.style.top = Math.max(4, r.top - 4) + 'px';
        ring.style.width = (r.width + 8) + 'px';
        ring.style.height = (r.height + 8) + 'px';
        card.style.left = Math.min(window.innerWidth - 336, Math.max(12, r.left)) + 'px';
        const below = r.bottom + 14;
        card.style.top = (below + 160 < window.innerHeight ? below : Math.max(12, r.top - 165)) + 'px';
        card.style.right = 'auto';
        card.style.bottom = 'auto';
      } else {
        ring.style.display = 'none';
        card.style.left = 'auto';
        card.style.top = 'auto';
        card.style.right = '20px';
        card.style.bottom = '20px';
      }

      const isLast = idx === steps.length - 1;
      card.innerHTML = `
        <div class="abhi-guide-meta">${feature.title} &middot; ${idx + 1} of ${steps.length}</div>
        <h3 class="abhi-guide-title">${step.title}</h3>
        <p class="abhi-guide-text">${step.text}</p>
        <div class="abhi-guide-actions">
          <button type="button" class="abhi-guide-skip" data-guide-skip>Skip</button>
          <button type="button" class="abhi-guide-next" data-guide-next>${isLast ? 'Done' : 'Next'}</button>
        </div>
      `;
      card.querySelector('[data-guide-skip]').onclick = () => {
        trackEvent('guide_skipped', { slug, step: idx + 1 });
        cleanup();
      };
      card.querySelector('[data-guide-next]').onclick = () => {
        if (isLast) {
          trackEvent('guide_completed', { slug });
          cleanup();
        } else {
          idx += 1;
          renderStep();
        }
      };
    }

    renderStep();
  }

  async function init() {
    const params = new URLSearchParams(window.location.search);
    const guideSlug = params.get('guide');
    if (guideSlug) {
      params.delete('guide');
      const cleanUrl = PATH + (params.toString() ? '?' + params.toString() : '') + window.location.hash;
      try { history.replaceState(null, '', cleanUrl); } catch (_) {}
      setTimeout(() => startGuide(guideSlug), 450);
      return;
    }

    if (!isPromosEnabled() || isFlowBlocked()) return;
    try { if (sessionStorage.getItem(SESSION_SHOWN_KEY)) return; } catch (_) {}
    if (getWeeklyTimestamps().length >= 3) return;

    const feed = await fetchFeed();
    if (!feed || !Array.isArray(feed.features)) return;
    const candidate = pickEligibleFeature(feed.features);
    if (!candidate) return;

    setTimeout(() => {
      if (!isFlowBlocked() && !window.__ABHIHUB_PROMO_LOCK__) {
        if (window.OverlayManager) {
          window.OverlayManager.request({
            id: 'feature-promo-' + candidate.slug,
            priority: 40,
            show: () => showPromoPopup(candidate, feed.states)
          });
        } else {
          showPromoPopup(candidate, feed.states);
        }
      }
    }, 3500);
  }

  window.AbhiHubPromoSystem = {
    startGuide,
    showPromoPopup,
    setAnnouncementsEnabled: function (enabled) {
      try { localStorage.setItem(PREF_ENABLED_KEY, enabled ? 'true' : 'false'); } catch (_) {}
    },
    isAnnouncementsEnabled: isPromosEnabled
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
