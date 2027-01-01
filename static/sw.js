/**
 * AbhiHub Service Worker
 * Production-ready PWA service worker with:
 * - Offline-first caching strategy
 * - Encrypted PDF caching (AES-GCM, 24h TTL)
 * - Image runtime caching
 * - Upload/auth exclusion
 * - Widget update support
 * - Background sync
 */

// Bump when shipping CSS/JS changes so devices install a fresh static cache.
const CACHE_VERSION = 'v2.0.33';
const CACHE_NAME = `abhihub-${CACHE_VERSION}`;
const STATIC_CACHE = `abhihub-static-${CACHE_VERSION}`;
const DYNAMIC_CACHE = `abhihub-dynamic-${CACHE_VERSION}`;
const IMAGE_CACHE = `abhihub-images-${CACHE_VERSION}`;
// PDF.js is a public, immutable third-party library bundle. Keep it across app
// releases, logout, and ordinary cache cleanup; its versioned URL changes on upgrade.
const PDFJS_CACHE = 'abhihub-pdfjs-permanent-v1';
const AI_MODEL_CACHE = 'abhihub-ai-models-v1'; // Permanent on-device WebLLM model weights cache

// Private document requests must not be persisted in a shared service-worker
// cache: a signed storage URL is not a user-isolation boundary. This map only
// coalesces identical requests while they are in flight.
const inFlightFileRequests = new Map();

function dedupeFileRequest(request) {
  const key = request.url + '|' + (request.headers.get('Range') || '');
  const existing = inFlightFileRequests.get(key);
  if (existing) return existing.then(response => response.clone());
  const pending = fetch(request).finally(() => inFlightFileRequests.delete(key));
  inFlightFileRequests.set(key, pending);
  return pending.then(response => response.clone());
}

// ==================== ENCRYPTED PDF CACHE ====================
const PDF_IDB_NAME = 'abhihub-pdf-cache';
const PDF_IDB_STORE = 'encrypted-pdfs';
const PDF_CACHE_TTL_MS = 24 * 60 * 60 * 1000; // 24 hours

/** Open (or create) the PDF IndexedDB */
function openPdfDb() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(PDF_IDB_NAME, 1);
    req.onupgradeneeded = (e) => {
      const db = e.target.result;
      if (!db.objectStoreNames.contains(PDF_IDB_STORE)) {
        db.createObjectStore(PDF_IDB_STORE, { keyPath: 'key' });
      }
    };
    req.onsuccess = (e) => resolve(e.target.result);
    req.onerror = (e) => reject(e.target.error);
  });
}

/** Get or create a persistent AES-GCM CryptoKey stored in IDB */
async function getOrCreateCryptoKey(db) {
  const existing = await new Promise((res) => {
    try {
      const tx = db.transaction(PDF_IDB_STORE, 'readonly');
      const store = tx.objectStore(PDF_IDB_STORE);
      const r = store.get('__cryptokey__');
      r.onsuccess = () => res(r.result);
      r.onerror = () => res(null);
    } catch {
      res(null);
    }
  });
  if (existing && existing.cryptoKey) {
    return existing.cryptoKey;
  }
  if (existing && existing.keyData) {
    try {
      return await crypto.subtle.importKey('raw', existing.keyData, { name: 'AES-GCM' }, false, ['encrypt', 'decrypt']);
    } catch (e) {}
  }
  const key = await crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
  await new Promise((res, rej) => {
    try {
      const tx = db.transaction(PDF_IDB_STORE, 'readwrite');
      const store = tx.objectStore(PDF_IDB_STORE);
      const r = store.put({ key: '__cryptokey__', cryptoKey: key });
      r.onsuccess = res; r.onerror = rej;
    } catch (err) {
      rej(err);
    }
  });
  return key;
}

/** Encrypt ArrayBuffer -> { iv, data } */
async function encryptPdf(cryptoKey, buffer) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const data = await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, cryptoKey, buffer);
  return { iv, data };
}

/** Decrypt { iv, data } -> ArrayBuffer */
async function decryptPdf(cryptoKey, iv, data) {
  return crypto.subtle.decrypt({ name: 'AES-GCM', iv }, cryptoKey, data);
}

/** Store encrypted PDF in IDB with timestamp */
async function storePdfInIdb(db, cacheKey, encryptedPayload, contentType) {
  const tx = db.transaction(PDF_IDB_STORE, 'readwrite');
  const store = tx.objectStore(PDF_IDB_STORE);
  await new Promise((res, rej) => {
    const r = store.put({
      key: cacheKey,
      iv: encryptedPayload.iv,
      data: encryptedPayload.data,
      contentType,
      cachedAt: Date.now()
    });
    r.onsuccess = res; r.onerror = rej;
  });
}

/** Retrieve and validate PDF from IDB */
async function getPdfFromIdb(db, cacheKey) {
  return new Promise((res) => {
    const tx = db.transaction(PDF_IDB_STORE, 'readonly');
    const r = tx.objectStore(PDF_IDB_STORE).get(cacheKey);
    r.onsuccess = () => res(r.result || null);
    r.onerror = () => res(null);
  });
}

/** Delete a single PDF entry from IDB */
async function deletePdfFromIdb(db, cacheKey) {
  const tx = db.transaction(PDF_IDB_STORE, 'readwrite');
  tx.objectStore(PDF_IDB_STORE).delete(cacheKey);
}

/** Evict all IDB PDF entries older than TTL */
async function evictExpiredPdfs(db) {
  const now = Date.now();
  const tx = db.transaction(PDF_IDB_STORE, 'readwrite');
  const store = tx.objectStore(PDF_IDB_STORE);
  const req = store.openCursor();
  req.onsuccess = (e) => {
    const cursor = e.target.result;
    if (!cursor) return;
    const entry = cursor.value;
    if (entry.key !== '__cryptokey__' && entry.cachedAt && (now - entry.cachedAt) > PDF_CACHE_TTL_MS) {
      cursor.delete();
    }
    cursor.continue();
  };
}

/**
 * Fetch and cache a cross-origin PDF (Firebase/Cloudinary signed URL)
 * Encrypts bytes into IDB. Returns decrypted Response.
 */
async function handleEncryptedPdfFetch(originalUrl) {
  const db = await openPdfDb();
  const cryptoKey = await getOrCreateCryptoKey(db);
  const cacheKey = originalUrl; // use full URL as key

  // Evict stale entries opportunistically
  evictExpiredPdfs(db);

  // Check IDB cache
  const cached = await getPdfFromIdb(db, cacheKey);
  if (cached) {
    if ((Date.now() - cached.cachedAt) < PDF_CACHE_TTL_MS) {
      try {
        const decrypted = await decryptPdf(cryptoKey, cached.iv, cached.data);
        return new Response(decrypted, {
          headers: { 'Content-Type': cached.contentType || 'application/pdf' }
        });
      } catch {
        await deletePdfFromIdb(db, cacheKey); // corrupt entry
      }
    } else {
      await deletePdfFromIdb(db, cacheKey); // expired
    }
  }

  // Fetch fresh
  let networkResponse;
  try {
    networkResponse = await fetch(originalUrl, { mode: 'cors' });
  } catch {
    return new Response('PDF unavailable offline', { status: 503 });
  }

  if (!networkResponse.ok) return networkResponse;

  const buffer = await networkResponse.clone().arrayBuffer();
  const contentType = networkResponse.headers.get('Content-Type') || 'application/octet-stream';
  const encrypted = await encryptPdf(cryptoKey, buffer);
  await storePdfInIdb(db, cacheKey, encrypted, contentType);

  return new Response(buffer, { headers: { 'Content-Type': contentType } });
}
// Alias for clarity — handles ALL file types, not just PDFs
const handleEncryptedFileFetch = handleEncryptedPdfFetch;
// ==================== END ENCRYPTED FILE CACHE ====================

