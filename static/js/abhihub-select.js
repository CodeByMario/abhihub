/**
 * AbhiHubSelect - Universal Searchable Forms with Dependency Mapping
 */
const AbhiHubSelect = {
    instances: {},
    apiCache: {},
    subjectTypeaheads: new WeakMap(),
    
    isDegreeOnlyName(name) {
        if (!name) return false;
        const cleaned = String(name).trim().toLowerCase().replace(/\s+/g, ' ');
        const compact = cleaned.replace(/[^a-z0-9]/g, '');
        const degs = new Set([
            'btech', 'b.tech', 'b tech', 'mtech', 'm.tech', 'm tech',
            'bsc', 'b.sc', 'b sc', 'msc', 'm.sc', 'm sc',
            'bca', 'mca', 'mba', 'bba', 'diploma', 'phd', 'ph.d', 'ph d',
            'be', 'b.e', 'me', 'm.e', 'bcom', 'b.com', 'mcom', 'm.com'
        ]);
        return degs.has(cleaned) || degs.has(compact);
    },

    getSubjectMeta(name, code) {
        if (!name) return { abbr: '', aliases: '' };
        const cleanName = name.toLowerCase().trim();
        const words = cleanName.replace(/[^a-z0-9\s]/g, ' ').split(/\s+/).filter(Boolean);
        const stops = new Set(['and', 'of', 'the', 'in', 'for', 'to', 'with', 'on', 'at', 'a', 'an', '&']);
        const acrMain = words.filter(w => !stops.has(w)).map(w => w[0]).join('');
        const acrAll = words.map(w => w[0]).join('');
        const ALIAS_MAP = {
            'data structures and algorithms': ['dsa', 'ds'],
            'data structures & algorithms': ['dsa', 'ds'],
            'data structures': ['ds', 'dsa'],
            'design and analysis of algorithms': ['daa', 'algo', 'algorithms'],
            'design & analysis of algorithms': ['daa', 'algo', 'algorithms'],
            'database management systems': ['dbms', 'db'],
            'database management system': ['dbms', 'db'],
            'operating systems': ['os'],
            'operating system': ['os'],
            'computer networks': ['cn', 'networks'],
            'computer network': ['cn', 'networks'],
            'theory of computation': ['toc', 'automata', 'flat'],
            'formal languages and automata theory': ['flat', 'toc', 'automata'],
            'formal languages & automata theory': ['flat', 'toc', 'automata'],
            'computer organization and architecture': ['coa', 'cao'],
            'computer organization & architecture': ['coa', 'cao'],
            'computer architecture and organization': ['cao', 'coa'],
            'object oriented programming': ['oop', 'oops', 'java'],
            'object oriented programming using java': ['oop', 'oops', 'java'],
            'software engineering': ['se'],
            'compiler design': ['cd'],
            'digital logic design': ['dld', 'de'],
            'digital electronics': ['de', 'dld'],
            'artificial intelligence': ['ai'],
            'machine learning': ['ml'],
            'web technology': ['wt', 'webtech'],
            'web technologies': ['wt', 'webtech'],
            'microprocessor and microcontroller': ['mpmc', 'mp', 'mc'],
            'microprocessors': ['mp', 'up'],
            'microcontrollers': ['mc'],
            'universal human values': ['uhv'],
            'engineering mathematics i': ['m1', 'maths1', 'math1'],
            'engineering mathematics ii': ['m2', 'maths2', 'math2'],
            'engineering mathematics iii': ['m3', 'maths3', 'math3'],
            'mathematics i': ['m1', 'maths1'],
            'mathematics ii': ['m2', 'maths2'],
            'mathematics iii': ['m3', 'maths3'],
            'engineering physics': ['physics', 'phy'],
            'engineering chemistry': ['chem', 'chemistry']
        };
        const extraAliases = [];
        for (const [k, v] of Object.entries(ALIAS_MAP)) {
            if (cleanName.includes(k) || k.includes(cleanName)) {
                extraAliases.push(...v);
            }
        }
        return {
            abbr: `${acrMain} ${acrAll}`.trim(),
            aliases: extraAliases.join(' ')
        };
    },

    detectSubjectType(name, code) {
        const nl = (name || '').toLowerCase();
        const cu = (code || '').toUpperCase();
        if (nl.includes('lab') || nl.includes('practical') || nl.includes('laboratory') || nl.includes('workshop') || nl.includes('studio') || nl.includes('viva')) {
            return 'Practical';
        }
        if (/[A-Z]P\d|LAB|PRAC|\(P\)/.test(cu) || (cu.endsWith('P') && cu.length >= 4)) {
            return 'Practical';
        }
        return 'Theory';
    },

    getActiveCollegeAbbr() {
        const tsCol = this.instances && this.instances['collegeSelect'];
        if (tsCol && tsCol.getValue()) {
            const opt = tsCol.options[tsCol.getValue()];
            if (opt && opt.text) {
                const match = opt.text.match(/\(([^)]+)\)/);
                if (match && match[1]) return match[1].trim();
                return opt.text.trim();
            }
        }
        const colSelect = document.getElementById('collegeSelect');
        if (colSelect && colSelect.selectedIndex >= 0) {
            const text = colSelect.options[colSelect.selectedIndex]?.text || '';
            const match = text.match(/\(([^)]+)\)/);
            if (match && match[1]) return match[1].trim();
            if (text && text !== 'Select College' && !text.includes('All colleges')) return text.trim();
        }
        return (window.SERVER_PROFILE_DATA && (window.SERVER_PROFILE_DATA.college_abbr || window.SERVER_PROFILE_DATA.college_abbreviation)) || 'GHRCE';
    },
    
    init() {
        document.querySelectorAll('select.abhihub-select').forEach(el => {
            if (el.tomselect) return;
            
            const entity = el.dataset.entity; // college, department, semester, subject
            const parentId = el.dataset.parent; // ID of the parent select
            const parentClass = el.dataset.parentClass; // Class of the parent select
            
            const getParentEl = () => {
                if (parentId) return document.getElementById(parentId);
                if (parentClass) return el.closest('.meta-form-wrap')?.querySelector(`.${parentClass}`);
                return null;
            };
            
            const isSubject = entity === 'subject';
            const ts = new TomSelect(el, {
                valueField: 'value',
                labelField: 'text',
                searchField: isSubject ? ['text', 'code', 'abbr', 'aliases'] : ['text', 'code'],
                maxOptions: 100,
                loadThrottle: 275,
                shouldLoad: function(query) {
                    return isSubject && query.trim().length >= 2;
                },
                load: isSubject ? function(query, callback) {
                    if (!query || query.trim().length < 2) return callback();
                    const deptVal = document.getElementById('branchSelect')?.value || (window.SERVER_PROFILE_DATA && (window.SERVER_PROFILE_DATA.branch_id || window.SERVER_PROFILE_DATA.department_id)) || '';
                    const colVal = document.getElementById('collegeSelect')?.value || (window.SERVER_PROFILE_DATA && window.SERVER_PROFILE_DATA.college_id) || '';
                    const semVal = document.getElementById('semesterSelect')?.value || (window.SERVER_PROFILE_DATA && window.SERVER_PROFILE_DATA.semester) || '';
                    const params = new URLSearchParams({ q: query.trim() });
                    if (deptVal) params.set('department_id', deptVal);
                    if (colVal) params.set('college_id', colVal);
                    if (semVal) params.set('semester', semVal);
                    const url = `/api/subjects?${params.toString()}`;
                    let typeahead = AbhiHubSelect.subjectTypeaheads.get(el);
                    if (!typeahead && window.AbhiHubTypeahead) {
                        typeahead = window.AbhiHubTypeahead.create({ minChars: 2, cacheLimit: 40 });
                        AbhiHubSelect.subjectTypeaheads.set(el, typeahead);
                    }
                    const loadSubjects = typeahead
                        ? typeahead.request(query, url, json => json.subjects || json.data || [])
                        : fetch(url).then(r => r.json()).then(json => json.subjects || json.data || []);
                    loadSubjects
                        .then(items => {
                            const currentInput = ts.control_input?.value || '';
                            if (currentInput.trim() && currentInput.trim() !== query.trim()) return callback();
                            const filteredItems = (items || []).filter(s => !AbhiHubSelect.isDegreeOnlyName(s.name || ''));
                            const activeCol = AbhiHubSelect.getActiveCollegeAbbr();
                            const results = filteredItems.map(s => {
                                const code = s.subject_code ? ` (${s.subject_code})` : '';
                                const meta = AbhiHubSelect.getSubjectMeta(s.name, s.subject_code);
                                return {
                                    value: s.id,
                                    text: `${s.name}${code}`,
                                    code: s.subject_code || '',
                                    subject_type: s.subject_type || AbhiHubSelect.detectSubjectType(s.name, s.subject_code),
                                    college_abbr: s.college_abbr || activeCol,
                                    abbr: meta.abbr,
                                    aliases: meta.aliases,
                                    department_id: s.department_id,
                                    semester: s.semester
                                };
                            });
                            callback(results);
                        })
                        .catch(() => callback());
                } : null,
                create: function(input, callback) {
                    const parentEl = getParentEl();
                    const parentVal = parentEl ? parentEl.value : null;
                    // For dynamic forms, pass the element itself so we can find relations
                    openEntityModal(entity, el.id || el, input, parentVal, callback);
                },
                createFilter: function(input) { return input.trim().length > 0; },
                sortField: { field: "text", direction: "asc" },
                render: {
                    option_create: function(data, escape) {
                        return '<div class="create create-new-option">＋ Add New ' + escape(entity.charAt(0).toUpperCase() + entity.slice(1)) + '</div>';
                    },
                    no_results: function(data, escape) {
                        return '<div class="no-results">No matching ' + escape(entity) + ' found.</div>';
                    },
                    option: function(data, escape) {
                        if (!isSubject) {
                            return '<div>' + escape(data.text) + '</div>';
                        }
                        const subType = data.subject_type || AbhiHubSelect.detectSubjectType(data.text, data.code);
                        const colAbbr = data.college_abbr || AbhiHubSelect.getActiveCollegeAbbr();
                        const isPrac = subType === 'Practical';
                        const typeBadge = isPrac
                            ? '<span style="font-size:10px; font-weight:600; text-transform:uppercase; padding:1px 6px; border-radius:4px; background:#f0fdf4; color:#166534; border:1px solid #bbf7d0;">Practical</span>'
                            : '<span style="font-size:10px; font-weight:600; text-transform:uppercase; padding:1px 6px; border-radius:4px; background:#eff6ff; color:#1e40af; border:1px solid #bfdbfe;">Theory</span>';
                        const colBadge = colAbbr
                            ? '<span style="font-size:10px; font-weight:600; text-transform:uppercase; padding:1px 6px; border-radius:4px; background:#fef3c7; color:#92400e; border:1px solid #fde68a; margin-left:4px;">' + escape(colAbbr) + '</span>'
                            : '';
                        return '<div style="display:flex; justify-content:space-between; align-items:center; width:100%; gap:8px;">' +
                               '<span style="flex:1; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">' + escape(data.text) + '</span>' +
                               '<div style="display:inline-flex; align-items:center; flex-shrink:0;">' + typeBadge + colBadge + '</div>' +
                               '</div>';
                    },
                    item: function(data, escape) {
                        if (!isSubject) {
                            return '<div>' + escape(data.text) + '</div>';
                        }
                        const subType = data.subject_type || AbhiHubSelect.detectSubjectType(data.text, data.code);
                        const colAbbr = data.college_abbr || AbhiHubSelect.getActiveCollegeAbbr();
                        const isPrac = subType === 'Practical';
                        const typeBadge = isPrac
                            ? '<span style="font-size:10px; font-weight:600; text-transform:uppercase; padding:1px 5px; border-radius:3px; background:#f0fdf4; color:#166534; margin-left:5px;">Practical</span>'
                            : '<span style="font-size:10px; font-weight:600; text-transform:uppercase; padding:1px 5px; border-radius:3px; background:#eff6ff; color:#1e40af; margin-left:5px;">Theory</span>';
                        const colBadge = colAbbr
                            ? '<span style="font-size:10px; font-weight:600; text-transform:uppercase; padding:1px 5px; border-radius:3px; background:#fef3c7; color:#92400e; margin-left:4px;">' + escape(colAbbr) + '</span>'
                            : '';
                        return '<div style="display:inline-flex; align-items:center;">' +
                               '<span>' + escape(data.text) + '</span>' +
                               typeBadge + colBadge +
                               '</div>';
                    }
                },
                onItemAdd: function() {
                    this.blur();
                }
            });
            
            // Generate a unique ID if none exists for the instances map
            if (!el.id) el.id = 'abhihub_ts_' + Math.random().toString(36).substr(2, 9);
            this.instances[el.id] = ts;
            
            // Auto-fetch independent entities immediately
            if (entity === 'college') {
                AbhiHubSelect.loadColleges(el.id);
            } else if (entity === 'department' || entity === 'branch') {
                AbhiHubSelect.loadDepartments(el.id);
            } else if (entity === 'semester') {
                AbhiHubSelect.loadSemesters(el.id);
            } else if (entity === 'subject') {
                AbhiHubSelect.loadSubjects(el.id);
            }
            
            // Handle dependency logic if bound via parentId or parentClass
            const parentEl = getParentEl();
            if (parentEl) {
                parentEl.addEventListener('change', () => {
                    AbhiHubSelect.handleParentChange(el.id, parentEl.value, parentEl);
                });
            }
        });
    },
    
    async loadColleges(selectId) {
        const ts = this.instances[selectId];
        const el = document.getElementById(selectId);
        if (!ts) return;
        ts.settings.placeholder = 'Loading colleges...';
        if (ts.control_input) ts.control_input.placeholder = 'Loading colleges...';
        try {
            let json;
            if (this.apiCache['/api/colleges'] && (this.apiCache['/api/colleges'].colleges || []).length > 0) {
                json = this.apiCache['/api/colleges'];
            } else if (window.AbhiHubIDB) {
                const cached = await window.AbhiHubIDB.getColleges();
                if (cached && cached.length > 0) {
                    json = { success: true, colleges: cached };
                    this.apiCache['/api/colleges'] = json;
                }
            }
            if (!json) {
                const res = await fetch('/api/colleges');
                json = await res.json();
                if (json && (json.colleges || []).length > 0) {
                    this.apiCache['/api/colleges'] = json;
                }
            }
            const items = json.colleges || json.data || [];
            ts.clearOptions();
            items.forEach(c => {
                const text = c.short_name ? `${c.name} (${c.short_name})` : c.name;
                ts.addOption({ value: String(c.id), text: text });
                if (el && !el.querySelector(`option[value="${c.id}"]`)) {
                    const opt = document.createElement('option');
                    opt.value = String(c.id);
                    opt.textContent = text;
                    el.appendChild(opt);
                }
            });
            ts.settings.placeholder = 'Select College';
            if (ts.control_input) ts.control_input.placeholder = 'Select College';
            ts.enable();
            ts.refreshOptions(false);
        } catch (e) {
            console.error('Failed to load colleges', e);
            ts.settings.placeholder = 'Error loading options';
        }
    },

    async loadDepartments(selectId) {
        const ts = this.instances[selectId];
        const el = document.getElementById(selectId);
        if (!ts) return;
        ts.settings.placeholder = 'Loading departments...';
        if (ts.control_input) ts.control_input.placeholder = 'Loading departments...';
        try {
            let json;
            if (this.apiCache['/api/departments'] && (this.apiCache['/api/departments'].departments || []).length > 0) {
                json = this.apiCache['/api/departments'];
            } else if (window.AbhiHubIDB) {
                const cached = await window.AbhiHubIDB.getDepartments();
                if (cached && cached.length > 0) {
                    json = { success: true, departments: cached };
                    this.apiCache['/api/departments'] = json;
                }
            }
            if (!json) {
                const res = await fetch('/api/departments');
                json = await res.json();
                if (json && (json.departments || []).length > 0) {
                    this.apiCache['/api/departments'] = json;
                }
            }
            const items = (json.departments || json.branches || json.data || [])
                .filter(d => !this.isDegreeOnlyName(d.name || d.branch_name || ''));
            ts.clearOptions();
            items.forEach(d => {
                const name = d.name || d.branch_name || '';
                const abbr = d.abbreviation || d.short_name || '';
                const text = abbr ? `${name} (${abbr})` : name;
                const val = d.id || d.branch_id;
                if (val && name) {
                    ts.addOption({ value: String(val), text: text });
                    if (el && !el.querySelector(`option[value="${val}"]`)) {
                        const opt = document.createElement('option');
                        opt.value = String(val);
                        opt.textContent = text;
                        el.appendChild(opt);
                    }
                }
            });
            ts.settings.placeholder = 'Select Department';
            if (ts.control_input) ts.control_input.placeholder = 'Select Department';
            ts.enable();
            ts.refreshOptions(false);
        } catch (e) {
            console.error('Failed to load departments', e);
            ts.settings.placeholder = 'Error loading options';
        }
    },

    async loadSemesters(selectId) {
        const ts = this.instances[selectId];
        const el = document.getElementById(selectId);
        if (!ts) return;
        ts.clearOptions();
        for (let i = 1; i <= 8; i++) {
            ts.addOption({ value: String(i), text: `Semester ${i}` });
            if (el && !el.querySelector(`option[value="${i}"]`)) {
                const opt = document.createElement('option');
                opt.value = String(i);
                opt.textContent = `Semester ${i}`;
                el.appendChild(opt);
            }
        }
        ts.settings.placeholder = 'Select Semester';
        if (ts.control_input) ts.control_input.placeholder = 'Select Semester';
        ts.enable();
        ts.refreshOptions(false);
    },

    async loadSubjects(selectId) {
        const ts = this.instances[selectId];
        const el = document.getElementById(selectId);
        if (!ts) return;

        const deptVal = document.getElementById('branchSelect')?.value || (window.SERVER_PROFILE_DATA && (window.SERVER_PROFILE_DATA.branch_id || window.SERVER_PROFILE_DATA.department_id)) || '';
        const colVal = document.getElementById('collegeSelect')?.value || (window.SERVER_PROFILE_DATA && window.SERVER_PROFILE_DATA.college_id) || '';
        const semVal = document.getElementById('semesterSelect')?.value || (window.SERVER_PROFILE_DATA && window.SERVER_PROFILE_DATA.semester) || '';

        const deptCacheKey = `/api/subjects:${colVal}:${deptVal}:${semVal}`;
        const subjectsRequest = this.apiCache[deptCacheKey + ':promise'];
        ts.settings.placeholder = deptVal || colVal ? 'Loading department subjects...' : 'Search all subjects...';
        if (ts.control_input) ts.control_input.placeholder = ts.settings.placeholder;
        try {
            let json;
            if (this.apiCache[deptCacheKey] && (this.apiCache[deptCacheKey].subjects || []).length > 0) {
                json = this.apiCache[deptCacheKey];
            }
            if (!json && subjectsRequest) {
                json = await subjectsRequest;
            }
            if (!json) {
                let url = '/api/subjects?';
                const p = new URLSearchParams();
                if (deptVal) p.append('department_id', deptVal);
                if (colVal) p.append('college_id', colVal);
                if (semVal) p.append('semester', semVal);
                url += p.toString();
                const requestPromise = fetch(url).then(res => res.json());
                this.apiCache[deptCacheKey + ':promise'] = requestPromise;
                try {
                    json = await requestPromise;
                } finally {
                    delete this.apiCache[deptCacheKey + ':promise'];
                }
                if (json && (json.subjects || []).length > 0) {
                    this.apiCache[deptCacheKey] = json;
                }
            }
            const items = (json.subjects || json.data || [])
                .filter(s => !this.isDegreeOnlyName(s.name || ''));
            ts.clearOptions();
            const activeCol = AbhiHubSelect.getActiveCollegeAbbr();
            items.forEach(s => {
                const text = s.subject_code ? `${s.name} (${s.subject_code})` : s.name;
                const meta = AbhiHubSelect.getSubjectMeta(s.name, s.subject_code);
                ts.addOption({
                    value: String(s.id),
                    text: text,
                    code: s.subject_code || '',
                    subject_type: s.subject_type || AbhiHubSelect.detectSubjectType(s.name, s.subject_code),
                    college_abbr: s.college_abbr || activeCol,
                    abbr: meta.abbr,
                    aliases: meta.aliases
                });
                if (el && !el.querySelector(`option[value="${s.id}"]`)) {
                    const opt = document.createElement('option');
                    opt.value = String(s.id);
                    opt.textContent = text;
                    el.appendChild(opt);
                }
            });
            ts.settings.placeholder = items.length > 0 ? (deptVal || colVal ? `Select from ${items.length} department subjects...` : 'Select subject...') : 'Search or add subject...';
            if (ts.control_input) ts.control_input.placeholder = ts.settings.placeholder;
            ts.enable();
            ts.refreshOptions(false);
        } catch (e) {
            console.error('Failed to load initial subjects', e);
        }
    },
    
    async handleParentChange(selectId, parentValue, parentEl) {
        if (window._isSmartFilling) return;
        const el = document.getElementById(selectId);
        const ts = this.instances[selectId];
        if (!el || !ts) return;

        const entity = el.dataset.entity;
        const prevVal = ts.getValue();

        if (entity === 'subject') {
            await this.loadSubjects(selectId);
            if (prevVal && ts.options[prevVal]) {
                ts.setValue(prevVal, true);
            }
            return;
        }

        if (!parentValue && (entity === 'department' || entity === 'branch')) {
            await this.loadDepartments(selectId);
            if (prevVal && ts.options[prevVal]) {
                ts.setValue(prevVal, true);
            }
            return;
        }

        ts.clear();
        ts.clearOptions();

        if (!parentValue) {
            ts.disable();
            el.dispatchEvent(new Event('change'));
            return;
        }

        ts.disable();
        ts.settings.placeholder = 'Loading...';
        if (ts.control_input) ts.control_input.placeholder = 'Loading...';

        try {
            let url = '';
            if (entity === 'department' || entity === 'branch') url = `/api/departments?college_id=${encodeURIComponent(parentValue)}`;
            else if (entity === 'semester') url = `/api/semesters?department_id=${encodeURIComponent(parentValue)}`;

            let json;
            if (this.apiCache[url]) {
                json = this.apiCache[url];
            } else {
                const response = await fetch(url);
                json = await response.json();
                this.apiCache[url] = json;
            }

            const dataKey = (entity === 'branch' || entity === 'department') ? 'departments' : `${entity}s`;
            let items = json[dataKey] || json.departments || json.branches || json.data || [];

            if (entity === 'department' || entity === 'branch') {
                items = items.filter(d => !this.isDegreeOnlyName(d.name || d.branch_name || ''));
                if (items.length === 0) {
                    try {
                        const fallbackRes = await fetch('/api/departments');
                        const fallbackJson = await fallbackRes.json();
                        items = (fallbackJson.departments || fallbackJson.branches || fallbackJson.data || [])
                            .filter(d => !this.isDegreeOnlyName(d.name || d.branch_name || ''));
                    } catch(_) {}
                }
            }

            items.forEach(item => {
                const val = item.id || item.branch_id || item.department_id;
                const name = item.name || item.branch_name || '';
                const code = item.subject_code || item.abbreviation || item.short_name || '';
                const text = code ? `${name} (${code})` : name;
                if (val && name) {
                    ts.addOption({ value: String(val), text: text, code: code });
                }
            });

            if (prevVal && ts.options[prevVal]) {
                ts.setValue(prevVal, true);
            }

            ts.settings.placeholder = 'Select ' + entity;
            if (ts.control_input) ts.control_input.placeholder = 'Select ' + entity;
            ts.enable();
        } catch (err) {
            console.error('Failed to load options for', selectId, err);
            ts.settings.placeholder = 'Error loading options';
            if (ts.control_input) ts.control_input.placeholder = 'Error loading options';
            ts.enable();
        }

        // Trigger change to cascade down to children
        el.dispatchEvent(new Event('change'));
    },
    
    refresh(selectId) {
        const el = document.getElementById(selectId);
        if (el && el.dataset.parent) {
            const parentEl = document.getElementById(el.dataset.parent);
            this.handleParentChange(selectId, parentEl ? parentEl.value : null);
        }
    }
};

