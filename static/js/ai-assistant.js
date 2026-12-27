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
  let activeTab = 'ask';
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
    if (modelId) {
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

  // Fetch daily rate limit quota based on notes consumption and uploads
  async function refreshDailyQuota() {
    try {
      const res = await fetch('/api/ai/daily-quota');
      if (!res.ok) return;
      const data = await res.json();
      if (data && data.success && quotaPill) {
        const sTxt = data.streak > 0 ? `🔥 ${data.streak}d · ` : '';
        quotaPill.textContent = `${sTxt}⚡ ${data.remaining}/${data.limit} left`;
        quotaPill.title = data.breakdown || `${data.remaining} queries remaining today`;
      }
    } catch(e) {}
  }

  window.openTarikaDrawer = function(initialPrompt) {
    if (typeof window.closeSearchDrawer === 'function') {
      window.closeSearchDrawer();
    }
    const ctx = getActiveDocContext();
    if (ctx.docId && docBanner && docTitleEl) {
      docTitleEl.textContent = ctx.docTitle || 'Active Document';
      docBanner.style.display = 'flex';
    } else if (docBanner) {
      docBanner.style.display = 'none';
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
      if (inputEl) inputEl.value = initialPrompt;
      setTimeout(handleSend, 150);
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
      window.closeTarikaDrawer();
    }
  });

  window.setTarikaTab = function(mode, btn) {
    activeTab = mode;
    document.querySelectorAll('.tarika-seg-tab').forEach(t => t.classList.remove('active'));
    if (btn) btn.classList.add('active');

    const quizBar = document.getElementById('tarikaQuizBar');
    if (quizBar) quizBar.style.display = mode === 'quiz' ? 'flex' : 'none';

    const promptCards = document.getElementById('tarikaQuickCards');
    if (!promptCards) return;

    if (mode === 'quiz') {
      promptCards.innerHTML = `
        <button type="button" class="tarika-prompt-btn" onclick="window.startTarikaQuiz(1)">
          <span>💬 Level 1: Quick In-Chat Quiz (5 MCQs)</span>
        </button>
        <button type="button" class="tarika-prompt-btn" onclick="window.startTarikaQuiz(2)">
          <span>🎥 Level 2: Fullscreen Proctored Exam (Camera + Mic)</span>
        </button>
      `;
    } else if (mode === 'solve') {
      promptCards.innerHTML = `
        <button type="button" class="tarika-prompt-btn" onclick="window.sendTarikaQuickPrompt('Step-by-step complete solution with all intermediate steps and explanations.')">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="12" y1="5" x2="12" y2="19"></line><line x1="5" y1="12" x2="19" y2="12"></line></svg>
          <span>Step-by-step complete solution with working</span>
        </button>
        <button type="button" class="tarika-prompt-btn" onclick="window.sendTarikaQuickPrompt('Highlight the tricky parts and common pitfalls students face.')">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line></svg>
          <span>Common student mistakes &amp; tricky spots</span>
        </button>
      `;
    } else if (mode === 'summary') {
      promptCards.innerHTML = `
        <button type="button" class="tarika-prompt-btn" onclick="window.sendTarikaQuickPrompt('Summarize key definitions, laws, and formulas into bullet points.')">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"></polygon></svg>
          <span>Key definitions, laws &amp; formula cheat-sheet</span>
        </button>
        <button type="button" class="tarika-prompt-btn" onclick="window.sendTarikaQuickPrompt('What are the high-probability exam questions likely to appear?')">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path></svg>
          <span>High-probability recurring exam questions</span>
        </button>
      `;
    } else {
      promptCards.innerHTML = `
        <button type="button" class="tarika-prompt-btn" onclick="window.sendTarikaQuickPrompt('Explain the key concepts and formulas from this document.')">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><polyline points="12 6 12 12 14 14"></polyline></svg>
          <span>Explain key concepts &amp; formulas</span>
        </button>
        <button type="button" class="tarika-prompt-btn" onclick="window.sendTarikaQuickPrompt('Solve the numerical problems step-by-step with formulas.')">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="12" y1="5" x2="12" y2="19"></line><line x1="5" y1="12" x2="19" y2="12"></line></svg>
          <span>Solve numerical questions step-by-step</span>
        </button>
        <button type="button" class="tarika-prompt-btn" onclick="window.sendTarikaQuickPrompt('Give me a 5-minute revision summary of high-yield exam topics.')">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"></polygon></svg>
          <span>5-minute exam revision summary</span>
        </button>
      `;
    }
  };

  window.startNewTarikaChat = function() {
    currentConversationId = null;
    chatHistory = [];
    if (chatStream) {
      chatStream.innerHTML = '';
      if (welcomeBox) chatStream.appendChild(welcomeBox);
    }
    if (inputEl) inputEl.value = '';
    if (historyPanel) historyPanel.style.display = 'none';
    if (settingsPanel) settingsPanel.style.display = 'none';
    if (chatStream) chatStream.style.display = 'flex';
    if (footerEl) footerEl.style.display = 'flex';
    refreshDailyQuota();
  };

  const settingsPanel = document.getElementById('tarikaSettingsPanel');

  function getSavedAiKeys() {
    try {
      return JSON.parse(localStorage.getItem('tarika_ai_keys') || '{}');
    } catch(e) { return {}; }
  }

  function populateKeyInputs() {
    const keys = getSavedAiKeys();
    if (document.getElementById('tarikaKeyGemini')) document.getElementById('tarikaKeyGemini').value = keys.gemini || '';
    if (document.getElementById('tarikaKeyOpenAI')) document.getElementById('tarikaKeyOpenAI').value = keys.openai || '';
    if (document.getElementById('tarikaKeyAnthropic')) document.getElementById('tarikaKeyAnthropic').value = keys.anthropic || '';
    if (document.getElementById('tarikaKeyGroq')) document.getElementById('tarikaKeyGroq').value = keys.groq || '';
    if (document.getElementById('tarikaKeyOpenRouter')) document.getElementById('tarikaKeyOpenRouter').value = keys.openrouter || '';
  }

  window.saveAllTarikaKeys = function() {
    const keys = {
      gemini: (document.getElementById('tarikaKeyGemini')?.value || '').trim(),
      openai: (document.getElementById('tarikaKeyOpenAI')?.value || '').trim(),
      anthropic: (document.getElementById('tarikaKeyAnthropic')?.value || '').trim(),
      groq: (document.getElementById('tarikaKeyGroq')?.value || '').trim(),
      openrouter: (document.getElementById('tarikaKeyOpenRouter')?.value || '').trim()
    };
    localStorage.setItem('tarika_ai_keys', JSON.stringify(keys));
    const statusEl = document.getElementById('tarikaSettingsStatus');
    if (statusEl) {
      statusEl.style.display = 'block';
      statusEl.style.background = 'rgba(5, 150, 105, 0.1)';
      statusEl.style.color = '#059669';
      statusEl.textContent = '✓ All AI keys saved successfully!';
      setTimeout(() => { statusEl.style.display = 'none'; }, 3000);
    }
    for (const [p, k] of Object.entries(keys)) {
      if (k) {
        fetch('/api/ai/key', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({ provider: p, api_key: k })
        }).catch(() => {});
      }
    }
  };

  window.toggleTarikaSettings = function() {
    if (!settingsPanel) return;
    const isShowing = settingsPanel.style.display === 'block';
    if (isShowing) {
      settingsPanel.style.display = 'none';
      if (chatStream) chatStream.style.display = 'flex';
      if (footerEl) footerEl.style.display = 'flex';
    } else {
      populateKeyInputs();
      if (historyPanel) historyPanel.style.display = 'none';
      if (chatStream) chatStream.style.display = 'none';
      if (footerEl) footerEl.style.display = 'none';
      settingsPanel.style.display = 'block';
    }
  };

  window.onTarikaModelChange = function(newModel) {
    localStorage.setItem('tarika_preferred_model', newModel);
    const tag = document.getElementById('tarikaModelTag');
    if (tag) {
      const sel = document.getElementById('tarikaModelSelector');
      const text = sel ? sel.options[sel.selectedIndex]?.text : newModel;
      tag.textContent = text || newModel;
    }
  };

  window.toggleTarikaHistory = async function() {
    const isHistoryOpen = historyPanel && historyPanel.style.display !== 'none';
    if (isHistoryOpen) {
      historyPanel.style.display = 'none';
      if (chatStream) chatStream.style.display = 'flex';
      if (footerEl) footerEl.style.display = 'flex';
      return;
    }
    if (settingsPanel) settingsPanel.style.display = 'none';
    if (chatStream) chatStream.style.display = 'none';
    if (footerEl) footerEl.style.display = 'none';
    historyPanel.style.display = 'block';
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
      if (historyPanel) historyPanel.style.display = 'none';
      if (chatStream) chatStream.style.display = 'flex';
      if (footerEl) footerEl.style.display = 'flex';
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
      const m = rawLine.trim().match(/^(?:\(([a-dA-D1-4])\)|([a-dA-D1-4])[).])\s+(.+)$/);
      if (!m) continue;
      const key = (m[1] || m[2]).toLowerCase();
      if (seen.has(key)) continue;
      seen.add(key);
      const body = m[3].trim();
      const shortBody = body.split(/\s+[—–-]\s+|\s*:\s*/)[0].trim();
      const label = shortBody.length > 36 ? shortBody.slice(0, 35) + '…' : shortBody;
      opts.push({ key, label, sendText: `(${key}) ${shortBody}` });
    }
    return opts.length >= 2 && opts.length <= 5 ? opts : [];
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
      bubble.textContent = text;
    } else {
      bubble.innerHTML = renderSimpleMarkdown(text);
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
    chatStream.scrollTop = chatStream.scrollHeight;
  }

  function renderSimpleMarkdown(raw) {
    let out = String(raw || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;');

    // Bold
    out = out.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
    // Italic
    out = out.replace(/\*(.*?)\*/g, '<em>$1</em>');
    // Inline code
    out = out.replace(/`([^`]+)`/g, '<code>$1</code>');
    // Line breaks
    out = out.replace(/\n\n/g, '<br><br>').replace(/\n/g, '<br>');
    return out;
  }

  async function handleSend() {
    if (isSubmitting) return;
    const text = (inputEl.value || '').trim();
    if (!text) return;

    inputEl.value = '';
    appendMessage('user', text);
    chatHistory.push({ role: 'user', content: text });

    isSubmitting = true;
    if (sendBtn) sendBtn.disabled = true;
    if (typingIndicator) typingIndicator.style.display = 'block';
    chatStream.scrollTop = chatStream.scrollHeight;

    const ctx = getActiveDocContext();

    const selectedModel = (document.getElementById('tarikaModelSelector')?.value) || localStorage.getItem('tarika_preferred_model') || 'mercury-3';
    const userKeys = getSavedAiKeys();
    const hasByok = Object.values(userKeys || {}).some(v => String(v || '').trim().length > 0);

    let queueTicket = null;
    if (!hasByok && window.AbhiHubQueue && window.AbhiHubQueue.joinAndAcquireTicket) {
      try {
        queueTicket = await window.AbhiHubQueue.joinAndAcquireTicket('ai');
      } catch(qErr) {
        appendMessage('assistant', qErr.message || "Queue wait interrupted.");
        isSubmitting = false;
        if (sendBtn) sendBtn.disabled = false;
        if (typingIndicator) typingIndicator.style.display = 'none';
        return;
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
          model: selectedModel,
          api_keys: userKeys,
          ticket: queueTicket,
          conversation_id: currentConversationId
        })
      });

      const data = await res.json();

      if (!res.ok || !data.success) {
        const errorMsg = data.message || "I'm having trouble connecting right now. Please try again!";
        appendMessage('assistant', errorMsg);
        if (data.daily_limit_reached && quotaPill) {
          quotaPill.textContent = `⚡ 0/${data.limit} left`;
        }
      } else {
        if (data.conversation_id) {
          currentConversationId = data.conversation_id;
        }
        const reply = data.reply || data.answer || "Here's what I found!";
        appendMessage('assistant', reply);
        chatHistory.push({ role: 'assistant', content: reply });

        if (data.daily_usage && quotaPill) {
          const sTxt = data.daily_usage.streak > 0 ? `🔥 ${data.daily_usage.streak}d · ` : '';
          quotaPill.textContent = `${sTxt}⚡ ${data.daily_usage.remaining}/${data.daily_usage.limit} left`;
        }
      }
    } catch(err) {
      appendMessage('assistant', "Network connection error. Please verify your internet and try again.");
    } finally {
      isSubmitting = false;
      if (sendBtn) sendBtn.disabled = false;
      if (typingIndicator) typingIndicator.style.display = 'none';
      chatStream.scrollTop = chatStream.scrollHeight;
    }
  }

  if (sendBtn) {
    sendBtn.addEventListener('click', handleSend);
  }

  if (inputEl) {
    inputEl.addEventListener('keydown', function(e) {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        handleSend();
      }
    });
  }

  // Restore preferred model on initialization
  const savedModel = localStorage.getItem('tarika_preferred_model');
  if (savedModel && document.getElementById('tarikaModelSelector')) {
    document.getElementById('tarikaModelSelector').value = savedModel;
    window.onTarikaModelChange(savedModel);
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
      const w = document.getElementById('tarikaProctorWarn');
      if (w) w.textContent = `⚠️ Warnings: ${proctorState.warnings} (Tab switch)`;
    }
  }
  function onProctorFsChange() {
    if (!document.fullscreenElement && !proctorState.submitted) {
      proctorState.warnings++;
      const w = document.getElementById('tarikaProctorWarn');
      if (w) w.textContent = `⚠️ Warnings: ${proctorState.warnings} (Exited fullscreen)`;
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
    const warnEl = document.getElementById('tarikaProctorWarn');
    if (warnEl) warnEl.textContent = '⚠️ Warnings: 0';
    const tEl = document.getElementById('tarikaProctorTimer');
    if (tEl) tEl.textContent = `${String(Math.floor(totalSec / 60)).padStart(2, '0')}:00`;
  }

  window.startTarikaQuiz = async function(level) {
    const count = level === 2 ? 8 : 5;
    const ctx = getActiveDocContext();
    const selectedModel = (document.getElementById('tarikaModelSelector')?.value) || localStorage.getItem('tarika_preferred_model') || 'mercury-3';
    if (typingIndicator) typingIndicator.style.display = 'block';
    appendMessage('user', level === 2 ? `Start Level 2 Proctored Test (${count} Qs)` : `Start Level 1 In-Chat Quiz (${count} Qs)`);
    const prompt = `Generate ${count} exam MCQs from the injected document/subject MATERIAL (mix real PYQs ~50% and new questions ~50%). Return ONLY a compact single-line JSON array with NO newlines or indentation and short 1-sentence explanations: [{"q":"...","options":["...","...","...","..."],"answer":0,"topic":"...","tag":"PYQ or Tarika","marks":2,"explanation":"short Hinglish explanation"}]`;
    try {
      const res = await fetch('/api/ai/assistant', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: prompt, doc_id: ctx.docId, doc_title: ctx.docTitle, model: selectedModel, api_keys: getSavedAiKeys() })
      });
      const data = await res.json();
      if (!res.ok || !data.success) {
        appendMessage('assistant', data.message || 'Quiz questions generate nahi ho paaye, ek baar phir try karo!');
        return;
      }
      const questions = parseQuizJson(data.reply || data.answer || '');
      if (!questions || !questions.length) {
        appendMessage('assistant', data.reply || 'Quiz questions generate nahi ho paaye, ek baar phir try karo!');
        return;
      }
      if (level === 2) openProctorModal(questions);
      else renderInChatQuiz(questions);
    } catch (_) {
      appendMessage('assistant', 'Network error while generating quiz. Please try again.');
    } finally {
      if (typingIndicator) typingIndicator.style.display = 'none';
    }
  };
})();