// Precache offline fallback and generated hashed bundle files with static shell.
const PRECACHE_URLS = [
  '/offline',
  '/static/manifest.json',
  '/static/images/android-chrome-192x192.png',
  '/static/images/android-chrome-512x512.png',
  '/static/images/apple-touch-icon.png',
  '/static/images/logo.png',
  '/static/screenshots/p_screenshot_1.png',
  '/static/screenshots/pc_screenshot_1.png',
  '/static/widget/template.json',
  '/static/widget/data.json',
  // Apple Design System & Core Stylesheets
  '/static/css/tokens.css?v=20261227_a11y',
  '/static/css/apple-ds.css?v=20261213_layout1',
  '/static/css/apple-card.css',
  '/static/css/tailwind.min.css',
  '/static/css/abhihub-select.css',
  '/static/css/overlay-system.css',
  '/static/css/study-pass.css',
  '/static/css/pipeline/01_tokens.css',
  '/static/css/pipeline/02_base.css',
  '/static/css/pipeline/03_components.css',
  '/static/css/pipeline/04_layout.css',
  '/static/css/pipeline/05_utilities.css',
  '/static/css/pipeline/app-shell.css',
  '/static/css/pipeline/notification-bell.css',
  '/static/css/pipeline/pwa-install.css',
  '/static/premium/css/style.css',
  '/static/css/app-shell-frame.css',
  '/static/css/page-transition.css',
  // Apple Design System & Core Scripts
  '/static/js/page-transition.js',
  '/static/js/nav-feedback.js',
  '/static/js/breakpoints.js?v=20261124_bp',
  '/static/js/utils.js?v=20261124_utils',
  '/static/js/apple-ds.js?v=20261128_ds',
  '/static/js/exam_paper_modal.js?v=20261129',
  '/static/js/app-shell.js',
  '/static/js/bridge.js',
  '/static/js/inline-handler-compat.js',
  '/static/js/security.js',
  '/static/js/idb-sync-store.js',
  '/static/js/feature_tracker.js',
  '/static/js/abhihub-select.js',
  '/static/js/overlay-manager.js',
  '/static/js/access-gates.js',
  '/static/js/push-notifications.js',
  '/static/js/analytics-helper.js',
  '/static/js/guide_engine.js',
  '/static/premium/js/script.js',
];

// Paths that should NEVER be cached (security-sensitive)
const NEVER_CACHE_PATTERNS = [
  /\/api\/(?!profile-status|view-doc)/,  // block all /api/ except profile-status and view-doc
  /\/auth\//,
  /\/login/,
  /\/logout/,
  /\/signup/,
  /\/upload/,
  /\/admin/,
  /\/session/,
  /\/password/,
  /\/token/,
  /\/premium\/share-receiver/
];

// Lightweight API responses to cache with stale-while-revalidate (short TTL)
const CACHEABLE_API_PATHS = [
  '/api/profile-status',
];
const API_CACHE = `abhihub-api-${CACHE_VERSION}`;
const API_CACHE_TTL_MS = 5 * 60 * 1000; // 5 minutes

// File extensions eligible for caching
const CACHEABLE_EXTENSIONS = [
  '.html', '.css', '.js', '.json',
  '.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.ico',
  '.woff', '.woff2', '.ttf', '.eot',
  '.pdf'
];

// Maximum cache sizes
const MAX_DYNAMIC_CACHE_ITEMS = 50;
const MAX_IMAGE_CACHE_ITEMS = 100;

/**
 * Check if a request should never be cached
 */
function shouldNeverCache(url) {
  return NEVER_CACHE_PATTERNS.some(pattern => pattern.test(url.pathname));
}

/**
 * Check if a URL is cacheable based on extension
 */
function isCacheableUrl(url) {
  const pathname = url.pathname.toLowerCase();
  return CACHEABLE_EXTENSIONS.some(ext => pathname.endsWith(ext));
}

// All file types to cache for user access
const USER_FILE_EXTS = new Set([
  '.pdf', '.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.ico',
  '.doc', '.docx', '.ppt', '.pptx', '.xls', '.xlsx', '.txt',
  '.zip', '.rar', '.7z'
]);

/**
 * Check if URL is an image
 */
function isImageUrl(url) {
  const imageExts = ['.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.ico'];
  return imageExts.some(ext => url.pathname.toLowerCase().endsWith(ext));
}

/**
 * Check if URL is a user-accessible file (any type we cache)
 */
function isUserFile(url) {
  const p = url.pathname.toLowerCase();
  return Array.from(USER_FILE_EXTS).some(ext => p.endsWith(ext));
}

/**
 * Check if cross-origin URL is a Firebase/Cloudinary file
 */
function isCrossOriginFile(url) {
  // Cloudinary: res.cloudinary.com, Firebase Storage, or signed URL patterns
  return isUserFile(url)
    || url.hostname.includes('cloudinary.com')
    || url.hostname.includes('firebasestorage.googleapis.com')
    || url.hostname.includes('storage.googleapis.com')
    || url.searchParams.has('alt')
    || url.pathname.includes('/object/');
}

/**
 * Limit cache size by removing oldest entries
 */
async function limitCacheSize(cacheName, maxItems) {
  const cache = await caches.open(cacheName);
  const keys = await cache.keys();
  if (keys.length > maxItems) {
    // Remove oldest entries (first in cache)
    const deleteCount = keys.length - maxItems;
    for (let i = 0; i < deleteCount; i++) {
      await cache.delete(keys[i]);
    }
  }
}

// ==================== INSTALL EVENT ====================
self.addEventListener('install', (event) => {
  console.log('[SW] Installing version:', CACHE_VERSION);

  event.waitUntil(
    (async () => {
      try {
        const manifestResponse = await fetch('/app-assets-manifest.json', { cache: 'no-store' });
        if (!manifestResponse.ok) {
          throw new Error(`Asset manifest request failed: HTTP ${manifestResponse.status}`);
        }
        const manifest = await manifestResponse.json();
        if (!manifest || !Array.isArray(manifest.assets) || manifest.assets.length === 0) {
          throw new Error('Asset manifest did not contain the release asset list');
        }
        const staticAssets = (manifest.assets || []).filter(asset => {
          try {
            const pathname = new URL(asset, self.location.origin).pathname;
            const isBundle = pathname.startsWith('/static/js/bundles/');
            return pathname.startsWith('/static/') && pathname !== '/static/js/bundles/manifest.json' && (!isBundle || /\.[0-9a-f]{12}\.min\.js$/i.test(pathname));
          } catch (_) { return false; }
        });
        const assets = [...new Set([
          ...PRECACHE_URLS,
          ...staticAssets
        ])];
        const cache = await caches.open(STATIC_CACHE);
        console.log(`[SW] Precaching ${assets.length} app assets`);
        await precacheUrls(cache, assets);
        console.log('[SW] Install complete; activating updated worker');
        await self.skipWaiting();
      } catch (error) {
        // Reject install so the browser keeps the current worker and its caches.
        // A later update check can retry the incomplete release.
        console.error('[SW] Install failed; retaining current offline version:', error);
        throw error;
      }
    })()
  );
});

