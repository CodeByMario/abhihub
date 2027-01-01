(() => {
  if (window.self !== window.top) {
    window.openSearchDrawer = (q, opts) => window.parent.postMessage({ type: 'SEARCH_OPEN', query: q || '', opts: opts || null }, '*');
    window.closeSearchDrawer = () => window.parent.postMessage({ type: 'SEARCH_CLOSE' }, '*');
    return;
  }

  const $ = id => document.getElementById(id);
  const RECENTS_KEY = 'abhihub_recent_searches_v1';
  const SCOPE_CACHE_KEY = 'abhihub_college_scope_v1';
  const SCOPE_CACHE_TTL_MS = 5 * 60 * 1000;
  const TY = [
    ['all', 'All', 'search', ''],
    ['pyq', 'PYQ', 'pyq', 'papers'],
    ['notes', 'Notes', 'notes', 'notes'],
    ['prac', 'Practical', 'prac', 'practical'],
    ['lab', 'Lab Manual', 'lab', 'lab'],
    ['qb', 'Question Bank', 'qb', 'question_bank']
  ];
  const TL = { pyq: 'Past papers', notes: 'Notes', prac: 'Practicals', lab: 'Lab manuals', qb: 'Question banks' };

  const S = { q: '', ty: 'all', sems: [], price: 'any', sort: 'rel', cur: 0, collegeOnly: null, userCollege: { id: '', abbr: '', hasFiles: false }, recommended: [] };
  let results = [], abortCtrl = null, debounceTm = null, renderedQuery = null, scopePromise = null;

  function applyScopeData(d) {
    if (d && d.college_id) {
      S.userCollege = { id: d.college_id, abbr: d.college_abbr || '', hasFiles: Boolean(d.has_files) };
    }
    if (d && Array.isArray(d.recommended)) {
      S.recommended = d.recommended;
    }
    if (S.collegeOnly === null) {
      S.collegeOnly = Boolean(S.userCollege.id && S.userCollege.hasFiles);
    }
  }

  function hydrateScopeFromCache() {
    try {
      const raw = sessionStorage.getItem(SCOPE_CACHE_KEY);
      if (!raw) return false;
      const parsed = JSON.parse(raw);
      if (!parsed || !parsed.ts || (Date.now() - parsed.ts) > SCOPE_CACHE_TTL_MS) return false;
      applyScopeData(parsed.data);
      return true;
    } catch {
      return false;
    }
  }

  function ensureCollegeScope() {
    if (scopePromise) return scopePromise;
    if (hydrateScopeFromCache()) {
      scopePromise = Promise.resolve(S.userCollege);
      return scopePromise;
    }
    scopePromise = fetch('/api/v2/search/college-scope', { credentials: 'same-origin' })
      .then(r => (r.ok ? r.json() : null))
      .then(d => {
        applyScopeData(d);
        if (d) {
          try { sessionStorage.setItem(SCOPE_CACHE_KEY, JSON.stringify({ ts: Date.now(), data: d })); } catch {}
        }
        return S.userCollege;
      })
      .catch(() => {
        scopePromise = null;
        if (S.collegeOnly === null) S.collegeOnly = false;
        return S.userCollege;
      });
    return scopePromise;
  }

  const ic = n => `<svg class="ic" aria-hidden="true"><use href="#sd-i-${n}"/></svg>`;
  const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  function getRecents() {
    try { const arr = JSON.parse(localStorage.getItem(RECENTS_KEY) || '[]'); return Array.isArray(arr) ? arr : []; }
    catch { return []; }
  }
  function saveRecent(q) {
    const clean = (q || '').trim();
    if (!clean) return;
    const arr = [clean, ...getRecents().filter(x => x.toLowerCase() !== clean.toLowerCase())].slice(0, 5);
    try { localStorage.setItem(RECENTS_KEY, JSON.stringify(arr)); } catch {}
  }

  function mapTypeKey(raw) {
    const t = String(raw || '').toLowerCase();
    if (t.includes('paper') || t === 'pyq') return 'pyq';
    if (t.includes('prac')) return 'prac';
    if (t.includes('lab')) return 'lab';
    if (t.includes('question') || t === 'qb') return 'qb';
    return 'notes';
  }

  function words() {
    return S.q.toLowerCase().replace(/\bsem\s*(\d)/, 'sem$1').split(/\s+/).filter(Boolean);
  }
  function hl(str) {
    const w = words().filter(x => x.length > 1 && !/^sem\d$/.test(x));
    const safe = esc(str);
    if (!w.length) return safe;
    const re = new RegExp('(' + w.map(x => x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|') + ')', 'gi');
    return safe.replace(re, '<mark>$1</mark>');
  }

  function docUrl(r) {
    const id = String(r.record_id || r.id || '');
    return r.canonical_slug ? `/resources/${encodeURIComponent(r.canonical_slug)}` : (id ? `/resources/${encodeURIComponent(id)}` : '#');
  }

  function openDoc(r) {
    if (!r) return;
    saveRecent(S.q);
    const url = docUrl(r);
    const rowEl = document.querySelector('#sdBody .sd-row.active, #sdBody .sd-row:hover') || document.activeElement?.closest?.('.sd-row');
    const rRect = rowEl ? rowEl.getBoundingClientRect() : null;
    const originRect = rRect ? { left: rRect.left, top: rRect.top, right: rRect.right, bottom: rRect.bottom, width: rRect.width, height: rRect.height } : null;
    if (originRect) { try { sessionStorage.setItem('abhihub_genie_origin', JSON.stringify(originRect)); } catch (_) {} }
    window.dispatchEvent(new CustomEvent('abhihub:document-opening', { detail: { url } }));
    window.closeSearchDrawer();
    if (typeof window.loadResourceInPlace === 'function' && /^\/resources?\//.test(window.location.pathname)) {
      window.loadResourceInPlace(url, true, { originRect });
      return;
    }
    if (typeof window.navigateTo === 'function') window.navigateTo(url);
    else if (window.parent && typeof window.parent.navigateTo === 'function') window.parent.navigateTo(url);
    else window.location.href = url;
  }

  const SD_EXAMS = { END: 'End Sem', MID: 'Mid Sem', RE: 'Re-Exam' };
  const SD_EXAM_LABELS = { ESE: 'End Sem (ESE)', MSE1: 'Mid Sem 1', MSE2: 'Mid Sem 2', REEXAM: 'Re-Exam' };
  const _sdJoin = (...p) => p.filter(Boolean).join(' · ');
  const _sdDay = d => {
    if (!d) return '';
    try { return new Date(d + 'T00:00:00').toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' }); }
    catch { return d; }
  };
  const _sdUnitText = u => (!u?.length ? '' : u.length === 1 ? `Unit ${u[0]}` : u.every((n, i) => !i || n === u[i - 1] + 1) ? `Units ${u[0]} to ${u.at(-1)}` : `Units ${u.join(', ')}`);

  function describeSearchFile(r, ty) {
    const dtype = r.dtype || (ty === 'prac' ? 'lab' : ty);
    const units = Array.isArray(r.units) ? r.units : [];
    const fallbackTitle = (r['file-name'] || r.title || r.subject || 'Document').trim();
    if (dtype === 'pyq') {
      const examLabel = SD_EXAM_LABELS[r.exam_code] || SD_EXAMS[r.exam] || r.exam_type || '';
      const t = _sdJoin(examLabel, r.session);
      return { title: t || fallbackTitle, units: [] };
    }
    if (dtype === 'notes') {
      const t = _sdUnitText(units);
      return { title: t || fallbackTitle, units };
    }
    if (dtype === 'lab') {
      const t = _sdJoin(r.practical_kind || '', r.experiments && `Exp ${r.experiments}`);
      return { title: t || fallbackTitle, units: [] };
    }
    return { title: fallbackTitle, units };
  }

  function rowHtml(r, i) {
    const ty = mapTypeKey(r.type || r.document_category);
    const d = describeSearchFile(r, ty);
    const subj = (r.subject || r.subject_name || '').trim();
    const row1 = subj || d.title || 'Document';
    const authorName = r.doc_author || (r.author && r.author !== 'Anonymous' ? r.author : '');
    const views = Number(r.view_count || 0);
    const viewsText = views > 0 ? `${views.toLocaleString()} views` : '';
    const resInfo = d.title && d.title !== row1 ? d.title : (r.sub_type || '');
    const pagesText = r.page_count ? `${r.page_count} pages` : '';
    const row2 = [authorName, viewsText, resInfo, pagesText].filter(Boolean).join(' · ') || _sdDay(r.material_date) || r.date || '';

    const unitsHtml = (d.units.length || ty === 'notes')
      ? `<span class="sd-units" aria-hidden="true">${[1, 2, 3, 4, 5].map(n => `<i class="${d.units.includes(n) ? 'has' : ''}">U${n}</i>`).join('')}</span>`
      : '';
    const locText = [r.college_abbr, r.department_abbr, r.semester ? `Sem ${r.semester}` : ''].filter(Boolean).join(' · ');
    const price = r.is_paid && parseFloat(r.price) > 0 ? Math.round(parseFloat(r.price)) : 0;

    return `<button type="button" class="sd-res" role="option" id="sd-r-${i}" data-idx="${i}" aria-selected="${i === S.cur}">
      <span class="sd-ico ty-${ty}">${ic(ty)}</span>
      <span class="sd-tx">
        <span class="sd-t">${hl(row1)}</span>
        ${row2 ? `<span class="sd-m">${hl(row2)}</span>` : ''}
        ${(unitsHtml || locText) ? `<span class="sd-r3">${unitsHtml}${locText ? `<span>${hl(locText)}</span>` : ''}</span>` : ''}
      </span>
      <span class="sd-end"><span class="sd-pr ${price ? 'paid' : 'free'}">${price ? '₹' + price : 'Free'}</span>${ic('chev')}</span>
    </button>`;
  }

  function renderChrome() {
    $('sdTabs').innerHTML = TY.map(t => `<button type="button" class="sd-tab" data-t="${t[0]}" aria-pressed="${S.ty === t[0]}">${t[1]}</button>`).join('');
    const nf = S.sems.length + (S.price !== 'any' ? 1 : 0) + (S.collegeOnly ? 1 : 0);
    const fb = $('sdFilterBadge');
    fb.textContent = nf;
    fb.className = nf ? 'on' : '';
    $('sdActiveChips').innerHTML =
      (S.collegeOnly && S.userCollege.id ? `<button type="button" data-rc="1">${esc(S.userCollege.abbr || 'My college')} only${ic('x')}</button>` : '') +
      S.sems.map(s => `<button type="button" data-rs="${s}">Sem ${s}${ic('x')}</button>`).join('') +
      (S.price !== 'any' ? `<button type="button" data-rp="1">${S.price === 'free' ? 'Free only' : 'Paid only'}${ic('x')}</button>` : '');
    $('sdClrBtn').className = 'sd-clr' + (S.q ? ' on' : '');
  }

  function renderHome() {
    results = [];
    $('sdCnt').textContent = '';
    const recents = getRecents();
    let h = '';
    if (recents.length) {
      h += `<div class="sd-sec">Recent<button type="button" data-a="clearr">Clear</button></div>` +
        recents.map((x, i) => `<div class="sd-recent"><button type="button" data-s="${esc(x)}">${ic('clock')}${esc(x)}</button><button type="button" class="sd-rx" data-rm="${i}" aria-label="Remove ${esc(x)}">${ic('x')}</button></div>`).join('');
    }
    h += `<div class="sd-sec">Try searching for</div><div class="sd-chips">` +
      ['Sem 6 PYQ', 'Machine learning', 'Question bank', 'Lab manual', 'Free notes'].map(x => `<button type="button" class="sd-chip" data-s="${x}">${ic('trend')}${x}</button>`).join('') +
      `</div>`;
    if (S.recommended.length) {
      results = S.recommended;
      S.cur = 0;
      h += `<div class="sd-sec">Recommended for you</div>` + results.map(rowHtml).join('');
    }
    h += `<div class="sd-sec">Browse by type</div><div class="sd-browse">` +
      ['pyq', 'notes', 'prac', 'lab', 'qb'].map(k => `<button type="button" class="sd-bt" data-t="${k}"><span class="sd-ico ty-${k}">${ic(k)}</span><span>${TL[k]}<small>Tap to filter</small></span></button>`).join('') +
      `</div>`;
    $('sdBody').innerHTML = h;
  }

  function renderResults(items) {
    let filtered = items;
    if (S.sems.length > 1) filtered = filtered.filter(r => !r.semester || S.sems.includes(Number(r.semester)));
    if (S.price === 'free') filtered = filtered.filter(r => !(r.is_paid && parseFloat(r.price) > 0));
    else if (S.price === 'paid') filtered = filtered.filter(r => Boolean(r.is_paid && parseFloat(r.price) > 0));

    results = filtered;
    renderedQuery = S.q.trim();
    if (S.cur >= results.length) S.cur = 0;
    $('sdCnt').textContent = `${results.length} ${results.length === 1 ? 'result' : 'results'}`;

    if (!results.length) {
      $('sdBody').innerHTML = `<div class="sd-empty"><div class="big">${ic('search')}</div><h3>Nothing found${S.q ? ' for “' + esc(S.q) + '”' : ''}</h3><p>Try fewer words, clear a filter, or upload your own notes.</p><div style="display:flex;gap:8px;justify-content:center;flex-wrap:wrap"><button type="button" class="sd-btn" data-a="reset">Clear filters</button><a class="sd-btn primary" href="/upload" onclick="if(window.navigateTo){event.preventDefault();window.closeSearchDrawer();window.navigateTo('/upload');}">${ic('plus')}Upload material</a></div></div>`;
      return;
    }
    $('sdBody').innerHTML = results.map(rowHtml).join('');
  }

  async function fetchSearch() {
    const scopeReady = S.collegeOnly !== null;
    const scopeReq = ensureCollegeScope();
    renderChrome();
    const hasFilters = S.ty !== 'all' || S.sems.length > 0 || S.price !== 'any';
    if (!S.q.trim() && !hasFilters) {
      if (abortCtrl) abortCtrl.abort();
      renderHome();
      if (!scopeReady) {
        scopeReq.then(() => {
          if (!S.q.trim() && S.ty === 'all' && !S.sems.length && S.price === 'any' && $('abhiSearchDrawer').classList.contains('open')) {
            renderChrome();
            renderHome();
          }
        });
      }
      return;
    }

    $('sdBody').innerHTML = '<div class="sd-sk"></div><div class="sd-sk"></div><div class="sd-sk"></div>';
    if (!scopeReady) {
      await Promise.race([scopeReq, new Promise(r => setTimeout(r, 250))]);
      renderChrome();
    }
    if (abortCtrl) abortCtrl.abort();
    abortCtrl = new AbortController();
    const requestQuery = S.q;
    const requestController = abortCtrl;

    const params = new URLSearchParams();
    if (S.q.trim()) params.set('q', S.q.trim());
    const tyEntry = TY.find(t => t[0] === S.ty);
    if (tyEntry && tyEntry[3]) params.set('type', tyEntry[3]);
    if (S.sems.length === 1) params.set('sem', String(S.sems[0]));
    if (S.sort === 'new') params.set('sort', 'newest');
    if (S.collegeOnly && S.userCollege.id) params.set('college_id', S.userCollege.id);

    try {
      const res = await fetch(`/api/v2/search?${params.toString()}`, { signal: abortCtrl.signal });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      const data = await res.json();
      if (requestController.signal.aborted || requestQuery !== S.q) return;
      renderResults(data.results || []);
    } catch (err) {
      if (err.name === 'AbortError') return;
      $('sdBody').innerHTML = `<div class="sd-empty"><h3>Connection issue</h3><p>Check your internet and try again.</p><button type="button" class="sd-btn primary" data-a="retry">Retry</button></div>`;
    }
  }

  function scheduleSearch() {
    renderChrome();
    clearTimeout(debounceTm);
    debounceTm = setTimeout(fetchSearch, 180);
  }

  function renderSheet() {
    const colLabel = S.userCollege.abbr ? `${esc(S.userCollege.abbr)} only` : 'My college only';
    const colNote = !S.userCollege.id
      ? 'Sign in and set your college to filter by campus.'
      : (!S.userCollege.hasFiles ? 'No files uploaded for your college yet (off by default).' : 'On by default because your college has files.');
    $('sdFilterSheet').innerHTML = `<div class="sd-head"><h2>Filters</h2><button type="button" class="sd-x" data-a="sclose" aria-label="Close filters">${ic('x')}</button></div>
      <div class="sb">
        <h4>College</h4>
        <div class="sd-seg"><button type="button" data-col="mine" aria-pressed="${Boolean(S.collegeOnly)}" ${S.userCollege.id ? '' : 'disabled'}>${colLabel}</button><button type="button" data-col="all" aria-pressed="${!S.collegeOnly}">All colleges</button></div>
        <p style="margin:6px 2px 0;font-size:12px;color:var(--sd-mute)">${colNote}</p>
        <h4>Semester</h4>
        <div class="sd-sems">${[1, 2, 3, 4, 5, 6, 7, 8].map(s => `<button type="button" data-sm="${s}" aria-pressed="${S.sems.includes(s)}">${s}</button>`).join('')}</div>
        <h4>Price</h4>
        <div class="sd-seg">${[['any', 'Any'], ['free', 'Free'], ['paid', 'Paid']].map(x => `<button type="button" data-pr="${x[0]}" aria-pressed="${S.price === x[0]}">${x[1]}</button>`).join('')}</div>
        <h4>Sort by</h4>
        <div class="sd-seg">${[['rel', 'Best match'], ['new', 'Newest']].map(x => `<button type="button" data-so="${x[0]}" aria-pressed="${S.sort === x[0]}">${x[1]}</button>`).join('')}</div>
      </div>
      <div class="sd-sfoot"><button type="button" class="sd-btn" data-a="reset">Reset</button><button type="button" class="sd-btn primary" data-a="sclose">Apply filters</button></div>`;
  }

  function setActive(i) {
    if (!results.length) return;
    S.cur = (i + results.length) % results.length;
    document.querySelectorAll('#sdBody .sd-res').forEach((e, k) => e.setAttribute('aria-selected', k === S.cur));
    const el = $('sd-r-' + S.cur);
    if (el) { el.scrollIntoView({ block: 'nearest' }); $('sdQuery').setAttribute('aria-activedescendant', 'sd-r-' + S.cur); }
  }

  window.openSearchDrawer = function (query, opts) {
    const drw = $('abhiSearchDrawer'), bd = $('searchDrawerBackdrop');
    if (typeof query === 'string' && query.trim()) {
      S.q = query.trim();
      $('sdQuery').value = S.q;
    }
    if (opts && opts.type) S.ty = mapTypeKey(opts.type);
    drw.classList.add('open');
    bd.classList.add('open');
    document.body.style.overflow = 'hidden';
    fetchSearch();
    setTimeout(() => $('sdQuery').focus(), 60);
  };

  window.closeSearchDrawer = function () {
    $('abhiSearchDrawer').classList.remove('open');
    $('searchDrawerBackdrop').classList.remove('open');
    $('sdFilterSheet').classList.remove('on');
    document.body.style.overflow = '';
    window.dispatchEvent(new Event('abhihub:search-closed'));
  };

  window.toggleSearchDrawer = function (query) {
    if ($('abhiSearchDrawer').classList.contains('open')) window.closeSearchDrawer();
    else window.openSearchDrawer(query);
  };

  $('sdQuery').addEventListener('input', e => { S.q = e.target.value; S.cur = 0; scheduleSearch(); });
  $('sdCloseBtn').onclick = window.closeSearchDrawer;
  $('sdClrBtn').onclick = () => { S.q = ''; $('sdQuery').value = ''; S.cur = 0; fetchSearch(); $('sdQuery').focus(); };
  $('sdFilterBtn').onclick = async () => { await ensureCollegeScope(); renderSheet(); $('sdFilterSheet').classList.add('on'); };

  document.addEventListener('keydown', e => {
    const on = $('abhiSearchDrawer').classList.contains('open');
    if (!on) {
      if (e.key === '/' && !/input|textarea|select/i.test(e.target.tagName) && !e.target.isContentEditable) {
        e.preventDefault();
        window.openSearchDrawer();
      }
      return;
    }
    if (e.key === 'Escape') {
      if ($('sdFilterSheet').classList.contains('on')) $('sdFilterSheet').classList.remove('on');
      else if (S.q) $('sdClrBtn').click();
      else window.closeSearchDrawer();
    } else if (e.key === 'ArrowDown' && results.length) {
      e.preventDefault(); setActive(S.cur + 1);
    } else if (e.key === 'ArrowUp' && results.length) {
      e.preventDefault(); setActive(S.cur - 1);
    } else if (e.key === 'Enter' && e.target.id === 'sdQuery' && results.length) {
      e.preventDefault(); openDoc(results[S.cur]);
    }
  });

  $('abhiSearchDrawer').addEventListener('click', e => {
    const b = e.target.closest('button');
    if (!b) return;
    const d = b.dataset;
    if (d.idx !== undefined) { openDoc(results[+d.idx]); return; }
    if (d.t !== undefined) { S.ty = d.t; S.cur = 0; fetchSearch(); return; }
    if (d.s !== undefined) {
      const v = d.s, m = v.match(/^Sem (\d) PYQ$/);
      if (m) { S.sems = [+m[1]]; S.ty = 'pyq'; S.q = ''; }
      else if (v === 'Free notes') { S.price = 'free'; S.ty = 'notes'; S.q = ''; }
      else { S.q = v; }
      $('sdQuery').value = S.q; S.cur = 0; fetchSearch(); return;
    }
    if (d.rm !== undefined) {
      const arr = getRecents(); arr.splice(+d.rm, 1);
      try { localStorage.setItem(RECENTS_KEY, JSON.stringify(arr)); } catch {}
      renderHome(); return;
    }
    if (d.a === 'clearr') { try { localStorage.removeItem(RECENTS_KEY); } catch {} renderHome(); return; }
    if (d.a === 'reset') { S.sems = []; S.price = 'any'; S.sort = 'rel'; S.ty = 'all'; S.collegeOnly = false; fetchSearch(); if ($('sdFilterSheet').classList.contains('on')) renderSheet(); return; }
    if (d.a === 'sclose') { $('sdFilterSheet').classList.remove('on'); fetchSearch(); return; }
    if (d.a === 'retry') { fetchSearch(); return; }
    if (d.rc !== undefined) { S.collegeOnly = false; fetchSearch(); return; }
    if (d.rs !== undefined) { S.sems = S.sems.filter(x => x !== +d.rs); fetchSearch(); return; }
    if (d.rp !== undefined) { S.price = 'any'; fetchSearch(); return; }
    if (d.col) { S.collegeOnly = d.col === 'mine' && Boolean(S.userCollege.id); S.cur = 0; renderSheet(); return; }
    if (d.sm !== undefined) {
      const s = +d.sm, i = S.sems.indexOf(s);
      if (i > -1) S.sems.splice(i, 1); else S.sems.push(s);
      S.cur = 0; renderSheet(); return;
    }
    if (d.pr) { S.price = d.pr; S.cur = 0; renderSheet(); return; }
    if (d.so) { S.sort = d.so; S.cur = 0; renderSheet(); return; }
  });

  document.addEventListener('click', e => {
    if (e.target.closest('#headerSearchBtn, [data-action="openSearch"]')) {
      e.preventDefault();
      window.openSearchDrawer();
    }
  });

  document.addEventListener('DOMContentLoaded', () => {
    const p = new URLSearchParams(location.search);
    if (p.get('q') || p.get('open_search') === '1') window.openSearchDrawer(p.get('q') || '');
    else if (typeof requestIdleCallback === 'function') requestIdleCallback(() => ensureCollegeScope(), { timeout: 1500 });
    else setTimeout(ensureCollegeScope, 400);
  });
})();
