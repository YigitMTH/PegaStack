const CATEGORIES = [
  { key: "All", label: "Tümü" },
  { key: "Images", label: "Görseller" },
  { key: "Archives", label: "Arşivler" },
  { key: "Documents", label: "Belgeler" },
  { key: "Code", label: "Kod" },
  { key: "Videos", label: "Videolar" },
  { key: "Audio", label: "Ses" },
  { key: "Installers", label: "Kurulumlar" },
  { key: "Downloading", label: "İndirilenler" },
  { key: "Other", label: "Diğer" },
];

const VALID_VIEWS = ["details", "compact", "tiles", "grid-md", "grid-lg"];

const state = {
  sortBy: localStorage.getItem("pegastack_sort_by") || "modified",
  reverse: localStorage.getItem("pegastack_sort_rev") !== "false",
  viewMode: VALID_VIEWS.includes(localStorage.getItem("pegastack_view"))
    ? localStorage.getItem("pegastack_view")
    : "details",
  category: "All",
  searchQuery: "",
  openStacks: new Set(),
  lastStacks: [],
  currentPreviewFile: null,
  chatOpen: false,
  chatAutoClear: localStorage.getItem("pegastack_chat_autoclear") === "true",
  // === LLM SERVER SWITCH SLOT STATE ===
  llmEnabled: localStorage.getItem("pegastack_llm_enabled") === "true",
  llmBaseUrl: localStorage.getItem("pegastack_llm_url") || "http://127.0.0.1:1234/v1",
  llmModel: localStorage.getItem("pegastack_llm_model") || "",
};

const thumbCache = new Map();
let searchTimer = null;
let toastTimer = null;
let thumbObserver = null;

const el = {
  folderPath: document.getElementById("folderPath"),
  topSearch: document.getElementById("topSearch"),
  clearSearchBtn: document.getElementById("clearSearchBtn"),
  importBtn: document.getElementById("importBtn"),
  folderBtn: document.getElementById("folderBtn"),
  refreshBtn: document.getElementById("refreshBtn"),
  categoryList: document.getElementById("categoryList"),
  statTotalFiles: document.getElementById("statTotalFiles"),
  statStacks: document.getElementById("statStacks"),
  statTotalSize: document.getElementById("statTotalSize"),
  resultMeta: document.getElementById("resultMeta"),
  viewSwitcher: document.getElementById("viewSwitcher"),
  sortPreset: document.getElementById("sortPreset"),
  sortDirBtn: document.getElementById("sortDirBtn"),
  tableHead: document.getElementById("tableHead"),
  fileList: document.getElementById("fileList"),
  chatFab: document.getElementById("chatFab"),
  chatDrawer: document.getElementById("chatDrawer"),
  chatEngineStatus: document.getElementById("chatEngineStatus"),
  chatMessages: document.getElementById("chatMessages"),
  chatChips: document.getElementById("chatChips"),
  chatForm: document.getElementById("chatForm"),
  chatInput: document.getElementById("chatInput"),
  chatAutoClearBtn: document.getElementById("chatAutoClearBtn"),
  chatClearBtn: document.getElementById("chatClearBtn"),
  chatCloseBtn: document.getElementById("chatCloseBtn"),
  llmSwitchBtn: document.getElementById("llmSwitchBtn"),
  llmSwitchText: document.getElementById("llmSwitchText"),
  llmConfigToggleBtn: document.getElementById("llmConfigToggleBtn"),
  llmConfigPanel: document.getElementById("llmConfigPanel"),
  llmBaseUrl: document.getElementById("llmBaseUrl"),
  llmModel: document.getElementById("llmModel"),
  previewModal: document.getElementById("previewModal"),
  modalBackdrop: document.getElementById("modalBackdrop"),
  previewTitle: document.getElementById("previewTitle"),
  previewMeta: document.getElementById("previewMeta"),
  previewImg: document.getElementById("previewImg"),
  previewOpenBtn: document.getElementById("previewOpenBtn"),
  previewRevealBtn: document.getElementById("previewRevealBtn"),
  previewDeleteBtn: document.getElementById("previewDeleteBtn"),
  previewCloseBtn: document.getElementById("previewCloseBtn"),
  toast: document.getElementById("toast"),
};

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function showToast(msg) {
  el.toast.textContent = msg;
  el.toast.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.toast.classList.add("hidden"), 2600);
}

