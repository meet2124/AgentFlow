/**
 * AgentFlow — app.js
 * ==================
 * Production-quality frontend state management.
 *
 * Architecture:
 *   State  → Single source of truth (AppState object)
 *   Events → All DOM events registered once at the bottom
 *   API    → All fetch calls isolated in the Api module
 *   UI     → All DOM mutations in the UI module
 *
 * The frontend knows nothing about ChromaDB, LangChain,
 * or Ollama. It communicates only via the HTTP API.
 */

'use strict';

// ════════════════════════════════════════════════════════
// 1. CONFIGURATION
// ════════════════════════════════════════════════════════
const CONFIG = {
  API_BASE:      '',          // Empty = same origin (served by FastAPI)
  MAX_RETRIES:   0,
  HEALTH_INTERVAL_MS: 15000,
};

// ════════════════════════════════════════════════════════
// 2. APPLICATION STATE
// ════════════════════════════════════════════════════════
const AppState = {
  selectedFile:    null,
  isUploading:     false,
  isChatPending:   false,
  chatHistory:     [],       // { role, content, timestamp }[]
  indexedDocs:     [],       // { name, chunks }[]
  ollamaOnline:    false,
};

// ════════════════════════════════════════════════════════
// 3. DOM REFERENCES (grabbed once)
// ════════════════════════════════════════════════════════
const DOM = {
  chatBox:       () => document.getElementById('chat-box'),
  userInput:     () => document.getElementById('user-input'),
  sendBtn:       () => document.getElementById('send-btn'),
  pdfInput:      () => document.getElementById('pdf-input'),
  mobilePdfInput:() => document.getElementById('mobile-pdf-input'),
  dropZone:      () => document.getElementById('drop-zone'),
  dropLabel:     () => document.getElementById('drop-label'),
  dropIcon:      () => document.getElementById('drop-icon'),
  processBtn:    () => document.getElementById('process-btn'),
  processBtnLbl: () => document.getElementById('process-btn-label'),
  docsList:      () => document.getElementById('docs-list'),
  docsSection:   () => document.getElementById('docs-section'),
  toastContainer:() => document.getElementById('toast-container'),
  ollamaDot:     () => document.getElementById('ollama-dot'),
  ollamaStatus:  () => document.getElementById('ollama-status'),
};

