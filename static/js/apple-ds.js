/**
 * AbhiHub — Centralized Apple Design System Scripts (apple-ds.js)
 * Single source of truth for global footer accordions and timed carousels.
 */

window.toggleFooterSection = function (btn) {
  var sec = btn && btn.closest('.ac-gf-directory-column-section');
  if (!sec) return;
  var open = sec.classList.toggle('is-open');
  btn.setAttribute('aria-expanded', open ? 'true' : 'false');
};

window.toggleGlobalNavMenu = function (forceClose) {
  var drawer = document.getElementById('globalnavDrawer');
  var btn = document.getElementById('globalnavBurger');
  if (!drawer || !btn) return;
  var open = forceClose ? false : !drawer.classList.contains('is-open');
  drawer.classList.toggle('is-open', open);
  btn.setAttribute('aria-expanded', open ? 'true' : 'false');
  var lines = btn.querySelectorAll('polyline');
  if (lines.length === 2) {
    lines[0].setAttribute('points', open ? '3.5 15, 15 3.5' : '2 5, 16 5');
    lines[1].setAttribute('points', open ? '3.5 3.5, 15 15' : '2 12, 16 12');
  }
};

(function () {
  var closeTimer = null;
  var MENUS = {
    home: {
      cols: [
        { title: 'Workspace', primary: true, links: [['Student Home', '/home'], ['Study Kits', '/study-kit'], ['Recent History', '/history']] },
        { title: 'Campus & Study', links: [['Timetables', '/timetables'], ['Notes in Demand', '/notes-in-demand'], ['Search Library', '#search']] },
        { title: 'Quick Links', links: [['Promotions & Roadmap', '/promotions'], ['Open Source Bug List', '/bugs'], ['Study Pass', '/payment'], ['L&T Automation', '/lnt-automation'], ['Features Tour', '/features'], ['Help & Support', '/support']] }
      ]
    },
    library: {
      cols: [
        { title: 'Study Resources', primary: true, links: [['Question Papers (PYQs)', '/pyq'], ['Study Kits', '/study-kit'], ['Handwritten Notes', '/home?q=notes'], ['Lab Manuals', '/home?q=practical'], ['Store Room', '/store-room']] },
        { title: 'Browse & Discover', links: [['Browse by College', '/college'], ['Channels', '/channels'], ['Full Search', '/search']] },
        { title: 'Policies', links: [['Help Center', '/help'], ['DMCA', '/dmca']] }
      ]
    },
    upload: {
      cols: [
        { title: 'Contribute', primary: true, links: [['Upload Notes & Papers', '/upload'], ['Store Room', '/store-room'], ['Fulfill Requests', '/notes-in-demand']] },
        { title: 'Creator Perks', links: [['Earn with AbhiHub', '/earn-with-abhihub'], ['Contribute Perks', '/contribute'], ['Creator Tips', '/creator-tips']] },
        { title: 'Guidelines', links: [['Royalty Terms', '/terms'], ['Privacy Policy', '/privacy']] }
      ]
    },
    ranking: {
      cols: [
        { title: 'Community', primary: true, links: [['Leaderboard', '/leaderboard'], ['Campus Network', '/campus/network'], ['Peer Chat', '/chat']] },
        { title: 'Campus Social', links: [['Memory Wall', '/memorywall'], ['Ambassador Program', '/ambassador'], ['Retro Arcade', '/game']] },
        { title: 'More', links: [['Join AbhiHub', '/join'], ['Our Team', '/team']] }
      ]
    },
    creators: {
      cols: [
        { title: 'Creator Studio', primary: true, links: [['Creator Hub', '/creator-hub'], ['Channel Studio', '/channel/studio'], ['Upload & Earn', '/upload']] },
        { title: 'Earnings & Growth', links: [['Wallet & Passbook', '/earnings'], ['Creator Tips', '/creator-tips'], ['Contribute Perks', '/contribute']] },
        { title: 'Guidelines', links: [['Royalty Terms', '/terms'], ['About AbhiHub', '/about']] }
      ]
    },
    settings: {
      cols: [
        { title: 'Account', primary: true, links: [['Account Settings', '/settings'], ['My Profile', '/profile'], ['Notifications', '/notifications']] },
        { title: 'Membership & Billing', links: [['Study Pass & Plans', '/payment'], ['Wallet & Passbook', '/earnings']] },
        { title: 'Support', links: [['Help & Support', '/support'], ['Contact Us', '/contact']] }
      ]
    }
  };

  function renderFlyout(key) {
    var flyout = document.getElementById('globalnavFlyout');
    var curtain = document.getElementById('globalnavCurtain');
    var header = document.querySelector('body > header');
    var data = MENUS[key];
    if (!flyout || !curtain || !data) return;
    clearTimeout(closeTimer);
    if (header) {
      var topPx = Math.round(header.getBoundingClientRect().bottom) + 'px';
      flyout.style.top = topPx;
      curtain.style.top = topPx;
    }
    flyout.innerHTML = '<div class="globalnav-flyout-inner">' + data.cols.map(function (c) {
      return '<div><div class="globalnav-flyout-title">' + c.title + '</div><ul class="globalnav-flyout-list ' + (c.primary ? 'globalnav-flyout-primary' : 'globalnav-flyout-secondary') + '">' +
        c.links.map(function (l) {
          var click = l[1] === '#search' ? ' onclick="if(window.openSearchDrawer){event.preventDefault();window.closeGlobalNavFlyout();window.openSearchDrawer();}"' : '';
          return '<li><a href="' + l[1] + '"' + click + '>' + l[0] + '</a></li>';
        }).join('') + '</ul></div>';
    }).join('') + '</div>';
    flyout.classList.add('is-open');
    curtain.classList.add('is-open');
  }

  window.closeGlobalNavFlyout = function () {
    clearTimeout(closeTimer);
    closeTimer = setTimeout(function () {
      var flyout = document.getElementById('globalnavFlyout');
      var curtain = document.getElementById('globalnavCurtain');
      if (flyout) flyout.classList.remove('is-open');
      if (curtain) curtain.classList.remove('is-open');
    }, 120);
  };

  document.addEventListener('DOMContentLoaded', function () {
    document.querySelectorAll('[data-flyout]').forEach(function (el) {
      el.addEventListener('mouseenter', function () { renderFlyout(el.getAttribute('data-flyout')); });
      el.addEventListener('focus', function () { renderFlyout(el.getAttribute('data-flyout')); });
    });
    var header = document.querySelector('body > header');
    var flyout = document.getElementById('globalnavFlyout');
    if (header) header.addEventListener('mouseleave', window.closeGlobalNavFlyout);
    if (flyout) {
      flyout.addEventListener('mouseenter', function () { clearTimeout(closeTimer); });
      flyout.addEventListener('mouseleave', window.closeGlobalNavFlyout);
    }
  });
})();

