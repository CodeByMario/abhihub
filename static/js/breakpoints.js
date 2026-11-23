/**
 * AbhiHub - Centralized Breakpoints & Media Query Helpers
 * Single source of truth synchronized with tokens.css and STYLEGUIDE.md.
 */
(function(window) {
  'use strict';

  var BREAKPOINTS = {
    MOBILE_COMPACT: 360,
    MOBILE_STANDARD: 480,
    TABLET: 768,
    DESKTOP: 1024,
    WIDESCREEN: 1280
  };

  var MEDIA_QUERIES = {
    isMobile: '(max-width: 768px)',
    isDesktop: '(min-width: 769px)',
    isSmallPhone: '(max-width: 360px)',
    prefersDark: '(prefers-color-scheme: dark)',
    prefersReducedMotion: '(prefers-reduced-motion: reduce)'
  };

  function matches(queryName) {
    if (!window.matchMedia || !MEDIA_QUERIES[queryName]) return false;
    return window.matchMedia(MEDIA_QUERIES[queryName]).matches;
  }

  function addBreakpointListener(queryName, callback) {
    if (!window.matchMedia || !MEDIA_QUERIES[queryName]) return;
    var mql = window.matchMedia(MEDIA_QUERIES[queryName]);
    if (mql.addEventListener) {
      mql.addEventListener('change', callback);
    } else if (mql.addListener) {
      mql.addListener(callback);
    }
  }

  window.AbhiBreakpoints = {
    BREAKPOINTS: BREAKPOINTS,
    MEDIA_QUERIES: MEDIA_QUERIES,
    matches: matches,
    isMobile: function() { return matches('isMobile'); },
    isDesktop: function() { return matches('isDesktop'); },
    addListener: addBreakpointListener
  };
})(window);
