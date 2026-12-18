/* Shared lightweight typeahead utilities: debounce, cancellation, latest-only results and page cache. */
  (function (global) {
    'use strict';

    function debounce(callback, delay) {
      let timer = null;
      const wrapped = function (...args) {
        clearTimeout(timer);
        timer = setTimeout(() => callback.apply(this, args), delay);
      };
      wrapped.cancel = () => clearTimeout(timer);
      return wrapped;
    }

    function create(options = {}) {
      const minChars = Number(options.minChars || 2);
      const cacheLimit = Number(options.cacheLimit || 40);
      const cache = new Map();
      let controller = null;
      let sequence = 0;

      async function request(query, url, transform) {
        const cleanQuery = String(query || '').trim();
        const requestId = ++sequence;
        if (controller) controller.abort();
        controller = null;
        if (cleanQuery.length < minChars || !url) return [];

        const normalizedQuery = cleanQuery.toLowerCase().replace(/\s+/g, ' ');
        let cacheUrl = url;
        try {
          const parsedUrl = new URL(url, global.location ? global.location.origin : 'http://localhost');
          if (parsedUrl.searchParams.has('q')) parsedUrl.searchParams.set('q', normalizedQuery);
          cacheUrl = `${parsedUrl.pathname}?${parsedUrl.searchParams.toString()}`;
        } catch (_) {}
        const key = `${cacheUrl}\n${normalizedQuery}`;
        if (cache.has(key)) {
          const cached = cache.get(key);
          cache.delete(key);
          cache.set(key, cached);
          return cached;
        }

        const activeController = new AbortController();
        controller = activeController;
        try {
          const response = await fetch(url, { signal: activeController.signal });
          if (!response.ok) throw new Error(`Typeahead request failed (${response.status})`);
          const payload = await response.json();
          if (requestId !== sequence || activeController.signal.aborted) return [];
          const results = typeof transform === 'function' ? transform(payload) : payload;
          cache.set(key, results);
          while (cache.size > cacheLimit) cache.delete(cache.keys().next().value);
          return results;
        } catch (error) {
          if (error.name !== 'AbortError') throw error;
          return [];
        } finally {
          if (controller === activeController) controller = null;
        }
      }

      function cancel() {
        sequence += 1;
        if (controller) controller.abort();
        controller = null;
      }

      return { request, cancel, cache };
    }

    global.AbhiHubTypeahead = { debounce, create };
  })(window);
