console.log('[script.js] Loading started...');
// Slider functionality
let currentSlide = 0;

function showSlide(index) {
    const slides = document.querySelectorAll('.slides .notice-board');
    if (index >= slides.length) {
        currentSlide = 0;
    } else if (index < 0) {
        currentSlide = slides.length - 1;
    } else {
        currentSlide = index;
    }

    // Hide all slides and show the current one
    slides.forEach((slide, i) => {
        slide.style.display = i === currentSlide ? 'block' : 'none';
        slide.style.opacity = i === currentSlide ? '1' : '0';
    });
}

function changeSlide(direction) {
    clearInterval(autoSlideInterval); // Reset auto-slide timer on manual change
    showSlide(currentSlide + direction);
    autoSlideInterval = setInterval(() => {
        changeSlide(1);
    }, 5000); // Restart auto-slide timer
}

// Auto-slide functionality with reset on manual change
let autoSlideInterval = setInterval(() => {
    changeSlide(1);
}, 5000); // Change slide every 5 seconds

// Initialize the slider
document.addEventListener('DOMContentLoaded', () => {
    showSlide(currentSlide);
});

// Enhanced search functionality
const navbarSearchIcon = document.getElementById('navbarSearchIcon');
const topSearchForm = document.getElementById('navSearchOverlay');
const closeTopSearch = document.getElementById('navSearchClose');
const searchInput = topSearchForm?.querySelector('.nav-search-field');

if (navbarSearchIcon && topSearchForm && closeTopSearch && searchInput) {
    // Show search form when navbar search icon is clicked
    navbarSearchIcon.addEventListener('click', function (e) {
        e.preventDefault();
        topSearchForm.style.display = 'block';
        // Add entrance animation
        topSearchForm.style.animation = 'slideDown 0.3s ease-out';
        // Small delay to ensure form is visible before focusing
        setTimeout(() => {
            searchInput.focus();
        }, 150);
    });

    // Close search form with animation
    function closeSearchForm() {
        // Add exit animation
        topSearchForm.style.animation = 'slideUp 0.25s ease-in';
        setTimeout(() => {
            topSearchForm.style.display = 'none';
            searchInput.value = ''; // Clear input when closing
        }, 250);
    }

    closeTopSearch.addEventListener('click', closeSearchForm);

    // Close search form with Escape key
    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape' && topSearchForm.style.display === 'block') {
            closeSearchForm();
        }
    });

    // Prevent form submission if search input is empty
    topSearchForm.addEventListener('submit', function (e) {
        const searchValue = searchInput.value.trim();
        if (!searchValue) {
            e.preventDefault();
            searchInput.focus();
            // Add a subtle shake animation for empty search
            searchInput.style.animation = 'shake 0.4s ease-in-out';
            setTimeout(() => {
                searchInput.style.animation = '';
            }, 400);
        }
    });

    // Close search form when clicking outside
    document.addEventListener('click', function (e) {
        if (topSearchForm.style.display === 'block' &&
            !topSearchForm.contains(e.target) &&
            !navbarSearchIcon.contains(e.target)) {
            closeSearchForm();
        }
    });
}

// Red dot notification for Account
function updateAccountRedDot() {
    const redDot = document.getElementById('accountRedDot');
    if (!redDot) return; // Element may not exist on all pages
    try {
        if (!localStorage.getItem('accountVisited')) {
            redDot.style.display = 'block';
        } else {
            redDot.style.display = 'none';
        }
    } catch (_) {}
}
updateAccountRedDot();
const accountNavItem = document.getElementById('accountNavItem');
if (accountNavItem) {
    accountNavItem.addEventListener('click', function () {
        try {
            localStorage.setItem('accountVisited', '1');
            updateAccountRedDot();
        } catch (_) {}
    });
}

// Hide navbar on scroll down, show on scroll up (improved)
(function () {
    let lastScrollY = window.scrollY;
    let ticking = false;
    const navbar = document.querySelector('.navbar');
    const topSearchForm = document.getElementById('navSearchOverlay');

    function onScroll() {
        if (!navbar) return;

        // Don't hide navbar if search form is open
        if (topSearchForm && topSearchForm.style.display === 'block') {
            return;
        }

        const currentScrollY = window.scrollY;
        if (currentScrollY > lastScrollY && currentScrollY > 50) {
            // Scrolling down
            navbar.classList.add('hide-navbar');
        } else {
            // Scrolling up
            navbar.classList.remove('hide-navbar');
        }
        lastScrollY = currentScrollY;
        ticking = false;
    }

    window.addEventListener('scroll', function () {
        if (!ticking) {
            window.requestAnimationFrame(onScroll);
            ticking = true;
        }
    }, { passive: true });
})();

