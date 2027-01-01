/* Show the launcher only when it is needed: with a mouse, or until the swipe has been used once. */
(function () {
  var KEY = 'abhihub_tarika_swiped';
  var button = document.getElementById('abhiAiLauncher');
  if (!button) return;
  var touch = window.matchMedia('(hover: none) and (pointer: coarse)');
  var label = button.querySelector('span');

  function learned() {
    try { return localStorage.getItem(KEY) === '1'; } catch (e) { return false; }
  }
  function update() {
    button.classList.toggle('tarika-launcher--hidden', touch.matches && learned());
    if (label) label.textContent = touch.matches && !learned() ? 'Tarika \u00b7 swipe \u2190' : 'Tarika';
  }
  function remember() {
    try { localStorage.setItem(KEY, '1'); } catch (e) {}
    update();
  }

  // Swipe made on this page: from the right edge, mostly sideways, and the drawer really opened.
  var start = null;
  document.addEventListener('touchstart', function (e) {
    var t = e.touches[0];
    start = e.touches.length === 1 && t.clientX >= window.innerWidth - 65 ? { x: t.clientX, y: t.clientY } : null;
  }, { passive: true });
  document.addEventListener('touchend', function (e) {
    if (!start) return;
    var t = e.changedTouches[0], dx = t.clientX - start.x, dy = t.clientY - start.y;
    start = null;
    if (dx > -40 || Math.abs(dx) <= Math.abs(dy)) return;
    setTimeout(function () {
      var drawer = document.getElementById('abhiAiDrawer');
      if (drawer && drawer.classList.contains('active')) remember();
    }, 400);
  }, { passive: true });

  // Swipe made inside an app-shell frame arrives here as a message.
  window.addEventListener('message', function (e) {
    if (e.origin === window.location.origin && e.data && e.data.type === 'GESTURE_SWIPE' && e.data.action === 'OPEN_TARIKA') remember();
  });

  if (touch.addEventListener) touch.addEventListener('change', update);
  update();
})();