async function precacheUrls(cache, urls) {
  let next = 0;
  const worker = async () => {
    while (next < urls.length) {
      const url = urls[next++];
      try {
        const parsedUrl = new URL(url, self.location.origin);
        const isStaticCode = parsedUrl.pathname.startsWith('/static/') &&
          (parsedUrl.pathname.endsWith('.js') || parsedUrl.pathname.endsWith('.mjs') || parsedUrl.pathname.endsWith('.css'));
        const key = isStaticCode ? staticCodeCacheKey(new Request(parsedUrl.href)) : url;
        const existing = await cache.match(key);
        const existingType = existing && (existing.headers.get('Content-Type') || '').toLowerCase();
        const existingIsValid = existing && existing.ok &&
          (!isStaticCode || !existingType.includes('text/html'));

        // A release cache is immutable once populated. Reuse its valid files;
        // a version bump creates a fresh cache, while a missing/corrupt file is
        // fetched here before the new worker can activate.
        if (existingIsValid) continue;

        // A new service worker version is the release signal for unversioned
        // assets. Bypass the browser HTTP cache so each release stores fresh code.
        const response = await fetch(new Request(url, { cache: 'reload', credentials: 'same-origin' }));
        if (!response.ok) throw new Error(`HTTP ${response.status} while caching ${url}`);
        await cache.put(key, response);
      } catch (err) {
        console.error(`[SW] Required app asset failed to cache: ${url}`, err);
        throw err;
      }
    }
  };
  await Promise.all(Array.from({ length: Math.min(6, urls.length) }, worker));
}

// ==================== ACTIVATE EVENT ====================
self.addEventListener('activate', (event) => {
  console.log('[SW] Activating version:', CACHE_VERSION);

  event.waitUntil(
    caches.keys()
      .then(async (cacheNames) => {
        // Preserve any PDF.js files already cached by the previous service worker.
        const permanentPdfCache = await caches.open(PDFJS_CACHE);
        const oldAssetCaches = cacheNames.filter(name =>
          name.startsWith('abhihub-static-') || name.startsWith('abhihub-dynamic-')
        );
        for (const name of oldAssetCaches) {
          const oldCache = await caches.open(name);
          for (const request of await oldCache.keys()) {
            const assetUrl = new URL(request.url);
            if (!assetUrl.pathname.startsWith('/static/pdfjs-')) continue;
            const key = pdfJsCacheKey(request);
            if (!(await permanentPdfCache.match(key))) {
              const response = await oldCache.match(request);
              if (response) await permanentPdfCache.put(key, response);
            }
          }
        }

        const retainedCaches = new Set([STATIC_CACHE, DYNAMIC_CACHE, IMAGE_CACHE, API_CACHE]);
        const oldAppCaches = cacheNames.filter(name =>
          name.startsWith('abhihub-') &&
          !retainedCaches.has(name) &&
          name !== PDFJS_CACHE && name !== AI_MODEL_CACHE && !name.startsWith('webllm')
        );

        // Carry offline pages, images, and runtime assets forward before any old
        // cache is removed. New release files already in the target cache win.
        for (const oldName of oldAppCaches) {
          const targetName = oldName.startsWith('abhihub-static-') ? STATIC_CACHE
            : oldName.startsWith('abhihub-images-') ? IMAGE_CACHE
              : oldName.startsWith('abhihub-api-') ? API_CACHE
                : DYNAMIC_CACHE;
          const oldCache = await caches.open(oldName);
          const targetCache = await caches.open(targetName);
          for (const request of await oldCache.keys()) {
            const targetKey = targetName === STATIC_CACHE && isStaticCodeRequest(request)
              ? staticCodeCacheKey(request)
              : request;
            if (await targetCache.match(targetKey)) continue;
            const response = await oldCache.match(request);
            if (response) await targetCache.put(targetKey, response);
          }
        }

        // Delete prior versions only after the new release was fully precached
        // and its offline data has been copied successfully.
        return Promise.all(oldAppCaches.map(name => {
          console.log('[SW] Deleting replaced cache:', name);
          return caches.delete(name);
        }));
      })
      .then(() => new Promise((resolve) => {
        // Remove legacy private-file entries now that private bytes are no
        // longer persisted in the service worker.
        const request = indexedDB.deleteDatabase(PDF_IDB_NAME);
        request.onsuccess = request.onerror = request.onblocked = resolve;
      }))
      .then(async () => {
        if (self.registration && self.registration.navigationPreload) {
          try {
            await self.registration.navigationPreload.enable();
            console.log('[SW] Navigation preload enabled');
          } catch (e) {
            console.warn('[SW] Navigation preload failed to enable:', e);
          }
        }
      })
      .then(() => {
        console.log('[SW] Activation complete');
        return self.clients.claim();
      })
  );
});

/**
 * Check if request is for WebLLM model weights, WASM, or MLC CDN
 */
function isAiModelAsset(url) {
  const p = url.pathname.toLowerCase();
  const host = url.hostname.toLowerCase();
  return (
    p.endsWith('.wasm') ||
    p.endsWith('.bin') ||
    p.endsWith('.safetensors') ||
    p.includes('ndarray-cache') ||
    p.includes('mlc-chat-config') ||
    p.includes('tokenizer') ||
    host.includes('huggingface.co') ||
    host.includes('mlc.ai') ||
    host.includes('esm.run') ||
    (host.includes('jsdelivr.net') && p.includes('web-llm'))
  );
}

/**
 * Handle WebLLM AI model asset caching (Cache-First strategy)
 */
async function handleAiModelFetch(request) {
  // Check primary AI model cache and standard WebLLM cache
  const aiCache = await caches.open(AI_MODEL_CACHE);
  let cachedResponse = await aiCache.match(request);
  if (cachedResponse) return cachedResponse;

  try {
    const webllmCache = await caches.open('webllm/model');
    cachedResponse = await webllmCache.match(request);
    if (cachedResponse) return cachedResponse;
  } catch (e) {}

  try {
    const networkResponse = await fetch(request, { mode: 'cors' }).catch(() => fetch(request));
    if (networkResponse && (networkResponse.ok || networkResponse.type === 'opaque')) {
      aiCache.put(request, networkResponse.clone()).catch(() => {});
      try {
        const webllmCache = await caches.open('webllm/model');
        webllmCache.put(request, networkResponse.clone()).catch(() => {});
      } catch (e) {}
    }
    return networkResponse;
  } catch (err) {
    if (cachedResponse) return cachedResponse;
    throw err;
  }
}

// ==================== PERSISTENT BACKGROUND AI MODEL DOWNLOADER ====================
let activeAiPrecache = null;

async function broadcastToClients(msg) {
  try {
    const allClients = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
    for (const client of allClients) {
      client.postMessage(msg);
    }
  } catch (e) {}
}

