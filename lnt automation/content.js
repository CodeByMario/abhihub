(async () => {
    "use strict";

    const MSG_DONE = "LNT_VIDEO_COMPLETED";
    const MSG_BEAT = "LNT_VIDEO_PLAYING";
    const MSG_HELLO = "ABHI_HELLO";
    const MSG_CFG = "ABHI_CFG";
    const CFG_KEY = "abhi_cfg";
    const LICENSE_KEY = "lntLicenseState";
    const DEVICE_KEY = "lntDeviceId";
    const APP_HOST = "www.abhihub.edu.eu.org";
    const APP_ORIGIN = "https://" + APP_HOST;
    const extensionApi = globalThis.browser || globalThis.chrome;
    let statusEl = null;

    const sleep = ms => new Promise(r => setTimeout(r, ms));
    const trusted = origin => /(^|\.)lntedutech\.com$/.test(new URL(origin).hostname);

    function randomId() {
        if (crypto.randomUUID) return crypto.randomUUID();
        const bytes = new Uint8Array(16);
        crypto.getRandomValues(bytes);
        return Array.from(bytes, value => value.toString(16).padStart(2, "0")).join("");
    }

    async function getDeviceId() {
        const stored = await extensionApi.storage.local.get(DEVICE_KEY);
        if (stored[DEVICE_KEY]) return stored[DEVICE_KEY];
        const deviceId = randomId();
        await extensionApi.storage.local.set({ [DEVICE_KEY]: deviceId });
        return deviceId;
    }

    async function runActivationBridge() {
        const statusEl = document.getElementById("lntActivationStatus");
        const userId = document.getElementById("lntActivation")?.dataset.userId || "";
        const source = new URLSearchParams(location.search).get("source") || "manual";
        const sendResult = message => {
            try {
                extensionApi.runtime.sendMessage({
                    type: "LNT_LICENSE_CHECK_RESULT",
                    source,
                    ...message
                }).catch(error => console.warn("[ABHI-AUTO] License status relay failed:", error));
            } catch (error) {
                console.warn("[ABHI-AUTO] License status relay failed:", error);
            }
        };

        if (!userId) {
            if (statusEl) statusEl.textContent = "Sign in to AbhiHub to activate your license.";
            sendResult({ result: "unauthorized", reason: "login_required" });
            return;
        }

        if (statusEl) statusEl.textContent = "Validating this device…";
        try {
            const deviceId = await getDeviceId();
            const payload = JSON.stringify({ userId, deviceId });
            const validationResponse = await fetch(APP_ORIGIN + "/api/validate-license", {
                method: "POST",
                credentials: "same-origin",
                headers: { "Content-Type": "application/json" },
                body: payload
            });
            if (validationResponse.status >= 500 || validationResponse.status === 429) {
                throw new Error("License service temporarily unavailable");
            }
            if (validationResponse.status === 401) {
                if (statusEl) statusEl.textContent = "Your AbhiHub session has expired. Sign in, then refresh this page.";
                sendResult({ result: "unauthorized", reason: "session_expired" });
                return;
            }
            const validation = await validationResponse.json();
            if (!validationResponse.ok || !validation.valid) {
                const reason = validation.status || validation.error || "license_invalid";
                if (statusEl) statusEl.textContent = "License not active: " + reason.replace(/_/g, " ") + ".";
                sendResult({ result: "invalid", reason });
                return;
            }

            const configResponse = await fetch(APP_ORIGIN + "/api/license-config", {
                method: "POST",
                credentials: "same-origin",
                headers: { "Content-Type": "application/json" },
                body: payload
            });
            if (configResponse.status >= 500 || configResponse.status === 429) {
                throw new Error("License configuration service temporarily unavailable");
            }
            if (configResponse.status === 401) {
                if (statusEl) statusEl.textContent = "Your AbhiHub session has expired. Sign in, then refresh this page.";
                sendResult({ result: "unauthorized", reason: "session_expired" });
                return;
            }
            const configResult = await configResponse.json();
            if (!configResponse.ok || !configResult.valid || !configResult.config) {
                const reason = configResult.status || configResult.error || "config_unavailable";
                if (statusEl) statusEl.textContent = "Could not load licensed settings: " + reason.replace(/_/g, " ") + ".";
                sendResult({ result: "invalid", reason });
                return;
            }

            if (statusEl) statusEl.textContent = "License active on this device. You can return to LNT EduTech.";
            sendResult({
                result: "valid",
                plan: configResult.plan,
                expiresAt: configResult.expiresAt,
                config: configResult.config
            });
        } catch (error) {
            if (statusEl) statusEl.textContent = "Could not reach the license service. Offline grace will be applied if available.";
            sendResult({ result: "network_error", reason: error.message || "network_error" });
        }
    }

    if (location.hostname === APP_HOST && location.pathname === "/extension/activate") {
        await runActivationBridge();
        return;
    }

    const storedState = await extensionApi.storage.local.get(LICENSE_KEY);
    let licenseState = storedState[LICENSE_KEY] || null;

    function isLicenseUsable(state) {
        if (!state || state.status !== "valid" || !state.config) return false;
        const lastValidatedAt = Number(state.lastValidatedAt);
        const age = Date.now() - lastValidatedAt;
        const graceHours = Number(state.config.policy?.offlineGraceHours);
        return Number.isFinite(lastValidatedAt) && Number.isFinite(graceHours) &&
            graceHours > 0 && age >= 0 && age <= graceHours * 60 * 60 * 1000;
    }

    const licenseUsable = isLicenseUsable(licenseState);
    if (!licenseUsable) {
        try {
            localStorage.setItem(CFG_KEY, JSON.stringify({ master: false, licenseValid: false }));
        } catch (error) {
            console.warn("[ABHI-AUTO] Could not disable cached page settings:", error);
        }
        if (location.hostname === "learn.lntedutech.com" ||
            location.hostname === "lmsplayerpremium.lntedutech.com") {
            extensionApi.storage.onChanged.addListener((changes, areaName) => {
                if (areaName === "local" && changes[LICENSE_KEY] && isLicenseUsable(changes[LICENSE_KEY].newValue)) {
                    location.reload();
                }
            });
        }
        if (location.hostname === "learn.lntedutech.com") {
            const notice = document.createElement("aside");
            notice.id = "abhi-license-required";
            notice.style.cssText = "position:fixed;right:16px;bottom:16px;z-index:2147483647;max-width:290px;padding:14px 16px;border:1px solid #475569;border-radius:12px;background:#111827;color:#f8fafc;font:13px/1.5 system-ui,sans-serif;box-shadow:0 8px 24px rgba(0,0,0,.35)";
            const title = document.createElement("strong");
            title.textContent = "LNT Automation is inactive";
            const description = document.createElement("span");
            description.textContent = "Activate a valid license to continue.";
            const activationLink = document.createElement("a");
            activationLink.href = "https://www.abhihub.edu.eu.org/extension/activate";
            activationLink.target = "_blank";
            activationLink.rel = "noopener";
            activationLink.style.color = "#7dd3fc";
            activationLink.textContent = "Activate license";
            const plansLink = document.createElement("a");
            plansLink.href = "https://www.abhihub.edu.eu.org/lnt-automation";
            plansLink.target = "_blank";
            plansLink.rel = "noopener";
            plansLink.style.color = "#7dd3fc";
            plansLink.textContent = "View plans";
            notice.append(
                title,
                document.createElement("br"),
                description,
                document.createElement("br"),
                activationLink,
                document.createTextNode(" · "),
                plansLink
            );
            (document.body || document.documentElement).appendChild(notice);
        }
        return;
    }

    const CONFIG = Object.assign({}, licenseState.config.runtime);
    const DEFAULTS = Object.assign({}, licenseState.config.settings);
    const log = (...args) => CONFIG.debug && console.log("[ABHI-AUTO]", ...args);
    const warn = (...args) => console.warn("[ABHI-AUTO]", ...args);

    const loadCfg = () => {
        try { return { ...DEFAULTS, ...JSON.parse(localStorage.getItem(CFG_KEY) || "{}") }; }
        catch (e) { return { ...DEFAULTS }; }
    };
    const saveCfg = () => { try { localStorage.setItem(CFG_KEY, JSON.stringify(S)); } catch (e) {} };
    const S = { ...loadCfg(), licenseValid: true };
    saveCfg();
    let broadcastCfg = () => {};

    extensionApi.storage.onChanged.addListener((changes, areaName) => {
        if (areaName !== "local" || !changes[LICENSE_KEY]) return;
        licenseState = changes[LICENSE_KEY].newValue || null;
        if (!isLicenseUsable(licenseState)) {
            S.master = false;
            S.licenseValid = false;
            saveCfg();
            broadcastCfg();
            if (statusEl) statusEl.textContent = "License is no longer valid. Automation is disabled.";
            return;
        }
        Object.assign(CONFIG, licenseState.config.runtime);
        Object.assign(DEFAULTS, licenseState.config.settings);
        S.licenseValid = true;
        saveCfg();
        broadcastCfg();
    });

    // ==================================================
    // PLAYER FRAMES
    // ==================================================
    if (location.hostname === "lmsplayerpremium.lntedutech.com") {
        if (window.__ABHI_PLAYER__) return;
        window.__ABHI_PLAYER__ = true;

        let bound = null, doneSent = false;

        const targets = () => {
            const t = new Set();
            try { t.add(window.top); } catch (e) {}
            let w = window;
            while (w.parent && w.parent !== w) { w = w.parent; t.add(w); }
            try { if (window.opener) t.add(window.opener); } catch (e) {}
            return t;
        };
        const send = (type, extra = {}) => {
            const m = { type, t: Date.now(), ...extra };
            targets().forEach(t => { try { t.postMessage(m, "*"); } catch (e) {} });
        };

        window.addEventListener("message", e => {
            try { if (!trusted(e.origin)) return; } catch (x) { return; }
            if (e.data?.type === MSG_CFG) {
                Object.assign(S, e.data.cfg);
                saveCfg();
            }
        });
        send(MSG_HELLO);
        setInterval(() => send(MSG_HELLO), CONFIG.playerHelloInterval);

        const finish = why => {
            if (doneSent) return;
            doneSent = true;
            log("Video finished (" + why + ").");
            send(MSG_DONE);
        };

        const start = v => {
            if (!S.master || !S.autoPlay || !v || v.ended) return;
            v.muted = true;
            if (v.paused) v.play().catch(e => warn("Autoplay blocked:", e.message));
        };

        function bind() {
            const v = document.getElementById("video");
            if (!v) return;
            if (v === bound) { if (v.paused && !v.ended) start(v); return; }

            bound = v;
            doneSent = false;
            log("Video detected:", v.currentSrc || v.src);

            v.addEventListener("loadeddata", () => start(v));
            v.addEventListener("pause", () => {
                if (!v.ended) setTimeout(() => {
                    if (bound === v && v.paused && !v.ended) start(v);
                }, CONFIG.playerPauseRetryDelay);
            });
            v.addEventListener("ended", () => { if (bound === v) finish("ended event"); });
            start(v);
        }
        setInterval(bind, CONFIG.playerBindInterval);

        setInterval(() => {
            const v = bound;
            if (!v || !Number.isFinite(v.duration) || v.duration <= 0) return;
            if (!doneSent) send(MSG_BEAT, { cur: v.currentTime, dur: v.duration, ended: v.ended });
            if (v.ended || v.currentTime >= v.duration - CONFIG.endMargin) finish("near end");
        }, CONFIG.playerHeartbeatInterval);

        log("Player automation ready.");
    }

    // ==================================================
    // LMS PAGE
    // ==================================================
    if (location.hostname === "learn.lntedutech.com") {
        if (window.__ABHI_LMS__) return;
        window.__ABHI_LMS__ = true;

        let busy = false, navBusy = false;
        let lastClick = 0, lastBeat = 0;
        let handledTitle = "";
        let courseAttempts = 0, noSel = 0;
        let startDone = false;
        const players = new Set();

        const say = msg => { log(msg); if (statusEl) statusEl.textContent = msg; };

        const getCards = () => [...document.querySelectorAll("mat-card.topicCardLevel")];
        const rowsOf = card => [...(card || document).querySelectorAll("li:has(.modTitle)")];
        const titleOf = row => row?.querySelector(".modTitle")?.innerText?.trim() || "";
        const isComplete = row => !!row && /\bcomplete(d)?\b/i.test(row.className);

        function selectedRow() {
            const s = document.querySelector(".topicTitleSelected");
            if (!s) return null;
            return (
                s.closest("li") ||
                s.querySelector(".modTitle")?.closest("li") ||
                rowsOf().find(r => titleOf(r) === s.innerText.trim()) ||
                null
            );
        }

        async function waitForRows(card) {
            const t0 = Date.now();
            while (Date.now() - t0 < CONFIG.moduleLoadTimeout) {
                const r = rowsOf(card);
                if (r.length) return r;
                await sleep(CONFIG.rowPollInterval);
            }
            return [];
        }

        async function openRow(row) {
            if (!row) return false;
            const title = titleOf(row);
            const targets = [
                row.querySelector(".icov"),
                row.querySelector(".modTitle")?.closest(".icov"),
                row.querySelector(".modTitle"),
                row
            ].filter(Boolean);

            for (let i = 0; i < targets.length; i++) {
                say("Opening: " + title);
                lastClick = Date.now();
                targets[i].click();
                await sleep(CONFIG.rowClickDelay);
                const sel = selectedRow();
                if (sel && titleOf(sel) === title) { say("Playing: " + title); return true; }
            }
            warn("Could not open lesson:", title);
            return false;
        }

        async function findNext(afterRow, onlyPending) {
            const cards = getCards();
            let startCard = 0, skip = -1;

            if (afterRow) {
                const c = afterRow.closest("mat-card.topicCardLevel");
                const ci = cards.indexOf(c);
                if (ci >= 0) { startCard = ci; skip = rowsOf(c).indexOf(afterRow); }
            }

            for (let i = startCard; i < cards.length; i++) {
                const card = cards[i];
                let rows = rowsOf(card);

                if (!rows.length) {
                    const head = card.querySelector("mat-card-subtitle");
                    if (!head) continue;
                    log("Expanding module:", card.querySelector("h4.internalAssessment")?.innerText?.trim());
                    head.click();
                    rows = await waitForRows(card);
                }

                const from = (i === startCard && afterRow) ? skip + 1 : 0;
                const list = rows.slice(from);
                const pick = onlyPending ? list.find(r => !isComplete(r)) : list[0];
                if (pick) return pick;
            }
            return null;
        }

        function openCourse() {
            if (courseAttempts > CONFIG.maxCourseOpenAttempts) return;
            courseAttempts++;

            const candidates = [...document.querySelectorAll(
                "a, button, mat-card, [role='button'], .mat-button, .mat-raised-button"
            )].filter(el => el.offsetParent !== null && !el.closest("#abhi-panel"));

            const kw = CONFIG.courseKeyword.trim().toLowerCase();
            let match;
            if (kw) {
                match = candidates
                    .filter(el => el.innerText?.toLowerCase().includes(kw))
                    .sort((a, b) => a.innerText.length - b.innerText.length)[0];
            } else {
                match = candidates.find(el =>
                    /^\s*(resume|continue|start|continue learning|resume learning)\s*$/i.test(el.innerText || "")
                );
            }

            if (match) {
                say("Opening course...");
                lastClick = Date.now();
                match.click();
            } else {
                say("Looking for course (" + courseAttempts + ")");
            }
        }

        async function navigateNext(reason) {
            if (!S.master || !S.autoSwitch || navBusy) return;
            const current = selectedRow();
            if (!current) { warn("Selected lesson not found (" + reason + ")."); return; }

            const title = titleOf(current);
            if (title === handledTitle) return;
            handledTitle = title;
            navBusy = true;

            try {
                say("Finished: " + title);
                await sleep(CONFIG.navigationDelay);

                const next = await findNext(current, S.playIncomplete);
                if (!next) { say("No further lectures."); return; }

                const ok = await openRow(next);
                if (!ok) handledTitle = "";
            } catch (e) {
                warn("Navigation error:", e);
                handledTitle = "";
            } finally {
                navBusy = false;
            }
        }

        function pushCfg(target) {
            try { target.postMessage({ type: MSG_CFG, cfg: { ...S } }, "*"); }
            catch (e) { players.delete(target); }
        }
        broadcastCfg = () => players.forEach(pushCfg);

        window.addEventListener("message", e => {
            try { if (!trusted(e.origin)) return; } catch (x) { return; }
            const d = e.data;
            if (!d || typeof d !== "object") return;

            if (d.type === MSG_HELLO) {
                if (e.source) { players.add(e.source); pushCfg(e.source); }
                return;
            }
            if (d.type === MSG_BEAT) {
                lastBeat = Date.now();
                if (d.cur < 3) handledTitle = "";
                if (d.ended || (d.dur > 0 && d.cur >= d.dur - CONFIG.endMargin)) {
                    navigateNext("heartbeat at end");
                }
            }
            if (d.type === MSG_DONE) {
                log("Completion message received.");
                navigateNext("completion message");
            }
        });

        async function tick() {
            if (!S.master || busy || navBusy) return;
            if (Date.now() - lastClick < CONFIG.clickCooldown) return;
            busy = true;
            try {
                if (!getCards().length) { openCourse(); return; }

                const sel = selectedRow();

                if (!sel) {
                    noSel++;
                    if (S.startPending && noSel >= CONFIG.noSelectionTicks) {
                        const p = await findNext(null, true);
                        if (p) await openRow(p); else say("No pending lectures.");
                        startDone = true;
                        noSel = 0;
                    }
                    return;
                }
                noSel = 0;

                if (!startDone) {
                    startDone = true;
                    if (S.startPending && isComplete(sel)) {
                        const p = await findNext(null, true);
                        if (p && p !== sel) { say("Jumping to pending lecture"); await openRow(p); return; }
                    }
                }

                if (S.autoSwitch && S.playIncomplete && isComplete(sel) &&
                    Date.now() - lastBeat > CONFIG.idleJumpAfter) {
                    const next = (await findNext(sel, true)) || (await findNext(null, true));
                    if (next && next !== sel) await openRow(next);
                }
            } catch (e) {
                warn("Tick error:", e);
            } finally {
                busy = false;
            }
        }
        setInterval(tick, CONFIG.tickInterval);

        const OPTIONS = [
            ["autoPlay",       "Auto play"],
            ["autoSwitch",     "Auto switch"],
            ["playIncomplete", "Play incomplete"],
            ["startPending",   "Start with pending"],
            ["background",     "Play in background"]
        ];

        function buildPanel() {
            if (document.getElementById("abhi-panel")) return;

            const host = document.createElement("div");
            host.id = "abhi-panel";
            const style = document.createElement("style");
            style.textContent = `
#abhi-panel{position:fixed;right:16px;bottom:16px;z-index:2147483647;font:13px/1.3 system-ui,sans-serif;color:#e5e7eb}
#abhi-panel *{box-sizing:border-box}
#abhi-card{width:230px;background:#111827;border:1px solid #374151;border-radius:12px;box-shadow:0 8px 24px rgba(0,0,0,.35);overflow:hidden}
#abhi-head{display:flex;align-items:center;justify-content:space-between;padding:10px 12px;background:#1f2937;cursor:pointer;user-select:none}
#abhi-head b{font-size:14px;letter-spacing:.3px}
#abhi-body{padding:8px 12px 10px}
#abhi-panel.collapsed #abhi-body{display:none}
.abhi-row{display:flex;align-items:center;justify-content:space-between;padding:6px 0}
.abhi-row input{appearance:none;width:34px;height:19px;border-radius:19px;background:#4b5563;position:relative;cursor:pointer;outline:none;transition:background .15s;margin:0}
.abhi-row input::after{content:"";position:absolute;top:2px;left:2px;width:15px;height:15px;border-radius:50%;background:#fff;transition:left .15s}
.abhi-row input:checked{background:#16a34a}
.abhi-row input:checked::after{left:17px}
#abhi-status{margin-top:6px;padding-top:8px;border-top:1px solid #374151;font-size:11.5px;color:#9ca3af;word-break:break-word}
#abhi-panel.off #abhi-head{background:#374151}
`;
            const card = document.createElement("div");
            card.id = "abhi-card";
            const head = document.createElement("div");
            head.id = "abhi-head";
            const title = document.createElement("b");
            title.textContent = "Abhi-Auto";
            const masterLabel = document.createElement("label");
            masterLabel.className = "abhi-row";
            masterLabel.style.padding = "0";
            const masterToggle = document.createElement("input");
            masterToggle.type = "checkbox";
            masterToggle.dataset.k = "master";
            masterToggle.setAttribute("aria-label", "Enable all automation");
            masterLabel.appendChild(masterToggle);
            head.append(title, masterLabel);

            const body = document.createElement("div");
            body.id = "abhi-body";
            OPTIONS.forEach(([key, label]) => {
                const row = document.createElement("label");
                row.className = "abhi-row";
                const rowLabel = document.createElement("span");
                rowLabel.textContent = label;
                const toggle = document.createElement("input");
                toggle.type = "checkbox";
                toggle.dataset.k = key;
                row.append(rowLabel, toggle);
                body.appendChild(row);
            });

            const licenseLink = document.createElement("a");
            licenseLink.id = "abhi-license-link";
            licenseLink.href = "https://www.abhihub.edu.eu.org/extension/activate";
            licenseLink.target = "_blank";
            licenseLink.rel = "noopener noreferrer";
            licenseLink.style.cssText = "display:block;margin-top:8px;color:#7dd3fc;font-size:12px";
            licenseLink.textContent = "Manage license";
            const status = document.createElement("div");
            status.id = "abhi-status";
            status.textContent = "Ready";
            body.append(licenseLink, status);
            card.append(head, body);
            host.append(style, card);
            document.documentElement.appendChild(host);

            // inline onclick isn't allowed in extensions, so stop propagation here
            host.querySelector("#abhi-head .abhi-row").addEventListener("click", e => e.stopPropagation());

            statusEl = host.querySelector("#abhi-status");

            const paint = () => {
                host.querySelectorAll("input[data-k]").forEach(i => { i.checked = !!S[i.dataset.k]; });
                host.classList.toggle("off", !S.master);
            };
            host.querySelectorAll("input[data-k]").forEach(i => {
                i.addEventListener("change", () => {
                    S[i.dataset.k] = i.checked;
                    saveCfg();
                    broadcastCfg();
                    paint();
                    log("Setting", i.dataset.k, "=", i.checked);
                });
            });

            host.querySelector("#abhi-head").addEventListener("click", () => {
                host.classList.toggle("collapsed");
                try { localStorage.setItem("abhi_collapsed", host.classList.contains("collapsed") ? "1" : "0"); } catch (e) {}
            });
            if (localStorage.getItem("abhi_collapsed") === "1") host.classList.add("collapsed");

            paint();
        }

        const mount = () => {
            if (document.body) buildPanel();
            else document.addEventListener("DOMContentLoaded", buildPanel, { once: true });
        };
        mount();
        setInterval(() => { if (!document.getElementById("abhi-panel")) { statusEl = null; mount(); } }, CONFIG.panelRebuildInterval);

        log("LMS automation ready.");
    }
})().catch(error => {
    console.error("[ABHI-AUTO] Extension startup failed:", error);
});