function getApi() {
  return window.pywebview && window.pywebview.api ? window.pywebview.api : null;
}

function isTableView() {
  return state.viewMode === "details" || state.viewMode === "compact";
}

function syncControlsUI() {
  el.sortPreset.value = state.sortBy;
  el.sortDirBtn.textContent = state.reverse ? "↓ Azalan" : "↑ Artan";

  el.viewSwitcher.querySelectorAll("[data-view]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === state.viewMode);
  });

  el.tableHead.classList.toggle("hidden", !isTableView());
  el.fileList.dataset.view = state.viewMode;

  el.tableHead.querySelectorAll(".col-sort").forEach((btn) => {
    const active = btn.dataset.sort === state.sortBy;
    btn.classList.toggle("active", active);
    const arrow = btn.querySelector(".sort-arrow");
    if (arrow) arrow.textContent = active ? (state.reverse ? "▼" : "▲") : "";
  });
}

function syncChatControlsUI() {
  el.chatAutoClearBtn.classList.toggle("active", state.chatAutoClear);
  el.chatAutoClearBtn.setAttribute("aria-pressed", String(state.chatAutoClear));

  el.llmSwitchBtn.classList.toggle("active", state.llmEnabled);
  el.llmSwitchText.textContent = state.llmEnabled ? "ONNX + LLM" : "ONNX CPU";
  el.llmBaseUrl.value = state.llmBaseUrl;
  el.llmModel.value = state.llmModel;
}

async function refreshAiStatus() {
  const api = getApi();
  if (!api || !api.get_ai_status) return;
  try {
    const st = await api.get_ai_status();
    if (!st.fastembed_installed) {
      el.chatEngineStatus.textContent = "Yedek Mod (fastembed kurulu değil)";
    } else if (st.indexed_count > 0) {
      el.chatEngineStatus.textContent = `ONNX CPU • ${st.indexed_count} indeksli`;
    } else {
      el.chatEngineStatus.textContent = "ONNX CPU • İlk sorguda indekslenir";
    }
  } catch {
    el.chatEngineStatus.textContent = "ONNX CPU";
  }
}

function setViewMode(mode) {
  if (!VALID_VIEWS.includes(mode) || state.viewMode === mode) return;
  state.viewMode = mode;
  localStorage.setItem("pegastack_view", mode);
  syncControlsUI();
  renderList(state.lastStacks);
}

function setSort(sortBy, toggleIfSame = false) {
  if (toggleIfSame && state.sortBy === sortBy) {
    state.reverse = !state.reverse;
  } else {
    state.sortBy = sortBy;
    state.reverse = !(sortBy === "name" || sortBy === "type");
  }
  localStorage.setItem("pegastack_sort_by", state.sortBy);
  localStorage.setItem("pegastack_sort_rev", String(state.reverse));
  syncControlsUI();
  loadState(false);
}

async function loadState(forceRefresh = false) {
  const api = getApi();
  if (!api) return;

  const data = await api.get_state(
    state.sortBy,
    state.reverse,
    state.category,
    state.searchQuery,
    forceRefresh
  );

  el.folderPath.textContent = data.target_dir;
  el.folderPath.title = data.target_dir;
  el.statTotalFiles.textContent = data.total_files;
  el.statStacks.textContent = data.stack_groups;
  el.statTotalSize.textContent = data.total_size_human;
  el.resultMeta.textContent = `${data.visible_rows} öğe gösteriliyor (${data.stack_groups} versiyon grubu)`;

  state.lastStacks = data.stacks || [];
  renderCategories(data.category_counts || {});
  renderList(state.lastStacks);
}

function renderCategories(counts) {
  el.categoryList.innerHTML = CATEGORIES.map((cat) => {
    const count = counts[cat.key] || 0;
    const activeClass = state.category === cat.key ? "active" : "";
    return `
      <button class="cat-item ${activeClass}" data-cat="${cat.key}">
        <span>${cat.label}</span>
        <span class="cat-count">${count}</span>
      </button>
    `;
  }).join("");
}