async function startAiModelPrecache(modelId, baseUrl) {
  if (activeAiPrecache && activeAiPrecache.modelId === modelId && activeAiPrecache.status === 'downloading') {
    broadcastToClients({ type: 'AI_MODEL_PRECACHE_PROGRESS', payload: activeAiPrecache });
    return;
  }

  activeAiPrecache = {
    modelId,
    status: 'downloading',
    progress: 0,
    text: 'Connecting to model repository in background...'
  };

  broadcastToClients({ type: 'AI_MODEL_PRECACHE_PROGRESS', payload: activeAiPrecache });

  try {
    const cache = await caches.open(AI_MODEL_CACHE);
    const webllmCache = await caches.open('webllm/model');

    // 1. Fetch & Cache Manifest
    const manifestUrl = `${baseUrl}/ndarray-cache.json`;
    let manifestRes = await cache.match(manifestUrl);
    if (!manifestRes) {
      manifestRes = await fetch(manifestUrl, { mode: 'cors' });
      if (manifestRes.ok) {
        await cache.put(manifestUrl, manifestRes.clone());
        await webllmCache.put(manifestUrl, manifestRes.clone());
      }
    }

    if (!manifestRes || !manifestRes.ok) {
      throw new Error('Unable to connect to model manifest');
    }

    const manifest = await manifestRes.json();
    const records = manifest.records || [];
    
    // Additional ancillary files (config, tokenizers)
    const ancillaryFiles = [
      'mlc-chat-config.json',
      'tokenizer.json',
      'tokenizer_config.json',
      'vocab.json',
      'merges.txt',
      'special_tokens_map.json'
    ];

    const totalRecords = records.length + ancillaryFiles.length;
    let completed = 0;

    // 2. Fetch ancillary files in parallel
    await Promise.all(ancillaryFiles.map(async (file) => {
      const fileUrl = `${baseUrl}/${file}`;
      const existing = await cache.match(fileUrl);
      if (!existing) {
        try {
          const res = await fetch(fileUrl, { mode: 'cors' });
          if (res.ok) {
            await cache.put(fileUrl, res.clone());
            await webllmCache.put(fileUrl, res.clone());
          }
        } catch (e) {}
      }
      completed++;
      const pct = Math.round((completed / totalRecords) * 100);
      activeAiPrecache.progress = pct;
      activeAiPrecache.text = `Caching model metadata (${completed}/${totalRecords})...`;
      broadcastToClients({ type: 'AI_MODEL_PRECACHE_PROGRESS', payload: activeAiPrecache });
    }));

    // 3. Download shards in parallel batches (concurrency = 8) for maximum download speed
    const CONCURRENCY = 8;
    const shardUrls = [];
    for (const rec of records) {
      const shardPath = rec.dataPath || rec.name;
      if (shardPath) shardUrls.push(`${baseUrl}/${shardPath}`);
    }

    let shardIndex = 0;
    async function worker() {
      while (shardIndex < shardUrls.length) {
        const idx = shardIndex++;
        const sUrl = shardUrls[idx];
        const existing = await cache.match(sUrl);
        if (!existing) {
          try {
            const shardRes = await fetch(sUrl, { mode: 'cors' });
            if (shardRes.ok) {
              await cache.put(sUrl, shardRes.clone());
              await webllmCache.put(sUrl, shardRes.clone());
            }
          } catch (e) {}
        }
        completed++;
        const pct = Math.round((completed / totalRecords) * 100);
        activeAiPrecache.progress = pct;
        activeAiPrecache.text = `Downloading model shard ${completed}/${totalRecords} (${pct}%)...`;
        broadcastToClients({ type: 'AI_MODEL_PRECACHE_PROGRESS', payload: activeAiPrecache });
      }
    }

    const workers = [];
    for (let i = 0; i < CONCURRENCY; i++) {
      workers.push(worker());
    }
    await Promise.all(workers);

    activeAiPrecache.status = 'ready';
    activeAiPrecache.progress = 100;
    activeAiPrecache.text = 'Model cached permanently on device!';
    broadcastToClients({ type: 'AI_MODEL_PRECACHE_PROGRESS', payload: activeAiPrecache });
  } catch (err) {
    activeAiPrecache.status = 'error';
    activeAiPrecache.text = `Download notice: ${err.message}`;
    broadcastToClients({ type: 'AI_MODEL_PRECACHE_PROGRESS', payload: activeAiPrecache });
  }
}

self.addEventListener('message', async (event) => {
  const { type, payload } = event.data || {};
  if (type === 'START_AI_MODEL_PRECACHE') {
    startAiModelPrecache(payload.modelId, payload.baseUrl);
  } else if (type === 'GET_AI_MODEL_CACHE_STATUS') {
    if (activeAiPrecache) {
      event.source?.postMessage({ type: 'AI_MODEL_PRECACHE_PROGRESS', payload: activeAiPrecache });
    }
  } else if (type === 'CLEAR_AI_MODEL_CACHE') {
    await caches.delete(AI_MODEL_CACHE);
    await caches.delete('webllm/model').catch(() => {});
    await caches.delete('webllm/wasm').catch(() => {});
    await caches.delete('webllm/config').catch(() => {});
    activeAiPrecache = null;
    event.source?.postMessage({ type: 'AI_MODEL_CACHE_CLEARED', success: true });
  }
});

// ==================== FETCH EVENT ====================
self.addEventListener('fetch', (event) => {
  const { request } = event;
  const url = new URL(request.url);

  // Skip non-GET requests (POST, PUT, DELETE should never be cached)
  if (request.method !== 'GET') {
    return;
  }

  // 1. Intercept AI Model Weights & WASM (Cache-First for permanent local device residency)
  if (isAiModelAsset(url)) {
    event.respondWith(handleAiModelFetch(request));
    return;
  }

  // Cross-origin cloud storage (Cloudinary, Firebase) requests bypass the SW
  // so the browser network stack can natively handle CORS, HTTP Range requests,
  // 206 Partial Content streaming, and CDN cache validators without interference.
  if (url.origin !== self.location.origin) {
    return;
  }

  // Document delivery and authorization endpoints bypass the SW to ensure
  // authorization headers/cookies, range requests, and 302 redirects are handled natively.
  if (url.pathname.startsWith('/api/view-doc/') || url.pathname.startsWith('/api/documents/')) {
    return;
  }

  // Skip chrome extensions and dev tools
  if (url.protocol === 'chrome-extension:' || url.pathname.includes('__')) {
    return;
  }

  // Never cache security-sensitive endpoints - bypass SW directly
  if (shouldNeverCache(url)) {
    return;
  }

  // Keep Mozilla PDF.js viewer code and its supporting assets in a stable cache
  // separate from versioned app caches. Viewer query strings contain PDF tokens,
  // so the HTML is stored under its clean path only.
  if (url.pathname.startsWith('/static/pdfjs-')) {
    event.respondWith(handlePermanentPdfJsRequest(request));
    return;
  }

  // Cacheable API endpoints (profile-status etc.) — stale-while-revalidate
  if (CACHEABLE_API_PATHS.some(p => url.pathname === p)) {
    event.respondWith(handleCacheableApiRequest(request));
    return;
  }

  // Static images and icons (app UI) -> standard image cache
  if (url.pathname.startsWith('/static/images/') || url.pathname === '/favicon.ico' || (isImageUrl(url) && url.pathname.startsWith('/static/'))) {
    event.respondWith(handleImageRequest(request));
    return;
  }

  // User uploaded files on the origin (non-static) bypass the service worker
  // to ensure server-side access control, ETag validators, and Range requests work cleanly.
  if (isUserFile(url) && !url.pathname.startsWith('/static/')) {
    return;
  }

  // Handle navigation requests
  if (request.mode === 'navigate') {
    if (url.pathname === '/app-shell') {
      event.respondWith(handleAppShellRequest(request));
      return;
    }
    event.respondWith(
      (async () => {
        // Try navigation preload first
        try {
          const preloadResponse = await event.preloadResponse;
          if (preloadResponse) {
            const ct = preloadResponse.headers.get('Content-Type') || '';
            if (preloadResponse.ok && !preloadResponse.redirected && ct.includes('text/html')) {
              const dynamicCache = await caches.open(DYNAMIC_CACHE);
              await dynamicCache.put(request, preloadResponse.clone());
            }
            return preloadResponse;
          }
        } catch {}
        return handleNavigationRequest(request);
      })()
    );
    return;
  }

  // Handle other requests
  // /api/view-doc/ image endpoints: bypass SW cache entirely, go direct to network.
  if (url.pathname.startsWith('/api/view-doc/') && isImageUrl(url)) {
    event.respondWith(fetch(request));
    return;
  }

  // Static code: serve the device copy first. A new CACHE_VERSION causes the
  // install step to fetch the latest assets and removes the previous release cache.
  if (url.pathname.startsWith('/static/') && (url.pathname.endsWith('.js') || url.pathname.endsWith('.mjs') || url.pathname.endsWith('.css'))) {
    event.respondWith(handleStaticCodeRequest(request));
    return;
  }

  // Non-static code endpoints retain network-first behavior.
  if (url.pathname.endsWith('.js') || url.pathname.endsWith('.mjs') || url.pathname.endsWith('.css')) {
    event.respondWith(handleNetworkFirstRequest(request));
    return;
  }

  event.respondWith(handleStandardRequest(request));
});