/**
 * Global Add Entity Modal Logic
 */
function openEntityModal(entityType, targetSelectId, initialInput, parentValue, tomSelectCallback) {
    const isCarousel = document.getElementById('uploadCarousel')?.style.display === 'flex';
    
    if (isCarousel) {
        // Build inline form right below the select dropdown
        const targetEl = typeof targetSelectId === 'string' ? document.getElementById(targetSelectId) : targetSelectId;
        if (!targetEl) return;
        const wrapper = targetEl.closest('.meta-field') || targetEl.parentElement;
        
        // Remove existing if any
        wrapper.querySelector('.inline-entity-form')?.remove();
        
        const inlineForm = document.createElement('div');
        inlineForm.className = 'inline-entity-form';
        inlineForm.style.cssText = 'margin-top: 10px; padding: 12px; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 12px; animation: slideDown 0.2s ease-out;';
        
        let html = `<div style="font-weight: 600; font-size: 0.9rem; margin-bottom: 8px; color: #1e293b;">Add New ${entityType.charAt(0).toUpperCase() + entityType.slice(1)}</div>`;
        html += `<input type="text" id="inlineEntityName" class="modern-input" style="padding: 0.6rem; margin-bottom: 8px; font-size: 0.9rem;" value="${initialInput || ''}" placeholder="Name *">`;
        
        if (entityType === 'college' || entityType === 'department' || entityType === 'branch') {
            html += `<input type="text" id="inlineEntityAbbr" class="modern-input" style="padding: 0.6rem; margin-bottom: 8px; font-size: 0.9rem;" placeholder="${entityType === 'college' ? 'Short Name' : 'Abbreviation'} (Optional)">`;
        } else if (entityType === 'subject') {
            html += `<input type="number" id="inlineEntitySemester" class="modern-input" style="padding: 0.6rem; margin-bottom: 8px; font-size: 0.9rem;" placeholder="Semester (1-8)" value="${parentValue || ''}">`;
            html += `<input type="text" id="inlineEntityCode" class="modern-input" style="padding: 0.6rem; margin-bottom: 8px; font-size: 0.9rem;" placeholder="Subject Code(s) e.g. CSL301, UITL301 (Optional)">`;
        }
        
        html += `<div style="display: flex; gap: 8px;">
            <button type="button" id="inlineCancel" style="flex: 1; padding: 0.6rem; border-radius: 8px; border: 1px solid #cbd5e1; background: white; cursor: pointer;">Cancel</button>
            <button type="button" id="inlineSave" style="flex: 1; padding: 0.6rem; border-radius: 8px; border: none; background: #2563eb; color: white; font-weight: 600; cursor: pointer;">Save</button>
        </div>`;
        
        inlineForm.innerHTML = html;
        wrapper.appendChild(inlineForm);
        
        inlineForm.querySelector('#inlineEntityName').focus();
        
        inlineForm.querySelector('#inlineCancel').onclick = () => {
            inlineForm.remove();
            if (tomSelectCallback) tomSelectCallback();
        };
        
        inlineForm.querySelector('#inlineSave').onclick = async () => {
            const btn = inlineForm.querySelector('#inlineSave');
            btn.disabled = true;
            btn.textContent = 'Saving...';
            
            const name = inlineForm.querySelector('#inlineEntityName').value.trim();
            const abbr = inlineForm.querySelector('#inlineEntityAbbr')?.value.trim() || '';
            const code = inlineForm.querySelector('#inlineEntityCode')?.value.trim() || '';
            const sem  = inlineForm.querySelector('#inlineEntitySemester')?.value.trim() || parentValue || '';
            
            if (!name) { alert('Name is required'); btn.disabled = false; btn.textContent = 'Save'; return; }
            
            let resolvedParentId = parentValue;
            if (entityType === 'subject') {
                const targetEl = typeof targetSelectId === 'string' ? document.getElementById(targetSelectId) : targetSelectId;
                const semEl = targetEl.dataset.parent ? document.getElementById(targetEl.dataset.parent) : targetEl.closest('.meta-form-wrap')?.querySelector('.semester-select');
                const deptEl = semEl ? (semEl.dataset.parent ? document.getElementById(semEl.dataset.parent) : semEl.closest('.meta-form-wrap')?.querySelector('.branch-select')) : null;
                resolvedParentId = deptEl ? deptEl.value : '';
            }
            
            try {
                const res = await fetch('/api/admin/entity/add', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ entity: entityType, name: name, short_name: abbr, code: code, semester: sem, parent_id: resolvedParentId })
                });
                const data = await res.json();
                if (data.success) {
                    if (tomSelectCallback) tomSelectCallback({ value: data.id, text: data.name });
                    const ts = targetEl.tomselect || AbhiHubSelect.instances[targetEl.id];
                    if (ts) {
                        ts.addOption({ value: data.id, text: data.name });
                        ts.addItem(data.id);
                    }
                    targetEl.dispatchEvent(new Event('change', { bubbles: true }));
                    inlineForm.remove();
                } else {
                    alert(data.message || 'Error saving entity');
                    btn.disabled = false;
                    btn.textContent = 'Save';
                }
            } catch (err) {
                alert('Network error');
                btn.disabled = false;
                btn.textContent = 'Save';
            }
        };
        return; // Skip global modal
    }

    const modal = document.getElementById('globalEntityModal');
    if (!modal) return; // if modal HTML is not injected
    
    // Ensure the modal is a direct child of the body to escape any nested stacking contexts (e.g. labeling-view)
    if (modal.parentElement !== document.body) {
        document.body.appendChild(modal);
    }
    
    if (document.getElementById('labelingView')?.classList.contains('active')) {
        modal.classList.add('store-room-mode');
    } else {
        modal.classList.remove('store-room-mode');
    }
    
    // Set titles
    document.getElementById('entityModalTitle').textContent = 'Add New ' + entityType.charAt(0).toUpperCase() + entityType.slice(1);
    
    // Hide all form fields first
    document.querySelectorAll('.entity-field-group').forEach(el => el.style.display = 'none');
    
    // Show relevant fields
    document.getElementById('entityNameField').style.display = 'block';
    const nameInput = document.getElementById('entityName');
    nameInput.value = initialInput || '';
    
    if (entityType === 'college') {
        document.getElementById('entityAbbrField').style.display = 'block';
        document.getElementById('entityAbbrField').querySelector('label').textContent = 'Short Name (Optional)';
    } else if (entityType === 'department' || entityType === 'branch') {
        document.getElementById('entityAbbrField').style.display = 'block';
        document.getElementById('entityAbbrField').querySelector('label').textContent = 'Abbreviation (e.g. CSE)';
    } else if (entityType === 'subject') {
        document.getElementById('entitySemesterField').style.display = 'block';
        const semSelect = document.getElementById('entitySemester');
        // parentValue here is the semester number (1-8) — pre-select it
        if (parentValue && parseInt(parentValue) >= 1 && parseInt(parentValue) <= 8) {
            semSelect.value = parentValue;
        } else {
            semSelect.value = '';
        }
        document.getElementById('entityCodeField').style.display = 'block';
    }
    
    // Store metadata on the form for submission
    const form = document.getElementById('entityModalForm');
    form.dataset.entity = entityType;
    form.dataset.targetId = targetSelectId;
    form.dataset.parentVal = parentValue || '';
    
    // Keep the tomSelectCallback to invoke on success
    // Use addEventListener to avoid overwriting/losing handlers on re-open.
    // Also remove previous submit handler to prevent double submits.
    if (form.__abhihub_submit_handler) {
        form.removeEventListener('submit', form.__abhihub_submit_handler);
    }

    const handler = (e) => {
        e.preventDefault();
        submitEntityModal(tomSelectCallback);
    };

    form.__abhihub_submit_handler = handler;
    form.addEventListener('submit', handler);
    
    // Show modal
    modal.classList.add('show');
    nameInput.focus();
    
    // Handle Cancel
    document.getElementById('entityModalCancel').onclick = function() {
        modal.classList.remove('show');
        if (tomSelectCallback) tomSelectCallback(); // cancel creation
    };
}