document.addEventListener('keydown', function (e) {
  if (e.key === 'Escape') {
    window.toggleGlobalNavMenu(true);
    if (window.closeGlobalNavFlyout) window.closeGlobalNavFlyout();
  }
});

(function () {
  var _state = {
    track: null,
    dotnav: null,
    playBtn: null,
    icon: null,
    index: 0,
    paused: false,
    timer: null
  };

  function startTimer() {
    clearTimeout(_state.timer);
    if (_state.paused || !_state.track) return;
    _state.timer = setTimeout(function () {
      window.goToAppleGallerySlide(_state.index + 1);
    }, 3000);
  }

  window.initAppleGallery = function (trackId, dotnavId, playPauseId, iconId) {
    _state.track = document.getElementById(trackId);
    _state.dotnav = document.getElementById(dotnavId);
    _state.playBtn = document.getElementById(playPauseId);
    _state.icon = document.getElementById(iconId);
    if (!_state.track || !_state.dotnav) return;

    var cards = _state.track.querySelectorAll('.gallery-card');
    if (!cards.length) return;

    _state.index = 0;
    _state.paused = !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
    _state.dotnav.innerHTML = '';

    cards.forEach(function (_, idx) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'dotnav-dot' + (idx === 0 ? ' is-current' : '');
      b.setAttribute('aria-label', 'Slide ' + (idx + 1));
      b.onclick = function () { window.goToAppleGallerySlide(idx); };
      _state.dotnav.appendChild(b);
    });

    if (_state.paused) {
      _state.dotnav.classList.add('is-paused');
    } else {
      startTimer();
    }

    var rafPending = false;
    _state.track.addEventListener('scroll', function () {
      if (rafPending) return;
      rafPending = true;
      requestAnimationFrame(function () {
        rafPending = false;
        var scrollLeft = _state.track.scrollLeft;
        var closest = 0;
        var minDist = Infinity;
        cards.forEach(function (c, i) {
          var dist = Math.abs((c.offsetLeft - 4) - scrollLeft);
          if (dist < minDist) { minDist = dist; closest = i; }
        });
        if (closest !== _state.index) {
          _state.index = closest;
          _state.dotnav.querySelectorAll('.dotnav-dot').forEach(function (d, i) {
            d.classList.toggle('is-current', i === _state.index);
          });
        }
      });
    }, { passive: true });
  };

  window.goToAppleGallerySlide = function (idx) {
    if (!_state.track || !_state.dotnav) return;
    var cards = _state.track.querySelectorAll('.gallery-card');
    if (!cards.length) return;
    _state.index = (idx + cards.length) % cards.length;
    _state.track.scrollTo({ left: cards[_state.index].offsetLeft - 4, behavior: 'smooth' });
    _state.dotnav.querySelectorAll('.dotnav-dot').forEach(function (d, i) {
      d.classList.toggle('is-current', i === _state.index);
    });
    startTimer();
  };

  window.scrollAppleGallery = function (dir) {
    window.goToAppleGallerySlide(_state.index + dir);
  };

  window.toggleAppleGalleryAutoplay = function () {
    _state.paused = !_state.paused;
    if (_state.dotnav) _state.dotnav.classList.toggle('is-paused', _state.paused);
    if (_state.paused) {
      clearTimeout(_state.timer);
      if (_state.playBtn) _state.playBtn.setAttribute('aria-label', 'Play carousel');
      if (_state.icon) _state.icon.setAttribute('d', 'M14 22.587v-9.168c0-.934.563-1.425 1.26-1.425.386 0 .627.065.967.273l7.468 4.403c.662.39 1.02.707 1.02 1.324 0 .618-.358.935-1.02 1.325l-7.468 4.403c-.34.208-.581.273-.966.273-.698 0-1.261-.473-1.261-1.408');
    } else {
      startTimer();
      if (_state.playBtn) _state.playBtn.setAttribute('aria-label', 'Pause carousel');
      if (_state.icon) _state.icon.setAttribute('d', 'M23.5 12.893v10.214c0 .769-.597 1.393-1.333 1.393h-1.334c-.736 0-1.333-.624-1.333-1.393V12.893c0-.77.597-1.393 1.333-1.393h1.334c.736 0 1.333.624 1.333 1.393zM15.167 11.5h-1.334c-.736 0-1.333.624-1.333 1.393v10.214c0 .769.597 1.393 1.333 1.393h1.334c.736 0 1.333-.624 1.333-1.393V12.893c0-.77-.597-1.393-1.333-1.393z');
    }
  };
})();