/**
 * Handle image requests with stale-while-revalidate
 */
async function handleImageRequest(request) {
  const cache = await caches.open(IMAGE_CACHE);
  const cachedResponse = await cache.match(request, { ignoreSearch: true });
  if (cachedResponse) {
    return cachedResponse;
  }

  // The install precache stores core app images in STATIC_CACHE.
  const staticCache = await caches.open(STATIC_CACHE);
  const precachedImage = await staticCache.match(request, { ignoreSearch: true });
  if (precachedImage) return precachedImage;

  try {
    const networkResponse = await fetch(request);
    if (networkResponse.ok) {
      await cache.put(request, networkResponse.clone());
      await limitCacheSize(IMAGE_CACHE, MAX_IMAGE_CACHE_ITEMS);
    }
    return networkResponse;
  } catch {
    return new Response('', { status: 404, statusText: 'Image not found' });
  }
}

/**
 * Handle PDF requests with cache-first strategy
 */
async function handlePdfRequest(request) {
  const cache = await caches.open(DYNAMIC_CACHE);
  const cachedResponse = await cache.match(request, { ignoreSearch: true });

  if (cachedResponse) {
    // Update cache in background
    fetch(request).then(async (networkResponse) => {
      if (networkResponse.ok) {
        await cache.put(request, networkResponse.clone());
      }
    }).catch(() => { });
    return cachedResponse;
  }

  try {
    const networkResponse = await fetch(request);
    if (networkResponse.ok) {
      await cache.put(request, networkResponse.clone());
      await limitCacheSize(DYNAMIC_CACHE, MAX_DYNAMIC_CACHE_ITEMS);
    }
    return networkResponse;
  } catch (error) {
    return new Response('PDF not available offline', {
      status: 503,
      statusText: 'Service Unavailable',
      headers: { 'Content-Type': 'text/plain' }
    });
  }
}

/**
 * Handle App Shell navigation requests:
 * Network-first runtime caching. Only caches 200 non-redirected responses.
 * Offline fallback: cached shell HTML or /offline fallback page.
 */
async function handleAppShellRequest(request) {
  const cache = await caches.open(DYNAMIC_CACHE);
  try {
    const networkResponse = await fetch(request);
    // Runtime-cache only 200 non-redirected responses
    if (networkResponse && networkResponse.status === 200 && !networkResponse.redirected) {
      await cache.put(request, networkResponse.clone());
      await cache.put('/app-shell', networkResponse.clone());
    }
    return networkResponse;
  } catch (err) {
    const cached = (await cache.match(request, { ignoreSearch: true })) || (await cache.match('/app-shell'));
    if (cached) {
      return cached;
    }
    return getUnifiedOfflineResponse();
  }
}

async function getUnifiedOfflineResponse() {
  const offlinePage = await caches.match('/offline');
  if (offlinePage) {
    return offlinePage;
  }
  return new Response(
    `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Offline · AbhiHub</title>
  <link rel="icon" href="/static/images/android-chrome-192x192.png">
  <style>
    :root {
      --bg: #090d16;
      --card-bg: rgba(22, 30, 46, 0.9);
      --card-border: rgba(255, 255, 255, 0.1);
      --text: #f8fafc;
      --text-muted: #94a3b8;
      --primary: #3b82f6;
      --primary-hover: #2563eb;
      --btn-secondary: rgba(255, 255, 255, 0.08);
      --btn-secondary-hover: rgba(255, 255, 255, 0.14);
      --badge-bg: rgba(239, 68, 68, 0.15);
      --badge-text: #f87171;
      --badge-border: rgba(239, 68, 68, 0.3);
    }
    @media (prefers-color-scheme: light) {
      :root {
        --bg: #f8fafc;
        --card-bg: #ffffff;
        --card-border: #e2e8f0;
        --text: #0f172a;
        --text-muted: #64748b;
        --primary: #2563eb;
        --primary-hover: #1d4ed8;
        --btn-secondary: #f1f5f9;
        --btn-secondary-hover: #e2e8f0;
        --badge-bg: #fee2e2;
        --badge-text: #dc2626;
        --badge-border: #fca5a5;
      }
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      background: var(--bg);
      color: var(--text);
      min-height: 100vh;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      padding: 1.5rem;
      text-align: center;
    }
    .offline-card {
      background: var(--card-bg);
      border: 1px solid var(--card-border);
      backdrop-filter: blur(16px);
      -webkit-backdrop-filter: blur(16px);
      border-radius: 24px;
      padding: 2.5rem 2rem;
      max-width: 460px;
      width: 100%;
      box-shadow: 0 20px 40px rgba(0, 0, 0, 0.2);
    }
    .icon-container {
      width: 72px;
      height: 72px;
      border-radius: 50%;
      background: var(--badge-bg);
      border: 1px solid var(--badge-border);
      display: inline-flex;
      align-items: center;
      justify-content: center;
      margin-bottom: 1.25rem;
      position: relative;
    }
    .pulse-dot {
      position: absolute;
      top: 4px;
      right: 4px;
      width: 12px;
      height: 12px;
      border-radius: 50%;
      background: #ef4444;
      box-shadow: 0 0 0 0 rgba(239, 68, 68, 0.7);
      animation: pulse 2s infinite;
    }
    @keyframes pulse {
      0% { transform: scale(0.95); box-shadow: 0 0 0 0 rgba(239, 68, 68, 0.7); }
      70% { transform: scale(1); box-shadow: 0 0 0 8px rgba(239, 68, 68, 0); }
      100% { transform: scale(0.95); box-shadow: 0 0 0 0 rgba(239, 68, 68, 0); }
    }
    .status-badge {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 4px 12px;
      border-radius: 999px;
      background: var(--badge-bg);
      color: var(--badge-text);
      border: 1px solid var(--badge-border);
      font-size: 0.75rem;
      font-weight: 700;
      margin-bottom: 1rem;
      text-transform: uppercase;
      letter-spacing: 0.05em;
    }
    h1 {
      font-size: 1.6rem;
      font-weight: 800;
      margin-bottom: 0.6rem;
      letter-spacing: -0.02em;
    }
    p {
      color: var(--text-muted);
      font-size: 0.92rem;
      line-height: 1.5;
      margin-bottom: 1.75rem;
    }
    .actions-grid {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 0.75rem;
      margin-bottom: 1.5rem;
    }
    .btn {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 0.4rem;
      padding: 0.75rem 1rem;
      border-radius: 12px;
      font-size: 0.88rem;
      font-weight: 700;
      cursor: pointer;
      text-decoration: none;
      transition: all 0.2s ease;
      border: none;
    }
    .btn-primary {
      background: var(--primary);
      color: #ffffff;
      box-shadow: 0 4px 12px rgba(37, 99, 235, 0.3);
    }
    .btn-primary:hover {
      background: var(--primary-hover);
      transform: translateY(-1px);
    }
    .btn-secondary {
      background: var(--btn-secondary);
      color: var(--text);
      border: 1px solid var(--card-border);
    }
    .btn-secondary:hover {
      background: var(--btn-secondary-hover);
      transform: translateY(-1px);
    }
    .btn-full {
      grid-column: span 2;
    }
    .online-toast {
      display: none;
      position: fixed;
      top: 20px;
      left: 50%;
      transform: translateX(-50%);
      background: #10b981;
      color: #ffffff;
      padding: 0.6rem 1.25rem;
      border-radius: 999px;
      font-size: 0.85rem;
      font-weight: 700;
      box-shadow: 0 10px 25px rgba(16, 185, 129, 0.35);
      z-index: 9999;
    }
  </style>
</head>
<body>
  <div id="onlineToast" class="online-toast">🟢 Back Online! Resuming your study session...</div>

  <div class="offline-card">
    <div class="icon-container">
      <svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="#ef4444" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <line x1="1" y1="1" x2="23" y2="23"></line>
        <path d="M16.72 11.06A10.94 10.94 0 0 1 19 12.55"></path>
        <path d="M5 12.55a10.94 10.94 0 0 1 5.17-2.39"></path>
        <path d="M10.71 5.05A16 16 0 0 1 22.58 9"></path>
        <path d="M1.42 9a15.91 15.91 0 0 1 4.7-2.88"></path>
        <path d="M8.53 16.11a6 6 0 0 1 6.95 0"></path>
        <line x1="12" y1="20" x2="12.01" y2="20"></line>
      </svg>
      <div class="pulse-dot"></div>
    </div>

    <div>
      <span class="status-badge">No Internet Connection</span>
    </div>

    <h1>You're Offline</h1>
    <p>AbhiHub is disconnected from the internet. Don't worry — previously viewed study notes and your dashboard remain accessible from your device cache.</p>

    <div class="actions-grid">
      <button class="btn btn-primary" onclick="retryConnection(event)">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="23 4 23 10 17 10"></polyline><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"></path></svg>
        Try Again
      </button>
      <a href="/dashboard" class="btn btn-secondary">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"></path><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"></path></svg>
        Dashboard
      </a>
      <button class="btn btn-secondary btn-full" onclick="goBack()">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="19" y1="12" x2="5" y2="12"></line><polyline points="12 19 5 12 12 5"></polyline></svg>
        Return to Previous Page
      </button>
    </div>
  </div>

  <script>
    function retryConnection(e) {
      if (e && e.currentTarget) e.currentTarget.innerText = "Reconnecting...";
      setTimeout(() => { window.location.reload(); }, 600);
    }
    function goBack() {
      if (window.history.length > 1) {
        window.history.back();
      } else {
        window.location.href = '/dashboard';
      }
    }
    let _onlineReloading = false;
    let _onlineTimer = null;
    function onOnlineDetected() {
      if (_onlineReloading) return;
      _onlineReloading = true;
      if (_onlineTimer) { clearInterval(_onlineTimer); _onlineTimer = null; }
      const toast = document.getElementById('onlineToast');
      if (toast) toast.style.display = 'block';
      setTimeout(() => { window.location.reload(); }, 1200);
    }
    window.addEventListener('online', onOnlineDetected);
    _onlineTimer = setInterval(() => {
      if (navigator.onLine && !document.hidden) {
        fetch('/static/manifest.json', { method: 'HEAD', cache: 'no-store' })
          .then(r => { if (r.ok) onOnlineDetected(); })
          .catch(() => {});
      }
    }, 30000);
  </script>
</body>
</html>`,
    { headers: { 'Content-Type': 'text/html; charset=utf-8' } }
  );
}

