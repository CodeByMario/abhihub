/* AbhiHub /home — Interactive Behaviors & Lightweight A/B Variant Hooks */
function _applyStudyKitFilters() {
  const wrap = document.getElementById('erStudyKit');
  if (!wrap) return;
  const listEl = document.getElementById('erKitList');
  const activeCatBtn = wrap.querySelector('.hm-tabs [data-kit-cat].on');
  const cat = activeCatBtn ? activeCatBtn.getAttribute('data-kit-cat') : 'all';
  const collegeOnly = wrap.getAttribute('data-college-only') === '1';
  const rows = Array.from(wrap.querySelectorAll('#erKitList [data-kit-item]'));
  const matching = rows.filter(row => {
    const catOk = cat === 'all' || row.getAttribute('data-kit-item') === cat;
    const colOk = !collegeOnly || row.getAttribute('data-kit-mine') === '1';
    return catOk && colOk;
  });

  const selected = new Set();
  if (cat === 'all') {
    // Round-robin across all resource types so "All" shows diverse file types
    const byType = new Map();
    matching.forEach(r => {
      const t = r.getAttribute('data-kit-item') || 'notes';
      if (!byType.has(t)) byType.set(t, []);
      byType.get(t).push(r);
    });
    const queues = Array.from(byType.values());
    while (selected.size < 5 && queues.some(q => q.length > 0)) {
      for (const q of queues) {
        if (q.length && selected.size < 5) selected.add(q.shift());
      }
    }
    if (listEl) selected.forEach(r => listEl.appendChild(r));
  } else {
    matching.slice(0, 5).forEach(r => selected.add(r));
  }

  rows.forEach(row => { row.style.display = selected.has(row) ? 'flex' : 'none'; });
  const emptyEl = document.getElementById('erKitEmpty');
  if (emptyEl) emptyEl.style.display = matching.length === 0 ? 'block' : 'none';
  const cntEl = document.getElementById('erKitCount');
  if (cntEl) cntEl.textContent = `${matching.length} ${matching.length === 1 ? 'file' : 'files'}`;
}

document.addEventListener('DOMContentLoaded', _applyStudyKitFilters);

function filterStudyKit(cat, btn) {
  document.querySelectorAll('#erStudyKit .hm-tabs [data-kit-cat]').forEach(b => b.classList.remove('on'));
  if (btn) btn.classList.add('on');
  _applyStudyKitFilters();
}

function toggleStudyKitCollege(btn) {
  const wrap = document.getElementById('erStudyKit');
  if (!wrap) return;
  const next = wrap.getAttribute('data-college-only') !== '1';
  wrap.setAttribute('data-college-only', next ? '1' : '0');
  if (btn) {
    btn.classList.toggle('on', next);
    btn.setAttribute('aria-pressed', next ? 'true' : 'false');
  }
  _applyStudyKitFilters();
}

function filterRecommended(cat, btn) {
  document.querySelectorAll('#recFilterTabs .hm-tab').forEach(b => b.classList.remove('on'));
  if (btn) btn.classList.add('on');
  const sec = document.getElementById('section-recommended');
  if (!sec) return;
  const panels = sec.querySelectorAll('[data-rec-panel]');
  if (panels.length) {
    panels.forEach(p => { p.hidden = p.getAttribute('data-rec-panel') !== cat; });
    const activeGrid = sec.querySelector('[data-rec-panel]:not([hidden]) [data-cards-container]');
    const grpBtn = sec.querySelector('[onclick*="toggleGroupBySubject"]');
    if (grpBtn) {
      const isGrouped = activeGrid?.dataset.grouped === '1';
      grpBtn.classList.toggle('is-active', isGrouped);
      grpBtn.setAttribute('aria-pressed', isGrouped ? 'true' : 'false');
    }
    return;
  }
  const grid = sec.querySelector('[data-cards-container]');
  if (!grid) return;
  grid.querySelectorAll('.arch-apple-card').forEach(card => {
    const badge = (card.querySelector('.arch-badge')?.textContent || '').toLowerCase();
    const price = (card.querySelector('.arch-price')?.textContent || '').toLowerCase();
    let show = cat === 'all';
    if (cat === 'pyq') show = badge.includes('pyq') || badge.includes('paper');
    else if (cat === 'notes') show = badge.includes('note');
    else if (cat === 'labs') show = badge.includes('practical') || badge.includes('question') || badge.includes('lab') || badge.includes('syllabus');
    else if (cat === 'paid') show = price.includes('₹');
    card.style.display = show ? '' : 'none';
  });
}