async function submitEntityModal(tomSelectCallback) {
    const form = document.getElementById('entityModalForm');
    const entity = form.dataset.entity;
    const parentVal = form.dataset.parentVal;

    const submitBtn = document.getElementById('entityModalSubmit');
    submitBtn.disabled = true;
    submitBtn.textContent = 'Saving...';

    const name = document.getElementById('entityName').value.trim();
    const abbr = document.getElementById('entityAbbr').value.trim();
    const code = document.getElementById('entityCode').value.trim();

    if (!name) {
        alert('Name is required');
        submitBtn.disabled = false;
        submitBtn.textContent = 'Save';
        return;
    }

    // Map entity type to API URL and response key
    const API_MAP = {
        college:    { url: '/api/colleges',    key: 'college' },
        branch:     { url: '/api/departments', key: 'department' },
        department: { url: '/api/departments', key: 'department' },
        subject:    { url: '/api/subjects',    key: 'subject' },
    };

    const mapping = API_MAP[entity];
    if (!mapping) {
        alert(`Cannot add new ${entity} — not supported.`);
        submitBtn.disabled = false;
        submitBtn.textContent = 'Save';
        return;
    }

    let payload = { name };

    if (entity === 'college') {
        if (abbr) payload.abbreviation = abbr;
    } else if (entity === 'branch' || entity === 'department') {
        if (abbr) payload.abbreviation = abbr;
        payload.college_id = parentVal || '';
    } else if (entity === 'subject') {
        if (code) payload.subject_code = code;
        const semVal = document.getElementById('entitySemester').value;
        if (!semVal) {
            alert('Please select a semester');
            submitBtn.disabled = false;
            submitBtn.textContent = 'Save';
            return;
        }
        payload.semester = semVal;
        // Walk cascade: subjectName → semester → branch to get department_id
        const targetEl = document.getElementById(form.dataset.targetId);
        const semEl = targetEl ? document.getElementById(targetEl.dataset.parent) : null;
        const deptEl = semEl ? document.getElementById(semEl.dataset.parent) : null;
        // Use TomSelect getValue() if available, fallback to .value
        const deptTs = deptEl ? AbhiHubSelect.instances[deptEl.id] : null;
        const deptVal = deptTs ? deptTs.getValue() : (deptEl ? deptEl.value : '');
        payload.department_id = deptVal || parentVal || '';
        if (!payload.department_id) {
            alert('Please select a branch and semester before adding a new subject.');
            submitBtn.disabled = false;
            submitBtn.textContent = 'Save';
            return;
        }
    }

    try {
        const response = await fetch(mapping.url, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });

        const json = await response.json();

        if (json.success) {
            const newItem = json[mapping.key] || json.data;
            const itemText = newItem.subject_code
                ? `${newItem.name} (${newItem.subject_code})`
                : (newItem.abbreviation ? `${newItem.name} (${newItem.abbreviation})` : newItem.name);

            document.getElementById('globalEntityModal').classList.remove('show');

            if (tomSelectCallback) tomSelectCallback({ value: newItem.id, text: itemText });

            // Fire native change so cascade dropdowns react
            const targetEl = document.getElementById(form.dataset.targetId);
            if (targetEl) setTimeout(() => targetEl.dispatchEvent(new Event('change')), 50);

            if (window.showToast) window.showToast(`${entity} added successfully!`, 'success');
        } else {
            alert(json.message || `Failed to add ${entity}`);
            if (tomSelectCallback) tomSelectCallback();
        }
    } catch (err) {
        console.error(err);
        alert('Network error. Please try again.');
        if (tomSelectCallback) tomSelectCallback();
    } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = 'Save';
    }
}