/**
 * Handle navigation requests — stale-while-revalidate for offline-first UX.
 * Serves cached page immediately, refreshes cache in background.
 */
async function handleNavigationRequest(request) {
  // Query parameters drive search, filters, pagination, and embedded app routes.
  // Check any active cache (STATIC_CACHE or DYNAMIC_CACHE)
  let cachedResponse = await caches.match(request);
  if (!cachedResponse) {
    cachedResponse = await caches.match(request, { ignoreSearch: true });
  }
  if (!cachedResponse) {
    try {
      const url = new URL(request.url);
      cachedResponse = await caches.match(url.pathname, { ignoreSearch: true });
    } catch (_) {}
  }

  // Serve cached immediately if available; skip background refresh if < 5 min old
  if (cachedResponse) {
    const cachedType = cachedResponse.headers.get('Content-Type') || '';
    if (cachedType.includes('text/html')) {
      const dateHeader = cachedResponse.headers.get('Date');
      const ageMs = dateHeader ? (Date.now() - new Date(dateHeader).getTime()) : Infinity;
      if (ageMs >= 0 && ageMs < 300000) {
        return cachedResponse;
      }
      fetch(request).then(async (networkResponse) => {
        const ct = networkResponse.headers.get('Content-Type') || '';
        if (networkResponse.ok && !networkResponse.redirected && ct.includes('text/html')) {
          const dynamicCache = await caches.open(DYNAMIC_CACHE);
          await dynamicCache.put(request, networkResponse.clone());
        }
      }).catch(() => null);
      return cachedResponse;
    }
  }

  // No cache — wait for network
  const networkResponse = await fetch(request).then(async (res) => {
    const ct = res.headers.get('Content-Type') || '';
    if (res.ok && !res.redirected && ct.includes('text/html')) {
      const dynamicCache = await caches.open(DYNAMIC_CACHE);
      await dynamicCache.put(request, res.clone());
    }
    return res;
  }).catch(() => null);
  if (networkResponse) return networkResponse;

  // Offline fallback: serve cached app shell (/home, /study-kit, /library, /app-shell, /) before /offline page
  for (const shellPath of ['/home', '/study-kit', '/library', '/app-shell', '/']) {
    const shellCached = await caches.match(shellPath, { ignoreSearch: true });
    if (shellCached) return shellCached;
  }

  // Fully offline fallback — unified single offline page
  return getUnifiedOfflineResponse();
}

/**
 * Stale-while-revalidate handler for lightweight cacheable API responses.
 */
async function handleCacheableApiRequest(request) {
  const cache = await caches.open(API_CACHE);
  const cacheKey = request.url;
  const cachedResponse = await cache.match(cacheKey);

  // Refresh in background
  const networkFetch = fetch(request, { credentials: 'same-origin' }).then(async (networkResponse) => {
    if (networkResponse.ok) {
      await cache.put(cacheKey, networkResponse.clone());
    }
    return networkResponse;
  }).catch(() => null);

  // Serve stale immediately if available
  if (cachedResponse) {
    return cachedResponse;
  }

  // No cache yet — wait for network
  const networkResponse = await networkFetch;
  return networkResponse || new Response(JSON.stringify({ profile_completed: false }), {
    headers: { 'Content-Type': 'application/json' }
  });
}

/**
 * Handle static JS and CSS requests with Cache-First strategy
 */
async function handleStaticCodeRequest(request) {
  const cache = await caches.open(STATIC_CACHE);
  const cacheKey = staticCodeCacheKey(request);
  const cachedResponse = await cache.match(cacheKey);
  if (cachedResponse) return cachedResponse;

  try {
    const refreshRequest = new Request(request, { cache: 'reload' });
    const networkResponse = await fetch(refreshRequest);
    if (networkResponse && networkResponse.ok) {
      await cache.put(cacheKey, networkResponse.clone());
    }
    return networkResponse;
  } catch {
    return new Response('', { status: 404, statusText: 'Asset unavailable offline' });
  }
}