// Search Manager
const SearchManager = {
    cache: null,
    searchDebounceTimer: null,
    searchHistory: [],
    MAX_HISTORY: 5,
    baseLimit: 12,
    displayLimit: 12,
    currentResults: [],

    searchAbortController: null,
    suggestAbortController: null,
    suggestDebounceTimer: null,
    suggestResultCache: new Map(),
    suggestTypeahead: null,
    debouncedSearch: null,

    elements: {
        _ss: () => document.querySelector(".ss-search"),
        fileName: function() { const s = this._ss(); return s ? s.querySelector("#searchFileName") : null; },
        author: function() { const s = this._ss(); return s ? s.querySelector("#searchAuthor") : null; },
        college: function() { const s = this._ss(); return s ? s.querySelector("#searchCollege") : null; },
        branch: function() { const s = this._ss(); return s ? s.querySelector("#searchBranch") : null; },
        semester: function() { const s = this._ss(); return s ? s.querySelector("#searchSemester") : null; },
        type: function() { const s = this._ss(); return s ? s.querySelector("#searchType") : null; },
        subject: function() { const s = this._ss(); return s ? s.querySelector("#searchSubject") : null; },
        year: function() { const s = this._ss(); return s ? s.querySelector("#searchYear") : null; },
        sort: function() { const s = this._ss(); return s ? s.querySelector("#searchSort") : null; },
        results: function() { const s = this._ss(); return s ? s.querySelector("#searchResults") : null; },
        noResults: function() { const s = this._ss(); return s ? s.querySelector("#noResults") : null; },
        loader: function() { const s = this._ss(); return s ? s.querySelector("#loader") : null; },
        error: function() { const s = this._ss(); return s ? s.querySelector("#error") : null; },
        history: function() { const s = this._ss(); return s ? s.querySelector("#searchHistory") : null; },
        suggestions: function() { const s = this._ss(); return s ? s.querySelector("#searchSuggestions") : null; },
        pills: function() { const s = this._ss(); return s ? s.querySelector("#searchActivePills") : null; },
        relaxationBanner: function() { const s = this._ss(); return s ? s.querySelector("#searchRelaxationBanner") : null; },
        typoBanner: function() { const s = this._ss(); return s ? s.querySelector("#searchTypoBanner") : null; }
    },
    activeSuggestionElements: [],
    focusedSuggestionIndex: -1,

    async init() {
        console.log('[SearchManager] Initializing v3 discovery engine...');
        this.loadSearchHistory();
        this.suggestTypeahead = window.AbhiHubTypeahead
            ? window.AbhiHubTypeahead.create({ minChars: 2, cacheLimit: 40 })
            : null;
        this.debouncedSearch = window.AbhiHubTypeahead
            ? window.AbhiHubTypeahead.debounce(() => this.performSearch(), 275)
            : null;
        this.setupEventListeners();

        // Load the local catalogue for client-side filtering, but never search merely
        // because the page loaded or the browser restored/autofilled an input value.
        if (this.elements.results()) {
            this.preloadData();
        } else {
            const triggerPreload = () => {
                if (!this.cache && !this._preloading) {
                    this._preloading = true;
                    this.preloadData().finally(() => { this._preloading = false; });
                }
            };
            const fileInput = this.elements.fileName();
            if (fileInput) {
                fileInput.addEventListener('focus', triggerPreload, { once: true });
            }
            document.getElementById('navSearchOverlay')?.addEventListener('click', triggerPreload, { once: true });
            document.getElementById('navbarSearchIcon')?.addEventListener('click', triggerPreload, { once: true });
        }
    },

    loadSearchHistory() {
        try {
            const saved = localStorage.getItem('searchHistory');
            if (saved) {
                this.searchHistory = JSON.parse(saved);
                this.updateSearchHistoryUI();
            }
        } catch (error) {
            console.error('Failed to load search history:', error);
        }
    },

    saveSearchHistory() {
        try {
            localStorage.setItem('searchHistory', JSON.stringify(this.searchHistory));
        } catch (error) {
            console.error('Failed to save search history:', error);
        }
    },

    addToSearchHistory(query) {
        if (!query) return;
        this.searchHistory = this.searchHistory.filter(item => item !== query);
        this.searchHistory.unshift(query);
        if (this.searchHistory.length > this.MAX_HISTORY) {
            this.searchHistory.pop();
        }
        this.saveSearchHistory();
        this.updateSearchHistoryUI();
    },

    updateSearchHistoryUI() {
        const container = this.elements.history();
        if (!container) return;
        container.innerHTML = '';
        this.searchHistory.forEach(query => {
            const tag = document.createElement('button');
            tag.className = 'ss-tag';
            tag.textContent = query;
            tag.addEventListener('click', () => {
                const fileNameInput = this.elements.fileName();
                if (fileNameInput) {
                    fileNameInput.value = query;
                    this.performSearch();
                }
            });
            container.appendChild(tag);
        });
    },

    setupEventListeners() {
        // hidden btn still works for hero search form compatibility
        document.getElementById("searchBtn")?.addEventListener("click", () => this.performSearch());

        // Search Input & Suggestions
        const clearBtn = document.getElementById('searchClearBtn');
        const fileInput = this.elements.fileName();
        if (fileInput && clearBtn) {
            fileInput.addEventListener('input', (event) => {
                if (!event.isTrusted) return;
                const val = fileInput.value.trim();
                clearBtn.style.display = val ? 'block' : 'none';
                this.fetchSuggestions(val);
                this.debounceSearch();
            });
            fileInput.addEventListener('keydown', e => {
                if (!e.isTrusted) return;
                const sugBox = this.elements.suggestions();
                const isSugVisible = sugBox && sugBox.style.display !== 'none';

                if (e.key === 'ArrowDown' && isSugVisible) {
                    e.preventDefault();
                    this.navigateSuggestions(1);
                } else if (e.key === 'ArrowUp' && isSugVisible) {
                    e.preventDefault();
                    this.navigateSuggestions(-1);
                } else if (e.key === 'Enter') {
                    if (isSugVisible && this.focusedSuggestionIndex >= 0 && this.activeSuggestionElements[this.focusedSuggestionIndex]) {
                        e.preventDefault();
                        this.applySuggestion(this.activeSuggestionElements[this.focusedSuggestionIndex].item);
                    } else {
                        this.closeSuggestions();
                        this.performSearch();
                    }
                } else if (e.key === 'Escape') {
                    this.closeSuggestions();
                }
            });
            clearBtn.addEventListener('click', () => {
                fileInput.value = '';
                clearBtn.style.display = 'none';
                this.closeSuggestions();
                fileInput.focus();
                this.performSearch();
            });
        }

        // Close suggestions on outside click
        document.addEventListener('click', (e) => {
            const sug = this.elements.suggestions();
            const inp = this.elements.fileName();
            if (sug && !sug.contains(e.target) && e.target !== inp) {
                this.closeSuggestions();
            }
        });

        // Selects — instant search on change
        ['searchCollege','searchBranch','searchSemester','searchType','searchSubject','searchYear','searchSort'].forEach(id => {
            const el = this.elements._ss() ? this.elements._ss().querySelector('#' + id) : document.getElementById(id);
            el?.addEventListener('change', (e) => {
                e.target.classList.toggle('active', !!e.target.value);
                this.performSearch();
            });
        });
    },

    async fetchSuggestions(query) {
        clearTimeout(this.suggestDebounceTimer);
        const sugBox = this.elements.suggestions();
        if (!query || query.length < 2) {
            if (this.suggestAbortController) this.suggestAbortController.abort();
            if (this.suggestTypeahead) this.suggestTypeahead.cancel();
            if (sugBox) sugBox.style.display = 'none';
            return;
        }

        this.suggestDebounceTimer = setTimeout(async () => {
            const requestedQuery = query;
            if (this.suggestAbortController) this.suggestAbortController.abort();
            const colVal = this.elements.college()?.value || '';
            const url = `/api/v2/suggest?q=${encodeURIComponent(query)}&college_id=${encodeURIComponent(colVal)}`;

            try {
                let data;
                if (this.suggestTypeahead) {
                    data = await this.suggestTypeahead.request(query, url);
                } else {
                    const cacheKey = `${colVal}|${query.toLowerCase().replace(/\\s+/g, ' ')}`;
                    data = this.suggestResultCache.get(cacheKey);
                    if (!data) {
                        this.suggestAbortController = new AbortController();
                        const res = await fetch(url, { signal: this.suggestAbortController.signal });
                        data = await res.json();
                        this.suggestResultCache.set(cacheKey, data);
                        if (this.suggestResultCache.size > 40) this.suggestResultCache.delete(this.suggestResultCache.keys().next().value);
                    }
                }
                if (this.elements.fileName()?.value.trim() !== requestedQuery) return;
                if (data.success && (data.detected || (data.suggestions && data.suggestions.length))) {
                    this.renderSuggestions(data);
                } else {
                    if (sugBox) sugBox.style.display = 'none';
                }
            } catch (err) {
                if (err.name !== 'AbortError') {
                    console.warn('[SearchManager] Suggest error:', err);
                }
            }
        }, 275);
    },

    renderSuggestions(data) {
        const box = this.elements.suggestions();
        if (!box) return;
        box.innerHTML = '';

        const items = data.suggestions || (Array.isArray(data) ? data : []);
        const detected = data.detected;
        const groups = data.groups || {};

        this.focusedSuggestionIndex = -1;
        this.activeSuggestionElements = [];

        // 1. Detected Intent (Top Row)
        if (detected) {
            const row = document.createElement('div');
            row.className = 'ss-sug-detected';
            row.tabIndex = 0;
            row.innerHTML = `
                <div style="display:flex;align-items:center;">
                    <span class="ss-sug-detected-badge">⚡ Detected</span>
                    <span class="ss-sug-title" style="color:#1d4ed8;">${detected.label}</span>
                </div>
                <span class="ss-sug-tag" style="background:#dbeafe;color:#1e40af;">Filter</span>
            `;
            row.addEventListener('click', () => {
                this.applySuggestion(detected);
            });
            box.appendChild(row);
            this.activeSuggestionElements.push({ el: row, item: detected });
        }

        // 2. Grouped Sections
        const groupLabels = {
            subjects: '📚 Subjects & Codes',
            colleges: '🏫 Colleges',
            branches: '🌿 Branches / Departments',
            uploaders: '👤 Uploaders'
        };

        let hasGroups = false;
        Object.entries(groupLabels).forEach(([groupKey, groupLabel]) => {
            const list = groups[groupKey];
            if (list && list.length) {
                hasGroups = true;
                const header = document.createElement('div');
                header.className = 'ss-sug-group-header';
                header.textContent = groupLabel;
                box.appendChild(header);

                list.forEach(item => {
                    const row = document.createElement('div');
                    row.className = 'ss-suggestion-item';
                    row.tabIndex = 0;
                    row.innerHTML = `
                        <div>
                            <span class="ss-sug-title">${item.title}</span>
                            <span class="ss-sug-sub">${item.subtitle ? ' — ' + item.subtitle : ''}</span>
                        </div>
                        <span class="ss-sug-tag">${item.type}</span>
                    `;
                    row.addEventListener('click', () => {
                        this.applySuggestion(item);
                    });
                    box.appendChild(row);
                    this.activeSuggestionElements.push({ el: row, item: item });
                });
            }
        });

        // Fallback to flat items if no groups were rendered
        if (!hasGroups && !detected && items.length) {
            items.forEach(item => {
                const row = document.createElement('div');
                row.className = 'ss-suggestion-item';
                row.tabIndex = 0;
                row.innerHTML = `
                    <div>
                        <span class="ss-sug-title">${item.title}</span>
                        <span class="ss-sug-sub">${item.subtitle ? ' — ' + item.subtitle : ''}</span>
                    </div>
                    <span class="ss-sug-tag">${item.type}</span>
                `;
                row.addEventListener('click', () => {
                    this.applySuggestion(item);
                });
                box.appendChild(row);
                this.activeSuggestionElements.push({ el: row, item: item });
            });
        }

        box.style.display = this.activeSuggestionElements.length ? 'block' : 'none';
    },

    navigateSuggestions(step) {
        if (!this.activeSuggestionElements || !this.activeSuggestionElements.length) return;
        if (this.focusedSuggestionIndex >= 0 && this.activeSuggestionElements[this.focusedSuggestionIndex]) {
            this.activeSuggestionElements[this.focusedSuggestionIndex].el.classList.remove('active');
        }
        this.focusedSuggestionIndex += step;
        if (this.focusedSuggestionIndex >= this.activeSuggestionElements.length) this.focusedSuggestionIndex = 0;
        if (this.focusedSuggestionIndex < 0) this.focusedSuggestionIndex = this.activeSuggestionElements.length - 1;

        const target = this.activeSuggestionElements[this.focusedSuggestionIndex];
        if (target) {
            target.el.classList.add('active');
            target.el.scrollIntoView({ block: 'nearest' });
        }
    },

    applySuggestion(item) {
        const input = this.elements.fileName();
        if (item.chip) {
            const chip = item.chip;
            if (chip.type === 'college') {
                const colEl = this.elements.college();
                if (colEl) {
                    const match = Array.from(colEl.options).find(o => o.value === chip.value || (o.textContent || '').toLowerCase().includes((chip.label || '').toLowerCase()));
                    if (match) { colEl.value = match.value; colEl.classList.add('active'); }
                }
                if (input) input.value = '';
            } else if (chip.type === 'branch') {
                const bEl = this.elements.branch();
                if (bEl) {
                    const match = Array.from(bEl.options).find(o => o.value === chip.value || (o.textContent || '').toLowerCase().includes((chip.label || '').toLowerCase()));
                    if (match) { bEl.value = match.value; bEl.classList.add('active'); }
                }
                if (input) input.value = '';
            } else if (chip.type === 'subject') {
                if (input) input.value = chip.value || chip.label;
            } else {
                if (input) input.value = item.query || item.title;
            }
        } else {
            if (input) input.value = item.query || item.title;
        }

        this.closeSuggestions();
        this.performSearch();
    },

    closeSuggestions() {
        const box = this.elements.suggestions();
        if (box) box.style.display = 'none';
        this.focusedSuggestionIndex = -1;
    },

    async preloadData() {
        const loader = this.elements.loader();
        const error = this.elements.error();

        try {
            if (loader) loader.style.display = 'block';
            if (error) error.style.display = 'none';

            console.log('[SearchManager] Loading catalog...');
            await this.loadColleges();
            this.cache = [];
            if (window.AbhiHubIDB) {
                try { this.cache = await window.AbhiHubIDB.getRecentFiles() || []; } catch (_) {}
            }
        } catch (err) {
            console.error("Data preload failed:", err);
            if (error) {
                error.textContent = 'Failed to load file data. Please try again later.';
                error.style.display = 'block';
            }
            this.cache = [];
        } finally {
            if (loader) loader.style.display = 'none';
        }
    },

    populateDropdowns(data) {
        console.log('[SearchManager] Populating dropdowns...');
        const cache = {};
        ['type', 'subject', 'year'].forEach(field => {
            cache[field] = [...new Set(data.map(f => f[field]))].filter(v => v).sort();
        });

        Object.entries(cache).forEach(([field, values]) => {
            this.fillDropdown(`search${field.charAt(0).toUpperCase() + field.slice(1)}`, values);
        });
    },

    async loadColleges() {
        try {
            let colData, branchData;
            if (window.AbhiHubIDB) {
                const [cols, depts] = await Promise.all([
                    window.AbhiHubIDB.getColleges(),
                    window.AbhiHubIDB.getDepartments()
                ]);
                if (cols && cols.length > 0) colData = { success: true, colleges: cols };
                if (depts && depts.length > 0) branchData = { success: true, branches: depts };
            }
            if (!colData || !branchData) {
                const [colRes, branchRes] = await Promise.all([
                    colData ? Promise.resolve(null) : fetch('/api/colleges'),
                    branchData ? Promise.resolve(null) : fetch('/api/branches')
                ]);
                if (colRes) colData = await colRes.json();
                if (branchRes) branchData = await branchRes.json();
            }

            const collegeSelect = document.getElementById('searchCollege');
            if (collegeSelect && colData.success) {
                collegeSelect.innerHTML = '<option value="">All Colleges</option>';
                const validColleges = (colData.colleges || []).filter(c => (Number(c.doc_count) || Number(c.document_count) || 0) > 0);
                validColleges.forEach(c => {
                    const opt = document.createElement('option');
                    opt.value = c.id || c.name;
                    opt.textContent = c.name;
                    collegeSelect.appendChild(opt);
                });

                // Auto-select user's college if defined
                const userCollege = window.ABHIHUB_USER_COLLEGE;
                if (userCollege) {
                    const lc = userCollege.toLowerCase();
                    const options = Array.from(collegeSelect.options);
                    let match = options.find(o => (o.textContent || '').toLowerCase() === lc || (o.value || '').toLowerCase() === lc);
                    if (!match) match = options.find(o => o.textContent && lc.includes(o.textContent.toLowerCase()));
                    if (match) {
                        collegeSelect.value = match.value;
                    }
                }
            }

            const branchSelect = document.getElementById('searchBranch');
            if (branchSelect && branchData.success) {
                branchSelect.innerHTML = '<option value="">🏛 All Branches</option>';
                (branchData.branches || []).forEach(b => {
                    const opt = document.createElement('option');
                    opt.value = b.id || b.name;
                    opt.textContent = b.name || b.abbreviation;
                    branchSelect.appendChild(opt);
                });
            }
        } catch (e) {
            console.warn('[SearchManager] Could not load colleges/branches from API:', e);
        }
    },

    fillDropdown(id, values) {
        const dropdown = document.getElementById(id);
        if (!dropdown) return;

        // Keep the first option (placeholder)
        const firstOption = dropdown.firstElementChild;
        dropdown.innerHTML = '';
        if (firstOption) dropdown.appendChild(firstOption);

        const fragment = document.createDocumentFragment();
        values.forEach(val => {
            const opt = document.createElement("option");
            opt.value = val;
            opt.textContent = val;
            fragment.appendChild(opt);
        });
        dropdown.appendChild(fragment);
    },

    debounceSearch() {
        clearTimeout(this.searchDebounceTimer);
        if (this.debouncedSearch) {
            this.debouncedSearch();
        } else {
            this.searchDebounceTimer = setTimeout(() => this.performSearch(), 275);
        }
    },

    updateActivePills(params) {
        const pillsContainer = this.elements.pills();
        if (!pillsContainer) return;
        pillsContainer.innerHTML = '';

        const activeEntries = [];
        if (params.college && params.college !== 'ALL') {
            const colText = document.getElementById('searchCollege')?.selectedOptions[0]?.textContent || params.college;
            activeEntries.push({ label: colText, key: 'college' });
        } else if (params.college_abbr) {
            activeEntries.push({ label: `🏫 ${params.college_abbr}`, key: 'college_abbr' });
        }
        if (params.branch) {
            const branchText = document.getElementById('searchBranch')?.selectedOptions[0]?.textContent || params.branch;
            activeEntries.push({ label: branchText, key: 'branch' });
        }
        if (params.semester) {
            activeEntries.push({ label: `Sem ${params.semester}`, key: 'semester' });
        }
        if (params.type) {
            activeEntries.push({ label: params.type, key: 'type' });
        }
        if (params.subject) {
            activeEntries.push({ label: params.subject, key: 'subject' });
        }
        if (params.year) {
            activeEntries.push({ label: params.year, key: 'year' });
        }
        if (params.author) {
            activeEntries.push({ label: `👤 ${params.author}`, key: 'author' });
        }

        if (!activeEntries.length) {
            pillsContainer.style.display = 'none';
            return;
        }

        activeEntries.forEach(entry => {
            const pill = document.createElement('span');
            pill.className = 'ss-active-pill';
            pill.innerHTML = `<span>${entry.label}</span><button type="button" aria-label="Remove filter">✕</button>`;
            pill.querySelector('button').addEventListener('click', () => {
                if (entry.key === 'college' || entry.key === 'college_abbr') document.getElementById('searchCollege').value = '';
                if (entry.key === 'branch') document.getElementById('searchBranch').value = '';
                if (entry.key === 'semester') document.getElementById('searchSemester').value = '';
                if (entry.key === 'type') document.getElementById('searchType').value = '';
                if (entry.key === 'subject') document.getElementById('searchSubject').value = '';
                if (entry.key === 'year') document.getElementById('searchYear').value = '';
                if (entry.key === 'author') {
                    const aInput = document.getElementById('searchAuthor');
                    if (aInput) aInput.value = '';
                }
                this.performSearch();
            });
            pillsContainer.appendChild(pill);
        });
        pillsContainer.style.display = 'flex';
    },

    async performSearch() {
        if (!this.cache) await this.preloadData();

        const fileName = this.elements.fileName()?.value.trim();
        const author = this.elements.author()?.value.trim();
        const college = this.elements.college()?.value;
        const branch = this.elements.branch()?.value;
        const semester = this.elements.semester()?.value;
        const type = this.elements.type()?.value;
        const subject = this.elements.subject()?.value;
        const year = this.elements.year()?.value;
        const sort = this.elements.sort()?.value || 'relevance';

        // Guard against single character query unless filters are active
        if (fileName && fileName.length === 1 && !author && !college && !branch && !semester && !type && !subject && !year) {
            return;
        }

        if (fileName) {
            this.addToSearchHistory(fileName);
        }

        const loader = this.elements.loader();
        const noResults = this.elements.noResults();
        const resultsContainer = this.elements.results();
        const relaxationNotice = this.elements.relaxationBanner();
        const typoNotice = this.elements.typoBanner();

        if (loader) loader.style.display = 'block';
        if (noResults) noResults.style.display = 'none';
        if (relaxationNotice) relaxationNotice.style.display = 'none';
        if (typoNotice) typoNotice.style.display = 'none';

        this.updateActivePills({ college, branch, semester, type, subject, year, author });

        // Build API query URL early to deduplicate identical/in-flight searches
        const urlParams = new URLSearchParams();
        if (fileName) urlParams.set('q', fileName);
        if (college) urlParams.set('college_id', college);
        if (branch) urlParams.set('branch', branch);
        if (semester) urlParams.set('sem', semester);
        if (type) urlParams.set('type', type);
        if (subject) urlParams.set('subject', subject);
        if (year) urlParams.set('year', year);
        if (author) urlParams.set('author', author);
        if (sort) urlParams.set('sort', sort);
        const queryKey = urlParams.toString();

        if (queryKey === this._inFlightKey) {
            return;
        }
        if (queryKey === this._lastCompletedKey && resultsContainer && resultsContainer.children.length > 0) {
            if (loader) loader.style.display = 'none';
            return;
        }

        // Cancel previous pending search query
        if (this.searchAbortController) {
            this.searchAbortController.abort();
        }
        this.searchAbortController = new AbortController();
        this._inFlightKey = queryKey;

        try {
            let filtered = [];
            const CACHE_KEY = 'abhihub_search_cache_v1';
            const CACHE_TTL_MS = 30 * 60 * 1000; // 30 minutes

            const readLocalCache = () => {
                try {
                    const raw = localStorage.getItem(CACHE_KEY);
                    if (!raw) return null;
                    const parsed = JSON.parse(raw);
                    if (!parsed || typeof parsed !== 'object' || typeof parsed.entries !== 'object') {
                        throw new Error('corrupt');
                    }
                    return parsed;
                } catch {
                    try { localStorage.removeItem(CACHE_KEY); } catch {}
                    return null;
                }
            };

            const writeLocalCache = (cacheObj) => {
                try {
                    const cutoff = Date.now() - CACHE_TTL_MS;
                    for (const k of Object.keys(cacheObj.entries || {})) {
                        if (!cacheObj.entries[k]?.ts || cacheObj.entries[k].ts < cutoff) delete cacheObj.entries[k];
                    }
                    const keys = Object.keys(cacheObj.entries || {});
                    if (keys.length > 50) {
                        keys.sort((a, b) => (cacheObj.entries[a]?.ts || 0) - (cacheObj.entries[b]?.ts || 0));
                        for (let i = 0; i < keys.length - 50; i++) delete cacheObj.entries[keys[i]];
                    }
                    localStorage.setItem(CACHE_KEY, JSON.stringify(cacheObj));
                } catch {}
            };

            let localStore = readLocalCache() || { version: null, checkedAt: 0, entries: {} };
            const nowMs = Date.now();

            let data = null;
            const cachedEntry = localStore.entries[queryKey];
            const isValidEntry = cachedEntry
                && cachedEntry.ts && (nowMs - cachedEntry.ts) < CACHE_TTL_MS
                && cachedEntry.data && Array.isArray(cachedEntry.data.results);

            if (isValidEntry) {
                data = cachedEntry.data;
            } else {
                const res = await fetch(`/api/v2/search?${queryKey}`, {
                    signal: this.searchAbortController.signal
                });
                data = await res.json();
                if (data && data.success && Array.isArray(data.results)) {
                    const srvVer = data.meta && data.meta.catalog_version;
                    if (srvVer && localStore.version && localStore.version !== srvVer) {
                        localStore.entries = {};
                    }
                    if (srvVer) localStore.version = srvVer;
                    localStore.checkedAt = Date.now();
                    localStore.entries[queryKey] = { ts: Date.now(), data };
                    writeLocalCache(localStore);
                }
            }
            filtered = (data && data.results) || [];
            this._lastCompletedKey = queryKey;

            // Auto-detect and sync compound entities into filter dropdowns & pills
            if (data.meta && data.meta.parsed) {
                const p = data.meta.parsed;
                const colEl = document.getElementById('searchCollege');
                const branchEl = document.getElementById('searchBranch');
                const semEl = document.getElementById('searchSemester');
                const typeEl = document.getElementById('searchType');
                const yearEl = document.getElementById('searchYear');
                const authorEl = document.getElementById('searchAuthor');

                let changed = false;
                if (colEl && !colEl.value) {
                    if (p.college_id) {
                        const match = Array.from(colEl.options).find(o => o.value === p.college_id || (p.college_name && o.textContent.toLowerCase().includes(p.college_name.toLowerCase())));
                        if (match) { colEl.value = match.value; colEl.classList.add('active'); changed = true; }
                    } else if (p.college_abbr) {
                        const match = Array.from(colEl.options).find(o => o.textContent.toLowerCase().includes(`(${p.college_abbr.toLowerCase()})`) || (o.dataset?.abbr || '').toLowerCase() === p.college_abbr.toLowerCase());
                        if (match) { colEl.value = match.value; colEl.classList.add('active'); changed = true; }
                    }
                }
                if (p.department_id && branchEl && !branchEl.value) {
                    const match = Array.from(branchEl.options).find(o => o.value === p.department_id || (p.department_abbr && o.textContent.toLowerCase().includes(p.department_abbr.toLowerCase())));
                    if (match) { branchEl.value = match.value; branchEl.classList.add('active'); changed = true; }
                }
                if (p.semester && semEl && !semEl.value) {
                    semEl.value = String(p.semester);
                    semEl.classList.add('active');
                    changed = true;
                }
                if (p.category && typeEl && !typeEl.value) {
                    const match = Array.from(typeEl.options).find(o => o.textContent.toLowerCase().includes(p.category.toLowerCase()) || o.value.toLowerCase().includes(p.category.toLowerCase()));
                    if (match) { typeEl.value = match.value; typeEl.classList.add('active'); changed = true; }
                }
                if (p.year && yearEl && !yearEl.value) {
                    yearEl.value = String(p.year);
                    yearEl.classList.add('active');
                    changed = true;
                }
                if (p.author && authorEl) {
                    authorEl.value = p.author;
                    changed = true;
                }

                if (changed || p.author || p.college_abbr) {
                    this.updateActivePills({
                        college: colEl ? colEl.value : college,
                        college_abbr: p.college_abbr,
                        branch: branchEl ? branchEl.value : branch,
                        semester: semEl ? semEl.value : semester,
                        type: typeEl ? typeEl.value : type,
                        subject: subject,
                        year: yearEl ? yearEl.value : year,
                        author: p.author || (authorEl ? authorEl.value : author)
                    });
                }
            }

            // Display graceful relaxation message if triggered by backend
            if (relaxationNotice && data.meta && data.meta.relaxation_message) {
                relaxationNotice.textContent = data.meta.relaxation_message;
                relaxationNotice.style.display = 'block';
            }

            // Display typo correction message if did_you_mean is present
            if (typoNotice && data.meta && data.meta.did_you_mean) {
                const corrected = data.meta.did_you_mean;
                const orig = fileName;
                typoNotice.innerHTML = `Showing results for <strong>${corrected}</strong> instead of <em>${orig}</em>. <a id="searchSearchOriginal">Search "${orig}" instead</a>`;
                typoNotice.style.display = 'block';
                document.getElementById('searchSearchOriginal')?.addEventListener('click', () => {
                    const inp = this.elements.fileName();
                    if (inp) inp.value = orig;
                    typoNotice.style.display = 'none';
                    this.performSearch();
                });
            }

            this.displayLimit = this.baseLimit;
            this.currentResults = filtered;
            this.displayResults(this.currentResults);
            
            // Analytics Tracking (non-blocking beacon)
            if (fileName && fileName.length > 2) {
                const payload = JSON.stringify({
                    query: fileName,
                    results_count: filtered.length,
                    relaxed: Boolean(data.meta && data.meta.relaxed)
                });
                if (navigator.sendBeacon) {
                    navigator.sendBeacon('/api/v2/search/analytics', new Blob([payload], { type: 'application/json' }));
                } else {
                    fetch('/api/v2/search/analytics', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        keepalive: true,
                        body: payload
                    }).catch(() => {});
                }
            }
        } catch (error) {
            if (error.name !== 'AbortError') {
                console.error('Search error:', error);
                // Fallback to local cache filtering if offline
                filtered = this.filterResults({ fileName, author, college, type, subject, year, sort });
                this.currentResults = filtered;
                this.displayResults(this.currentResults);
            }
        } finally {
            if (this._inFlightKey === queryKey) this._inFlightKey = null;
            if (loader) loader.style.display = 'none';
        }
    },

    filterResults(terms) {
        // Helper function to sanitize strings for matching
        const sanitize = (str) => {
            if (!str) return '';
            return str.toString().toLowerCase().replace(/[^a-z0-9]/g, '');
        };

        const cleanFileName = sanitize(terms.fileName);
        const cleanAuthor = sanitize(terms.author);

        const results = this.cache.filter(file => {
            // File name matching (matches against file name, subject, and subject code)
            const matchesFileName = !cleanFileName ||
                sanitize(file["file-name"]).includes(cleanFileName) ||
                sanitize(file.subject).includes(cleanFileName) ||
                sanitize(file.subject_code).includes(cleanFileName);

            // Author matching
            const matchesAuthor = !cleanAuthor ||
                sanitize(file.author).includes(cleanAuthor);

            // Exact matches for dropdowns
            const matchesType = !terms.type || file.type === terms.type;
            const matchesSubject = !terms.subject || file.subject === terms.subject;
            const matchesYear = !terms.year || file.year === terms.year;
            const matchesCollege = !terms.college || file.college === terms.college;

            return matchesFileName && matchesAuthor && matchesType && matchesSubject && matchesYear && matchesCollege;
        });

        if (terms.sort) {
            if (terms.sort === 'views_desc') {
                results.sort((a, b) => (b.view_count || 0) - (a.view_count || 0));
            } else if (terms.sort === 'likes_desc') {
                results.sort((a, b) => (b.like_count || 0) - (a.like_count || 0));
            } else if (terms.sort === 'bookmarks_desc') {
                results.sort((a, b) => (b.bookmark_count || 0) - (a.bookmark_count || 0));
            } else if (terms.sort === 'date_desc') {
                results.sort((a, b) => {
                    const dA = a.date ? new Date(a.date) : new Date(0);
                    const dB = b.date ? new Date(b.date) : new Date(0);
                    return dB - dA;
                });
            }
        }
        return results;
    },

    displayResults(results) {
        const container = this.elements.results();
        const noResults = this.elements.noResults();
        const header = document.getElementById('searchResultsHeader');
        const countEl = document.getElementById('searchResultCount');

        if (!container || !noResults) return;

        container.innerHTML = '';
        const hasNoResults = !results.length;
        noResults.style.display = hasNoResults ? 'block' : 'none';

        if (hasNoResults) {
            const query = this.elements.fileName()?.value.trim() || '';
            const srBtn = document.getElementById('searchStoreRoomBtn');
            if (srBtn) {
                srBtn.href = query ? `/store-room?search=${encodeURIComponent(query)}` : '/store-room';
            }
        }

        if (header) header.style.display = 'flex';
        if (countEl) countEl.textContent = `${results.length} result${results.length !== 1 ? 's' : ''}`;

        const loadMoreContainer = document.getElementById('loadMoreContainer');

        if (results.length) {
            const fragment = document.createDocumentFragment();
            const visibleResults = results.slice(0, this.displayLimit);

            const hasMultipleTiers = new Set(visibleResults.map(r => r.tier || 'exact')).size > 1;
            let currentTier = null;

            visibleResults.forEach(file => {
                const tier = file.tier || 'exact';
                if (hasMultipleTiers && tier !== currentTier) {
                    currentTier = tier;
                    const divider = document.createElement('div');
                    divider.className = 'ss-tier-divider';
                    const tierLabel = tier === 'exact' ? '🟢 Exact Matches' : (tier === 'close' ? '🟡 Close Matches' : '🔵 Related Files');
                    const tierClass = `tier-${tier}`;
                    const countInTier = visibleResults.filter(r => (r.tier || 'exact') === tier).length;
                    divider.innerHTML = `
                        <span class="ss-tier-title ${tierClass}">${tierLabel}</span>
                        <span class="ss-tier-count">${countInTier} file${countInTier !== 1 ? 's' : ''}</span>
                    `;
                    fragment.appendChild(divider);
                }
                const card = this.createResultCard(file);
                fragment.appendChild(card);
            });
            container.appendChild(fragment);

            if (loadMoreContainer) {
                loadMoreContainer.style.display = results.length > this.displayLimit ? 'block' : 'none';
            }
        } else if (loadMoreContainer) {
            loadMoreContainer.style.display = 'none';
        }
    },

    loadMore() {
        this.displayLimit += this.baseLimit;
        this.displayResults(this.currentResults);
    },

    createResultCard(file) {
        const card = document.createElement('a');
        const s = str => str ? str.toString()
            .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;').replace(/'/g, '&#039;') : '';

        const cat = (file.type || file.document_category || 'notes').toLowerCase();
        const isPyq = cat.includes('pyq') || cat.includes('paper');
        const isPractical = cat.includes('practical') || cat.includes('lab');
        const typeClass = isPyq ? 'type-pyq' : (isPractical ? 'type-practical' : 'type-notes');
        const typeLabel = isPyq ? 'PYQ' : (isPractical ? 'Lab' : 'Notes');

        const docSvg = isPyq
            ? `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="16" y1="13" x2="8" y2="13"></line><line x1="16" y1="17" x2="8" y2="17"></line></svg>`
            : (isPractical
                ? `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M10 2v7.31"></path><path d="M14 9.3V2"></path><path d="M8.5 2h7"></path><path d="M14 9.3a6.5 6.5 0 1 1-4 0"></path></svg>`
                : `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"></path><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"></path></svg>`
            );

        card.className = `arch-apple-card note-card ${typeClass}`;
        card.href = this.getFileUrl(file);

        const isPaid = Boolean(file.is_paid && (parseFloat(file.price) > 0));
        const priceNum = parseFloat(file.price) || 0;
        const priceBadge = isPaid
            ? `<span class="arch-price-tag paid">₹${priceNum}</span>`
            : `<span class="arch-price-tag">● Free</span>`;
        const aiBadge = (file.has_ocr || file.ocr_text)
            ? `<span class="arch-ai-pill" style="padding:2px 6px;border-radius:980px;background:rgba(99,102,241,0.14);color:#4f46e5;font-size:10px;font-weight:700;" title="AI &amp; OCR text available">✦ AI</span>`
            : '';

        const rawSubj = file.subject || file.title || 'Document';
        const fileTitle = file['file-name'] || file.file_name || file.title || 'Verified Resource';
        const displaySubject = (rawSubj && rawSubj !== 'General Engineering' && rawSubj !== 'General') ? rawSubj : fileTitle;
        const subjCode = file.subject_code || file.search_code || file.branch || 'ENG';
        const collegeAbbr = file.college || file.college_abbreviation || file.year || 'Verified';
        const uploaderName = file.author || file.uploader_name || 'Student Contributor';
        const initial = (uploaderName.charAt(0) || 'S').toUpperCase();
        const viewsCount = file.view_count || 0;

        const tier = file.tier || 'exact';
        const matchBadge = file.match_reason
            ? `<div class="arch-match-pill tier-${tier}" style="display:inline-flex;align-items:center;gap:4px;font-size:11px;font-weight:600;padding:2px 8px;border-radius:980px;margin-bottom:8px;background:rgba(52, 199, 89, 0.1);color:#15803d;border:1px solid rgba(52, 199, 89, 0.2);">
                <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3"><polyline points="20 6 9 17 4 12"></polyline></svg>
                ${s(file.match_reason)}
               </div>`
            : '';

        card.setAttribute('data-title', (fileTitle || '').toLowerCase());
        card.setAttribute('data-subject', displaySubject);
        card.setAttribute('data-category', cat);

        card.innerHTML = `
          <!-- Visual Hero Plate -->
          <div class="arch-card-plate">
            <div class="arch-plate-top">
              <div class="arch-doc-icon-wrap" aria-hidden="true">
                ${docSvg}
              </div>
              <div class="arch-badge-group">
                <span class="arch-type-pill">${typeLabel}</span>
                ${aiBadge}
                ${priceBadge}
              </div>
            </div>
            <div class="arch-plate-bottom">
              <span class="arch-code-capsule">${s(subjCode)}</span>
              <span>•</span>
              <span>${s(collegeAbbr)} Curriculum</span>
            </div>
          </div>

          <!-- Card Body Content -->
          <div class="arch-card-body">
            <h3 class="arch-card-title">${s(displaySubject)}</h3>
            <div class="arch-card-desc">
              ${fileTitle && fileTitle !== displaySubject ? `
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline></svg>
                <span>${s(fileTitle)}</span>
              ` : `
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"></circle><polyline points="12 6 12 12 14 14"></polyline></svg>
                <span>Verified Semester Resource</span>
              `}
            </div>
            ${matchBadge}
            <div class="arch-card-footer">
              <span class="arch-uploader-info" title="${s(uploaderName)}">
                <span class="arch-avatar" aria-hidden="true">${s(initial)}</span>
                <span>${s(uploaderName)}</span>
                <svg class="arch-verified-icon" width="13" height="13" viewBox="0 0 24 24" fill="currentColor" aria-label="Verified Contributor"><path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-2 15l-5-5 1.41-1.41L10 14.17l7.59-7.59L19 8l-9 9z"/></svg>
              </span>
              <div class="arch-footer-right">
                <span class="arch-views-count" title="Total Views">
                  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path><circle cx="12" cy="12" r="3"></circle></svg>
                  <span>${viewsCount}</span>
                </span>
                <div class="arch-action-cta">
                  <span>View</span>
                  <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><line x1="5" y1="12" x2="19" y2="12"></line><polyline points="12 5 19 12 12 19"></polyline></svg>
                </div>
              </div>
            </div>
          </div>
        `;
        return card;
    },

    resetFilters() {
        ['searchCollege','searchBranch','searchSemester','searchType','searchSubject','searchYear','searchAuthor'].forEach(id => {
            const el = document.getElementById(id);
            if (el) { el.value = ''; el.classList.remove('active'); }
        });
        const sort = document.getElementById('searchSort');
        if (sort) sort.value = 'relevance';
        const input = this.elements.fileName();
        if (input) { input.value = ''; document.getElementById('searchClearBtn').style.display = 'none'; }
        const pills = this.elements.pills();
        if (pills) { pills.innerHTML = ''; pills.style.display = 'none'; }
        const banner = this.elements.relaxationBanner();
        if (banner) { banner.style.display = 'none'; }
        this.closeSuggestions();
        this.performSearch();
    },





    getFileUrl(file) {
        // Route ALL documents through the SEO landing page (/resources/<slug_or_uuid>).
        // The resource page proxies the actual file via /api/view-doc — one
        // consistent viewer path for PDFs, images, Firebase and Cloudinary alike.
        const slug = file.canonical_slug || file.slug || file.record_id || file.id || '';
        if (slug) {
            return `/resources/${encodeURIComponent(slug)}`;
        }
        // Legacy fallback: no record id → old direct-viewer URLs
        const path = encodeURIComponent(file["file-path"] || '');
        const source = file.source ? `&source=${encodeURIComponent(file.source)}` : '';

        const formatStr = (file["file-type"] || file.format || '').toLowerCase();
        const fallbackIsPdf = typeof file["file-path"] === 'string' && file["file-path"].toLowerCase().endsWith('.pdf');
        const isPdf = formatStr === 'pdf' || (!formatStr && fallbackIsPdf);

        if (isPdf) {
            return `/view_pdf?pdf_name=${path}`;
        } else {
            return `/preview?file_path=${path}${source}`;
        }
    }
};