function shortExtLabel(ext) {
  return (ext || "FILE").replace(".", "").slice(0, 5).toUpperCase();
}

function thumbCacheKey(file) {
  return `${file.path}|${file.modified_ts}`;
}

function buildRowThumb(file) {
  if (file.is_image) {
    const key = thumbCacheKey(file);
    const cached = thumbCache.get(key);
    const inner = cached ? `<img src="${cached}" alt="" />` : "IMG";
    const attr = cached ? "" : `data-thumb-path="${escapeHtml(file.path)}" data-thumb-key="${escapeHtml(key)}"`;
    return `<div class="thumb-box clickable" data-action="preview" data-path="${escapeHtml(file.path)}" ${attr} title="Önizlemek için tıkla">${inner}</div>`;
  }
  return `<div class="thumb-box">${escapeHtml(shortExtLabel(file.ext))}</div>`;
}

function buildCardVisual(file, overlayHtml = "", allowPreview = true) {
  const extText = escapeHtml(shortExtLabel(file.ext));
  if (file.is_image) {
    const key = thumbCacheKey(file);
    const cached = thumbCache.get(key);
    const inner = cached ? `<img src="${cached}" alt="" />` : `<span>${extText}</span>`;
    const attr = cached ? "" : `data-thumb-path="${escapeHtml(file.path)}" data-thumb-key="${escapeHtml(key)}"`;
    const previewAttrs = allowPreview
      ? `class="card-visual clickable" data-action="preview" data-path="${escapeHtml(file.path)}" title="Önizlemek için tıkla"`
      : `class="card-visual"`;
    return `<div ${previewAttrs} ${attr}>${overlayHtml}${inner}</div>`;
  }
  return `<div class="card-visual">${overlayHtml}<span>${extText}</span></div>`;
}

function buildActionButtons(file) {
  const pathAttr = escapeHtml(file.path);
  const previewBtn = file.is_image
    ? `<button class="icon-btn" data-action="preview" data-path="${pathAttr}" title="Önizle">👁</button>`
    : "";

  return `
    ${previewBtn}
    <button class="icon-btn" data-action="open" data-path="${pathAttr}" title="Sistemde Aç">↗</button>
    <button class="icon-btn" data-action="reveal" data-path="${pathAttr}" title="Explorer'da Göster">📁</button>
    <button class="icon-btn" data-action="move" data-path="${pathAttr}" title="Başka Klasöre Taşı">⇄</button>
    <button class="icon-btn danger" data-action="delete" data-path="${pathAttr}" title="Geri Dönüşüm Kutusuna At">🗑</button>
  `;
}

function renderTableList(stacks, fileLookup) {
  return stacks
    .map((entry) => {
      if (!entry.is_stack) {
        const f = entry.file;
        fileLookup.set(f.path, f);
        return `
          <div class="row-main" data-path="${escapeHtml(f.path)}">
            <div class="col-name">
              ${buildRowThumb(f)}
              <span class="file-title" title="${escapeHtml(f.name)}">${escapeHtml(f.name)}</span>
            </div>
            <div class="col-cat"><span class="cat-badge">${escapeHtml(f.category)}</span></div>
            <div class="col-size">${escapeHtml(f.size_human)}</div>
            <div class="col-date">${escapeHtml(f.created_str)}</div>
            <div class="col-date">${escapeHtml(f.modified_str)}</div>
            <div class="col-actions">${buildActionButtons(f)}</div>
          </div>
        `;
      }

      const stackId = `${entry.title.toLowerCase()}__${entry.ext}`;
      const isOpen = state.openStacks.has(stackId);
      const childrenHtml = entry.items
        .map((child) => {
          fileLookup.set(child.path, child);
          return `
            <div class="row-main child-row" data-path="${escapeHtml(child.path)}">
              <div class="col-name">
                ${buildRowThumb(child)}
                <span class="ver-pill">${escapeHtml(child.version_label)}</span>
                <span class="file-title" title="${escapeHtml(child.name)}">${escapeHtml(child.name)}</span>
              </div>
              <div class="col-cat"><span class="cat-badge">${escapeHtml(child.category)}</span></div>
              <div class="col-size">${escapeHtml(child.size_human)}</div>
              <div class="col-date">${escapeHtml(child.created_str)}</div>
              <div class="col-date">${escapeHtml(child.modified_str)}</div>
              <div class="col-actions">${buildActionButtons(child)}</div>
            </div>
          `;
        })
        .join("");

      return `
        <div class="stack-group ${isOpen ? "open" : ""}" data-stack-id="${escapeHtml(stackId)}">
          <div class="row-main stack-header" data-toggle-stack="${escapeHtml(stackId)}">
            <div class="col-name">
              <span class="chevron">▶</span>
              <span class="stack-pill">x${entry.count}</span>
              <span class="file-title" title="${escapeHtml(entry.title)}">${escapeHtml(entry.title)}</span>
            </div>
            <div class="col-cat"><span class="cat-badge">${escapeHtml(entry.category)}</span></div>
            <div class="col-size">${escapeHtml(entry.size_human)}</div>
            <div class="col-date">${escapeHtml(entry.created_str)}</div>
            <div class="col-date">${escapeHtml(entry.modified_str)}</div>
            <div class="col-actions"></div>
          </div>
          <div class="stack-children">${childrenHtml}</div>
        </div>
      `;
    })
    .join("");
}