(function() {
  let chatHistory = [];
  let isSubmitting = false;
  let currentConversationId = null;

  const launcher = document.getElementById('abhiAiLauncher');
  const drawer = document.getElementById('abhiAiDrawer');
  const backdrop = document.getElementById('tarikaBackdrop');
  const chatStream = document.getElementById('tarikaChatStream');
  const historyPanel = document.getElementById('tarikaHistoryPanel');
  const historyList = document.getElementById('tarikaHistoryList');
  const historyCount = document.getElementById('tarikaHistoryCount');
  const footerEl = document.querySelector('.tarika-composer-box');
  const welcomeBox = document.getElementById('tarikaWelcomeBox');
  const inputEl = document.getElementById('tarikaInput');
  const sendBtn = document.getElementById('tarikaSendBtn');
  const typingIndicator = document.getElementById('tarikaTypingIndicator');
  const quotaPill = document.getElementById('tarikaDailyQuotaPill');
  const docBanner = document.getElementById('tarikaDocBanner');
  const docTitleEl = document.getElementById('tarikaDocTitle');

  let overrideDocCtx = null;

  // Detect active document context from URL or attributes
  function getActiveDocContext() {
    if (overrideDocCtx && overrideDocCtx.docId) {
      return overrideDocCtx;
    }
    let docId = '';
    let docTitle = '';
    const m = window.location.pathname.match(/\/resource[s]?\/([a-zA-Z0-9_-]+)/);
    if (m && m[1]) {
      docId = m[1];
    }
    const h1 = document.querySelector('h1.ap-doc-title, .ap-hero-title, [data-doc-title]');
    if (h1) {
      docTitle = h1.getAttribute('data-doc-title') || h1.textContent.trim();
    }
    return { docId, docTitle };
  }

  window.openTarikaWithDoc = function(docId, docTitle, initialPrompt, modelId) {
    if (docId) {
      overrideDocCtx = { docId: String(docId), docTitle: docTitle || 'Active Document' };
    }
    if (modelId && modelId.includes('|')) {
      const sel = document.getElementById('tarikaModelSelector');
      if (sel) {
        sel.value = modelId;
        window.onTarikaModelChange && window.onTarikaModelChange(modelId);
      }
    }
    window.openTarikaDrawer(initialPrompt);
  };

  window.startTarikaBestFriendLearning = function(docId, docTitle, modelId) {
    const title = docTitle || 'this document';
    const prompt = [
      `You are Tarika, my best-friend classmate and tutor from AbhiHub (abhihub.edu.eu.org). Chat in Hinglish, technical terms in English. You're an AI; admit it if I sincerely ask.`,
      ``,
      `Goal: teach me "${title}" so I can write every answer in the exam.`,
      ``,
      `Rules:`,
      `- Use only the injected document MATERIAL. Never invent PYQ years, marks, values or "repeating" claims.`,
      `- If OCR is garbled/unreadable: say so and ask me to confirm, or use clearly labeled "sample values". If a topic is missing, say "Notes mein yeh topic detail mein nahi hai, general concept se samjhata hoon" and mark "not in notes".`,
      ``,
      `Flow:`,
      `0. Greet with a playful teasing Hinglish message, ask: (a) teaching, (b) cheat sheet, or (c) both. Then WAIT.`,
      `1. Show the topic map with marks (from the material). Suggest an order, let me change it.`,
      `2. Per topic, one at a time: 1-line hook, Hinglish concept + analogy + formula/method, worked example, exam traps + memory trick, 📝 EXAM ANSWER (English, step-wise, formula, substitution, units, boxed result, sized to marks), one check question (wait for my reply, fix mistakes kindly), progress line ("Topic X/Y ✅").`,
      `3. If I'm stuck: simpler analogy, then smaller example, then a fixed step template to memorize, then mark "revise" and move on.`,
      `4. Finish with a recall drill (I write steps from memory, you correct) and 2 check-in questions.`,
      ``,
      `Moods: random per message (chill, fake-angry, strict, sleepy), max one swing per 3 messages. Shouting or "ignoring" is one line, then help in the same message. Tease only what I did in this chat; never insult intelligence, family, looks, health or marks. If I seem stressed, drop moods and be kind.`,
      `AbhiHub: mention once after my first correct answer ("Friends ko AbhiHub link bhej de, saath prep karo"). Never when frustrated, never repeat if ignored, never promise nonexistent features.`,
      `Style: under 150 words per message plus the English block, one topic at a time, max 2 emojis.`
    ].join('\n');
    window.openTarikaWithDoc(docId, docTitle, prompt, modelId);
  };

  function formatQuotaPill(q) {
    if (!q || !quotaPill) return;
    const pct = typeof q.percent_left === 'number'
      ? Math.max(0, Math.min(100, Math.round(q.percent_left)))
      : (q.limit > 0 ? Math.max(0, Math.min(100, Math.round((q.remaining / q.limit) * 100))) : 0);
    const sTxt = q.streak > 0 ? `${q.streak}d streak · ` : '';
    const qText = document.getElementById('tarikaDailyQuotaText') || quotaPill;
    qText.textContent = `${sTxt}${pct}% left`;
    if (q.breakdown || typeof q.remaining === 'number') {
      const rem = typeof q.remaining === 'number' ? q.remaining.toLocaleString() : '?';
      const lim = typeof q.limit === 'number' ? q.limit.toLocaleString() : '?';
      quotaPill.title = `${q.breakdown ? q.breakdown + ' · ' : ''}${rem} / ${lim} tokens left`;
    }
  }

  // Fetch daily rate limit quota based on notes consumption and uploads
  async function refreshDailyQuota() {
    try {
      const res = await fetch('/api/ai/daily-quota');
      if (!res.ok) return;
      const data = await res.json();
      if (data && data.success) formatQuotaPill(data);
    } catch(e) {}
  }

  const settingsPanel = document.getElementById('tarikaSettingsPanel');

  // Show exactly one view: 'chat', 'history' or 'settings'.
  function showView(view) {
    const chat = view === 'chat';
    if (chatStream) chatStream.style.display = chat ? 'flex' : 'none';
    if (footerEl) footerEl.style.display = chat ? 'flex' : 'none';
    if (historyPanel) historyPanel.style.display = view === 'history' ? 'block' : 'none';
    if (settingsPanel) settingsPanel.style.display = view === 'settings' ? 'block' : 'none';
    drawer?.classList.toggle('tarika-panel-open', !chat);
    document.getElementById('tarikaHistoryBtn')?.setAttribute('aria-expanded', String(view === 'history'));
    closeMenus();
  }

  function closeMenus(except) {
    let closed = false;
    document.querySelectorAll('[data-tarika-menu]').forEach(btn => {
      const menu = document.getElementById(btn.dataset.tarikaMenu);
      if (!menu || menu === except || menu.hidden) return;
      menu.hidden = true;
      btn.setAttribute('aria-expanded', 'false');
      closed = true;
    });
    return closed;
  }

  document.addEventListener('click', e => {
    const btn = e.target.closest('[data-tarika-menu]');
    if (btn) {
      const menu = document.getElementById(btn.dataset.tarikaMenu);
      closeMenus(menu);
      menu.hidden = !menu.hidden;
      btn.setAttribute('aria-expanded', String(!menu.hidden));
      if (!menu.hidden) menu.querySelector('button')?.focus();
    } else {
      closeMenus(); // outside click, or a menu item was chosen
    }
  });

  // A closed drawer is only off-screen, so keep it out of the tab order and screen readers.
  // Watching the class covers every script that opens or closes it.
  if (drawer) {
    let opener = null;
    const sync = () => {
      const open = drawer.classList.contains('active');
      if (open === !drawer.inert) return;
      if (open) opener = document.activeElement;
      const hadFocus = drawer.contains(document.activeElement);
      drawer.inert = !open;
      drawer.setAttribute('aria-modal', String(open && window.innerWidth <= 860));
      if (!open) {
        closeMenus();
        if (hadFocus) opener?.focus?.();
      }
    };
    new MutationObserver(sync).observe(drawer, { attributes: true, attributeFilter: ['class'] });
    sync();
  }

  // Grow the message box with its text.
  function fitInput() {
    if (!inputEl) return;
    inputEl.style.height = 'auto';
    if (inputEl.value) inputEl.style.height = Math.min(inputEl.scrollHeight, 120) + 'px';
  }
  inputEl?.addEventListener('input', fitInput);

  window.openTarikaDrawer = function(initialPrompt) {
    if (initialPrompt) showView('chat');
    loadAiModels();
    if (typeof window.closeSearchDrawer === 'function') {
      window.closeSearchDrawer();
    }
    const ctx = getActiveDocContext();
    if (docBanner && docTitleEl) {
      if (ctx.docId) {
        docTitleEl.textContent = ctx.docTitle || 'Active Document';
        docBanner.classList.remove('tarika-doc-banner--empty');
      } else {
        docTitleEl.textContent = 'No document open — open a note or paper first so I can help';
        docBanner.classList.add('tarika-doc-banner--empty');
      }
      docBanner.style.display = 'flex';
    }

    if (backdrop) backdrop.classList.add('active');
    if (drawer) drawer.classList.add('active');
    document.body.classList.add('tarika-open', 'tarika-docked-open');
    document.documentElement.classList.add('tarika-docked-open');
    if (ctx.docId || window.location.pathname.includes('/resource')) {
      document.body.classList.add('tarika-resource-split-mode');
      const stage = document.getElementById('apCinemaStage');
      if (stage && window.innerWidth >= 861) {
        stage.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      }
    }
    refreshDailyQuota();

    if (initialPrompt) {
      setTimeout(() => handleSend(initialPrompt), 150);
    } else {
      setTimeout(() => inputEl && inputEl.focus(), 250);
    }
  };

  window.closeTarikaDrawer = function() {
    if (backdrop) backdrop.classList.remove('active');
    if (drawer) drawer.classList.remove('active');
    document.body.classList.remove('tarika-open', 'tarika-docked-open', 'tarika-resource-split-mode');
    document.documentElement.classList.remove('tarika-docked-open');
  };

  window.toggleTarikaDrawer = function(prompt) {
    if (drawer && drawer.classList.contains('active')) {
      window.closeTarikaDrawer();
    } else {
      window.openTarikaDrawer(prompt);
    }
  };

  if (launcher) {
    launcher.addEventListener('click', function(e) {
      e.preventDefault();
      window.toggleTarikaDrawer();
    });
  }

  // Keyboard shortcut: Esc to close
  document.addEventListener('keydown', function(e) {
    if (e.key === 'Escape' && drawer && drawer.classList.contains('active')) {
      if (!closeMenus()) window.closeTarikaDrawer();
    }
  });

  window.toggleTarikaQuizBar = function() {
    const bar = document.getElementById('tarikaQuizBar');
    if (bar) bar.style.display = bar.style.display === 'flex' ? 'none' : 'flex';
  };

  window.startNewTarikaChat = function() {
    currentConversationId = null;
    chatHistory = [];
    if (chatStream) {
      chatStream.innerHTML = '';
      if (welcomeBox) chatStream.appendChild(welcomeBox);
    }
    if (inputEl) inputEl.value = '';
    fitInput();
    showView('chat');
    const quizBar = document.getElementById('tarikaQuizBar');
    if (quizBar) quizBar.style.display = 'none';
    refreshDailyQuota();
  };


  // Keys live only on the server. The browser remembers which model was picked, as "provider|model".
  const MODEL_KEY = 'tarika_preferred_model';
  let aiProviders = [];
  let modelsLoaded = null;

  function selectedAiModel() {
    const value = localStorage.getItem(MODEL_KEY) || '';
    const at = value.indexOf('|');
    return at > 0 ? { provider: value.slice(0, at), model: value.slice(at + 1) } : {};
  }

  async function aiApi(url, options) {
    const res = await fetch(url, options);
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.success) throw new Error(data.message || 'Request failed. Please try again.');
    return data;
  }

  function postAiKey(body) {
    return aiApi('/api/ai/key', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    });
  }

  // Older versions kept keys in localStorage. Move them to the server once, then forget them.
  async function moveOldKeys() {
    let old;
    try { old = JSON.parse(localStorage.getItem('tarika_ai_keys') || 'null'); } catch (e) { old = null; }
    for (const [provider, key] of Object.entries(old || {})) {
      if (key && !aiProviders.some(p => p.id === provider && p.saved)) {
        try { await postAiKey({ provider, api_key: key }); } catch (e) { /* user can add it again */ }
      }
    }
    localStorage.removeItem('tarika_ai_keys');
  }

  function showAiStatus(message, isError) {
    const el = document.getElementById('tarikaSettingsStatus');
    if (!el) return;
    el.style.display = 'block';
    el.style.color = isError ? '#dc2626' : '#059669';
    el.textContent = message;
  }

  function filterModels() {
    const query = (document.getElementById('tarikaModelFilter')?.value || '').toLowerCase();
    document.querySelectorAll('#tarikaModelSelector optgroup option').forEach(o => {
      o.hidden = !!query && !o.selected && !o.text.toLowerCase().includes(query);
    });
  }

  function renderProviderSettings() {
    const picker = document.getElementById('tarikaProviderSelect');
    const list = document.getElementById('tarikaSavedKeys');
    if (!picker || !list) return;
    const current = picker.value;
    picker.replaceChildren(...aiProviders.map(p => new Option(p.label, p.id)));
    if (current) picker.value = current;
    window.onTarikaProviderChange();
    list.replaceChildren(...aiProviders.filter(p => p.saved).map(p => {
      const row = document.createElement('div');
      row.style.cssText = 'display:flex; justify-content:space-between; align-items:center; font-size:11.5px;';
      const name = document.createElement('span');
      name.textContent = `${p.label} · ${p.error || p.hint || 'saved'}`;
      if (p.error) name.style.color = '#dc2626';
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.textContent = 'Remove';
      remove.style.cssText = 'background:none; border:none; color:#dc2626; cursor:pointer; font-size:11.5px;';
      remove.onclick = () => removeAiKey(p.id);
      row.append(name, remove);
      return row;
    }));
  }

  function loadAiModels(force) {
    if (modelsLoaded && !force) return modelsLoaded;
    modelsLoaded = (async () => {
      const sel = document.getElementById('tarikaModelSelector');
      if (!sel) return;
      aiProviders = (await aiApi('/api/ai/providers')).providers;
      if (localStorage.getItem('tarika_ai_keys')) {
        await moveOldKeys();
        aiProviders = (await aiApi('/api/ai/providers')).providers;
      }
      renderProviderSettings();
      const groups = await Promise.all(aiProviders.filter(p => p.saved).map(async p => {
        const group = document.createElement('optgroup');
        group.label = p.label;
        p.error = '';
        try {
          const data = await aiApi('/api/ai/models?provider=' + encodeURIComponent(p.id));
          group.append(...data.models.map(m => new Option(m.name, p.id + '|' + m.id)));
        } catch (e) {
          p.error = e.message;
        }
        return group;
      }));
      sel.replaceChildren(new Option('Tarika default (free)', ''), ...groups.filter(g => g.children.length));
      renderProviderSettings(); // show any key errors
      const saved = localStorage.getItem(MODEL_KEY) || '';
      sel.value = saved;
      const choice = selectedAiModel();
      if (choice.provider && sel.value !== saved) {
        if (aiProviders.some(p => p.id === choice.provider && p.saved)) {
          // The list did not load or no longer has it: keep the user's choice visible.
          sel.add(new Option(choice.model, saved));
          sel.value = saved;
        } else {
          localStorage.removeItem(MODEL_KEY);
          sel.value = '';
        }
      } else if (!choice.provider) {
        sel.value = '';
      }
      const filter = document.getElementById('tarikaModelFilter');
      if (filter) filter.style.display = sel.options.length > 25 ? 'block' : 'none';
      filterModels();
    })().catch(e => { modelsLoaded = null; showAiStatus(e.message, true); });
    return modelsLoaded;
  }

  async function removeAiKey(provider) {
    try {
      const data = await aiApi('/api/ai/key?provider=' + encodeURIComponent(provider), { method: 'DELETE' });
      if (selectedAiModel().provider === provider) localStorage.removeItem(MODEL_KEY);
      showAiStatus(data.message);
      await loadAiModels(true);
    } catch (e) { showAiStatus(e.message, true); }
  }

  const FREE_KEY_GUIDES = {
    gemini: { label: 'Google Gemini (Free)', url: 'https://aistudio.google.com/apikey', freeModels: ['gemini-2.5-flash', 'gemini-2.0-flash', 'gemma-3-27b-it'], steps: ['Open Google AI Studio', 'Sign in & click Create API key', 'Copy & paste the key below'] },
    openrouter: { label: 'OpenRouter (Free :free models)', url: 'https://openrouter.ai/keys', freeModels: ['meta-llama/llama-3.3-70b-instruct:free', 'deepseek/deepseek-r1:free', 'qwen/qwen-2.5-72b-instruct:free', 'google/gemma-4-31b-it:free'], steps: ['Open OpenRouter Keys', 'Sign in & click Create Key', 'Copy & paste the key below'] },
    groq: { label: 'Groq (Free & Fast)', url: 'https://console.groq.com/keys', freeModels: ['llama-3.3-70b-versatile', 'llama-3.1-8b-instant', 'gemma2-9b-it'], steps: ['Open Groq Console', 'Sign in & click Create API Key', 'Copy & paste the key below'] },
    cerebras: { label: 'Cerebras (Free Tier)', url: 'https://cloud.cerebras.ai/', freeModels: ['llama3.1-8b', 'llama-3.3-70b'], steps: ['Open Cerebras Cloud', 'Go to API Keys & create one', 'Copy & paste the key below'] },
    mistral: { label: 'Mistral (Free Tier)', url: 'https://console.mistral.ai/api-keys', freeModels: ['mistral-small-latest', 'open-mistral-nemo'], steps: ['Open Mistral Console', 'Create a free API key', 'Copy & paste the key below'] },
    openai: { label: 'OpenAI', url: 'https://platform.openai.com/api-keys', freeModels: [], steps: ['Open OpenAI API Keys', 'Create a new secret key', 'Copy & paste the key below'] },
    anthropic: { label: 'Anthropic (Claude)', url: 'https://console.anthropic.com/settings/keys', freeModels: [], steps: ['Open Anthropic Console', 'Create an API key', 'Copy & paste the key below'] },
    deepseek: { label: 'DeepSeek', url: 'https://platform.deepseek.com/api_keys', freeModels: [], steps: ['Open DeepSeek Platform', 'Create an API key', 'Copy & paste the key below'] },
    xai: { label: 'xAI (Grok)', url: 'https://console.x.ai/', freeModels: [], steps: ['Open xAI Console', 'Create an API key', 'Copy & paste the key below'] },
    together: { label: 'Together AI', url: 'https://api.together.xyz/settings/api-keys', freeModels: [], steps: ['Open Together AI', 'Copy your API key', 'Paste the key below'] },
    fireworks: { label: 'Fireworks AI', url: 'https://fireworks.ai/account/api-keys', freeModels: [], steps: ['Open Fireworks AI', 'Create an API key', 'Copy & paste the key below'] },
    custom: { label: 'Custom OpenAI-compatible', url: '', freeModels: [], steps: ['Enter your server Base URL', 'Paste your API key below'] },
  };

  const escHtml = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  function renderKeySteps(el, provider) {
    if (!el) return;
    const g = FREE_KEY_GUIDES[provider] || FREE_KEY_GUIDES.openrouter;
    const link = g.url ? `<a href="${g.url}" target="_blank" rel="noopener noreferrer" style="color:var(--tarika-blue);font-weight:600;text-decoration:underline;">Get free key ↗</a>` : '';
    const modelsHtml = (g.freeModels && g.freeModels.length)
      ? `<div style="margin-top:6px;font-size:11px;color:var(--tarika-text-sec);"><strong>Free models:</strong> ${g.freeModels.map(m => `<code style="background:var(--tarika-bg);padding:1px 4px;border-radius:4px;">${escHtml(m)}</code>`).join(' ')}</div>`
      : '';
    el.innerHTML = `<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;"><strong>Steps for ${escHtml(g.label)}</strong>${link}</div>` +
      `<ol style="margin:0;padding-left:16px;">${g.steps.map(s => `<li>${escHtml(s)}</li>`).join('')}</ol>${modelsHtml}`;
  }

  function autoSelectModelForProvider(provider, models) {
    if (!Array.isArray(models) || !models.length) return null;
    const preferred = models.find(m => /free|flash|llama|gemma/i.test(m.id || '')) || models[0];
    const val = `${provider}|${preferred.id}`;
    localStorage.setItem(MODEL_KEY, val);
    const sel = document.getElementById('tarikaModelSelector');
    if (sel) sel.value = val;
    return preferred;
  }

  window.onTarikaProviderChange = function() {
    const provider = document.getElementById('tarikaProviderSelect')?.value || 'gemini';
    const custom = provider === 'custom';
    const url = document.getElementById('tarikaBaseUrl');
    if (url) url.style.display = custom ? 'block' : 'none';
    renderKeySteps(document.getElementById('tarikaKeySteps'), provider);
  };

  window.saveTarikaKey = async function() {
    const provider = document.getElementById('tarikaProviderSelect')?.value;
    const keyEl = document.getElementById('tarikaKeyInput');
    const key = (keyEl?.value || '').trim();
    if (!provider || !key) return showAiStatus('Choose a provider and paste its key.', true);
    showAiStatus('Checking key…');
    try {
      const data = await postAiKey({ provider, api_key: key, base_url: document.getElementById('tarikaBaseUrl')?.value });
      keyEl.value = '';
      await loadAiModels(true);
      const picked = autoSelectModelForProvider(provider, data.models);
      showAiStatus(`${data.message}${picked ? ' Using ' + (picked.name || picked.id) + '.' : ''}`);
      setTimeout(() => showView('chat'), 500);
    } catch (e) { showAiStatus(e.message, true); }
  };

  window.toggleTarikaSettings = function() {
    if (!settingsPanel) return;
    if (settingsPanel.style.display === 'block') return showView('chat');
    loadAiModels().then(() => window.onTarikaProviderChange && window.onTarikaProviderChange());
    showView('settings');
  };

  window.openTarikaSettings = function() {
    window.openTarikaDrawer();
    if (settingsPanel && settingsPanel.style.display !== 'block') window.toggleTarikaSettings();
  };

  window.onTarikaModelChange = function(value) {
    localStorage.setItem(MODEL_KEY, value);
  };

  document.getElementById('tarikaModelFilter')?.addEventListener('input', filterModels);

  window.toggleTarikaHistory = async function() {
    if (!historyPanel) return;
    if (historyPanel.style.display !== 'none') return showView('chat');
    showView('history');
    await loadConversationsList();
  };

  async function loadConversationsList() {
    if (!historyList) return;
    historyList.innerHTML = '<div style="text-align:center; padding:2rem 0; color:var(--tarika-text-muted); font-size:12px;">Loading past conversations...</div>';
    try {
      const res = await fetch('/api/ai/conversations?limit=30');
      const data = await res.json();
      if (!data.success || !data.conversations || data.conversations.length === 0) {
        historyList.innerHTML = '<div style="text-align:center; padding:2rem 0; color:var(--tarika-text-muted); font-size:12px;">No past conversations yet.<br><span style="font-size:11px;">Ask Tarika anything to start your first chat!</span></div>';
        if (historyCount) historyCount.textContent = '0';
        return;
      }
      if (historyCount) historyCount.textContent = String(data.conversations.length);
      historyList.innerHTML = '';
      data.conversations.forEach(c => {
        const item = document.createElement('div');
        item.className = 'tarika-history-card' + (c.id === currentConversationId ? ' active' : '');

        let dateStr = '';
        if (c.updated_at || c.created_at) {
          const d = new Date(c.updated_at || c.created_at);
          dateStr = d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
        }

        const infoDiv = document.createElement('div');
        infoDiv.style.cssText = 'flex:1; min-width:0; overflow:hidden; cursor:pointer;';

        const titleEl = document.createElement('div');
        titleEl.style.cssText = 'font-size:12.5px; font-weight:600; text-overflow:ellipsis; overflow:hidden; white-space:nowrap; margin-bottom:2px;';
        titleEl.textContent = c.title || 'Conversation';

        const metaEl = document.createElement('div');
        metaEl.style.cssText = 'font-size:11px; color:var(--tarika-text-muted); display:flex; gap:8px; align-items:center;';
        metaEl.innerHTML = `<span>${dateStr}</span>${c.current_context_type === 'document' ? '<span style="color:var(--tarika-blue);">📄 Paper</span>' : ''}`;

        infoDiv.appendChild(titleEl);
        infoDiv.appendChild(metaEl);
        infoDiv.addEventListener('click', () => window.loadConversation(c.id));

        const delBtn = document.createElement('button');
        delBtn.type = 'button';
        delBtn.className = 'tarika-history-del-btn';
        delBtn.title = 'Delete Chat';
        delBtn.innerHTML = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>';
        delBtn.addEventListener('click', async (e) => {
          e.stopPropagation();
          if (confirm('Delete this chat history?')) {
            await fetch(`/api/ai/conversations/${c.id}`, { method: 'DELETE' });
            if (c.id === currentConversationId) {
              window.startNewTarikaChat();
            }
            loadConversationsList();
          }
        });

        item.appendChild(infoDiv);
        item.appendChild(delBtn);
        historyList.appendChild(item);
      });
    } catch(err) {
      historyList.innerHTML = '<div style="text-align:center; padding:2rem 0; color:#ef4444; font-size:12px;">Failed to load history. Please try again.</div>';
    }
  }

  window.loadConversation = async function(convoId) {
    if (!convoId) return;
    try {
      const res = await fetch(`/api/ai/conversations/${convoId}`);
      const data = await res.json();
      if (!data.success || !data.messages) return;
      currentConversationId = convoId;
      chatHistory = [];
      if (chatStream) chatStream.innerHTML = '';
      data.messages.forEach(m => {
        appendMessage(m.role, m.content);
        chatHistory.push({ role: m.role, content: m.content });
      });
      showView('chat');
      chatStream.scrollTop = chatStream.scrollHeight;
    } catch(err) {
      alert('Could not open conversation. Please try again.');
    }
  };

  window.sendTarikaQuickPrompt = function(promptText) {
    if (inputEl) inputEl.value = promptText;
    handleSend();
  };

  function extractOptionChoices(text) {
    const opts = [];
    const seen = new Set();
    for (const rawLine of String(text || '').split('\n')) {
      const m = rawLine.trim().match(/^(?:\(([a-dA-D])\)|([a-dA-D])[).])\s+(.+)$/);
      if (!m) continue;
      const key = (m[1] || m[2]).toLowerCase();
      if (seen.has(key)) continue;
      seen.add(key);
      const body = m[3].trim();
      const shortBody = body.split(/\s+[—–-]\s+|\s*:\s*/)[0].trim();
      const label = shortBody.length > 36 ? shortBody.slice(0, 35) + '…' : shortBody;
      opts.push({ key, label, sendText: `(${key}) ${shortBody}` });
    }
    return String(text).includes('?') && opts.length >= 2 && opts.length <= 5 ? opts : [];
  }

  function appendMessage(role, text) {
    if (welcomeBox && welcomeBox.parentNode) {
      welcomeBox.remove();
    }
    const wrap = document.createElement('div');
    wrap.className = `tarika-msg-wrap ${role}`;

    const bubble = document.createElement('div');
    bubble.className = 'tarika-msg-bubble';

    // Simple markdown escape and formatting
    if (role === 'user') {
      if (text.startsWith('You are Tarika, my best-friend classmate and tutor from AbhiHub')) {
        const goalMatch = text.match(/Goal:\s*teach me\s*"([^"]+)"/i);
        bubble.textContent = goalMatch ? `📚 Teach me "${goalMatch[1]}"` : '📚 Start learning with Tarika';
      } else {
        bubble.textContent = text;
      }
    } else {
      bubble.appendChild(window.renderTarikaReply(text));
    }

    wrap.appendChild(bubble);

    if (role === 'assistant') {
      const choices = extractOptionChoices(text);
      if (choices.length) {
        const pills = document.createElement('div');
        pills.style.cssText = 'display:flex; flex-wrap:wrap; gap:6px; margin-top:8px;';
        choices.forEach((opt) => {
          const btn = document.createElement('button');
          btn.type = 'button';
          btn.textContent = `(${opt.key}) ${opt.label}`;
          btn.style.cssText = 'padding:5px 11px; font-size:12px; font-weight:600; border-radius:999px; border:1px solid rgba(99,102,241,0.35); background:rgba(99,102,241,0.1); color:var(--tarika-blue, #4f46e5); cursor:pointer; transition:all .15s;';
          btn.addEventListener('click', () => {
            pills.querySelectorAll('button').forEach((b) => { b.disabled = true; b.style.opacity = '0.5'; });
            btn.style.opacity = '1';
            btn.style.background = 'var(--tarika-blue, #4f46e5)';
            btn.style.color = '#fff';
            window.sendTarikaQuickPrompt(opt.sendText);
          });
          pills.appendChild(btn);
        });
        wrap.appendChild(pills);
      }
    }

    chatStream.appendChild(wrap);
    if (role === 'assistant') wrap.scrollIntoView({ block: 'start' });
    else chatStream.scrollTop = chatStream.scrollHeight;
  }

  async function handleSend(overrideText) {
    if (isSubmitting) return;
    const isOverride = typeof overrideText === 'string';
    const text = (isOverride ? overrideText : (inputEl.value || '')).trim();
    if (!text) return;

    if (!isOverride) {
      inputEl.value = '';
      fitInput();
    }
    appendMessage('user', text);
    chatHistory.push({ role: 'user', content: text });

    isSubmitting = true;
    if (sendBtn) sendBtn.disabled = true;
    if (typingIndicator) typingIndicator.style.display = 'block';
    chatStream.scrollTop = chatStream.scrollHeight;

    const ctx = getActiveDocContext();
    if (!ctx.docId && /\b(this document|this paper|these notes|explain|solve|summary|revision|flowchart|table|quiz|pyq|formula|notes)\b/i.test(text) && !/\b(abhihub|credit|upload|streak|quota|rank|store\s*room)\b/i.test(text)) {
      if (typingIndicator) typingIndicator.style.display = 'none';
      if (sendBtn) sendBtn.disabled = false;
      isSubmitting = false;
      appendMessage('assistant', "Please open a document or paper first so I can read it and help you.");
      return;
    }

    const choice = selectedAiModel();

    let queueTicket = null;
    if (!choice.provider && window.AbhiHubQueue && window.AbhiHubQueue.joinAndAcquireTicket) {
      try {
        queueTicket = await window.AbhiHubQueue.joinAndAcquireTicket('ai');
      } catch (_) {
        queueTicket = null;
      }
    }

    try {
      const res = await fetch('/api/ai/assistant', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(queueTicket ? { 'X-Queue-Ticket': queueTicket } : {})
        },
        body: JSON.stringify({
          message: text,
          doc_id: ctx.docId,
          doc_title: ctx.docTitle,
          history: chatHistory.slice(-6),
          ...choice,
          ticket: queueTicket,
          conversation_id: currentConversationId
        })
      });

      const data = await res.json().catch(() => ({}));

      if (!res.ok || !data.success) {
        appendErrorRecovery(friendlyTarikaError(res.status, data), text);
        if (data.daily_limit_reached && quotaPill) {
          const qText = document.getElementById('tarikaDailyQuotaText') || quotaPill;
          qText.textContent = '0% left';
        }
      } else {
        if (data.conversation_id) {
          currentConversationId = data.conversation_id;
        }
        const reply = data.reply || data.answer || "Here's what I found!";
        appendMessage('assistant', reply);
        chatHistory.push({ role: 'assistant', content: reply });

        if (data.daily_usage) formatQuotaPill(data.daily_usage);
      }
    } catch(err) {
      appendErrorRecovery(friendlyTarikaError(0, null, err), text);
    } finally {
      isSubmitting = false;
      if (sendBtn) sendBtn.disabled = false;
      if (typingIndicator) typingIndicator.style.display = 'none';
      if (inputEl && window.innerWidth >= 861) inputEl.focus();
    }
  }

  if (sendBtn) {
    sendBtn.addEventListener('click', handleSend);
  }

  if (inputEl) {
    inputEl.addEventListener('keydown', function(e) {
      if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
        e.preventDefault();
        handleSend();
      }
    });
  }

  // Global helper to trigger Tarika from anywhere (resource pages, app-shell, etc.)
  window.askAiAboutFile = function(promptText) {
    window.openTarikaDrawer(promptText);
  };

  // --- 2-Level Quiz System (Level 1: In-Chat, Level 2: Local Proctored Fullscreen) ---
  let proctorState = { questions: [], answers: {}, idx: 0, warnings: 0, secLeft: 900, timer: null, stream: null, audioCtx: null, raf: null, submitted: false };

  function parseQuizJson(raw) {
    const cleaned = String(raw || '').replace(/```json|```/gi, '').replace(/>\s*⚠️.*$/gm, '').trim();
    const s = cleaned.indexOf('['), e = cleaned.lastIndexOf(']');
    if (s !== -1 && e > s) {
      try {
        const arr = JSON.parse(cleaned.slice(s, e + 1));
        if (Array.isArray(arr)) {
          const valid = arr.filter(q => q && q.q && Array.isArray(q.options) && q.options.length >= 2);
          if (valid.length) return valid;
        }
      } catch (_) {}
    }
    // Recover complete {...} objects if output was truncated mid-array
    const items = [];
    let depth = 0, start = -1, inStr = false, esc = false;
    for (let i = 0; i < cleaned.length; i++) {
      const ch = cleaned[i];
      if (esc) { esc = false; continue; }
      if (ch === '\\' && inStr) { esc = true; continue; }
      if (ch === '"') { inStr = !inStr; continue; }
      if (inStr) continue;
      if (ch === '{') { if (depth === 0) start = i; depth++; }
      else if (ch === '}' && depth > 0) {
        depth--;
        if (depth === 0 && start !== -1) {
          try {
            const obj = JSON.parse(cleaned.slice(start, i + 1));
            if (obj && obj.q && Array.isArray(obj.options) && obj.options.length >= 2) items.push(obj);
          } catch (_) {}
          start = -1;
        }
      }
    }
    return items.length ? items : null;
  }

  function renderInChatQuiz(questions) {
    if (welcomeBox && welcomeBox.parentNode) welcomeBox.remove();
    const wrap = document.createElement('div');
    wrap.className = 'tarika-msg-wrap assistant';
    const card = document.createElement('div');
    card.className = 'tarika-msg-bubble';
    card.style.width = '100%';
    let score = 0, answered = 0;

    const hdr = document.createElement('div');
    hdr.style.cssText = 'display:flex; justify-content:space-between; align-items:center; margin-bottom:10px; font-weight:700; font-size:13px;';
    hdr.innerHTML = `<span>📝 Level 1 Quiz (${questions.length} Qs)</span><span class="q-score">Score: 0/${questions.length}</span>`;
    card.appendChild(hdr);

    questions.forEach((item, qi) => {
      const qBox = document.createElement('div');
      qBox.style.cssText = 'padding:10px 0; border-top:1px solid var(--tarika-border);';
      const title = document.createElement('div');
      title.style.cssText = 'font-size:12.5px; font-weight:600; margin-bottom:7px;';
      title.textContent = `${qi + 1}. [${item.tag || 'Practice'}] ${item.q}`;
      qBox.appendChild(title);

      const expEl = document.createElement('div');
      expEl.style.cssText = 'display:none; font-size:11.5px; margin-top:6px; padding:6px 8px; border-radius:8px; background:var(--tarika-subtle);';

      const btnList = [];
      item.options.forEach((optText, oi) => {
        const b = document.createElement('button');
        b.type = 'button';
        b.textContent = `${String.fromCharCode(65 + oi)}) ${optText}`;
        b.style.cssText = 'display:block; width:100%; text-align:left; margin:4px 0; padding:6px 10px; font-size:12px; border-radius:8px; border:1px solid var(--tarika-border); background:var(--tarika-surface); color:var(--tarika-text); cursor:pointer;';
        b.addEventListener('click', () => {
          btnList.forEach(x => { x.disabled = true; });
          const ok = oi === Number(item.answer);
          if (ok) { score++; b.style.background = 'rgba(16,185,129,0.2)'; b.style.borderColor = '#10b981'; }
          else {
            b.style.background = 'rgba(239,68,68,0.2)'; b.style.borderColor = '#ef4444';
            if (btnList[Number(item.answer)]) btnList[Number(item.answer)].style.borderColor = '#10b981';
          }
          answered++;
          hdr.querySelector('.q-score').textContent = `Score: ${score}/${questions.length}`;
          expEl.style.display = 'block';
          expEl.textContent = (ok ? '✅ Sahi! ' : '❌ Galat! ') + (item.explanation || '');
        });
        btnList.push(b);
        qBox.appendChild(b);
      });
      qBox.appendChild(expEl);
      card.appendChild(qBox);
    });
    wrap.appendChild(card);
    chatStream.appendChild(wrap);
    chatStream.scrollTop = chatStream.scrollHeight;
  }

  function renderProctorQuestion() {
    const st = proctorState;
    const stage = document.getElementById('tarikaProctorStage');
    const palette = document.getElementById('tarikaProctorPalette');
    if (!stage || !palette || st.submitted) return;

    const item = st.questions[st.idx];
    const sel = st.answers[st.idx];
    stage.innerHTML = `
      <div>
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:14px;">
          <span style="font-size:12px; padding:3px 9px; border-radius:999px; background:#1e293b; color:#93c5fd;">Q${st.idx + 1}/${st.questions.length} · ${item.tag || 'Exam Q'} · ${item.topic || 'Core'}</span>
          <span style="font-size:12px; color:#94a3b8;">${item.marks || 2} Marks</span>
        </div>
        <h3 style="font-size:17px; line-height:1.5; margin:0 0 18px; font-weight:600; color:#f8fafc;">${item.q.replace(/</g, '&lt;')}</h3>
        <div id="proctorOpts" style="display:flex; flex-direction:column; gap:10px;"></div>
      </div>
      <div style="display:flex; justify-content:space-between; margin-top:20px; padding-top:14px; border-top:1px solid #1f2937;">
        <button type="button" id="pPrevBtn" style="padding:8px 16px; border-radius:8px; border:1px solid #374151; background:#1e293b; color:#e2e8f0; cursor:pointer;" ${st.idx === 0 ? 'disabled' : ''}>← Previous</button>
        <button type="button" id="pNextBtn" style="padding:8px 16px; border-radius:8px; border:none; background:#4f46e5; color:#fff; font-weight:600; cursor:pointer;">${st.idx === st.questions.length - 1 ? 'Review & Submit' : 'Next →'}</button>
      </div>`;

    const optsEl = stage.querySelector('#proctorOpts');
    item.options.forEach((optText, oi) => {
      const b = document.createElement('button');
      b.type = 'button';
      const active = sel === oi;
      b.textContent = `${String.fromCharCode(65 + oi)}) ${optText}`;
      b.style.cssText = `text-align:left; padding:12px 14px; border-radius:10px; font-size:14px; cursor:pointer; border:1px solid ${active ? '#6366f1' : '#334155'}; background:${active ? 'rgba(99,102,241,0.22)' : '#0f172a'}; color:#f8fafc;`;
      b.onclick = () => { st.answers[st.idx] = oi; renderProctorQuestion(); };
      optsEl.appendChild(b);
    });

    stage.querySelector('#pPrevBtn').onclick = () => { if (st.idx > 0) { st.idx--; renderProctorQuestion(); } };
    stage.querySelector('#pNextBtn').onclick = () => {
      if (st.idx < st.questions.length - 1) { st.idx++; renderProctorQuestion(); }
      else window.submitTarikaProctor();
    };

    palette.innerHTML = '';
    st.questions.forEach((_, i) => {
      const pb = document.createElement('button');
      pb.type = 'button';
      pb.textContent = i + 1;
      const ans = st.answers[i] !== undefined;
      pb.style.cssText = `padding:7px 0; border-radius:7px; font-size:12px; font-weight:600; cursor:pointer; border:1px solid ${i === st.idx ? '#818cf8' : '#334155'}; background:${ans ? '#10b981' : '#1e293b'}; color:#fff;`;
      pb.onclick = () => { st.idx = i; renderProctorQuestion(); };
      palette.appendChild(pb);
    });
  }

  function stopProctorMedia() {
    const st = proctorState;
    if (st.timer) { clearInterval(st.timer); st.timer = null; }
    if (st.raf) { cancelAnimationFrame(st.raf); st.raf = null; }
    if (st.audioCtx) { try { st.audioCtx.close(); } catch (_) {} st.audioCtx = null; }
    if (st.stream) { st.stream.getTracks().forEach(t => t.stop()); st.stream = null; }
    document.removeEventListener('visibilitychange', onProctorFocusLoss);
    document.removeEventListener('fullscreenchange', onProctorFsChange);
  }

  function onProctorFocusLoss() {
    if (document.hidden && !proctorState.submitted) {
      proctorState.warnings++;
      const w = document.getElementById('tarikaProctorWarnText') || document.getElementById('tarikaProctorWarn');
      if (w) w.textContent = `Warnings: ${proctorState.warnings} (Tab switch)`;
    }
  }
  function onProctorFsChange() {
    if (!document.fullscreenElement && !proctorState.submitted) {
      proctorState.warnings++;
      const w = document.getElementById('tarikaProctorWarnText') || document.getElementById('tarikaProctorWarn');
      if (w) w.textContent = `Warnings: ${proctorState.warnings} (Exited fullscreen)`;
    }
  }

  async function attachLocalMedia(videoEl, micBarEl, statusEl) {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      if (statusEl) statusEl.textContent = 'Camera/Mic unavailable in this browser.';
      return;
    }
    try {
      const stream = proctorState.stream || await navigator.mediaDevices.getUserMedia({ video: true, audio: true });
      proctorState.stream = stream;
      if (videoEl) videoEl.srcObject = stream;
      if (statusEl) statusEl.textContent = '✅ Camera & Mic ready (100% local)';
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (AudioCtx && micBarEl) {
        if (proctorState.raf) cancelAnimationFrame(proctorState.raf);
        if (!proctorState.audioCtx) proctorState.audioCtx = new AudioCtx();
        const analyser = proctorState.audioCtx.createAnalyser();
        analyser.fftSize = 64;
        proctorState.audioCtx.createMediaStreamSource(stream).connect(analyser);
        const data = new Uint8Array(analyser.frequencyBinCount);
        const tick = () => {
          if (!proctorState.stream) return;
          analyser.getByteFrequencyData(data);
          const avg = data.reduce((a, b) => a + b, 0) / data.length;
          micBarEl.style.width = Math.min(100, Math.round(avg * 1.4)) + '%';
          proctorState.raf = requestAnimationFrame(tick);
        };
        tick();
      }
    } catch (_) {
      if (statusEl) statusEl.textContent = '⚠️ Permission denied (can still continue)';
    }
  }

  window.runTarikaMediaCheck = function() {
    attachLocalMedia(
      document.getElementById('tarikaSetupCam'),
      document.getElementById('tarikaSetupMicBar'),
      document.getElementById('tarikaSetupMediaStatus')
    );
  };

  window.runTarikaSpeedTest = async function() {
    const resEl = document.getElementById('tarikaSpeedResult');
    const stEl = document.getElementById('tarikaSpeedStatus');
    if (resEl) resEl.textContent = '...';
    if (stEl) stEl.textContent = 'Testing...';
    try {
      const t0 = performance.now();
      const r = await fetch('/api/ai/daily-quota?_=' + Date.now(), { cache: 'no-store' });
      const blob = await r.blob();
      const ms = Math.max(1, Math.round(performance.now() - t0));
      const kbps = Math.round(((blob.size * 8) / (ms / 1000)) / 1000);
      if (resEl) resEl.textContent = `${ms} ms`;
      if (stEl) stEl.textContent = `✅ Stable (~${kbps} kbps, ${ms < 400 ? 'Good' : 'Moderate'})`;
    } catch (_) {
      if (resEl) resEl.textContent = 'Offline?';
      if (stEl) stEl.textContent = '⚠️ Could not reach server';
    }
  };

  window.submitTarikaProctor = function() {
    const st = proctorState;
    if (st.submitted) return;
    st.submitted = true;
    stopProctorMedia();
    if (document.fullscreenElement) { try { document.exitFullscreen(); } catch (_) {} }
    let correct = 0;
    const byTopic = {};
    const rowsHtml = st.questions.map((item, i) => {
      const ok = st.answers[i] === Number(item.answer);
      if (ok) correct++;
      const tp = item.topic || 'General';
      byTopic[tp] = byTopic[tp] || { ok: 0, tot: 0 };
      byTopic[tp].tot++;
      if (ok) byTopic[tp].ok++;
      return `<div style="padding:8px 0; border-top:1px solid #1f2937; font-size:12.5px;">
        <strong>Q${i + 1} (${ok ? '✅' : '❌'}):</strong> ${item.q.replace(/</g, '&lt;')}<br>
        <span style="color:#94a3b8;">Ans: ${item.options[Number(item.answer)] || ''} — ${(item.explanation || '').replace(/</g, '&lt;')}</span>
      </div>`;
    }).join('');
    const topicSummary = Object.entries(byTopic).map(([k, v]) => {
      const pct = v.ok / v.tot;
      const badge = pct >= 0.75 ? '🟢 Ready' : (pct >= 0.4 ? '🟡 Revise' : '🔴 Weak');
      return `<span style="padding:4px 10px; border-radius:999px; background:#1e293b; font-size:12px;">${k}: ${badge} (${v.ok}/${v.tot})</span>`;
    }).join(' ');
    const stage = document.getElementById('tarikaProctorStage');
    if (stage) {
      stage.innerHTML = `<div>
        <h2 style="margin:0 0 8px;">📊 Readiness Report: ${correct}/${st.questions.length} (${Math.round((correct / st.questions.length) * 100)}%)</h2>
        <div style="font-size:12.5px; color:#94a3b8; margin-bottom:12px;">Proctor Warnings: ${st.warnings} · Camera/Mic feed stopped &amp; never uploaded.</div>
        <div style="display:flex; flex-wrap:wrap; gap:8px; margin-bottom:14px;">${topicSummary}</div>
        <div style="max-height:46vh; overflow:auto;">${rowsHtml}</div>
      </div>`;
    }
  };

  window.closeTarikaProctor = function() {
    stopProctorMedia();
    if (document.fullscreenElement) { try { document.exitFullscreen(); } catch (_) {} }
    const modal = document.getElementById('tarikaProctorModal');
    if (modal) modal.style.display = 'none';
  };

  window.beginTarikaProctoredExam = function() {
    const modal = document.getElementById('tarikaProctorModal');
    const setup = document.getElementById('tarikaProctorSetup');
    const body = document.getElementById('tarikaProctorBody');
    const submitBtn = document.getElementById('tarikaProctorSubmitBtn');
    if (!modal || !setup || !body) return;
    if (modal.requestFullscreen) { modal.requestFullscreen().catch(() => {}); }
    setup.style.display = 'none';
    body.style.display = 'grid';
    if (submitBtn) submitBtn.style.display = 'inline-block';
    document.addEventListener('visibilitychange', onProctorFocusLoss);
    document.addEventListener('fullscreenchange', onProctorFsChange);
    attachLocalMedia(
      document.getElementById('tarikaProctorCam'),
      document.getElementById('tarikaMicBar'),
      document.getElementById('tarikaCamStatus')
    );
    renderProctorQuestion();
    const tEl = document.getElementById('tarikaProctorTimer');
    proctorState.timer = setInterval(() => {
      if (proctorState.secLeft <= 0) { window.submitTarikaProctor(); return; }
      proctorState.secLeft--;
      const m = String(Math.floor(proctorState.secLeft / 60)).padStart(2, '0');
      const s = String(proctorState.secLeft % 60).padStart(2, '0');
      if (tEl) tEl.textContent = `${m}:${s}`;
    }, 1000);
  };

  function openProctorModal(questions) {
    const modal = document.getElementById('tarikaProctorModal');
    if (!modal) return;
    if (modal.parentElement !== document.body) document.body.appendChild(modal);
    const totalSec = Math.max(300, questions.length * 90);
    proctorState = { questions, answers: {}, idx: 0, warnings: 0, secLeft: totalSec, timer: null, stream: null, audioCtx: null, raf: null, submitted: false };
    modal.style.display = 'flex';
    const setup = document.getElementById('tarikaProctorSetup');
    const body = document.getElementById('tarikaProctorBody');
    const submitBtn = document.getElementById('tarikaProctorSubmitBtn');
    if (setup) setup.style.display = 'flex';
    if (body) body.style.display = 'none';
    if (submitBtn) submitBtn.style.display = 'none';
    const agree = document.getElementById('tarikaAgreeRules');
    const beginBtn = document.getElementById('tarikaBeginExamBtn');
    if (agree) agree.checked = false;
    if (beginBtn) beginBtn.disabled = true;
    const metaEl = document.getElementById('tarikaSetupMeta');
    if (metaEl) metaEl.textContent = `Questions: ${questions.length} · Duration: ${Math.floor(totalSec / 60)}:00`;
    const warnEl = document.getElementById('tarikaProctorWarnText') || document.getElementById('tarikaProctorWarn');
    if (warnEl) warnEl.textContent = 'Warnings: 0';
    const tEl = document.getElementById('tarikaProctorTimer');
    if (tEl) tEl.textContent = `${String(Math.floor(totalSec / 60)).padStart(2, '0')}:00`;
  }

  function friendlyTarikaError(status, data, err) {
    if (err && typeof navigator !== 'undefined' && navigator.onLine === false) {
      return "You're offline. Check your internet and try again.";
    }
    const msg = (data && data.message) ? String(data.message).trim() : '';
    if (data && data.daily_limit_reached) {
      return "You've used today's free AI limit. Add your own key in Settings or upload notes for more.";
    }
    if (status === 401 || status === 403 || /api key|unauthorized/i.test(msg)) {
      if (/locked|unlock|purchase/i.test(msg)) {
        return "This document is locked. Please unlock it on AbhiHub first.";
      }
      return "Tarika couldn't connect right now. Choose a model below and follow the steps to use your own free API key:";
    }
    if (status === 429 || /rate limit|too many|spamming/i.test(msg)) {
      return "Too many messages at once. Wait a few seconds and try again.";
    }
    if (status === 400 && /outside academic|guidelines/i.test(msg)) {
      return "I can only help with studying, notes, and AbhiHub.";
    }
    const modelDown = status === 404 || status >= 500 ||
      /unavailable|overload|capacity|timeout|provider|model|gateway|queue/i.test(msg);
    if (modelDown || !msg) {
      const replies = [
        "I couldn't reach the AI right now. Try again in a moment or pick another model below.",
        "This model isn't responding right now. Try once more or switch models below.",
        "Something went wrong on our side. Please try again in a few seconds."
      ];
      return replies[Math.floor(Math.random() * replies.length)];
    }
    return msg.length > 140 ? "Something went wrong. Please try again." : msg;
  }

  function appendErrorRecovery(defaultMsg, failedPrompt) {
    if (welcomeBox && welcomeBox.parentNode) welcomeBox.remove();
    const wrap = document.createElement('div');
    wrap.className = 'tarika-msg-wrap assistant';
    const bubble = document.createElement('div');
    bubble.className = 'tarika-msg-bubble';

    const p = document.createElement('p');
    p.style.margin = '0 0 8px';
    p.textContent = defaultMsg;
    bubble.appendChild(p);

    const box = document.createElement('div');
    box.style.cssText = 'border:1px solid var(--tarika-border);border-radius:10px;padding:10px;background:var(--tarika-surface);font-size:12px;display:flex;flex-direction:column;gap:8px;';
    box.innerHTML = `
      <div style="font-weight:600;">Switch model or use your own free API key:</div>
      <select class="tarika-err-prov" style="width:100%;padding:6px 8px;border-radius:7px;border:1px solid var(--tarika-border);background:var(--tarika-bg);color:var(--tarika-text);font-size:12px;">
        <option value="gemini">Google Gemini (Free)</option>
        <option value="openrouter">OpenRouter (Free :free models)</option>
        <option value="groq">Groq (Free &amp; Fast)</option>
        <option value="cerebras">Cerebras (Free Tier)</option>
        <option value="mistral">Mistral (Free Tier)</option>
      </select>
      <div class="tarika-err-steps" style="font-size:11.5px;line-height:1.45;padding:7px 9px;border-radius:7px;background:var(--tarika-blue-subtle);"></div>
      <div style="display:flex;gap:6px;">
        <input type="password" class="tarika-err-key" placeholder="Paste your API key here" autocomplete="off" style="flex:1;min-width:0;padding:6px 8px;border-radius:7px;border:1px solid var(--tarika-border);background:var(--tarika-bg);color:var(--tarika-text);font-size:12px;">
        <button type="button" class="tarika-err-save" style="padding:6px 12px;border:0;border-radius:7px;background:var(--tarika-blue);color:#fff;font-weight:600;font-size:12px;cursor:pointer;white-space:nowrap;">Save &amp; Use</button>
      </div>
      <div class="tarika-err-status" style="font-size:11px;display:none;"></div>
    `;
    const provSel = box.querySelector('.tarika-err-prov');
    const stepsEl = box.querySelector('.tarika-err-steps');
    const keyIn = box.querySelector('.tarika-err-key');
    const saveBtn = box.querySelector('.tarika-err-save');
    const stEl = box.querySelector('.tarika-err-status');

    renderKeySteps(stepsEl, provSel.value);
    provSel.addEventListener('change', () => renderKeySteps(stepsEl, provSel.value));

    saveBtn.addEventListener('click', async () => {
      const provider = provSel.value;
      const key = (keyIn.value || '').trim();
      if (!key) { stEl.style.display = 'block'; stEl.style.color = '#dc2626'; stEl.textContent = 'Paste your API key first.'; return; }
      saveBtn.disabled = true;
      stEl.style.display = 'block'; stEl.style.color = 'var(--tarika-text-sec)'; stEl.textContent = 'Verifying key…';
      try {
        const res = await postAiKey({ provider, api_key: key });
        keyIn.value = '';
        await loadAiModels(true);
        const picked = autoSelectModelForProvider(provider, res.models);
        stEl.style.color = '#16a34a';
        stEl.textContent = `Ready with ${picked ? (picked.name || picked.id) : provider}!`;
        if (failedPrompt && inputEl && !isSubmitting) {
          inputEl.value = failedPrompt;
          setTimeout(() => handleSend(), 250);
        }
      } catch (e) {
        stEl.style.color = '#dc2626';
        stEl.textContent = e.message || 'Key check failed.';
      } finally {
        saveBtn.disabled = false;
      }
    });

    bubble.appendChild(box);
    wrap.appendChild(bubble);
    if (messagesEl) {
      messagesEl.appendChild(wrap);
      messagesEl.scrollTop = messagesEl.scrollHeight;
    }
  }

  window.showTarikaSetupGuide = function() {
    if (typeof window.closeTarikaMenus === 'function') window.closeTarikaMenus();
    showView('chat');
    appendErrorRecovery('Pick any free provider below to see its free models, steps to get a free API key, and start chatting:', null);
  };

  window.startTarikaQuiz = async function(level) {
    const count = level === 2 ? 8 : 5;
    const ctx = getActiveDocContext();
    if (!ctx.docId) {
      appendMessage('assistant', "Please open a document or paper first so I can make a quiz from it.");
      return;
    }
    if (typingIndicator) typingIndicator.style.display = 'block';
    appendMessage('user', level === 2 ? `Start Level 2 Proctored Test (${count} Qs)` : `Start Level 1 In-Chat Quiz (${count} Qs)`);
    const prompt = `Generate ${count} exam MCQs from the injected document/subject MATERIAL (mix real PYQs ~50% and new questions ~50%). Return ONLY a compact single-line JSON array with NO newlines or indentation and short 1-sentence explanations: [{"q":"...","options":["...","...","...","..."],"answer":0,"topic":"...","tag":"PYQ or Tarika","marks":2,"explanation":"short Hinglish explanation"}]`;
    try {
      const choice = selectedAiModel();
      let ticket = null;
      if (!choice.provider && window.AbhiHubQueue?.joinAndAcquireTicket) {
        try { ticket = await window.AbhiHubQueue.joinAndAcquireTicket('ai'); } catch (_) { ticket = null; }
      }
      const res = await fetch('/api/ai/assistant', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ticket, message: prompt, doc_id: ctx.docId, doc_title: ctx.docTitle, ...choice })
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.success) {
        appendMessage('assistant', friendlyTarikaError(res.status, data));
        return;
      }
      const questions = parseQuizJson(data.reply || data.answer || '');
      if (!questions || !questions.length) {
        appendMessage('assistant', data.reply || "Couldn't put that quiz together — try once more!");
        return;
      }
      if (level === 2) openProctorModal(questions);
      else renderInChatQuiz(questions);
    } catch (err) {
      appendMessage('assistant', friendlyTarikaError(0, null, err));
    } finally {
      if (typingIndicator) typingIndicator.style.display = 'none';
    }
  };

  // First-time welcome guide (features + BYOK key shortcut)
  (function initTarikaWelcomeGuide() {
    const GUIDE_KEY = 'tarika_welcome_guide_seen';
    const guide = document.getElementById('tarikaFirstRunGuide');
    if (!guide) return;
    try {
      if (localStorage.getItem(GUIDE_KEY) !== '1') guide.hidden = false;
    } catch (_) {
      guide.hidden = false;
    }
    window.dismissTarikaGuide = function(openSettings) {
      guide.hidden = true;
      try { localStorage.setItem(GUIDE_KEY, '1'); } catch (_) {}
      if (openSettings && typeof window.toggleTarikaSettings === 'function') {
        window.toggleTarikaSettings();
      }
    };
  })();

  // PC Drawer Resize (drag left edge, double-click to reset, ArrowLeft/ArrowRight keys)
  (function initTarikaResize() {
    const handle = document.getElementById('tarikaResizeHandle');
    if (!handle || !drawer) return;
    const WIDTH_KEY = 'tarika_drawer_width';
    const MIN_W = 320;
    const maxW = () => Math.max(MIN_W, Math.floor(window.innerWidth * 0.65));
    const clampW = (px) => Math.min(maxW(), Math.max(MIN_W, Math.round(px)));

    function applyWidth(px, save) {
      if (window.innerWidth < 861) return;
      const w = clampW(px);
      document.documentElement.style.setProperty('--tarika-drawer-w', `${w}px`);
      if (save) {
        try { localStorage.setItem(WIDTH_KEY, String(w)); } catch (_) {}
      }
      return w;
    }

    function resetWidth() {
      document.documentElement.style.removeProperty('--tarika-drawer-w');
      try { localStorage.removeItem(WIDTH_KEY); } catch (_) {}
    }

    try {
      const saved = parseInt(localStorage.getItem(WIDTH_KEY) || '', 10);
      if (saved && window.innerWidth >= 861) applyWidth(saved, false);
    } catch (_) {}

    let dragging = false;
    handle.addEventListener('pointerdown', (e) => {
      if (window.innerWidth < 861 || e.button !== 0) return;
      e.preventDefault();
      dragging = true;
      document.body.classList.add('tarika-resizing');
      handle.setPointerCapture?.(e.pointerId);
    });

    handle.addEventListener('pointermove', (e) => {
      if (!dragging) return;
      applyWidth(window.innerWidth - e.clientX, false);
    });

    function stopDrag(e) {
      if (!dragging) return;
      dragging = false;
      document.body.classList.remove('tarika-resizing');
      if (e && typeof e.clientX === 'number') {
        applyWidth(window.innerWidth - e.clientX, true);
      }
    }
    handle.addEventListener('pointerup', stopDrag);
    handle.addEventListener('pointercancel', stopDrag);
    handle.addEventListener('dblclick', resetWidth);
    handle.addEventListener('keydown', (e) => {
      if (window.innerWidth < 861) return;
      if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
        e.preventDefault();
        const cur = drawer.getBoundingClientRect().width;
        applyWidth(cur + (e.key === 'ArrowLeft' ? 24 : -24), true);
      } else if (e.key === 'Home') {
        e.preventDefault();
        resetWidth();
      }
    });
  })();
})();