function switchWorkspaceTab(tabId, btn) {
  document.querySelectorAll('#wsTabs .hm-tab').forEach(b => {
    b.classList.remove('on');
    b.setAttribute('aria-selected', 'false');
  });
  if (btn) {
    btn.classList.add('on');
    btn.setAttribute('aria-selected', 'true');
  }
  document.querySelectorAll('#section-workspace [data-ws-panel]').forEach(panel => {
    panel.hidden = panel.getAttribute('data-ws-panel') !== tabId;
  });
}

function toggleGroupBySubject(secId, btn) {
  const sec = document.getElementById(secId);
  const grid = sec && (sec.querySelector('[data-rec-panel]:not([hidden]) [data-cards-container]') || sec.querySelector('[data-cards-container]'));
  if (!grid) return;

  if (grid.dataset.grouped === '1') {
    const cards = Array.from(grid.querySelectorAll('.arch-apple-card'));
    grid.className = 'apple-cards-grid';
    grid.innerHTML = '';
    cards.forEach(c => grid.appendChild(c));
    grid.dataset.grouped = '0';
    if (btn) { btn.classList.remove('is-active'); btn.setAttribute('aria-pressed', 'false'); }
    return;
  }

  const groups = new Map();
  Array.from(grid.querySelectorAll('.arch-apple-card')).forEach(card => {
    const subj = card.querySelector('.arch-card-title')?.textContent.trim() || 'Other';
    if (!groups.has(subj)) groups.set(subj, []);
    groups.get(subj).push(card);
  });

  grid.className = '';
  grid.innerHTML = '';
  groups.forEach((cards, subj) => {
    const wrap = document.createElement('div');
    wrap.className = 'subj-group';
    const h = document.createElement('h3');
    h.className = 'subj-group-title';
    h.textContent = `${subj} (${cards.length})`;
    const subGrid = document.createElement('div');
    subGrid.className = 'apple-cards-grid';
    cards.forEach(c => subGrid.appendChild(c));
    wrap.append(h, subGrid);
    grid.appendChild(wrap);
  });
  grid.dataset.grouped = '1';
  if (btn) { btn.classList.add('is-active'); btn.setAttribute('aria-pressed', 'true'); }
}