function buildSingleCard(file, versionLabel = "") {
  const isTiles = state.viewMode === "tiles";

  if (isTiles) {
    return `
      <div class="grid-card" data-path="${escapeHtml(file.path)}">
        ${buildCardVisual(file)}
        <div class="card-info">
          <div class="card-title-row">
            ${versionLabel ? `<span class="ver-pill">${escapeHtml(versionLabel)}</span>` : ""}
            <span class="card-title" title="${escapeHtml(file.name)}">${escapeHtml(file.name)}</span>
          </div>
          <div class="card-meta">
            <span>${escapeHtml(file.size_human)} • ${escapeHtml(file.category)}</span>
            <span>${escapeHtml(file.modified_str.slice(0, 10))}</span>
          </div>
          <div class="tile-actions">${buildActionButtons(file)}</div>
        </div>
      </div>
    `;
  }

  const verBadge = versionLabel
    ? `<span class="ver-pill card-badge-corner">${escapeHtml(versionLabel)}</span>`
    : "";

  return `
    <div class="grid-card" data-path="${escapeHtml(file.path)}">
      <div class="card-hover-actions">${buildActionButtons(file)}</div>
      ${buildCardVisual(file, verBadge, true)}
      <div class="card-info">
        <div class="card-title" title="${escapeHtml(file.name)}">${escapeHtml(file.name)}</div>
        <div class="card-meta">
          <span>${escapeHtml(file.size_human)}</span>
          <span>${escapeHtml(file.modified_str.slice(0, 10))}</span>
        </div>
      </div>
    </div>
  `;
}

function renderCardGrid(stacks, fileLookup) {
  const isTiles = state.viewMode === "tiles";

  return stacks
    .map((entry) => {
      if (!entry.is_stack) {
        const f = entry.file;
        fileLookup.set(f.path, f);
        return buildSingleCard(f);
      }

      const stackId = `${entry.title.toLowerCase()}__${entry.ext}`;
      const isOpen = state.openStacks.has(stackId);
      const leadFile = entry.items[0];
      const cornerPill = isTiles
        ? ""
        : `<span class="stack-pill card-badge-corner"><span class="chevron">▶</span> x${entry.count}</span>`;

      const childrenHtml = entry.items
        .map((child) => {
          fileLookup.set(child.path, child);
          return buildSingleCard(child, child.version_label);
        })
        .join("");

      const leadVisual = buildCardVisual(leadFile, cornerPill, false);

      return `
        <div class="stack-group grid-stack ${isOpen ? "open" : ""}" data-stack-id="${escapeHtml(stackId)}">
          <div class="grid-card stack-card-header" data-toggle-stack="${escapeHtml(stackId)}">
            ${leadVisual}
            <div class="card-info">
              <div class="card-title-row">
                ${isTiles || isOpen ? `<span class="chevron">▶</span><span class="stack-pill">x${entry.count}</span>` : ""}
                <span class="card-title" title="${escapeHtml(entry.title)}">${escapeHtml(entry.title)}</span>
              </div>
              <div class="card-meta">
                <span>${escapeHtml(entry.size_human)} • ${entry.count} sürüm</span>
                <span>${escapeHtml(entry.modified_str.slice(0, 10))}</span>
              </div>
            </div>
          </div>
          <div class="grid-stack-children">${childrenHtml}</div>
        </div>
      `;
    })
    .join("");
}

