/**
 * AbhiHub IndexedDB Client Store & Delta Sync Engine
 * Manages client-side IndexedDB caching for:
 * - Colleges list (`colleges` - common across all users)
 * - Subjects list (`subjects` - common across all users)
 * - Recently accessed files (`files` - user specific)
 * - User profile metadata (`user_meta` - user specific)
 * - Sync metadata & version tags (`sync_meta`)
 */
(function(window) {
  'use strict';

  const DB_NAME = 'AbhiHubDataStore';
  const DB_VERSION = 3;
  const MAX_OFFLINE_EVENTS = 500;
  const OFFLINE_EVENT_TTL_MS = 7 * 24 * 60 * 60 * 1000; // 7 days
  const STORES = {
    FILES: 'files',
    COLLEGES: 'colleges',
    DEPARTMENTS: 'departments',
    SUBJECTS: 'subjects',
    USER_META: 'user_meta',
    SYNC_META: 'sync_meta',
    OFFLINE_EVENTS: 'offline_events'
  };

  let dbPromise = null;

  function openDB() {
    if (dbPromise) return dbPromise;
    dbPromise = new Promise((resolve, reject) => {
      if (!window.indexedDB) {
        return reject(new Error('IndexedDB not supported'));
      }
      const req = window.indexedDB.open(DB_NAME, DB_VERSION);
      req.onupgradeneeded = (e) => {
        const db = e.target.result;
        if (!db.objectStoreNames.contains(STORES.FILES)) {
          const s = db.createObjectStore(STORES.FILES, { keyPath: 'id' });
          try { s.createIndex('accessed_at', 'accessed_at', { unique: false }); } catch (_) {}
        }
        if (!db.objectStoreNames.contains(STORES.COLLEGES)) {
          db.createObjectStore(STORES.COLLEGES, { keyPath: 'id' });
        }
        if (!db.objectStoreNames.contains(STORES.DEPARTMENTS)) {
          db.createObjectStore(STORES.DEPARTMENTS, { keyPath: 'id' });
        }
        if (!db.objectStoreNames.contains(STORES.SUBJECTS)) {
          db.createObjectStore(STORES.SUBJECTS, { keyPath: 'id' });
        }
        if (!db.objectStoreNames.contains(STORES.USER_META)) {
          db.createObjectStore(STORES.USER_META, { keyPath: 'key' });
        }
        if (!db.objectStoreNames.contains(STORES.SYNC_META)) {
          db.createObjectStore(STORES.SYNC_META, { keyPath: 'store' });
        }
        if (!db.objectStoreNames.contains(STORES.OFFLINE_EVENTS)) {
          const oe = db.createObjectStore(STORES.OFFLINE_EVENTS, { keyPath: 'event_id' });
          try {
            oe.createIndex('type', 'type', { unique: false });
            oe.createIndex('created_at', 'created_at', { unique: false });
          } catch (_) {}
        }
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
    return dbPromise;
  }

  const AbhiHubIDB = {
    STORES,

    async get(storeName, key) {
      const db = await openDB();
      return new Promise((resolve, reject) => {
        const tx = db.transaction(storeName, 'readonly');
        const req = tx.objectStore(storeName).get(key);
        req.onsuccess = () => resolve(req.result || null);
        req.onerror = () => reject(req.error);
      });
    },

    async getAll(storeName) {
      const db = await openDB();
      return new Promise((resolve, reject) => {
        const tx = db.transaction(storeName, 'readonly');
        const req = tx.objectStore(storeName).getAll();
        req.onsuccess = () => resolve(req.result || []);
        req.onerror = () => reject(req.error);
      });
    },

    async put(storeName, item) {
      const db = await openDB();
      return new Promise((resolve, reject) => {
        const tx = db.transaction(storeName, 'readwrite');
        const req = tx.objectStore(storeName).put(item);
        req.onsuccess = () => resolve(req.result);
        req.onerror = () => reject(req.error);
      });
    },

    async putMany(storeName, items, clearFirst = false) {
      const db = await openDB();
      return new Promise((resolve, reject) => {
        const tx = db.transaction(storeName, 'readwrite');
        const store = tx.objectStore(storeName);
        if (clearFirst) store.clear();
        for (const item of (items || [])) {
          if (!item || typeof item !== 'object') continue;
          if (store.keyPath && !item[store.keyPath]) {
            if (store.keyPath === 'id') {
              item.id = item.document_id || item.doc_id || item.file_id || item.key || item._id;
            } else if (store.keyPath === 'key') {
              item.key = item.id || item.store || item.name || 'default';
            }
          }
          if (store.keyPath && !item[store.keyPath]) continue;
          try {
            store.put(item);
          } catch (_) {}
        }
        tx.oncomplete = () => resolve(true);
        tx.onerror = () => reject(tx.error);
      });
    },

    async clear(storeName) {
      const db = await openDB();
      return new Promise((resolve, reject) => {
        const tx = db.transaction(storeName, 'readwrite');
        const req = tx.objectStore(storeName).clear();
        req.onsuccess = () => resolve(true);
        req.onerror = () => reject(req.error);
      });
    },

    async getSyncMeta(storeName) {
      try {
        return await this.get(STORES.SYNC_META, storeName);
      } catch (_) {
        return null;
      }
    },

    async setSyncMeta(storeName, version) {
      try {
        return await this.put(STORES.SYNC_META, {
          store: storeName,
          version: version || 'synced',
          last_synced: Date.now()
        });
      } catch (_) {
        return null;
      }
    },

    // Cache-First Fast Getters
    async getColleges() {
      try {
        const cached = await this.getAll(STORES.COLLEGES);
        if (cached && cached.length > 0) return cached;
      } catch (_) {}
      try {
        const res = await fetch('/api/colleges');
        const data = await res.json();
        const list = data.colleges || data.data || [];
        if (list.length > 0) await this.putMany(STORES.COLLEGES, list, true);
        return list;
      } catch (_) {
        return [];
      }
    },

    async getDepartments(collegeId) {
      try {
        const cached = await this.getAll(STORES.DEPARTMENTS);
        if (cached && cached.length > 0) {
          if (!collegeId) return cached;
          return cached.filter(d => String(d.college_id) === String(collegeId));
        }
      } catch (_) {}
      try {
        const url = collegeId ? `/api/departments?college_id=${encodeURIComponent(collegeId)}` : '/api/departments';
        const res = await fetch(url);
        const data = await res.json();
        const list = data.departments || data.data || [];
        if (!collegeId && list.length > 0) await this.putMany(STORES.DEPARTMENTS, list, true);
        return list;
      } catch (_) {
        return [];
      }
    },

    async getUserDetails() {
      return await this.getUserMeta();
    },

    async getSubjects(departmentId) {
      try {
        const cached = await this.getAll(STORES.SUBJECTS);
        if (cached && cached.length > 0) {
          if (!departmentId) return cached;
          return cached.filter(s => String(s.department_id) === String(departmentId));
        }
      } catch (_) {}
      try {
        const url = departmentId ? `/api/subjects?department_id=${encodeURIComponent(departmentId)}` : '/api/subjects';
        const res = await fetch(url);
        const data = await res.json();
        const list = data.subjects || data.data || [];
        if (!departmentId && list.length > 0) await this.putMany(STORES.SUBJECTS, list, true);
        return list;
      } catch (_) {
        return [];
      }
    },

    async getRecentFiles() {
      try {
        return await this.getAll(STORES.FILES);
      } catch (_) {
        return [];
      }
    },

    async getUserMeta() {
      try {
        return await this.get(STORES.USER_META, 'current_user');
      } catch (_) {
        return null;
      }
    },

    async syncStore(storeName, endpoint, newVersion) {
      try {
        const res = await fetch(endpoint, { headers: { 'Accept': 'application/json' } });
        if (!res.ok) return false;
        const data = await res.json();
        if (!data || !data.success) return false;

        if (storeName === STORES.COLLEGES) {
          const list = data.colleges || data.data || [];
          await this.putMany(STORES.COLLEGES, list, true);
        } else if (storeName === STORES.DEPARTMENTS) {
          const list = data.departments || data.data || [];
          await this.putMany(STORES.DEPARTMENTS, list, true);
        } else if (storeName === STORES.SUBJECTS) {
          const list = data.subjects || data.data || [];
          await this.putMany(STORES.SUBJECTS, list, true);
        } else if (storeName === STORES.FILES) {
          const list = data.data || data.files || [];
          await this.putMany(STORES.FILES, list, true);
        } else if (storeName === STORES.USER_META) {
          const user = data.user || data;
          await this.put(STORES.USER_META, { key: 'current_user', ...user });
        }

        await this.setSyncMeta(storeName, newVersion);
        window.dispatchEvent(new CustomEvent('abhihub:idb_synced', {
          detail: { store: storeName, version: newVersion }
        }));
        return true;
      } catch (err) {
        console.warn(`[AbhiHubIDB] Sync failed for ${storeName}:`, err);
        return false;
      }
    },

    _lastSyncTime: 0,
    async syncAll(force = false) {
      if (document.hidden && !force) return;
      const now = Date.now();
      let lastSync = this._lastSyncTime;
      if (!lastSync) {
        try { lastSync = Number(localStorage.getItem('abhihub_idb_last_sync') || 0); } catch (_) {}
      }
      if (!force && now - lastSync < 900000) return;
      this._lastSyncTime = now;
      try { localStorage.setItem('abhihub_idb_last_sync', String(now)); } catch (_) {}
      try {
        const headers = { 'Accept': 'application/json' };
        const prevEtag = localStorage.getItem('abhihub_sync_etag');
        if (prevEtag && !force) headers['If-None-Match'] = prevEtag;
        const res = await fetch('/api/sync/versions', { headers });
        if (res.status === 304) return;
        if (!res.ok) return;
        const newEtag = res.headers.get('ETag');
        if (newEtag) try { localStorage.setItem('abhihub_sync_etag', newEtag); } catch (_) {}
        const body = await res.json();
        if (!body || !body.success) return;

        // Account-Switch Isolation:
        // Common info (colleges, subjects) is preserved for any user.
        // If a different user logged in, flush only user-specific stores.
        const currentUserId = body.user_id || 'guest';
        const sessionMeta = await this.getSyncMeta('session_user');
        if (sessionMeta && sessionMeta.version !== currentUserId) {
          await this.clear(STORES.FILES);
          await this.clear(STORES.USER_META);
        }
        await this.setSyncMeta('session_user', currentUserId);

        const { versions, endpoints } = body;
        const storeMap = {
          colleges: STORES.COLLEGES,
          departments: STORES.DEPARTMENTS,
          subjects: STORES.SUBJECTS,
          recent_files: STORES.FILES,
          user_meta: STORES.USER_META
        };

        const syncTasks = [];
        for (const [key, serverVer] of Object.entries(versions || {})) {
          if (!serverVer) continue;
          const storeName = storeMap[key];
          if (!storeName || !endpoints[key]) continue;

          syncTasks.push((async () => {
            const localMeta = await this.getSyncMeta(storeName);
            const isOutdated = force || !localMeta || localMeta.version !== serverVer;
            if (isOutdated) {
              await this.syncStore(storeName, endpoints[key], serverVer);
            }
          })());
        }
        await Promise.allSettled(syncTasks);
      } catch (e) {
        console.warn('[AbhiHubIDB] Check versions error:', e);
      }
    },

    generateEventId() {
      if (window.crypto && typeof window.crypto.randomUUID === 'function') {
        return window.crypto.randomUUID();
      }
      return 'ev_' + Date.now() + '_' + Math.random().toString(36).slice(2, 10);
    },

    async delete(storeName, key) {
      const db = await openDB();
      return new Promise((resolve, reject) => {
        const tx = db.transaction(storeName, 'readwrite');
        const req = tx.objectStore(storeName).delete(key);
        req.onsuccess = () => resolve(true);
        req.onerror = () => reject(req.error);
      });
    },

    async enqueueOfflineEvent(type, payload) {
      try {
        const eventId = (payload && payload.event_id) || this.generateEventId();
        const now = Date.now();
        const entry = {
          event_id: eventId,
          type: String(type || 'telemetry'),
          payload: {
            ...(payload || {}),
            event_id: eventId,
            client_ts: (payload && (payload.client_ts || payload.ts)) || new Date(now).toISOString(),
            offline_queued: true
          },
          created_at: now
        };
        await this.put(STORES.OFFLINE_EVENTS, entry);

        // Enforce FIFO cap
        const all = await this.getAll(STORES.OFFLINE_EVENTS);
        if (all.length > MAX_OFFLINE_EVENTS) {
          all.sort((a, b) => (a.created_at || 0) - (b.created_at || 0));
          const excess = all.slice(0, all.length - MAX_OFFLINE_EVENTS);
          for (const item of excess) {
            await this.delete(STORES.OFFLINE_EVENTS, item.event_id);
          }
        }

        // Request Background Sync if supported
        if ('serviceWorker' in navigator && 'SyncManager' in window) {
          navigator.serviceWorker.ready
            .then((reg) => reg.sync.register('sync-offline-actions'))
            .catch(() => {});
        }
        return eventId;
      } catch (e) {
        console.warn('[AbhiHubIDB] enqueueOfflineEvent failed:', e);
        return null;
      }
    },

    _flushingOffline: false,
    async flushOfflineEvents() {
      if (this._flushingOffline || navigator.onLine === false) return { flushed: 0, dropped: 0 };
      this._flushingOffline = true;
      let flushed = 0;
      let dropped = 0;
      try {
        const all = await this.getAll(STORES.OFFLINE_EVENTS);
        if (!all.length) return { flushed, dropped };

        const now = Date.now();
        const byType = { telemetry: [], ad: [], file_access: [] };

        for (const item of all) {
          if (!item || !item.event_id) continue;
          if (item.created_at && (now - item.created_at) > OFFLINE_EVENT_TTL_MS) {
            await this.delete(STORES.OFFLINE_EVENTS, item.event_id);
            dropped++;
            continue;
          }
          if (byType[item.type]) byType[item.type].push(item);
          else {
            await this.delete(STORES.OFFLINE_EVENTS, item.event_id);
            dropped++;
          }
        }

        const shouldDropStatus = (status) => status >= 200 && status < 300 || (status >= 400 && status < 500 && status !== 408 && status !== 429);

        // 1. Telemetry batches (max 25 per request)
        for (let i = 0; i < byType.telemetry.length; i += 25) {
          const chunk = byType.telemetry.slice(i, i + 25);
          try {
            const res = await fetch('/api/telemetry/track', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ events: chunk.map(c => c.payload) })
            });
            if (shouldDropStatus(res.status)) {
              for (const c of chunk) {
                await this.delete(STORES.OFFLINE_EVENTS, c.event_id);
                if (res.ok) flushed++; else dropped++;
              }
            }
          } catch (_) {
            break;
          }
        }

        // 2. Ad audit batches (max 50 per request)
        for (let i = 0; i < byType.ad.length; i += 50) {
          const chunk = byType.ad.slice(i, i + 50);
          try {
            const res = await fetch('/api/ads/track', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ events: chunk.map(c => c.payload) })
            });
            if (shouldDropStatus(res.status)) {
              for (const c of chunk) {
                await this.delete(STORES.OFFLINE_EVENTS, c.event_id);
                if (res.ok) flushed++; else dropped++;
              }
            }
          } catch (_) {
            break;
          }
        }

        // 3. File access events (sequential)
        for (const item of byType.file_access) {
          try {
            const res = await fetch('/api/events', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify(item.payload)
            });
            if (shouldDropStatus(res.status)) {
              await this.delete(STORES.OFFLINE_EVENTS, item.event_id);
              if (res.ok) flushed++; else dropped++;
            }
          } catch (_) {
            break;
          }
        }
      } catch (e) {
        console.warn('[AbhiHubIDB] flushOfflineEvents error:', e);
      } finally {
        this._flushingOffline = false;
      }
      return { flushed, dropped };
    },

    initPeriodicSync() {
      setTimeout(() => {
        this.syncAll();
        this.flushOfflineEvents();
      }, 1200);

      document.addEventListener('visibilitychange', () => {
        if (!document.hidden) {
          this.syncAll();
          this.flushOfflineEvents();
        }
      });

      window.addEventListener('online', () => {
        this.flushOfflineEvents();
      });
    }
  };

  window.AbhiHubIDB = AbhiHubIDB;

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => AbhiHubIDB.initPeriodicSync());
  } else {
    AbhiHubIDB.initPeriodicSync();
  }
})(window);
