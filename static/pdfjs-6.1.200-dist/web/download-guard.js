// Anti-piracy & Security Guard
(function() {
  // 1. Block standalone access: viewer MUST only run inside an iframe on /resources/
  try {
    if (window.top === window.self) {
      window.location.replace('/');
      return;
    }
    var topPath = window.top.location.pathname;
    var parentPath = window.parent ? window.parent.location.pathname : '';
    var isAllowedHostPath = function(p) {
      return p.startsWith('/resources/') || p.startsWith('/study-kit') || p.startsWith('/admin/');
    };
    if (window.top.location.hostname !== window.location.hostname ||
        (!isAllowedHostPath(topPath) && !(topPath.startsWith('/app-shell') && isAllowedHostPath(parentPath)))) {
      window.location.replace('/');
      return;
    }
  } catch (e) {
    // If embedded on unauthorized third-party site, cross-origin access throws
    window.location.replace('/');
    return;
  }

  // 2. Hide download/print buttons when ?download=false
  if (new URLSearchParams(location.search).get('download') === 'false') {
    document.documentElement.setAttribute('data-no-download', 'true');
  }

  // 3. Receive unmasked PDF bytes from parent frame via postMessage
  window.addEventListener('message', function(ev) {
    if (ev.origin !== location.origin || !ev.data || !ev.data.abhihubPdfData) return;
    var bytes = ev.data.abhihubPdfData;
    (function openWhenReady() {
      var app = window.PDFViewerApplication;
      if (app && app.initializedPromise) {
        app.initializedPromise.then(function() {
          app.open({ data: bytes });
        });
      } else {
        setTimeout(openWhenReady, 50);
      }
    })();
  });
})();
