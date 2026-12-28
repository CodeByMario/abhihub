/* Turns a Tarika reply into designed blocks. Model text only ever reaches the page as text nodes. */
(function () {
  const KATEX = 'https://cdn.jsdelivr.net/npm/katex@0.16.47/dist/katex.min';
  const MERMAID = 'https://cdn.jsdelivr.net/npm/mermaid@11.16.1/dist/mermaid.min.js';
  // Images from anywhere else are offered as a link, so a reply cannot make the browser call a stranger.
  const IMAGE_HOSTS = ['.cloudinary.com', '.googleapis.com', '.supabase.co', '.firebasestorage.app', '.appspot.com'];
  const CALLOUTS = {
    TIP: '💡 Tip', EXAM: '🎯 Exam focus', WARNING: '⚠️ Watch out',
    DEFINITION: '📘 Definition', EXAMPLE: '✏️ Example', NOTE: '📝 Note'
  };
  const loading = {};

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function loadScript(src) {
    loading[src] = loading[src] || new Promise((resolve, reject) => {
      const s = document.createElement('script');
      s.src = src;
      s.onload = resolve;
      s.onerror = () => { delete loading[src]; s.remove(); reject(new Error('load failed')); };
      document.head.appendChild(s);
    });
    return loading[src];
  }

  // ── Equations ─────────────────────────────────────────────
  function math(tex, display) {
    const node = el(display ? 'div' : 'span', display ? 'tk-equation' : 'tk-math', tex);
    if (!document.querySelector('link[data-tk-katex]')) {
      const link = el('link');
      link.rel = 'stylesheet';
      link.href = KATEX + '.css';
      link.dataset.tkKatex = '1';
      document.head.appendChild(link);
    }
    loadScript(KATEX + '.js')
      .then(() => window.katex.render(tex, node, { displayMode: display, throwOnError: false, trust: false }))
      .catch(() => {});  // the source stays readable
    return node;
  }

  // ── Inline text ───────────────────────────────────────────
  const INLINE = /(`[^`\n]+`)|(\$\$[^$]+\$\$)|(\\\([\s\S]+?\\\))|(\$(?![\s$])(?:\\.|[^$\\\n])*?[^\s\\$]\$(?!\d))|(!\[[^\]\n]*\]\([^)\s]+\))|(\[[^\]\n]+\]\([^)\s]+\))|(\*\*[^\n]+?\*\*)|(\*(?![\s*])[^*\n]+?\*)/;

  function safeUrl(url) {
    try {
      const u = new URL(url, location.origin);
      return u.protocol === 'https:' || u.origin === location.origin ? u : null;
    } catch (e) { return null; }
  }

  function link(label, url) {
    const u = safeUrl(url);
    if (!u) return document.createTextNode(label);
    const a = el('a', 'tk-link', label);
    a.href = u.href;
    if (u.origin !== location.origin) { a.target = '_blank'; a.rel = 'noopener noreferrer'; }
    return a;
  }

  function image(alt, url) {
    const u = safeUrl(url);
    if (!u) return document.createTextNode(alt);
    const trusted = u.origin === location.origin
      ? !u.pathname.startsWith('/api/')
      : IMAGE_HOSTS.some(h => u.hostname.endsWith(h));
    if (!trusted) return link(`🖼️ ${alt || 'Image'} (opens ${u.hostname})`, u.href);
    const figure = el('span', 'tk-figure');
    const img = el('img');
    img.src = u.href;
    img.alt = alt;
    img.loading = 'lazy';
    img.onclick = () => window.open(u.href, '_blank', 'noopener');
    figure.append(img);
    if (alt) figure.append(el('span', 'tk-caption', alt));
    return figure;
  }

  function inline(parent, text) {
    let rest = text;
    while (rest) {
      const m = INLINE.exec(rest);
      if (!m) break;
      if (m.index) parent.append(rest.slice(0, m.index));
      const t = m[0];
      if (m[1]) parent.append(el('code', 'tk-code-inline', t.slice(1, -1)));
      else if (m[2]) parent.append(math(t.slice(2, -2), true));
      else if (m[3]) parent.append(math(t.slice(2, -2), false));
      else if (m[4]) parent.append(math(t.slice(1, -1), false));
      else if (m[5]) parent.append(image(t.slice(2, t.indexOf('](')), t.slice(t.indexOf('](') + 2, -1)));
      else if (m[6]) parent.append(link(t.slice(1, t.indexOf('](')), t.slice(t.indexOf('](') + 2, -1)));
      else {
        const strong = !!m[7];
        const node = el(strong ? 'strong' : 'em');
        inline(node, t.slice(strong ? 2 : 1, strong ? -2 : -1));
        parent.append(node);
      }
      rest = rest.slice(m.index + t.length);
    }
    if (rest) parent.append(rest);
    return parent;
  }

  // ── Cards ─────────────────────────────────────────────────
  function card(kind, title) {
    const box = el('div', 'tk-card tk-' + kind);
    const head = el('div', 'tk-card-head');
    head.append(el('span', '', title));
    box.append(head);
    return box;
  }

  function copyButton(text) {
    const b = el('button', 'tk-copy', 'Copy');
    b.type = 'button';
    b.onclick = () => navigator.clipboard.writeText(text)
      .then(() => { b.textContent = 'Copied'; setTimeout(() => { b.textContent = 'Copy'; }, 1500); })
      .catch(() => { b.textContent = 'Copy failed'; });
    return b;
  }

  function codeCard(language, source) {
    const box = card('code', language || 'code');
    box.firstChild.append(copyButton(source));
    const pre = el('pre');
    pre.append(el('code', '', source));
    box.append(pre);
    return box;
  }

  function outputCard(source) {
    // Nothing runs the code, so say the output is what it should print.
    const box = card('output', '▶ Expected output');
    box.append(el('pre', '', source));
    return box;
  }

  function diagramCard(source) {
    const flow = /^\s*(flowchart|graph)\b/.test(source);
    const box = card('diagram', flow ? '🔀 Flowchart' : '🧩 Diagram');
    const view = el('div', 'tk-diagram-view');
    view.append(el('pre', '', source));
    box.append(view);
    loadScript(MERMAID).then(async () => {
      window.mermaid.initialize({
        startOnLoad: false, securityLevel: 'strict', suppressErrorRendering: true,
        theme: document.documentElement.dataset.theme === 'dark' ? 'dark' : 'neutral'
      });
      const id = 'tk-m-' + Math.random().toString(36).slice(2);
      const { svg } = await window.mermaid.render(id, source);
      view.innerHTML = svg;  // sanitised by mermaid's strict mode
    }).catch(() => box.firstChild.append(el('span', 'tk-muted', 'Could not draw this one')));
    return box;
  }

  function svg(tag, attrs, text) {
    const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const k in attrs) node.setAttribute(k, attrs[k]);
    if (text !== undefined) node.textContent = text;
    return node;
  }

  // {"type":"bar"|"line","title":"","labels":[..],"values":[..],"unit":""}
  function chartCard(source) {
    let data;
    try { data = JSON.parse(source); } catch (e) { return codeCard('chart data', source); }
    const { labels, values } = data || {};
    if (!Array.isArray(labels) || !Array.isArray(values) || !labels.length || labels.length > 30 ||
        labels.length !== values.length || !values.every(Number.isFinite)) return codeCard('chart data', source);
    const box = card('chart', '📊 ' + (data.title || 'Graph'));
    const W = 320, H = 180, TOP = 18, BOTTOM = 26;
    const max = Math.max(0, ...values), min = Math.min(0, ...values), span = max - min || 1;
    const y = v => TOP + (max - v) / span * (H - TOP - BOTTOM);
    const step = W / values.length, x = i => step * i + step / 2;
    const chart = svg('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img',
      'aria-label': labels.map((l, i) => `${l}: ${values[i]}`).join(', ') });
    chart.append(svg('line', { x1: 0, x2: W, y1: y(0), y2: y(0), class: 'tk-axis' }));
    if (data.type === 'line') {
      chart.append(svg('polyline', { class: 'tk-line', points: values.map((v, i) => `${x(i)},${y(v)}`).join(' ') }));
    }
    values.forEach((v, i) => {
      if (data.type === 'line') chart.append(svg('circle', { cx: x(i), cy: y(v), r: 3, class: 'tk-bar' }));
      else chart.append(svg('rect', { x: x(i) - step * 0.3, width: step * 0.6, rx: 3, class: 'tk-bar',
        y: Math.min(y(v), y(0)), height: Math.abs(y(v) - y(0)) }));
      if (values.length <= 12) {
        chart.append(svg('text', { x: x(i), y: Math.min(y(v), y(0)) - 5, class: 'tk-value' }, String(v)));
        const label = String(labels[i]);
        chart.append(svg('text', { x: x(i), y: H - 8, class: 'tk-label' },
          label.length > 9 ? label.slice(0, 8) + '…' : label));
      }
    });
    box.append(chart);
    if (data.unit) box.append(el('div', 'tk-caption', data.unit));
    return box;
  }

  function tableCard(rows) {
    const cells = row => row.trim().replace(/^\||\|$/g, '').split(/(?<!\\)\|/).map(c => c.trim().replace(/\\\|/g, '|'));
    const wrap = el('div', 'tk-table');
    const table = el('table');
    rows.forEach((row, r) => {
      if (r === 1) return;  // the |---| line
      const tr = el('tr');
      cells(row).forEach(c => tr.append(inline(el(r === 0 ? 'th' : 'td'), c)));
      table.append(tr);
    });
    wrap.append(table);
    return wrap;
  }

  // ── Blocks ────────────────────────────────────────────────
  const FENCE = /^\s*```\s*([\w+#.-]*)\s*$/;
  const ITEM = /^(\s*)([-*•]|\d+[.)])\s+(.*)$/;
  const TABLE_RULE = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;

  function listBlock(lines, start, into) {
    const stack = [];
    let i = start;
    for (; i < lines.length; i++) {
      const m = ITEM.exec(lines[i]);
      if (!m) break;
      const indent = m[1].length, ordered = /\d/.test(m[2]);
      while (stack.length && indent < stack[stack.length - 1].indent) stack.pop();
      let top = stack[stack.length - 1];
      if (!top || indent > top.indent || (indent === top.indent && ordered !== top.ordered)) {
        if (top && indent === top.indent) stack.pop();
        const list = el(ordered ? 'ol' : 'ul', ordered ? 'tk-steps' : 'tk-list');
        if (ordered) list.start = parseInt(m[2], 10);
        const parent = stack[stack.length - 1];
        (parent ? parent.list.lastChild : into).append(list);
        top = { indent, ordered, list };
        stack.push(top);
      }
      top.list.append(inline(el('li'), m[3]));
    }
    return i;
  }

  function blocks(text, into) {
    const lines = text.split('\n');
    for (let i = 0; i < lines.length;) {
      const line = lines[i];
      let m;
      if (!line.trim()) { i++; continue; }

      if ((m = FENCE.exec(line))) {
        const language = m[1].toLowerCase();
        const body = [];
        if (language === 'notes') {
          // A note may hold its own code fences; it ends at the first bare ``` outside them.
          let inner = false;
          for (i++; i < lines.length; i++) {
            const f = FENCE.exec(lines[i]);
            if (f && !inner && !f[1]) break;
            if (f) inner = !inner;
            body.push(lines[i]);
          }
        } else {
          for (i++; i < lines.length && !/^\s*```\s*$/.test(lines[i]); i++) body.push(lines[i]);
        }
        i++;
        const source = body.join('\n');
        if (language === 'notes') {
          const box = card('notes', '🗒️ Short notes');
          box.firstChild.append(copyButton(source));
          blocks(source, box);
          into.append(box);
        } else if (language === 'mermaid') into.append(diagramCard(source));
        else if (language === 'chart') into.append(chartCard(source));
        else if (language === 'output') into.append(outputCard(source));
        else if (language === 'math' || language === 'latex') into.append(math(source, true));
        else into.append(codeCard(language, source));
      } else if (/^\s*(\$\$|\\\[)/.test(line)) {
        const close = line.trim().startsWith('$$') ? '$$' : '\\]';
        let body = line.trim().slice(2);
        while (!body.includes(close) && i + 1 < lines.length) body += '\n' + lines[++i];
        const end = body.indexOf(close);
        into.append(math((end < 0 ? body : body.slice(0, end)).trim(), true));
        if (end >= 0 && body.slice(end + 2).trim()) into.append(inline(el('p'), body.slice(end + 2).trim()));
        i++;
      } else if (line.includes('|') && i + 1 < lines.length && TABLE_RULE.test(lines[i + 1])) {
        const rows = [];
        while (i < lines.length && lines[i].includes('|')) rows.push(lines[i++]);
        into.append(tableCard(rows));
      } else if ((m = /^(#{1,4})\s+(.*)$/.exec(line))) {
        into.append(inline(el('div', 'tk-heading tk-h' + m[1].length), m[2]));
        i++;
      } else if (/^\s*([-*_])\1{2,}\s*$/.test(line)) {
        into.append(el('hr'));
        i++;
      } else if (/^\s*>/.test(line)) {
        const quoted = [];
        while (i < lines.length && /^\s*>/.test(lines[i])) quoted.push(lines[i++].replace(/^\s*>\s?/, ''));
        const tag = /^\[!(\w+)\]\s*(.*)$/.exec(quoted[0] || '');
        const kind = tag && tag[1].toUpperCase();
        let box;
        if (CALLOUTS[kind]) {
          box = card('callout tk-callout-' + kind.toLowerCase(), CALLOUTS[kind]);
          quoted[0] = tag[2];
        } else {
          box = el('blockquote');
        }
        blocks(quoted.join('\n'), box);
        into.append(box);
      } else if (ITEM.test(line)) {
        i = listBlock(lines, i, into);
      } else {
        const p = el('p');
        inline(p, line);
        for (i++; i < lines.length && lines[i].trim() && !FENCE.test(lines[i]) && !ITEM.test(lines[i]) &&
             !/^\s*(>|#{1,4}\s|\$\$|\\\[|\|)/.test(lines[i]); i++) {
          p.append(el('br'));
          inline(p, lines[i]);
        }
        into.append(p);
      }
    }
    return into;
  }

  window.renderTarikaReply = function (raw) {
    const root = el('div', 'tk');
    let text = String(raw || '').replace(/\r\n?/g, '\n');
    text = text.replace(/<think>([\s\S]*?)(<\/think>|$)/gi, (_, thought) => {
      if (thought.trim()) {
        const details = el('details', 'tk-think');
        details.append(el('summary', '', 'Reasoning'), el('div', '', thought.trim()));
        root.append(details);
      }
      return '';
    });
    return blocks(text, root);
  };
})();