// Initialize Search Manager
console.log('[script.js] Setting up DOMContentLoaded for SearchManager...');
document.addEventListener('DOMContentLoaded', () => {
    console.log('[script.js] DOMContentLoaded fired, calling SearchManager.init()');
    SearchManager.init();
});

// Show More functionality for file sections
function showMore(section) {
    const hidden = document.querySelectorAll('.' + section + '-file-card.hidden');
    for (let i = 0; i < 20 && i < hidden.length; i++) {
        hidden[i].classList.remove('hidden');
    }
    if (document.querySelectorAll('.' + section + '-file-card.hidden').length === 0) {
        const btn = document.getElementById(section + '-show-more');
        if (btn) btn.style.display = 'none';
    }
}
// Expose to window for onclick attributes
window.showMore = showMore;

// ==========================================
// Interaction Methods (Likes & Bookmarks)
// ==========================================
window.toggleLike = async function (event, docId) {
    if (!docId) return;
    const btn = event.currentTarget;
    try {
        const res = await fetch('/api/interactions/like', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ document_id: docId })
        });
        const data = await res.json();
        if (data.success) {
            btn.classList.toggle('liked', data.is_liked);
            const countSpan = btn.querySelector('.like-count');
            if (countSpan) countSpan.textContent = data.like_count;
        } else {
            console.error(data.message);
        }
    } catch (e) { console.error('Error toggling like', e); }
};