function renderList(stacks) {
  if (!stacks.length) {
    el.fileList.innerHTML = `<div class="empty-state">Eşleşen dosya bulunamadı.</div>`;
    return;
  }

  const fileLookup = new Map();
  el.fileList.innerHTML = isTableView()
    ? renderTableList(stacks, fileLookup)
    : renderCardGrid(stacks, fileLookup);

  el.fileList._fileLookup = fileLookup;
  observeThumbnails();
}

function observeThumbnails() {
  if (thumbObserver) thumbObserver.disconnect();
  const api = getApi();
  if (!api) return;

  thumbObserver = new IntersectionObserver(
    (entries) => {
      entries.forEach(async (entry) => {
        if (!entry.isIntersecting) return;
        const box = entry.target;
        thumbObserver.unobserve(box);
        const path = box.dataset.thumbPath;
        const cacheKey = box.dataset.thumbKey;
        if (!path) return;

        if (cacheKey && thumbCache.has(cacheKey)) {
          injectThumbImage(box, thumbCache.get(cacheKey));
          return;
        }

        const res = await api.get_thumbnail(path, 480);
        if (res && res.ok && res.data_uri) {
          if (cacheKey) thumbCache.set(cacheKey, res.data_uri);
          injectThumbImage(box, res.data_uri);
        }
      });
    },
    { root: el.fileList, rootMargin: "180px" }
  );

  document.querySelectorAll("[data-thumb-path]").forEach((node) => {
    thumbObserver.observe(node);
  });
}

function injectThumbImage(box, dataUri) {
  const existingBadge = box.querySelector(".card-badge-corner");
  box.innerHTML = "";
  if (existingBadge) box.appendChild(existingBadge);
  const img = document.createElement("img");
  img.src = dataUri;
  img.alt = "";
  box.appendChild(img);
}

async function openPreviewModal(filePath) {
  const api = getApi();
  const file = el.fileList._fileLookup?.get(filePath);
  if (!api || !file) return;

  state.currentPreviewFile = file;
  el.previewTitle.textContent = file.name;
  el.previewMeta.textContent = `${file.size_human} • Oluşturma: ${file.created_str} • Düzenleme: ${file.modified_str}`;
  el.previewImg.src = "";
  el.previewModal.classList.remove("hidden");

  const res = await api.get_full_preview(file.path);
  if (res && res.ok && res.data_uri) {
    el.previewImg.src = res.data_uri;
    if (res.width && res.height) {
      el.previewMeta.textContent = `${res.width}×${res.height} • ${file.size_human} • Oluşturma: ${file.created_str} • Düzenleme: ${file.modified_str}`;
    }
  } else {
    showToast(res?.error || "Görsel önizlenemedi.");
    closePreviewModal();
  }
}

function closePreviewModal() {
  el.previewModal.classList.add("hidden");
  el.previewImg.src = "";
  state.currentPreviewFile = null;
}

async function handleAction(action, filePath) {
  const api = getApi();
  if (!api || !filePath) return;

  if (action === "preview") {
    await openPreviewModal(filePath);
    return;
  }
  if (action === "open") {
    const res = await api.open_file(filePath);
    if (!res.ok) showToast(res.error || "Dosya açılamadı.");
    return;
  }
  if (action === "reveal") {
    const res = await api.reveal_file(filePath);
    if (!res.ok) showToast(res.error || "Klasör açılamadı.");
    return;
  }
  if (action === "move") {
    const res = await api.move_file_dialog(filePath);
    if (res.ok) {
      showToast("Dosya taşındı.");
      await loadState(true);
    } else if (!res.cancelled && res.error) {
      showToast(res.error);
    }
    return;
  }
  if (action === "delete") {
    const res = await api.delete_file(filePath);
    if (res.ok) {
      showToast("Geri dönüşüm kutusuna gönderildi.");
      if (state.currentPreviewFile?.path === filePath) closePreviewModal();
      await loadState(true);
    } else {
      showToast(res.error || "Silinemedi.");
    }
  }
}