// Global click handler for "+ Add New" buttons in forms
document.addEventListener('click', (e) => {
    const btn = e.target.closest('.btn-add-new-entity');
    if (!btn) return;
    e.preventDefault();
    const entity = btn.dataset.entity;
    const metaField = btn.closest('.meta-field');
    const select = metaField ? metaField.querySelector('.abhihub-select') : null;
    if (select) {
        const parentId = select.dataset.parent;
        const parentClass = select.dataset.parentClass;
        let parentVal = null;
        if (parentId) {
            const p = document.getElementById(parentId);
            if (p) parentVal = p.value;
        } else if (parentClass) {
            const p = select.closest('.meta-form-wrap')?.querySelector(`.${parentClass}`);
            if (p) parentVal = p.value;
        }
        openEntityModal(entity, select.id || select, '', parentVal, (created) => {
            if (created) {
                const ts = select.tomselect || AbhiHubSelect.instances[select.id];
                if (ts) {
                    ts.addOption({ value: created.value, text: created.text });
                    ts.addItem(created.value);
                }
                select.dispatchEvent(new Event('change', { bubbles: true }));
            }
        });
    }
});

// Auto init on DOM load
document.addEventListener('DOMContentLoaded', () => {
    AbhiHubSelect.init();
});

// Expose to window for dynamic initialization (e.g. bulk upload clones)
window.AbhiHubSelect = AbhiHubSelect;
