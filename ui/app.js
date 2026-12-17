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

const THEMES = [
  { id: "seafoam-light", label: "Seafoam (Açık)", swatches: ["#67c5af", "#3b8d7c", "#e5eeec"] },
  { id: "seafoam-dark", label: "Seafoam (Klasik)", swatches: ["#67c5af", "#48a391", "#0d1115"] },
  { sep: true },
  { id: "pastel-pink-light", label: "Pastel Pembe", swatches: ["#ffc5d3", "#c76b87", "#eee1e6"] },
  { id: "pastel-pink-dark", label: "Pastel Pembe (Dark)", swatches: ["#ffc5d3", "#d47a95", "#151013"] },
  { sep: true },
  { id: "golden-matcha-light", label: "Golden Matcha", swatches: ["#8ab661", "#c0933b", "#e7edde"] },
  { id: "golden-matcha-dark", label: "Golden Matcha (Dark)", swatches: ["#8ab661", "#d9b05b", "#0f140d"] },
  { sep: true },
  { id: "deep-azure-light", label: "Deep Azure", swatches: ["#3e54c3", "#5479de", "#e2e7f3"] },
  { id: "deep-azure-dark", label: "Deep Azure (Dark)", swatches: ["#3e54c3", "#748ef7", "#0b0f1b"] },
];

const VALID_THEME_IDS = THEMES.filter((t) => !t.sep).map((t) => t.id);
const VALID_VIEWS = ["details", "compact", "tiles", "grid-md", "grid-lg"];

let tabCounter = 1;

function createTabObj(path = "", title = "İndirilenler") {
  return {
    id: `tab_${tabCounter++}`,
    path,
    title,
    history: path ? [path] : [],
    historyIndex: path ? 0 : -1,
    category: "All",
    searchQuery: "",
    openStacks: new Set(),
    selectedPaths: new Set(),
    lastSelectedKey: null,
    selectionMode: false,
  };
}

const initialTab = createTabObj("", "İndirilenler");
const savedTheme = localStorage.getItem("pegastack_theme");

const state = {
  tabs: [initialTab],
  activeTabId: initialTab.id,
  theme: VALID_THEME_IDS.includes(savedTheme) ? savedTheme : "seafoam-dark",
  sortBy: localStorage.getItem("pegastack_sort_by") || "modified",
  reverse: localStorage.getItem("pegastack_sort_rev") !== "false",
  viewMode: VALID_VIEWS.includes(localStorage.getItem("pegastack_view"))
    ? localStorage.getItem("pegastack_view")
    : "details",
  detailsOpen: localStorage.getItem("pegastack_details_open") === "true",
  categoriesCollapsed: false,
  anchors: [],
  drives: [],
  lastData: null,
  lastSignature: "",
  clipboard: { mode: null, paths: [] },
  dragPaths: [],
  currentPreviewFile: null,
  chatOpen: false,
  chatBusy: false,
  chatScope: localStorage.getItem("pegastack_chat_scope") || "current",
  chatAutoClear: localStorage.getItem("pegastack_chat_autoclear") === "true",
  llmEnabled: localStorage.getItem("pegastack_llm_enabled") === "true",
  llmBaseUrl: localStorage.getItem("pegastack_llm_url") || "http://127.0.0.1:1234/v1",
  llmModel: localStorage.getItem("pegastack_llm_model") || "",
  toolsOpen: false,
  activeToolTab: "dupe",
  dupeHamming: 8,
  tidyEditorOpen: false,
  tidyRulesDoc: null,
  tidyRulesPath: "",
  tidyPlanMoves: [],
};

const MAX_THUMB_CACHE = 250;
const thumbCache = new Map();
let loadStateReqId = 0;
let toolTabReqId = 0;
let searchTimer = null;

function getThumbCache(key) {
  if (!key || !thumbCache.has(key)) return null;
  const val = thumbCache.get(key);
  thumbCache.delete(key);
  thumbCache.set(key, val);
  return val;
}

function setThumbCache(key, val) {
  if (!key || !val) return;
  if (thumbCache.has(key)) thumbCache.delete(key);
  thumbCache.set(key, val);
  while (thumbCache.size > MAX_THUMB_CACHE) {
    const oldestKey = thumbCache.keys().next().value;
    thumbCache.delete(oldestKey);
  }
}
let toastTimer = null;
let aiPollTimer = null;
let watchTimer = null;
let thumbObserver = null;
let inputModalCallback = null;