function staticCodeCacheKey(request) {
  const url = new URL(request.url);
  url.search = '';
  return new Request(url.href, { method: 'GET' });
}

function isStaticCodeRequest(request) {
  const pathname = new URL(request.url).pathname;
  return pathname.startsWith('/static/') &&
    (pathname.endsWith('.js') || pathname.endsWith('.mjs') || pathname.endsWith('.css'));
}

function pdfJsCacheKey(request) {
  const url = new URL(request.url);
  if (url.pathname.endsWith('/web/viewer.html')) url.search = '';
  return new Request(url.href, { method: 'GET' });
}

async function handlePermanentPdfJsRequest(request) {
  const cache = await caches.open(PDFJS_CACHE);
  const key = pdfJsCacheKey(request);
  const cachedResponse = await cache.match(key);
  if (cachedResponse) return cachedResponse;

  try {
    const response = await fetch(request, { cache: 'reload' });
    if (response && response.ok) await cache.put(key, response.clone());
    return response;
  } catch {
    return new Response('PDF viewer assets are not available offline yet.', {
      status: 503,
      headers: { 'Content-Type': 'text/plain; charset=utf-8' }
    });
  }
}

async function handleNetworkFirstRequest(request) {
  try {
    const networkResponse = await fetch(request);
    if (networkResponse && networkResponse.ok) {
      const cache = await caches.open(DYNAMIC_CACHE);
      cache.put(request, networkResponse.clone());
    }
    return networkResponse;
  } catch (error) {
    const cachedResponse = await caches.match(request);
    if (cachedResponse) return cachedResponse;
    return new Response('', { status: 404 });
  }
}

/**
 * Handle standard requests with stale-while-revalidate
 */
async function handleStandardRequest(request) {
  const url = new URL(request.url);

  if (!isCacheableUrl(url)) {
    return fetch(request);
  }

  const isStaticAsset = url.pathname.startsWith('/static/');
  const cacheName = isStaticAsset ? STATIC_CACHE : DYNAMIC_CACHE;
  const cache = await caches.open(cacheName);
  const cachedResponse = await cache.match(request);

  if (cachedResponse) {
    const cachedType = cachedResponse.headers.get('Content-Type') || '';
    const isJsOrCss = url.pathname.endsWith('.js') || url.pathname.endsWith('.css');
    if (isJsOrCss && cachedType.includes('text/html')) {
      await cache.delete(request);
      return fetch(request);
    }

    // Versioned static assets (?v=) or fresh static assets (< 1h) need zero background fetch
    const dateHeader = cachedResponse.headers.get('Date');
    const ageMs = dateHeader ? (Date.now() - new Date(dateHeader).getTime()) : Infinity;
    const isFreshStatic = isStaticAsset && (url.searchParams.has('v') || (ageMs >= 0 && ageMs < 3600000));
    if (!isFreshStatic) {
      fetch(request).then(async (networkResponse) => {
        if (networkResponse.ok) {
          await cache.put(request, networkResponse.clone());
          if (!isStaticAsset) await limitCacheSize(cacheName, MAX_DYNAMIC_CACHE_ITEMS);
        }
      }).catch(() => null);
    }

    return cachedResponse;
  }

  // Start background fetch
  const fetchPromise = fetch(request).then(async (networkResponse) => {
    if (networkResponse.ok && isCacheableUrl(url)) {
      await cache.put(request, networkResponse.clone());
      await limitCacheSize(cacheName, MAX_DYNAMIC_CACHE_ITEMS);
    }
    return networkResponse;
  }).catch(() => null);

  // Wait for network
  const networkResponse = await fetchPromise;
  if (networkResponse) {
    return networkResponse;
  }

  // Fallback for CSS/JS
  return new Response('', { status: 404 });
}

// ==================== MESSAGE EVENT ====================
self.addEventListener('message', (event) => {
  if (event.data) {
    switch (event.data.type) {
      case 'SKIP_WAITING':
        self.skipWaiting();
        break;

      case 'CLEAR_CACHE':
        caches.keys().then(names => {
          names.filter(name => name !== PDFJS_CACHE && name !== AI_MODEL_CACHE)
            .forEach(name => caches.delete(name));
        });
        break;

      case 'UPDATE_WIDGET':
        updateWidgetData(event.data.data);
        break;

      case 'CLEAR_USER':
        event.waitUntil((async () => {
          await caches.delete(DYNAMIC_CACHE);
          await caches.delete(API_CACHE);
          try { indexedDB.deleteDatabase(PDF_IDB_NAME); } catch (_) {}
        })());
        break;

      case 'REPRECACHE':
        event.waitUntil((async () => {
          const cache = await caches.open(STATIC_CACHE);
          await precacheUrls(cache, PRECACHE_URLS);
        })());
        break;
    }
  }
});

// ==================== BACKGROUND SYNC ====================
self.addEventListener('sync', (event) => {
  console.log('[SW] Sync event:', event.tag);

  switch (event.tag) {
    case 'sync-widget':
      event.waitUntil(syncWidgetData());
      break;
    case 'sync-offline-actions':
      event.waitUntil(syncOfflineActions());
      break;
  }
});

/**
 * Sync widget data from server
 */
async function syncWidgetData() {
  try {
    const response = await fetch('/api/widget-data');
    if (response.ok) {
      const data = await response.json();
      await updateWidgetData(data);
    }
  } catch (error) {
    console.warn('[SW] Widget sync failed:', error);
  }
}

/**
 * Update widget data in cache
 */
async function updateWidgetData(data) {
  try {
    const cache = await caches.open(STATIC_CACHE);
    const response = new Response(JSON.stringify(data), {
      headers: { 'Content-Type': 'application/json' }
    });
    await cache.put('/static/widget/data.json', response);
    console.log('[SW] Widget data updated');
  } catch (error) {
    console.error('[SW] Widget update failed:', error);
  }
}

/**
 * Sync offline queued telemetry, ad audit, and file-access events from IndexedDB
 */
