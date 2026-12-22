/**
 * AbhiHub Targeted Advertising Popups Client Engine
 * Dynamically evaluates targeting rules, handles delivery timing & frequency,
 * renders interactive modals, and tracks impressions, clicks & leads.
 */
(function () {
  'use strict';

  // Do not run inside admin portal
  if (window.location.pathname.startsWith('/admin')) return;

  function pathMatches(pattern, path) {
    if (!pattern || pattern === '*' || pattern === 'all') return true;
    pattern = pattern.trim();
    if (pattern.endsWith('*')) {
      return path.startsWith(pattern.slice(0, -1));
    }
    return path === pattern;
  }

  function getStorageKey(campaignId) {
    return 'abhihub_ad_camp_' + campaignId;
  }

  function getImpressionData(campaignId) {
    try {
      const raw = localStorage.getItem(getStorageKey(campaignId));
      if (!raw) return { count: 0, lastSeen: 0 };
      return JSON.parse(raw);
    } catch (e) {
      return { count: 0, lastSeen: 0 };
    }
  }

  function recordImpressionLocal(campaignId) {
    try {
      const data = getImpressionData(campaignId);
      data.count = (data.count || 0) + 1;
      data.lastSeen = Date.now();
      localStorage.setItem(getStorageKey(campaignId), JSON.stringify(data));
    } catch (e) {}
  }

  function sendAdEvent(campaignId, eventType, metadata) {
    try {
      const eventId = (window.AbhiHubIDB && window.AbhiHubIDB.generateEventId)
        ? window.AbhiHubIDB.generateEventId()
        : ('ad_' + Date.now() + '_' + Math.random().toString(36).slice(2, 10));
      const payload = {
        event_id: eventId,
        campaign_id: campaignId,
        event_type: eventType,
        page_path: window.location.pathname,
        client_ts: new Date().toISOString(),
        offline_queued: navigator.onLine === false,
        metadata: metadata || {}
      };
      if (navigator.onLine === false) {
        if (window.AbhiHubIDB && typeof window.AbhiHubIDB.enqueueOfflineEvent === 'function') {
          window.AbhiHubIDB.enqueueOfflineEvent('ad', payload);
        }
        return;
      }
      fetch('/api/ads/track', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      }).then(function (res) {
        if (!res.ok && (res.status >= 500 || res.status === 408 || res.status === 429)) {
          if (window.AbhiHubIDB && typeof window.AbhiHubIDB.enqueueOfflineEvent === 'function') {
            window.AbhiHubIDB.enqueueOfflineEvent('ad', { ...payload, offline_queued: true });
          }
        }
      }).catch(function () {
        if (window.AbhiHubIDB && typeof window.AbhiHubIDB.enqueueOfflineEvent === 'function') {
          window.AbhiHubIDB.enqueueOfflineEvent('ad', { ...payload, offline_queued: true });
        }
      });
    } catch (e) {}
  }

  async function checkAndShowPopups() {
    try {
      let data = null;
      const cacheKey = 'abhihub_active_popups_v1';
      try {
        const cached = JSON.parse(sessionStorage.getItem(cacheKey) || 'null');
        if (cached && (Date.now() - cached.ts) < 600000) data = cached.data;
      } catch (_) {}
      if (!data && navigator.onLine !== false) {
        try {
          const res = await fetch('/api/ads/active-popups');
          if (res.ok) {
            data = await res.json();
            const packed = JSON.stringify({ ts: Date.now(), data });
            try { sessionStorage.setItem(cacheKey, packed); } catch (_) {}
            try { localStorage.setItem(cacheKey, packed); } catch (_) {}
          }
        } catch (_) {}
      }
      if (!data) {
        try {
          const fallback = JSON.parse(localStorage.getItem(cacheKey) || 'null');
          if (fallback && (Date.now() - fallback.ts) < 86400000) data = fallback.data;
        } catch (_) {}
      }
      if (!data) return;
      const popups = data.popups || [];
      if (!popups.length) return;

      const currentPath = window.location.pathname;
      const userProfile = window.__USER_PROFILE__ || {};

      for (let i = 0; i < popups.length; i++) {
        const p = popups[i];
        const targeting = p.targeting || {};
        const delivery = p.delivery || {};
        const content = p.content || {};

        // 1. Path Match
        const targetPaths = targeting.target_paths || ['*'];
        const excludedPaths = targeting.excluded_paths || [];
        const isExcluded = excludedPaths.some(function (pat) { return pathMatches(pat, currentPath); });
        if (isExcluded) continue;
        const isIncluded = targetPaths.some(function (pat) { return pathMatches(pat, currentPath); });
        if (!isIncluded) continue;

        // 2. College & Branch targeting
        if (targeting.college_ids && targeting.college_ids.length > 0) {
          if (!userProfile.college_id || !targeting.college_ids.includes(userProfile.college_id)) {
            continue;
          }
        }
        if (targeting.branch_ids && targeting.branch_ids.length > 0) {
          if (!userProfile.branch_id || !targeting.branch_ids.includes(userProfile.branch_id)) {
            continue;
          }
        }

        // 3. Semester targeting
        if (targeting.semesters && targeting.semesters.length > 0) {
          const uSem = parseInt(userProfile.semester || '0', 10);
          if (uSem && !targeting.semesters.includes(uSem)) {
            continue;
          }
        }

        // 4. Frequency Capping & Cooldown
        const imp = getImpressionData(p.id);
        const maxViews = parseInt(delivery.max_views_per_user || 2, 10);
        const cooldownHours = parseInt(delivery.cooldown_hours || 24, 10);

        if (imp.count >= maxViews) continue;
        if (imp.lastSeen && Date.now() - imp.lastSeen < cooldownHours * 3600 * 1000) continue;

        // Passed all targeting filters! Schedule appearance via OverlayManager
        const delaySeconds = Math.max(0, parseInt(delivery.delay_seconds || 5, 10));
        setTimeout(function () {
          if (window.OverlayManager) {
            window.OverlayManager.request({
              id: 'ad-popup-' + p.id,
              priority: 30,
              show: function () { renderPopup(p); }
            });
          } else {
            renderPopup(p);
          }
        }, delaySeconds * 1000);

        // Only schedule top priority matching popup per page visit
        break;
      }
    } catch (e) {
      console.warn('[AdPopups] Init warning:', e);
    }
  }

  function renderPopup(campaign) {
    if (window.__ABHIHUB_PROMO_LOCK__) return;
    if (document.getElementById('abhihub-ad-popup-overlay')) return;
    window.__ABHIHUB_PROMO_LOCK__ = true;

    const c = campaign.content || {};
    const cid = campaign.id;

    // Overlay
    const overlay = document.createElement('div');
    overlay.id = 'abhihub-ad-popup-overlay';
    overlay.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,0.48);-webkit-backdrop-filter:blur(20px);backdrop-filter:blur(20px);z-index:999999;display:flex;align-items:center;justify-content:center;padding:16px;animation:adPopFadeIn 0.25s ease-out;';

    // Container Card
    const card = document.createElement('div');
    card.id = 'abhihub-ad-popup-card';
    const bgStyle = c.bg_type === 'image' && c.bg_image_url
      ? 'background: linear-gradient(rgba(0,0,0,0.5), rgba(0,0,0,0.85)), url(' + c.bg_image_url + ') center/cover no-repeat;'
      : 'background:' + (c.bg_color || '#ffffff') + ';';

    const textColor = c.text_color || (c.bg_type === 'image' ? '#ffffff' : '#1e293b');
    const textAlign = c.text_align || 'left';
    const btnStyle = c.btn_style || 'pill';

    card.style.cssText = 'position:relative;width:100%;max-width:440px;border-radius:20px;overflow:hidden;box-shadow:0 25px 50px -12px rgba(0,0,0,0.35);padding:24px 22px;color:' + textColor + ';text-align:' + textAlign + ';' + bgStyle + 'animation:adPopScaleUp 0.3s cubic-bezier(0.16, 1, 0.3, 1);';

    // Close Button
    const closeBtn = document.createElement('button');
    closeBtn.setAttribute('aria-label', 'Close Announcement');
    closeBtn.innerHTML = '&times;';
    closeBtn.style.cssText = 'position:absolute;top:12px;right:14px;background:rgba(0,0,0,0.25);border:none;color:' + textColor + ';width:32px;height:32px;border-radius:50%;font-size:22px;cursor:pointer;display:flex;align-items:center;justify-content:center;line-height:1;transition:transform 0.15s;';
    closeBtn.onmouseenter = function () { closeBtn.style.transform = 'scale(1.1)'; };
    closeBtn.onmouseleave = function () { closeBtn.style.transform = 'scale(1)'; };

    function dismissPopup() {
      sendAdEvent(cid, 'dismiss');
      window.__ABHIHUB_PROMO_LOCK__ = false;
      if (window.OverlayManager) window.OverlayManager.dismiss('ad-popup-' + cid);
      overlay.style.opacity = '0';
      overlay.style.transition = 'opacity 0.2s';
      setTimeout(function () {
        if (overlay.parentNode) overlay.parentNode.removeChild(overlay);
      }, 200);
    }
    closeBtn.onclick = dismissPopup;
    overlay.onclick = function (e) {
      if (e.target === overlay) dismissPopup();
    };

    // Headline
    const headlineEl = document.createElement('h3');
    headlineEl.textContent = c.headline || 'Special Announcement';
    headlineEl.style.cssText = 'font-size:1.25rem;font-weight:800;margin:0 0 10px 0;line-height:1.3;padding-right:24px;';

    // Body
    const bodyEl = document.createElement('p');
    bodyEl.textContent = c.body || '';
    bodyEl.style.cssText = 'font-size:0.92rem;line-height:1.5;margin:0 0 18px 0;opacity:0.92;';

    card.appendChild(closeBtn);
    card.appendChild(headlineEl);
    if (c.body) card.appendChild(bodyEl);

    // Interactive Form OR CTA Button
    if (c.has_form) {
      const form = document.createElement('form');
      form.id = 'abhihub-ad-lead-form';
      form.style.cssText = 'display:flex;flex-direction:column;gap:10px;';

      const fields = (c.form_fields && c.form_fields.length > 0) ? c.form_fields : [
        { name: 'name', label: 'Full Name', type: 'text', required: true },
        { name: 'phone', label: 'WhatsApp Number', type: 'tel', required: true }
      ];

      fields.forEach(function (f) {
        const input = document.createElement('input');
        input.name = f.name;
        input.type = f.type || 'text';
        input.placeholder = f.label || f.name;
        input.required = !!f.required;
        input.style.cssText = 'padding:10px 12px;border-radius:10px;border:1.5px solid rgba(148,163,184,0.4);font-size:0.9rem;background:rgba(255,255,255,0.95);color:#0f172a;outline:none;';
        form.appendChild(input);
      });

      let btnRadius = '9999px';
      let btnBg = c.cta_bg_color || '#0071e3';
      let btnBorder = 'none';
      let btnColor = c.cta_text_color || '#ffffff';
      if (btnStyle === 'squircle' || btnStyle === 'rounded') {
        btnRadius = '12px';
        btnBg = '#0f172a';
      } else if (btnStyle === 'gradient') {
        btnRadius = '9999px';
        btnBg = 'linear-gradient(135deg, #0071e3 0%, #a855f7 100%)';
      } else if (btnStyle === 'outline') {
        btnRadius = '12px';
        btnBg = 'transparent';
        btnBorder = '2px solid ' + (c.cta_bg_color || '#0071e3');
        btnColor = c.cta_bg_color || '#0071e3';
      }

      const submitBtn = document.createElement('button');
      submitBtn.type = 'submit';
      submitBtn.textContent = c.cta_text || 'Submit';
      submitBtn.style.cssText = 'padding:11px 16px;border-radius:' + btnRadius + ';border:' + btnBorder + ';font-size:0.95rem;font-weight:700;cursor:pointer;background:' + btnBg + ';color:' + btnColor + ';margin-top:4px;box-shadow:0 4px 6px -1px rgba(0,0,0,0.15);';

      const statusNote = document.createElement('div');
      statusNote.style.cssText = 'font-size:0.8rem;text-align:center;min-height:16px;';

      let adTsEl = null;
      if (window.ABHI_TURNSTILE_SITEKEY) {
        adTsEl = document.createElement('div');
        adTsEl.style.cssText = 'display:flex;justify-content:center;margin-top:4px;';
      }

      form.onsubmit = async function (e) {
        e.preventDefault();
        const turnstileToken = adTsEl ? (adTsEl.dataset.tsToken || '') : '';
        if (adTsEl && !turnstileToken) {
          statusNote.textContent = 'Please complete the security check.';
          statusNote.style.color = '#ef4444';
          return;
        }
        submitBtn.disabled = true;
        submitBtn.textContent = 'Submitting…';
        const formData = {};
        const elements = form.elements;
        for (let i = 0; i < elements.length; i++) {
          if (elements[i].name) formData[elements[i].name] = elements[i].value;
        }

        try {
          const sRes = await fetch('/api/ads/lead-submit', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              campaign_id: cid,
              form_data: formData,
              page_path: window.location.pathname,
              turnstile_token: turnstileToken
            })
          });
          if (sRes.ok) {
            submitBtn.textContent = '✓ Submitted!';
            submitBtn.style.background = '#10b981';
            setTimeout(dismissPopup, 1500);
          } else {
            if (window.resetTurnstileEl) window.resetTurnstileEl(adTsEl);
            submitBtn.disabled = false;
            submitBtn.textContent = c.cta_text || 'Submit';
            statusNote.textContent = 'Failed to submit. Please retry.';
            statusNote.style.color = '#ef4444';
          }
        } catch (err) {
          if (window.resetTurnstileEl) window.resetTurnstileEl(adTsEl);
          submitBtn.disabled = false;
          submitBtn.textContent = c.cta_text || 'Submit';
          statusNote.textContent = 'Network error. Please try again.';
          statusNote.style.color = '#ef4444';
        }
      };

      if (adTsEl) {
        form.appendChild(adTsEl);
        if (window.ensureTurnstile) window.ensureTurnstile(adTsEl);
      }
      form.appendChild(submitBtn);
      form.appendChild(statusNote);
      card.appendChild(form);
    } else {
      // CTA Button
      let ctaRadius = '9999px';
      let ctaBg = c.cta_bg_color || '#0071e3';
      let ctaBorder = 'none';
      let ctaColor = c.cta_text_color || '#ffffff';
      if (btnStyle === 'squircle' || btnStyle === 'rounded') {
        ctaRadius = '12px';
        ctaBg = '#0f172a';
      } else if (btnStyle === 'gradient') {
        ctaRadius = '9999px';
        ctaBg = 'linear-gradient(135deg, #0071e3 0%, #a855f7 100%)';
      } else if (btnStyle === 'outline') {
        ctaRadius = '12px';
        ctaBg = 'transparent';
        ctaBorder = '2px solid ' + (c.cta_bg_color || '#0071e3');
        ctaColor = c.cta_bg_color || '#0071e3';
      }

      const ctaBtn = document.createElement('a');
      ctaBtn.href = c.cta_url || '#';
      if (c.cta_url && !c.cta_url.startsWith('#')) ctaBtn.target = '_blank';
      ctaBtn.textContent = c.cta_text || 'Learn More';
      ctaBtn.style.cssText = 'display:block;text-align:center;text-decoration:none;padding:12px 18px;border-radius:' + ctaRadius + ';border:' + ctaBorder + ';font-size:0.95rem;font-weight:700;cursor:pointer;background:' + ctaBg + ';color:' + ctaColor + ';box-shadow:0 4px 10px -1px rgba(0,0,0,0.2);transition:opacity 0.15s;';
      ctaBtn.onmouseenter = function () { ctaBtn.style.opacity = '0.9'; };
      ctaBtn.onmouseleave = function () { ctaBtn.style.opacity = '1'; };

      ctaBtn.onclick = function () {
        sendAdEvent(cid, 'click', { url: c.cta_url });
        setTimeout(dismissPopup, 200);
      };
      card.appendChild(ctaBtn);
    }

    overlay.appendChild(card);
    document.body.appendChild(overlay);

    // Record Impression Locally and on Server
    recordImpressionLocal(cid);
    sendAdEvent(cid, 'impression');
  }

  // Keyframe animations injection
  const style = document.createElement('style');
  style.textContent = '@keyframes adPopFadeIn{from{opacity:0;}to{opacity:1;}}@keyframes adPopScaleUp{from{transform:scale(0.92);opacity:0;}to{transform:scale(1);opacity:1;}}';
  document.head.appendChild(style);

  // Initialize after DOM is fully loaded
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', checkAndShowPopups);
  } else {
    checkAndShowPopups();
  }
})();