const el = {
  tabList: document.getElementById("tabList"),
  newTabBtn: document.getElementById("newTabBtn"),
  navBackBtn: document.getElementById("navBackBtn"),
  navForwardBtn: document.getElementById("navForwardBtn"),
  navUpBtn: document.getElementById("navUpBtn"),
  refreshBtn: document.getElementById("refreshBtn"),
  addressBar: document.getElementById("addressBar"),
  addressBarIcon: document.getElementById("addressBarIcon"),
  breadcrumbTrail: document.getElementById("breadcrumbTrail"),
  pathInput: document.getElementById("pathInput"),
  topSearch: document.getElementById("topSearch"),
  clearSearchBtn: document.getElementById("clearSearchBtn"),
  newFolderBtn: document.getElementById("newFolderBtn"),
  importBtn: document.getElementById("importBtn"),
  pinCurrentBtn: document.getElementById("pinCurrentBtn"),
  cmdCopyBtn: document.getElementById("cmdCopyBtn"),
  cmdCutBtn: document.getElementById("cmdCutBtn"),
  cmdRenameBtn: document.getElementById("cmdRenameBtn"),
  cmdZipBtn: document.getElementById("cmdZipBtn"),
  cmdMoveBtn: document.getElementById("cmdMoveBtn"),
  cmdDeleteBtn: document.getElementById("cmdDeleteBtn"),
  sortMenuBtn: document.getElementById("sortMenuBtn"),
  sortMenu: document.getElementById("sortMenu"),
  viewMenuBtn: document.getElementById("viewMenuBtn"),
  viewMenu: document.getElementById("viewMenu"),
  themeMenuBtn: document.getElementById("themeMenuBtn"),
  themeMenu: document.getElementById("themeMenu"),
  toolDupeBtn: document.getElementById("toolDupeBtn"),
  toolPruneBtn: document.getElementById("toolPruneBtn"),
  toolXrayBtn: document.getElementById("toolXrayBtn"),
  toolTidyBtn: document.getElementById("toolTidyBtn"),
  chatToggleBtn: document.getElementById("chatToggleBtn"),
  detailsToggleBtn: document.getElementById("detailsToggleBtn"),
  addAnchorBtn: document.getElementById("addAnchorBtn"),
  anchorList: document.getElementById("anchorList"),
  catSectionToggle: document.getElementById("catSectionToggle"),
  catSectionArrow: document.getElementById("catSectionArrow"),
  categoryList: document.getElementById("categoryList"),
  driveList: document.getElementById("driveList"),
  tableHead: document.getElementById("tableHead"),
  selectAllCircleBtn: document.getElementById("selectAllCircleBtn"),
  fileList: document.getElementById("fileList"),
  detailsPane: document.getElementById("detailsPane"),
  detailsContent: document.getElementById("detailsContent"),
  statusSummary: document.getElementById("statusSummary"),
  statusSelection: document.getElementById("statusSelection"),
  statusClipboard: document.getElementById("statusClipboard"),
  statusAiBadge: document.getElementById("statusAiBadge"),
  contextMenu: document.getElementById("contextMenu"),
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
  toolsModal: document.getElementById("toolsModal"),
  toolsModalBackdrop: document.getElementById("toolsModalBackdrop"),
  toolsSubtitle: document.getElementById("toolsSubtitle"),
  toolsRefreshBtn: document.getElementById("toolsRefreshBtn"),
  toolsCloseBtn: document.getElementById("toolsCloseBtn"),
  toolsTabBar: document.getElementById("toolsTabBar"),
  toolsBody: document.getElementById("toolsBody"),
  inputModal: document.getElementById("inputModal"),
  inputModalBackdrop: document.getElementById("inputModalBackdrop"),
  inputModalForm: document.getElementById("inputModalForm"),
  inputModalTitle: document.getElementById("inputModalTitle"),
  inputModalHint: document.getElementById("inputModalHint"),
  inputModalField: document.getElementById("inputModalField"),
  inputModalCancelBtn: document.getElementById("inputModalCancelBtn"),
  inputModalConfirmBtn: document.getElementById("inputModalConfirmBtn"),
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

function activeTab() {
  return state.tabs.find((t) => t.id === state.activeTabId) || state.tabs[0];
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function normPath(p) {
  return String(p || "").replace(/[\\/]+$/, "").toLowerCase();
}

function formatBytesSimple(bytes) {
  let val = Math.max(0, Number(bytes) || 0);
  const units = ["B", "KB", "MB", "GB", "TB"];
  let idx = 0;
  while (val >= 1024 && idx < units.length - 1) {
    val /= 1024;
    idx++;
  }
  return idx === 0 ? `${Math.round(val)} B` : `${val.toFixed(2)} ${units[idx]}`;
}

function showToast(msg) {
  el.toast.textContent = msg;
  el.toast.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.toast.classList.add("hidden"), 2500);
}

function getApi() {
  return window.pywebview && window.pywebview.api ? window.pywebview.api : null;
}

function isTableView() {
  return state.viewMode === "details" || state.viewMode === "compact";
}

function closeDropdowns() {
  el.sortMenu.classList.add("hidden");
  el.viewMenu.classList.add("hidden");
  el.themeMenu.classList.add("hidden");
}

function hideContextMenu() {
  el.contextMenu.classList.add("hidden");
  el.contextMenu.innerHTML = "";
}

/* =========================================================
   THEMES
   ========================================================= */
function applyTheme(themeId) {
  if (!VALID_THEME_IDS.includes(themeId)) return;
  state.theme = themeId;
  document.documentElement.dataset.theme = themeId;
  localStorage.setItem("pegastack_theme", themeId);
  renderThemeMenu();
}

function renderThemeMenu() {
  el.themeMenu.innerHTML = THEMES.map((t) => {
    if (t.sep) return `<div class="menu-sep"></div>`;
    const active = state.theme === t.id ? "active" : "";
    const dots = t.swatches
      .map((c) => `<span class="swatch-dot" style="background:${c}"></span>`)
      .join("");
    return `
      <button class="menu-item ${active}" data-theme-id="${t.id}">
        <span>${escapeHtml(t.label)}</span>
        <span class="theme-swatches">${dots}</span>
      </button>
    `;
  }).join("");
}

/* =========================================================
   INLINE INPUT MODAL
   ========================================================= */
function openInputModal({ title, hint = "", initialValue = "", confirmText = "Onayla", selectStem = false, onSubmit }) {
  inputModalCallback = onSubmit;
  el.inputModalTitle.textContent = title;
  el.inputModalHint.textContent = hint;
  el.inputModalHint.classList.toggle("hidden", !hint);
  el.inputModalConfirmBtn.textContent = confirmText;
  el.inputModalField.value = initialValue;
  el.inputModal.classList.remove("hidden");

  requestAnimationFrame(() => {
    el.inputModalField.focus();
    if (selectStem && initialValue.includes(".") && !initialValue.startsWith(".")) {
      const dotIdx = initialValue.lastIndexOf(".");
      el.inputModalField.setSelectionRange(0, dotIdx);
    } else {
      el.inputModalField.select();
    }
  });
}

function closeInputModal() {
  el.inputModal.classList.add("hidden");
  inputModalCallback = null;
}

/* =========================================================
   TABS & NAVIGATION
   ========================================================= */
function renderTabs() {
  el.tabList.innerHTML = state.tabs
    .map((tab) => {
      const isActive = tab.id === state.activeTabId;
      return `
        <div class="tab-item ${isActive ? "active" : ""}" data-tab-id="${tab.id}" data-drop-tab-path="${escapeHtml(tab.path)}" role="tab" aria-selected="${isActive}" title="${escapeHtml(tab.path || tab.title)}">
          ${window.PegaIcons.folder("svg-icon tab-svg")}
          <span class="tab-title">${escapeHtml(tab.title)}</span>
          <button class="tab-close" data-close-tab="${tab.id}" title="Sekmeyi kapat">✕</button>
        </div>
      `;
    })
    .join("");
}

function openNewTab(targetPath = null, switchTo = true) {
  const cur = activeTab();
  const path = targetPath || cur?.path || "";
  const title = path ? path.split(/[\\/]/).filter(Boolean).pop() || path : "İndirilenler";
  const tab = createTabObj(path, title);
  state.tabs.push(tab);
  if (switchTo) {
    state.activeTabId = tab.id;
    syncTabInputs();
    loadState(false);
  }
  renderTabs();
}

function switchTab(tabId) {
  if (state.activeTabId === tabId) return;
  if (!state.tabs.some((t) => t.id === tabId)) return;
  state.activeTabId = tabId;
  syncTabInputs();
  renderTabs();
  loadState(false);
}

function closeTab(tabId) {
  if (state.tabs.length <= 1) {
    showToast("En az bir sekme açık kalmalı.");
    return;
  }
  const idx = state.tabs.findIndex((t) => t.id === tabId);
  if (idx === -1) return;
  const wasActive = state.activeTabId === tabId;
  state.tabs.splice(idx, 1);
  if (wasActive) {
    const next = state.tabs[Math.min(idx, state.tabs.length - 1)];
    state.activeTabId = next.id;
    syncTabInputs();
    loadState(false);
  }
  renderTabs();
}

async function navigateActiveTab(newPath, recordHistory = true) {
  const tab = activeTab();
  if (!tab || !newPath) return;

  if (recordHistory && normPath(tab.path) !== normPath(newPath)) {
    tab.history = tab.history.slice(0, tab.historyIndex + 1);
    tab.history.push(newPath);
    tab.historyIndex = tab.history.length - 1;
  }

  tab.path = newPath;
  tab.category = "All";
  tab.searchQuery = "";
  tab.selectedPaths.clear();
  tab.lastSelectedKey = null;
  tab.selectionMode = false;
  tab.openStacks.clear();
  syncTabInputs();
  await loadState(false);
}

function goBack() {
  const tab = activeTab();
  if (!tab || tab.historyIndex <= 0) return;
  tab.historyIndex -= 1;
  navigateActiveTab(tab.history[tab.historyIndex], false);
}

function goForward() {
  const tab = activeTab();
  if (!tab || tab.historyIndex >= tab.history.length - 1) return;
  tab.historyIndex += 1;
  navigateActiveTab(tab.history[tab.historyIndex], false);
}

function goUp() {
  const parent = state.lastData?.parent_dir;
  if (parent) navigateActiveTab(parent, true);
}

function syncTabInputs() {
  const tab = activeTab();
  el.topSearch.value = tab.searchQuery || "";
  el.clearSearchBtn.classList.toggle("hidden", !tab.searchQuery);
}

function updateNavButtons() {
  const tab = activeTab();
  el.navBackBtn.disabled = !tab || tab.historyIndex <= 0;
  el.navForwardBtn.disabled = !tab || tab.historyIndex >= tab.history.length - 1;
  el.navUpBtn.disabled = !state.lastData?.parent_dir;
}

function renderBreadcrumbs(crumbs) {
  el.breadcrumbTrail.innerHTML = (crumbs || [])
    .map((c, idx) => {
      const sep = idx > 0 ? `<span class="crumb-sep">›</span>` : "";
      return `${sep}<button class="crumb-btn" data-crumb-path="${escapeHtml(c.path)}">${escapeHtml(c.label)}</button>`;
    })
    .join("");
  el.breadcrumbTrail.scrollLeft = el.breadcrumbTrail.scrollWidth;
}

function startPathEdit() {
  const tab = activeTab();
  el.breadcrumbTrail.classList.add("hidden");
  el.pathInput.classList.remove("hidden");
  el.pathInput.value = tab.path || state.lastData?.target_dir || "";
  el.pathInput.focus();
  el.pathInput.select();
}

function endPathEdit() {
  el.pathInput.classList.add("hidden");
  el.breadcrumbTrail.classList.remove("hidden");
}

/* =========================================================
   STACK-AWARE MULTI-SELECTION MODE & CLIPBOARD
   ========================================================= */
function getOrderedSelectableUnits() {
  const units = [];
  const data = state.lastData;
  if (!data) return units;
  const tab = activeTab();

  for (const folder of data.folders || []) {
    units.push({ key: folder.path, paths: [folder.path] });
  }

  for (const entry of data.stacks || []) {
    if (!entry.is_stack) {
      units.push({ key: entry.file.path, paths: [entry.file.path] });
    } else {
      const stackId = `${entry.title.toLowerCase()}__${entry.ext}`;
      const stackKey = `stack:${stackId}`;
      const childPaths = entry.items.map((i) => i.path);
      if (tab.openStacks.has(stackId)) {
        units.push({ key: stackKey, paths: childPaths });
        for (const child of entry.items) {
          units.push({ key: child.path, paths: [child.path] });
        }
      } else {
        units.push({ key: stackKey, paths: childPaths });
      }
    }
  }
  return units;
}

function getAllSelectablePathsInView() {
  const all = [];
  const data = state.lastData;
  if (!data) return all;
  for (const folder of data.folders || []) all.push(folder.path);
  for (const entry of data.stacks || []) {
    if (!entry.is_stack) all.push(entry.file.path);
    else entry.items.forEach((i) => all.push(i.path));
  }
  return all;
}

function getSelectedList() {
  return Array.from(activeTab().selectedPaths);
}

function getItemMeta(path) {
  const f = el.fileList._fileLookup?.get(path);
  if (f) return { type: "file", item: f };
  const d = el.fileList._folderLookup?.get(path);
  if (d) return { type: "folder", item: d };
  return null;
}

function clearSelection() {
  const tab = activeTab();
  tab.selectedPaths.clear();
  tab.lastSelectedKey = null;
  tab.selectionMode = false;
  syncSelectionUI();
}

function setSelectionSingle(path) {
  const tab = activeTab();
  tab.selectedPaths.clear();
  tab.selectionMode = false;
  if (path) {
    tab.selectedPaths.add(path);
    tab.lastSelectedKey = path;
  } else {
    tab.lastSelectedKey = null;
  }
  syncSelectionUI();
}

function startMultiSelectionWithPaths(paths, anchorKey = null) {
  const tab = activeTab();
  tab.selectionMode = true;
  paths.forEach((p) => tab.selectedPaths.add(p));
  if (anchorKey) tab.lastSelectedKey = anchorKey;
  else if (paths.length) tab.lastSelectedKey = paths[paths.length - 1];
  syncSelectionUI();
}

function selectRangeByKey(targetKey, keepExisting = false) {
  const tab = activeTab();
  const units = getOrderedSelectableUnits();
  const startIdx = units.findIndex((u) => u.key === tab.lastSelectedKey);
  const endIdx = units.findIndex((u) => u.key === targetKey);
  if (startIdx === -1 || endIdx === -1) return false;

  const [lo, hi] = startIdx < endIdx ? [startIdx, endIdx] : [endIdx, startIdx];
  if (!keepExisting) tab.selectedPaths.clear();
  for (let i = lo; i <= hi; i++) {
    units[i].paths.forEach((p) => tab.selectedPaths.add(p));
  }
  tab.selectionMode = tab.selectedPaths.size > 0;
  syncSelectionUI();
  return true;
}

function toggleSingleItem(path) {
  const tab = activeTab();
  if (tab.selectedPaths.has(path)) {
    tab.selectedPaths.delete(path);
  } else {
    tab.selectedPaths.add(path);
  }
  tab.lastSelectedKey = path;
  tab.selectionMode = tab.selectedPaths.size > 0;
  syncSelectionUI();
}

function toggleStackSelection(stackId, event = null) {
  const tab = activeTab();
  const paths = el.fileList._stackLookup?.get(stackId) || [];
  if (!paths.length) return;
  const stackKey = `stack:${stackId}`;

  if (event?.shiftKey && tab.lastSelectedKey && selectRangeByKey(stackKey, true)) {
    return;
  }

  const allSelected = paths.every((p) => tab.selectedPaths.has(p));
  if (allSelected) {
    paths.forEach((p) => tab.selectedPaths.delete(p));
  } else {
    paths.forEach((p) => tab.selectedPaths.add(p));
  }
  tab.lastSelectedKey = stackKey;
  tab.selectionMode = tab.selectedPaths.size > 0;
  syncSelectionUI();
}

function handleItemSelectClick(path, event) {
  const tab = activeTab();

  // Shift+Tık: Aralık seç ve çoklu seçim modunu aç
  if (event.shiftKey && tab.lastSelectedKey) {
    if (selectRangeByKey(path, tab.selectionMode || Boolean(event.ctrlKey))) {
      return;
    }
  }

  // Ctrl+Tık veya zaten çoklu seçim modundaysak: mevcut seçimi sıfırlamadan ekle/çıkar
  if (event.ctrlKey || tab.selectionMode) {
    toggleSingleItem(path);
    return;
  }

  // Normal tekli odaklanma (seçim yuvarlaklarını açmaz)
  setSelectionSingle(path);
}

function selectAllVisible() {
  const tab = activeTab();
  const all = getAllSelectablePathsInView();
  if (!all.length) return;
  tab.selectedPaths = new Set(all);
  tab.lastSelectedKey = all[all.length - 1] || null;
  tab.selectionMode = true;
  syncSelectionUI();
}

function toggleSelectAll() {
  const tab = activeTab();
  const all = getAllSelectablePathsInView();
  if (!all.length) return;
  const allSelected = all.every((p) => tab.selectedPaths.has(p));
  if (allSelected) {
    clearSelection();
  } else {
    tab.selectedPaths = new Set(all);
    tab.lastSelectedKey = all[all.length - 1] || null;
    tab.selectionMode = true;
    syncSelectionUI();
  }
}

function setClipboard(mode, paths) {
  if (!paths.length) return;
  state.clipboard = { mode, paths: [...paths] };
  syncSelectionUI();
  syncCutDimming();
  showToast(`${paths.length} öğe ${mode === "cut" ? "kesildi" : "kopyalandı"}.`);
}

function syncCutDimming() {
  const cutSet = state.clipboard.mode === "cut" ? new Set(state.clipboard.paths) : new Set();
  el.fileList.querySelectorAll("[data-item-type][data-path]").forEach((node) => {
    node.classList.toggle("is-cut", cutSet.has(node.dataset.path));
  });
}

function syncSelectionUI() {
  const tab = activeTab();
  const selected = getSelectedList();
  const count = selected.length;
  const hasClip = state.clipboard.paths.length > 0;
  const allViewPaths = getAllSelectablePathsInView();

  if (count === 0) tab.selectionMode = false;

  el.fileList.classList.toggle("selection-mode", tab.selectionMode);
  el.tableHead.classList.toggle("selection-mode", tab.selectionMode);

  el.cmdCopyBtn.disabled = count === 0;
  el.cmdCutBtn.disabled = count === 0;
  el.cmdRenameBtn.disabled = count !== 1;
  el.cmdZipBtn.disabled = count === 0;
  el.cmdMoveBtn.disabled = count === 0;
  el.cmdDeleteBtn.disabled = count === 0;

  // Bireysel dosya & klasör kart/satır durumu
  el.fileList.querySelectorAll("[data-item-type][data-path]").forEach((node) => {
    const isSel = tab.selectedPaths.has(node.dataset.path);
    node.classList.toggle("selected", isSel);
    const circle = node.querySelector("[data-select-path]");
    if (circle) circle.classList.toggle("checked", isSel);
  });

  // Versiyon grubu başlık yuvarlakları
  const stackLookup = el.fileList._stackLookup || new Map();
  el.fileList.querySelectorAll("[data-select-stack]").forEach((circle) => {
    const stackId = circle.dataset.selectStack;
    const childPaths = stackLookup.get(stackId) || [];
    const selectedInStack = childPaths.filter((p) => tab.selectedPaths.has(p)).length;
    const isAll = childPaths.length > 0 && selectedInStack === childPaths.length;
    const isPartial = selectedInStack > 0 && selectedInStack < childPaths.length;

    circle.classList.toggle("checked", isAll);
    circle.classList.toggle("indeterminate", isPartial);

    const header = circle.closest(".stack-header, .stack-card-header");
    if (header) header.classList.toggle("selected", isAll || isPartial);
  });

  // Tablo başlığı "Tümünü Seç" yuvarlağı
  if (el.selectAllCircleBtn) {
    const allSel = allViewPaths.length > 0 && allViewPaths.every((p) => tab.selectedPaths.has(p));
    const someSel = count > 0 && !allSel;
    el.selectAllCircleBtn.classList.toggle("checked", allSel);
    el.selectAllCircleBtn.classList.toggle("indeterminate", someSel);
  }

  const modeHint = tab.selectionMode ? " • Çoklu seçim (Esc: çık)" : "";
  if (count === 1) {
    const meta = getItemMeta(selected[0]);
    if (meta?.type === "file") {
      el.statusSelection.textContent = `Seçili: ${meta.item.name} (${meta.item.size_human})${modeHint}`;
      el.statusSelection.classList.remove("hidden");
    } else if (meta?.type === "folder") {
      el.statusSelection.textContent = `Seçili klasör: ${meta.item.name}${modeHint}`;
      el.statusSelection.classList.remove("hidden");
    } else {
      el.statusSelection.classList.add("hidden");
    }
  } else if (count > 1) {
    let totalBytes = 0;
    for (const p of selected) {
      const m = getItemMeta(p);
      if (m?.type === "file") totalBytes += m.item.size_bytes || 0;
    }
    const sizeText = totalBytes > 0 ? ` (${formatBytesSimple(totalBytes)})` : "";
    el.statusSelection.textContent = `${count} öğe seçili${sizeText}${modeHint}`;
    el.statusSelection.classList.remove("hidden");
  } else {
    el.statusSelection.classList.add("hidden");
  }

  if (hasClip) {
    const modeLabel = state.clipboard.mode === "cut" ? "Kesildi" : "Kopyalandı";
    el.statusClipboard.textContent = `Pano: ${state.clipboard.paths.length} öğe (${modeLabel})`;
    el.statusClipboard.classList.remove("hidden");
  } else {
    el.statusClipboard.classList.add("hidden");
  }

  if (state.detailsOpen) {
    renderDetailsPane();
  }
}

/* =========================================================
   CONTROLS, SIDEBAR & RICH DETAILS PANE
   ========================================================= */
function syncControlsUI() {
  el.tableHead.classList.toggle("hidden", !isTableView());
  el.fileList.dataset.view = state.viewMode;

  el.sortMenu.querySelectorAll("[data-sort]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.sort === state.sortBy);
  });
  el.sortMenu.querySelectorAll("[data-dir]").forEach((btn) => {
    const isDesc = btn.dataset.dir === "desc";
    btn.classList.toggle("active", isDesc === state.reverse);
  });
  el.viewMenu.querySelectorAll("[data-view]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === state.viewMode);
  });
  document.querySelectorAll("[data-quick-view]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.quickView === state.viewMode);
  });

  el.tableHead.querySelectorAll(".col-sort").forEach((btn) => {
    const active = btn.dataset.sort === state.sortBy;
    btn.classList.toggle("active", active);
    const arrow = btn.querySelector(".sort-arrow");
    if (arrow) arrow.textContent = active ? (state.reverse ? "▼" : "▲") : "";
  });

  el.detailsPane.classList.toggle("hidden", !state.detailsOpen);
  el.detailsToggleBtn.classList.toggle("active", state.detailsOpen);
  el.chatToggleBtn.classList.toggle("active", state.chatOpen);
}

function syncChatControlsUI() {
  el.chatAutoClearBtn.classList.toggle("active", state.chatAutoClear);
  el.llmSwitchBtn.classList.toggle("active", state.llmEnabled);
  el.llmSwitchText.textContent = state.llmEnabled ? "ONNX + LLM" : "ONNX";
  el.llmBaseUrl.value = state.llmBaseUrl;
  el.llmModel.value = state.llmModel;

  document.querySelectorAll("[data-scope]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.scope === state.chatScope);
  });
}

