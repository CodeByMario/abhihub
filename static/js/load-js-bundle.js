(function () {
  'use strict';
  const manifestUrl = '/static/js/bundles/manifest.json';
  fetch(manifestUrl, { cache: 'no-cache' })
    .then(response => response.ok ? response.json() : {})
    .then(async manifest => {
      for (const name of ['notifications', 'navigation', 'engagement']) {
        const bundle = manifest[name];
        const bundlePath = bundle && (bundle.path || bundle.stablePath);
        if (!bundlePath) continue;
        await new Promise(resolve => {
          const script = document.createElement('script');
          script.src = bundlePath;
          script.onload = script.onerror = resolve;
          document.head.appendChild(script);
        });
      }
    })
    .catch(() => {
      for (const name of ['notifications', 'navigation', 'engagement']) {
        const script = document.createElement('script');
        script.src = `/static/js/bundles/${name}.min.js`;
        script.defer = true;
        document.head.appendChild(script);
      }
    });
})();
