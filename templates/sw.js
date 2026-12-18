/* AbhiHub service worker. Rendered by Flask at /sw.js (Jinja fills VERSION and PRECACHE). */
const VERSION = {{ version|tojson }};
const PRECACHE = {{ precache|tojson }};
const STATIC = 'abhihub-static-' + VERSION;  // app shell: CSS, JS, icons, /offline
const PAGES = 'abhihub-pages-' + VERSION;    // visited pages + public API: cleared on logout
const FILES = 'abhihub-files';               // papers/notes the user chose to save: survives updates
const MAX_PAGES = 60;

// Never cached, always network: auth, money, admin, private APIs.
const NEVER = [/^\/api\//, /^\/(login|logout|signup|forgot-password|reset-password|delete-account|admin|wallet|passbook|premium|premium-offer|payment)/];
// Public, read-mostly APIs: show cached data instantly, refresh in the background.
const SWR_API = [/^\/api\/(papers|search|v2\/search|colleges|branches|badges|timetables)/];

const withTimeout = (p, ms) => Promise.race([p, new Promise((_, rej) => setTimeout(() => rej(new Error('timeout')), ms))]);

async function precache() {
  const c = await caches.open(STATIC);
  await Promise.all(PRECACHE.map(u => c.add(new Request(u, { cache: 'reload' })).catch(() => {})));
}

self.addEventListener('install', e => e.waitUntil(precache()));

self.addEventListener('activate', e => e.waitUntil((async () => {
  for (const k of await caches.keys()) {
    if (k.startsWith('abhihub-') && k !== STATIC && k !== PAGES && k !== FILES) await caches.delete(k);
  }
  if (self.registration.navigationPreload) await self.registration.navigationPreload.enable();
  await self.clients.claim();
})()));

self.addEventListener('message', e => {
  const t = e.data && (e.data.type || e.data);
  if (t === 'SKIP_WAITING') self.skipWaiting();
  if (t === 'CLEAR_USER') e.waitUntil(caches.delete(PAGES));        // call on logout
  if (t === 'REPRECACHE') e.waitUntil(precache());                   // call after "Clear cached files"
});

self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);

  if (url.origin !== location.origin) {           // Supabase storage, CDN files
    if (req.mode !== 'navigate') e.respondWith(savedFile(req));
    return;
  }
  const p = url.pathname;
  if (SWR_API.some(r => r.test(p))) return e.respondWith(swr(req));
  if (NEVER.some(r => r.test(p))) return;
  if (p.startsWith('/static/')) return e.respondWith(cacheFirst(req));
  if (req.mode === 'navigate') return e.respondWith(navigate(e));
});

async function cacheFirst(req) {
  const hit = await caches.match(req, { cacheName: STATIC });
  if (hit) return hit;
  try {
    const res = await fetch(req);
    if (res.ok) (await caches.open(STATIC)).put(req, res.clone());
    return res;
  } catch (err) {
    return (await caches.match(req, { cacheName: STATIC, ignoreSearch: true })) ||
           new Response('', { status: 503 });
  }
}

async function navigate(e) {
  const req = e.request;
  const cachedPage = await caches.match(req, { cacheName: PAGES }).catch(() => null);
  if (!navigator.onLine) {
    return cachedPage ||
           (await caches.match('/offline', { cacheName: STATIC })) ||
           new Response('Offline', { status: 503 });
  }
  const netPromise = Promise.resolve(e.preloadResponse)
    .catch(() => null)
    .then(r => r || fetch(req));
  try {
    // Only apply a short timeout when we already have a cached page to fall back to;
    // otherwise allow slow server routes up to 15s instead of falsely showing /offline.
    const res = await withTimeout(netPromise, cachedPage ? 4000 : 15000);
    if (res && res.ok && res.type === 'basic' && res.headers.get('X-Offline') !== 'never') {
      try {
        const c = await caches.open(PAGES);
        await c.put(req, res.clone());
        trim(c, MAX_PAGES);
      } catch (_) {}
    }
    return res;
  } catch (err) {
    return cachedPage ||
           (await caches.match('/offline', { cacheName: STATIC })) ||
           new Response('Offline', { status: 503 });
  }
}

async function swr(req) {
  const c = await caches.open(PAGES);
  const hit = await c.match(req);
  const net = fetch(req).then(res => { if (res.ok) c.put(req, res.clone()); return res; }).catch(() => null);
  return hit || (await net) || new Response('[]', { status: 503, headers: { 'Content-Type': 'application/json' } });
}

async function savedFile(req) {
  const hit = await caches.match(req.url, { cacheName: FILES });
  if (!hit) return fetch(req);
  return req.headers.has('range') ? ranged(req, hit) : hit;
}

// Cache API ignores Range, so PDFs and video need a 206 built by hand.
async function ranged(req, res) {
  const m = /bytes=(\d+)-(\d*)/.exec(req.headers.get('range'));
  if (!m) return res;
  const b = await res.blob(), s = +m[1], end = m[2] ? +m[2] : b.size - 1;
  return new Response(b.slice(s, end + 1), { status: 206, headers: {
    'Content-Type': res.headers.get('Content-Type') || 'application/octet-stream',
    'Content-Range': 'bytes ' + s + '-' + end + '/' + b.size,
    'Content-Length': end - s + 1
  } });
}

async function trim(cache, max) {
  const keys = await cache.keys();
  for (let i = 0; i < keys.length - max; i++) await cache.delete(keys[i]);   // oldest first
}
