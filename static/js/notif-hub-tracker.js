/**
 * Lightweight AbhiHub Notification Hub client tracker.
 * Sends throttled usage events to /api/hub/events (30 min cooldown per event+subject).
 */
(function () {
  var COOLDOWN_MS = 30 * 60 * 1000;

  function shouldSend(key) {
    try {
      var last = Number(sessionStorage.getItem(key) || 0);
      if (Date.now() - last < COOLDOWN_MS) return false;
      sessionStorage.setItem(key, String(Date.now()));
      return true;
    } catch (e) {
      return true;
    }
  }

  function track(eventType, payload) {
    var data = Object.assign({ event_type: eventType }, payload || {});
    var key = "abhihub_notif_" + eventType + "_" + (data.subject || "general");
    if (!shouldSend(key)) return;
    fetch("/api/hub/events", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
      keepalive: true,
    }).catch(function () {});
  }

  window.AbhiHubNotif = { track: track };

  // Auto-detect study/exam pages
  var path = window.location.pathname || "";
  if (path.indexOf("/dashboard") === 0) {
    track("friend_started_studying", { subject: "notes", action_url: "/dashboard" });
  } else if (path.indexOf("/subject/") === 0 || path.indexOf("/pyq") === 0) {
    var heading = document.querySelector("h1");
    var subj = heading ? heading.textContent.trim().slice(0, 60) : "upcoming exam";
    track("friend_exam_prep", { subject: subj, action_url: path });
  }
})();