window.toggleBookmark = async function (event, docId) {
    if (!docId) return;
    const btn = event.currentTarget;
    try {
        const res = await fetch('/api/interactions/bookmark', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ document_id: docId })
        });
        const data = await res.json();
        if (data.success) {
            btn.classList.toggle('bookmarked', data.is_bookmarked);
        } else {
            console.error(data.message);
        }
    } catch (e) { console.error('Error toggling bookmark', e); }
};

window.openComments = function (eventOrId, docIdStr) {
    if (typeof renderCommentModal === 'function') {
        renderCommentModal(docIdStr || eventOrId);
    } else {
        console.error("renderCommentModal is not defined.");
    }
};

window.renderCommentModal = async function (docId) {
    // 1. Check if modal exists, if not create it
    let modal = document.getElementById('comments-modal');
    if (!modal) {
        modal = document.createElement('div');
        modal.id = 'comments-modal';
        modal.className = 'comments-modal-overlay';
        modal.innerHTML = `
            <div class="comments-modal-content">
                <div class="comments-header" style="display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #eee; padding-bottom:10px; margin-bottom:15px;">
                    <h3 style="margin:0; font-size:18px;">Comments</h3>
                    <button class="close-comments-btn" onclick="document.getElementById('comments-modal').classList.remove('active')" style="background:transparent;border:none;font-size:24px;cursor:pointer;">&times;</button>
                </div>
                <div class="comments-list" id="comments-list" style="max-height:300px; overflow-y:auto; padding-right:10px;">
                    <div class="loader-spinner"></div>
                </div>
                <div class="comments-input-area" style="display:flex; gap:10px; margin-top:15px; border-top:1px solid #eee; padding-top:15px;">
                    <input type="text" id="comment-input" placeholder="Add a comment..." style="flex:1; padding:8px 12px; border:1px solid #ccc; border-radius:4px; font-size:14px;" onkeypress="if(event.key === 'Enter') window.submitComment('${docId}')">
                    <button onclick="window.submitComment('${docId}')" style="background:#2563eb; color:white; border:none; padding:8px 16px; border-radius:4px; cursor:pointer;">Post</button>
                </div>
            </div>
        `;
        document.body.appendChild(modal);

        // Modal Overlay Styles
        const modalStyles = document.createElement('style');
        modalStyles.textContent = `
            .comments-modal-overlay {
                position: fixed; top: 0; left: 0; width: 100vw; height: 100vh;
                background: rgba(0,0,0,0.5); z-index: 9999;
                display: flex; justify-content: center; align-items: center;
                opacity: 0; pointer-events: none; transition: opacity 0.3s ease;
                backdrop-filter: blur(3px);
            }
            .comments-modal-overlay.active {
                opacity: 1; pointer-events: all;
            }
            .comments-modal-content {
                background: white; border-radius: 12px; width: 90%; max-width: 500px;
                padding: 20px; box-shadow: 0 10px 25px rgba(0,0,0,0.2);
                transform: translateY(20px); transition: transform 0.3s ease;
                color: #333;
            }
            .comments-modal-overlay.active .comments-modal-content {
                transform: translateY(0);
            }
            .comment-item { display:flex; gap:12px; margin-bottom:15px; }
            .comment-avatar { 
                width:36px; height:36px; border-radius:50%; background:#e0e7ff; 
                display:flex; align-items:center; justify-content:center;
                color:#4338ca; font-weight:bold; flex-shrink:0;
            }
            .comment-content { flex:1; background:#f9fafb; padding:10px 14px; border-radius:8px;}
            .comment-meta { display:flex; justify-content:space-between; margin-bottom:5px; font-size:12px;}
            .comment-author { font-weight:600; color:#111827; }
            .comment-author small { color:#6b7280; font-weight:normal; }
            .comment-date { color:#9ca3af; }
            .comment-text { font-size:14px; line-height:1.4; color:#374151; word-break:break-word;}
        `;
        document.head.appendChild(modalStyles);

        // Close on outside click
        modal.addEventListener('click', (e) => {
            if (e.target === modal) modal.classList.remove('active');
        });
    }

    // Update input handlers with current docId
    const inputField = document.getElementById('comment-input');
    const submitBtn = modal.querySelector('.comments-input-area button');

    // Clear old event listeners by cloning
    const newInput = inputField.cloneNode(true);
    const newBtn = submitBtn.cloneNode(true);

    inputField.parentNode.replaceChild(newInput, inputField);
    submitBtn.parentNode.replaceChild(newBtn, submitBtn);

    newInput.onkeypress = (e) => { if (e.key === 'Enter') window.submitComment(docId); };
    newBtn.onclick = () => window.submitComment(docId);

    // 2. Open modal & fetch data
    modal.classList.add('active');
    const commentsList = document.getElementById('comments-list');
    commentsList.innerHTML = '<div style="margin:20px auto;border:3px solid #f3f3f3;border-top:3px solid #2563eb;border-radius:50%;width:24px;height:24px;animation:spin 1s linear infinite;"></div>';

    try {
        const res = await fetch(`/api/interactions/comments/${docId}`);
        const data = await res.json();

        commentsList.innerHTML = '';
        if (data.success && data.data.length > 0) {
            data.data.forEach(c => {
                const name = c.profiles?.full_name || 'Anonymous';
                const role = c.profiles?.role || 'student';
                const date = new Date(c.created_at).toLocaleDateString();
                commentsList.innerHTML += `
                    <div class="comment-item">
                        <div class="comment-avatar">${name.charAt(0).toUpperCase()}</div>
                        <div class="comment-content">
                            <div class="comment-meta">
                                <span class="comment-author">${name} <small>(${role})</small></span>
                                <span class="comment-date">${date}</span>
                            </div>
                            <div class="comment-text">${c.content.replace(/</g, "&lt;").replace(/>/g, "&gt;")}</div>
                        </div>
                    </div>
                `;
            });
            // scroll to bottom
            commentsList.scrollTop = commentsList.scrollHeight;
        } else {
            commentsList.innerHTML = '<p style="text-align:center; color:#6b7280; margin-top: 20px;">No comments yet. Be the first!</p>';
        }
    } catch (e) {
        console.error("Failed to load comments", e);
        commentsList.innerHTML = '<p style="text-align:center; color:#ef4444; margin-top: 20px;">Failed to load comments.</p>';
    }
};

