/* Full-page transition between tour stops.
 * Loaded synchronously at the top of <body>, so on the destination page it is
 * up before the first paint and the raw page never flashes.
 */
(function () {
  'use strict';
  const USER = document.currentScript?.dataset.user || '';
  const MIN_ON_ARRIVAL = 900;
  let node = null, shownAt = 0, safety = 0;

  const text = (parent, tag, cls, value) => {
    const el = document.createElement(tag);
    el.className = cls;
    el.textContent = value || '';
    parent.appendChild(el);
    return el;
  };
  const onKey = e => { if (e.key === 'Escape') window.AbhiTour?.end(); };

  function hide() {
    clearTimeout(safety);
    document.removeEventListener('keydown', onKey);
    document.documentElement.classList.remove('abhi-curtain-on');
    node?.remove();
    node = null;
  }

  /* trip: { from, to, path, why, back, stop, stops } */
  function show(trip, arriving) {
    hide();
    node = document.createElement('div');
    node.className = 'abhi-curtain' + (arriving ? ' is-arriving' : '') + (trip.back ? ' is-back' : '');
    node.setAttribute('role', 'dialog');
    node.setAttribute('aria-modal', 'true');
    node.setAttribute('aria-label', 'Tour: opening ' + trip.to);

    const card = text(node, 'div', 'abhi-curtain-card');
    const status = text(card, 'div', 'abhi-curtain-status');
    status.setAttribute('role', 'status');
    text(status, 'p', 'abhi-curtain-kicker', trip.back ? 'Going back to' : 'Taking you to');
    text(status, 'h2', 'abhi-curtain-title', trip.to);
    text(status, 'p', 'abhi-curtain-why', trip.why);

    const route = text(card, 'div', 'abhi-curtain-route');
    text(route, 'span', 'abhi-curtain-stop', trip.from);
    text(route, 'span', 'abhi-curtain-track').appendChild(document.createElement('i'));
    text(route, 'span', 'abhi-curtain-stop is-next', trip.to);

    text(card, 'p', 'abhi-curtain-meta', trip.path + '  \u00b7  Stop ' + trip.stop + ' of ' + trip.stops);
    const quit = text(card, 'button', 'abhi-curtain-end', 'End tour');
    quit.type = 'button';
    quit.onclick = () => window.AbhiTour?.end();

    document.documentElement.classList.add('abhi-curtain-on');
    document.body.appendChild(node);
    document.addEventListener('keydown', onKey);
    shownAt = Date.now();
    // Never leave someone stuck behind the curtain.
    safety = setTimeout(hide, 8000);
  }

  /* Resolves once the curtain has lifted. */
  function lift() {
    const current = node;
    if (!current) return Promise.resolve();
    return new Promise(resolve => {
      setTimeout(() => {
        current.classList.add('is-leaving');
        setTimeout(() => { if (node === current) hide(); resolve(); }, 320);
      }, Math.max(0, MIN_ON_ARRIVAL - (Date.now() - shownAt)));
    });
  }

  window.AbhiTourCurtain = { show, lift, hide };

  try {
    const s = JSON.parse(sessionStorage.getItem('abhihub_tour_v2') || 'null');
    if (s && s.user === USER && s.going != null && s.trip && Date.now() - s.at < 30000 &&
        location.pathname.replace(/\/+$/, '') === s.trip.path.replace(/\/+$/, '')) show(s.trip, true);
  } catch (_) {}
})();