/* =========================================================
   CONTEXT SEARCH CHAT DRAWER
   ========================================================= */
function toggleChat(forceState = null) {
  state.chatOpen = forceState === null ? !state.chatOpen : forceState;
  el.chatDrawer.classList.toggle("hidden", !state.chatOpen);
  el.chatFab.classList.toggle("hidden", state.chatOpen);

  if (state.chatOpen) {
    refreshAiStatus();
    if (!el.chatMessages.children.length) {
      appendBotMessage(
        "Selam! ONNX CPU ile anlamsal arama yapabilir, boyut/tarih filtreleri verebilirsin. Kartlara tıklayınca dosyaya atlarım.",
        []
      );
    }
    el.chatInput.focus();
  }
}

function clearChat(showNotice = true) {
  el.chatMessages.innerHTML = "";
  if (showNotice) {
    appendBotMessage("Sohbet temizlendi. Yeni bir sorgu yazabilirsin.", []);
  }
}

function appendUserMessage(text) {
  const wrap = document.createElement("div");
  wrap.className = "chat-msg user";
  wrap.innerHTML = `<div class="chat-bubble">${escapeHtml(text)}</div>`;
  el.chatMessages.appendChild(wrap);
  el.chatMessages.scrollTop = el.chatMessages.scrollHeight;
}

function appendLoadingBubble() {
  const wrap = document.createElement("div");
  wrap.className = "chat-msg bot";
  wrap.innerHTML = `<div class="chat-bubble loading">Aranıyor (ilk seferde ONNX modeli hazırlanabilir)...</div>`;
  el.chatMessages.appendChild(wrap);
  el.chatMessages.scrollTop = el.chatMessages.scrollHeight;
  return wrap;
}

function appendBotMessage(reply, matches = []) {
  const wrap = document.createElement("div");
  wrap.className = "chat-msg bot";

  const cardsHtml = matches.length
    ? `<div class="chat-results">${matches
        .map(
          (m) => `
          <div class="chat-file-card" data-jump-path="${escapeHtml(m.path)}" title="Ana listede odaklan">
            <div class="chat-file-main">
              <div class="chat-file-name">${escapeHtml(m.name)}</div>
              <div class="chat-file-meta">${escapeHtml(m.size_human)} • ${escapeHtml(m.category)} • ${escapeHtml(m.modified_str)}</div>
              <div class="chat-file-reason">${escapeHtml(m.reason)}</div>
            </div>
            <div class="chat-file-btns">
              <button class="icon-btn" data-chat-action="open" data-path="${escapeHtml(m.path)}" title="Sistemde Aç">↗</button>
              <button class="icon-btn" data-chat-action="reveal" data-path="${escapeHtml(m.path)}" title="Klasörde Göster">📁</button>
            </div>
          </div>
        `
        )
        .join("")}</div>`
    : "";

  wrap.innerHTML = `<div class="chat-bubble">${escapeHtml(reply)}</div>${cardsHtml}`;
  el.chatMessages.appendChild(wrap);
  el.chatMessages.scrollTop = el.chatMessages.scrollHeight;
}

async function sendChatQuery(rawQuery) {
  const query = (rawQuery || "").trim();
  const api = getApi();
  if (!query || !api) return;

  if (state.chatAutoClear) {
    el.chatMessages.innerHTML = "";
  }

  appendUserMessage(query);
  el.chatInput.value = "";

  const loader = appendLoadingBubble();
  const llmPayload = {
    enabled: state.llmEnabled,
    base_url: state.llmBaseUrl,
    model: state.llmModel,
  };

  try {
    const res = await api.context_search(query, llmPayload);
    loader.remove();
    appendBotMessage(res?.reply || "Bir sonuç dönmedi.", res?.matches || []);
    refreshAiStatus();
  } catch (err) {
    loader.remove();
    appendBotMessage(`Arama sırasında hata oluştu: ${err}`, []);
  }
}

