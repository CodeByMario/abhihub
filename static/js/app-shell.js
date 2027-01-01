/**
 * AbhiHub App Shell Controller (app-shell.js)
 * Manages the native-app shell container:
 * - Tab switching with keep-alive for Upload
 * - Same-origin iframe coordination & history synchronization
 * - Top-level escape for Auth / Expired Sessions
 * - Mobile keyboard & modal detection
 * - Notification bell & slow-network handling
 */
(function () {
    'use strict';

    // ── Tab Configuration ──
    const TABS = {
        '/home': { id: 'home', label: 'Home', selector: '[data-page="home"]', keepAlive: false },
        '/dashboard': { id: 'home', label: 'Home', selector: '[data-page="home"]', keepAlive: false },
        '/pyq': { id: 'library', label: 'Library', selector: '[data-page="library"]', keepAlive: false },
        '/upload': { id: 'upload', label: 'Upload', selector: '[data-page="upload"]', keepAlive: true },
        '/trend': { id: 'trend', label: 'Trend', selector: '[data-page="trend"]', keepAlive: false },
        '/leaderboard': { id: 'trend', label: 'Trend', selector: '[data-page="trend"]', keepAlive: false },
        '/rank': { id: 'trend', label: 'Trend', selector: '[data-page="trend"]', keepAlive: false },
        '/settings': { id: 'settings', label: 'Settings', selector: '[data-page="settings"]', keepAlive: false },
        '/setting': { id: 'settings', label: 'Settings', selector: '[data-page="settings"]', keepAlive: false },
        '/profile': { id: 'settings', label: 'Settings', selector: '[data-page="settings"]', keepAlive: false },
        '/store-room': { id: 'creator-hub', label: 'Creator Hub', selector: '[data-page="creator-hub"]', keepAlive: false },
        '/creator-hub': { id: 'creator-hub', label: 'Creator Hub', selector: '[data-page="creator-hub"]', keepAlive: false },
        '/creator/customers': { id: 'creator-hub', label: 'Creator Hub', selector: '[data-page="creator-hub"]', keepAlive: false },
        '/admin': { id: 'admin', label: 'Admin', selector: '[data-page="admin"]', keepAlive: false }
    };

    // DOM Elements
    const mainArea = document.getElementById('shellMainArea');
    const iframeMain = document.getElementById('shellIframe');
    const iframeUpload = document.getElementById('shellIframeUpload');
    const loader = document.getElementById('shellLoader');
    const slowMsg = document.getElementById('shellSlowMsg');
    const retryBtn = document.getElementById('shellRetryBtn');
    const homeFallbackBtn = document.getElementById('shellHomeFallbackBtn');
    const headerEl = document.getElementById('shellHeader');
    const backBtn = document.getElementById('shellBackBtn');
    const pageTitle = document.getElementById('shellPageTitle');
    const bottomNav = document.getElementById('shellBottomNav');
    const notifBell = document.getElementById('shellNotifBell');
    const notifBadge = document.getElementById('shellNotifBadge');
    const notifPanel = document.getElementById('shellNotifPanel');
    const notifList = document.getElementById('shellNotifList');

    let currentActiveTab = null;
    let activeIframe = iframeMain;
    let slowTimer = null;
    let navSeq = 0;
    let bgRefreshController = null;
    const SLOW_TIMEOUT_MS = 8000;
    const TAB_STALE_MS = 60000;
    const currentUserId = (mainArea && mainArea.dataset.userId) ? mainArea.dataset.userId : 'anon';

    // Per-user, per-tab iframe cache pool: { [userId::tabId]: { iframe, tabId, path, loadedAt, dirty, userId } }
    const tabCache = Object.create(null);

    function getTabCacheKey(tabId) {
        return currentUserId + '::' + tabId;
    }

    function hideAllIframesExcept(keepEl) {
        if (iframeMain && iframeMain !== keepEl) iframeMain.style.display = 'none';
        if (iframeUpload && iframeUpload !== keepEl) iframeUpload.style.display = 'none';
        Object.keys(tabCache).forEach(function (k) {
            var entry = tabCache[k];
            if (entry && entry.iframe && entry.iframe !== keepEl) {
                entry.iframe.style.display = 'none';
            }
        });
    }

    function clearAllTabCaches() {
        if (bgRefreshController) {
            try { bgRefreshController.abort(); } catch (e) {}
            bgRefreshController = null;
        }
        Object.keys(tabCache).forEach(function (k) {
            var entry = tabCache[k];
            if (entry && entry.iframe) {
                try { entry.iframe.src = 'about:blank'; } catch (e) {}
                if (entry.iframe !== iframeMain && entry.iframe !== iframeUpload && entry.iframe.parentNode) {
                    entry.iframe.parentNode.removeChild(entry.iframe);
                }
            }
            delete tabCache[k];
        });
    }

    function syncCsrfFromHtml(htmlText) {
        try {
            var m = htmlText.match(/<meta\s+name=["']csrf-token["']\s+content=["']([^"']+)["']/i);
            if (!m || !m[1]) return;
            var freshToken = m[1];
            var shellMeta = document.querySelector('meta[name="csrf-token"]');
            if (shellMeta) shellMeta.setAttribute('content', freshToken);
            var frames = [iframeMain, iframeUpload];
            Object.keys(tabCache).forEach(function (k) {
                if (tabCache[k] && tabCache[k].iframe) frames.push(tabCache[k].iframe);
            });
            frames.forEach(function (fr) {
                try {
                    var doc = fr && fr.contentDocument;
                    if (!doc) return;
                    var meta = doc.querySelector('meta[name="csrf-token"]');
                    if (meta) meta.setAttribute('content', freshToken);
                    doc.querySelectorAll('input[name="csrf_token"]').forEach(function (inp) {
                        inp.value = freshToken;
                    });
                } catch (e) {}
            });
        } catch (e) {}
    }

    function invalidateTabs(tabIds) {
        var targets = Array.isArray(tabIds) && tabIds.length ? tabIds : null;
        Object.keys(tabCache).forEach(function (k) {
            var entry = tabCache[k];
            if (!entry) return;
            if (!targets || targets.indexOf(entry.tabId) !== -1) {
                entry.dirty = true;
            }
        });
    }

    function createTabIframe(tabId) {
        var fr = document.createElement('iframe');
        fr.name = 'abhihub-shell';
        fr.className = 'shell-iframe';
        fr.title = 'AbhiHub ' + tabId;
        fr.setAttribute('allow', 'camera; microphone; clipboard-write');
        fr.dataset.tabId = tabId;
        fr.dataset.userId = currentUserId;
        fr.addEventListener('load', function () {
            onIframeLoaded(fr);
        });
        if (mainArea) mainArea.appendChild(fr);
        return fr;
    }

    function backgroundRefreshTab(entry, targetPath, mySeq) {
        if (bgRefreshController) {
            try { bgRefreshController.abort(); } catch (e) {}
        }
        if (typeof AbortController === 'undefined') return;
        bgRefreshController = new AbortController();
        fetch(targetPath, {
            method: 'GET',
            credentials: 'same-origin',
            signal: bgRefreshController.signal,
            headers: { 'X-Requested-With': 'AbhiHubShell' }
        }).then(function (res) {
            if (mySeq !== navSeq) return null;
            if (res.status === 401 || res.redirected && /\/(login|logout)/i.test(res.url)) {
                clearAllTabCaches();
                escapeShellTo('/login?next=' + encodeURIComponent(targetPath));
                return null;
            }
            if (!res.ok) return null;
            return res.text();
        }).then(function (html) {
            if (!html || mySeq !== navSeq) return;
            syncCsrfFromHtml(html);
            entry.loadedAt = Date.now();
            if (entry.dirty) {
                entry.dirty = false;
                try {
                    entry.iframe.contentWindow.location.replace(targetPath);
                } catch (e) {
                    entry.iframe.src = targetPath;
                }
            }
        }).catch(function () {
            // Keep cached tab visible on offline/aborted background refresh
        });
    }

    // ── Loader Helpers (Single Top Progress Bar + Quiet Slow Notice) ──
    let shellProgressTimer = null;
    function showLoader() {
        const shellBar = document.getElementById('abhihub-progress-bar');
        if (shellBar) {
            shellBar.classList.remove('is-finishing');
            shellBar.classList.add('is-active');
            shellBar.style.transform = 'scaleX(0.2)';
            let s = 0.2;
            clearInterval(shellProgressTimer);
            shellProgressTimer = setInterval(function () {
                if (s < 0.86) {
                    s += (0.9 - s) * 0.12;
                    shellBar.style.transform = 'scaleX(' + Math.min(s, 0.9) + ')';
                }
            }, 160);
        }
        if (loader) loader.classList.remove('is-hidden');
        if (slowMsg) slowMsg.classList.remove('is-visible');

        clearTimeout(slowTimer);
        slowTimer = setTimeout(function () {
            if (loader && !loader.classList.contains('is-hidden') && slowMsg) {
                slowMsg.classList.add('is-visible');
            }
        }, SLOW_TIMEOUT_MS);
    }

    function hideLoader() {
        clearInterval(shellProgressTimer);
        const shellBar = document.getElementById('abhihub-progress-bar');
        if (shellBar && shellBar.classList.contains('is-active')) {
            shellBar.classList.add('is-finishing');
            shellBar.style.transform = 'scaleX(1)';
            setTimeout(function () {
                shellBar.classList.remove('is-active', 'is-finishing');
                shellBar.style.transform = 'scaleX(0)';
            }, 280);
        }
        if (loader) loader.classList.add('is-hidden');
        if (slowMsg) slowMsg.classList.remove('is-visible');
        clearTimeout(slowTimer);
    }

    function escapeShellTo(url) {
        try {
            if (iframeMain) iframeMain.src = 'about:blank';
            if (iframeUpload) iframeUpload.src = 'about:blank';
        } catch (e) {}
        window.location.href = url;
    }

    if (retryBtn) {
        retryBtn.addEventListener('click', function () {
            showLoader();
            try {
                activeIframe.contentWindow.location.reload();
            } catch (e) {
                activeIframe.src = activeIframe.src;
            }
        });
    }

    if (homeFallbackBtn) {
        homeFallbackBtn.addEventListener('click', function () {
            navigateTo('/home');
        });
    }

    // ── Get Tab Config for Path ──
    function getTabForPath(pathname) {
        const cleanPath = pathname.split('?')[0].split('#')[0];
        return TABS[cleanPath] || null;
    }

    // ── Update Chrome (Header & Bottom Nav) ──
    function updateChrome(path, title) {
        const tab = getTabForPath(path);

        const cleanPath = path.split('?')[0].split('#')[0];
        if (bottomNav) {
            bottomNav.style.display = cleanPath.startsWith('/payment') ? 'none' : '';
        }
        const tarikaBtn = document.getElementById('abhiAiLauncher');
        if (tarikaBtn) {
            tarikaBtn.style.display = '';
        }

        // Highlight active tab in bottom nav
        const navItems = bottomNav ? bottomNav.querySelectorAll('.navbar__item') : [];
        navItems.forEach(item => {
            item.classList.remove('navbar__item--active');
            item.removeAttribute('aria-current');
        });

        // Highlight active tab in desktop header nav
        const desktopNav = document.getElementById('shellDesktopNav');
        const desktopLinks = desktopNav ? desktopNav.querySelectorAll('.shell-nav-link') : [];
        desktopLinks.forEach(link => {
            link.classList.remove('shell-nav-link--active');
            link.removeAttribute('aria-current');
        });

        if (tab) {
            currentActiveTab = tab.id;
            const activeEl = bottomNav ? bottomNav.querySelector(tab.selector) : null;
            if (activeEl) {
                activeEl.classList.add('navbar__item--active');
                activeEl.setAttribute('aria-current', 'page');
            }

            const activeDesktopEl = desktopNav ? desktopNav.querySelector(tab.selector) : null;
            if (activeDesktopEl) {
                activeDesktopEl.classList.add('shell-nav-link--active');
                activeDesktopEl.setAttribute('aria-current', 'page');
            }

            // On a main tab: hide back button, show main logo
            if (headerEl) headerEl.classList.remove('has-back-nav');
        } else {
            // On a sub-page: show back button and page title
            if (headerEl) headerEl.classList.add('has-back-nav');
            if (pageTitle && title) {
                pageTitle.textContent = title;
            }
        }
    }

    // ── Tab / URL Navigation ──
    function navigateTo(targetUrl, isTabSwitch = false) {
        const mySeq = ++navSeq;
        if (bgRefreshController) {
            try { bgRefreshController.abort(); } catch (e) {}
            bgRefreshController = null;
        }
        const urlObj = new URL(targetUrl, window.location.origin);
        const targetPath = urlObj.pathname + urlObj.search + urlObj.hash;
        const tab = getTabForPath(urlObj.pathname);

        // Highlight the selected tab immediately
        updateChrome(targetPath, tab ? tab.label : '');

        // Handle Keep-Alive for Upload
        if (tab && tab.id === 'upload') {
            activeIframe = iframeUpload;
            hideAllIframesExcept(iframeUpload);
            iframeUpload.style.display = 'block';

            const currentSrc = iframeUpload.getAttribute('src') || '';
            const isLoaded = iframeUpload.dataset.loaded === 'ready' && currentSrc.includes('/upload');

            if (!isLoaded) {
                showLoader();
                iframeUpload.dataset.navSeq = String(mySeq);
                iframeUpload.src = targetPath;
            } else {
                hideLoader();
                syncShellUrl(targetPath);
                return;
            }
        } else if (tab) {
            const cacheKey = getTabCacheKey(tab.id);
            let entry = tabCache[cacheKey];
            if (!entry) {
                // Reuse initial iframeMain for the very first tab if not yet claimed
                const canClaimMain = iframeMain && !iframeMain.dataset.tabId;
                const fr = canClaimMain ? iframeMain : createTabIframe(tab.id);
                fr.dataset.tabId = tab.id;
                fr.dataset.userId = currentUserId;
                entry = {
                    iframe: fr,
                    tabId: tab.id,
                    path: targetPath,
                    loadedAt: 0,
                    dirty: false,
                    userId: currentUserId
                };
                tabCache[cacheKey] = entry;
            }

            activeIframe = entry.iframe;
            hideAllIframesExcept(entry.iframe);
            entry.iframe.style.display = 'block';
            entry.iframe.dataset.navSeq = String(mySeq);

            const isCachedReady = entry.iframe.dataset.loaded === 'ready' &&
                entry.iframe.dataset.userId === currentUserId &&
                entry.path === targetPath;

            if (isCachedReady) {
                hideLoader();
                if (entry.dirty || (Date.now() - entry.loadedAt > TAB_STALE_MS)) {
                    backgroundRefreshTab(entry, targetPath, mySeq);
                }
                syncShellUrl(targetPath);
                return;
            }

            entry.path = targetPath;
            entry.iframe.dataset.loaded = '';
            showLoader();
            if (isTabSwitch) {
                try {
                    entry.iframe.contentWindow.location.replace(targetPath);
                } catch (e) {
                    entry.iframe.src = targetPath;
                }
            } else {
                entry.iframe.src = targetPath;
            }
        } else {
            // Non-tab sub-page -> use main iframe
            const isResourceTarget = /^\/resources?\//.test(urlObj.pathname);
            if (isResourceTarget && iframeMain && iframeMain.style.display !== 'none') {
                try {
                    const cw = iframeMain.contentWindow;
                    if (cw && /^\/resources?\//.test(cw.location.pathname) && typeof cw.loadResourceInPlace === 'function') {
                        cw.loadResourceInPlace(targetPath, true);
                        syncShellUrl(targetPath);
                        return;
                    }
                } catch (e) {}
            }
            activeIframe = iframeMain;
            hideAllIframesExcept(iframeMain);
            iframeMain.style.display = 'block';
            iframeMain.dataset.navSeq = String(mySeq);
            iframeMain.dataset.loaded = '';
            showLoader();
            iframeMain.src = targetPath;
        }

        syncShellUrl(targetPath);
    }

    function syncShellUrl(innerPath) {
        const newShellUrl = '/app-shell?p=' + encodeURIComponent(innerPath);
        if (window.location.search !== '?p=' + encodeURIComponent(innerPath)) {
            history.pushState({ path: innerPath }, '', newShellUrl);
        }
    }

    // ── Safe Auth Escape & Iframe Destruction ──
    function destroyIframesAndEscape(redirectUrl) {
        showLoader();
        clearAllTabCaches();
        try { iframeMain.src = 'about:blank'; } catch (e) {}
        try { if (iframeUpload) iframeUpload.src = 'about:blank'; } catch (e) {}
        window.location.href = redirectUrl;
    }

    // ── Handle Iframe Load ──
    function onIframeLoaded(iframeEl) {
        if (iframeEl !== activeIframe) {
            // Still mark cached tab ready if it finished loading in background
            try {
                if (iframeEl.dataset.tabId && iframeEl.contentWindow && iframeEl.contentWindow.location.href !== 'about:blank') {
                    iframeEl.dataset.loaded = 'ready';
                }
            } catch (e) {}
            return;
        }
        if (iframeEl.dataset.navSeq && Number(iframeEl.dataset.navSeq) !== navSeq) {
            return;
        }

        try {
            const innerWin = iframeEl.contentWindow;
            let innerHref = '';
            try { innerHref = innerWin ? innerWin.location.href : ''; } catch (e) {}
            if (!innerWin || innerHref === 'about:blank') {
                return;
            }
            iframeEl.dataset.loaded = 'ready';
            if (iframeEl.dataset.tabId) {
                var ck = getTabCacheKey(iframeEl.dataset.tabId);
                if (tabCache[ck]) {
                    tabCache[ck].loadedAt = Date.now();
                    tabCache[ck].dirty = false;
                }
            }
        } catch (e) {
            return;
        }

        hideLoader();
        // Reset modal state on every iframe load
        document.body.classList.remove('modal-active');

        // Sync shell data-theme to newly loaded iframe
        try {
            const shellTheme = document.documentElement.getAttribute('data-theme') || 'light';
            if (iframeEl.contentDocument && iframeEl.contentDocument.documentElement) {
                iframeEl.contentDocument.documentElement.setAttribute('data-theme', shellTheme);
            }
        } catch (e) {}

        try {
            const innerWin = iframeEl.contentWindow;
            const innerDoc = iframeEl.contentDocument || innerWin.document;
            const innerPath = innerWin.location.pathname + innerWin.location.search + innerWin.location.hash;

            // Trigger loader when iframe starts redirection or page transition
            try {
                innerWin.addEventListener('beforeunload', function () {
                    showLoader();
                });
            } catch (err) {}

            if (innerDoc) {
                innerDoc.addEventListener('click', function (e) {
                    const anchor = e.target.closest('a');
                    if (!anchor) return;
                    const href = anchor.getAttribute('href');
                    if (!href || href.startsWith('#') || href.startsWith('javascript:')) return;
                    if (anchor.target && anchor.target !== '_self') return;
                    // Do not intercept if click is inside or on a button/modal trigger
                    if (e.target.closest('button, [data-action], .btn, input, select')) return;
                    showLoader();
                }, true);

                innerDoc.addEventListener('submit', function (e) {
                    // Only show shell loader for full-page standard GET/POST form submissions, not AJAX forms
                    const form = e.target;
                    if (!e.defaultPrevented && form && form.getAttribute('action') && !form.dataset.ajax) {
                        showLoader();
                    }
                }, true);
            }

            // Prevent app-shell nested inside iframe
            if (innerWin.location.pathname.startsWith('/app-shell')) {
                const innerParams = new URLSearchParams(innerWin.location.search);
                const redirectTarget = innerParams.get('p') || '/home';
                innerWin.location.replace(redirectTarget);
                return;
            }

            // Landing & Security escape check: escape shell to full screen
            if (innerWin.location.pathname === '/' || innerWin.location.pathname === '/landing') {
                escapeShellTo('/');
                return;
            }

            if (/^\/(login|signup|logout|auth(\/|$))/i.test(innerWin.location.pathname)) {
                let targetLoginUrl = innerWin.location.pathname + innerWin.location.search;
                if (!innerWin.location.search.includes('next=')) {
                    const currentShellP = new URLSearchParams(window.location.search).get('p');
                    if (currentShellP) {
                        targetLoginUrl += (targetLoginUrl.includes('?') ? '&' : '?') + 'next=' + encodeURIComponent(currentShellP);
                    }
                }
                escapeShellTo(targetLoginUrl);
                return;
            }

            const rawDocTitle = innerDoc ? innerDoc.title : 'AbhiHub';
            let pageDocTitle = rawDocTitle;
            if (pageDocTitle.includes('•')) {
                pageDocTitle = pageDocTitle.split('•')[0].trim();
            } else if (pageDocTitle.includes('—')) {
                pageDocTitle = pageDocTitle.split('—')[0].trim();
            } else if (pageDocTitle.includes(' - ')) {
                pageDocTitle = pageDocTitle.split(' - ')[0].trim();
            }
            if (pageDocTitle.length > 24) {
                pageDocTitle = pageDocTitle.slice(0, 22) + '…';
            }
            updateChrome(innerPath, pageDocTitle);
            document.title = pageDocTitle ? pageDocTitle + ' — AbhiHub' : 'AbhiHub';

            // Replace state in shell history
            const cleanShellUrl = '/app-shell?p=' + encodeURIComponent(innerPath);
            history.replaceState({ path: innerPath }, '', cleanShellUrl);

            // Handle #dashboardSearchSection or #search hash on iframe load
            if (innerWin.location.hash === '#dashboardSearchSection' || innerWin.location.hash === '#search') {
                setTimeout(function () {
                    const sec = innerDoc.getElementById('dashboardSearchSection') || innerDoc.querySelector('.container_search') || innerDoc.querySelector('.ss-search');
                    const inp = innerDoc.getElementById('searchFileName') || innerDoc.getElementById('heroSearchInput');
                    if (sec) {
                        sec.scrollIntoView({ behavior: 'smooth', block: 'start' });
                        if (inp) inp.focus();
                    }
                }, 350);
            }
        } catch (e) {
            console.warn('[AppShell] Cross-origin or restricted iframe access:', e);
        }
    }

    iframeMain.addEventListener('load', function () {
        onIframeLoaded(iframeMain);
    });
    try {
        if (iframeMain.contentDocument && iframeMain.contentDocument.readyState === 'complete' && iframeMain.contentWindow && iframeMain.contentWindow.location.href !== 'about:blank') {
            onIframeLoaded(iframeMain);
        }
    } catch (e) {}

    if (iframeUpload) {
        iframeUpload.addEventListener('load', function () {
            onIframeLoaded(iframeUpload);
        });
    }

    // ── Bottom Nav Click Delegation ──
    if (bottomNav) {
        bottomNav.addEventListener('click', function (e) {
            const anchor = e.target.closest('.navbar__item');
            if (!anchor) return;

            e.preventDefault();
            const href = anchor.getAttribute('href');
            if (!href) return;

            const targetTab = getTabForPath(href);

            // If tapping already-active tab, scroll to top
            if (targetTab && targetTab.id === currentActiveTab) {
                try {
                    activeIframe.contentWindow.postMessage({ type: 'SCROLL_TOP' }, window.location.origin);
                } catch (err) {}
                return;
            }

            navigateTo(href, true);
        });
    }

    // ── Desktop Header Navigation Click Handler ──
    const desktopNav = document.getElementById('shellDesktopNav');
    if (desktopNav) {
        desktopNav.addEventListener('click', function (e) {
            const anchor = e.target.closest('a');
            if (!anchor) return;
            const href = anchor.getAttribute('href');
            if (!href || href.startsWith('javascript:') || href.startsWith('#')) return;
            e.preventDefault();
            navigateTo(href, true);
        });
    }

    // ── Mobile Burger Drawer (matches p_struct.html #globalnavDrawer) ──
    const navBurger = document.getElementById('globalnavBurger');
    const navDrawer = document.getElementById('globalnavDrawer');
    function toggleShellNavDrawer(forceClose) {
        if (!navDrawer) return;
        const willOpen = forceClose === true ? false : !navDrawer.classList.contains('is-open');
        navDrawer.classList.toggle('is-open', willOpen);
        if (navBurger) navBurger.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
    }
    if (navBurger) {
        navBurger.addEventListener('click', function () {
            if (notifOpen && typeof window.closeNotifPanel === 'function') window.closeNotifPanel();
            toggleShellNavDrawer();
        });
    }
    if (navDrawer) {
        const closeDrawerBtn = navDrawer.querySelector('.globalnav-drawer-close');
        if (closeDrawerBtn) {
            closeDrawerBtn.addEventListener('click', function () { toggleShellNavDrawer(true); });
        }
        navDrawer.addEventListener('click', function (e) {
            const anchor = e.target.closest('a');
            if (!anchor) return;
            const href = anchor.getAttribute('href');
            if (!href || href.startsWith('javascript:') || href.startsWith('#')) return;
            e.preventDefault();
            toggleShellNavDrawer(true);
            navigateTo(href, false);
        });
    }
    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape') {
            if (navDrawer && navDrawer.classList.contains('is-open')) toggleShellNavDrawer(true);
            if (notifOpen && typeof window.closeNotifPanel === 'function') window.closeNotifPanel();
        }
    });

    // ── Header Theme Toggle Button Handler ──
    const themeToggleBtn = document.getElementById('shellThemeToggle');
    if (themeToggleBtn) {
        themeToggleBtn.addEventListener('click', function () {
            const currentTheme = document.documentElement.getAttribute('data-theme') || 'light';
            const nextTheme = currentTheme === 'dark' ? 'light' : 'dark';
            try {
                localStorage.setItem('abhihub_theme', nextTheme);
            } catch (e) {}
            applyShellTheme(nextTheme);
        });
    }

    // ── Back Button Handler ──
    if (backBtn) {
        backBtn.addEventListener('click', function () {
            try {
                showLoader();
                if (activeIframe.contentWindow.history.length > 1) {
                    activeIframe.contentWindow.history.back();
                } else {
                    navigateTo('/home', true);
                }
            } catch (e) {
                navigateTo('/home', true);
            }
        });
    }

    // ── Handle Browser Back / Forward & Android Back Gesture ──
    window.addEventListener('popstate', function (event) {
        showLoader();
        if (event.state && event.state.path) {
            navigateTo(event.state.path, true);
        } else {
            const urlParams = new URLSearchParams(window.location.search);
            const p = urlParams.get('p') || '/home';
            navigateTo(p, true);
        }
    });

    // ── Bridge Messages from Inner Iframe ──
    window.addEventListener('message', function (event) {
        if (event.origin !== window.location.origin) return;
        const msg = event.data;
        if (!msg || typeof msg !== 'object') return;

        switch (msg.type) {
            case 'NAVIGATE_START':
            case 'SHOW_LOADER':
                showLoader();
                break;

            case 'AUTH_EXPIRED':
                destroyIframesAndEscape('/login?next=' + encodeURIComponent(msg.url || '/home'));
                break;

            case 'INVALIDATE_TABS':
                invalidateTabs(msg.tabs);
                break;

            case 'UPLOAD_COMPLETE':
                invalidateTabs(['home', 'library', 'creator-hub', 'trend']);
                break;

            case 'PURCHASE_COMPLETE':
            case 'PLAN_CHANGED':
                invalidateTabs(['home', 'library', 'settings', 'creator-hub']);
                break;

            case 'MODAL_OPEN':
                document.body.classList.add('modal-active');
                break;

            case 'MODAL_CLOSE':
                document.body.classList.remove('modal-active');
                break;

            case 'CHAT_MODE':
                document.body.classList.toggle('in-chat-mode', !!msg.active);
                if (bottomNav) bottomNav.style.display = msg.active ? 'none' : '';
                const aiLauncherEl = document.getElementById('abhiAiLauncher');
                if (aiLauncherEl) aiLauncherEl.style.display = msg.active ? 'none' : '';
                break;

            case 'THEME_CHANGE':
                applyShellTheme(msg.theme);
                break;

            case 'PAGE_READY':
                hideLoader();
                if (msg.title) {
                    updateChrome(msg.path || '', msg.title);
                }
                applyShellTheme();
                break;

            case 'TITLE_CHANGE':
                if (msg.title) {
                    if (pageTitle && headerEl.classList.contains('has-back-nav')) {
                        pageTitle.textContent = msg.title;
                    }
                    document.title = msg.title + ' — AbhiHub';
                }
                break;

            case 'TARIKA_TOGGLE':
                if (typeof window.toggleAbhiAiDrawer === 'function') {
                    window.toggleAbhiAiDrawer();
                }
                break;

            case 'SEARCH_TOGGLE':
                if (typeof window.toggleSearchDrawer === 'function') {
                    window.toggleSearchDrawer(msg.query || '');
                }
                break;

            case 'SEARCH_OPEN':
                if (typeof window.openSearchDrawer === 'function') {
                    window.openSearchDrawer(msg.query || '', msg.opts || undefined);
                }
                break;

            case 'SEARCH_CLOSE':
                if (typeof window.closeSearchDrawer === 'function') {
                    window.closeSearchDrawer();
                }
                break;

            case 'TARIKA_ASK':
                if (typeof window.askAiAboutFile === 'function') {
                    window.askAiAboutFile(msg.prompt || '');
                }
                break;

            case 'TARIKA_SET_DOC':
                if (typeof window.setTarikaDocContext === 'function') {
                    window.setTarikaDocContext(msg.docId, msg.docTitle);
                }
                break;

            case 'GESTURE_SWIPE':
                if (msg.action === 'OPEN_NOTIF') {
                    if (typeof window.openNotifPanel === 'function') window.openNotifPanel();
                } else if (msg.action === 'CLOSE_NOTIF') {
                    if (typeof window.closeNotifPanel === 'function') window.closeNotifPanel();
                } else if (msg.action === 'OPEN_TARIKA') {
                    if (typeof window.openTarikaDrawer === 'function') window.openTarikaDrawer();
                    else if (typeof window.toggleAbhiAiDrawer === 'function') window.toggleAbhiAiDrawer();
                } else if (msg.action === 'CLOSE_TARIKA') {
                    if (typeof window.closeTarikaDrawer === 'function') window.closeTarikaDrawer();
                } else if (msg.action === 'OPEN_SEARCH') {
                    if (typeof window.openSearchDrawer === 'function') window.openSearchDrawer();
                } else if (msg.action === 'CLOSE_SEARCH') {
                    if (typeof window.closeSearchDrawer === 'function') window.closeSearchDrawer();
                }
                break;
        }
    });

    // Expose navigateTo globally so persistent Tarika assistant can navigate active iframe
    window.navigateTo = navigateTo;

    // ── Mobile Keyboard Viewport Resize Handler ──
    if (window.visualViewport) {
        const initialHeight = window.visualViewport.height;
        window.visualViewport.addEventListener('resize', function () {
            // If viewport shrunk by > 150px, virtual keyboard is open
            const isKeyboardOpen = (initialHeight - window.visualViewport.height) > 150;
            if (isKeyboardOpen) {
                document.body.classList.add('keyboard-active');
            } else {
                document.body.classList.remove('keyboard-active');
            }
        });
    }

    // ── Notification Bell in Shell ──
    let notifOpen = false;
    let lastUnreadCount = 0;

    function timeAgo(iso) {
        const diff = Date.now() - new Date(iso).getTime();
        const m = Math.floor(diff / 60000);
        if (m < 1) return 'just now';
        if (m < 60) return m + 'm ago';
        const h = Math.floor(m / 60);
        if (h < 24) return h + 'h ago';
        return Math.floor(h / 24) + 'd ago';
    }

    function renderNotifications(items) {
        if (!notifList) return;
        if (!items || !items.length) {
            notifList.innerHTML = `
              <div class="notif-empty-state" style="text-align:center; padding:2rem 1rem; color:#64748b;">
                <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" style="margin:0 auto 0.5rem; display:block; opacity:0.6;">
                  <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"></path>
                  <path d="M13.73 21a2 2 0 0 1-3.46 0"></path>
                </svg>
                <div style="font-weight:600; font-size:0.85rem; color:#1e293b;">All caught up!</div>
                <div style="font-size:0.75rem; margin-top:2px;">No new notifications</div>
              </div>`;
            return;
        }

        const iconSvg = n => n.type === 'file_view' 
            ? '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path><circle cx="12" cy="7" r="3"></circle></svg>'
            : '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"></path><path d="M13.73 21a2 2 0 0 1-3.46 0"></path></svg>';

        notifList.innerHTML = items.map(n => `
            <div class="notif-item ${n.is_read ? '' : 'unread'}" data-notif-id="${n.id}" data-link="${n.target_url || '/notifications'}" style="padding:10px 14px;border-bottom:1px solid #f1f5f9;cursor:pointer;display:flex;gap:10px;align-items:flex-start;">
                <div style="margin-top:2px;color:#2563eb;">${iconSvg(n)}</div>
                <div style="flex:1;min-width:0;">
                    <div style="font-weight:600;font-size:0.875rem;color:#1e293b;">${n.title}</div>
                    <div style="font-size:0.8rem;color:#64748b;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${n.message}</div>
                    <div style="font-size:0.75rem;color:#94a3b8;margin-top:2px;">${timeAgo(n.created_at)}</div>
                </div>
                ${!n.is_read ? '<div style="width:8px;height:8px;border-radius:50%;background:#2563eb;align-self:center;"></div>' : ''}
            </div>
        `).join('');
    }

    let pollIntervalMs = 60 * 1000;
    const MIN_POLL_MS = 60 * 1000;
    const MAX_POLL_MS = 10 * 60 * 1000;
    let pollTimer = null;

    function scheduleNextPoll() {
        clearTimeout(pollTimer);
        if (!document.hidden) {
            pollTimer = setTimeout(() => fetchNotifications(true), pollIntervalMs);
        }
    }

    function renderShellAccount(meta) {
        if (!meta) return;
        const isPremium = !!meta.is_premium;
        const isClaimed = !!meta.is_claimed;
        const days = Number(meta.promo_days_remaining || 0);
        const pct = Number(meta.creator_pct || (isClaimed ? 90 : 70));

        const setText = (id, txt) => { const el = document.getElementById(id); if (el) el.textContent = txt; };
        const setHtml = (id, html) => { const el = document.getElementById(id); if (el) el.innerHTML = html; };

        if (meta.credits !== undefined) setText('shellPaperViews', meta.credits);
        if (meta.wallet_balance !== undefined) setText('shellUserWallet', '₹' + Number(meta.wallet_balance).toFixed(2));
        setText('shellCreatorPct', pct + '%');
        const premBadge = document.getElementById('drawerPremiumBadge');
        if (premBadge) premBadge.hidden = !isPremium;
        const subTier = document.getElementById('drawerSubTier');
        if (subTier && isPremium) subTier.textContent = 'Premium';

        const label = document.getElementById('shellOfferLabel');
        const text = document.getElementById('shellOfferText');
        const status = document.getElementById('shellOfferStatus');
        const claimWrap = document.getElementById('shellClaimWrap');
        const box = document.getElementById('shellOfferBox');

        if (isPremium) {
            // Premium users: plan end date and royalty rate, no claim prompt.
            setText('shellRoyaltySub', 'Premium Plan');
            if (label) label.textContent = 'PREMIUM MEMBER';
            if (text) text.textContent = 'Premium benefits active';
            let endTxt = 'Active';
            if (meta.subscription_expires_at) {
                const d = new Date(meta.subscription_expires_at);
                endTxt = 'Expires ' + d.toLocaleDateString([], { month: 'short', day: 'numeric', year: 'numeric' });
            }
            if (status) status.textContent = endTxt;
            if (claimWrap) claimWrap.innerHTML = '';
        } else if (isClaimed && days > 0) {
            setText('shellRoyaltySub', 'Launch Deal');
            if (label) label.textContent = 'LAUNCH DEAL EXCLUSIVE';
            if (text) text.textContent = pct + '% Creator Royalties & Free Paper View Packs';
            if (status) status.textContent = days + ' days remaining';
            if (claimWrap) claimWrap.innerHTML = '<span class="notif-active-pill">Active</span>';
        } else if (isClaimed) {
            setText('shellRoyaltySub', 'Standard');
            if (label) label.textContent = 'CREATOR PLAN';
            if (text) text.textContent = 'Standard 70% royalties';
            if (status) status.textContent = 'Launch deal ended';
            if (claimWrap) claimWrap.innerHTML = '';
        } else {
            setText('shellRoyaltySub', 'Launch Deal');
            if (label) label.textContent = 'LAUNCH DEAL EXCLUSIVE';
            if (text) text.textContent = '90% Creator Royalties & Free Paper View Packs';
            if (status) status.textContent = '90 Days Available';
            if (claimWrap) {
                claimWrap.innerHTML = '<button type="button" class="notif-claim-btn" onclick="window.claimCreatorPromo && window.claimCreatorPromo()">Claim 90%</button>';
            }
        }
        if (box) box.dataset.state = isPremium ? 'premium' : (isClaimed ? 'claimed' : 'unclaimed');
    }

    window.claimCreatorPromo = async function () {
        const btn = document.getElementById('btnClaimPromo');
        if (!btn || btn.disabled) return;
        btn.disabled = true;
        btn.textContent = 'Activating…';
        try {
            const r = await fetch('/api/claim-promo', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' }
            });
            const d = await r.json();
            if (d && d.success) {
                renderShellAccount({
                    is_premium: false,
                    is_claimed: true,
                    promo_days_remaining: d.promo_days_remaining || 90,
                    creator_pct: d.creator_pct || 90
                });
            } else {
                btn.disabled = false;
                btn.textContent = 'Claim 90%';
            }
        } catch (e) {
            btn.disabled = false;
            btn.textContent = 'Claim 90%';
        }
    };

    async function fetchNotifications(silent = true) {
        if (document.hidden) return;
        try {
            const resp = await fetch('/api/my-notifications?limit=20', { signal: AbortSignal.timeout(8000) });
            if (!resp.ok) throw new Error('HTTP ' + resp.status);
            const data = await resp.json();
            if (data.success) {
                pollIntervalMs = MIN_POLL_MS; // reset on success
                lastUnreadCount = data.unread || 0;
                if (notifBadge) {
                    if (lastUnreadCount > 0) {
                        notifBadge.style.display = 'block';
                        notifBadge.textContent = lastUnreadCount > 9 ? '9+' : lastUnreadCount;
                    } else {
                        notifBadge.style.display = 'none';
                    }
                }
                if (data.user_meta) renderShellAccount(data.user_meta);
                if (notifOpen || !silent) {
                    renderNotifications(data.data || []);
                }
            }
        } catch (e) {
            // Exponential backoff on failure
            pollIntervalMs = Math.min(pollIntervalMs * 2, MAX_POLL_MS);
        } finally {
            scheduleNextPoll();
        }
    }

    document.addEventListener('visibilitychange', function () {
        if (!document.hidden) {
            fetchNotifications(true);
        } else {
            clearTimeout(pollTimer);
        }
    });

    const notifBackdrop = document.getElementById('shellNotifBackdrop');

    function updateWalletBalance() {
        fetch('/api/creator/wallet')
            .then(res => res.json())
            .then(data => {
                if (data && data.success && data.wallet) {
                    const w = data.wallet;
                    const bal = (w.withdrawable_balance > 0) ? w.withdrawable_balance : (w.pending_balance || 0);
                    const el = document.getElementById('shellUserWallet');
                    if (el) el.textContent = '₹' + Number(bal).toFixed(2);
                    const pctEl = document.getElementById('shellCreatorPct');
                    if (pctEl && w.creator_commission_pct) pctEl.textContent = w.creator_commission_pct + '%';
                }
            })
            .catch(() => {});
    }

    window.openNotifPanel = function () {
        notifOpen = true;
        document.body.classList.add('notif-open');
        if (typeof window.closeSearchDrawer === 'function') window.closeSearchDrawer();
        if (typeof window.closeTarikaDrawer === 'function') window.closeTarikaDrawer();
        if (notifPanel) {
            notifPanel.style.transform = '';
            notifPanel.classList.add('open');
        }
        if (notifBackdrop) {
            notifBackdrop.style.display = 'block';
            requestAnimationFrame(() => notifBackdrop.classList.add('active'));
        }
        fetchNotifications(false);
        updateWalletBalance();
    };

    window.closeNotifPanel = function () {
        notifOpen = false;
        document.body.classList.remove('notif-open');
        if (notifPanel) {
            notifPanel.classList.remove('open');
            notifPanel.style.transform = '';
        }
        if (notifBackdrop) {
            notifBackdrop.classList.remove('active');
            setTimeout(() => { if (!notifOpen && notifBackdrop) notifBackdrop.style.display = 'none'; }, 260);
        }
    };

    if (notifBackdrop) {
        notifBackdrop.addEventListener('click', function () {
            window.closeNotifPanel();
        });
    }

    window.toggleNotifPanel = function () {
        if (notifOpen) window.closeNotifPanel();
        else window.openNotifPanel();
    };

    if (notifBell) {
        notifBell.addEventListener('click', function () {
            window.toggleNotifPanel();
        });
    }

    const shellSearchBtn = document.getElementById('shellSearchBtn');
    if (shellSearchBtn) {
        shellSearchBtn.addEventListener('click', function (e) {
            e.preventDefault();
            if (notifOpen && typeof window.closeNotifPanel === 'function') {
                window.closeNotifPanel();
            }
            if (typeof window.toggleSearchDrawer === 'function') {
                window.toggleSearchDrawer();
            }
        });
    }

    // Click inside notification panel -> load destination inside active iframe!
    if (notifPanel) {
        notifPanel.addEventListener('click', function (e) {
            const item = e.target.closest('.notif-item');
            if (item) {
                const targetUrl = item.getAttribute('data-link');
                const notifId = item.getAttribute('data-notif-id');
                if (notifId) {
                    fetch('/api/notifications/' + notifId + '/read', { method: 'POST' }).catch(() => {});
                }
                window.closeNotifPanel();
                if (targetUrl) {
                    navigateTo(targetUrl);
                }
                return;
            }

            const markAllBtn = e.target.closest('[data-action="markAllRead"]');
            if (markAllBtn) {
                fetch('/api/my-notifications/read', { method: 'POST' })
                    .then(() => {
                        if (notifBadge) notifBadge.style.display = 'none';
                        fetchNotifications(false);
                    })
                    .catch(() => {});
            }
        });
    }

    // Close panel on outside click
    document.addEventListener('click', function (e) {
        const wrap = document.getElementById('shellNotifWrap');
        if (wrap && !wrap.contains(e.target) && notifOpen && (!notifPanel || !notifPanel.contains(e.target))) {
            window.closeNotifPanel();
        }
    });

    // ── Theme Synchronization ──
    function applyShellTheme(themeValue) {
        try {
            const theme = themeValue || localStorage.getItem('abhihub_theme') || 'system';
            const isDark = theme === 'dark' || (theme === 'system' && window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches);
            document.documentElement.setAttribute('data-theme', isDark ? 'dark' : 'light');

            // Update Header Theme Toggle Icons
            const sunIcon = document.querySelector('.theme-icon-sun');
            const moonIcon = document.querySelector('.theme-icon-moon');
            if (sunIcon && moonIcon) {
                if (isDark) {
                    sunIcon.style.display = 'none';
                    moonIcon.style.display = 'block';
                } else {
                    sunIcon.style.display = 'block';
                    moonIcon.style.display = 'none';
                }
            }

            var themeFrames = [iframeMain, iframeUpload];
            Object.keys(tabCache).forEach(function (k) {
                if (tabCache[k] && tabCache[k].iframe) themeFrames.push(tabCache[k].iframe);
            });
            themeFrames.forEach(function (iframe) {
                try {
                    if (iframe && iframe.contentDocument && iframe.contentDocument.documentElement) {
                        iframe.contentDocument.documentElement.setAttribute('data-theme', isDark ? 'dark' : 'light');
                    }
                } catch (e) {}
            });
        } catch (e) {}
    }

    applyShellTheme();

    if (window.matchMedia) {
        window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', function () {
            applyShellTheme();
        });
    }

    window.addEventListener('storage', function (e) {
        if (e.key === 'abhihub_theme') {
            applyShellTheme(e.newValue);
        }
    });

    // ── Initial Boot ──
    const urlParams = new URLSearchParams(window.location.search);
    const initialPath = urlParams.get('p') || '/home';
    const initialTab = getTabForPath(initialPath.split('?')[0]);
    if (initialTab && initialTab.id !== 'upload' && iframeMain) {
        iframeMain.dataset.tabId = initialTab.id;
        iframeMain.dataset.userId = currentUserId;
        tabCache[getTabCacheKey(initialTab.id)] = {
            iframe: iframeMain,
            tabId: initialTab.id,
            path: initialPath,
            loadedAt: 0,
            dirty: false,
            userId: currentUserId
        };
    }
    if (iframeMain.getAttribute('src') !== initialPath) {
        iframeMain.src = initialPath;
    }

    // Clear tab caches on sign-out click
    document.addEventListener('click', function (e) {
        var logoutLink = e.target.closest('a[href*="/logout"]');
        if (logoutLink) clearAllTabCaches();
    }, true);

    // Highlight initial tab
    updateChrome(initialPath, 'AbhiHub');

    // Defer initial notification polling so it never contends with dashboard render
    if ('requestIdleCallback' in window) {
        requestIdleCallback(function () { fetchNotifications(true); updateWalletBalance(); }, { timeout: 3000 });
    } else {
        setTimeout(function () { fetchNotifications(true); updateWalletBalance(); }, 2500);
    }

    // ── Apple-Style Scroll Reveal Observer ──
    function initMotionReveals() {
        if (!('IntersectionObserver' in window) || (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches)) {
            return;
        }
        const observer = new IntersectionObserver((entries, obs) => {
            entries.forEach(entry => {
                if (entry.isIntersecting) {
                    entry.target.classList.add('motion-fade-up');
                    obs.unobserve(entry.target);
                }
            });
        }, { threshold: 0.08, rootMargin: '0px 0px -30px 0px' });

        document.querySelectorAll('.apple-card, .media-card, .motion-reveal').forEach(el => {
            observer.observe(el);
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initMotionReveals);
    } else {
        initMotionReveals();
    }

    // Expose shell navigation to security module & custom context menu
    window.navigateTo = navigateTo;
})();
