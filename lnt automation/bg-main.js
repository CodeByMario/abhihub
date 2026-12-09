(() => {
    "use strict";

    const on = () => {
        try {
            const c = JSON.parse(localStorage.getItem("abhi_cfg") || "{}");
            return c.licenseValid === true && c.master !== false && c.background !== false;
        } catch (e) { return false; }
    };

    const hiddenGet = Object.getOwnPropertyDescriptor(Document.prototype, "hidden")?.get;
    const stateGet  = Object.getOwnPropertyDescriptor(Document.prototype, "visibilityState")?.get;
    const origFocus = Document.prototype.hasFocus;

    try {
        Object.defineProperty(document, "hidden", {
            configurable: true,
            get: () => on() ? false : hiddenGet.call(document)
        });
        Object.defineProperty(document, "visibilityState", {
            configurable: true,
            get: () => on() ? "visible" : stateGet.call(document)
        });
        document.hasFocus = () => on() ? true : origFocus.call(document);
    } catch (e) { console.warn("[ABHI-AUTO] Visibility override failed:", e); }

    ["visibilitychange", "webkitvisibilitychange"].forEach(ev =>
        document.addEventListener(ev, e => { if (on()) e.stopImmediatePropagation(); }, true)
    );
    ["blur", "pagehide"].forEach(ev =>
        window.addEventListener(ev, e => { if (on()) e.stopImmediatePropagation(); }, true)
    );
})();