async function renderDetailsPane() {
  const selected = getSelectedList();
  const data = state.lastData;

  if (selected.length > 1) {
    let totalBytes = 0;
    let fileCount = 0;
    let folderCount = 0;
    for (const p of selected) {
      const m = getItemMeta(p);
      if (m?.type === "file") {
        fileCount++;
        totalBytes += m.item.size_bytes || 0;
      } else if (m?.type === "folder") {
        folderCount++;
      }
    }
    el.detailsContent.innerHTML = `
      <div class="details-preview-box">${window.PegaIcons.folder("svg-icon")}</div>
      <div>
        <div class="details-title">${selected.length} öğe seçili</div>
        <div class="details-subtitle">${fileCount} dosya • ${folderCount} klasör • ${formatBytesSimple(totalBytes)}</div>
      </div>
      <div class="details-actions">
        <button class="btn small accent" data-details-batch="zip">🗜 Zip Oluştur</button>
        <button class="btn small" data-details-batch="move">⇄ Taşı</button>
        <button class="btn small danger" data-details-batch="delete">🗑 Çöpe At</button>
      </div>
    `;
    return;
  }

  if (selected.length === 1) {
    const meta = getItemMeta(selected[0]);
    if (meta?.type === "file") {
      const file = meta.item;
      const key = thumbCacheKey(file);
      const cached = file.is_image ? getThumbCache(key) : null;
      const previewInner = file.is_image && cached
        ? `<img src="${cached}" alt="" />`
        : window.PegaIcons.file(file, "svg-icon");
      const clickableAttr = file.is_image
        ? `class="details-preview-box clickable" data-details-preview="${escapeHtml(file.path)}"`
        : `class="details-preview-box"`;

      el.detailsContent.innerHTML = `
        <div id="detailsPreviewBox" ${clickableAttr}>${previewInner}</div>
        <div id="detailsRichSlot"></div>
        <div>
          <div class="details-title">${escapeHtml(file.name)}</div>
          <div class="details-subtitle">${escapeHtml(file.category)} • ${escapeHtml(file.size_human)}</div>
        </div>
        <div class="details-actions">
          <button class="btn small accent" data-details-action="open" data-path="${escapeHtml(file.path)}">Aç</button>
          <button class="btn small" data-details-rename="${escapeHtml(file.path)}">Ad Değiştir</button>
          <button class="btn small" data-details-action="move" data-path="${escapeHtml(file.path)}">Taşı</button>
          <button class="btn small danger" data-details-action="delete" data-path="${escapeHtml(file.path)}">Çöpe At</button>
        </div>
        <div class="details-meta-list">
          <div class="details-meta-row"><span class="details-meta-key">Değiştirilme</span><span class="details-meta-val">${escapeHtml(file.modified_str)}</span></div>
          <div class="details-meta-row"><span class="details-meta-key">Oluşturma</span><span class="details-meta-val">${escapeHtml(file.created_str)}</span></div>
          <div class="details-meta-row"><span class="details-meta-key">Konum</span><span class="details-meta-val">${escapeHtml(file.path)}</span></div>
        </div>
      `;

      const api = getApi();
      if (file.is_image && !cached && api) {
        const res = await api.get_thumbnail(file.path, 480);
        if (res?.ok && res.data_uri && getSelectedList()[0] === file.path) {
          setThumbCache(key, res.data_uri);
          const box = document.getElementById("detailsPreviewBox");
          if (box) box.innerHTML = `<img src="${res.data_uri}" alt="" />`;
        }
      } else if (!file.is_image && api?.get_rich_preview) {
        const rich = await api.get_rich_preview(file.path);
        if (!rich?.ok || getSelectedList()[0] !== file.path) return;
        const slot = document.getElementById("detailsRichSlot");
        const box = document.getElementById("detailsPreviewBox");
        if (!slot) return;

        if (rich.kind === "text" && rich.text) {
          if (box) box.classList.add("hidden");
          slot.innerHTML = `<pre class="details-code-preview">${escapeHtml(rich.text)}${rich.truncated ? "\n…" : ""}</pre>`;
        } else if (rich.kind === "audio" && rich.uri) {
          slot.innerHTML = `<audio class="details-media-player" controls preload="metadata" src="${escapeHtml(rich.uri)}"></audio>`;
        } else if (rich.kind === "video" && rich.uri) {
          if (box) box.classList.add("hidden");
          slot.innerHTML = `<video class="details-media-player video" controls preload="metadata" src="${escapeHtml(rich.uri)}"></video>`;
        } else if (rich.kind === "pdf") {
          const pageLabel = rich.pages ? `<div class="details-pdf-note">PDF Belgesi • ${rich.pages} sayfa</div>` : "";
          const textHtml = rich.text ? `<pre class="details-code-preview">${escapeHtml(rich.text)}</pre>` : "";
          if (pageLabel || textHtml) {
            if (textHtml && box) box.classList.add("hidden");
            slot.innerHTML = `${pageLabel}${textHtml}`;
          }
        }
      }
      return;
    }

    if (meta?.type === "folder") {
      const folder = meta.item;
      el.detailsContent.innerHTML = `
        <div class="details-preview-box">${window.PegaIcons.folder("svg-icon")}</div>
        <div>
          <div class="details-title">${escapeHtml(folder.name)}</div>
          <div class="details-subtitle">Dosya Klasörü</div>
        </div>
        <div class="details-actions">
          <button class="btn small accent" data-details-enter="${escapeHtml(folder.path)}">Klasöre Gir</button>
          <button class="btn small" data-details-newtab="${escapeHtml(folder.path)}">Yeni Sekme</button>
          <button class="btn small" data-details-rename="${escapeHtml(folder.path)}">Ad Değiştir</button>
          <button class="btn small" data-details-pin="${escapeHtml(folder.path)}">📌 Sabitle</button>
        </div>
        <div class="details-meta-list">
          <div class="details-meta-row"><span class="details-meta-key">Değiştirilme</span><span class="details-meta-val">${escapeHtml(folder.modified_str)}</span></div>
          <div class="details-meta-row"><span class="details-meta-key">Konum</span><span class="details-meta-val">${escapeHtml(folder.path)}</span></div>
        </div>
      `;
      return;
    }
  }

  el.detailsContent.innerHTML = `
    <div class="details-preview-box">${window.PegaIcons.folder("svg-icon")}</div>
    <div>
      <div class="details-title">${escapeHtml(data?.folder_name || "PegaStack")}</div>
      <div class="details-subtitle">${data ? `${data.total_files} dosya • ${data.total_folders} klasör` : "Yükleniyor..."}</div>
    </div>
    <div class="details-meta-list">
      <div class="details-meta-row"><span class="details-meta-key">Versiyon Grubu</span><span class="details-meta-val">${data?.stack_groups ?? 0} grup</span></div>
      <div class="details-meta-row"><span class="details-meta-key">Toplam Boyut</span><span class="details-meta-val">${escapeHtml(data?.total_size_human || "0 B")}</span></div>
      <div class="details-meta-row"><span class="details-meta-key">Klasör Yolu</span><span class="details-meta-val">${escapeHtml(data?.target_dir || "")}</span></div>
    </div>
  `;
}

async function loadAnchors() {
  const api = getApi();
  if (!api || !api.get_anchors) return;
  const res = await api.get_anchors();
  state.anchors = res.anchors || [];
  state.drives = res.drives || [];
  renderSidebarAnchors();
  renderDrives();
}

function renderSidebarAnchors() {
  const curNorm = normPath(activeTab().path || state.lastData?.target_dir);
  el.anchorList.innerHTML = state.anchors
    .map((a) => {
      const isActive = curNorm && normPath(a.path) === curNorm;
      const unpinBtn = a.locked
        ? ""
        : `<button class="anchor-unpin" data-unpin-path="${escapeHtml(a.path)}" title="Sabitlemeyi kaldır">✕</button>`;
      return `
        <div class="nav-item ${isActive ? "active" : ""}" data-anchor-path="${escapeHtml(a.path)}" data-drop-dir="${escapeHtml(a.path)}" title="${escapeHtml(a.path)} (Orta tık: yeni sekme | Sürükle bırak: taşı)">
          ${window.PegaIcons.anchor(a.icon)}
          <span class="nav-item-label">${escapeHtml(a.label)}</span>
          ${unpinBtn}
        </div>
      `;
    })
    .join("");
}

function renderDrives() {
  const curNorm = normPath(activeTab().path || state.lastData?.target_dir);
  el.driveList.innerHTML = state.drives
    .map((d) => {
      const isActive = curNorm && normPath(d.path) === curNorm;
      return `
        <div class="nav-item ${isActive ? "active" : ""}" data-anchor-path="${escapeHtml(d.path)}" data-drop-dir="${escapeHtml(d.path)}" title="${escapeHtml(d.path)}">
          ${window.PegaIcons.anchor("drive")}
          <span class="nav-item-label">${escapeHtml(d.label)}</span>
        </div>
      `;
    })
    .join("");
}

function renderCategories(counts) {
  const tab = activeTab();
  el.categoryList.innerHTML = CATEGORIES.map((cat) => {
    const count = counts[cat.key] || 0;
    const activeClass = tab.category === cat.key ? "active" : "";
    return `
      <button class="nav-item ${activeClass}" data-cat="${cat.key}">
        <span class="nav-item-label">${cat.label}</span>
        <span class="nav-item-count">${count}</span>
      </button>
    `;
  }).join("");
}

/* =========================================================
   DATA LOADING & LIVE WATCHER
   ========================================================= */
async function loadState(forceRefresh = false) {
  const api = getApi();
  if (!api) return;
  const tab = activeTab();
  const reqId = ++loadStateReqId;
  const expectedTabId = tab.id;

  const data = await api.get_state(
    state.sortBy,
    state.reverse,
    tab.category,
    tab.searchQuery,
    forceRefresh,
    tab.path || null
  );

  // Yarış koruması: eski/geç dönen istek güncel sekmenin üstüne yazmasın
  if (reqId !== loadStateReqId || activeTab().id !== expectedTabId) return;

  state.lastData = data;
  state.lastSignature = data.signature || "";
  if (!tab.path) {
    tab.path = data.target_dir;
    tab.history = [data.target_dir];
    tab.historyIndex = 0;
  }
  tab.title = data.folder_name || "PegaStack";

  el.topSearch.placeholder = `${tab.title} içinde ara... (Ctrl+K)`;
  el.statusSummary.textContent = `${data.visible_rows} öğe • ${data.total_folders} klasör • ${data.stack_groups} versiyon grubu • ${data.total_size_human}`;

  renderTabs();
  renderBreadcrumbs(data.breadcrumbs);
  updateNavButtons();
  renderSidebarAnchors();
  renderDrives();
  renderCategories(data.category_counts || {});
  renderList(data.folders || [], data.stacks || []);

  for (const p of Array.from(tab.selectedPaths)) {
    if (!getItemMeta(p)) tab.selectedPaths.delete(p);
  }
  syncSelectionUI();
  syncCutDimming();
}

function isAnyDropdownOpen() {
  return (
    !el.sortMenu.classList.contains("hidden") ||
    !el.viewMenu.classList.contains("hidden") ||
    !el.themeMenu.classList.contains("hidden")
  );
}

function startDirectoryWatcher() {
  if (watchTimer) clearInterval(watchTimer);
  watchTimer = setInterval(async () => {
    const api = getApi();
    const tab = activeTab();
    if (!api?.get_dir_signature || !tab?.path) return;
    if (
      state.dragPaths.length > 0 ||
      isAnyDropdownOpen() ||
      !el.inputModal.classList.contains("hidden") ||
      !el.contextMenu.classList.contains("hidden") ||
      !el.previewModal.classList.contains("hidden")
    ) {
      return;
    }
    const watchedTabId = tab.id;
    const watchedPath = tab.path;
    try {
      const sig = await api.get_dir_signature(watchedPath);
      if (
        activeTab().id === watchedTabId &&
        activeTab().path === watchedPath &&
        sig &&
        state.lastSignature &&
        sig !== state.lastSignature
      ) {
        await loadState(true);
      }
    } catch {
      // sessiz geç
    }
  }, 2600);
}

/* =========================================================
   LIST & CARD RENDERING
   ========================================================= */
function thumbCacheKey(file) {
  return `${file.path}|${file.modified_ts}`;
}

function buildRowThumb(file) {
  if (file.is_image) {
    const key = thumbCacheKey(file);
    const cached = getThumbCache(key);
    const inner = cached ? `<img src="${cached}" alt="" />` : window.PegaIcons.file(file, "svg-icon");
    const attr = cached ? "" : `data-thumb-path="${escapeHtml(file.path)}" data-thumb-key="${escapeHtml(key)}"`;
    return `<div class="thumb-box clickable" data-action="preview" data-path="${escapeHtml(file.path)}" ${attr} title="Önizlemek için tıkla">${inner}</div>`;
  }
  return `<div class="thumb-box">${window.PegaIcons.file(file, "svg-icon")}</div>`;
}