(function initHome() {
  const cfg = window.__ABHI_HOME_CONFIG || {};

  // 1. Time-aware greeting
  const greetEl = document.getElementById('homeGreeting');
  if (greetEl) {
    let cachedName = '';
    try {
      const raw = JSON.parse(localStorage.getItem('abhihub_user_profile_v1') || 'null');
      const d = raw && raw.data ? raw.data : raw;
      const u = d && d.user ? d.user : d;
      const full = (u && (u.name || u.full_name)) || (d && (d.name || d.full_name)) || '';
      if (typeof full === 'string' && full.trim() && full.trim().toLowerCase() !== 'student') {
        cachedName = full.trim().split(/\s+/)[0];
      }
    } catch (_) {}
    const h = new Date().getHours();
    const name = cachedName || cfg.fallbackName || 'there';
    greetEl.textContent = h >= 5 && h < 12 ? `Good morning, ${name}.`
      : h >= 12 && h < 17 ? `Good afternoon, ${name}.`
      : h >= 17 && h < 21 ? `Good evening, ${name}.`
      : `Up late studying, ${name}?`;
  }

  // 2. Cmd/Ctrl+K Search Focus
  document.addEventListener('keydown', e => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      document.getElementById('homeSearchInput')?.focus();
    }
  });

  // 3. Lightweight A/B Variant Hook (persists assignment in localStorage)
  try {
    const hero = document.querySelector('[data-ab-experiment="home_hero_cta"]');
    if (hero) {
      let variant = localStorage.getItem('ab_home_hero_cta');
      if (!variant) {
        variant = Math.random() < 0.5 ? 'control' : 'action_first';
        localStorage.setItem('ab_home_hero_cta', variant);
      }
      hero.setAttribute('data-ab-variant', variant);
      const ctaBtn = hero.querySelector('[data-ab-cta]');
      if (ctaBtn && variant === 'action_first' && !cfg.hasUpcomingExam) {
        ctaBtn.textContent = 'Explore study packs →';
      }
    }
  } catch (_) {}

  // 4. Follow-up Pending Tasks Popup
  if (!sessionStorage.getItem('abhihub_followup_popup_shown')) {
    fetch('/api/followup/pending-tasks').then(r => r.ok ? r.json() : null).then(d => {
      const task = d && d.tasks && d.tasks[0];
      if (!task || document.getElementById('abhihubPromoPopup') || document.getElementById('abhihubFollowupPopup')) return;
      const labels = { UPLOAD: 'Finish your document upload', PREMIUM_PURCHASE: 'Complete your Premium upgrade', FILE_PURCHASE: 'Complete your document unlock', PROFILE_ONBOARDING: 'Finish your profile setup' };
      const descs = { UPLOAD: 'Your draft is saved. Publish it in seconds to help your campus and earn +25 XP.', PREMIUM_PURCHASE: 'Your AbhiHub Premium checkout is ready whenever you are.', FILE_PURCHASE: 'Your document unlock checkout is still waiting.', PROFILE_ONBOARDING: 'Add your college and branch to get tailored notes and PYQs.' };
      const urls = { UPLOAD: '/upload', PREMIUM_PURCHASE: '/payment', FILE_PURCHASE: '/library', PROFILE_ONBOARDING: '/onboarding' };
      const meta = task.metadata || {};
      const title = meta.title ? `${labels[task.task_type] || task.task_type}: ${meta.title}` : (labels[task.task_type] || task.task_type);
      const stepText = task.step_reached ? `Last step: ${task.step_reached.replace(/_/g, ' ')}` : 'Saved automatically';
      const rawResume = String(meta.resume_url || urls[task.task_type] || '/upload');
      const resumeUrl = (rawResume.startsWith('/') && !rawResume.startsWith('//')) ? rawResume : '/upload';

      const backdrop = document.createElement('div');
      backdrop.id = 'abhihubFollowupPopup';
      backdrop.className = 'abhi-promo-backdrop';
      backdrop.setAttribute('role', 'dialog');
      backdrop.setAttribute('aria-modal', 'true');
      backdrop.setAttribute('aria-label', title);

      const dialog = document.createElement('div');
      dialog.className = 'abhi-promo-dialog';

      const card = document.createElement('article');
      card.className = 'promo-card';
      card.innerHTML = `
        <div class="promo-body">
          <div class="promo-meta">
            <span class="promo-status-pill is-final_rollout">Continue where you left off</span>
            <span class="promo-ver" data-fu-step></span>
          </div>
          <h2 data-fu-title></h2>
          <p class="promo-desc" data-fu-desc></p>
          <div class="promo-foot">
            <button type="button" class="promo-learn" data-fu-dismiss style="background:none;border:0;padding:0;cursor:pointer;">Dismiss</button>
            <div class="promo-act">
              <button type="button" class="promo-report" data-fu-snooze>Snooze 24h</button>
              <a class="promo-btn" data-fu-resume>Resume</a>
            </div>
          </div>
        </div>`;
      card.querySelector('[data-fu-step]').textContent = stepText;
      card.querySelector('[data-fu-title]').textContent = title;
      card.querySelector('[data-fu-desc]').textContent = descs[task.task_type] || 'Pick up right where you left off.';
      card.querySelector('[data-fu-resume]').setAttribute('href', resumeUrl);
      dialog.appendChild(card);

      const mutedRow = document.createElement('div');
      mutedRow.className = 'abhi-promo-muted-row';
      mutedRow.innerHTML = '<button type="button" class="abhi-promo-muted-btn" data-fu-dismiss>Don\'t remind me about this</button><span>AbhiHub</span>';
      dialog.appendChild(mutedRow);
      backdrop.appendChild(dialog);
      document.body.appendChild(backdrop);

      sessionStorage.setItem('abhihub_followup_popup_shown', '1');
      requestAnimationFrame(() => backdrop.classList.add('is-open'));

      function closePopup() {
        backdrop.classList.remove('is-open');
        setTimeout(() => backdrop.remove(), 220);
        document.removeEventListener('keydown', onKey);
      }
      function onKey(e) { if (e.key === 'Escape') closePopup(); }
      document.addEventListener('keydown', onKey);
      backdrop.addEventListener('click', e => { if (e.target === backdrop) closePopup(); });
      backdrop.querySelector('[data-fu-snooze]').onclick = () => {
        fetch(`/api/followup/pending-tasks/${task.id}/snooze`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ hours: 24 }) }).finally(closePopup);
      };
      backdrop.querySelectorAll('[data-fu-dismiss]').forEach(btn => {
        btn.onclick = () => fetch(`/api/followup/pending-tasks/${task.id}/dismiss`, { method: 'POST' }).finally(closePopup);
      });
    }).catch(() => {});
  }

  // 5. Home Premium Panel
  const $ = id => document.getElementById(id);
  if (!$('hmPlanOptions')) return;
  const OFFER_ENDS = '2027-01-31', DISCOUNT = 0.8;
  const PLANS = [
    { m: 1, d: 30, label: '1 month', regular: 95 },
    { m: 3, d: 90, label: '3 months', regular: 245, best: true }
  ];
  const PREMIUM_PAGE = '/premium';
  const GO_MAP = { library: '/library', kit: '/study-kit', notes: '/library?tier=premium' };
  const BENEFITS = [
    ['<circle cx="12" cy="12" r="9"/><path d="M6 6l12 12"/>', 'Ad-free', 'Nothing between you and the page.'],
    ['<path d="M13 2L4 14h7l-1 8 9-12h-7z"/>', 'Direct access', 'Skip the free queue, every time.'],
    ['<path d="M3 7h18v13H3zM8 7V4h8v3M3 13h18"/>', 'Study Kit', 'All your resources, organised in one place.'],
    ['<path d="M6 3h9l4 4v14H6zM14 3v5h5M9 13h7M9 17h5"/>', 'Premium notes included', 'Open every premium note at no extra cost.'],
    ['<rect x="3" y="4" width="13" height="10" rx="2"/><path d="M1 18h16M19 8h3v10h-3z"/>', 'Use it on every device', 'Phone and laptop at the same time, up to 3 devices.'],
    ['<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>', 'Find any file in one click', 'Search all your notes, papers and kits at once.'],
    ['<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/>', 'AI study assistant<em>Beta</em>', 'Practice exams and guidance. Up to 50 messages a month, subject to availability.'],
    ['<path d="M4 5h16v11H9l-5 4z"/>', 'Ask your favourite AI<em>Beta</em>', 'Claude, Gemini, GPT and more, as each becomes available. Unlimited on paid plans, 4 a day on free.']
  ];
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const left = Math.round((new Date(OFFER_ENDS + 'T00:00:00') - today) / 86400000), live = left >= 0;
  const price = p => live ? Math.round(p.regular * (1 - DISCOUNT)) : p.regular;
  let chosen = PLANS.find(p => p.best);
  if (live && $('hmPlanOffer')) {
    $('hmPlanOffer').hidden = false;
    $('hmPlanOffer').textContent = `${Math.round(DISCOUNT * 100)}% off · ${left === 0 ? 'ends today' : left + (left === 1 ? ' day left' : ' days left')}`;
  }
  $('hmPlanOptions').innerHTML = PLANS.map((p, i) => `<label class="plan"><input type="radio" name="hmPlanLen" value="${i}" ${p === chosen ? 'checked' : ''}><span class="len">${p.label}${p.best ? '<span class="best">Best value</span>' : ''}</span><strong>₹${price(p)}</strong><small>${live ? `<s>₹${p.regular}</s> · ` : ''}₹${(price(p) / p.d).toFixed(2)} a day</small></label>`).join('');
  const setBuyLabel = () => { if ($('hmPlanBuy')) $('hmPlanBuy').textContent = `Get ${chosen.label} · ₹${price(chosen)}`; };
  $('hmPlanOptions').addEventListener('change', e => { chosen = PLANS[Number(e.target.value)]; setBuyLabel(); });
  if ($('hmPlanBuy')) $('hmPlanBuy').onclick = () => location.assign(`${PREMIUM_PAGE}?months=${chosen.m}&src=home`);
  if ($('hmPlanClaim')) $('hmPlanClaim').onclick = () => location.assign('/premium-offer');
  if ($('hmPlanManage')) $('hmPlanManage').onclick = () => location.assign(PREMIUM_PAGE);
  document.querySelectorAll('#section-premium-library [data-go]').forEach(b => (b.onclick = () => location.assign(GO_MAP[b.dataset.go] || '/library')));
  if ($('hmPlanGift')) $('hmPlanGift').hidden = !cfg.freeDays;
  if ($('hmPlanGiftTitle')) $('hmPlanGiftTitle').textContent = `${cfg.freeDays} free ${cfg.freeDays === 1 ? 'day is' : 'days are'} yours.`;
  document.querySelectorAll('#section-premium-library .perks').forEach(u => {
    u.innerHTML = BENEFITS.map(([i, t, d]) => `<li><svg viewBox="0 0 24 24">${i}</svg><div><b>${t}</b><span>${d}</span></div></li>`).join('');
  });
  document.querySelectorAll('#section-premium-library [data-more]').forEach(a => (a.href = `${PREMIUM_PAGE}#ppTiers`));
  setBuyLabel();
})();