// ════════════════════════════════════════════════════════
// 4. API MODULE  (all fetch calls live here)
// ════════════════════════════════════════════════════════
const Api = {
  async checkHealth() {
    const res = await fetch(`${CONFIG.API_BASE}/api/health`);
    if (!res.ok) throw new Error('Health check failed');
    return res.json();
  },

  async uploadPdf(file) {
    const form = new FormData();
    form.append('file', file);
    const res = await fetch(`${CONFIG.API_BASE}/api/upload`, {
      method: 'POST',
      body: form,
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Upload failed.' }));
      throw new Error(err.detail || 'Upload failed.');
    }
    return res.json();
  },

  async sendMessage(text) {
    const res = await fetch(`${CONFIG.API_BASE}/api/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ user_text: text }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Chat error.' }));
      throw new Error(err.detail || 'Server error.');
    }
    return res.json();   // { reply, sources }
  },

  async clearHistory() {
    await fetch(`${CONFIG.API_BASE}/api/history`, { method: 'DELETE' });
  },
};

// ════════════════════════════════════════════════════════
// 5. TOAST NOTIFICATIONS
// ════════════════════════════════════════════════════════
function showToast(message, type = 'success', duration = 4500) {
  const configs = {
    success: { bg: 'bg-emerald-600/90',  icon: 'fa-circle-check'      },
    error:   { bg: 'bg-red-600/90',      icon: 'fa-circle-exclamation' },
    info:    { bg: 'bg-brand-600/90',    icon: 'fa-info-circle'        },
    warning: { bg: 'bg-amber-600/90',    icon: 'fa-triangle-exclamation'},
  };
  const { bg, icon } = configs[type] || configs.info;

  const toast = document.createElement('div');
  toast.className = [
    'toast-enter pointer-events-auto flex items-start gap-3 max-w-xs w-full',
    bg,
    'backdrop-blur-sm text-white px-4 py-3 rounded-2xl shadow-xl border border-white/10 text-sm font-medium',
  ].join(' ');
  toast.innerHTML = `
    <i class="fa-solid ${icon} mt-0.5 shrink-0 text-white/90"></i>
    <span class="leading-snug">${message}</span>
  `;
  DOM.toastContainer().appendChild(toast);

  setTimeout(() => {
    toast.classList.replace('toast-enter', 'toast-leave');
    toast.addEventListener('animationend', () => toast.remove(), { once: true });
  }, duration);
}

// ════════════════════════════════════════════════════════
// 6. HEALTH MONITOR
// ════════════════════════════════════════════════════════
async function checkHealth() {
  try {
    const data = await Api.checkHealth();
    const online = data.ollama === 'online';
    AppState.ollamaOnline = online;
    DOM.ollamaDot().className = `w-2 h-2 rounded-full ${online ? 'bg-emerald-500 animate-pulse' : 'bg-red-500'}`;
    DOM.ollamaStatus().textContent = online
      ? `${data.model} · ready`
      : 'Ollama offline';
  } catch {
    DOM.ollamaDot().className = 'w-2 h-2 rounded-full bg-red-500';
    DOM.ollamaStatus().textContent = 'API unreachable';
  }
}

// ════════════════════════════════════════════════════════
// 7. FILE UPLOAD LOGIC
// ════════════════════════════════════════════════════════
function handleFileSelect(file) {
  if (!file) return;
  if (file.type !== 'application/pdf') {
    showToast('Only PDF files are accepted.', 'error');
    return;
  }
  const MAX_MB = 50;
  if (file.size > MAX_MB * 1024 * 1024) {
    showToast(`File too large. Max ${MAX_MB} MB.`, 'error');
    return;
  }
  AppState.selectedFile = file;
  DOM.dropLabel().textContent = file.name;
  DOM.dropLabel().classList.add('text-brand-400');
  DOM.dropIcon().className = 'fa-solid fa-file-pdf text-brand-400 text-lg';
  DOM.processBtn().classList.remove('hidden');
  showToast(`"${file.name}" selected — click Process Document.`, 'info');
}

async function processUpload() {
  if (!AppState.selectedFile || AppState.isUploading) return;
  AppState.isUploading = true;

  const btn = DOM.processBtn();
  btn.classList.add('btn-uploading');
  btn.disabled = true;
  DOM.processBtnLbl().textContent = 'Processing…';
  btn.querySelector('i').className = 'fa-solid fa-spinner fa-spin';

  try {
    const data = await Api.uploadPdf(AppState.selectedFile);
    showToast(`✅ "${data.filename}" indexed into ${data.chunks} memory chunks!`, 'success', 6000);

    // Update sidebar doc list
    AppState.indexedDocs.push({ name: data.filename, chunks: data.chunks });
    renderDocsList();

    // Reset upload area
    resetDropZone();

    // Inject a system message into chat
    appendSystemMessage(`📄 Document **"${data.filename}"** is ready. Ask me anything about it!`);

  } catch (err) {
    showToast(err.message || 'Upload failed. Is the server running?', 'error');
  } finally {
    AppState.isUploading   = false;
    AppState.selectedFile  = null;
    btn.classList.remove('btn-uploading');
    btn.disabled = false;
    DOM.processBtnLbl().textContent = 'Process Document';
    btn.querySelector('i').className = 'fa-solid fa-microchip';
    DOM.pdfInput().value = '';
    if (DOM.mobilePdfInput()) DOM.mobilePdfInput().value = '';
  }
}

function resetDropZone() {
  DOM.dropLabel().textContent = 'Upload a PDF';
  DOM.dropLabel().classList.remove('text-brand-400');
  DOM.dropIcon().className = 'fa-solid fa-file-arrow-up text-slate-500 group-hover:text-brand-400 text-lg transition-colors duration-300';
  DOM.processBtn().classList.add('hidden');
}

function renderDocsList() {
  const list   = DOM.docsList();
  const section = DOM.docsSection();
  section.classList.remove('hidden');
  list.innerHTML = '';
  AppState.indexedDocs.forEach(doc => {
    const li = document.createElement('li');
    li.className = 'doc-chip';
    li.innerHTML = `<i class="fa-solid fa-file-pdf"></i><span class="truncate">${doc.name}</span><span class="ml-auto text-slate-600 shrink-0">${doc.chunks}c</span>`;
    list.appendChild(li);
  });
}

// ── Drag & Drop handlers ─────────────────────────────────────────
function handleDragOver(e) {
  e.preventDefault();
  DOM.dropZone().classList.add('drag-over');
}
function handleDragLeave(e) {
  if (!DOM.dropZone().contains(e.relatedTarget)) {
    DOM.dropZone().classList.remove('drag-over');
  }
}
function handleDrop(e) {
  e.preventDefault();
  DOM.dropZone().classList.remove('drag-over');
  const file = e.dataTransfer?.files?.[0];
  if (file) handleFileSelect(file);
}

// ════════════════════════════════════════════════════════
// 8. CHAT UI
// ════════════════════════════════════════════════════════
marked.setOptions({ breaks: true, gfm: true });

function scrollToBottom(smooth = true) {
  const box = DOM.chatBox();
  box.scrollTo({ top: box.scrollHeight, behavior: smooth ? 'smooth' : 'instant' });
}

function appendSystemMessage(mdText) {
  const box = DOM.chatBox();
  const div = document.createElement('div');
  div.className = 'flex justify-center msg-enter';
  div.innerHTML = `
    <div class="text-xs px-4 py-2 rounded-full bg-white/[0.04] text-slate-500 border border-white/[0.06] ai-prose">
      ${marked.parse(mdText)}
    </div>`;
  box.appendChild(div);
  scrollToBottom();
}

function appendUserMessage(text) {
  const box = DOM.chatBox();
  const safe = text.replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/\n/g, '<br>');
  const div = document.createElement('div');
  div.className = 'flex justify-end gap-3 msg-enter';
  div.innerHTML = `
    <div class="max-w-[78%] bg-brand-600/80 text-white rounded-2xl rounded-tr-sm px-5 py-3 text-sm leading-relaxed shadow-lg shadow-brand-700/20 border border-brand-500/30">
      ${safe}
    </div>
    <div class="w-8 h-8 rounded-full bg-white/5 border border-white/[0.06] flex items-center justify-center shrink-0 mt-0.5">
      <i class="fa-solid fa-user text-xs text-slate-400"></i>
    </div>`;
  box.appendChild(div);
  scrollToBottom();
}

function createTypingIndicator() {
  const id  = `typing-${Date.now()}`;
  const div = document.createElement('div');
  div.id = id;
  div.className = 'flex items-start gap-3 msg-enter';
  div.innerHTML = `
    <div class="w-8 h-8 rounded-full bg-brand-600/20 border border-brand-500/20 flex items-center justify-center shrink-0 mt-0.5">
      <i class="fa-solid fa-bolt text-xs text-brand-400"></i>
    </div>
    <div class="bg-[#1a1a24] border border-white/[0.06] rounded-2xl rounded-tl-sm px-5 py-3.5 flex items-center gap-1.5 shadow-lg">
      <div class="w-1.5 h-1.5 rounded-full bg-brand-400 typing-dot"></div>
      <div class="w-1.5 h-1.5 rounded-full bg-brand-400 typing-dot"></div>
      <div class="w-1.5 h-1.5 rounded-full bg-brand-400 typing-dot"></div>
    </div>`;
  DOM.chatBox().appendChild(div);
  scrollToBottom();
  return id;
}

function appendAiMessage(text, sources = []) {
  const box = DOM.chatBox();
  const parsed = marked.parse(text);

  // Build source chips HTML
  let sourcesHtml = '';
  if (sources.length > 0) {
    const chips = sources
      .map((s, i) => `<span class="source-chip" title="${s.replace(/"/g,'&quot;')}">
        <i class="fa-solid fa-quote-left text-[8px]"></i> Chunk ${i + 1}
      </span>`)
      .join('');
    sourcesHtml = `<div class="mt-2.5 flex flex-wrap gap-1.5">${chips}</div>`;
  }

  const div = document.createElement('div');
  div.className = 'flex items-start gap-3 msg-enter';
  div.innerHTML = `
    <div class="w-8 h-8 rounded-full bg-brand-600/20 border border-brand-500/20 flex items-center justify-center shrink-0 mt-0.5">
      <i class="fa-solid fa-bolt text-xs text-brand-400"></i>
    </div>
    <div class="max-w-[78%] bg-[#1a1a24] border border-white/[0.06] rounded-2xl rounded-tl-sm px-5 py-4 text-sm text-slate-300 shadow-lg ai-prose">
      ${parsed}
      ${sourcesHtml}
    </div>`;
  box.appendChild(div);
  scrollToBottom();
}

function appendWelcomeMessage() {
  const box = DOM.chatBox();
  const div = document.createElement('div');
  div.className = 'flex items-start gap-3 msg-enter max-w-xl';
  div.innerHTML = `
    <div class="w-8 h-8 rounded-full bg-brand-600/20 border border-brand-500/20 flex items-center justify-center shrink-0 mt-0.5">
      <i class="fa-solid fa-bolt text-xs text-brand-400"></i>
    </div>
    <div class="bg-[#1a1a24] border border-white/[0.06] rounded-2xl rounded-tl-sm px-5 py-4 shadow-lg">
      <p class="text-sm font-bold text-white mb-1">Welcome to AgentFlow 👋</p>
      <p class="text-sm text-slate-400 leading-relaxed">
        I'm your private, locally-hosted AI assistant. Upload a PDF using the sidebar,
        and I'll answer questions based only on its content — nothing leaves your machine.
      </p>
      <div class="mt-3 flex flex-wrap gap-2">
        <span class="text-[10px] px-2.5 py-1 rounded-full bg-brand-600/15 text-brand-400 border border-brand-500/20 font-medium">🔒 100% Local</span>
        <span class="text-[10px] px-2.5 py-1 rounded-full bg-brand-600/15 text-brand-400 border border-brand-500/20 font-medium">⚡ Powered by Ollama</span>
        <span class="text-[10px] px-2.5 py-1 rounded-full bg-brand-600/15 text-brand-400 border border-brand-500/20 font-medium">🔍 ChromaDB RAG</span>
      </div>
    </div>`;
  box.appendChild(div);
}

// ════════════════════════════════════════════════════════
// 9. SEND MESSAGE FLOW
// ════════════════════════════════════════════════════════
async function sendMessage() {
  const input = DOM.userInput();
  const text  = input.value.trim();
  if (!text || AppState.isChatPending) return;

  AppState.isChatPending = true;
  AppState.chatHistory.push({ role: 'user', content: text });

  // Snapshot and clear input
  input.value = '';
  input.style.height = 'auto';

  // Disable controls
  DOM.sendBtn().disabled  = true;
  DOM.sendBtn().innerHTML = '<i class="fa-solid fa-spinner fa-spin text-sm"></i>';
  input.disabled          = true;

  appendUserMessage(text);
  const typingId = createTypingIndicator();

  try {
    const data    = await Api.sendMessage(text);
    const typing  = document.getElementById(typingId);
    if (typing) typing.remove();

    AppState.chatHistory.push({ role: 'assistant', content: data.reply });
    appendAiMessage(data.reply, data.sources || []);

  } catch (err) {
    const typing = document.getElementById(typingId);
    if (typing) typing.remove();

    const msg = err.message?.includes('504') || err.message?.includes('timed out')
      ? '⏱ Ollama is taking too long. Make sure the model is loaded and try again.'
      : err.message?.includes('503')
        ? '🔌 Cannot reach Ollama. Run `ollama serve` and try again.'
        : `❌ ${err.message || 'Something went wrong.'}`;

    showToast(msg, 'error', 7000);
    appendSystemMessage(msg);
  } finally {
    AppState.isChatPending = false;
    DOM.sendBtn().disabled  = false;
    DOM.sendBtn().innerHTML = '<i class="fa-solid fa-paper-plane text-sm"></i>';
    input.disabled          = false;
    input.focus();
  }
}

// ════════════════════════════════════════════════════════
// 10. CLEAR HISTORY
// ════════════════════════════════════════════════════════
async function clearHistory() {
  if (!confirm('Clear all chat history? This cannot be undone.')) return;
  try {
    await Api.clearHistory();
    AppState.chatHistory = [];
    DOM.chatBox().innerHTML = '';
    appendWelcomeMessage();
    showToast('Chat history cleared.', 'info');
  } catch {
    showToast('Failed to clear history.', 'error');
  }
}

// ════════════════════════════════════════════════════════
// 11. EVENT BINDINGS
// ════════════════════════════════════════════════════════
function bindEvents() {
  // Send button
  DOM.sendBtn().addEventListener('click', sendMessage);

  // Keyboard: Enter to send, Shift+Enter for newline
  DOM.userInput().addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  });

  // Auto-resize textarea
  DOM.userInput().addEventListener('input', function () {
    this.style.height = 'auto';
    this.style.height = `${Math.min(this.scrollHeight, 144)}px`;
  });

  // Sidebar file input
  DOM.pdfInput().addEventListener('change', e => handleFileSelect(e.target.files[0]));

  // Mobile file input (auto-process immediately)
  DOM.mobilePdfInput()?.addEventListener('change', e => {
    const file = e.target.files[0];
    if (file) {
      AppState.selectedFile = file;
      processUpload();
    }
  });

  // Process button
  DOM.processBtn().addEventListener('click', processUpload);

  // Drop zone click → open file picker
  DOM.dropZone().addEventListener('click', e => {
    if (e.target.closest('span[onclick]')) return; // handled by onclick
    DOM.pdfInput().click();
  });
}

// ════════════════════════════════════════════════════════
// 12. INITIALISE
// ════════════════════════════════════════════════════════
(async function init() {
  appendWelcomeMessage();
  bindEvents();
  await checkHealth();
  setInterval(checkHealth, CONFIG.HEALTH_INTERVAL_MS);
})();
