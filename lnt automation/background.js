"use strict";

const APP_ORIGIN = "https://www.abhihub.edu.eu.org";
const LICENSE_KEY = "lntLicenseState";
const DEVICE_KEY = "lntDeviceId";
const extensionApi = globalThis.browser || globalThis.chrome;
let pendingTabId = null;

function policyHours(state, key) {
    const configured = Number((state && state.config && state.config.policy && state.config.policy[key]) ||
        (state && state.policy && state.policy[key]));
    return Number.isFinite(configured) && configured > 0 ? configured : 24;
}

function scheduleLicenseCheck(state) {
    Promise.resolve(extensionApi.alarms.create("lnt-license-daily", {
        periodInMinutes: policyHours(state, "revalidateIntervalHours") * 60
    })).catch(function (error) {
        console.error("[LNT Automation] Could not schedule license checks:", error);
    });
}

function randomId() {
    if (crypto.randomUUID) return crypto.randomUUID();
    const bytes = new Uint8Array(16);
    crypto.getRandomValues(bytes);
    return Array.from(bytes, value => value.toString(16).padStart(2, "0")).join("");
}

async function ensureDeviceId() {
    const stored = await extensionApi.storage.local.get(DEVICE_KEY);
    if (stored[DEVICE_KEY]) return stored[DEVICE_KEY];
    const deviceId = randomId();
    await extensionApi.storage.local.set({ [DEVICE_KEY]: deviceId });
    return deviceId;
}

async function getLicenseState() {
    const stored = await extensionApi.storage.local.get(LICENSE_KEY);
    return stored[LICENSE_KEY] || null;
}

function closePendingTab() {
    if (pendingTabId === null) return;
    const tabId = pendingTabId;
    pendingTabId = null;
    extensionApi.storage.local.remove("lntPendingValidationTab").catch(function (error) {
        console.warn("[LNT Automation] Could not clear pending validation tab:", error);
    });
    extensionApi.tabs.remove(tabId).catch(function (error) {
        console.warn("[LNT Automation] Could not close validation tab:", error);
    });
    Promise.resolve(extensionApi.alarms.clear("lnt-license-timeout")).catch(function (error) {
        console.warn("[LNT Automation] Could not clear validation timeout:", error);
    });
}

async function persistValidation(message) {
    const now = Date.now();
    if (message.result === "valid") {
        const state = {
            status: "valid",
            plan: message.plan,
            expiresAt: message.expiresAt,
            config: message.config,
            lastValidatedAt: now,
            lastAttemptAt: now
        };
        await extensionApi.storage.local.set({ [LICENSE_KEY]: state });
        scheduleLicenseCheck(state);
        return;
    }

    if (message.result === "network_error") {
        const previous = await getLicenseState();
        const age = previous && now - Number(previous.lastValidatedAt);
        const graceMs = previous && policyHours(previous, "offlineGraceHours") * 60 * 60 * 1000;
        if (previous && previous.status === "valid" && age >= 0 && age <= graceMs) {
            previous.lastAttemptAt = now;
            await extensionApi.storage.local.set({ [LICENSE_KEY]: previous });
            return;
        }
        await extensionApi.storage.local.set({
            [LICENSE_KEY]: {
                status: "offline_grace_expired",
                reason: "offline_grace_expired",
                lastAttemptAt: now,
                lastValidatedAt: previous && previous.lastValidatedAt || null,
                config: previous && previous.config || null,
                policy: previous && policyFrom(previous)
            }
        });
        return;
    }

    const previous = await getLicenseState();
    const needsLogin = message.result === "unauthorized";
    const state = {
        status: needsLogin ? "needs_login" : "invalid",
        reason: message.reason || message.result,
        lastAttemptAt: now,
        lastValidatedAt: now,
        config: null,
        policy: previous && policyFrom(previous)
    };
    await extensionApi.storage.local.set({ [LICENSE_KEY]: state });
    scheduleLicenseCheck(state);
}

function policyFrom(state) {
    return state && state.config && state.config.policy || state && state.policy || null;
}

async function maybeValidateLicense(force) {
    const state = await getLicenseState();
    const retryable = state && state.lastValidatedAt &&
        ["valid", "offline_grace_expired", "needs_login", "invalid"].includes(state.status);
    if (!retryable) return;
    if (pendingTabId !== null) return;
    const intervalMs = policyHours(state, "revalidateIntervalHours") * 60 * 60 * 1000;
    if (!force && Date.now() - Number(state.lastValidatedAt || 0) < intervalMs) return;

    await ensureDeviceId();
    try {
        const tab = await extensionApi.tabs.create({
            url: APP_ORIGIN + "/extension/activate?source=background",
            active: false
        });
        if (!tab || typeof tab.id !== "number") return;
        pendingTabId = tab.id;
        await extensionApi.storage.local.set({ lntPendingValidationTab: tab.id });
        Promise.resolve(extensionApi.alarms.create("lnt-license-timeout", { delayInMinutes: 1 }))
            .catch(function (error) {
                console.error("[LNT Automation] Could not schedule validation timeout:", error);
            });
    } catch (error) {
        console.error("[LNT Automation] Could not open license validation page:", error);
    }
}

extensionApi.runtime.onInstalled.addListener(function () {
    ensureDeviceId().catch(function (error) {
        console.error("[LNT Automation] Could not create device ID:", error);
    });
    getLicenseState().then(function (state) {
        if (state) scheduleLicenseCheck(state);
        return maybeValidateLicense(false);
    }).catch(function (error) {
        console.error("[LNT Automation] Could not restore license checks:", error);
    });
});

extensionApi.runtime.onStartup.addListener(function () {
    ensureDeviceId().catch(function (error) {
        console.error("[LNT Automation] Could not load device ID:", error);
    });
    getLicenseState().then(function (state) {
        if (state) scheduleLicenseCheck(state);
        return maybeValidateLicense(true);
    }).catch(function (error) {
        console.error("[LNT Automation] License check could not start:", error);
    });
});

extensionApi.alarms.onAlarm.addListener(function (alarm) {
    if (alarm.name === "lnt-license-daily") {
        maybeValidateLicense(false).catch(function (error) {
            console.error("[LNT Automation] Daily license check failed:", error);
        });
    } else if (alarm.name === "lnt-license-timeout") {
        closePendingTab();
        persistValidation({ result: "network_error" }).catch(function (error) {
            console.error("[LNT Automation] Could not apply offline grace:", error);
        });
    }
});

extensionApi.runtime.onMessage.addListener(function (message, sender, sendResponse) {
    if (!message || message.type !== "LNT_LICENSE_CHECK_RESULT") return false;
    persistValidation(message).then(function () {
        if (sender.tab && sender.tab.id === pendingTabId) closePendingTab();
        sendResponse({ success: true });
    }).catch(function (error) {
        console.error("[LNT Automation] Could not save license status:", error);
        if (sender.tab && sender.tab.id === pendingTabId) closePendingTab();
        sendResponse({ success: false });
    });
    return true;
});

extensionApi.storage.local.get("lntPendingValidationTab").then(function (stored) {
    if (typeof stored.lntPendingValidationTab === "number") {
        pendingTabId = stored.lntPendingValidationTab;
    }
});
