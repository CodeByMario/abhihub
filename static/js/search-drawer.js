(() => {
  if (window.self !== window.top) {
    window.openSearchDrawer = (q, opts) => window.parent.postMessage({ type: 'SEARCH_OPEN', query: q || '', opts: opts || null }, '*');
    window.closeSearchDrawer = () => window.parent.postMessage({ type: 'SEARCH_CLOSE' }, '*');
    return;
  }

  const $ = id => document.getElementById(id);
  const RECENTS_KEY = 'abhihub_recent_searches_v1';
  const TY = [
    ['all', 'All', 'search', ''],
    ['pyq', 'PYQ', 'pyq', 'papers'],
    ['notes', 'Notes', 'notes', 'notes'],
    ['prac', 'Practical', 'prac', 'practical'],
    ['lab', 'Lab Manual', 'lab', 'lab'],
    ['qb', 'Question Bank', 'qb', 'question_bank']
  ];
  const TL = { pyq: 'Past papers', notes: 'Notes', prac: 'Practicals', lab: 'Lab manuals', qb: 'Question banks' };

  const S = { q: '', ty: 'all', sems: [], price: 'any', sort: 'rel', cur: 0 };
  let results = [], abortCtrl = null, debounceTm = null, renderedQuery = null;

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
    window.dispatchEvent(new CustomEvent('abhihub:document-opening', { detail: { url } }));
    window.closeSearchDrawer();
    if (typeof window.navigateTo === 'function') window.navigateTo(url);
    else if (window.parent && typeof window.parent.navigateTo === 'function') window.parent.navigateTo(url);
    else window.location.href = url;
  }

  function rowHtml(r, i) {
    const ty = mapTypeKey(r.type || r.document_category);
    const title = (r['file-name'] || r.title || r.subject || 'Document').trim();
    const subj = r.subject || r.subject_name || '';
    const code = (r.subject_code || r.code || '').split(/[,;|/]+/)[0].trim();
    const author = r.author && r.author !== 'Anonymous' ? `By ${r.author}` : '';
    const dateStr = r.date || (r.year ? String(r.year) : '');
    const price = r.is_paid && parseFloat(r.price) > 0 ? Math.round(parseFloat(r.price)) : 0;
    const sem = r.semester ? `Sem ${r.semester}` : '';
    const exam = r.exam_type || '';
    const ai = (r.has_ocr || r.ocr_text) ? '✦ AI' : '';
    return `<button type="button" class="sd-res" role="option" id="sd-r-${i}" data-idx="${i}" aria-selected="${i === S.cur}">
      <span class="sd-ico ty-${ty}">${ic(ty)}</span>
      <span class="sd-tx">
        <span class="sd-t">${hl(title)}</span>
        <span class="sd-m">${hl([subj, code].filter(Boolean).join(' · ') || TL[ty])}</span>
        ${(author || dateStr) ? `<span class="sd-m">${hl([author, dateStr].filter(Boolean).join(' · '))}</span>` : ''}
        ${(sem || exam || ai) ? `<span class="sd-tg">${sem ? `<i>${esc(sem)}</i>` : ''}${exam ? `<i>${esc(exam)}</i>` : ''}${ai ? `<i style="background:rgba(99,102,241,0.14);color:#4f46e5;">${ai}</i>` : ''}</span>` : ''}
      </span>
      <span class="sd-end"><span class="sd-pr ${price ? 'paid' : 'free'}">${price ? '₹' + price : 'Free'}</span>${ic('chev')}</span>
    </button>`;
  }

  function renderChrome() {
    $('sdTabs').innerHTML = TY.map(t => `<button type="button" class="sd-tab" data-t="${t[0]}" aria-pressed="${S.ty === t[0]}">${t[1]}</button>`).join('');
    const nf = S.sems.length + (S.price !== 'any' ? 1 : 0);
    const fb = $('sdFilterBadge');
    fb.textContent = nf;
    fb.className = nf ? 'on' : '';
    $('sdActiveChips').innerHTML =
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
    renderChrome();
    const hasFilters = S.ty !== 'all' || S.sems.length > 0 || S.price !== 'any';
    if (!S.q.trim() && !hasFilters) {
      if (abortCtrl) abortCtrl.abort();
      renderHome();
      return;
    }

    $('sdBody').innerHTML = '<div class="sd-sk"></div><div class="sd-sk"></div><div class="sd-sk"></div>';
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
    $('sdFilterSheet').innerHTML = `<div class="sd-head"><h2>Filters</h2><button type="button" class="sd-x" data-a="sclose" aria-label="Close filters">${ic('x')}</button></div>
      <div class="sb">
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
  $('sdFilterBtn').onclick = () => { renderSheet(); $('sdFilterSheet').classList.add('on'); };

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
    if (d.a === 'reset') { S.sems = []; S.price = 'any'; S.sort = 'rel'; S.ty = 'all'; fetchSearch(); if ($('sdFilterSheet').classList.contains('on')) renderSheet(); return; }
    if (d.a === 'sclose') { $('sdFilterSheet').classList.remove('on'); fetchSearch(); return; }
    if (d.a === 'retry') { fetchSearch(); return; }
    if (d.rs !== undefined) { S.sems = S.sems.filter(x => x !== +d.rs); fetchSearch(); return; }
    if (d.rp !== undefined) { S.price = 'any'; fetchSearch(); return; }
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
  });
})();