window.submitComment = async function (docId) {
    const input = document.getElementById('comment-input');
    const content = input.value.trim();
    if (!content) return;

    try {
        const res = await fetch(`/api/interactions/comments/${docId}`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ content })
        });
        const data = await res.json();

        if (data.success) {
            input.value = '';
            // Refresh comments immediately
            window.renderCommentModal(docId);

            // Increment the counter on the UI card
            const cards = document.querySelectorAll('.interaction-bar');
            cards.forEach(bar => {
                const btn = bar.querySelector(`.comment-btn[onclick*="${docId}"]`);
                if (btn) {
                    const cntSpan = btn.querySelector('.comment-count');
                    if (cntSpan) cntSpan.textContent = parseInt(cntSpan.textContent || "0") + 1;
                }
            });
        } else {
            alert(data.message || "Failed to post comment. Ensure you are logged in.");
        }
    } catch (e) {
        console.error("Failed to post comment", e);
        alert("An error occurred while posting.");
    }
};

// Carousel Logic
document.addEventListener('DOMContentLoaded', () => {
    const slides = [
        `Be a part of our community! Join our WhatsApp Channel, Group, and Telegram for latest updates.`,
        `Join us on
            < a href = "https://whatsapp.com/channel/0029VbAixWgLCoWwQwX1D91I" target = "_blank" class="text-green-600 font-semibold hover:underline" > WhatsApp Channel</a >,
                <a href="https://chat.whatsapp.com/F1tnqrY0CUC8diuNiJjExz?mode=ems_copy_t" target="_blank" class="text-green-600 font-semibold hover:underline">WhatsApp Group</a>,
                and
                < a href = "https://t.me/abhi_hub" target = "_blank" class="text-blue-600 font-semibold hover:underline" > Telegram</a > 
      for latest updates!`,
        `New Elite version is here! Be the first to explore new features and improvements.
      < a href = "https://abhi-hub-v02-e1ae04210f71.herokuapp.com/dashboard/" target = "_blank" class="text-blue-600 font-semibold hover:underline" > Get Elite Now!</a > `,
        `Latest Update: If you wish to enjoy the service for free, please share AbhiHub with others.`
    ];

    let current = 0;
    const textDiv = document.getElementById("carousel-text");
    const prevBtn = document.getElementById("prev-btn");
    const nextBtn = document.getElementById("next-btn");

    if (textDiv && prevBtn && nextBtn) {
        function showSlide(idx) {
            textDiv.classList.add('opacity-0'); // fade out
            setTimeout(() => {
                textDiv.innerHTML = slides[idx];
                textDiv.classList.remove('opacity-0'); // fade in
            }, 300);
        }

        function nextSlide() {
            current = (current + 1) % slides.length;
            showSlide(current);
        }

        function prevSlide() {
            current = (current - 1 + slides.length) % slides.length;
            showSlide(current);
        }

        prevBtn.onclick = prevSlide;
        nextBtn.onclick = nextSlide;

        // Initialize carousel
        showSlide(current);
    }
});