function buildCardVisual(file, overlayHtml = "") {
  if (file.is_image) {
    const key = thumbCacheKey(file);
    const cached = getThumbCache(key);
    const inner = cached ? `<img src="${cached}" alt="" />` : window.PegaIcons.file(file, "svg-icon");
    const attr = cached ? "" : `data-thumb-path="${escapeHtml(file.path)}" data-thumb-key="${escapeHtml(key)}"`;
    return `<div class="card-visual" ${attr}>${overlayHtml}${inner}</div>`;
  }
  return `<div class="card-visual">${overlayHtml}${window.PegaIcons.file(file, "svg-icon")}</div>`;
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

function buildFolderActionButtons(folder) {
  const pathAttr = escapeHtml(folder.path);
  return `
    <button class="icon-btn" data-folder-newtab="${pathAttr}" title="Yeni Sekmede Aç">⧉</button>
    <button class="icon-btn" data-folder-pin="${pathAttr}" title="Sol Menüye Sabitle">📌</button>
    <button class="icon-btn" data-action="reveal" data-path="${pathAttr}" title="Explorer'da Göster">📁</button>
  `;
}

function renderTableList(folders, stacks, fileLookup, folderLookup, stackLookup) {
  const tab = activeTab();

  const foldersHtml = folders
    .map((d) => {
      folderLookup.set(d.path, d);
      const pAttr = escapeHtml(d.path);
      return `
        <div class="row-main folder-row" draggable="true" data-item-type="folder" data-path="${pAttr}" data-drop-dir="${pAttr}">
          <div class="col-name">
            <button class="select-circle" data-select-path="${pAttr}" title="Seç / Bırak" aria-label="Seç"></button>
            <div class="thumb-box">${window.PegaIcons.folder("svg-icon")}</div>
            <span class="file-title" title="${escapeHtml(d.name)}">${escapeHtml(d.name)}</span>
          </div>
          <div class="col-cat"><span class="cat-badge folder-badge">Klasör</span></div>
          <div class="col-size">—</div>
          <div class="col-date">${escapeHtml(d.created_str)}</div>
          <div class="col-date">${escapeHtml(d.modified_str)}</div>
          <div class="col-actions">${buildFolderActionButtons(d)}</div>
        </div>
      `;
    })
    .join("");

  const stacksHtml = stacks
    .map((entry) => {
      if (!entry.is_stack) {
        const f = entry.file;
        fileLookup.set(f.path, f);
        const pAttr = escapeHtml(f.path);
        return `
          <div class="row-main" draggable="true" data-item-type="file" data-path="${pAttr}">
            <div class="col-name">
              <button class="select-circle" data-select-path="${pAttr}" title="Seç / Bırak" aria-label="Seç"></button>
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
      const isOpen = tab.openStacks.has(stackId);
      stackLookup.set(stackId, entry.items.map((i) => i.path));

      const childrenHtml = entry.items
        .map((child) => {
          fileLookup.set(child.path, child);
          const cpAttr = escapeHtml(child.path);
          return `
            <div class="row-main child-row" draggable="true" data-item-type="file" data-path="${cpAttr}">
              <div class="col-name">
                <button class="select-circle" data-select-path="${cpAttr}" title="Seç / Bırak" aria-label="Seç"></button>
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
              <button class="select-circle" data-select-stack="${escapeHtml(stackId)}" title="Gruptaki tüm sürümleri seç / bırak" aria-label="Grubu seç"></button>
              <span class="chevron" data-expand-only="${escapeHtml(stackId)}">▶</span>
              <span class="stack-pill" data-expand-only="${escapeHtml(stackId)}">x${entry.count}</span>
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

  return foldersHtml + stacksHtml;
}

function buildFolderCard(folder) {
  const isTiles = state.viewMode === "tiles";
  const pAttr = escapeHtml(folder.path);
  const circle = `<button class="select-circle card-select-circle" data-select-path="${pAttr}" title="Seç / Bırak" aria-label="Seç"></button>`;

  if (isTiles) {
    return `
      <div class="grid-card folder-card" draggable="true" data-item-type="folder" data-path="${pAttr}" data-drop-dir="${pAttr}">
        ${circle}
        <div class="card-visual">${window.PegaIcons.folder("svg-icon")}</div>
        <div class="card-info">
          <div class="card-title" title="${escapeHtml(folder.name)}">${escapeHtml(folder.name)}</div>
          <div class="card-meta">
            <span>Klasör</span>
            <span>${escapeHtml(folder.modified_str.slice(0, 10))}</span>
          </div>
          <div class="tile-actions">${buildFolderActionButtons(folder)}</div>
        </div>
      </div>
    `;
  }
  return `
    <div class="grid-card folder-card" draggable="true" data-item-type="folder" data-path="${pAttr}" data-drop-dir="${pAttr}">
      ${circle}
      <div class="card-hover-actions">${buildFolderActionButtons(folder)}</div>
      <div class="card-visual">${window.PegaIcons.folder("svg-icon")}</div>
      <div class="card-info">
        <div class="card-title" title="${escapeHtml(folder.name)}">${escapeHtml(folder.name)}</div>
        <div class="card-meta">
          <span>Klasör</span>
          <span>${escapeHtml(folder.modified_str.slice(0, 10))}</span>
        </div>
      </div>
    </div>
  `;
}

function buildSingleCard(file, versionLabel = "") {
  const isTiles = state.viewMode === "tiles";
  const pAttr = escapeHtml(file.path);
  const circle = `<button class="select-circle card-select-circle" data-select-path="${pAttr}" title="Seç / Bırak" aria-label="Seç"></button>`;

  if (isTiles) {
    return `
      <div class="grid-card" draggable="true" data-item-type="file" data-path="${pAttr}">
        ${circle}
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
    <div class="grid-card" draggable="true" data-item-type="file" data-path="${pAttr}">
      ${circle}
      <div class="card-hover-actions">${buildActionButtons(file)}</div>
      ${buildCardVisual(file, verBadge)}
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

function renderCardGrid(folders, stacks, fileLookup, folderLookup, stackLookup) {
  const isTiles = state.viewMode === "tiles";
  const tab = activeTab();

  const foldersHtml = folders
    .map((d) => {
      folderLookup.set(d.path, d);
      return buildFolderCard(d);
    })
    .join("");

  const stacksHtml = stacks
    .map((entry) => {
      if (!entry.is_stack) {
        const f = entry.file;
        fileLookup.set(f.path, f);
        return buildSingleCard(f);
      }

      const stackId = `${entry.title.toLowerCase()}__${entry.ext}`;
      const isOpen = tab.openStacks.has(stackId);
      stackLookup.set(stackId, entry.items.map((i) => i.path));

      const leadFile = entry.items[0];
      const cornerPill = isTiles
        ? ""
        : `<span class="stack-pill card-badge-corner" data-expand-only="${escapeHtml(stackId)}" title="Grubu aç/kapat"><span class="chevron">▶</span> x${entry.count}</span>`;

      const childrenHtml = entry.items
        .map((child) => {
          fileLookup.set(child.path, child);
          return buildSingleCard(child, child.version_label);
        })
        .join("");

      const leadVisual = buildCardVisual(leadFile, cornerPill);
      const stackCircle = `<button class="select-circle card-select-circle" data-select-stack="${escapeHtml(stackId)}" title="Gruptaki tüm sürümleri seç / bırak" aria-label="Grubu seç"></button>`;

      return `
        <div class="stack-group grid-stack ${isOpen ? "open" : ""}" data-stack-id="${escapeHtml(stackId)}">
          <div class="grid-card stack-card-header" data-toggle-stack="${escapeHtml(stackId)}">
            ${stackCircle}
            ${leadVisual}
            <div class="card-info">
              <div class="card-title-row">
                ${isTiles || isOpen ? `<span class="chevron" data-expand-only="${escapeHtml(stackId)}">▶</span><span class="stack-pill" data-expand-only="${escapeHtml(stackId)}">x${entry.count}</span>` : ""}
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

  return foldersHtml + stacksHtml;
}

function renderList(folders, stacks) {
  if (!folders.length && !stacks.length) {
    el.fileList.innerHTML = `<div class="empty-state">Bu klasörde eşleşen öğe bulunamadı.</div>`;
    el.fileList._fileLookup = new Map();
    el.fileList._folderLookup = new Map();
    el.fileList._stackLookup = new Map();
    return;
  }

  const fileLookup = new Map();
  const folderLookup = new Map();
  const stackLookup = new Map();
  el.fileList.innerHTML = isTableView()
    ? renderTableList(folders, stacks, fileLookup, folderLookup, stackLookup)
    : renderCardGrid(folders, stacks, fileLookup, folderLookup, stackLookup);

  el.fileList._fileLookup = fileLookup;
  el.fileList._folderLookup = folderLookup;
  el.fileList._stackLookup = stackLookup;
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

        const cachedUri = cacheKey ? getThumbCache(cacheKey) : null;
        if (cachedUri) {
          injectThumbImage(box, cachedUri);
          return;
        }

        const res = await api.get_thumbnail(path, 480);
        if (res && res.ok && res.data_uri) {
          if (cacheKey) setThumbCache(cacheKey, res.data_uri);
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

/* =========================================================
   FILE OPERATIONS
   ========================================================= */
function promptCreateFolder() {
  const tab = activeTab();
  if (!tab?.path) return;
  openInputModal({
    title: "Yeni Klasör Oluştur",
    hint: tab.path,
    initialValue: "Yeni Klasör",
    confirmText: "Oluştur",
    onSubmit: async (name) => {
      const res = await getApi()?.create_folder(tab.path, name);
      if (res?.ok) {
        showToast("Klasör oluşturuldu.");
        await loadState(true);
        if (res.path) setSelectionSingle(res.path);
      } else {
        showToast(res?.error || "Klasör oluşturulamadı.");
      }
    },
  });
}

function promptRename(itemPath) {
  const meta = getItemMeta(itemPath);
  if (!meta) return;
  openInputModal({
    title: "Yeniden Adlandır",
    hint: meta.type === "folder" ? "Klasör adını düzenleyin" : "Dosya adını düzenleyin",
    initialValue: meta.item.name,
    confirmText: "Kaydet",
    selectStem: meta.type === "file",
    onSubmit: async (newName) => {
      const res = await getApi()?.rename_item(itemPath, newName);
      if (res?.ok) {
        if (!res.unchanged) {
          showToast("Yeniden adlandırıldı.");
          await loadState(true);
          if (res.new_path) setSelectionSingle(res.new_path);
        }
      } else {
        showToast(res?.error || "Yeniden adlandırılamadı.");
      }
    },
  });
}

function promptZipSelection(paths) {
  const list = paths && paths.length ? paths : getSelectedList();
  if (!list.length) return;
  const firstMeta = getItemMeta(list[0]);
  const defaultName =
    list.length === 1 && firstMeta
      ? `${firstMeta.item.stem || firstMeta.item.name}.zip`
      : `${activeTab().title || "arsiv"}_secim.zip`;

  openInputModal({
    title: "Zip Arşivi Oluştur",
    hint: `${list.length} öğe bu klasörde sıkıştırılacak`,
    initialValue: defaultName,
    confirmText: "Sıkıştır",
    selectStem: true,
    onSubmit: async (archiveName) => {
      const res = await getApi()?.zip_items(list, activeTab().path, archiveName);
      if (res?.ok) {
        showToast(`${res.name} oluşturuldu (${res.count} dosya).`);
        await loadState(true);
        if (res.path) setSelectionSingle(res.path);
      } else {
        showToast(res?.error || "Zip oluşturulamadı.");
      }
    },
  });
}

async function pasteClipboardIntoDir(destDir) {
  if (!destDir || !state.clipboard.paths.length) return;
  const mode = state.clipboard.mode || "copy";
  const res = await getApi()?.paste_items(state.clipboard.paths, destDir, mode);
  if (res?.ok) {
    showToast(`${res.count} öğe ${mode === "cut" ? "taşındı" : "yapıştırıldı"}.`);
    if (mode === "cut") {
      state.clipboard = { mode: null, paths: [] };
    }
    await loadState(true);
  } else {
    showToast(res?.errors?.[0] || res?.error || "Yapıştırma tamamlanamadı.");
  }
}

async function pasteClipboardIntoActiveDir() {
  await pasteClipboardIntoDir(activeTab()?.path);
}

async function copyPathToSystemClipboard(paths) {
  const text = paths.join("\n");
  try {
    await navigator.clipboard.writeText(text);
    showToast(paths.length > 1 ? `${paths.length} yol panoya kopyalandı.` : "Dosya yolu kopyalandı.");
  } catch {
    showToast("Yol panoya kopyalanamadı.");
  }
}

async function handleBatchDelete(paths) {
  const list = paths && paths.length ? paths : getSelectedList();
  if (!list.length) return;
  const res = await getApi()?.delete_items(list);
  if (res?.ok) {
    showToast(`${res.count} öğe geri dönüşüm kutusuna atıldı.`);
    if (state.currentPreviewFile && list.includes(state.currentPreviewFile.path)) closePreviewModal();
    activeTab().selectedPaths.clear();
    activeTab().selectionMode = false;
    await loadState(true);
    if (state.toolsOpen) {
      await renderActiveToolTab();
    }
  } else {
    showToast(res?.errors?.[0] || "Silinemedi.");
  }
}

async function handleBatchMoveDialog(paths) {
  const list = paths && paths.length ? paths : getSelectedList();
  if (!list.length) return;
  const res = await getApi()?.move_items_dialog(list, activeTab().path);
  if (res?.ok) {
    showToast(`${res.count} öğe taşındı.`);
    activeTab().selectedPaths.clear();
    activeTab().selectionMode = false;
    await loadState(true);
  } else if (res && !res.cancelled && (res.errors?.[0] || res.error)) {
    showToast(res.errors?.[0] || res.error);
  }
}

async function handleDropMove(paths, destDir) {
  if (!paths.length || !destDir) return;
  const filtered = paths.filter((p) => normPath(p) !== normPath(destDir));
  if (!filtered.length) return;
  const res = await getApi()?.move_items_to_dir(filtered, destDir);
  if (res?.ok) {
    showToast(`${res.count} öğe taşındı.`);
    activeTab().selectedPaths.clear();
    activeTab().selectionMode = false;
    await loadState(true);
  } else if (res?.errors?.[0]) {
    showToast(res.errors[0]);
  }
}

async function openPreviewModal(filePath, fallbackFile = null) {
  const api = getApi();
  const file =
    fallbackFile ||
    el.fileList._fileLookup?.get(filePath) ||
    el.toolsBody?._dupeFileLookup?.get(filePath) ||
    (filePath
      ? {
          path: filePath,
          name: filePath.split(/[\\/]/).pop() || filePath,
          size_human: "",
          created_str: "",
          modified_str: "",
        }
      : null);
  if (!api || !file) return;

  state.currentPreviewFile = file;
  el.previewTitle.textContent = file.name;
  el.previewMeta.textContent = file.size_human
    ? `${file.size_human} • Oluşturma: ${file.created_str} • Düzenleme: ${file.modified_str}`
    : file.path;
  el.previewImg.src = "";
  el.previewModal.classList.remove("hidden");

  const res = await api.get_full_preview(file.path);
  if (state.currentPreviewFile?.path !== file.path) return;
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

  if (action === "preview") return openPreviewModal(filePath);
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
  if (action === "move") return handleBatchMoveDialog([filePath]);
  if (action === "delete") return handleBatchDelete([filePath]);
}

function setViewMode(mode) {
  if (!VALID_VIEWS.includes(mode) || state.viewMode === mode) return;
  state.viewMode = mode;
  localStorage.setItem("pegastack_view", mode);
  syncControlsUI();
  if (state.lastData) {
    renderList(state.lastData.folders || [], state.lastData.stacks || []);
    syncSelectionUI();
    syncCutDimming();
  }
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

/* =========================================================
   RIGHT-CLICK CONTEXT MENU
   ========================================================= */
function showContextMenu(x, y, items) {
  el.contextMenu.innerHTML = items
    .map((item, idx) => {
      if (item.sep) return `<div class="ctx-sep"></div>`;
      const cls = item.danger ? "ctx-item danger" : "ctx-item";
      const kbd = item.kbd ? `<span class="menu-kbd">${escapeHtml(item.kbd)}</span>` : "";
      return `<button class="${cls}" data-ctx-idx="${idx}" ${item.disabled ? "disabled" : ""}><span>${escapeHtml(item.label)}</span>${kbd}</button>`;
    })
    .join("");

  el.contextMenu._handlers = items;
  el.contextMenu.classList.remove("hidden");

  const rect = el.contextMenu.getBoundingClientRect();
  const left = Math.min(x, window.innerWidth - rect.width - 10);
  const top = Math.min(y, window.innerHeight - rect.height - 10);
  el.contextMenu.style.left = `${Math.max(8, left)}px`;
  el.contextMenu.style.top = `${Math.max(8, top)}px`;
}

function openFileListContextMenu(e) {
  e.preventDefault();
  closeDropdowns();

  const tab = activeTab();

  // Versiyon grubuna sağ tık
  const stackHeader = e.target.closest("[data-toggle-stack]");
  if (stackHeader) {
    const stackId = stackHeader.dataset.toggleStack;
    const childPaths = el.fileList._stackLookup?.get(stackId) || [];
    if (childPaths.length) {
      const anySelected = childPaths.some((p) => tab.selectedPaths.has(p));
      if (!anySelected && !tab.selectionMode) {
        tab.selectedPaths = new Set(childPaths);
        tab.lastSelectedKey = `stack:${stackId}`;
        syncSelectionUI();
      }
      const selected = getSelectedList();
      const stackMenu = [
        {
          label: tab.openStacks.has(stackId) ? "Grubu Daralt" : "Grubu Genişlet",
          action: () => {
            if (tab.openStacks.has(stackId)) tab.openStacks.delete(stackId);
            else tab.openStacks.add(stackId);
            renderList(state.lastData.folders || [], state.lastData.stacks || []);
            syncSelectionUI();
          },
        },
        tab.selectionMode
          ? { label: "✕ Seçimi Bitir", kbd: "Esc", action: clearSelection }
          : {
              label: "✓ Çoklu Seçim Başlat",
              kbd: "Ctrl+Tık",
              action: () => startMultiSelectionWithPaths(childPaths, `stack:${stackId}`),
            },
        {
          label: `🧹 Eski Sürümleri Temizle (${Math.max(0, childPaths.length - 1)} eski)`,
          action: () => pruneSingleStack(stackId),
        },
        { sep: true },
        { label: `Kopyala (${selected.length})`, kbd: "Ctrl+C", action: () => setClipboard("copy", selected) },
        { label: `Kes (${selected.length})`, kbd: "Ctrl+X", action: () => setClipboard("cut", selected) },
        { label: "Zip Arşivi Oluştur", action: () => promptZipSelection(selected) },
        { label: "Başka Klasöre Taşı…", action: () => handleBatchMoveDialog(selected) },
        { sep: true },
        { label: `Geri Dönüşüme At (${selected.length})`, kbd: "Del", danger: true, action: () => handleBatchDelete(selected) },
      ];
      showContextMenu(e.clientX, e.clientY, stackMenu);
      return;
    }
  }

  const itemEl = e.target.closest("[data-item-type][data-path]");
  if (!itemEl) {
    const hasClip = state.clipboard.paths.length > 0;
    const emptyMenu = [
      { label: "+ Yeni Klasör", kbd: "Ctrl+Shift+N", action: promptCreateFolder },
      { label: "Yapıştır", kbd: "Ctrl+V", disabled: !hasClip, action: pasteClipboardIntoActiveDir },
      { sep: true },
      { label: "Tümünü Seç", kbd: "Ctrl+A", action: selectAllVisible },
    ];
    if (tab.selectionMode) {
      emptyMenu.push({ label: "✕ Seçimi Bitir", kbd: "Esc", action: clearSelection });
    }
    emptyMenu.push(
      { label: "Klasörü Sabitle", action: () => el.pinCurrentBtn.click() },
      { label: "Yenile", kbd: "F5", action: () => loadState(true) }
    );
    showContextMenu(e.clientX, e.clientY, emptyMenu);
    return;
  }

  const clickedPath = itemEl.dataset.path;
  if (!tab.selectedPaths.has(clickedPath)) {
    if (tab.selectionMode) {
      startMultiSelectionWithPaths([clickedPath], clickedPath);
    } else {
      setSelectionSingle(clickedPath);
    }
  }

  const selected = getSelectedList();
  const single = selected.length === 1;
  const meta = getItemMeta(clickedPath);
  const menu = [];

  const hasClip = state.clipboard.paths.length > 0;

  if (single && meta?.type === "folder") {
    menu.push(
      { label: "Klasöre Gir", kbd: "Enter", action: () => navigateActiveTab(clickedPath, true) },
      { label: "Yeni Sekmede Aç", action: () => openNewTab(clickedPath, true) },
      {
        label: "Sol Menüye Sabitle",
        action: async () => {
          const res = await getApi()?.pin_folder(clickedPath);
          if (res?.ok) {
            state.anchors = res.anchors || [];
            renderSidebarAnchors();
            showToast("Klasör sabitlendi.");
          } else if (res?.error) showToast(res.error);
        },
      }
    );
    if (hasClip) {
      menu.push({ label: "Bu Klasöre Yapıştır", action: () => pasteClipboardIntoDir(clickedPath) });
    }
    menu.push({ sep: true });
  } else if (single && meta?.type === "file") {
    menu.push({ label: "Sistemde Aç", kbd: "Enter", action: () => handleAction("open", clickedPath) });
    if (meta.item.is_image) {
      menu.push({ label: "Görseli Önizle", action: () => openPreviewModal(clickedPath) });
    }
    menu.push(
      { label: "Explorer'da Göster", action: () => handleAction("reveal", clickedPath) },
      { sep: true }
    );
  }

  menu.push(
    tab.selectionMode
      ? { label: "✕ Seçimi Bitir", kbd: "Esc", action: clearSelection }
      : {
          label: "✓ Çoklu Seçim Başlat",
          kbd: "Ctrl+Tık",
          action: () => startMultiSelectionWithPaths([clickedPath], clickedPath),
        },
    { sep: true },
    { label: single ? "Kopyala" : `Kopyala (${selected.length})`, kbd: "Ctrl+C", action: () => setClipboard("copy", selected) },
    { label: single ? "Kes" : `Kes (${selected.length})`, kbd: "Ctrl+X", action: () => setClipboard("cut", selected) },
    { label: "Yapıştır", kbd: "Ctrl+V", disabled: !hasClip, action: pasteClipboardIntoActiveDir },
    { label: "Yolu Kopyala", action: () => copyPathToSystemClipboard(selected) },
    { sep: true }
  );

  if (single) {
    menu.push({ label: "Yeniden Adlandır", kbd: "F2", action: () => promptRename(clickedPath) });
  }

  menu.push(
    { label: "Zip Arşivi Oluştur", action: () => promptZipSelection(selected) },
    { label: "Başka Klasöre Taşı…", action: () => handleBatchMoveDialog(selected) },
    { sep: true },
    {
      label: single ? "Geri Dönüşüme At" : `Geri Dönüşüme At (${selected.length})`,
      kbd: "Del",
      danger: true,
      action: () => handleBatchDelete(selected),
    }
  );

  showContextMenu(e.clientX, e.clientY, menu);
}

/* =========================================================
   AI STATUS & CONTEXT SEARCH DRAWER
   ========================================================= */
function stopAiStatusPolling() {
  if (aiPollTimer) {
    clearTimeout(aiPollTimer);
    aiPollTimer = null;
  }
}

async function refreshAiStatus() {
  const api = getApi();
  if (!api || !api.get_ai_status) return;
  stopAiStatusPolling();

  try {
    const st = await api.get_ai_status();
    if (!st.fastembed_installed) {
      el.chatEngineStatus.textContent = "Tam Metin Modu";
      el.statusAiBadge.textContent = "Tam Metin";
      return;
    }

    if (st.state === "loading") {
      el.chatEngineStatus.textContent = "ONNX modeli yükleniyor...";
      el.statusAiBadge.textContent = "ONNX yükleniyor...";
      aiPollTimer = setTimeout(refreshAiStatus, 1400);
    } else if (st.state === "indexing") {
      el.chatEngineStatus.textContent = `ONNX indeksleniyor (${st.progress}/${st.total})...`;
      el.statusAiBadge.textContent = `ONNX ${st.progress}/${st.total}`;
      aiPollTimer = setTimeout(refreshAiStatus, 1000);
    } else if (st.state === "error") {
      el.chatEngineStatus.textContent = "ONNX hatası • Tam metin aktif";
      el.statusAiBadge.textContent = "Tam Metin";
    } else if (st.indexed_count > 0) {
      el.chatEngineStatus.textContent = `ONNX Hibrit • ${st.indexed_count} indeksli`;
      el.statusAiBadge.textContent = `ONNX • ${st.indexed_count} indeksli`;
    } else {
      el.chatEngineStatus.textContent = "ONNX CPU hazırlanıyor...";
      el.statusAiBadge.textContent = "ONNX hazır";
    }
  } catch {
    el.chatEngineStatus.textContent = "ONNX CPU";
  }
}

function toggleChat(forceState = null) {
  state.chatOpen = forceState === null ? !state.chatOpen : forceState;
  el.chatDrawer.classList.toggle("hidden", !state.chatOpen);
  syncControlsUI();

  if (state.chatOpen) {
    refreshAiStatus();
    if (!el.chatMessages.children.length) {
      appendBotMessage(
        "Selam! Aktif klasörde veya tüm sabitli (Anchor) klasörlerde hibrit ONNX araması yapabilirsin.",
        []
      );
    }
    el.chatInput.focus();
  } else {
    stopAiStatusPolling();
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
  wrap.innerHTML = `<div class="chat-bubble loading">Aranıyor...</div>`;
  el.chatMessages.appendChild(wrap);
  el.chatMessages.scrollTop = el.chatMessages.scrollHeight;
  return wrap;
}

function appendBotMessage(reply, matches = []) {
  const wrap = document.createElement("div");
  wrap.className = "chat-msg bot";

  const cardsHtml = matches.length
    ? `<div class="chat-results">${matches
        .map((m) => {
          const isDir = Boolean(m.is_dir || m.category === "Klasör");
          const folderTag = state.chatScope === "anchors" && m.folder_name ? ` • ${m.folder_name}` : "";
          const namePrefix = isDir ? "📁 " : "";
          const openTitle = isDir ? "Klasöre Gir" : "Sistemde Aç";
          return `
            <div class="chat-file-card" data-jump-path="${escapeHtml(m.path)}" data-jump-parent="${escapeHtml(m.parent_dir || "")}" data-is-dir="${isDir ? "1" : "0"}" title="Klasöre git ve odaklan">
              <div class="chat-file-main">
                <div class="chat-file-name">${namePrefix}${escapeHtml(m.name)}</div>
                <div class="chat-file-meta">${escapeHtml(m.size_human)} • ${escapeHtml(m.category)} • ${escapeHtml(m.modified_str)}${escapeHtml(folderTag)}</div>
                <div class="chat-file-reason">${escapeHtml(m.reason)}</div>
              </div>
              <div class="chat-file-btns">
                <button class="icon-btn" data-chat-action="${isDir ? "enter" : "open"}" data-path="${escapeHtml(m.path)}" title="${openTitle}">↗</button>
                <button class="icon-btn" data-chat-action="reveal" data-path="${escapeHtml(m.path)}" title="Explorer'da Göster">📁</button>
              </div>
            </div>
          `;
        })
        .join("")}</div>`
    : "";

  wrap.innerHTML = `<div class="chat-bubble">${escapeHtml(reply)}</div>${cardsHtml}`;
  el.chatMessages.appendChild(wrap);
  el.chatMessages.scrollTop = el.chatMessages.scrollHeight;
}

async function sendChatQuery(rawQuery) {
  const query = (rawQuery || "").trim();
  const api = getApi();
  if (!query || !api || state.chatBusy) return;

  state.chatBusy = true;
  const submitBtn = el.chatForm.querySelector('button[type="submit"]');
  el.chatInput.disabled = true;
  if (submitBtn) submitBtn.disabled = true;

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
    const res = await api.context_search(query, llmPayload, state.chatScope, activeTab().path || null);
    loader.remove();
    appendBotMessage(res?.reply || "Bir sonuç dönmedi.", res?.matches || []);
    refreshAiStatus();
  } catch (err) {
    loader.remove();
    appendBotMessage(`Arama sırasında hata oluştu: ${err}`, []);
  } finally {
    state.chatBusy = false;
    el.chatInput.disabled = false;
    if (submitBtn) submitBtn.disabled = false;
    if (state.chatOpen) el.chatInput.focus();
  }
}

async function jumpToFile(filePath, parentDir = "") {
  const tab = activeTab();
  if (parentDir && normPath(parentDir) !== normPath(tab.path)) {
    await navigateActiveTab(parentDir, true);
  }

  const hasVisible =
    el.fileList._fileLookup?.has(filePath) || el.fileList._folderLookup?.has(filePath);
  if (!hasVisible) {
    tab.category = "All";
    tab.searchQuery = "";
    syncTabInputs();
    await loadState(false);
  }

  for (const entry of state.lastData?.stacks || []) {
    if (entry.is_stack && entry.items.some((i) => i.path === filePath)) {
      const stackId = `${entry.title.toLowerCase()}__${entry.ext}`;
      if (!tab.openStacks.has(stackId)) {
        tab.openStacks.add(stackId);
        renderList(state.lastData.folders || [], state.lastData.stacks || []);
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
    showToast("Dosya listede bulunamadı.");
    return;
  }

  setSelectionSingle(filePath);
  targetNode.scrollIntoView({ behavior: "smooth", block: "center" });
  targetNode.classList.remove("flash-highlight");
  void targetNode.offsetWidth;
  targetNode.classList.add("flash-highlight");
}

/* =========================================================
   FAZ 2: PEGSTACK AKILLI ARAÇLAR (Dupe / Prune / X-Ray / Tidy)
   ========================================================= */
async function pruneSingleStack(stackId) {
  const api = getApi();
  if (!api?.prune_stacks || !stackId) return;
  const res = await api.prune_stacks(activeTab().path || null, stackId);
  if (res?.ok) {
    showToast(`${res.count} eski sürüm geri dönüşüme atıldı (${res.reclaimable_human} kazanıldı).`);
    await loadState(true);
    if (state.toolsOpen && state.activeToolTab === "prune") {
      await renderActiveToolTab();
    }
  } else {
    showToast(res?.error || res?.errors?.[0] || "Temizlenecek eski sürüm yok.");
  }
}

function openToolsModal(tabName = "dupe") {
  state.toolsOpen = true;
  state.activeToolTab = tabName;
  el.toolsModal.classList.remove("hidden");
  el.toolsSubtitle.textContent = activeTab().path || state.lastData?.target_dir || "";
  syncToolsTabsUI();
  renderActiveToolTab();
}

function closeToolsModal() {
  state.toolsOpen = false;
  el.toolsModal.classList.add("hidden");
}

function syncToolsTabsUI() {
  el.toolsTabBar.querySelectorAll("[data-tool-tab]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.toolTab === state.activeToolTab);
  });
}

async function renderActiveToolTab() {
  if (!state.toolsOpen) return;
  const reqId = ++toolTabReqId;
  const expectedTab = state.activeToolTab;
  el.toolsSubtitle.textContent = activeTab().path || state.lastData?.target_dir || "";
  el.toolsBody.innerHTML = `<div class="tool-empty">Taranıyor, lütfen bekleyin...</div>`;

  try {
    if (expectedTab === "dupe") await renderDupeTab(reqId);
    else if (expectedTab === "prune") await renderPruneTab(reqId);
    else if (expectedTab === "xray") await renderXrayTab(reqId);
    else if (expectedTab === "tidy") await renderTidyTab(reqId);
  } catch (err) {
    if (reqId !== toolTabReqId || !state.toolsOpen) return;
    el.toolsBody.innerHTML = `<div class="tool-empty">Araç yüklenirken hata oluştu: ${escapeHtml(err)}</div>`;
  }
}

async function renderDupeTab(reqId) {
  const api = getApi();
  if (!api?.scan_duplicates) return;
  const data = await api.scan_duplicates(activeTab().path || null, state.dupeHamming);
  if (reqId !== toolTabReqId || !state.toolsOpen || state.activeToolTab !== "dupe") return;

  const exactGroups = data.exact_groups || [];
  const visualGroups = data.visual_groups || [];
  const allExactTrash = exactGroups.flatMap((g) => g.trash_paths || []);

  const groupTrashMap = new Map();
  const dupeFileLookup = new Map();
  exactGroups.forEach((g) => {
    groupTrashMap.set(`exact_${g.id}`, g.trash_paths || []);
    (g.items || []).forEach((it) => dupeFileLookup.set(it.path, it));
  });
  visualGroups.forEach((g) => {
    groupTrashMap.set(`vis_${g.id}`, g.trash_paths || []);
    (g.items || []).forEach((it) => dupeFileLookup.set(it.path, it));
  });
  el.toolsBody._dupeGroupTrash = groupTrashMap;
  el.toolsBody._dupeAllExactTrash = allExactTrash;
  el.toolsBody._dupeFileLookup = dupeFileLookup;

  const summaryHtml = `
    <div class="tool-group-card">
      <div class="tool-group-head">
        <div class="tool-group-title">
          <span>${data.scanned_files || 0} dosya tarandı</span>
          <span class="cat-badge">${exactGroups.length} birebir • ${visualGroups.length} benzer görsel</span>
          <span class="tool-badge-keep">Kazanılabilir: ${escapeHtml(data.total_reclaimable_human || "0 B")}</span>
        </div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <label style="font-size:11.5px;color:var(--muted);display:inline-flex;align-items:center;gap:6px;">
            Görsel Hassasiyet:
            <select id="dupeHammingSelect" class="hamming-select">
              <option value="4" ${state.dupeHamming === 4 ? "selected" : ""}>Çok Sıkı (4)</option>
              <option value="8" ${state.dupeHamming === 8 ? "selected" : ""}>Dengeli (8)</option>
              <option value="12" ${state.dupeHamming === 12 ? "selected" : ""}>Esnek (12)</option>
            </select>
          </label>
          ${
            allExactTrash.length
              ? `<button class="btn small danger" data-tool-action="dupe-trash-all-exact">🗑 Tüm Birebir Kopyaları At (${allExactTrash.length})</button>`
              : ""
          }
        </div>
      </div>
    </div>
  `;

  if (!exactGroups.length && !visualGroups.length) {
    el.toolsBody.innerHTML =
      summaryHtml +
      `<div class="tool-empty">Tertemiz! Bu klasörde birebir kopya veya benzer görsel bulunamadı.</div>`;
    return;
  }

  let exactHtml = "";
  if (exactGroups.length) {
    exactHtml =
      `<div class="tool-section-title">Birebir Kopyalar (${exactGroups.length} grup • ${escapeHtml(data.exact_reclaimable_human)})</div>` +
      exactGroups
        .map((g) => {
          const rows = g.items
            .map((item, idx) => {
              const isKeep = idx === 0;
              return `
                <div class="tool-item-row">
                  <div class="tool-item-info">
                    <span class="${isKeep ? "tool-badge-keep" : "tool-badge-trash"}">${isKeep ? "TUTULACAK" : "KOPYA"}</span>
                    <div class="tool-item-text">
                      <div class="tool-item-name" title="${escapeHtml(item.name)}">${escapeHtml(item.name)}</div>
                      <div class="tool-item-meta">${escapeHtml(item.size_human)} • ${escapeHtml(item.modified_str)}</div>
                    </div>
                  </div>
                  <div style="display:flex;gap:4px;">
                    <button class="icon-btn" data-tool-focus="${escapeHtml(item.path)}" title="Listede Göster">◎</button>
                    <button class="icon-btn" data-tool-reveal="${escapeHtml(item.path)}" title="Explorer'da Göster">📁</button>
                    ${
                      !isKeep
                        ? `<button class="icon-btn danger" data-tool-trash-one="${escapeHtml(item.path)}" title="Çöpe At">🗑</button>`
                        : ""
                    }
                  </div>
                </div>
              `;
            })
            .join("");

          return `
            <div class="tool-group-card">
              <div class="tool-group-head">
                <div class="tool-group-title">
                  <span>x${g.count} Birebir Dosya</span>
                  <span class="cat-badge">${escapeHtml(g.size_human)} / adet</span>
                  <span class="tool-badge-trash">Boşa: ${escapeHtml(g.reclaimable_human)}</span>
                </div>
                <button class="btn small danger" data-tool-trash-group="exact_${escapeHtml(g.id)}">Kopyaları Çöpe At (${g.trash_paths.length})</button>
              </div>
              <div class="tool-item-list">${rows}</div>
            </div>
          `;
        })
        .join("");
  }

  let visualHtml = "";
  if (visualGroups.length) {
    visualHtml =
      `<div class="tool-section-title">Benzer Görseller (${visualGroups.length} grup • ${escapeHtml(data.visual_reclaimable_human)})</div>` +
      visualGroups
        .map((g) => {
          const cards = g.items
            .map((item, idx) => {
              const isKeep = idx === 0;
              const key = thumbCacheKey(item);
              const cached = getThumbCache(key);
              const thumbInner = cached
                ? `<img src="${cached}" alt="" />`
                : window.PegaIcons.file(item, "svg-icon");
              const lazyAttr = cached
                ? ""
                : `data-dupe-thumb="${escapeHtml(item.path)}" data-dupe-thumb-key="${escapeHtml(key)}"`;
              return `
                <div class="visual-dupe-item ${isKeep ? "keep" : ""}">
                  <div class="visual-dupe-thumb" ${lazyAttr}>
                    <span class="${isKeep ? "tool-badge-keep" : "tool-badge-trash"}">${isKeep ? "EN İYİSİ" : "BENZER"}</span>
                    ${thumbInner}
                  </div>
                  <div class="visual-dupe-meta">
                    <div class="tool-item-name" title="${escapeHtml(item.name)}">${escapeHtml(item.name)}</div>
                    <div class="tool-item-meta">${item.width}×${item.height} • ${escapeHtml(item.size_human)}</div>
                    <div style="display:flex;justify-content:flex-end;gap:4px;margin-top:4px;">
                      <button class="icon-btn" data-tool-preview="${escapeHtml(item.path)}" title="Önizle">👁</button>
                      <button class="icon-btn" data-tool-focus="${escapeHtml(item.path)}" title="Listede Göster">◎</button>
                      ${
                        !isKeep
                          ? `<button class="icon-btn danger" data-tool-trash-one="${escapeHtml(item.path)}" title="Çöpe At">🗑</button>`
                          : ""
                      }
                    </div>
                  </div>
                </div>
              `;
            })
            .join("");

          return `
            <div class="tool-group-card">
              <div class="tool-group-head">
                <div class="tool-group-title">
                  <span>%${g.similarity_pct} Benzer Görsel Grubu (x${g.count})</span>
                  <span class="tool-badge-trash">Kazanılabilir: ${escapeHtml(g.reclaimable_human)}</span>
                </div>
                <button class="btn small danger" data-tool-trash-group="vis_${escapeHtml(g.id)}">Diğerlerini Çöpe At (${g.trash_paths.length})</button>
              </div>
              <div class="visual-dupe-grid">${cards}</div>
            </div>
          `;
        })
        .join("");
  }

  el.toolsBody.innerHTML = summaryHtml + exactHtml + visualHtml;
  loadDupeVisualThumbnails(reqId);
}

async function loadDupeVisualThumbnails(reqId) {
  const api = getApi();
  if (!api?.get_thumbnail) return;
  const boxes = Array.from(el.toolsBody.querySelectorAll("[data-dupe-thumb]"));
  for (const box of boxes) {
    if (reqId !== toolTabReqId || !state.toolsOpen || state.activeToolTab !== "dupe") return;
    const p = box.dataset.dupeThumb;
    const key = box.dataset.dupeThumbKey;
    const res = await api.get_thumbnail(p, 260);
    if (reqId !== toolTabReqId || !state.toolsOpen || state.activeToolTab !== "dupe") return;
    if (res?.ok && res.data_uri) {
      if (key) setThumbCache(key, res.data_uri);
      const badge = box.querySelector(".tool-badge-keep, .tool-badge-trash");
      box.innerHTML = "";
      if (badge) box.appendChild(badge);
      const img = document.createElement("img");
      img.src = res.data_uri;
      img.alt = "";
      box.appendChild(img);
    }
  }
}

async function renderPruneTab(reqId) {
  const api = getApi();
  if (!api?.get_stack_prune_plan) return;
  const plan = await api.get_stack_prune_plan(activeTab().path || null, null);
  if (reqId !== toolTabReqId || !state.toolsOpen || state.activeToolTab !== "prune") return;
  const groups = plan.groups || [];

  const summaryHtml = `
    <div class="tool-group-card">
      <div class="tool-group-head">
        <div class="tool-group-title">
          <span>${groups.length} versiyon grubu • ${plan.count || 0} eski sürüm</span>
          <span class="tool-badge-keep">Kazanılabilir: ${escapeHtml(plan.reclaimable_human || "0 B")}</span>
        </div>
        ${
          plan.count > 0
            ? `<button class="btn small danger" data-tool-action="prune-all">🧹 Tüm Eski Sürümleri Temizle (${plan.count})</button>`
            : ""
        }
      </div>
    </div>
  `;

  if (!groups.length) {
    el.toolsBody.innerHTML =
      summaryHtml +
      `<div class="tool-empty">Bu klasörde temizlenecek eski versiyon grubu bulunmuyor.</div>`;
    return;
  }

  const rowsHtml = groups
    .map(
      (g) => `
      <div class="tool-group-card">
        <div class="tool-group-head">
          <div class="tool-group-title">
            <span>${escapeHtml(g.title)}</span>
            <span class="tool-badge-keep">Tutulacak: ${escapeHtml(g.keep_name)}</span>
            <span class="tool-badge-trash">${g.old_count} eski (${escapeHtml(g.reclaimable_human)})</span>
          </div>
          <div style="display:flex;gap:6px;">
            <button class="icon-btn" data-tool-focus="${escapeHtml(g.keep_path)}" title="Güncel Sürümü Göster">◎</button>
            <button class="btn small danger" data-tool-prune-stack="${escapeHtml(g.stack_id)}">Eskileri At (${g.old_count})</button>
          </div>
        </div>
      </div>
    `
    )
    .join("");

  el.toolsBody.innerHTML = summaryHtml + rowsHtml;
}

async function renderXrayTab(reqId) {
  const api = getApi();
  if (!api?.scan_disk_xray) return;
  const data = await api.scan_disk_xray(activeTab().path || null, 45);
  if (reqId !== toolTabReqId || !state.toolsOpen || state.activeToolTab !== "xray") return;
  const items = data.items || [];

  const summaryHtml = `
    <div class="tool-group-card">
      <div class="tool-group-head">
        <div class="tool-group-title">
          <span>Toplam Alan: ${escapeHtml(data.total_human || "0 B")}</span>
          <span class="cat-badge">${data.item_count || 0} öğe (ilk ${items.length} gösteriliyor)</span>
        </div>
      </div>
    </div>
  `;

  if (!items.length) {
    el.toolsBody.innerHTML = summaryHtml + `<div class="tool-empty">Bu klasör boş görünüyor.</div>`;
    return;
  }

  const listHtml =
    `<div class="xray-list">` +
    items
      .map((item) => {
        const iconSvg = item.is_dir
          ? window.PegaIcons.folder("svg-icon")
          : window.PegaIcons.file({ ext: item.name.includes(".") ? "." + item.name.split(".").pop() : "", category: item.category }, "svg-icon");
        const metaExtra = item.is_dir
          ? `${item.file_count} dosya${item.partial ? " (kısmi tarama)" : ""}`
          : item.category;
        const barWidth = Math.max(1, Math.min(100, Number(item.percent) || 0));
        return `
          <div class="xray-row">
            <div class="xray-row-top">
              <div class="xray-row-left">
                ${iconSvg}
                <div class="tool-item-text">
                  <div class="tool-item-name" title="${escapeHtml(item.name)}">${escapeHtml(item.name)}</div>
                  <div class="tool-item-meta">${escapeHtml(metaExtra)}</div>
                </div>
              </div>
              <div class="xray-row-right">
                <span class="xray-pct">%${item.percent}</span>
                <span class="xray-size">${escapeHtml(item.size_human)}</span>
                ${
                  item.is_dir
                    ? `<button class="btn small" data-tool-enter="${escapeHtml(item.path)}" title="Klasöre Gir">Gir</button>`
                    : `<button class="icon-btn" data-tool-focus="${escapeHtml(item.path)}" title="Listede Göster">◎</button>`
                }
                <button class="icon-btn" data-tool-reveal="${escapeHtml(item.path)}" title="Explorer'da Göster">📁</button>
                <button class="icon-btn danger" data-tool-trash-one="${escapeHtml(item.path)}" title="Geri Dönüşüme At">🗑</button>
              </div>
            </div>
            <div class="xray-bar-track">
              <div class="xray-bar-fill ${item.is_dir ? "folder" : ""}" style="width:${barWidth}%"></div>
            </div>
          </div>
        `;
      })
      .join("") +
    `</div>`;

  el.toolsBody.innerHTML = summaryHtml + listHtml;
}

async function renderTidyTab(reqId) {
  const api = getApi();
  if (!api?.preview_tidy || !api?.get_tidy_rules) return;

  if (!state.tidyRulesDoc) {
    const r = await api.get_tidy_rules();
    if (reqId !== toolTabReqId || !state.toolsOpen || state.activeToolTab !== "tidy") return;
    state.tidyRulesDoc = r.doc;
    state.tidyRulesPath = r.path || "";
  }

  const plan = await api.preview_tidy(activeTab().path || null, state.tidyRulesDoc);
  if (reqId !== toolTabReqId || !state.toolsOpen || state.activeToolTab !== "tidy") return;
  state.tidyPlanMoves = plan.moves || [];

  const destPills = Object.entries(plan.summary_by_dest || {})
    .map(([dest, cnt]) => `<span class="tidy-dest-pill">📁 ${escapeHtml(dest)} (${cnt})</span>`)
    .join("");

  const headerHtml = `
    <div class="tool-group-card">
      <div class="tool-group-head">
        <div class="tool-group-title">
          <span>Önizleme (Dry-Run): ${plan.count} dosya taşınacak</span>
          <span class="cat-badge">${escapeHtml(plan.total_size_human || "0 B")}</span>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;">
          <button class="btn small" data-tool-action="tidy-toggle-editor">${state.tidyEditorOpen ? "▾ Kuralları Gizle" : "⚙ Kuralları Düzenle"}</button>
          <button class="btn small" data-tool-action="tidy-undo" ${plan.has_undo ? "" : "disabled"}>↶ Geri Al</button>
          <button class="btn small accent" data-tool-action="tidy-apply" ${plan.count > 0 ? "" : "disabled"}>✨ Uygula (${plan.count})</button>
        </div>
      </div>
    </div>
  `;

  const editorHtml = state.tidyEditorOpen
    ? `
      <div class="tidy-editor-box">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
          <span class="tool-item-meta">Kural dosyası: ${escapeHtml(state.tidyRulesPath)}</span>
          <div style="display:flex;gap:6px;">
            <button class="btn small" data-tool-action="tidy-reset">Varsayılana Sıfırla</button>
            <button class="btn small accent" data-tool-action="tidy-save">Kaydet & Önizle</button>
          </div>
        </div>
        <textarea id="tidyJsonEditor" class="tidy-json-editor" spellcheck="false">${escapeHtml(JSON.stringify(state.tidyRulesDoc, null, 2))}</textarea>
      </div>
    `
    : "";

  const pillsHtml = destPills ? `<div class="tidy-dest-pills">${destPills}</div>` : "";

  let movesHtml = "";
  if (!state.tidyPlanMoves.length) {
    movesHtml = `<div class="tool-empty">Mevcut kurallara göre bu klasörde taşınacak dosya yok.</div>`;
  } else {
    const shown = state.tidyPlanMoves.slice(0, 80);
    movesHtml = `
      <div class="tool-group-card">
        <div class="tool-item-list">
          ${shown
            .map(
              (m) => `
            <div class="tool-item-row">
              <div class="tool-item-info">
                <div class="tool-item-text">
                  <div class="tool-item-name" title="${escapeHtml(m.name)}">${escapeHtml(m.name)}</div>
                  <div class="tool-item-meta">${escapeHtml(m.rule_name)} • ${escapeHtml(m.size_human)}</div>
                </div>
              </div>
              <span class="tidy-dest-pill">→ ${escapeHtml(m.dest_label)}</span>
            </div>
          `
            )
            .join("")}
        </div>
      </div>
      ${
        state.tidyPlanMoves.length > shown.length
          ? `<div class="tool-item-meta" style="text-align:center;">… ve ${state.tidyPlanMoves.length - shown.length} dosya daha</div>`
          : ""
      }
    `;
  }

  el.toolsBody.innerHTML = headerHtml + editorHtml + pillsHtml + movesHtml;
}

/* =========================================================
   EVENTS & DRAG-AND-DROP
   ========================================================= */
function bindDragAndDrop() {
  el.fileList.addEventListener("dragstart", (e) => {
    const itemEl = e.target.closest("[data-item-type][data-path]");
    if (!itemEl) return;
    const p = itemEl.dataset.path;
    const tab = activeTab();
    if (!tab.selectedPaths.has(p)) {
      setSelectionSingle(p);
    }
    state.dragPaths = getSelectedList();
    e.dataTransfer.effectAllowed = "move";
    e.dataTransfer.setData("text/plain", state.dragPaths.join("\n"));
  });

  el.fileList.addEventListener("dragend", () => {
    state.dragPaths = [];
    document.querySelectorAll(".drop-target-active").forEach((n) => n.classList.remove("drop-target-active"));
  });

  const wireDropContainer = (container, selector, getDirFn) => {
    container.addEventListener("dragover", (e) => {
      if (!state.dragPaths.length) return;
      const target = e.target.closest(selector);
      if (!target) return;
      const destDir = getDirFn(target);
      if (!destDir || state.dragPaths.some((p) => normPath(p) === normPath(destDir))) return;
      e.preventDefault();
      e.dataTransfer.dropEffect = "move";
      target.classList.add("drop-target-active");
    });

    container.addEventListener("dragleave", (e) => {
      const target = e.target.closest(selector);
      if (!target) return;
      if (e.relatedTarget && target.contains(e.relatedTarget)) return;
      target.classList.remove("drop-target-active");
    });

    container.addEventListener("drop", async (e) => {
      const target = e.target.closest(selector);
      if (!target || !state.dragPaths.length) return;
      e.preventDefault();
      target.classList.remove("drop-target-active");
      const destDir = getDirFn(target);
      const moving = [...state.dragPaths];
      state.dragPaths = [];
      if (destDir) await handleDropMove(moving, destDir);
    });
  };

  wireDropContainer(el.fileList, "[data-drop-dir]", (t) => t.dataset.dropDir);
  wireDropContainer(el.anchorList, "[data-drop-dir]", (t) => t.dataset.dropDir);
  wireDropContainer(el.driveList, "[data-drop-dir]", (t) => t.dataset.dropDir);
  wireDropContainer(el.tabList, "[data-drop-tab-path]", (t) => t.dataset.dropTabPath);
}

function bindEvents() {
  bindDragAndDrop();

  // Sekmeler
  el.tabList.addEventListener("click", (e) => {
    const closeBtn = e.target.closest("[data-close-tab]");
    if (closeBtn) {
      e.stopPropagation();
      closeTab(closeBtn.dataset.closeTab);
      return;
    }
    const tabEl = e.target.closest("[data-tab-id]");
    if (tabEl) switchTab(tabEl.dataset.tabId);
  });

  el.tabList.addEventListener("auxclick", (e) => {
    if (e.button !== 1) return;
    const tabEl = e.target.closest("[data-tab-id]");
    if (tabEl) closeTab(tabEl.dataset.tabId);
  });

  el.newTabBtn.addEventListener("click", () => openNewTab());

  // Gezinme & Adres Çubuğu
  el.navBackBtn.addEventListener("click", goBack);
  el.navForwardBtn.addEventListener("click", goForward);
  el.navUpBtn.addEventListener("click", goUp);
  el.refreshBtn.addEventListener("click", async () => {
    await loadState(true);
    showToast("Klasör yenilendi.");
  });

  el.breadcrumbTrail.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-crumb-path]");
    if (btn) {
      e.stopPropagation();
      navigateActiveTab(btn.dataset.crumbPath, true);
    }
  });

  el.breadcrumbTrail.addEventListener("auxclick", (e) => {
    if (e.button !== 1) return;
    const btn = e.target.closest("[data-crumb-path]");
    if (btn) {
      e.preventDefault();
      openNewTab(btn.dataset.crumbPath, true);
    }
  });

  el.addressBar.addEventListener("click", (e) => {
    if (e.target.closest("[data-crumb-path]") || !el.pathInput.classList.contains("hidden")) return;
    startPathEdit();
  });

  el.pathInput.addEventListener("keydown", async (e) => {
    if (e.key === "Escape") {
      endPathEdit();
    } else if (e.key === "Enter") {
      const res = await getApi()?.resolve_path(el.pathInput.value);
      endPathEdit();
      if (res?.ok && res.path) navigateActiveTab(res.path, true);
      else showToast(res?.error || "Geçersiz klasör yolu.");
    }
  });

  el.pathInput.addEventListener("blur", endPathEdit);

  // Arama
  el.topSearch.addEventListener("input", () => {
    const tab = activeTab();
    tab.searchQuery = el.topSearch.value;
    el.clearSearchBtn.classList.toggle("hidden", !tab.searchQuery);
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => loadState(false), 120);
  });

  el.clearSearchBtn.addEventListener("click", () => {
    const tab = activeTab();
    el.topSearch.value = "";
    tab.searchQuery = "";
    el.clearSearchBtn.classList.add("hidden");
    loadState(false);
    el.topSearch.focus();
  });

  // Komut Çubuğu
  el.newFolderBtn.addEventListener("click", promptCreateFolder);

  el.importBtn.addEventListener("click", async () => {
    const res = await getApi()?.import_files(activeTab().path);
    if (res?.count > 0) {
      showToast(`${res.count} dosya bu klasöre kopyalandı.`);
      await loadState(true);
    }
  });

  el.pinCurrentBtn.addEventListener("click", async () => {
    const curPath = activeTab().path;
    if (!curPath) return;
    const res = await getApi()?.pin_folder(curPath);
    if (res?.ok) {
      state.anchors = res.anchors || [];
      renderSidebarAnchors();
      showToast("Klasör sabitlenenlere eklendi.");
    } else {
      showToast(res?.error || "Zaten sabitli.");
    }
  });

  el.cmdCopyBtn.addEventListener("click", () => setClipboard("copy", getSelectedList()));
  el.cmdCutBtn.addEventListener("click", () => setClipboard("cut", getSelectedList()));
  el.cmdRenameBtn.addEventListener("click", () => {
    const sel = getSelectedList();
    if (sel.length === 1) promptRename(sel[0]);
  });
  el.cmdZipBtn.addEventListener("click", () => promptZipSelection());
  el.cmdMoveBtn.addEventListener("click", () => handleBatchMoveDialog());
  el.cmdDeleteBtn.addEventListener("click", () => handleBatchDelete());

  // Dropdown Menüler
  el.sortMenuBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    hideContextMenu();
    const wasHidden = el.sortMenu.classList.contains("hidden");
    closeDropdowns();
    if (wasHidden) el.sortMenu.classList.remove("hidden");
  });

  el.viewMenuBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    hideContextMenu();
    const wasHidden = el.viewMenu.classList.contains("hidden");
    closeDropdowns();
    if (wasHidden) el.viewMenu.classList.remove("hidden");
  });

  el.themeMenuBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    hideContextMenu();
    const wasHidden = el.themeMenu.classList.contains("hidden");
    closeDropdowns();
    if (wasHidden) el.themeMenu.classList.remove("hidden");
  });

  el.sortMenu.addEventListener("click", (e) => {
    const sortBtn = e.target.closest("[data-sort]");
    if (sortBtn) {
      setSort(sortBtn.dataset.sort, false);
      closeDropdowns();
      return;
    }
    const dirBtn = e.target.closest("[data-dir]");
    if (dirBtn) {
      state.reverse = dirBtn.dataset.dir === "desc";
      localStorage.setItem("pegastack_sort_rev", String(state.reverse));
      syncControlsUI();
      loadState(false);
      closeDropdowns();
    }
  });

  el.viewMenu.addEventListener("click", (e) => {
    const viewBtn = e.target.closest("[data-view]");
    if (viewBtn) {
      setViewMode(viewBtn.dataset.view);
      closeDropdowns();
    }
  });

  el.themeMenu.addEventListener("click", (e) => {
    const themeBtn = e.target.closest("[data-theme-id]");
    if (themeBtn) {
      applyTheme(themeBtn.dataset.themeId);
      closeDropdowns();
    }
  });

  document.addEventListener("click", (e) => {
    if (!e.target.closest(".dropdown-wrap")) closeDropdowns();
    if (!e.target.closest("#contextMenu")) hideContextMenu();
  });

  // Context Menu Tıklama
  el.contextMenu.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-ctx-idx]");
    if (!btn || btn.disabled) return;
    const item = el.contextMenu._handlers?.[Number(btn.dataset.ctxIdx)];
    hideContextMenu();
    if (item?.action) item.action();
  });

  // Hızlı görünüm butonları
  document.querySelectorAll("[data-quick-view]").forEach((btn) => {
    btn.addEventListener("click", () => setViewMode(btn.dataset.quickView));
  });

  // Sağ panel & Chat toggle
  el.detailsToggleBtn.addEventListener("click", () => {
    state.detailsOpen = !state.detailsOpen;
    localStorage.setItem("pegastack_details_open", String(state.detailsOpen));
    syncControlsUI();
    if (state.detailsOpen) renderDetailsPane();
  });

  el.chatToggleBtn.addEventListener("click", () => toggleChat());

  // Sol Kenar Çubuğu
  el.addAnchorBtn.addEventListener("click", async () => {
    const res = await getApi()?.add_anchor_dialog();
    if (res?.ok) {
      state.anchors = res.anchors || [];
      renderSidebarAnchors();
      showToast("Klasör sabitlendi.");
    } else if (res && !res.cancelled && res.error) {
      showToast(res.error);
    }
  });

  const handleSidebarNavClick = async (e) => {
    const unpin = e.target.closest("[data-unpin-path]");
    if (unpin) {
      e.stopPropagation();
      const res = await getApi()?.remove_anchor(unpin.dataset.unpinPath);
      if (res?.ok) {
        state.anchors = res.anchors || [];
        renderSidebarAnchors();
        showToast("Sabitleme kaldırıldı ve önbelleği temizlendi.");
      }
      return;
    }
    const item = e.target.closest("[data-anchor-path]");
    if (item) navigateActiveTab(item.dataset.anchorPath, true);
  };

  const handleSidebarAuxClick = (e) => {
    if (e.button !== 1) return;
    const item = e.target.closest("[data-anchor-path]");
    if (item) {
      e.preventDefault();
      openNewTab(item.dataset.anchorPath, true);
    }
  };

  el.anchorList.addEventListener("click", handleSidebarNavClick);
  el.anchorList.addEventListener("auxclick", handleSidebarAuxClick);
  el.driveList.addEventListener("click", handleSidebarNavClick);
  el.driveList.addEventListener("auxclick", handleSidebarAuxClick);

  // Kategoriler
  el.catSectionToggle.addEventListener("click", () => {
    state.categoriesCollapsed = !state.categoriesCollapsed;
    el.categoryList.classList.toggle("hidden", state.categoriesCollapsed);
    el.catSectionArrow.textContent = state.categoriesCollapsed ? "▸" : "▾";
  });

  el.categoryList.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-cat]");
    if (!btn) return;
    activeTab().category = btn.dataset.cat;
    loadState(false);
  });

  // Tablo Başlığı Tümünü Seç & Sıralama
  el.selectAllCircleBtn?.addEventListener("click", (e) => {
    e.stopPropagation();
    toggleSelectAll();
  });

  el.tableHead.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-sort]");
    if (btn) setSort(btn.dataset.sort, true);
  });

  // Dosya ve Klasör Listesi
  el.fileList.addEventListener("contextmenu", openFileListContextMenu);

  el.fileList.addEventListener("click", async (e) => {
    // 1. Yuvarlak seçim kutucuğu (dosya/klasör)
    const selectItemCircle = e.target.closest("[data-select-path]");
    if (selectItemCircle) {
      e.stopPropagation();
      const p = selectItemCircle.dataset.selectPath;
      if (e.shiftKey && activeTab().lastSelectedKey) {
        selectRangeByKey(p, true);
      } else {
        toggleSingleItem(p);
      }
      return;
    }

    // 2. Yuvarlak seçim kutucuğu (versiyon grubu)
    const selectStackCircle = e.target.closest("[data-select-stack]");
    if (selectStackCircle) {
      e.stopPropagation();
      toggleStackSelection(selectStackCircle.dataset.selectStack, e);
      return;
    }

    const pinBtn = e.target.closest("[data-folder-pin]");
    if (pinBtn) {
      e.stopPropagation();
      const res = await getApi()?.pin_folder(pinBtn.dataset.folderPin);
      if (res?.ok) {
        state.anchors = res.anchors || [];
        renderSidebarAnchors();
        showToast("Klasör sabitlendi.");
      } else if (res?.error) showToast(res.error);
      return;
    }

    const newTabBtn = e.target.closest("[data-folder-newtab]");
    if (newTabBtn) {
      e.stopPropagation();
      openNewTab(newTabBtn.dataset.folderNewtab, true);
      return;
    }

    const actionEl = e.target.closest("[data-action]");
    if (actionEl) {
      if (actionEl.dataset.action === "preview" && (e.ctrlKey || e.shiftKey || activeTab().selectionMode)) {
        const parentItem = actionEl.closest("[data-item-type][data-path]");
        if (parentItem) {
          handleItemSelectClick(parentItem.dataset.path, e);
          return;
        }
      }
      e.stopPropagation();
      handleAction(actionEl.dataset.action, actionEl.dataset.path);
      return;
    }

    // 3. Versiyon grubu başlığı tıklaması
    const toggleHeader = e.target.closest("[data-toggle-stack]");
    if (toggleHeader) {
      const stackId = toggleHeader.dataset.toggleStack;
      const tab = activeTab();
      const clickedExpandBadge = Boolean(e.target.closest("[data-expand-only]"));

      if ((e.ctrlKey || e.shiftKey || tab.selectionMode) && !clickedExpandBadge) {
        toggleStackSelection(stackId, e);
        return;
      }

      if (tab.openStacks.has(stackId)) tab.openStacks.delete(stackId);
      else tab.openStacks.add(stackId);
      renderList(state.lastData.folders || [], state.lastData.stacks || []);
      syncSelectionUI();
      syncCutDimming();
      return;
    }

    // 4. Bireysel dosya/klasör satır veya kart tıklaması
    const selectable = e.target.closest("[data-item-type][data-path]");
    if (selectable) {
      handleItemSelectClick(selectable.dataset.path, e);
    } else if (!e.ctrlKey && !e.shiftKey) {
      clearSelection();
    }
  });

  el.fileList.addEventListener("auxclick", (e) => {
    if (e.button !== 1) return;
    const folderEl = e.target.closest('[data-item-type="folder"][data-path]');
    if (folderEl) {
      e.preventDefault();
      openNewTab(folderEl.dataset.path, true);
    }
  });

  el.fileList.addEventListener("dblclick", (e) => {
    if (
      e.target.closest("[data-action]") ||
      e.target.closest("[data-toggle-stack]") ||
      e.target.closest(".select-circle")
    ) {
      return;
    }
    const item = e.target.closest("[data-item-type][data-path]");
    if (!item) return;
    if (item.dataset.itemType === "folder") navigateActiveTab(item.dataset.path, true);
    else handleAction("open", item.dataset.path);
  });

  // Sağ Ayrıntılar Paneli
  el.detailsContent.addEventListener("click", async (e) => {
    const prev = e.target.closest("[data-details-preview]");
    if (prev) return openPreviewModal(prev.dataset.detailsPreview);

    const act = e.target.closest("[data-details-action]");
    if (act) return handleAction(act.dataset.detailsAction, act.dataset.path);

    const ren = e.target.closest("[data-details-rename]");
    if (ren) return promptRename(ren.dataset.detailsRename);

    const batch = e.target.closest("[data-details-batch]");
    if (batch) {
      if (batch.dataset.detailsBatch === "zip") return promptZipSelection();
      if (batch.dataset.detailsBatch === "move") return handleBatchMoveDialog();
      if (batch.dataset.detailsBatch === "delete") return handleBatchDelete();
    }

    const enter = e.target.closest("[data-details-enter]");
    if (enter) return navigateActiveTab(enter.dataset.detailsEnter, true);

    const nt = e.target.closest("[data-details-newtab]");
    if (nt) return openNewTab(nt.dataset.detailsNewtab, true);

    const pin = e.target.closest("[data-details-pin]");
    if (pin) {
      const res = await getApi()?.pin_folder(pin.dataset.detailsPin);
      if (res?.ok) {
        state.anchors = res.anchors || [];
        renderSidebarAnchors();
        showToast("Klasör sabitlendi.");
      } else if (res?.error) showToast(res.error);
    }
  });

  // Input Modal
  el.inputModalBackdrop.addEventListener("click", closeInputModal);
  el.inputModalCancelBtn.addEventListener("click", closeInputModal);
  el.inputModalForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const cb = inputModalCallback;
    const val = el.inputModalField.value.trim();
    closeInputModal();
    if (cb && val) await cb(val);
  });

  // Chat Drawer Kontrolleri
  el.chatCloseBtn.addEventListener("click", () => toggleChat(false));
  el.chatClearBtn.addEventListener("click", () => {
    clearChat(true);
    el.chatInput.focus();
  });

  el.chatAutoClearBtn.addEventListener("click", () => {
    state.chatAutoClear = !state.chatAutoClear;
    localStorage.setItem("pegastack_chat_autoclear", String(state.chatAutoClear));
    syncChatControlsUI();
    showToast(state.chatAutoClear ? "Oto-Temizle açık." : "Oto-Temizle kapalı.");
  });

  document.querySelectorAll("[data-scope]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.chatScope = btn.dataset.scope;
      localStorage.setItem("pegastack_chat_scope", state.chatScope);
      syncChatControlsUI();
    });
  });

  el.llmSwitchBtn.addEventListener("click", () => {
    state.llmEnabled = !state.llmEnabled;
    localStorage.setItem("pegastack_llm_enabled", String(state.llmEnabled));
    syncChatControlsUI();
    showToast(state.llmEnabled ? "ONNX + LLM Sunucu modu aktif." : "Yalnızca ONNX CPU modu aktif.");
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
    if (chip) sendChatQuery(chip.dataset.prompt);
  });

  el.chatMessages.addEventListener("click", (e) => {
    const actionBtn = e.target.closest("[data-chat-action]");
    if (actionBtn) {
      e.stopPropagation();
      if (actionBtn.dataset.chatAction === "enter") {
        navigateActiveTab(actionBtn.dataset.path, true);
      } else {
        handleAction(actionBtn.dataset.chatAction, actionBtn.dataset.path);
      }
      return;
    }
    const card = e.target.closest("[data-jump-path]");
    if (card) jumpToFile(card.dataset.jumpPath, card.dataset.jumpParent || "");
  });

  // Faz 2 Araçlar Modalı
  el.toolDupeBtn?.addEventListener("click", () => openToolsModal("dupe"));
  el.toolPruneBtn?.addEventListener("click", () => openToolsModal("prune"));
  el.toolXrayBtn?.addEventListener("click", () => openToolsModal("xray"));
  el.toolTidyBtn?.addEventListener("click", () => openToolsModal("tidy"));
  el.toolsModalBackdrop?.addEventListener("click", closeToolsModal);
  el.toolsCloseBtn?.addEventListener("click", closeToolsModal);
  el.toolsRefreshBtn?.addEventListener("click", renderActiveToolTab);

  el.toolsTabBar?.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-tool-tab]");
    if (!btn) return;
    state.activeToolTab = btn.dataset.toolTab;
    syncToolsTabsUI();
    renderActiveToolTab();
  });

  el.toolsBody?.addEventListener("change", (e) => {
    if (e.target.id === "dupeHammingSelect") {
      state.dupeHamming = Number(e.target.value) || 8;
      renderActiveToolTab();
    }
  });

  el.toolsBody?.addEventListener("click", async (e) => {
    const api = getApi();
    if (!api) return;

    const previewBtn = e.target.closest("[data-tool-preview]");
    if (previewBtn) {
      openPreviewModal(previewBtn.dataset.toolPreview);
      return;
    }

    const focusBtn = e.target.closest("[data-tool-focus]");
    if (focusBtn) {
      closeToolsModal();
      await jumpToFile(focusBtn.dataset.toolFocus, activeTab().path || "");
      return;
    }

    const enterBtn = e.target.closest("[data-tool-enter]");
    if (enterBtn) {
      closeToolsModal();
      await navigateActiveTab(enterBtn.dataset.toolEnter, true);
      return;
    }

    const revealBtn = e.target.closest("[data-tool-reveal]");
    if (revealBtn) {
      await handleAction("reveal", revealBtn.dataset.toolReveal);
      return;
    }

    const trashOne = e.target.closest("[data-tool-trash-one]");
    if (trashOne) {
      const res = await api.delete_items([trashOne.dataset.toolTrashOne]);
      if (res?.ok) {
        showToast("Geri dönüşüm kutusuna gönderildi.");
        await loadState(true);
        await renderActiveToolTab();
      } else {
        showToast(res?.errors?.[0] || "Silinemedi.");
      }
      return;
    }

    const trashGroup = e.target.closest("[data-tool-trash-group]");
    if (trashGroup) {
      const paths = el.toolsBody._dupeGroupTrash?.get(trashGroup.dataset.toolTrashGroup) || [];
      if (!paths.length) return;
      const res = await api.delete_items(paths);
      if (res?.ok) {
        showToast(`${res.count} kopya geri dönüşüme atıldı.`);
        await loadState(true);
        await renderActiveToolTab();
      } else {
        showToast(res?.errors?.[0] || "Silinemedi.");
      }
      return;
    }

    const pruneStackBtn = e.target.closest("[data-tool-prune-stack]");
    if (pruneStackBtn) {
      await pruneSingleStack(pruneStackBtn.dataset.toolPruneStack);
      return;
    }

    const actionBtn = e.target.closest("[data-tool-action]");
    if (!actionBtn) return;
    const act = actionBtn.dataset.toolAction;

    if (act === "dupe-trash-all-exact") {
      const paths = el.toolsBody._dupeAllExactTrash || [];
      if (!paths.length) return;
      const res = await api.delete_items(paths);
      if (res?.ok) {
        showToast(`${res.count} birebir kopya geri dönüşüme atıldı.`);
        await loadState(true);
        await renderActiveToolTab();
      } else {
        showToast(res?.errors?.[0] || "Silinemedi.");
      }
    } else if (act === "prune-all") {
      const res = await api.prune_stacks(activeTab().path || null, null);
      if (res?.ok) {
        showToast(`${res.count} eski sürüm temizlendi (${res.reclaimable_human} kazanıldı).`);
        await loadState(true);
        await renderActiveToolTab();
      } else {
        showToast(res?.error || res?.errors?.[0] || "Temizlenecek eski sürüm yok.");
      }
    } else if (act === "tidy-toggle-editor") {
      state.tidyEditorOpen = !state.tidyEditorOpen;
      await renderTidyTab();
    } else if (act === "tidy-save") {
      const editor = document.getElementById("tidyJsonEditor");
      if (!editor) return;
      try {
        const parsed = JSON.parse(editor.value);
        const res = await api.save_tidy_rules(parsed);
        if (res?.ok) {
          state.tidyRulesDoc = res.doc;
          showToast("Kurallar kaydedildi ve önizleme yenilendi.");
          await renderTidyTab();
        } else {
          showToast(res?.error || "Kurallar kaydedilemedi.");
        }
      } catch (err) {
        showToast(`JSON sözdizimi hatası: ${err.message}`);
      }
    } else if (act === "tidy-reset") {
      const res = await api.reset_tidy_rules();
      if (res?.ok) {
        state.tidyRulesDoc = res.doc;
        showToast("Kurallar varsayılana sıfırlandı.");
        await renderTidyTab();
      }
    } else if (act === "tidy-apply") {
      if (!state.tidyPlanMoves.length) return;
      const res = await api.apply_tidy(state.tidyPlanMoves);
      if (res?.ok) {
        showToast(`${res.count} dosya kurallara göre düzenlendi.`);
        await loadState(true);
        await renderTidyTab();
      } else {
        showToast(res?.error || res?.errors?.[0] || "Düzenleme uygulanamadı.");
      }
    } else if (act === "tidy-undo") {
      const res = await api.undo_tidy();
      if (res?.ok) {
        showToast(`${res.count} dosya eski konumuna geri alındı.`);
        await loadState(true);
        await renderTidyTab();
      } else {
        showToast(res?.error || "Geri alma başarısız.");
      }
    }
  });

  // Lightbox Modal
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

  // Klavye Kısayolları
  window.addEventListener("keydown", (e) => {
    const inInput = document.activeElement?.tagName === "INPUT" || document.activeElement?.tagName === "TEXTAREA";
    const key = e.key.toLowerCase();

    if (e.key === "Escape") {
      closeDropdowns();
      hideContextMenu();
      if (!el.inputModal.classList.contains("hidden")) {
        closeInputModal();
      } else if (!el.previewModal.classList.contains("hidden")) {
        closePreviewModal();
      } else if (state.toolsOpen) {
        closeToolsModal();
      } else if (!el.pathInput.classList.contains("hidden")) {
        endPathEdit();
      } else if (state.chatOpen) {
        toggleChat(false);
      } else {
        clearSelection();
      }
      return;
    }

    if (
      !el.inputModal.classList.contains("hidden") ||
      !el.previewModal.classList.contains("hidden") ||
      state.toolsOpen
    ) {
      return;
    }

    if (e.ctrlKey && e.shiftKey && key === "n") {
      e.preventDefault();
      promptCreateFolder();
    } else if (e.ctrlKey && key === "k") {
      e.preventDefault();
      el.topSearch.focus();
      el.topSearch.select();
    } else if (e.ctrlKey && key === "l") {
      e.preventDefault();
      startPathEdit();
    } else if (e.ctrlKey && key === "t") {
      e.preventDefault();
      openNewTab();
    } else if (e.ctrlKey && key === "w") {
      e.preventDefault();
      closeTab(activeTab().id);
    } else if (e.ctrlKey && (e.key === "/" || e.key === ".")) {
      e.preventDefault();
      toggleChat();
    } else if (e.ctrlKey && e.key >= "1" && e.key <= "5") {
      e.preventDefault();
      setViewMode(VALID_VIEWS[Number(e.key) - 1]);
    } else if (e.altKey && e.key === "ArrowLeft") {
      e.preventDefault();
      goBack();
    } else if (e.altKey && e.key === "ArrowRight") {
      e.preventDefault();
      goForward();
    } else if (e.altKey && e.key === "ArrowUp") {
      e.preventDefault();
      goUp();
    } else if (e.key === "F5") {
      e.preventDefault();
      loadState(true);
    } else if (!inInput) {
      if (e.key === "F2") {
        const sel = getSelectedList();
        if (sel.length === 1) {
          e.preventDefault();
          promptRename(sel[0]);
        }
      } else if (e.ctrlKey && key === "a") {
        e.preventDefault();
        selectAllVisible();
      } else if (e.ctrlKey && key === "c") {
        const sel = getSelectedList();
        if (sel.length) {
          e.preventDefault();
          setClipboard("copy", sel);
        }
      } else if (e.ctrlKey && key === "x") {
        const sel = getSelectedList();
        if (sel.length) {
          e.preventDefault();
          setClipboard("cut", sel);
        }
      } else if (e.ctrlKey && key === "v") {
        if (state.clipboard.paths.length) {
          e.preventDefault();
          pasteClipboardIntoActiveDir();
        }
      } else if (e.key === "Delete") {
        const sel = getSelectedList();
        if (sel.length) {
          e.preventDefault();
          handleBatchDelete(sel);
        }
      } else if (e.key === "Enter") {
        const sel = getSelectedList();
        if (sel.length === 1) {
          const meta = getItemMeta(sel[0]);
          if (meta?.type === "folder") navigateActiveTab(sel[0], true);
          else if (meta?.type === "file") handleAction("open", sel[0]);
        }
      }
    }
  });
}

async function init() {
  applyTheme(state.theme);
  el.addressBarIcon.innerHTML = window.PegaIcons.folder("svg-icon nav-svg");
  syncControlsUI();
  syncChatControlsUI();
  bindEvents();
  await loadAnchors();
  await loadState(true);
  refreshAiStatus();
  startDirectoryWatcher();
}

if (window.pywebview && window.pywebview.api) {
  init();
} else {
  window.addEventListener("pywebviewready", init);
}