async function jumpToFile(filePath) {
  const hasVisible = el.fileList._fileLookup?.has(filePath);
  if (!hasVisible) {
    state.category = "All";
    state.searchQuery = "";
    el.topSearch.value = "";
    el.clearSearchBtn.classList.add("hidden");
    await loadState(false);
  }

  for (const entry of state.lastStacks) {
    if (entry.is_stack && entry.items.some((i) => i.path === filePath)) {
      const stackId = `${entry.title.toLowerCase()}__${entry.ext}`;
      if (!state.openStacks.has(stackId)) {
        state.openStacks.add(stackId);
        renderList(state.lastStacks);
      }
      break;
    }
  }

  const nodes = el.fileList.querySelectorAll("[data-path]");
  let targetNode = null;
  for (const node of nodes) {
    if (node.dataset.path === filePath) {
      targetNode = node;
      break;
    }
  }

  if (!targetNode) {
    showToast("Dosya ana listede bulunamadı.");
    return;
  }

  targetNode.scrollIntoView({ behavior: "smooth", block: "center" });
  targetNode.classList.remove("flash-highlight");
  void targetNode.offsetWidth;
  targetNode.classList.add("flash-highlight");
}

function bindEvents() {
  el.categoryList.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-cat]");
    if (!btn) return;
    state.category = btn.dataset.cat;
    loadState(false);
  });

  el.viewSwitcher.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-view]");
    if (!btn) return;
    setViewMode(btn.dataset.view);
  });

  el.tableHead.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-sort]");
    if (!btn) return;
    setSort(btn.dataset.sort, true);
  });

  el.topSearch.addEventListener("input", () => {
    state.searchQuery = el.topSearch.value;
    el.clearSearchBtn.classList.toggle("hidden", !state.searchQuery);
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => loadState(false), 120);
  });

  el.clearSearchBtn.addEventListener("click", () => {
    el.topSearch.value = "";
    state.searchQuery = "";
    el.clearSearchBtn.classList.add("hidden");
    loadState(false);
    el.topSearch.focus();
  });

  el.sortPreset.addEventListener("change", () => {
    setSort(el.sortPreset.value, false);
  });

  el.sortDirBtn.addEventListener("click", () => {
    state.reverse = !state.reverse;
    localStorage.setItem("pegastack_sort_rev", String(state.reverse));
    syncControlsUI();
    loadState(false);
  });

  el.refreshBtn.addEventListener("click", async () => {
    await loadState(true);
    showToast("Klasör güncellendi.");
  });

  el.folderBtn.addEventListener("click", async () => {
    const api = getApi();
    if (!api) return;
    const res = await api.choose_folder();
    if (res.ok) {
      state.openStacks.clear();
      thumbCache.clear();
      await loadState(true);
      showToast("Klasör değiştirildi.");
    }
  });

  el.importBtn.addEventListener("click", async () => {
    const api = getApi();
    if (!api) return;
    const res = await api.import_files();
    if (res.count > 0) {
      showToast(`${res.count} dosya bu klasöre kopyalandı.`);
      await loadState(true);
    }
  });

  el.fileList.addEventListener("click", (e) => {
    const actionEl = e.target.closest("[data-action]");
    if (actionEl) {
      e.stopPropagation();
      handleAction(actionEl.dataset.action, actionEl.dataset.path);
      return;
    }

    const toggleHeader = e.target.closest("[data-toggle-stack]");
    if (toggleHeader) {
      const stackId = toggleHeader.dataset.toggleStack;
      if (state.openStacks.has(stackId)) {
        state.openStacks.delete(stackId);
      } else {
        state.openStacks.add(stackId);
      }
      renderList(state.lastStacks);
    }
  });

  el.fileList.addEventListener("dblclick", (e) => {
    if (e.target.closest("[data-action]") || e.target.closest("[data-toggle-stack]")) return;
    const item = e.target.closest(".row-main:not(.stack-header), .grid-card:not(.stack-card-header)");
    if (!item) return;
    const path = item.dataset.path;
    if (path) handleAction("open", path);
  });

  // Chat Drawer Kontrolleri
  el.chatFab.addEventListener("click", () => toggleChat(true));
  el.chatCloseBtn.addEventListener("click", () => toggleChat(false));

  el.chatClearBtn.addEventListener("click", () => {
    clearChat(true);
    el.chatInput.focus();
  });

  el.chatAutoClearBtn.addEventListener("click", () => {
    state.chatAutoClear = !state.chatAutoClear;
    localStorage.setItem("pegastack_chat_autoclear", String(state.chatAutoClear));
    syncChatControlsUI();
    showToast(
      state.chatAutoClear
        ? "Oto-Temizle açık: her istekte eski mesajlar silinir."
        : "Oto-Temizle kapalı: sohbet geçmişi korunur."
    );
  });

  // === LLM SERVER SWITCH SLOT EVENTS ===
  el.llmSwitchBtn.addEventListener("click", () => {
    state.llmEnabled = !state.llmEnabled;
    localStorage.setItem("pegastack_llm_enabled", String(state.llmEnabled));
    syncChatControlsUI();
    showToast(
      state.llmEnabled
        ? "LLM Sunucu modu aktif (ONNX + OpenAI-uyumlu sunucu)."
        : "Yalnızca lokal ONNX CPU moduna geçildi."
    );
  });

  el.llmConfigToggleBtn.addEventListener("click", () => {
    el.llmConfigPanel.classList.toggle("hidden");
  });

  el.llmBaseUrl.addEventListener("change", () => {
    state.llmBaseUrl = el.llmBaseUrl.value.trim() || "http://127.0.0.1:1234/v1";
    localStorage.setItem("pegastack_llm_url", state.llmBaseUrl);
  });

  el.llmModel.addEventListener("change", () => {
    state.llmModel = el.llmModel.value.trim();
    localStorage.setItem("pegastack_llm_model", state.llmModel);
  });

  el.chatForm.addEventListener("submit", (e) => {
    e.preventDefault();
    sendChatQuery(el.chatInput.value);
  });

  el.chatChips.addEventListener("click", (e) => {
    const chip = e.target.closest("[data-prompt]");
    if (!chip) return;
    sendChatQuery(chip.dataset.prompt);
  });

  el.chatMessages.addEventListener("click", (e) => {
    const actionBtn = e.target.closest("[data-chat-action]");
    if (actionBtn) {
      e.stopPropagation();
      handleAction(actionBtn.dataset.chatAction, actionBtn.dataset.path);
      return;
    }
    const card = e.target.closest("[data-jump-path]");
    if (card) {
      jumpToFile(card.dataset.jumpPath);
    }
  });

  // Modal kontrolleri
  el.modalBackdrop.addEventListener("click", closePreviewModal);
  el.previewCloseBtn.addEventListener("click", closePreviewModal);
  el.previewOpenBtn.addEventListener("click", () => {
    if (state.currentPreviewFile) handleAction("open", state.currentPreviewFile.path);
  });
  el.previewRevealBtn.addEventListener("click", () => {
    if (state.currentPreviewFile) handleAction("reveal", state.currentPreviewFile.path);
  });
  el.previewDeleteBtn.addEventListener("click", () => {
    if (state.currentPreviewFile) handleAction("delete", state.currentPreviewFile.path);
  });

  // Klavye kısayolları
  window.addEventListener("keydown", (e) => {
    if (e.ctrlKey && e.key.toLowerCase() === "k") {
      e.preventDefault();
      el.topSearch.focus();
      el.topSearch.select();
    } else if (e.ctrlKey && (e.key === "/" || e.key === ".")) {
      e.preventDefault();
      toggleChat();
    } else if (e.ctrlKey && e.key >= "1" && e.key <= "5") {
      e.preventDefault();
      setViewMode(VALID_VIEWS[Number(e.key) - 1]);
    } else if (e.key === "Escape") {
      if (!el.previewModal.classList.contains("hidden")) {
        closePreviewModal();
      } else if (state.chatOpen) {
        toggleChat(false);
      }
    }
  });
}

function init() {
  syncControlsUI();
  syncChatControlsUI();
  bindEvents();
  loadState(true);
}

if (window.pywebview && window.pywebview.api) {
  init();
} else {
  window.addEventListener("pywebviewready", init);
}