// Note: Feature Tour Logic is defined in p_struct.html inline script
// Do not duplicate it here to avoid 'Identifier already declared' errors

// Popup and Hamburger Logic
document.addEventListener('DOMContentLoaded', () => {
    const popupImg = document.getElementById('popupImg');
    const popup = document.getElementById('popup');
    const close = document.getElementById('close');

    // Initialize popup image listeners for elements with 'updates' class
    function initializeImagePopups() {
        const updateImages = document.querySelectorAll('.updates img');
        updateImages.forEach(img => {
            img.addEventListener('click', function () {
                if (popup && popupImg) {
                    popup.style.display = 'flex';
                    popupImg.src = this.src;
                }
            });
        });
    }

    initializeImagePopups();

    // Close popup
    if (close) {
        close.addEventListener('click', () => {
            if (popup) popup.style.display = 'none';
        });
    }

    // Close popup when clicking outside the image
    if (popup) {
        popup.addEventListener('click', (e) => {
            if (e.target === popup) {
                popup.style.display = 'none';
            }
        });
    }

    // Hamburger menu functionality
    const hamburger = document.getElementById('hamburger');
    const menuItems = document.getElementById('menuItems');

    if (hamburger && menuItems) {
        hamburger.addEventListener('click', () => {
            menuItems.classList.toggle('active');
            hamburger.classList.toggle('open');
        });
    }
});