async function syncOfflineActions() {
  const DB_NAME = 'AbhiHubDataStore';
  const DB_VERSION = 3;
  const STORE = 'offline_events';
  const TTL_MS = 7 * 24 * 60 * 60 * 1000;

  let db;
  try {
    db = await new Promise((resolve, reject) => {
      const req = indexedDB.open(DB_NAME, DB_VERSION);
      req.onupgradeneeded = (e) => {
        const d = e.target.result;
        if (!d.objectStoreNames.contains(STORE)) {
          const oe = d.createObjectStore(STORE, { keyPath: 'event_id' });
          try {
            oe.createIndex('type', 'type', { unique: false });
            oe.createIndex('created_at', 'created_at', { unique: false });
          } catch (_) {}
        }
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
  } catch (err) {
    console.warn('[SW] Could not open offline_events DB:', err);
    return;
  }

  const getAll = () => new Promise((resolve, reject) => {
    const tx = db.transaction(STORE, 'readonly');
    const req = tx.objectStore(STORE).getAll();
    req.onsuccess = () => resolve(req.result || []);
    req.onerror = () => reject(req.error);
  });

  const delKey = (key) => new Promise((resolve) => {
    try {
      const tx = db.transaction(STORE, 'readwrite');
      tx.objectStore(STORE).delete(key);
      tx.oncomplete = () => resolve(true);
      tx.onerror = () => resolve(false);
    } catch (_) {
      resolve(false);
    }
  });

  const shouldDrop = (status) => (status >= 200 && status < 300) || (status >= 400 && status < 500 && status !== 408 && status !== 429);

  try {
    const all = await getAll();
    if (!all.length) return;
    const now = Date.now();
    const byType = { telemetry: [], ad: [], file_access: [] };

    for (const item of all) {
      if (!item || !item.event_id) continue;
      if (item.created_at && (now - item.created_at) > TTL_MS) {
        await delKey(item.event_id);
        continue;
      }
      if (byType[item.type]) byType[item.type].push(item);
      else await delKey(item.event_id);
    }

    for (let i = 0; i < byType.telemetry.length; i += 25) {
      const chunk = byType.telemetry.slice(i, i + 25);
      const res = await fetch('/api/telemetry/track', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ events: chunk.map(c => c.payload) })
      });
      if (shouldDrop(res.status)) {
        for (const c of chunk) await delKey(c.event_id);
      } else {
        throw new Error('Retry telemetry sync');
      }
    }

    for (let i = 0; i < byType.ad.length; i += 50) {
      const chunk = byType.ad.slice(i, i + 50);
      const res = await fetch('/api/ads/track', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ events: chunk.map(c => c.payload) })
      });
      if (shouldDrop(res.status)) {
        for (const c of chunk) await delKey(c.event_id);
      } else {
        throw new Error('Retry ads sync');
      }
    }

    for (const item of byType.file_access) {
      const res = await fetch('/api/events', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(item.payload)
      });
      if (shouldDrop(res.status)) {
        await delKey(item.event_id);
      } else {
        throw new Error('Retry file_access sync');
      }
    }
  } catch (err) {
    console.warn('[SW] syncOfflineActions deferred:', err);
    throw err;
  } finally {
    try { db.close(); } catch (_) {}
  }
}

// ==================== PERIODIC SYNC ====================
self.addEventListener('periodicsync', (event) => {
  console.log('[SW] Periodic sync:', event.tag);

  if (event.tag === 'widget-update') {
    event.waitUntil(syncWidgetData());
  }
});

// ==================== WIDGET EVENTS ====================
// Handle widget install (experimental API)
self.addEventListener('widgetinstall', (event) => {
  console.log('[SW] Widget installed:', event.widget.definition.name);
  event.waitUntil(syncWidgetData());
});

// Handle widget uninstall
self.addEventListener('widgetuninstall', (event) => {
  console.log('[SW] Widget uninstalled:', event.widget.definition.name);
});

// Handle widget resume
self.addEventListener('widgetresume', (event) => {
  console.log('[SW] Widget resumed');
  event.waitUntil(syncWidgetData());
});

// Handle widget click
self.addEventListener('widgetclick', (event) => {
  console.log('[SW] Widget clicked:', event.action);

  if (event.action === 'open-app') {
    event.waitUntil(
      clients.openWindow('/dashboard')
    );
  }
});

console.log('[SW] Service Worker loaded - version:', CACHE_VERSION);

// ==================== DEPLOYMENT UPDATE MESSAGES ====================
self.addEventListener('message', (event) => {
  if (event.data) {
    switch (event.data.type) {
      case 'SKIP_WAITING':
        self.skipWaiting();
        break;

      case 'CLEAR_CACHE':
        // Clear all caches and trigger update
        caches.keys().then(names => {
          names.filter(name => name !== PDFJS_CACHE && name !== AI_MODEL_CACHE)
            .forEach(name => caches.delete(name));
        });
        // Claim clients to force refresh
        self.clients.claim();
        break;

      case 'SHOW_UPDATE_NOTIFICATION':
        // Show notification about available update
          self.registration.showNotification(
            'AbhiHub Update Available',
            {
              body: 'A new version is available. Click to refresh the app.',
              icon: '/static/images/android-chrome-192x192.png',
              badge: '/static/images/favicon-32x32.png',
              tag: 'abhihub-update',
              data: { url: '/' }
            }
          );
        break;

      case 'SHOW_INSTALL_PROMPT':
        // Show the install prompt UI
        // This is sent from the main page after beforeinstallprompt event
        event.waitUntil(
          self.registration.showNotification(
            'AbhiHub Install',
            {
              body: 'Install AbhiHub for offline access and faster loading.',
              icon: '/static/images/android-chrome-192x192.png',
              badge: '/static/images/favicon-32x32.png',
              tag: 'abhihub-install',
              data: { url: '/' }
            }
          )
        );
        break;

      default:
        break;
    }
  }
});

// ==================== PUSH NOTIFICATIONS ====================

/**
 * Handle incoming push notifications
 */
self.addEventListener("push", (event) => {
  console.log('[SW] Push received');
  let data = {
    title: 'AbhiHub',
    body: 'You have a new notification',
    icon: '/static/images/android-chrome-192x192.png',
    badge: '/static/images/favicon-32x32.png',
    url: '/dashboard',
    tag: 'abhihub-notification',
    notification_id: null
  };

  // Parse push data if available
  if (event.data) {
    try {
      const payload = event.data.json();
      data = { ...data, ...payload };
    } catch (e) {
      // If not JSON, use text
      data.body = event.data.text() || data.body;
    }
  }

  const options = {
    body: data.body,
    icon: data.icon,
    badge: data.badge,
    tag: data.tag,
    data: {
      url: data.url,
      notification_id: data.notification_id,
      timestamp: Date.now()
    },
    vibrate: [100, 50, 100],
    requireInteraction: false,
    actions: [
      { action: 'open', title: 'Open' },
      { action: 'dismiss', title: 'Dismiss' }
    ]
  };

  event.waitUntil(
    self.registration.showNotification(data.title, options)
  );
});

/**
 * Handle notification click
 */
self.addEventListener('notificationclick', (event) => {
  console.log('[SW] Notification clicked:', event.action);

  event.notification.close();

  // Handle dismiss action
  if (event.action === 'dismiss' || event.action === 'close') {
    return;
  }

  // Record open if notification_id exists
  const notifData = event.notification.data || {};
  if (notifData.notification_id) {
    try {
      fetch(`/api/notifications/${encodeURIComponent(notifData.notification_id)}/open`, {
        method: 'POST',
        credentials: 'same-origin'
      }).catch(() => {});
    } catch (e) {}
  }

  // Sanitize allowlisted URL
  let rawUrl = notifData.url ? notifData.url : '/dashboard';
  let urlToOpen = '/dashboard';
  if (typeof rawUrl === 'string' && rawUrl.startsWith('/') && !rawUrl.startsWith('//') && !rawUrl.includes('\\')) {
    const ALLOWED = ['/dashboard', '/profile', '/resource', '/settings', '/notifications', '/pyqs', '/notes', '/college'];
    if (ALLOWED.some(prefix => rawUrl === prefix || rawUrl.startsWith(prefix + '/') || rawUrl.startsWith(prefix + '?') || rawUrl.startsWith(prefix + '#'))) {
      urlToOpen = rawUrl;
    }
  }

  event.waitUntil(
    clients.matchAll({ type: 'window', includeUncontrolled: true })
      .then((clientList) => {
        // Check if any app window from same origin is already open
        for (const client of clientList) {
          if (client.url && client.url.includes(self.location.origin) && 'focus' in client) {
            if ('navigate' in client && urlToOpen) {
              client.navigate(urlToOpen);
            }
            return client.focus();
          }
        }
        // Open new window if no active tab found
        if (clients.openWindow) {
          return clients.openWindow(urlToOpen);
        }
      })
  );
});

/**
 * Handle notification close
 */
self.addEventListener('notificationclose', (event) => {
  console.log('[SW] Notification closed');
});
