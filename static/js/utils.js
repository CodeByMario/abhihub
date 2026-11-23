/**
 * AbhiHub — utils.js
 * Centralized, shared front-end utilities.
 * Loaded deferentially for performance optimization.
 */

(function(window) {
  'use strict';

  var AbhiUtils = {
    /**
     * Debounce function execution until quiet period elapsed.
     */
    debounce: function(func, wait) {
      var timeout;
      return function() {
        var context = this, args = arguments;
        clearTimeout(timeout);
        timeout = setTimeout(function() {
          func.apply(context, args);
        }, wait || 250);
      };
    },

    /**
     * Throttle function to run at most once every interval.
     */
    throttle: function(func, limit) {
      var inThrottle;
      return function() {
        var context = this, args = arguments;
        if (!inThrottle) {
          func.apply(context, args);
          inThrottle = true;
          setTimeout(function() {
            inThrottle = false;
          }, limit || 200);
        }
      };
    },

    /**
     * Format byte sizes into readable human-friendly strings.
     */
    formatFileSize: function(bytes) {
      if (!bytes || bytes === 0) return '0 B';
      var k = 1024;
      var sizes = ['B', 'KB', 'MB', 'GB', 'TB'];
      var i = Math.floor(Math.log(bytes) / Math.log(k));
      return (bytes / Math.pow(k, i)).toFixed(1) + ' ' + sizes[i];
    },

    /**
     * Copy text safely using modern Clipboard API with fallback.
     */
    copyText: function(text) {
      if (navigator.clipboard && window.isSecureContext) {
        return navigator.clipboard.writeText(text);
      }
      return new Promise(function(resolve, reject) {
        var textArea = document.createElement('textarea');
        textArea.value = text;
        textArea.style.position = 'fixed';
        textArea.style.opacity = '0';
        document.body.appendChild(textArea);
        textArea.focus();
        textArea.select();
        try {
          var successful = document.execCommand('copy');
          document.body.removeChild(textArea);
          if (successful) resolve();
          else reject(new Error('Copy command failed'));
        } catch (err) {
          document.body.removeChild(textArea);
          reject(err);
        }
      });
    },

    /**
     * Null-safe element selector.
     */
    $: function(selector, scope) {
      return (scope || document).querySelector(selector);
    },

    /**
     * Null-safe multi-element selector.
     */
    $$: function(selector, scope) {
      return Array.prototype.slice.call((scope || document).querySelectorAll(selector));
    }
  };

  // Distraction-free: suppress advertisements while filling any form
  if (typeof document !== 'undefined') {
    document.addEventListener('focusin', function(e) {
      if (e.target && e.target.closest && e.target.closest('form')) {
        document.body.classList.add('user-filling-form');
      }
    }, { passive: true });

    document.addEventListener('focusout', function(e) {
      setTimeout(function() {
        if (!document.activeElement || !document.activeElement.closest || !document.activeElement.closest('form')) {
          document.body.classList.remove('user-filling-form');
        }
      }, 150);
    }, { passive: true });
  }

  window.AbhiUtils = AbhiUtils;
})(window);
