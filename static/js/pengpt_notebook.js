/**
 * Browser PenGPT ONNX + Human Notebook SVG/PDF Engine
 * - Caches ONNX models in IndexedDB (`pengpt-onnx-cache`)
 * - Renders authentic human-style ruled spiral notebook pages with per-word
 *   handwriting variation, pen pressure/slant jitter, highlighter accents,
 *   and context-aware hand-drawn diagrams.
 * - Exports multi-page PDF via jsPDF + svg2pdf.js
 */
(function (global) {
    'use strict';

    const DB_NAME = 'pengpt-pyodide-cache';
    const STORE_NAME = 'models';
    const MODEL_BASE = '/static/models/pengpt';
    const MODEL_FILES = ['pen.py', 'hand.npz'];
    const HAND_FONTS = ["'Caveat', cursive", "'Kalam', cursive"];

    function openModelDb() {
        return new Promise((resolve, reject) => {
            const req = indexedDB.open(DB_NAME, 1);
            req.onupgradeneeded = () => {
                if (!req.result.objectStoreNames.contains(STORE_NAME)) {
                    req.result.createObjectStore(STORE_NAME);
                }
            };
            req.onsuccess = () => resolve(req.result);
            req.onerror = () => reject(req.error);
        });
    }

    async function idbGet(key) {
        const db = await openModelDb();
        return new Promise((resolve, reject) => {
            const tx = db.transaction(STORE_NAME, 'readonly');
            const req = tx.objectStore(STORE_NAME).get(key);
            req.onsuccess = () => resolve(req.result || null);
            req.onerror = () => reject(req.error);
        });
    }

    async function idbPut(key, value) {
        const db = await openModelDb();
        return new Promise((resolve, reject) => {
            const tx = db.transaction(STORE_NAME, 'readwrite');
            const req = tx.objectStore(STORE_NAME).put(value, key);
            req.onsuccess = () => resolve(true);
            req.onerror = () => reject(req.error);
        });
    }

    async function idbClear() {
        const db = await openModelDb();
        return new Promise((resolve, reject) => {
            const tx = db.transaction(STORE_NAME, 'readwrite');
            const req = tx.objectStore(STORE_NAME).clear();
            req.onsuccess = () => resolve(true);
            req.onerror = () => reject(req.error);
        });
    }

    let handReady = false;

    async function getCacheStatus() {
        const cached = [];
        for (const name of MODEL_FILES) {
            const buf = await idbGet(name);
            if (buf) cached.push(name);
        }
        return {
            cached,
            total: MODEL_FILES.length,
            ready: handReady || cached.length === MODEL_FILES.length,
            runtimeLoaded: handReady,
        };
    }

    async function downloadAndCacheModels(onProgress, csrfToken = '') {
        if (onProgress) onProgress('Preparing PenGPT hand.npz (~5.8 MB)...');
        const prep = await fetch('/api/admin/notes-studio/pengpt/ensure-hand', {
            method: 'POST',
            headers: { 'X-CSRFToken': csrfToken },
        });
        const data = await prep.json().catch(() => ({}));
        if (!prep.ok || !data.success) {
            throw new Error(data.message || 'Could not initialize hand.npz');
        }
        await idbPut('hand_ready', 1);
        handReady = true;
        return { loaded: MODEL_FILES, missingOnServer: [] };
    }

    function hashJitter(seed, amp) {
        let h = 2166136261;
        for (let i = 0; i < seed.length; i++) {
            h ^= seed.charCodeAt(i);
            h = Math.imul(h, 16777619);
        }
        return (((h >>> 0) % 1000) / 1000 - 0.5) * 2 * amp;
    }

    function parseMarkdownToBlocks(md) {
        const lines = String(md || '').replace(/\r\n/g, '\n').split('\n');
        const blocks = [];
        let inCode = false;

        for (const raw of lines) {
            const line = raw.trimEnd();
            if (line.trim().startsWith('```')) {
                inCode = !inCode;
                continue;
            }
            const diagMatch = line.trim().match(/^\[diagram:\s*(.+?)\]$/i);
            if (diagMatch) {
                blocks.push({ type: 'diagram', text: diagMatch[1].trim() });
                continue;
            }
            if (!line.trim()) {
                blocks.push({ type: 'spacer', text: '' });
                continue;
            }
            if (inCode) {
                blocks.push({ type: 'code', text: line });
                continue;
            }
            if (line.startsWith('### ')) {
                blocks.push({ type: 'h3', text: line.slice(4).trim() });
            } else if (line.startsWith('## ') || /^\s*⇒\s*/.test(line)) {
                blocks.push({ type: 'h2', text: line.replace(/^\s*(?:##|⇒)\s*/, '').trim() });
            } else if (line.startsWith('# ')) {
                blocks.push({ type: 'h1', text: line.slice(2).trim() });
            } else if (/^\s*(?:→|>)\s+/.test(line)) {
                blocks.push({ type: 'h3', text: line.replace(/^\s*(?:→|>)\s+/, '').trim() });
            } else if (/^\s*[-*•·]\s*/.test(line)) {
                const cleaned = line.replace(/^\s*[-*•·]+\s*/, '').replace(/\*\*/g, '').trim();
                if (cleaned) blocks.push({ type: 'bullet', text: cleaned });
            } else if (/^\s*\d+\.\s+/.test(line)) {
                blocks.push({ type: 'bullet', text: line.trim().replace(/\*\*/g, '') });
            } else {
                blocks.push({ type: 'text', text: line.replace(/\*\*/g, '').replace(/`/g, '') });
            }
        }
        return blocks;
    }

    function wrapText(text, maxChars) {
        const words = String(text || '').split(/\s+/);
        const lines = [];
        let cur = '';
        for (const w of words) {
            if ((cur + ' ' + w).trim().length > maxChars) {
                if (cur) lines.push(cur);
                cur = w;
            } else {
                cur = (cur + ' ' + w).trim();
            }
        }
        if (cur) lines.push(cur);
        return lines.length ? lines : [''];
    }

    function escapeXml(s) {
        return String(s || '').replace(/[<>&'"]/g, c => ({
            '<': '&lt;', '>': '&gt;', '&': '&amp;', "'": '&apos;', '"': '&quot;'
        }[c]));
    }

    // Draw a human-sketched line between (x1,y1) and (x2,y2)
    function sketchLine(x1, y1, x2, y2, seed, color, width = 1.5) {
        const mx = (x1 + x2) / 2 + hashJitter(seed + 'mx', 2.2);
        const my = (y1 + y2) / 2 + hashJitter(seed + 'my', 2.2);
        return `<path d="M ${x1.toFixed(1)} ${y1.toFixed(1)} Q ${mx.toFixed(1)} ${my.toFixed(1)} ${x2.toFixed(1)} ${y2.toFixed(1)}" fill="none" stroke="${color}" stroke-width="${width}" stroke-linecap="round"/>`;
    }

    function buildRoughRectPath(x, y, w, h, seed) {
        const j1 = hashJitter(seed + '1', 2.3);
        const j2 = hashJitter(seed + '2', 2.3);
        const j3 = hashJitter(seed + '3', 2.3);
        const j4 = hashJitter(seed + '4', 2.3);
        return `M ${(x + j1).toFixed(1)} ${(y + j2).toFixed(1)} Q ${(x + w / 2).toFixed(1)} ${(y - j3).toFixed(1)} ${(x + w + j2).toFixed(1)} ${(y + j1).toFixed(1)} `
             + `Q ${(x + w + j4).toFixed(1)} ${(y + h / 2).toFixed(1)} ${(x + w - j1).toFixed(1)} ${(y + h + j3).toFixed(1)} `
             + `Q ${(x + w / 2).toFixed(1)} ${(y + h + j2).toFixed(1)} ${(x - j3).toFixed(1)} ${(y + h - j1).toFixed(1)} Z`;
    }

    function sketchArrow(x1, y1, x2, y2, seed, color) {
        const angle = Math.atan2(y2 - y1, x2 - x1);
        const ah = 7;
        const ax1 = x2 - ah * Math.cos(angle - 0.45);
        const ay1 = y2 - ah * Math.sin(angle - 0.45);
        const ax2 = x2 - ah * Math.cos(angle + 0.45);
        const ay2 = y2 - ah * Math.sin(angle + 0.45);
        return sketchLine(x1, y1, x2, y2, seed, color, 1.5)
             + `<path d="M ${ax1.toFixed(1)} ${ay1.toFixed(1)} L ${x2.toFixed(1)} ${y2.toFixed(1)} L ${ax2.toFixed(1)} ${ay2.toFixed(1)}" fill="none" stroke="${color}" stroke-width="1.5" stroke-linecap="round"/>`;
    }

    // Context-aware hand-drawn diagram generator
    function renderDiagramGroup(caption, x, y, width, height, inkColor) {
        const boxW = width - 20;
        const boxH = height - 26;
        const cx = x + boxW / 2;
        const cy = y + boxH / 2;
        const low = caption.toLowerCase();
        let inner = '';

        if (/\b(triangle|hypotenuse|right\s+angle)\b/.test(low)) {
            const x1 = cx - 90, y1 = y + boxH - 22;
            const x2 = cx + 90, y2 = y1;
            const x3 = x1, y3 = y + 22;
            inner += sketchLine(x1, y1, x2, y2, caption + 'b', inkColor, 1.7);
            inner += sketchLine(x1, y1, x3, y3, caption + 'a', inkColor, 1.7);
            inner += sketchLine(x3, y3, x2, y2, caption + 'c', inkColor, 1.7);
            inner += `<path d="M ${x1} ${y1 - 14} L ${x1 + 14} ${y1 - 14} L ${x1 + 14} ${y1}" fill="none" stroke="${inkColor}" stroke-width="1.2"/>`;
            inner += `<path d="M ${x2 - 26} ${y2} A 26 26 0 0 1 ${x2 - 22} ${y2 - 14}" fill="none" stroke="#991B1B" stroke-width="1.3"/>`;
            inner += `<text x="${x1 - 16}" y="${(y1 + y3) / 2}" font-size="14" fill="${inkColor}" font-family="'Caveat', cursive">a</text>`;
            inner += `<text x="${cx}" y="${y1 + 16}" font-size="14" fill="${inkColor}" font-family="'Caveat', cursive">b</text>`;
            inner += `<text x="${cx + 12}" y="${(y1 + y3) / 2 - 8}" font-size="14" fill="${inkColor}" font-family="'Caveat', cursive">c</text>`;
            inner += `<text x="${x2 - 38}" y="${y2 - 6}" font-size="13" fill="#991B1B" font-family="'Caveat', cursive">θ</text>`;
        } else if (/\b(circuit|resistor|capacitor|battery|inductor)\b/.test(low)) {
            const lx = cx - 140, rx = cx + 140, ty = y + 32, by = y + boxH - 26;
            inner += sketchLine(lx, ty, cx - 30, ty, caption + 't1', inkColor, 1.5);
            // Resistor zig-zag
            inner += `<path d="M ${cx - 30} ${ty} l 8 -9 l 10 18 l 10 -18 l 10 18 l 10 -18 l 8 9" fill="none" stroke="${inkColor}" stroke-width="1.6" stroke-linejoin="round"/>`;
            inner += `<text x="${cx - 4}" y="${ty - 14}" font-size="13" font-weight="700" fill="${inkColor}" font-family="'Caveat', cursive">R</text>`;
            inner += sketchLine(cx + 26, ty, rx, ty, caption + 't2', inkColor, 1.5);
            // Capacitor plates on right leg
            inner += sketchLine(rx, ty, rx, cy - 8, caption + 'r1', inkColor, 1.5);
            inner += `<line x1="${rx - 14}" y1="${cy - 8}" x2="${rx + 14}" y2="${cy - 8}" stroke="${inkColor}" stroke-width="2"/>`;
            inner += `<line x1="${rx - 14}" y1="${cy + 4}" x2="${rx + 14}" y2="${cy + 4}" stroke="${inkColor}" stroke-width="2"/>`;
            inner += `<text x="${rx + 18}" y="${cy + 2}" font-size="13" font-weight="700" fill="${inkColor}" font-family="'Caveat', cursive">C</text>`;
            inner += sketchLine(rx, cy + 4, rx, by, caption + 'r2', inkColor, 1.5);
            inner += sketchLine(rx, by, lx, by, caption + 'bot', inkColor, 1.5);
            // Battery on left leg
            inner += sketchLine(lx, by, lx, cy + 6, caption + 'l1', inkColor, 1.5);
            inner += `<line x1="${lx - 14}" y1="${cy - 6}" x2="${lx + 14}" y2="${cy - 6}" stroke="${inkColor}" stroke-width="2.2"/>`;
            inner += `<line x1="${lx - 8}" y1="${cy + 6}" x2="${lx + 8}" y2="${cy + 6}" stroke="${inkColor}" stroke-width="1.6"/>`;
            inner += `<text x="${lx - 26}" y="${cy + 2}" font-size="13" font-weight="700" fill="#991B1B" font-family="'Caveat', cursive">V</text>`;
            inner += sketchLine(lx, cy - 6, lx, ty, caption + 'l2', inkColor, 1.5);
        } else if (/\b(flowchart|decision)\b/.test(low)) {
            const b1 = x + 36, b2 = x + 150, dCx = x + 315, bYes = x + 430, bNo = x + 430;
            inner += `<path d="${buildRoughRectPath(b1, cy - 16, 78, 32, caption + 's')}" fill="none" stroke="${inkColor}" stroke-width="1.5"/>`;
            inner += `<text x="${b1 + 39}" y="${cy + 4}" text-anchor="middle" font-size="12.5" fill="${inkColor}" font-family="'Caveat', cursive">Start</text>`;
            inner += sketchArrow(b1 + 78, cy, b2, cy, caption + 'a1', inkColor);
            inner += `<path d="${buildRoughRectPath(b2, cy - 16, 86, 32, caption + 'in')}" fill="none" stroke="${inkColor}" stroke-width="1.5"/>`;
            inner += `<text x="${b2 + 43}" y="${cy + 4}" text-anchor="middle" font-size="12.5" fill="${inkColor}" font-family="'Caveat', cursive">Input</text>`;
            inner += sketchArrow(b2 + 86, cy, dCx - 44, cy, caption + 'a2', inkColor);
            inner += `<path d="M ${dCx} ${cy - 26} L ${dCx + 44} ${cy} L ${dCx} ${cy + 26} L ${dCx - 44} ${cy} Z" fill="rgba(254,249,195,0.35)" stroke="${inkColor}" stroke-width="1.5"/>`;
            inner += `<text x="${dCx}" y="${cy + 4}" text-anchor="middle" font-size="12" fill="${inkColor}" font-family="'Caveat', cursive">x &gt; 0?</text>`;
            inner += sketchArrow(dCx + 44, cy - 6, bYes, cy - 26, caption + 'ay', '#15803D');
            inner += `<text x="${dCx + 62}" y="${cy - 20}" font-size="11" fill="#15803D" font-family="'Caveat', cursive">Yes</text>`;
            inner += sketchArrow(dCx + 44, cy + 6, bNo, cy + 26, caption + 'an', '#B91C1C');
            inner += `<text x="${dCx + 62}" y="${cy + 24}" font-size="11" fill="#B91C1C" font-family="'Caveat', cursive">No</text>`;
            inner += `<path d="${buildRoughRectPath(bYes, cy - 42, 76, 28, caption + 'e1')}" fill="none" stroke="${inkColor}" stroke-width="1.5"/>`;
            inner += `<text x="${bYes + 38}" y="${cy - 24}" text-anchor="middle" font-size="12" fill="${inkColor}" font-family="'Caveat', cursive">End</text>`;
            inner += `<path d="${buildRoughRectPath(bNo, cy + 14, 76, 28, caption + 'e2')}" fill="none" stroke="${inkColor}" stroke-width="1.5"/>`;
            inner += `<text x="${bNo + 38}" y="${cy + 32}" text-anchor="middle" font-size="12" fill="${inkColor}" font-family="'Caveat', cursive">Alt / End</text>`;
        } else if (/\b(signal|wave|sine|cosine|plot|graph|spectrum|fourier|frequency|impulse|step|ramp|sampling|aliased|oscill)\b/.test(low)) {
            // Hand-drawn X/Y axes + waveform / stem plot
            const axX = x + 44, axY = y + boxH - 28, axRight = x + boxW - 30, axTop = y + 20;
            inner += sketchArrow(axX, axY, axX, axTop, caption + 'ya', inkColor);
            inner += sketchArrow(axX - 10, axY, axRight, axY, caption + 'xa', inkColor);
            if (/\b(unit\s*step|u\(t\)|step)\b/.test(low)) {
                const midX = (axX + axRight) / 2;
                const highY = axTop + 26;
                inner += `<path d="M ${axX + 10} ${axY - 1} L ${midX} ${axY - 1} L ${midX} ${highY} L ${axRight - 16} ${highY}" fill="none" stroke="#1D4ED8" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>`;
                inner += `<text x="${axX - 14}" y="${highY + 4}" font-size="12" fill="${inkColor}" font-family="'Caveat', cursive">1</text>`;
                inner += `<text x="${midX - 4}" y="${axY + 14}" font-size="12" fill="${inkColor}" font-family="'Caveat', cursive">0</text>`;
            } else if (/\b(discrete|stem|impulse|sampling|dt|sequence)\b/.test(low)) {
                const count = 11;
                const step = (axRight - axX - 30) / count;
                for (let i = 0; i < count; i++) {
                    const px = axX + 20 + i * step;
                    const amp = Math.sin(i * 0.65) * 42 + hashJitter(caption + i, 4);
                    const py = axY - Math.max(10, Math.abs(amp) + 14);
                    inner += sketchLine(px, axY, px, py, caption + 'st' + i, '#1D4ED8', 1.6);
                    inner += `<circle cx="${px.toFixed(1)}" cy="${py.toFixed(1)}" r="3.2" fill="none" stroke="#991B1B" stroke-width="1.5"/>`;
                }
            } else {
                let d = `M ${axX} ${(axY - 38).toFixed(1)}`;
                const pts = 26;
                const span = axRight - axX - 24;
                for (let i = 1; i <= pts; i++) {
                    const px = axX + (span * i) / pts;
                    const py = (axY - 46) - Math.sin(i * 0.55) * 32 * Math.exp(-i * 0.025) + hashJitter(caption + 'w' + i, 1.4);
                    d += ` L ${px.toFixed(1)} ${py.toFixed(1)}`;
                }
                inner += `<path d="${d}" fill="none" stroke="#1D4ED8" stroke-width="1.9" stroke-linecap="round"/>`;
            }
            inner += `<text x="${axRight - 8}" y="${axY + 14}" font-size="12" fill="${inkColor}" font-family="'Caveat', cursive">t / n</text>`;
            inner += `<text x="${axX - 18}" y="${axTop + 8}" font-size="12" fill="${inkColor}" font-family="'Caveat', cursive">x(t)</text>`;
        } else if (/\b(tree|hierarchy|branch|classification|types|taxonomy)\b/.test(low)) {
            // Hand-drawn hierarchy tree
            const rootX = cx - 60, rootY = y + 14;
            inner += `<path d="${buildRoughRectPath(rootX, rootY, 120, 32, caption + 'rt')}" fill="none" stroke="${inkColor}" stroke-width="1.6"/>`;
            inner += `<text x="${cx}" y="${rootY + 21}" text-anchor="middle" font-size="13" font-weight="700" fill="${inkColor}" font-family="'Caveat', cursive">Root Concept</text>`;
            const childLabels = ['Type A', 'Type B', 'Type C'];
            const gap = (boxW - 60) / 3;
            childLabels.forEach((lbl, idx) => {
                const bx = x + 30 + idx * gap;
                const by = y + 84;
                inner += sketchArrow(cx, rootY + 32, bx + 48, by, caption + 'br' + idx, inkColor);
                inner += `<path d="${buildRoughRectPath(bx, by, 96, 32, caption + 'ch' + idx)}" fill="none" stroke="${inkColor}" stroke-width="1.5"/>`;
                inner += `<text x="${bx + 48}" y="${by + 21}" text-anchor="middle" font-size="12.5" fill="${inkColor}" font-family="'Caveat', cursive">${lbl}</text>`;
            });
        } else {
            // Multi-stage system / block / flowchart diagram
            const labels = caption.split(/\b(?:to|and|with|->|,)\b/i)
                .map(s => s.trim())
                .filter(s => s.length > 2 && s.length < 22)
                .slice(0, 3);
            const stages = labels.length >= 2 ? labels : ['Input x(t)', 'System H(s)', 'Output y(t)'];
            const bw = Math.min(128, (boxW - 90) / stages.length);
            const totalW = stages.length * bw + (stages.length - 1) * 34;
            let sx = x + (boxW - totalW) / 2;
            const by = cy - 22;

            stages.forEach((st, idx) => {
                inner += `<path d="${buildRoughRectPath(sx, by, bw, 42, caption + 's' + idx)}" fill="rgba(255,255,255,0.55)" stroke="${inkColor}" stroke-width="1.6"/>`;
                inner += `<text x="${(sx + bw / 2).toFixed(1)}" y="${(by + 26).toFixed(1)}" text-anchor="middle" font-size="13" fill="${inkColor}" font-family="'Caveat', cursive">${escapeXml(st.slice(0, 18))}</text>`;
                if (idx < stages.length - 1) {
                    inner += sketchArrow(sx + bw + 2, by + 21, sx + bw + 32, by + 21, caption + 'a' + idx, inkColor);
                }
                sx += bw + 34;
            });
        }

        const frame = buildRoughRectPath(x + 6, y + 4, boxW, boxH, caption + 'frame');
        return `
            <g class="hand-diagram">
                <path d="${frame}" fill="rgba(254, 249, 195, 0.22)" stroke="${inkColor}" stroke-width="1.1" stroke-dasharray="5 3" opacity="0.5"/>
                ${inner}
                <text x="${cx}" y="${y + boxH + 18}" text-anchor="middle" font-size="13" font-style="italic" fill="#991B1B" font-family="'Caveat', cursive">Fig: ${escapeXml(caption)}</text>
            </g>
        `;
    }

    let logoDataUri = '';
    async function ensureLogoDataUri() {
        if (logoDataUri) return logoDataUri;
        try {
            const resp = await fetch('/static/images/logo.png');
            if (resp.ok) {
                const blob = await resp.blob();
                logoDataUri = await new Promise((resolve) => {
                    const r = new FileReader();
                    r.onloadend = () => resolve(r.result || '');
                    r.readAsDataURL(blob);
                });
            }
        } catch (_) {}
        return logoDataUri || `${global.location ? global.location.origin : ''}/static/images/logo.png`;
    }

    function createPageShell(pageNum, subjectTitle, inkColor) {
        const W = 794, H = 1123;
        const marginX = 48;
        const startY = 66;
        const lineStep = 26;
        const logoSrc = logoDataUri || `${global.location ? global.location.origin : ''}/static/images/logo.png`;

        return {
            W, H, marginX, startY, lineStep,
            header: `
                <rect width="${W}" height="${H}" fill="#FFFFFF"/>
                <circle cx="${W - 48}" cy="44" r="14" fill="none" stroke="${inkColor}" stroke-width="1.25" opacity="0.8"/>
                <text x="${W - 48}" y="49" text-anchor="middle" font-size="13" font-weight="600" fill="${inkColor}" opacity="0.85" font-family="'Caveat', cursive">${pageNum}</text>
                <a href="https://www.abhihub.edu.eu.org" target="_blank" rel="noopener noreferrer">
                    <g opacity="0.55" transform="translate(${W - 210}, ${H - 34})">
                        <image href="${logoSrc}" x="0" y="0" width="18" height="18" preserveAspectRatio="xMidYMid meet"/>
                        <text x="23" y="13" font-size="11" font-weight="600" fill="#4F46E5" font-family="sans-serif">www.abhihub.edu.eu.org</text>
                    </g>
                </a>
            `,
            body: '',
        };
    }

    // Render a line word-by-word with human slant, baseline wave, and ink opacity variation
    function renderHumanLine(text, startX, baseY, fontSize, weight, color, seedPrefix) {
        const tokens = String(text || '').split(/(\s+)/);
        let xCursor = startX;
        let svg = '';
        const charAdv = fontSize * 0.43;

        tokens.forEach((tok, idx) => {
            if (!tok) return;
            if (/^\s+$/.test(tok)) {
                xCursor += Math.max(4, charAdv * 0.75 + hashJitter(seedPrefix + idx + 'sp', 1.2));
                return;
            }
            const seed = `${seedPrefix}_${idx}_${tok}`;
            const jy = hashJitter(seed + 'y', 1.35);
            const rot = hashJitter(seed + 'r', 1.45);
            const fs = fontSize + hashJitter(seed + 'fs', 0.75);
            const op = (0.86 + (hashJitter(seed + 'op', 0.12) + 0.12) * 0.5).toFixed(2);
            const font = HAND_FONTS[Math.abs(Math.round(hashJitter(seed + 'f', 10))) % HAND_FONTS.length];

            svg += `<text x="${xCursor.toFixed(1)}" y="${(baseY + jy).toFixed(1)}" transform="rotate(${rot.toFixed(2)} ${xCursor.toFixed(1)} ${baseY.toFixed(1)})" font-size="${fs.toFixed(1)}" font-weight="${weight}" fill="${color}" fill-opacity="${op}" font-family="${font}">${escapeXml(tok)}</text>`;
            xCursor += tok.length * charAdv + hashJitter(seed + 'adv', 1.1);
        });
        return svg;
    }

    function renderNotebookPages(markdown, options = {}) {
        const inkColor = options.inkColor || '#1E3A8A';
        const subjectTitle = options.subjectTitle || 'AbhiHub Study Notes';
        const blocks = parseMarkdownToBlocks(markdown);

        const pages = [];
        let pageNum = 1;
        let page = createPageShell(pageNum, subjectTitle, inkColor);
        page.lineStep = estStep;
        let curY = page.startY - 6;
        const maxY = page.H - 54;

        function nextPage() {
            pages.push(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${page.W} ${page.H}" width="${page.W}" height="${page.H}">${page.header}${page.body}</svg>`);
            pageNum += 1;
            page = createPageShell(pageNum, subjectTitle, inkColor);
            curY = page.startY - 6;
        }

        blocks.forEach((blk, bIdx) => {
            if (blk.type === 'spacer') {
                curY += page.lineStep * 0.5;
                if (curY > maxY) nextPage();
                return;
            }
            if (blk.type === 'diagram') {
                const diagH = 176;
                if (curY + diagH > maxY) nextPage();
                page.body += renderDiagramGroup(blk.text, page.marginX + 8, curY, page.W - page.marginX - 36, diagH, inkColor);
                curY += diagH + page.lineStep * 0.65;
                return;
            }

            const maxChars = blk.type === 'h1' ? 42 : blk.type === 'h2' ? 50 : 62;
            const wrapped = wrapText(blk.text, maxChars);
            wrapped.forEach((lineText, lIdx) => {
                if (curY > maxY) nextPage();
                const x = page.marginX + 10 + (blk.type === 'bullet' ? 14 : 0);
                const fontSize = blk.type === 'h1' ? 24 : blk.type === 'h2' ? 20.5 : blk.type === 'h3' ? 18.5 : 17.5;
                const weight = (blk.type === 'h1' || blk.type === 'h2') ? '700' : '500';
                const color = blk.type === 'h1' ? '#991B1B' : blk.type === 'h2' ? '#1E40AF' : inkColor;

                // Highlighter accent behind major headings
                if (blk.type === 'h1' || blk.type === 'h2') {
                    const hlW = Math.min(page.W - x - 40, lineText.length * fontSize * 0.46 + 14);
                    const hlColor = blk.type === 'h1' ? 'rgba(253, 224, 71, 0.36)' : 'rgba(191, 219, 254, 0.32)';
                    page.body += `<rect x="${x - 4}" y="${curY - fontSize + 4}" width="${hlW.toFixed(1)}" height="${fontSize}" rx="4" fill="${hlColor}"/>`;
                }

                // Margin annotation for H1/H2
                if (lIdx === 0 && blk.type === 'h2') {
                    page.body += `<text x="${page.marginX - 24}" y="${curY}" text-anchor="end" font-size="13" font-weight="700" fill="#DC2626" font-family="'Caveat', cursive">★</text>`;
                }

                page.body += renderHumanLine(lineText, x, curY, fontSize, weight, color, `p${pageNum}_b${bIdx}_l${lIdx}`);

                if (blk.type === 'h1' && lIdx === wrapped.length - 1) {
                    page.body += sketchLine(x, curY + 5, x + Math.min(340, lineText.length * 10.5), curY + 5, `ul_${bIdx}`, '#991B1B', 1.5);
                }
                curY += page.lineStep;
            });
        });

        pages.push(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${page.W} ${page.H}" width="${page.W}" height="${page.H}">${page.header}${page.body}</svg>`);
        return pages;
    }

    async function exportNotebookPdfBlob(svgStrings, options = {}) {
        if (!global.jspdf || !global.jspdf.jsPDF) {
            throw new Error('jsPDF library is not loaded');
        }
        await ensureLogoDataUri();
        const linkUrl = options.linkUrl || 'https://www.abhihub.edu.eu.org';
        const { jsPDF } = global.jspdf;
        const pdf = new jsPDF({ orientation: 'portrait', unit: 'pt', format: 'a4' });
        const parser = new DOMParser();

        for (let i = 0; i < svgStrings.length; i++) {
            if (i > 0) pdf.addPage();
            const doc = parser.parseFromString(svgStrings[i], 'image/svg+xml');
            const svgEl = doc.documentElement;
            if (typeof pdf.svg === 'function') {
                await pdf.svg(svgEl, { x: 0, y: 0, width: 595.28, height: 841.89 });
            } else {
                const img = new Image();
                const blob = new Blob([svgStrings[i]], { type: 'image/svg+xml;charset=utf-8' });
                const url = URL.createObjectURL(blob);
                await new Promise((res, rej) => {
                    img.onload = res;
                    img.onerror = rej;
                    img.src = url;
                });
                const canvas = document.createElement('canvas');
                canvas.width = 794 * 1.5;
                canvas.height = 1123 * 1.5;
                const ctx = canvas.getContext('2d');
                ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
                URL.revokeObjectURL(url);
                pdf.addImage(canvas.toDataURL('image/jpeg', 0.92), 'JPEG', 0, 0, 595.28, 841.89);
            }
            if (typeof pdf.link === 'function') {
                pdf.link(430, 810, 155, 24, { url: linkUrl });
            }
        }
        return pdf.output('blob');
    }

    async function renderNotebookPagesAsync(markdown, options = {}, onProgress = null) {
        await ensureLogoDataUri();
        const cachedFlag = await idbGet('hand_ready');
        if (cachedFlag) handReady = true;
        if (!handReady) {
            return renderNotebookPages(markdown, options);
        }

        const inkColor = options.inkColor || '#1E3A8A';
        const writerId = options.writerId || '';
        const fontScale = Math.max(0.75, Math.min(1.5, Number(options.fontScale) || 1.0));
        const csrfToken = options.csrfToken || '';
        const subjectTitle = options.subjectTitle || 'AbhiHub Study Notes';
        const blocks = parseMarkdownToBlocks(markdown);

        // Collect all wrapped lines first so we can batch-render with PenGPT hand.npz
        const lineJobs = [];
        let estPage = 1;
        let estY = 60;
        const estMaxY = 1070;
        const estStep = Math.round(26 * fontScale);
        blocks.forEach((blk) => {
            if (blk.type === 'spacer') {
                estY += estStep * 0.45;
                if (estY > estMaxY) { estPage += 1; estY = 60; }
                return;
            }
            if (blk.type === 'diagram') {
                if (estY + 176 > estMaxY) { estPage += 1; estY = 60; }
                estY += 176 + estStep * 0.65;
                return;
            }
            const baseChars = blk.type === 'h1' ? 52 : blk.type === 'h2' ? 62 : blk.type === 'h3' ? 66 : blk.type === 'bullet' ? 64 : 74;
            const maxChars = Math.max(24, Math.round(baseChars / fontScale));
            const fontSize = (blk.type === 'h1' ? 20 : blk.type === 'h2' ? 18.5 : blk.type === 'h3' ? 17.5 : 16.5) * fontScale;
            const scale = (fontSize / 17.5) * 43.0;
            wrapText(blk.text, maxChars).forEach((lineText) => {
                if (estY > estMaxY) { estPage += 1; estY = 60; }
                lineJobs.push({ text: lineText, scale, pageNum: estPage });
                estY += estStep;
            });
            if (blk.type === 'bullet' || blk.type === 'h2') estY += 5;
        });
        const totalEstPages = estPage;

        let batchPaths = null;
        if (lineJobs.length) {
            try {
                const CHUNK_SIZE = 15;
                const total = lineJobs.length;
                const collected = [];
                if (onProgress) {
                    onProgress(`Generating handwritten lines: 0 / ${total} (0%)...`, {
                        done: 0, total, pct: 0, currentPage: 1, totalEstPages, latestPaths: [], inkColor,
                    });
                }
                for (let start = 0; start < total; start += CHUNK_SIZE) {
                    const chunk = lineJobs.slice(start, start + CHUNK_SIZE);
                    const res = await fetch('/api/admin/notes-studio/pengpt/render-lines', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
                        body: JSON.stringify({
                            lines: chunk.map(j => ({ text: j.text, scale: j.scale })),
                            writer: writerId,
                            seed_offset: start,
                        }),
                    });
                    const data = await res.json();
                    if (!res.ok || !data.success || !Array.isArray(data.paths)) {
                        throw new Error(data.message || 'Render failed');
                    }
                    collected.push(...data.paths);
                    const done = Math.min(total, start + chunk.length);
                    const pct = Math.round((done / total) * 100);
                    const currentPage = lineJobs[done - 1]?.pageNum || 1;
                    if (onProgress) {
                        onProgress(`Generating handwritten lines: ${done} / ${total} (${pct}%) — Page ${currentPage}/${totalEstPages}`, {
                            done, total, pct, currentPage, totalEstPages, latestPaths: data.paths, inkColor,
                        });
                    }
                }
                batchPaths = collected;
            } catch (e) {
                console.warn('[PenGPT] Falling back to built-in renderer:', e);
            }
        }
        if (!batchPaths) {
            return renderNotebookPages(markdown, options);
        }

        const pages = [];
        let pageNum = 1;
        let page = createPageShell(pageNum, subjectTitle, inkColor);
        page.lineStep = estStep;
        let curY = page.startY - 6;
        const maxY = page.H - 54;
        let jobIdx = 0;

        function nextPage() {
            pages.push(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${page.W} ${page.H}" width="${page.W}" height="${page.H}">${page.header}${page.body}</svg>`);
            pageNum += 1;
            page = createPageShell(pageNum, subjectTitle, inkColor);
            curY = page.startY - 6;
        }

        for (let bIdx = 0; bIdx < blocks.length; bIdx++) {
            const blk = blocks[bIdx];
            if (blk.type === 'spacer') {
                curY += page.lineStep * 0.5;
                if (curY > maxY) nextPage();
                continue;
            }
            if (blk.type === 'diagram') {
                const diagH = 176;
                if (curY + diagH > maxY) nextPage();
                page.body += renderDiagramGroup(blk.text, page.marginX + 8, curY, page.W - page.marginX - 36, diagH, inkColor);
                curY += diagH + page.lineStep * 0.65;
                continue;
            }

            const baseChars = blk.type === 'h1' ? 52 : blk.type === 'h2' ? 62 : blk.type === 'h3' ? 66 : blk.type === 'bullet' ? 64 : 74;
            const maxChars = Math.max(24, Math.round(baseChars / fontScale));
            const wrapped = wrapText(blk.text, maxChars);
            const isCenteredTitle = blk.type === 'h1' || (bIdx <= 3 && blk.type === 'text' && blk.text === blk.text.toUpperCase() && blk.text.length >= 6 && blk.text.length <= 42);
            for (let lIdx = 0; lIdx < wrapped.length; lIdx++) {
                if (curY > maxY) nextPage();
                const lineText = wrapped[lIdx];
                const indent = blk.type === 'bullet' ? 80 : blk.type === 'h3' ? 42 : blk.type === 'h2' ? 18 : 18;
                const x = isCenteredTitle ? Math.max(page.marginX + 20, (page.W - lineText.length * 10.5 * fontScale) / 2) : (page.marginX + indent);
                const fontSize = (blk.type === 'h1' ? 20 : blk.type === 'h2' ? 18.5 : blk.type === 'h3' ? 17.5 : 16.5) * fontScale;
                const color = inkColor;

                if (lIdx === 0 && blk.type === 'h2') {
                    // Double-shaft hand arrow (⇒) matching reference notes
                    page.body += `<path d="M ${x - 26} ${curY - 10} L ${x - 10} ${curY - 10} M ${x - 26} ${curY - 6} L ${x - 10} ${curY - 6} M ${x - 15} ${curY - 13} L ${x - 7} ${curY - 8} L ${x - 15} ${curY - 3}" fill="none" stroke="${color}" stroke-width="1.25" stroke-linecap="round" stroke-linejoin="round"/>`;
                } else if (lIdx === 0 && blk.type === 'h3') {
                    // Single-shaft hand arrow (→)
                    page.body += `<path d="M ${x - 20} ${curY - 7} L ${x - 7} ${curY - 7} M ${x - 11} ${curY - 10} L ${x - 6} ${curY - 7} L ${x - 11} ${curY - 4}" fill="none" stroke="${color}" stroke-width="1.25" stroke-linecap="round" stroke-linejoin="round"/>`;
                } else if (lIdx === 0 && blk.type === 'bullet') {
                    page.body += `<circle cx="${x - 12}" cy="${curY - 6}" r="2.2" fill="${color}"/>`;
                }

                const item = batchPaths[jobIdx++];
                const paths = Array.isArray(item) ? item : (item && Array.isArray(item.paths) ? item.paths : []);
                const fallbacks = (item && Array.isArray(item.fallbacks)) ? item.fallbacks : [];
                if (paths.length || fallbacks.length) {
                    const yOff = curY - 2;
                    let lineSvg = '';
                    if (paths.length) {
                        lineSvg += `<g transform="translate(${x.toFixed(1)}, ${yOff.toFixed(1)})" fill="none" stroke="${color}" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round" shape-rendering="geometricPrecision">${paths.map(d => `<path d="${d}"/>`).join('')}</g>`;
                    }
                    if (fallbacks.length) {
                        lineSvg += fallbacks.map((fb, fIdx) =>
                            `<text x="${(x + fb.x).toFixed(1)}" y="${curY.toFixed(1)}" font-size="${fontSize.toFixed(1)}" font-weight="500" fill="${color}" font-family="'Kalam', 'Caveat', cursive" transform="rotate(${hashJitter(lineText + fIdx, 0.7).toFixed(2)} ${(x + fb.x).toFixed(1)} ${curY.toFixed(1)})">${escapeXml(fb.text)}</text>`
                        ).join('');
                    }
                    page.body += lineSvg;
                } else {
                    page.body += renderHumanLine(lineText, x, curY, fontSize, '500', color, `p${pageNum}_b${bIdx}_l${lIdx}`);
                }

                if ((blk.type === 'h2' || blk.type === 'h3') && lIdx === wrapped.length - 1) {
                    page.body += sketchLine(x, curY + 3, x + Math.min(360, lineText.length * 8.5), curY + 3, `ul_${bIdx}`, color, 1.1);
                }
                curY += page.lineStep;
            }
            if (blk.type === 'bullet' || blk.type === 'h2') {
                curY += 5;
            }
        }

        pages.push(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${page.W} ${page.H}" width="${page.W}" height="${page.H}">${page.header}${page.body}</svg>`);
        return pages;
    }

    global.PenGPTNotebook = {
        getCacheStatus,
        downloadAndCacheModels,
        clearCache: async () => { handReady = false; return idbClear(); },
        renderNotebookPages,
        renderNotebookPagesAsync,
        exportNotebookPdfBlob,
        hasPenGPTHand: () => handReady,
    };
})(window);
