const state = {
  summary: null,
  accounts: [],
  sidebarMode: "source", // "source" | "feature" | "session" | "month"
  groupType: "all",
  activeSourceId: "all",
  activeFeatureId: "all",
  featureGroups: [],
  groupSearch: "",
  mediaType: "all",
  month: "all",
  minMb: "0",
  sort: "time_desc",
  onlyDup: false,
  onlyFav: false,
  activeFavFolder: "all",
  favDirect: false,
  targetFavFolder: "默认收藏",
  favFolders: [],
  favSeparate: true,
  recSeparate: false,
  favCurrentOnly: false,
  favCount: 0,
  favSources: {},
  favOwners: new Map(),
  itemSearch: "",
  page: 1,
  pageSize: 60,
  currentItems: [],
  allFilteredIds: [],
  selectedIds: new Set(),
  selectedSizes: new Map(),
  lastBatchMatchedIds: [],
  dedupRedundantIds: [],
  sessionPage: 1,
  pendingAssignIds: [],
  aiPreset: "beauty",
  aiThreshold: 0.65,
  aiSort: "score_desc",
  aiMinKb: "0",
  aiMediaType: "all",
  aiOnlyFav: false,
  aiExcludeFav: false,
  aiCustomQuery: "",
  aiStatus: null,
  aiPollTimer: null,
  featurePollTimer: null,
  skipRecycleConfirm: false,
  dislikeOnRecycle: true,
  skipFavoritesOnDelete: true,
  gridDensity: "normal",
  aiExpandAll: false,
  hideVideoThumbs: true,
  autoIncrementalAi: true,
  infiniteScroll: true,
  autoClassifyOnFav: true,
  isLoadingMore: false,
  hasMorePages: false,
  hoverPreviewSec: 1.2,
  trashExpireDays: 7,
  trashEntries: [],
  recFavFolder: "all",
  recMinKb: "100",
  recSeed: 0,
  recPage: 1,
  recItems: [],
  recReserveQueue: [],
  recReservePage: 1,
  recSources: {},
  recSnapshot: "",
  recPending: null,
  recTotal: 0,
  recPages: 0,
  simPage: 1,
  simThreshold: "0.95",
  simSort: "save_desc",
  simExcludeGif: true,
  simCollapsedIds: new Set(),
  simRedundantIds: [],
  simGroups: [],
  previewList: [],
  previewIndex: -1,
  hoverTimer: null,
  incrementalTimer: null,
  expandedAiParents: new Set(["beauty"]),
};

const $ = (id) => document.getElementById(id);

function formatBytes(bytes) {
  if (!bytes || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let idx = 0;
  let val = bytes;
  while (val >= 1024 && idx < units.length - 1) {
    val /= 1024;
    idx++;
  }
  return `${val.toFixed(idx === 0 ? 0 : 1)} ${units[idx]}`;
}

function formatTime(ts) {
  if (!ts) return "-";
  const d = new Date(ts * 1000);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function escapeHtml(str) {
  return String(str || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

let toastTimer = null;
function showToast(msg) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.add("hidden"), 3200);
}

async function apiGet(url) {
  const res = await fetch(url);
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || "请求失败");
  return data;
}

async function apiPost(url, body) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || "请求失败");
  return data;
}

const CONFIG_STORAGE_KEY = "qqmc_user_prefs_v1";

function loadSavedPrefs() {
  try {
    return JSON.parse(localStorage.getItem(CONFIG_STORAGE_KEY) || "{}");
  } catch {
    return {};
  }
}

function savePrefs(patch) {
  try {
    const next = { ...loadSavedPrefs(), ...patch };
    localStorage.setItem(CONFIG_STORAGE_KEY, JSON.stringify(next));
  } catch {
    // ignore quota errors
  }
}

function applySavedPrefsToForm(prefs) {
  state.favSeparate = prefs.fav_separate !== false;
  state.recSeparate = prefs.rec_separate === true;
  if (prefs.account_dir) $("cfgAccountDir").value = prefs.account_dir;
  if (prefs.decrypted_db_dir !== undefined) $("cfgDecryptedDbDir").value = prefs.decrypted_db_dir;
  if (prefs.mapping_json_path !== undefined) $("cfgMappingJson").value = prefs.mapping_json_path;
  if (typeof prefs.merge_thumbs === "boolean") $("cfgMergeThumbs").checked = prefs.merge_thumbs;
  if (typeof prefs.include_emoji === "boolean") $("cfgIncludeEmoji").checked = prefs.include_emoji;
  if (typeof prefs.include_file_media === "boolean") $("cfgIncludeFile").checked = prefs.include_file_media;
  if (typeof prefs.ai_threshold === "number") {
    state.aiThreshold = prefs.ai_threshold;
    const pct = Math.round(prefs.ai_threshold * 100);
    $("aiThresholdRange").value = String(pct);
    $("aiThresholdVal").textContent = `${pct}%`;
  }
  if (prefs.dedup_strategy) {
    $("dedupStrategy").value = prefs.dedup_strategy;
  }
  if (typeof prefs.skip_recycle_confirm === "boolean") {
    state.skipRecycleConfirm = prefs.skip_recycle_confirm;
  }
  if (typeof prefs.dislike_on_recycle === "boolean") {
    state.dislikeOnRecycle = prefs.dislike_on_recycle;
  }
  if (typeof prefs.skip_favorites_on_delete === "boolean") {
    state.skipFavoritesOnDelete = prefs.skip_favorites_on_delete;
  }
  if (typeof prefs.include_thumbs_delete === "boolean") {
    $("chkIncludeThumbs").checked = prefs.include_thumbs_delete;
  }
  if (prefs.grid_density) {
    state.gridDensity = prefs.grid_density;
  }
  if (typeof prefs.page_size === "number" && prefs.page_size >= 10) {
    state.pageSize = prefs.page_size;
  }
  if (typeof prefs.ai_expand_all === "boolean") {
    state.aiExpandAll = prefs.ai_expand_all;
  }
  if (typeof prefs.hide_video_thumbs === "boolean") {
    state.hideVideoThumbs = prefs.hide_video_thumbs;
  }
  if (typeof prefs.auto_incremental_ai === "boolean") {
    state.autoIncrementalAi = prefs.auto_incremental_ai;
  }
  if (typeof prefs.infinite_scroll === "boolean") {
    state.infiniteScroll = prefs.infinite_scroll;
  }
  if (typeof prefs.hover_preview_sec === "number" && prefs.hover_preview_sec >= 0) {
    state.hoverPreviewSec = prefs.hover_preview_sec;
  }
  if (typeof prefs.trash_expire_days === "number" && prefs.trash_expire_days >= 0) {
    state.trashExpireDays = prefs.trash_expire_days;
  }
  if (prefs.ai_sort) {
    state.aiSort = prefs.ai_sort;
    $("aiSort").value = prefs.ai_sort;
  }
  if (prefs.ai_min_kb !== undefined) {
    state.aiMinKb = String(prefs.ai_min_kb);
    $("aiMinKb").value = state.aiMinKb;
  }
  if (typeof prefs.ai_exclude_fav === "boolean") {
    state.aiExcludeFav = prefs.ai_exclude_fav;
    $("aiExcludeFav").checked = state.aiExcludeFav;
  }
  if (typeof prefs.ai_only_fav === "boolean") {
    state.aiOnlyFav = prefs.ai_only_fav;
    $("aiOnlyFav").checked = state.aiOnlyFav;
  }
  if (prefs.ai_media_type) {
    state.aiMediaType = prefs.ai_media_type;
    $("aiMediaType").value = state.aiMediaType;
  }
  if (prefs.ai_preset) {
    state.aiPreset = prefs.ai_preset;
  }
  if (prefs.sim_threshold) {
    state.simThreshold = String(prefs.sim_threshold);
    $("simThreshold").value = state.simThreshold;
  }
  if (prefs.sim_sort) {
    state.simSort = prefs.sim_sort;
    $("simSort").value = state.simSort;
  }
  if (typeof prefs.sim_exclude_gif === "boolean") {
    state.simExcludeGif = prefs.sim_exclude_gif;
    $("simExcludeGif").checked = state.simExcludeGif;
  }
  if (prefs.rec_fav_folder) {
    state.recFavFolder = prefs.rec_fav_folder;
  }
  if (prefs.rec_min_kb !== undefined) {
    state.recMinKb = String(prefs.rec_min_kb);
    $("recMinKb").value = state.recMinKb;
  }
  if (prefs.target_fav_folder) {
    state.targetFavFolder = prefs.target_fav_folder;
  }
  if (prefs.filter_media_type) {
    state.mediaType = prefs.filter_media_type;
    $("filterMediaType").value = state.mediaType;
  }
  if (prefs.filter_min_mb !== undefined) {
    state.minMb = String(prefs.filter_min_mb);
    $("filterMinMb").value = state.minMb;
  }
  if (prefs.filter_sort) {
    state.sort = prefs.filter_sort;
    $("filterSort").value = state.sort;
  }
  if (typeof prefs.auto_classify_on_fav === "boolean") {
    state.autoClassifyOnFav = prefs.auto_classify_on_fav;
  }
  syncSettingsUI();
}

function syncSettingsUI() {
  $("setFavSeparate").checked = state.favSeparate;
  $("setRecSeparate").checked = state.recSeparate;
  const peers = otherAccounts();
  $("peerSetting").classList.toggle("hidden", peers.length < 2);
  $("setPairedAccount").replaceChildren(new Option("请选择要配对的账号", ""),
    ...peers.map(a => new Option(recLabel(a) + " · " + a.uin, a.account_dir)));
  $("setPairedAccount").value = pairedAccount()?.account_dir || "";
  $("chkSkipRecycleConfirm").checked = state.skipRecycleConfirm;
  $("setSkipRecycleConfirm").checked = state.skipRecycleConfirm;
  $("chkDislikeOnRecycle").checked = state.dislikeOnRecycle;
  $("setDislikeOnRecycle").checked = state.dislikeOnRecycle;
  $("setSkipFavorites").checked = state.skipFavoritesOnDelete;
  $("setIncludeThumbs").checked = $("chkIncludeThumbs").checked;
  $("setGridDensity").value = state.gridDensity;
  $("setPageSize").value = String(state.pageSize);
  $("setAiExpandAll").checked = state.aiExpandAll;
  $("setHideVideoThumbs").checked = state.hideVideoThumbs;
  $("setAutoIncrementalAi").checked = state.autoIncrementalAi;
  $("setInfiniteScroll").checked = state.infiniteScroll;
  if ($("setAutoClassifyOnFav")) $("setAutoClassifyOnFav").checked = state.autoClassifyOnFav;
  $("setHoverPreviewSec").value = String(state.hoverPreviewSec);
  $("setTrashExpireDays").value = String(state.trashExpireDays);
  $("filterHideVideoThumbs").checked = state.hideVideoThumbs;
  $("aiHideVideoThumbs").checked = state.hideVideoThumbs;

  const grid = $("mediaGrid");
  grid.classList.remove("density-compact", "density-large");
  if (state.gridDensity === "compact") grid.classList.add("density-compact");
  else if (state.gridDensity === "large") grid.classList.add("density-large");
}

async function init() {
  bindEvents();
  const prefs = loadSavedPrefs();
  applySavedPrefsToForm(prefs);
  try {
    await detectAccounts();
    const cur = await apiGet(`/api/state?hide_video_thumbs=${state.hideVideoThumbs ? "1" : "0"}`);
    if (cur.account_dir) {
      applySummary(cur);
      if (state.sidebarMode !== "feature") {
        await loadItems();
      }
      triggerAutoIncrementalAiOnReady();
      autoPurgeExpiredTrash();
    } else if (prefs.account_dir || state.accounts.length === 1) {
      const targetDir = prefs.account_dir || state.accounts[0].account_dir;
      selectAccount(targetDir);
      if (state.accounts.some(a => a.account_dir === targetDir && a.platform === "wechat")) {
        $("groupList").textContent = "正在扫描微信图片和视频，首次读取请稍候…";
      }
      await runScan({
        account_dir: targetDir,
        decrypted_db_dir: prefs.decrypted_db_dir || "",
        mapping_json_path: prefs.mapping_json_path || "",
        merge_thumbs: prefs.merge_thumbs !== undefined ? prefs.merge_thumbs : true,
        include_emoji: Boolean(prefs.include_emoji),
        include_file_media: Boolean(prefs.include_file_media),
      });
    } else if (state.accounts.length) {
      $("activeAccount").textContent = "请选择 QQ 或微信";
    } else {
      $("activeAccount").textContent = "未检测到本机账号";
      $("btnConfig").click();
    }
  } catch (err) {
    $("btnConfig").click();
    $("sourceFeedback").textContent = err.message;
    showToast(`初始化失败：${err.message}`);
  } finally {
    renderPlatformSwitch();
  }
}

function renderPlatformSwitch() {
  const current = state.summary?.is_demo ? null : state.summary;
  const controls = ["qq", "wechat"].map(platform => {
    const label = platform === "qq" ? "QQ" : "微信";
    const accounts = state.accounts.filter(a => a.platform === platform);
    const active = current?.platform === platform;
    const multi = accounts.length > 1;
    const control = document.createElement(multi ? "select" : "button");
    control.dataset.platform = platform;
    control.classList.toggle("active", active);
    if (multi) {
      control.setAttribute("aria-label", `切换${label}账号`);
      control.add(new Option(label, ""));
      control.options[0].disabled = true;
      for (const acc of accounts) {
        const prefix = current?.account_dir === acc.account_dir ? "当前 · " : "";
        control.add(new Option(`${prefix}${acc.uin} — ${acc.account_dir}`, acc.account_dir));
      }
      control.selectedIndex = 0;
      control.onchange = () => {
        const account = accounts.find(a => a.account_dir === control.value);
        control.selectedIndex = 0;
        if (account) switchAccount(account);
      };
    } else {
      control.type = "button";
      control.textContent = label;
      control.setAttribute("aria-pressed", String(active));
      control.onclick = () => {
        if (accounts.length) return switchAccount(accounts[0]);
        $("btnConfig").click();
        selectAccount("");
        $("sourceHelp").open = true;
        $("sourceFeedback").textContent = `未检测到${label}账号，请重新检测或手动指定目录。`;
      };
    }
    control.title = multi ? `选择${label}账号` : active ? `当前正在查看${label}` : `切换到${label}`;
    return control;
  });
  $("platformSwitch").replaceChildren(...controls);
}

async function switchAccount(account, config = null) {
  const progress = $("sourceProgress");
  if (progress.open) return;
  const active = state.summary;
  if (!config && !active?.is_demo && active?.account_dir === account.account_dir) return;
  const prefs = loadSavedPrefs();
  // A shortcut uses saved settings, never unconfirmed edits in the configuration form.
  const scanCfg = config || {
    account_dir: account.account_dir,
    decrypted_db_dir: prefs.decrypted_db_dir ?? active?.decrypted_db_dir ?? "",
    mapping_json_path: prefs.mapping_json_path ?? active?.mapping_json_path ?? "",
    merge_thumbs: prefs.merge_thumbs ?? active?.merge_thumbs ?? true,
    include_emoji: prefs.include_emoji ?? active?.include_emoji ?? false,
    include_file_media: prefs.include_file_media ?? active?.include_file_media ?? false,
  };
  $("sourceProgressText").textContent = `正在切换到 ${account.platform === "wechat" ? "微信" : "QQ"} · ${account.uin}`;
  progress.showModal();
  try {
    const summary = await apiPost("/api/scan", scanCfg);
    savePrefs({
      ...scanCfg,
      account_dir: summary.account_dir,
      [summary.platform + "_dir"]: summary.account_dir,
    });
    // Reset selections, preview lists and pending requests from the previous account.
    window.location.reload();
  } catch (err) {
    progress.close();
    if (config) throw err;
    showToast(`切换失败：${err.message}。可在「数据源」重新检测。`);
  }
}

function selectAccount(path) {
  $("cfgAccountDir").value = path;
  $("cfgAccountSelect").value = path;
  const wx = state.accounts.find(a => a.account_dir === path)?.platform === "wechat";
  $("wxNote").classList.toggle("hidden", !wx);
  $("qqOptions").classList.toggle("hidden", wx);
  $("cfgIncludeEmoji").closest("label").classList.toggle("hidden", wx);
}

async function detectAccounts(base = "") {
  const result = await apiGet("/api/accounts" + (base ? "?base=" + encodeURIComponent(base) : ""));
  const found = result.accounts || [];
  if (!base) {
    // Recheck the last successfully selected location for each app, including moved libraries.
    const prefs = loadSavedPrefs();
    const saved = new Set([prefs.account_dir, prefs.qq_dir, prefs.wechat_dir]);
    for (const dir of saved) {
      if (!dir || found.some(a => a.account_dir === dir)) continue;
      try {
        const manual = await apiGet("/api/accounts?base=" + encodeURIComponent(dir));
        found.push(...(manual.accounts || []));
      } catch {
        // A removable drive may be unavailable. Keep the other detected accounts.
      }
    }
  }
  const sel = $("cfgAccountSelect");
  const feedback = $("sourceFeedback");
  if (base && !found.length) {
    feedback.textContent = "这里没有找到账号。请核对下方帮助，选择存储目录或账号文件夹。";
    $("sourceHelp").open = true;
    return false;
  }
  const candidates = base ? [...found, ...state.accounts] : found;
  state.accounts = [...new Map(candidates.map(a => [a.account_dir, a])).values()];
  if (!$("configModal").classList.contains("hidden")) renderPlatformSwitch();
  const wxCount = state.accounts.filter(a => a.platform === "wechat").length;
  $("accountCount").textContent = `已检测到 QQ ${state.accounts.length - wxCount} 个 · 微信 ${wxCount} 个`;
  sel.replaceChildren(new Option("请选择账号，或在下方指定目录", ""));
  for (const acc of state.accounts) {
    const label = acc.platform === "wechat" ? "微信 " + acc.version : "QQ";
    sel.add(new Option(`${label} · ${acc.uin}  —  ${acc.account_dir}`, acc.account_dir));
  }
  const current = state.summary?.account_dir || $("cfgAccountDir").value;
  if (base && found.length > 1) {
    selectAccount(base);
    feedback.textContent = `在这个目录发现 ${found.length} 个账号，请在上方选择一个。`;
    sel.focus();
    return false;
  }
  const useFirst = base || (!current && found.length === 1);
  selectAccount(useFirst ? found[0].account_dir : current);
  feedback.textContent = base ? "已识别账号，点击「开始扫描」切换。" : "";
  $("sourceHelp").open = !state.accounts.length;
  return true;
}

async function triggerAutoIncrementalAiOnReady() {
  if (!state.autoIncrementalAi || !state.summary || state.summary.is_demo) return;
  try {
    const st = await apiGet(`/api/ai/status?threshold=${encodeURIComponent(String(state.aiThreshold))}&hide_video_thumbs=${state.hideVideoThumbs ? "1" : "0"}`);
    state.aiStatus = st;
    // If user already has an AI cache and new unindexed images arrived, automatically index them!
    if (st.model_ready && !st.running && st.indexed_in_current > 0 && st.remaining_unindexed > 0) {
      await apiPost("/api/ai/start", { max_items: 0 });
      showToast(`检测到 ${st.remaining_unindexed} 张新增图片，已在后台自动增量 AI 建库`);
      if (state.sidebarMode === "ai") {
        await refreshAiStatus(true);
      }
    }
  } catch {
    // non-fatal
  }
  setupIncrementalWatcher();
}

function setupIncrementalWatcher() {
  if (state.incrementalTimer) {
    clearInterval(state.incrementalTimer);
    state.incrementalTimer = null;
  }
  if (!state.autoIncrementalAi) return;
  state.incrementalTimer = setInterval(async () => {
    if (!state.summary || state.summary.is_demo) return;
    try {
      const res = await apiPost("/api/incremental-sync", { auto_ai_index: true });
      if (res.added_count > 0) {
        if (res.state) applySummary(res.state);
        showToast(`自动发现 ${res.added_count} 张新图，已同步并增量 AI 建库`);
        if (state.sidebarMode === "ai") {
          await refreshAiStatus(true);
        } else if (state.sidebarMode === "session") {
          await loadSessions();
        } else {
          await loadItems();
        }
      }
    } catch {
      // ignore transient errors
    }
  }, 60000);
}

async function runScan(payload) {
  showToast("正在扫描本机图片和视频…");
  const summary = await apiPost("/api/scan", payload);
  state.activeSourceId = "all";
  state.page = 1;
  clearSelection();
  applySummary(summary);
  await loadItems();
  showToast(`扫描完成：共 ${summary.stats?.item_count || 0} 项`);
  autoPurgeExpiredTrash();
  triggerAutoIncrementalAiOnReady();
}

async function loadDemo() {
  showToast("正在生成并加载演示数据...");
  const summary = await apiPost("/api/demo", {});
  state.activeSourceId = "all";
  state.groupType = "all";
  state.page = 1;
  clearSelection();
  applySummary(summary);
  switchSidebarMode("source");
  showToast("已加载演示数据（含好友备注/昵称/头像与群分组）");
}

function hasRealSourceGroups(summary) {
  return (summary?.groups || []).some((g) => g.type !== "unassigned");
}

function syncSourceTabVisibility(summary) {
  const hasReal = hasRealSourceGroups(summary);
  const sourceBtn = $("sidebarModeTabs").querySelector('[data-mode="source"]');
  if (sourceBtn) {
    sourceBtn.classList.toggle("hidden", !hasReal);
  }
  const visibleBtns = [...$("sidebarModeTabs").querySelectorAll(".mode-btn:not(.hidden)")];
  $("sidebarModeTabs").style.gridTemplateColumns = `repeat(${Math.max(1, visibleBtns.length)}, 1fr)`;
  if (!hasReal && state.sidebarMode === "source") {
    switchSidebarMode("feature");
  }
}

function otherAccounts() {
  const main = state.summary;
  return main && !main.is_demo ? state.accounts.filter(a => a.platform !== main.platform) : [];
}

function pairedAccount() {
  const peers = otherAccounts();
  if (peers.length === 1) return peers[0];
  const prefs = loadSavedPrefs();
  return peers.find(a => a.account_dir === prefs["rec_peer_" + a.platform]);
}

function mergedFavorites() {
  return state.onlyFav && !state.favSeparate && !state.favCurrentOnly && Boolean(pairedAccount());
}

function originFolders(item) {
  return isCompanion(item)
    ? (state.favSources[item.origin] || state.recSources[item.origin])?.folders || []
    : state.favFolders;
}

function visibleFolders() {
  if (!mergedFavorites()) return state.favFolders;
  const peer = Object.values(state.favSources).find(s => !s.primary);
  if (!peer) return state.favFolders;
  const folders = new Map();
  for (const f of [...state.favFolders, ...peer.folders]) {
    const existing = folders.get(f.name);
    if (existing) {
      existing.count += f.count;
      existing.direct_count += f.direct_count;
      existing.total_bytes += f.total_bytes;
      if (existing.parent !== f.parent) existing.parent = null;
    } else {
      folders.set(f.name, {...f});
    }
  }
  return [...folders.values()];
}

function refreshFavoriteButton() {
  const peer = !state.favSeparate && pairedAccount();
  const other = Object.values(state.favSources).find(s => !s.primary);
  const total = state.favCount + (peer ? other?.favorite_count || 0 : 0);
  const count = peer && !other ? "" : ` (${total})`;
  $("btnMyFavorites").textContent = (peer ? "★ 合并收藏" : "★ 收藏") + count;
}

function ownerGroups(ids) {
  const groups = new Map();
  for (const id of ids) {
    const owner = state.favOwners.get(id);
    const key = owner?.origin;
    if (!groups.has(key)) groups.set(key, [owner, []]);
    groups.get(key)[1].push(id);
  }
  return [...groups.values()];
}

function updateFavoriteBadge(count, folders = null) {
  state.favCount = count || 0;
  refreshFavoriteButton();
  if (Array.isArray(folders)) {
    state.favFolders = folders;
    if (!visibleFolders().some(f => f.name === state.activeFavFolder)) {
      state.activeFavFolder = "all";
      state.favDirect = false;
    }
    if (!folders.some(f => f.name === state.targetFavFolder)) state.targetFavFolder = "默认收藏";
    if (state.sidebarMode !== "discover" && !folders.some(f => f.name === state.recFavFolder)) state.recFavFolder = "all";
    syncFavFolderSelects();
    renderFavFolderBar();
  }
}

function syncFavFolderSelects() {
  const folders = state.favFolders.length
    ? state.favFolders
    : [{ name: "默认收藏", count: 0 }];
  const sel = $("actionFavFolderSelect");
  if (sel) {
    sel.innerHTML = folders
      .map(
        (f) => `<option value="${escapeHtml(f.name)}" ${f.name === state.targetFavFolder ? "selected" : ""}>★ ${escapeHtml(f.name)} (${f.count || 0})</option>`
      )
      .join("");
  }
  const recSel = $("recFavFolder");
  if (recSel) {
    recSel.innerHTML = [
      `<option value="all" ${state.recFavFolder === "all" ? "selected" : ""}>✨ 综合全部收藏品味</option>`,
      ...recFolders().map(
        (f) => `<option value="${escapeHtml(f.name)}" ${state.recFavFolder === f.name ? "selected" : ""}>按「${escapeHtml(f.name)}」品味 (${f.count || 0})</option>`
      ),
    ].join("");
  }
}

function favPath(name, folders = visibleFolders()) {
  const path = [];
  let folder = folders.find(f => f.name === name);
  while (folder) {
    path.unshift(folder);
    folder = folder.parent && folders.find(f => f.name === folder.parent);
  }
  return path;
}

function renderFavFolderBar() {
  const bar = $("favFolderBar");
  if (!bar) return;
  const showBar =
    state.onlyFav &&
    !["session", "ai", "discover", "similar"].includes(state.sidebarMode);
  bar.classList.toggle("hidden", !showBar);
  if (!showBar) return;

  const folders = visibleFolders();
  const merged = mergedFavorites();
  const roots = folders.filter(f => !f.parent);
  const totalFav = folders.reduce((acc, f) => acc + (f.direct_count ?? f.count ?? 0), 0);
  const path = favPath(state.activeFavFolder, folders);
  const parents = new Set(state.favFolders.map(f => f.parent));
  const chip = (f) => {
    const label = f.parent ? f.name.slice(f.parent.length + 3) : f.name;
    const canDelete = !merged && f.name !== "默认收藏" && !parents.has(f.name);
    return `
      <button type="button" class="fav-chip ${path.includes(f) ? "active" : ""}" data-fav-folder="${escapeHtml(f.name)}">
        <span>${escapeHtml(label)} (${f.count || 0})</span>
        ${canDelete ? `<span class="fav-del" data-del-fav-folder="${escapeHtml(f.name)}" title="删除并将收藏移回「${escapeHtml(f.parent || "默认收藏")}」">✕</span>` : ""}
      </button>`;
  };
  const chips = [
    `<button type="button" class="fav-chip ${state.activeFavFolder === "all" ? "active" : ""}" data-fav-folder="all">全部收藏 (${totalFav})</button>`,
    ...roots.map(chip),
  ];
  if (!state.favSeparate && pairedAccount()) {
    chips.unshift(`<button class="fav-chip" id="btnFavScope">${merged ? "管理当前" + recLabel(state.summary) + "收藏夹" : "返回合并收藏"}</button>`);
  }
  if (!merged) chips.push(
    `<button type="button" class="fav-chip" id="btnNewFavFolder" style="border-style:dashed;">＋ 新建收藏夹</button>`,
    `<button type="button" class="fav-chip" id="btnAutoClassifyFav" style="background:linear-gradient(135deg,#ec4899,#8b5cf6);border-color:transparent;color:#fff;font-weight:600;">✨ AI 一键智能分类</button>`,
  );
  for (const parent of path) {
    const children = folders.filter(f => f.parent === parent.name);
    const current = parent.name === state.activeFavFolder;
    const key = escapeHtml(parent.name);
    chips.push(`<div class="fav-subrow">
      <span class="fav-subtitle">↳ ${escapeHtml(parent.parent ? parent.name.slice(parent.parent.length + 3) : parent.name)}</span>
      ${children.length ? `
        <button class="fav-chip ${current && !state.favDirect ? "active" : ""}" data-fav-folder="${key}">全部 (${parent.count})</button>
        <button class="fav-chip ${current && state.favDirect ? "active" : ""}" data-fav-folder="${key}" data-direct="1">未细分 (${parent.direct_count})</button>
        ${children.map(chip).join("")}` : ""}
      ${current && !merged ? `<button class="fav-chip fav-cluster" id="btnFavSubClusters" title="用已有子分类比对本层新图，原图保持原位">ArcFace 继续细分</button>` : ""}
    </div>`);
  }
  bar.innerHTML = chips.join("");
  $("btnFavScope")?.addEventListener("click", () => {
    state.favCurrentOnly = merged;
    openMyFavoritesView(true);
  });

  bar.querySelectorAll("[data-fav-folder]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      if (e.target.dataset.delFavFolder) return;
      state.activeFavFolder = btn.dataset.favFolder;
      state.favDirect = btn.dataset.direct === "1";
      if (state.favFolders.some(f => f.name === state.activeFavFolder)) {
        state.targetFavFolder = state.activeFavFolder;
        syncFavFolderSelects();
      }
      state.page = 1;
      renderFavFolderBar();
      loadItems();
    });
  });

  bar.querySelectorAll("[data-del-fav-folder]").forEach((delBtn) => {
    delBtn.addEventListener("click", async (e) => {
      e.stopPropagation();
      const name = delBtn.dataset.delFavFolder;
      const parent = state.favFolders.find(f => f.name === name)?.parent;
      const fallback = parent || "默认收藏";
      if (!window.confirm(`确定删除「${name}」吗？里面的收藏会移回「${fallback}」。`)) return;
      try {
        const res = await apiPost("/api/favorites/folders", { action: "delete", name });
        if (state.activeFavFolder === name) state.activeFavFolder = parent || "all";
        if (state.targetFavFolder === name) state.targetFavFolder = fallback;
        if (state.recFavFolder === name) state.recFavFolder = fallback;
        state.favDirect = false;
        state.page = 1;
        savePrefs({ target_fav_folder: state.targetFavFolder, rec_fav_folder: state.recFavFolder });
        updateFavoriteBadge(res.favorite_count, res.fav_folders);
        loadItems();
        showToast(`已删除收藏夹「${name}」`);
      } catch (err) {
        showToast(err.message);
      }
    });
  });

  const newBtn = $("btnNewFavFolder");
  if (newBtn) {
    newBtn.onclick = async () => {
      const name = window.prompt("请输入新收藏夹名称（例如：古风壁纸 / 重要发票 / 搞笑图）：");
      if (!name || !name.trim()) return;
      try {
        const res = await apiPost("/api/favorites/folders", { action: "create", name: name.trim() });
        state.targetFavFolder = name.trim();
        updateFavoriteBadge(res.favorite_count, res.fav_folders);
        showToast(`已新建收藏夹「${name.trim()}」`);
      } catch (err) {
        showToast(err.message);
      }
    };
  }

  const aiClsBtn = $("btnAutoClassifyFav");
  if (aiClsBtn) {
    aiClsBtn.onclick = async () => {
      const ok = window.confirm(
        "将使用 AI 自动归类「默认收藏」中尚未分类的图片。\n（所有已建好的自定义收藏夹与 ArcFace 人物子收藏夹会自动保护，不会被覆盖）\n\n是否开始？"
      );
      if (!ok) return;
      try {
        showToast("正在使用内置 CLIP 模型智能归类未分类收藏...");
        const res = await apiPost("/api/favorites/auto-classify", { only_default: true });
        updateFavoriteBadge(res.favorite_count, res.fav_folders);
        loadItems();
        const protHint = res.protected_custom ? `（已自动保护 ${res.protected_custom} 张自定义/人物子夹图片）` : "";
        if (res.moved > 0) {
          const detail = Object.entries(res.breakdown || {})
            .map(([k, v]) => `${k} ${v}张`)
            .join("、");
          showToast(`✨ AI 已自动归类 ${res.moved} 张收藏：${detail}${protHint}`);
        } else {
          showToast(`「默认收藏」里暂无需要归类的图片${protHint}`);
        }
      } catch (err) {
        showToast(`AI 分类失败：${err.message}`);
      }
    };
  }

  const subClsBtn = $("btnFavSubClusters");
  if (subClsBtn) {
    subClsBtn.onclick = () => {
      const folder = state.favFolders.find(f => f.name === state.activeFavFolder);
      if (folder?.direct_count == null) {
        showToast("请重新运行 start.bat 并刷新页面，以启用收藏子分类");
        return;
      }
      if (!folder.direct_count) {
        showToast("本层已全部细分，请选择一个子分类继续");
        return;
      }
      state.clusterContext = "favorites";
      if ($("favClusterModalTitle")) {
        $("favClusterModalTitle").textContent = `细分「${folder.name}」 · 本层未细分 ${folder.direct_count} 项`;
      }
      $("favClusterModal").classList.remove("hidden");
      syncFavClusterThresholdOptions();
      loadFavSubClusters();
    };
  }
}

function syncFavClusterThresholdOptions() {
  const mode = $("favClusterMode").value;
  const sel = $("favClusterThreshold");
  if (mode === "arcface") {
    sel.innerHTML = `
      <option value="0.38">宽松认脸 (0.38)</option>
      <option value="0.45" selected>标准认脸 (0.45 推荐)</option>
      <option value="0.55">严格认脸 (0.55)</option>
    `;
  } else {
    sel.innerHTML = `
      <option value="0.82">宽松同风格 (82%)</option>
      <option value="0.86" selected>适中同套 (86% 推荐)</option>
      <option value="0.90">严格相似 (90%)</option>
    `;
  }
}

let clusterRequest = 0;

async function loadFavSubClusters() {
  const request = ++clusterRequest;
  const parent = state.activeFavFolder;
  const list = $("favClusterList");
  const mode = $("favClusterMode").value || "arcface";
  const th = $("favClusterThreshold").value || (mode === "arcface" ? "0.45" : "0.86");
  const isAiCtx = state.clusterContext === "ai";
  $("favClusterSummary").textContent =
    mode === "arcface"
      ? `正在用离线 ArcFace 模型检测${isAiCtx ? "当前 AI 命中" : "收藏夹"}中的人脸并按同一人聚拢（首次会缓存人脸特征）...`
      : `正在使用 CLIP 向量聚拢${isAiCtx ? "当前 AI 命中" : "收藏夹"}的相似画风与同套写真...`;
  list.innerHTML = "";
  try {
    let res;
    if (isAiCtx) {
      res = await apiPost("/api/ai/face-cluster", {
        item_ids: state.allFilteredIds || [],
        mode,
        threshold: parseFloat(th),
        max_items: 300,
      });
    } else {
      const qs = new URLSearchParams({
        fav_folder: parent,
        mode,
        threshold: th,
      });
      res = await apiGet(`/api/favorites/ai-subclusters?${qs.toString()}`);
    }
    if (request !== clusterRequest) return;
    const targets = isAiCtx ? [] : state.favFolders.filter(f => f.parent === parent);
    const compare = targets.length && res.mode === "arcface" && res.reference_count !== undefined;
    let matchHint = "";
    if (compare) {
      matchHint = `参考已有分类的 ${res.reference_count} 张单人照，建议归入 ${res.matched_count} 张新图。原图保持原位。`;
    } else if (targets.length && res.mode === "arcface") {
      matchHint = "旧服务仅支持新建子分类。重启服务并刷新后可匹配已有分类。";
    }
    if (!res.clusters || !res.clusters.length) {
      $("favClusterSummary").textContent =
        mode === "arcface"
          ? `${matchHint}已扫描 ${res.indexed_count || 0} 张图片，暂无可聚类的人脸（可切换「CLIP 相似风格」模式）。`
          : "当前范围暂无可聚类的已建库图片。";
      list.innerHTML = `<div class="empty-hint">暂无子聚类结果</div>`;
      return;
    }
    const modeTag = res.mode === "arcface" ? `ArcFace 检出 ${res.face_count} 张人脸` : `CLIP 向量分析 ${res.indexed_count} 张`;
    const capHint = res.capped ? `（共命中 ${res.total_candidates} 张，按当前排序优先分析前 ${res.analyzed_limit} 张）` : "";
    $("favClusterSummary").innerHTML =
      `${modeTag} → 聚出 <strong>${res.cluster_count}</strong> 个子组${capHint}${matchHint ? "<br>" + matchHint : ""}`;

    list.innerHTML = res.clusters
      .map((cl) => {
        const reference = cl.reference_item
          ? `<div class="session-thumb-item face-reference" title="已有分类的参考图，不会移动">
               ${renderThumbMedia(cl.reference_item)}<span>原组参考</span>
             </div>` : "";
        const targetSelect = compare
          ? `<select class="select" data-fcl-target aria-label="选择目标子分类">
              <option value="">新建子分类</option>
              ${targets.map(f => `<option value="${escapeHtml(f.name)}" ${f.name === cl.existing_folder ? "selected" : ""}>
                ${escapeHtml(f.name.slice(parent.length + 3))} (${f.count})
              </option>`).join("")}
            </select>` : "";
        const thumbs = cl.preview_items
          .map(
            (p) => `
            <div class="session-thumb-item" style="height:88px;">
              ${renderThumbMedia(p)}
            </div>`
          )
          .join("");
        return `
          <div class="session-card" style="padding:10px 12px;">
            <div class="session-card-head">
              <div>
                <div class="session-title">${escapeHtml(cl.suggested_name)}</div>
                <div class="muted" style="font-size:12px;">共 ${cl.count} 张 · ${formatBytes(cl.total_bytes)} · ${escapeHtml(cl.ai_sub_label)}</div>
              </div>
              <div class="session-actions">
                <button class="btn btn-sm btn-secondary" data-fcl-select="${escapeHtml(cl.cluster_id)}">勾选本组</button>
                ${targetSelect}
                <button class="btn btn-sm btn-primary" data-fcl-save="${escapeHtml(cl.cluster_id)}">${isAiCtx ? "存为独立收藏夹" : cl.existing_folder ? "加入已有分类" : "存为子分类"}</button>
                ${isAiCtx ? `<button class="btn btn-sm btn-danger-soft" data-fcl-recycle="${escapeHtml(cl.cluster_id)}">移入回收站</button>` : ""}
              </div>
            </div>
            <div class="session-thumbs ${reference ? "face-matches" : ""}">${reference}${thumbs}</div>
          </div>
        `;
      })
      .join("");

    const cMap = new Map(res.clusters.map((c) => [c.cluster_id, c]));
    list.querySelectorAll("[data-fcl-select]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const cl = cMap.get(btn.dataset.fclSelect);
        if (!cl) return;
        cl.item_ids.forEach((id) => state.selectedIds.add(id));
        renderMediaGrid();
        updateActionBar();
        $("favClusterModal").classList.add("hidden");
        showToast(`已勾选「${cl.suggested_name}」的 ${cl.item_ids.length} 张图片`);
      });
    });
    list.querySelectorAll("[data-fcl-save]").forEach((btn) => {
      const target = btn.parentElement.querySelector("[data-fcl-target]");
      if (target) target.onchange = () => {
        btn.textContent = target.value ? "加入已有分类" : "存为子分类";
      };
      btn.addEventListener("click", async () => {
        const cl = cMap.get(btn.dataset.fclSave);
        if (!cl) return;
        if (isAiCtx) {
          const name = window.prompt("请输入收藏夹名称：", cl.suggested_name);
          if (name?.trim()) await toggleFavorite(cl.item_ids, true, name.trim());
          return;
        }
        const existing = target?.value || "";
        let name = "";
        if (!existing) {
          const base = cl.existing_folder ? "新人物" : cl.suggested_name;
          let suggestion = base;
          let n = 2;
          while (state.favFolders.some(f => f.name === `${parent} / ${suggestion}`)) {
            suggestion = `${base} (${n++})`;
          }
          name = window.prompt(`在「${parent}」下新建子分类，输入子分类名称：`, suggestion)?.trim();
          if (!name) return;
        }
        btn.disabled = true;
        try {
          const saved = await apiPost("/api/favorites/subfolder", {
            parent, name, existing_folder: existing, item_ids: cl.item_ids,
          });
          updateFavoriteBadge(saved.favorite_count, saved.fav_folders);
          $("favClusterModal").classList.add("hidden");
          state.page = 1;
          await loadItems();
          showToast(`已将 ${saved.changed} 项归入「${saved.folder}」`);
        } catch (err) {
          showToast(err.message);
        } finally {
          btn.disabled = false;
        }
      });
    });
    list.querySelectorAll("[data-fcl-recycle]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const cl = cMap.get(btn.dataset.fclRecycle);
        if (!cl) return;
        await performDelete(cl.item_ids, false);
        loadFavSubClusters();
      });
    });
  } catch (err) {
    if (request === clusterRequest) $("favClusterSummary").textContent = `子聚类失败：${err.message}`;
  }
}

function openMyFavoritesView(keepScope = false) {
  if (!keepScope) state.favCurrentOnly = false;
  state.groupType = "all";
  $("groupTypeTabs").querySelectorAll(".tab").forEach(t => t.classList.toggle("active", t.dataset.type === "all"));
  // Switch to normal media grid with clean filters showing ALL favorited items
  state.onlyFav = true;
  state.activeFavFolder = "all";
  state.favDirect = false;
  state.onlyDup = false;
  state.mediaType = "all";
  state.month = "all";
  state.minMb = "0";
  state.itemSearch = "";
  state.activeSourceId = "all";
  state.activeFeatureId = "all";
  state.page = 1;

  $("filterOnlyFav").checked = true;
  $("filterOnlyDup").checked = false;
  $("filterMediaType").value = "all";
  syncMediaTypeSwitch();
  $("filterMonth").value = "all";
  $("filterMinMb").value = "0";
  $("itemSearchInput").value = "";

  if (["session", "ai", "discover", "similar"].includes(state.sidebarMode)) {
    switchSidebarMode(hasRealSourceGroups(state.summary) ? "source" : "feature");
  } else {
    renderFavFolderBar();
    renderGroupList();
    loadItems();
  }
}

function updateTrashBadge(summaryObj) {
  const btn = $("btnTrashBin");
  const cnt = summaryObj?.count || 0;
  if (btn) {
    btn.textContent = `♻ 回收站 (${cnt})`;
  }
}

async function autoPurgeExpiredTrash() {
  if (!state.summary || state.summary.is_demo || state.trashExpireDays <= 0) return;
  try {
    const res = await apiPost("/api/trash/purge-expired", { expire_days: state.trashExpireDays });
    if (res.state) updateTrashBadge(res.state.trash_summary);
    if (res.purged_count > 0 || res.errors?.length) {
      showToast(cleanupResult(res, res.purged_count && `已自动清理 ${res.purged_count} 个过期回收站文件，释放 ${formatBytes(res.freed_bytes)}`));
    }
  } catch {
    // ignore
  }
}

async function openTrashModal() {
  $("trashModal").classList.remove("hidden");
  await loadTrashList();
}

async function loadTrashList() {
  $("trashSummaryText").textContent = "正在加载内置回收站...";
  $("trashGrid").innerHTML = "";
  try {
    const res = await apiGet("/api/trash");
    state.trashEntries = res.entries || [];
    updateTrashBadge(res.summary);
    const expireHint =
      state.trashExpireDays > 0
        ? `当前策略：超过 ${state.trashExpireDays} 天后下次启动自动删除（可在「⚙ 设置」中调整）`
        : "当前策略：永不自动删除（可在「⚙ 设置」中开启定时清理）";
    $("trashSummaryText").innerHTML =
      `共 <strong>${res.summary?.count || 0}</strong> 项 · 占用 <strong>${formatBytes(res.summary?.total_bytes || 0)}</strong><br/><span class="muted">${expireHint}</span>`;

    if (!state.trashEntries.length) {
      $("trashGrid").innerHTML = `<div class="empty-hint" style="grid-column:1/-1;">回收站空空如也</div>`;
      return;
    }

    const nowSec = Date.now() / 1000;
    $("trashGrid").innerHTML = state.trashEntries
      .map((e) => {
        const mediaHtml =
          e.is_video_file && !e.thumb_trash_path
            ? `<video src="/api/trash/media?id=${encodeURIComponent(e.trash_id)}&variant=ori" preload="auto" muted playsinline onloadedmetadata="if(this.duration>0.1)this.currentTime=0.1" onseeked="this.pause()"></video>`
            : `<img src="/api/trash/media?id=${encodeURIComponent(e.trash_id)}&variant=thumb" alt="" loading="lazy" />`;
        let remainTag = "永久保留";
        if (state.trashExpireDays > 0) {
          const leftDays = Math.max(0, state.trashExpireDays - (nowSec - (e.deleted_at || nowSec)) / 86400);
          remainTag = leftDays >= 1 ? `剩 ${leftDays.toFixed(1)} 天` : `即将清理`;
        }
        return `
          <div class="trash-card">
            <div class="trash-thumb-box" data-trash-preview="${escapeHtml(e.trash_id)}">
              <span class="media-type-tag">${escapeHtml(remainTag)}</span>
              <span class="media-size-tag">${formatBytes(e.total_size)}</span>
              ${mediaHtml}
            </div>
            <div class="trash-card-foot">
              <div class="muted" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" title="${escapeHtml(e.filename)}">${escapeHtml(e.filename)}</div>
              <div class="muted">${formatTime(e.deleted_at)}</div>
              <div class="trash-card-btns">
                <button class="btn btn-sm btn-secondary" data-trash-restore="${escapeHtml(e.trash_id)}">↩ 还原</button>
                <button class="btn btn-sm btn-danger-soft" data-trash-del="${escapeHtml(e.trash_id)}">✕ 删掉</button>
              </div>
            </div>
          </div>
        `;
      })
      .join("");

    $("trashGrid").querySelectorAll("[data-trash-preview]").forEach((box) => {
      box.addEventListener("click", () => {
        const entry = state.trashEntries.find((x) => x.trash_id === box.dataset.trashPreview);
        if (!entry) return;
        state.previewList = [];
        $("btnPreviewPrev").classList.add("hidden");
        $("btnPreviewNext").classList.add("hidden");
        $("previewZoomBar").classList.add("hidden");
        const stage = $("previewStage");
        const url = `/api/trash/media?id=${encodeURIComponent(entry.trash_id)}&variant=ori`;
        $("previewTitle").textContent = `♻ 回收站预览 · ${entry.filename}`;
        stage.innerHTML = entry.is_video_file
          ? `<video src="${url}" controls autoplay playsinline></video>`
          : `<img src="${url}" alt="${escapeHtml(entry.filename)}" />`;
        $("previewMeta").innerHTML = `
          <div class="meta-kv"><span>状态</span><strong style="color:#fbbf24;">位于软件内置回收站</strong></div>
          <div class="meta-kv"><span>移入时间</span><strong>${formatTime(entry.deleted_at)}</strong></div>
          <div class="meta-kv"><span>体积</span><strong>${formatBytes(entry.total_size)}</strong></div>
          <div class="meta-kv"><span>原始路径</span><code>${escapeHtml(entry.orig_path)}</code></div>
          <div style="margin-top:auto;display:flex;flex-direction:column;gap:8px;">
            <button class="btn btn-primary" id="btnTrashPrevRestore">↩ 还原到原目录</button>
            <button class="btn btn-danger" id="btnTrashPrevDel">✕ 彻底删除</button>
          </div>
        `;
        updatePreviewSelection();
        $("btnTrashPrevRestore").onclick = async () => {
          await restoreTrash([entry.trash_id]);
          $("previewModal").classList.add("hidden");
        };
        $("btnTrashPrevDel").onclick = async () => {
          if (await deleteTrashPermanent([entry.trash_id], false)) closeDeletedPreview();
        };
        $("previewModal").classList.remove("hidden");
      });
    });

    $("trashGrid").querySelectorAll("[data-trash-restore]").forEach((btn) => {
      btn.addEventListener("click", () => restoreTrash([btn.dataset.trashRestore]));
    });
    $("trashGrid").querySelectorAll("[data-trash-del]").forEach((btn) => {
      btn.addEventListener("click", () => deleteTrashPermanent([btn.dataset.trashDel], false));
    });
  } catch (err) {
    $("trashSummaryText").textContent = `加载回收站失败：${err.message}`;
  }
}

async function restoreTrash(trashIds) {
  if (!trashIds.length) return;
  try {
    const res = await apiPost("/api/trash/restore", { trash_ids: trashIds });
    if (res.state) applySummary(res.state);
    showToast(`已成功还原 ${res.restored_count} 项到原目录`);
    await loadTrashList();
    if (state.sidebarMode === "ai") await refreshAiStatus(true);
    else if (state.sidebarMode === "session") await loadSessions();
    else await loadItems();
  } catch (err) {
    showToast(`还原失败：${err.message}`);
  }
}

function cleanupResult(res, success) {
  const errors = res.errors || [];
  const skipped = res.skipped || [];
  const messages = success ? [success] : [];
  if (errors.length) {
    const reason = errors[0].reason || "";
    const hint = /WinError (32|33)\b/.test(reason)
      ? "文件被占用，请关闭其他播放器或聊天软件中的预览后重试"
      : /WinError 5\b|Errno 13\b/.test(reason)
        ? "没有操作权限，请检查文件权限或只读属性"
        : reason.split(": '")[0] || "请稍后重试";
    messages.push(`${errors.length} 个文件处理失败，${hint}`);
  }
  if (skipped.length) messages.push(`有 ${skipped.length} 个文件跳过，${skipped[0].reason}`);
  if (res.missing_count) messages.push(`${res.missing_count} 项已不在列表，请重新扫描`);
  if (res.skipped_favorites) messages.push(`收藏保护已跳过 ${res.skipped_favorites} 项`);
  if (res.dislike_warning) messages.push(res.dislike_warning);
  else if (res.dislikes_added) messages.push(`新增 ${res.dislikes_added} 项不喜欢`);
  return messages.join(" · ") || "没有文件被清理，请刷新后重试";
}

async function deleteTrashPermanent(trashIds, deleteAll) {
  const msg = deleteAll
    ? "确定要【清空回收站】并彻底物理删除全部文件吗？此操作不可恢复！"
    : `确定要彻底物理删除这 ${trashIds.length} 项吗？此操作不可恢复！`;
  if (!window.confirm(msg)) return;
  try {
    const res = await apiPost("/api/trash/delete", { trash_ids: trashIds, all: deleteAll });
    if (res.state) applySummary(res.state);
    showToast(cleanupResult(res, res.deleted_count && `已彻底删除 ${res.deleted_count} 项，释放 ${formatBytes(res.freed_bytes)}`));
    await loadTrashList();
    return res.deleted_count > 0;
  } catch (err) {
    showToast(`彻底删除失败：${err.message}`);
  }
}

function applySummary(summary, opts = {}) {
  state.summary = summary;
  syncMediaTypeSwitch();
  const wx = summary.platform === "wechat";
  const account = summary.account_dir?.split(/[\\/]/).pop();
  renderPlatformSwitch();
  $("activeAccount").textContent = summary.is_demo ? "演示数据" : `${wx ? "微信" : "QQ"} · ${account}`;
  $("activeAccount").title = summary.account_dir || "";
  $("btnJunkClean").classList.toggle("hidden", wx);
  $("diagBanner").classList.toggle("hidden", !wx);
  $("btnBannerDemo").classList.toggle("hidden", wx);
  $("diagBannerText").textContent = wx
    ? `微信 · 图片可能是消息缩略图。已跳过 ${summary.diagnostics?.skipped_dat || 0} 个 .dat 缓存，未读取聊天数据库。`
    : "";
  if (Array.isArray(summary.feature_groups)) {
    state.featureGroups = summary.feature_groups;
  } else if (summary.feature_groups === null) {
    state.featureGroups = [];
  }
  const stats = summary.stats || {};
  $("statTotalSize").textContent = formatBytes(stats.total_bytes || 0);
  $("statImageCount").textContent = String(stats.image_count || 0);
  $("statVideoCount").textContent = String(stats.video_count || 0);
  $("statGroupCount").textContent = String((summary.groups || []).length);
  updateFavoriteBadge(summary.favorite_count || 0, summary.fav_folders || null);
  updateTrashBadge(summary.trash_summary);

  if (opts.skipSidebarRender) return;

  // Months select
  const monthSel = $("filterMonth");
  const prevMonth = monthSel.value;
  monthSel.innerHTML = `<option value="all">全部月份</option>`;
  (summary.months || []).forEach((m) => {
    const opt = document.createElement("option");
    opt.value = m;
    opt.textContent = m;
    monthSel.appendChild(opt);
  });
  if ([...monthSel.options].some((o) => o.value === prevMonth)) {
    monthSel.value = prevMonth;
  }


  syncSourceTabVisibility(summary);
  renderGroupList();
}

function renderThumbMedia(item) {
  const keyParam = item.media_key ? `&k=${encodeURIComponent(item.media_key)}` : "";
  if (item.is_video_file && !item.has_thumb) {
    // Force browser to decode and paint first frame at 0.1s for MP4 without local thumb
    const oriUrl = `/api/media?id=${encodeURIComponent(item.id)}${keyParam}${recOrigin(item)}&variant=ori`;
    return `<video src="${oriUrl}" preload="auto" muted playsinline onloadedmetadata="if(this.duration>0.1)this.currentTime=0.1" onseeked="this.pause()"></video>`;
  }
  const thumbUrl = `/api/media?id=${encodeURIComponent(item.id)}${keyParam}${recOrigin(item)}&variant=thumb`;
  return `<img src="${thumbUrl}" alt="${escapeHtml(item.filename || "")}" loading="lazy" />`;
}

function renderGroupList() {
  const container = $("groupList");
  if (state.sidebarMode === "month") {
    renderMonthGroupList(container);
    return;
  }
  if (state.sidebarMode === "feature") {
    renderFeatureGroupList(container);
    return;
  }
  if (state.sidebarMode === "ai") {
    renderAiSidebar(container);
    return;
  }
  if (state.sidebarMode === "discover") {
    const folders = recFolders();
    container.innerHTML = `
      <div class="empty-hint" style="text-align:left;line-height:1.7;">
        <strong style="color:#f1f5f9;">✨ 猜你喜欢（品味瀑布流）</strong><br/>
        ${state.recSeparate ? "分库打分，两边各用自己的收藏和不喜欢，再混排展示。" : "混源时，两边的收藏和不喜欢共同影响排序。"}蓝色 QQ、绿色微信标明来源，操作保存在原账号。<br/>
        • <span style="color:#fbbf24;font-weight:700;">★ 收藏</span>：喜欢就收进收藏夹，越用越懂你<br/>
        • <span style="color:#94a3b8;font-weight:700;">⏭ 跳过</span>：中立略过，不影响品味权重<br/>
        • <span style="color:#fca5a5;font-weight:700;">👎 不喜欢</span>：降低此类画风权重
      </div>
      <div style="padding:4px 10px;font-size:12px;color:var(--text-muted);">按收藏夹切换品味来源</div>
      <div class="group-item ${state.recFavFolder === "all" ? "active" : ""}" data-rec-folder="all">
        <div class="group-avatar" style="display:flex;align-items:center;justify-content:center;background:linear-gradient(135deg,#ec4899,#8b5cf6);color:#fff;font-weight:700;">✨</div>
        <div class="group-info">
          <div class="group-name-row"><span class="group-name">综合全部收藏品味</span></div>
          <div class="group-sub">融合所有收藏夹偏好</div>
        </div>
      </div>
      ${folders
        .map(
          (f) => `
        <div class="group-item ${state.recFavFolder === f.name ? "active" : ""}" data-rec-folder="${escapeHtml(f.name)}">
          <div class="group-avatar" style="display:flex;align-items:center;justify-content:center;background:rgba(245,158,11,0.2);color:#fbbf24;font-weight:700;">★</div>
          <div class="group-info">
            <div class="group-name-row"><span class="group-name">${escapeHtml(f.name)}</span></div>
            <div class="group-sub">${f.count || 0} 张收藏样本</div>
          </div>
        </div>`
        )
        .join("")}
    `;
    container.querySelectorAll("[data-rec-folder]").forEach((el) => {
      el.addEventListener("click", () => {
        state.recFavFolder = el.dataset.recFolder || "all";
        savePrefs({ rec_fav_folder: state.recFavFolder });
        if ($("recFavFolder")) $("recFavFolder").value = state.recFavFolder;
        state.recPage = 1;
        renderGroupList();
        loadDiscoverFeed();
      });
    });
    return;
  }
  if (state.sidebarMode === "similar") {
    container.innerHTML = `
      <div class="empty-hint" style="text-align:left;line-height:1.7;">
        <strong style="color:#f1f5f9;">视觉相似图检查（默认保留高清）</strong><br/>
        基于已建库的 CLIP 512 维视觉向量，找出原图与微信/QQ 转发压缩版、轻微裁剪或连拍相似图。<br/>
        • <span style="color:#6ee7b7;font-weight:700;">绿框「保留」</span>：自动优先保留已收藏 / 原图 / 体积最大的高清版本<br/>
        • <span style="color:#fca5a5;font-weight:700;">红框「待删」</span>：低清压缩副本，可单组或一键移入内置回收站<br/>
        • 如需改留另一张，点击卡片下方「改留这张」即可切换
      </div>
    `;
    return;
  }
  if (state.sidebarMode === "session") {
    const customGroups = (state.summary?.groups || []).filter((g) => g.type !== "unassigned");
    container.innerHTML = `
      <div class="empty-hint" style="text-align:left;line-height:1.65;">
        <strong style="color:#f1f5f9;">连发会话聚簇模式</strong><br/>
        系统已把时间连续的图片/视频自动聚成右侧的一叠叠会话。<br/>
        • 扫一眼缩略图认出是哪个群或好友<br/>
        • 点「整叠归类」即可持久化保存分组<br/>
        • 或直接点「整叠彻底根除」释放空间
      </div>
      ${
        customGroups.length
          ? `<div style="padding:4px 10px;font-size:12px;color:var(--text-muted);">已归类分组（${customGroups.length}）</div>` +
            customGroups
              .map(
                (g) => `
          <div class="group-item" data-jump-sid="${escapeHtml(g.source_id)}">
            <img class="group-avatar" src="/api/avatar?source_id=${encodeURIComponent(g.source_id)}" alt="" />
            <div class="group-info">
              <div class="group-name-row">
                <span class="group-name">${escapeHtml(g.display_name)}</span>
                <span class="badge ${g.type === "group" ? "badge-group" : "badge-friend"}">${g.type === "group" ? "群" : "好友"}</span>
              </div>
              <div class="group-sub">${g.image_count}图 ${g.video_count}视</div>
            </div>
            <div class="group-metrics">
              <div class="group-size">${formatBytes(g.total_bytes)}</div>
            </div>
          </div>`
              )
              .join("")
          : ""
      }
    `;
    container.querySelectorAll("[data-jump-sid]").forEach((el) => {
      el.addEventListener("click", () => {
        switchSidebarMode("source");
        state.activeSourceId = el.dataset.jumpSid;
        renderGroupList();
        loadItems();
      });
    });
    return;
  }
  const groups = state.summary?.groups || [];
  if (!groups.length) {
    container.innerHTML = `<div class="empty-hint">暂无扫描结果</div>`;
    return;
  }

  const maxBytes = Math.max(1, ...groups.map((g) => g.total_bytes || 0));
  const kw = state.groupSearch.trim().toLowerCase();

  const visible = groups.filter((g) => {
    if (state.groupType !== "all" && g.type !== state.groupType) return false;
    if (kw) {
      const hay = `${g.display_name} ${g.nickname} ${g.remark} ${g.uin} ${g.category}`.toLowerCase();
      if (!hay.includes(kw)) return false;
    }
    return true;
  });

  const totalAllBytes = state.summary?.stats?.total_bytes || 0;
  const totalAllCount = state.summary?.stats?.item_count || 0;

  const html = [];
  if (!kw) {
    html.push(`
      <div class="group-item ${state.activeSourceId === "all" ? "active" : ""}" data-sid="all">
        <div class="group-avatar" style="display:flex;align-items:center;justify-content:center;background:#1d4ed8;font-weight:700;">全</div>
        <div class="group-info">
          <div class="group-name-row">
            <span class="group-name">全部来源</span>
          </div>
          <div class="group-sub">${state.summary?.is_demo ? "演示数据集" : escapeHtml(state.summary?.account_dir || "")}</div>
        </div>
        <div class="group-metrics">
          <div class="group-size">${formatBytes(totalAllBytes)}</div>
          <div class="group-count">${totalAllCount} 项</div>
        </div>
      </div>
    `);
  }

  for (const g of visible) {
    const pct = Math.max(4, Math.round((g.total_bytes / maxBytes) * 100));
    const typeBadge =
      g.type === "group"
        ? `<span class="badge badge-group">群</span>`
        : g.type === "friend"
        ? `<span class="badge badge-friend">好友</span>`
        : `<span class="badge badge-unassigned">未归属</span>`;
    const remarkBadge = g.remark ? `<span class="badge badge-remark">备注</span>` : "";

    let subText = "";
    if (g.type === "unassigned") {
      subText = "未关联到好友或群聊";
    } else {
      const parts = [];
      if (g.remark && g.nickname && g.remark !== g.nickname) {
        parts.push(`昵称: ${g.nickname}`);
      }
      if (g.uin) parts.push(g.type === "group" ? `群号 ${g.uin}` : `QQ ${g.uin}`);
      if (g.category) parts.push(g.category);
      subText = parts.join(" · ");
    }

    html.push(`
      <div class="group-item ${state.activeSourceId === g.source_id ? "active" : ""}" data-sid="${escapeHtml(g.source_id)}">
        <img class="group-avatar" src="/api/avatar?source_id=${encodeURIComponent(g.source_id)}" alt="" loading="lazy" />
        <div class="group-info">
          <div class="group-name-row">
            <span class="group-name" title="${escapeHtml(g.display_name)}">${escapeHtml(g.display_name)}</span>
            ${typeBadge}
            ${remarkBadge}
          </div>
          <div class="group-sub" title="${escapeHtml(subText)}">${escapeHtml(subText)}</div>
          <div class="group-bar-wrap"><div class="group-bar-fill" style="width:${pct}%"></div></div>
        </div>
        <div class="group-metrics">
          <div class="group-size">${formatBytes(g.total_bytes)}</div>
          <div class="group-count">${g.image_count}图 ${g.video_count}视</div>
        </div>
      </div>
    `);
  }

  container.innerHTML = html.join("") || `<div class="empty-hint">无匹配分组</div>`;
  container.querySelectorAll(".group-item").forEach((el) => {
    el.addEventListener("click", () => {
      state.activeSourceId = el.dataset.sid;
      state.page = 1;
      renderGroupList();
      loadItems();
    });
  });
}

async function loadFeatureGroups() {
  if (state.featurePollTimer) {
    clearTimeout(state.featurePollTimer);
    state.featurePollTimer = null;
  }
  try {
    const res = await apiGet("/api/features");
    if (res.ready) {
      state.featureGroups = res.features || [];
      renderGroupList();
      return;
    }
    const done = res.done || 0;
    const total = Math.max(1, res.total || 0);
    const pct = Math.min(100, Math.round((done / total) * 100));
    $("groupList").innerHTML = `
      <div class="ai-status-card" style="margin:8px;">
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <strong>正在分析图片尺寸与 EXIF</strong>
          <strong>${pct}%</strong>
        </div>
        <div class="muted">进度：${done} / ${res.total || 0} 项</div>
        <div class="ai-progress-track"><div class="ai-progress-fill" style="width:${pct}%"></div></div>
      </div>
    `;
    state.featurePollTimer = setTimeout(() => {
      if (state.sidebarMode === "feature") {
        loadFeatureGroups();
      }
    }, 350);
  } catch (err) {
    $("groupList").innerHTML = `<div class="empty-hint">特征分析失败：${escapeHtml(err.message)}</div>`;
  }
}

function renderFeatureGroupList(container) {
  const groups = state.featureGroups || [];
  if (!groups.length) {
    container.innerHTML = `<div class="empty-hint">暂无特征分组数据</div>`;
    return;
  }
  const maxBytes = Math.max(1, ...groups.map((g) => g.total_bytes || 0));
  const kw = state.groupSearch.trim().toLowerCase();
  const visible = groups.filter(
    (g) => !kw || `${g.label} ${g.sublabel}`.toLowerCase().includes(kw)
  );
  const html = [
    `
      <div class="group-item ${state.activeFeatureId === "all" ? "active" : ""}" data-fid="all">
        <div class="group-avatar" style="display:flex;align-items:center;justify-content:center;background:#1d4ed8;font-weight:700;">全</div>
        <div class="group-info">
          <div class="group-name-row"><span class="group-name">全部智能特征</span></div>
          <div class="group-sub">共 ${groups.length} 个特征分组</div>
        </div>
        <div class="group-metrics">
          <div class="group-size">${formatBytes(state.summary?.stats?.total_bytes || 0)}</div>
          <div class="group-count">${state.summary?.stats?.item_count || 0} 项</div>
        </div>
      </div>
    `,
    ...visible.map((g) => {
      const pct = Math.max(4, Math.round((g.total_bytes / maxBytes) * 100));
      const iconText = g.is_exif ? "机" : g.video_count > 0 && g.image_count === 0 ? "视" : "图";
      const iconBg = g.is_exif ? "#059669" : g.video_count > 0 && g.image_count === 0 ? "#7c3aed" : "#0284c7";
      return `
        <div class="group-item ${state.activeFeatureId === g.feature_id ? "active" : ""}" data-fid="${escapeHtml(g.feature_id)}">
          <div class="group-avatar" style="display:flex;align-items:center;justify-content:center;background:${iconBg};font-weight:700;">${iconText}</div>
          <div class="group-info">
            <div class="group-name-row">
              <span class="group-name" title="${escapeHtml(g.label)}">${escapeHtml(g.label)}</span>
              ${g.is_exif ? `<span class="badge badge-remark">EXIF</span>` : ""}
            </div>
            <div class="group-sub">${escapeHtml(g.sublabel || "")}</div>
            <div class="group-bar-wrap"><div class="group-bar-fill" style="width:${pct}%"></div></div>
          </div>
          <div class="group-metrics">
            <div class="group-size">${formatBytes(g.total_bytes)}</div>
            <div class="group-count">${g.count} 项</div>
          </div>
        </div>
      `;
    }),
  ];
  container.innerHTML = html.join("");
  container.querySelectorAll(".group-item").forEach((el) => {
    el.addEventListener("click", () => {
      state.activeFeatureId = el.dataset.fid;
      state.page = 1;
      renderGroupList();
      loadItems();
    });
  });
}

function renderMonthGroupList(container) {
  const stats = state.summary?.month_stats || [];
  if (!stats.length) {
    container.innerHTML = `<div class="empty-hint">暂无月份数据</div>`;
    return;
  }
  const kw = state.groupSearch.trim().toLowerCase();
  const visible = stats.filter((s) => !kw || s.month.toLowerCase().includes(kw));
  const maxBytes = Math.max(1, ...stats.map((s) => s.total_bytes || 0));
  const html = [
    `
      <div class="group-item ${state.month === "all" ? "active" : ""}" data-month="all">
        <div class="group-avatar" style="display:flex;align-items:center;justify-content:center;background:#1d4ed8;font-weight:700;">全</div>
        <div class="group-info">
          <div class="group-name-row"><span class="group-name">全部月份</span></div>
          <div class="group-sub">共 ${stats.length} 个月份</div>
        </div>
        <div class="group-metrics">
          <div class="group-size">${formatBytes(state.summary?.stats?.total_bytes || 0)}</div>
          <div class="group-count">${state.summary?.stats?.item_count || 0} 项</div>
        </div>
      </div>
    `,
    ...visible.map((s) => {
      const pct = Math.max(4, Math.round((s.total_bytes / maxBytes) * 100));
      return `
      <div class="group-item ${state.month === s.month ? "active" : ""}" data-month="${escapeHtml(s.month)}">
        <div class="group-avatar" style="display:flex;align-items:center;justify-content:center;background:#334155;font-weight:700;font-size:13px;">${escapeHtml(s.month.slice(5))}月</div>
        <div class="group-info">
          <div class="group-name-row"><span class="group-name">${escapeHtml(s.month)}</span></div>
          <div class="group-sub">${s.image_count}图 ${s.video_count}视</div>
          <div class="group-bar-wrap"><div class="group-bar-fill" style="width:${pct}%"></div></div>
        </div>
        <div class="group-metrics">
          <div class="group-size">${formatBytes(s.total_bytes)}</div>
          <div class="group-count">${s.count} 项</div>
        </div>
      </div>
    `;
    }),
  ];
  container.innerHTML = html.join("");
  container.querySelectorAll(".group-item").forEach((el) => {
    el.addEventListener("click", () => {
      state.month = el.dataset.month;
      $("filterMonth").value = state.month;
      state.page = 1;
      renderGroupList();
      loadItems();
    });
  });
}

function syncMediaTypeSwitch() {
  const group = $("mediaTypeSwitch");
  group.classList.toggle("hidden", ["session", "discover", "similar"].includes(state.sidebarMode));
  const type = state.sidebarMode === "ai" ? state.aiMediaType : state.mediaType;
  for (const button of group.children) {
    button.disabled = !state.summary;
    button.setAttribute("aria-pressed", String(button.value === type));
  }
}

function changeMediaType(type) {
  const ai = state.sidebarMode === "ai";
  if (type === (ai ? state.aiMediaType : state.mediaType)) return;
  if (ai) {
    state.aiMediaType = type;
    $("aiMediaType").value = type;
    savePrefs({ ai_media_type: type });
  } else {
    state.mediaType = type;
    $("filterMediaType").value = type;
    savePrefs({ filter_media_type: type });
  }
  syncMediaTypeSwitch();
  state.page = 1;
  state.hasMorePages = false;
  $("pagination").classList.add("hidden");
  $("mediaGrid").scrollTop = 0;
  if (ai) loadAiItems();
  else loadItems();
}

// Both views share one grid. Ignore a late response from a previous filter or page.
let gridRequest = 0;

async function loadItems(append = false) {
  if (!["source", "feature", "month"].includes(state.sidebarMode)) return;
  const request = ++gridRequest;
  const qs = new URLSearchParams({
    source_id: state.sidebarMode === "source" ? state.activeSourceId : "all",
    group_type: state.sidebarMode === "source" && state.activeSourceId === "all" ? state.groupType : "all",
    feature_id: state.sidebarMode === "feature" ? state.activeFeatureId : "all",
    media_type: state.mediaType,
    month: state.month,
    min_mb: state.minMb,
    only_dup: state.onlyDup ? "1" : "0",
    only_fav: state.onlyFav ? "1" : "0",
    fav_folder: state.onlyFav ? state.activeFavFolder : "all",
    fav_direct: state.onlyFav && state.favDirect ? "1" : "0",
    hide_video_thumbs: state.hideVideoThumbs ? "1" : "0",
    q: state.itemSearch,
    sort: state.sort,
    page: String(state.page),
    page_size: String(state.pageSize),
  });

  const merged = mergedFavorites();
  if (merged) qs.set("peer", pairedAccount().account_dir);
  let data;
  try {
    data = await apiGet(`/api/items?${qs.toString()}`);
    if (merged && !data.sources) throw new Error("请重启清理器以启用合并收藏");
  } catch (err) {
    if (request === gridRequest) {
      if (!append) {
        state.currentItems = [];
        state.allFilteredIds = [];
        $("mediaGrid").textContent = err.message;
        $("activeGroupMeta").textContent = "";
        $("pagination").classList.add("hidden");
        state.hasMorePages = false;
      }
      showToast("读取列表失败：" + err.message);
    }
    return;
  }
  if (request !== gridRequest) return;
  for (const id of state.favOwners.keys()) {
    if (!state.selectedIds.has(id)) state.favOwners.delete(id);
  }
  if (data.sources) {
    state.favSources = data.sources;
    const owners = {};
    for (const [origin, source] of Object.entries(data.sources)) {
      owners[origin] = { origin, platform: source.platform };
    }
    for (const [id, token] of Object.entries(data.origins)) state.favOwners.set(id, owners[token]);
    refreshFavoriteButton();
    if (!append) renderFavFolderBar();
  }
  const incoming = data.items || [];
  state.currentItems = append ? [...state.currentItems, ...incoming] : incoming;
  state.allFilteredIds = data.all_ids || [];

  // Cache item sizes for selection summary
  incoming.forEach((it) => state.selectedSizes.set(it.id, it.total_size));

  const activeGroup = (state.summary?.groups || []).find((g) => g.source_id === state.activeSourceId);
  const activeFeat = (state.featureGroups || []).find((f) => f.feature_id === state.activeFeatureId);
  if (state.onlyFav) {
    const title = merged ? "QQ + 微信合并收藏" : recLabel(state.summary) + " 收藏";
    $("activeGroupTitle").textContent = `★ ${title} · ${state.activeFavFolder === "all" ? "全部" : state.activeFavFolder}${state.favDirect ? " · 未细分" : ""}`;
  } else if (state.sidebarMode === "feature") {
    $("activeGroupTitle").textContent = activeFeat ? activeFeat.label : "全部智能特征";
  } else if (state.sidebarMode === "month") {
    $("activeGroupTitle").textContent = state.month === "all" ? "全部月份" : `${state.month} 月份`;
  } else {
    $("activeGroupTitle").textContent = activeGroup
      ? `${activeGroup.display_name}${activeGroup.remark && activeGroup.nickname ? `（原名：${activeGroup.nickname}）` : ""}`
      : "全部来源";
  }
  $("activeGroupMeta").textContent = `当前筛选共 ${data.total} 项 · ${formatBytes(data.total_bytes)}`;

  renderMediaGrid(append);
  renderPagination(data.total, data.page, data.page_size, append);
}

function setCardChecked(card, checked) {
  card.classList.toggle("selected", checked);
  card.querySelector(".item-chk").checked = checked;
  card.querySelector(".media-edge-hint").textContent = checked ? "点击取消标记" : "点击边缘标记";
}

let gridSelection;

function bindGridSelection() {
  const grid = $("mediaGrid");
  const header = $("activeGroupBar");
  const box = $("gridMarquee");
  let drag = null;
  let frame = 0;
  let suppressHover = false;

  // Keep the anchor and card bounds in scrollable content coordinates.
  function draw() {
    const rect = grid.getBoundingClientRect();
    const scroll = grid.scrollTop;
    const x = Math.max(rect.left, Math.min(rect.left + grid.clientWidth, drag.x));
    const y = scroll + Math.max(0, Math.min(grid.clientHeight, drag.y - rect.top));
    const left = Math.min(drag.startX, x);
    const right = Math.max(drag.startX, x);
    const top = Math.min(drag.anchor, y);
    const bottom = Math.max(drag.anchor, y);
    const visibleTop = Math.max(0, top - scroll);
    Object.assign(box.style, {
      left: left + "px", top: rect.top + visibleTop + "px",
      width: right - left + "px",
      height: Math.min(grid.clientHeight, bottom - scroll) - visibleTop + "px",
    });
    if (!drag.cards) {
      drag.cards = Array.from(grid.querySelectorAll(".media-card"), card => {
        const r = card.getBoundingClientRect();
        return { card, id: card.dataset.id, left: r.left, right: r.right,
          top: r.top - rect.top + scroll, bottom: r.bottom - rect.top + scroll };
      });
    }

    const next = drag.extend ? new Set(drag.before) : new Set();
    for (const entry of drag.cards) {
      const hit = entry.left < right && entry.right > left && entry.top < bottom && entry.bottom > top;
      if (hit) {
        if (drag.toggle && drag.before.has(entry.id)) next.delete(entry.id);
        else next.add(entry.id);
      }
      const checked = next.has(entry.id);
      if (checked !== state.selectedIds.has(entry.id)) setCardChecked(entry.card, checked);
    }
    state.selectedIds = next;
    updateActionBar();
  }

  function tick() {
    frame = 0;
    const rect = grid.getBoundingClientRect();
    const edge = Math.min(40, rect.height / 4);
    const delta = drag.y - Math.max(rect.top + edge, Math.min(rect.bottom - edge, drag.y));
    const old = grid.scrollTop;
    if (delta) grid.scrollTop += Math.sign(delta) * Math.min(16, Math.ceil(Math.abs(delta) / 3));
    draw();
    if (grid.scrollTop !== old) schedule();
  }

  function schedule() {
    if (drag?.active && !frame) frame = requestAnimationFrame(tick);
  }

  function finish(cancel = false) {
    if (!drag) return;
    const { id, active, before } = drag;
    if (active && cancel) {
      state.selectedIds = before;
      grid.querySelectorAll(".media-card").forEach(card => setCardChecked(card, before.has(card.dataset.id)));
      updateActionBar();
    }
    drag = null;
    cancelAnimationFrame(frame);
    frame = 0;
    grid.classList.remove("selecting");
    box.hidden = true;
    if (grid.hasPointerCapture(id)) grid.releasePointerCapture(id);
  }

  function start(e) {
    if (drag || !e.isPrimary || e.button !== 0 || e.pointerType === "touch") return;
    if (e.target !== grid && !header.contains(e.target)) return;
    if (!state.currentItems.length || !grid.clientHeight) return;
    const rect = grid.getBoundingClientRect();
    if (e.clientX >= rect.left + grid.clientWidth || e.clientY >= rect.top + grid.clientHeight) return;
    clearTimeout(state.hoverTimer);
    closeHoverLightbox();
    e.preventDefault();
    grid.setPointerCapture(e.pointerId);
    drag = {
      id: e.pointerId, startX: e.clientX, startY: e.clientY, x: e.clientX, y: e.clientY,
      anchor: grid.scrollTop + Math.max(0, e.clientY - rect.top),
      extend: e.ctrlKey || e.metaKey || e.shiftKey, toggle: e.ctrlKey || e.metaKey,
      before: new Set(state.selectedIds), active: false,
    };
  }
  grid.addEventListener("pointerdown", start);
  header.addEventListener("pointerdown", start);
  grid.addEventListener("pointermove", e => {
    if (!drag || e.pointerId !== drag.id) return;
    drag.x = e.clientX;
    drag.y = e.clientY;
    if (!drag.active) {
      if (Math.hypot(drag.x - drag.startX, drag.y - drag.startY) < 4) return;
      drag.active = true;
      suppressHover = true;
      box.hidden = false;
      grid.classList.add("selecting");
    }
    schedule();
  });
  grid.addEventListener("pointerup", e => {
    if (e.pointerId !== drag?.id) return;
    if (drag.active) {
      drag.x = e.clientX;
      drag.y = e.clientY;
      draw();
    }
    finish();
  });
  for (const type of ["pointercancel", "lostpointercapture"]) {
    grid.addEventListener(type, e => { if (e.pointerId === drag?.id) finish(true); });
  }
  grid.addEventListener("scroll", schedule);
  grid.addEventListener("mouseover", e => {
    if (!drag && !e.buttons && !grid.contains(e.relatedTarget)) suppressHover = false;
  });
  grid.addEventListener("pointermove", () => { if (!drag) suppressHover = false; });
  window.addEventListener("blur", () => finish(true));
  window.addEventListener("resize", () => finish(true));
  return {
    cancel: () => finish(true),
    active: () => Boolean(drag),
    suppressHover: () => suppressHover,
    refresh: () => {
      if (drag) drag.cards = null;
      schedule();
    },
  };
}

function renderMediaGrid(append = false) {
  if (append) gridSelection.refresh();
  else gridSelection.cancel();
  const grid = $("mediaGrid");
  if (!state.currentItems.length) {
    grid.innerHTML = `<div class="empty-hint" style="grid-column:1/-1;">当前筛选条件下没有图片或视频</div>`;
    return;
  }

  grid.innerHTML = state.currentItems
    .map((it) => {
      const checked = state.selectedIds.has(it.id);
      const thumbUrl = `/api/media?id=${encodeURIComponent(it.id)}&variant=thumb`;
      const typeLabel =
        it.ai_score !== undefined
          ? `AI ${it.ai_score}%`
          : it.is_video_file
          ? "▶ 视频"
          : it.media_type === "video"
          ? "视频封面"
          : it.category === "Emoji"
          ? "表情"
          : "图片";
      const typeTagClass = it.ai_score !== undefined ? "ai-score-badge" : "media-type-tag";
      const dupBadge = it.ai_score === undefined && it.is_duplicate ? " · 重复" : "";
      const thumbHint = it.linked_thumbs?.length ? ` (+${it.linked_thumbs.length}缩略图)` : "";
      const srcLabel = it.source_name || "未归属来源";

      return `
        <div class="media-card ${checked ? "selected" : ""}" data-id="${escapeHtml(it.id)}">
          <div class="media-thumb-box" data-preview="${escapeHtml(it.id)}">
            <label class="media-check" onclick="event.stopPropagation()">
              <input type="checkbox" class="item-chk" data-id="${escapeHtml(it.id)}" ${checked ? "checked" : ""} />
            </label>
            <span class="media-edge-hint">${checked ? "点击取消标记" : "点击边缘标记"}</span>
            <button type="button" class="media-fav-btn ${it.is_favorite ? "active" : ""}" data-fav-id="${escapeHtml(it.id)}" data-fav-state="${it.is_favorite ? "1" : "0"}" title="${it.is_favorite ? "取消收藏" : "加入收藏（防误删）"}">${it.is_favorite ? "★" : "☆"}</button>
            <div class="media-quick-actions" onclick="event.stopPropagation()">
              <button type="button" class="quick-act-btn quick-act-recycle" data-quick-recycle="${escapeHtml(it.id)}" title="移入回收站">♻</button>
              <button type="button" class="quick-act-btn quick-act-delete" data-quick-delete="${escapeHtml(it.id)}" title="彻底删除">✕</button>
            </div>
            <span class="${typeTagClass}">${typeLabel}${dupBadge}</span>
            <span class="media-size-tag">${formatBytes(it.total_size)}</span>
            ${renderThumbMedia(it)}
          </div>
          <div class="media-card-body">
            <div class="media-source-row" title="${escapeHtml(srcLabel)}">
              ${it.origin ? `<span class="pin-source ${it.platform}">${recLabel(it)}</span>` :
                `<img class="mini-avatar" src="/api/avatar?source_id=${encodeURIComponent(it.source_id)}" alt="" loading="lazy" />`}
              <span class="media-source-name">${escapeHtml(srcLabel)}</span>
            </div>
            <div class="media-meta-row">
              <span>${escapeHtml(it.month)}</span>
              <span>${it.fav_folder ? `★ ${escapeHtml(it.fav_folder)}` : escapeHtml(it.sender_name || it.category)}${thumbHint}</span>
            </div>
          </div>
        </div>
      `;
    })
    .join("");

  grid.querySelectorAll(".item-chk").forEach((chk) => {
    chk.addEventListener("change", () => {
      const id = chk.dataset.id;
      if (chk.checked) state.selectedIds.add(id);
      else state.selectedIds.delete(id);
      setCardChecked(chk.closest(".media-card"), chk.checked);
      updateActionBar();
    });
  });

  grid.querySelectorAll("[data-fav-id]").forEach((btn) => {
    btn.addEventListener("click", async (e) => {
      e.stopPropagation();
      const id = btn.dataset.favId;
      const nextFav = btn.dataset.favState !== "1";
      await toggleFavorite([id], nextFav);
    });
  });

  grid.querySelectorAll("[data-quick-recycle]").forEach((btn) => {
    btn.addEventListener("click", async (e) => {
      e.stopPropagation();
      closeHoverLightbox();
      await performDelete([btn.dataset.quickRecycle], false);
    });
  });

  grid.querySelectorAll("[data-quick-delete]").forEach((btn) => {
    btn.addEventListener("click", async (e) => {
      e.stopPropagation();
      closeHoverLightbox();
      await performDelete([btn.dataset.quickDelete], true);
    });
  });

  const isPointerOnEdge = (el, evt) => {
    const rect = el.getBoundingClientRect();
    const x = evt.clientX - rect.left;
    const y = evt.clientY - rect.top;
    const mx = Math.max(18, rect.width * 0.18);
    const my = Math.max(16, rect.height * 0.18);
    return x <= mx || x >= rect.width - mx || y <= my || y >= rect.height - my;
  };

  grid.querySelectorAll("[data-preview]").forEach((box) => {
    const card = box.closest(".media-card");
    const item = state.currentItems.find((x) => x.id === box.dataset.preview);

    box.addEventListener("mousemove", (e) => {
      const onEdge = isPointerOnEdge(box, e);
      card.classList.toggle("edge-hover", onEdge);
    });

    box.addEventListener("mouseenter", () => {
      if (!item || state.hoverPreviewSec <= 0 || gridSelection.suppressHover()) return;
      clearTimeout(state.hoverTimer);
      state.hoverTimer = setTimeout(() => {
        if (!$("previewModal").classList.contains("hidden")) return;
        openHoverLightbox(item, box, card);
      }, Math.round(state.hoverPreviewSec * 1000));
    });

    box.addEventListener("mouseleave", (e) => {
      card.classList.remove("edge-hover");
      clearTimeout(state.hoverTimer);
      state.hoverTimer = null;
      const overlay = $("hoverOriginOverlay");
      if (overlay && !overlay.classList.contains("hidden") && overlay.contains(e.relatedTarget)) {
        return;
      }
      closeHoverLightbox();
    });

    box.addEventListener("click", (e) => {
      clearTimeout(state.hoverTimer);
      closeHoverLightbox();
      if (isPointerOnEdge(box, e)) {
        const id = box.dataset.preview;
        const checked = !state.selectedIds.has(id);
        if (checked) state.selectedIds.add(id);
        else state.selectedIds.delete(id);
        setCardChecked(card, checked);
        updateActionBar();
        return;
      }
      if (item) openPreview(item, state.currentItems);
    });
  });
}

// 在缩略图四周比较等比缩放后的画面大小，优先保留原图尺寸。
function hoverPreviewRect(origin, width, height, bottom, mediaWidth, mediaHeight, barHeight) {
  const gap = 12;
  const frame = 24; // 两侧各 2px 边框和 10px 内边距
  const right = width - gap;
  const edge = Math.min(height, bottom) - gap;
  const areas = [
    [gap, gap, origin.left - gap, edge],
    [origin.right + gap, gap, right, edge],
    [gap, gap, right, Math.min(edge, origin.top - gap)],
    [gap, origin.bottom + gap, right, edge],
  ];
  let best = null;
  for (const [left, top, x2, y2] of areas) {
    const w = x2 - left;
    const h = y2 - top;
    const scale = Math.min(1, (w - frame) / mediaWidth, (h - frame - barHeight) / mediaHeight);
    if (scale <= 0) continue;
    const cardWidth = Math.min(w, Math.max(260, mediaWidth * scale + frame));
    const cardHeight = mediaHeight * scale + frame + barHeight;
    const x = left + (w - cardWidth) / 2;
    const y = top + (h - cardHeight) / 2;
    const distance = Math.hypot(left + x2 - width, top + y2 - edge);
    if (!best || scale > best.scale || (scale === best.scale && distance < best.distance)) {
      best = { x, y, width: cardWidth, height: cardHeight, scale, distance };
    }
  }
  return best;
}

let hoverObserver;

function openHoverLightbox(item, thumbBox, cardEl = null) {
  if (!thumbBox?.isConnected) return;
  closeHoverLightbox();
  const box = $("hoverLightbox");
  const stage = $("hoverLightboxStage");
  const keyParam = item.media_key ? `&k=${encodeURIComponent(item.media_key)}` : "";
  const mediaUrl = `/api/media?id=${encodeURIComponent(item.id)}${keyParam}${recOrigin(item)}&variant=ori`;
  if (item.is_video_file) {
    stage.innerHTML = `<video src="${mediaUrl}" autoplay muted loop playsinline></video>`;
  } else {
    stage.innerHTML = `<img src="${mediaUrl}" alt="${escapeHtml(item.filename)}" />`;
  }
  $("hoverLightboxBar").innerHTML = `
    <span>${item.origin ? recLabel(item) + " · " : ""}${escapeHtml(item.filename)}</span>
    <span>${formatBytes(item.total_size)} · ${escapeHtml(item.month || "")}${item.ai_score !== undefined ? ` · AI ${item.ai_score}%` : ""}</span>
  `;

  // Float action icons at the exact original thumbnail screen position
  const overlay = $("hoverOriginOverlay");
  if (overlay) {
    const isSel = state.selectedIds.has(item.id);
    overlay.innerHTML = `
      <label class="media-check ${isCompanion(item) && state.sidebarMode === "discover" ? "hidden" : ""}" title="标记选中">
        <input type="checkbox" id="hoverOrigChk" ${isSel ? "checked" : ""} />
      </label>
      <button type="button" class="media-fav-btn ${item.is_favorite ? "active" : ""}" id="hoverOrigFav" title="${item.is_favorite ? "取消收藏" : "加入收藏"}">${item.is_favorite ? "★" : "☆"}</button>
      <div class="media-quick-actions">
        <button type="button" class="quick-act-btn quick-act-recycle" id="hoverOrigRecycle" title="移入回收站">♻</button>
        <button type="button" class="quick-act-btn quick-act-delete" id="hoverOrigDelete" title="彻底删除">✕</button>
      </div>
    `;
    overlay.classList.remove("hidden");

    overlay.onmouseleave = () => closeHoverLightbox();
    overlay.onclick = (e) => {
      if (e.target === overlay) {
        closeHoverLightbox();
        openPreview(item);
      }
    };
    $("hoverOrigChk").onchange = (e) => {
      const checked = e.target.checked;
      if (checked) state.selectedIds.add(item.id);
      else state.selectedIds.delete(item.id);
      if (cardEl) {
        cardEl.classList.toggle("selected", checked);
        const origChk = cardEl.querySelector(".item-chk");
        if (origChk) origChk.checked = checked;
      }
      updateActionBar();
    };
    $("hoverOrigFav").onclick = async (e) => {
      e.stopPropagation();
      const nextFav = !item.is_favorite;
      if (!await toggleFavorite([item.id], nextFav, item.origin ? recTarget(item) : null, item)) return;
      item.is_favorite = nextFav;
      const favBtn = $("hoverOrigFav");
      if (favBtn) {
        favBtn.classList.toggle("active", nextFav);
        favBtn.textContent = nextFav ? "★" : "☆";
      }
    };
    $("hoverOrigRecycle").onclick = async (e) => {
      e.stopPropagation();
      closeHoverLightbox();
      await performDelete([item.id], false, item);
    };
    $("hoverOrigDelete").onclick = async (e) => {
      e.stopPropagation();
      closeHoverLightbox();
      await performDelete([item.id], true, item);
    };
  }

  const card = stage.parentElement;
  const media = stage.firstElementChild;
  const bar = $("actionBar");
  const layout = () => {
    if (!media.isConnected) return;
    if (!thumbBox.isConnected) return closeHoverLightbox();
    const rect = thumbBox.getBoundingClientRect();
    overlay.style.left = rect.left + "px";
    overlay.style.top = rect.top + "px";
    overlay.style.width = rect.width + "px";
    overlay.style.height = rect.height + "px";

    // 等原图或视频尺寸就绪再显示，避免先按裁剪过的缩略图定位造成跳动。
    const width = media.naturalWidth || media.videoWidth;
    const height = media.naturalHeight || media.videoHeight;
    if (!width || !height) {
      card.style.visibility = "hidden";
      return;
    }
    const bottom = bar.classList.contains("hidden") ? innerHeight : bar.getBoundingClientRect().top;
    const pos = hoverPreviewRect(rect, innerWidth, innerHeight, bottom, width, height,
      $("hoverLightboxBar").offsetHeight);
    if (!pos) return closeHoverLightbox();
    card.style.visibility = "visible";
    card.style.left = pos.x + "px";
    card.style.top = pos.y + "px";
    card.style.width = pos.width + "px";
    card.style.height = pos.height + "px";
  };
  box.classList.remove("hidden");
  media.addEventListener(item.is_video_file ? "loadedmetadata" : "load", layout, { once: true });
  media.addEventListener("error", () => {
    if (media.isConnected) closeHoverLightbox();
  }, { once: true });
  hoverObserver = new ResizeObserver(layout);
  for (const el of [box, thumbBox, bar]) hoverObserver.observe(el);
  layout();
}

function closeHoverLightbox() {
  hoverObserver?.disconnect();
  hoverObserver = null;
  const box = $("hoverLightbox");
  const overlay = $("hoverOriginOverlay");
  if (overlay) {
    overlay.classList.add("hidden");
    overlay.innerHTML = "";
  }
  if (!box || box.classList.contains("hidden")) return;
  $("hoverLightboxStage").innerHTML = "";
  box.classList.add("hidden");
}

function renderPagination(total, page, pageSize, isAppended = false) {
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  state.hasMorePages = page < totalPages;
  const el = $("pagination");
  if (totalPages <= 1) {
    el.classList.add("hidden");
    return;
  }
  el.classList.remove("hidden");
  const modeHint = state.infiniteScroll && state.hasMorePages ? " · 下拉自动加载" : "";
  $("pageInfo").textContent = isAppended
    ? `已加载至第 ${page} / ${totalPages} 页（共 ${total} 项）${modeHint}`
    : `第 ${page} / ${totalPages} 页（共 ${total} 项）${modeHint}`;
  $("btnPrevPage").disabled = page <= 1;
  $("btnNextPage").disabled = page >= totalPages;
}

function updatePreviewSelection() {
  const count = state.selectedIds.size;
  $("previewSelectedCount").textContent = String(count);
  $("previewSelection").classList.toggle("hidden", !count || !$("btnPreviewDelete"));
}

function updateActionBar() {
  updatePreviewSelection();
  const count = state.selectedIds.size;
  const bar = $("actionBar");
  if (count === 0) {
    bar.classList.add("hidden");
    return;
  }
  let bytes = 0;
  state.selectedIds.forEach((id) => {
    bytes += state.selectedSizes.get(id) || 0;
  });
  $("selectedCount").textContent = String(count);
  $("selectedBytes").textContent = formatBytes(bytes);
  bar.classList.remove("hidden");
}

function clearSelection() {
  clearTimeout(state.hoverTimer);
  closeHoverLightbox();
  state.selectedIds.clear();
  $("mediaGrid").querySelectorAll(".media-card").forEach(card => setCardChecked(card, false));
  updateActionBar();
}

function setupPreviewImageZoom(img) {
  if (typeof state._previewZoomCleanup === "function") {
    state._previewZoomCleanup();
    state._previewZoomCleanup = null;
  }
  if (!img) return;

  let scale = 1;
  let tx = 0;
  let ty = 0;
  let dragging = false;
  let dragStartX = 0;
  let dragStartY = 0;
  let startTx = 0;
  let startTy = 0;

  const resetBtn = $("btnZoomReset");
  const zoomInBtn = $("btnZoomIn");
  const zoomOutBtn = $("btnZoomOut");

  const applyTransform = () => {
    if (scale <= 1.01) {
      scale = 1;
      tx = 0;
      ty = 0;
    }
    img.style.transform = `translate3d(${tx}px, ${ty}px, 0) scale(${scale})`;
    img.classList.toggle("zoomed", scale > 1);
    if (resetBtn) {
      resetBtn.textContent = `${Math.round(scale * 100)}%`;
    }
  };

  const zoomAt = (nextScale, clientX, clientY) => {
    const clamped = Math.max(1, Math.min(8, nextScale));
    if (clamped <= 1.01) {
      scale = 1;
      tx = 0;
      ty = 0;
      applyTransform();
      return;
    }
    const rect = img.getBoundingClientRect();
    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height / 2;
    const ratio = clamped / scale;
    // Keep the image point under cursor stationary while zooming
    tx = tx * ratio + (clientX - cx) * (1 - ratio);
    ty = ty * ratio + (clientY - cy) * (1 - ratio);
    scale = clamped;
    applyTransform();
  };

  const onWheel = (e) => {
    const rect = img.getBoundingClientRect();
    const insideImg =
      e.clientX >= rect.left &&
      e.clientX <= rect.right &&
      e.clientY >= rect.top &&
      e.clientY <= rect.bottom;
    if (!insideImg) return; // Outside image bounds -> keep outer scroll/move behavior
    e.preventDefault();
    e.stopPropagation();
    const factor = e.deltaY < 0 ? 1.18 : 1 / 1.18;
    zoomAt(scale * factor, e.clientX, e.clientY);
  };

  const onMouseDown = (e) => {
    if (e.button !== 0 || scale <= 1) return;
    e.preventDefault();
    dragging = true;
    dragStartX = e.clientX;
    dragStartY = e.clientY;
    startTx = tx;
    startTy = ty;
    img.classList.add("dragging");
  };

  const onMouseMove = (e) => {
    if (!dragging) return;
    tx = startTx + (e.clientX - dragStartX);
    ty = startTy + (e.clientY - dragStartY);
    applyTransform();
  };

  const onMouseUp = () => {
    if (!dragging) return;
    dragging = false;
    img.classList.remove("dragging");
  };

  const onDblClick = (e) => {
    e.preventDefault();
    if (scale > 1.05) {
      zoomAt(1, e.clientX, e.clientY);
    } else {
      zoomAt(2.5, e.clientX, e.clientY);
    }
  };

  img.addEventListener("wheel", onWheel, { passive: false });
  img.addEventListener("mousedown", onMouseDown);
  img.addEventListener("dblclick", onDblClick);
  window.addEventListener("mousemove", onMouseMove);
  window.addEventListener("mouseup", onMouseUp);

  if (resetBtn) {
    resetBtn.onclick = () => {
      scale = 1;
      tx = 0;
      ty = 0;
      applyTransform();
    };
  }
  if (zoomInBtn) {
    zoomInBtn.onclick = () => {
      const rect = img.getBoundingClientRect();
      zoomAt(scale * 1.35, rect.left + rect.width / 2, rect.top + rect.height / 2);
    };
  }
  if (zoomOutBtn) {
    zoomOutBtn.onclick = () => {
      const rect = img.getBoundingClientRect();
      zoomAt(scale / 1.35, rect.left + rect.width / 2, rect.top + rect.height / 2);
    };
  }

  applyTransform();

  state._previewZoomCleanup = () => {
    img.removeEventListener("wheel", onWheel);
    img.removeEventListener("mousedown", onMouseDown);
    img.removeEventListener("dblclick", onDblClick);
    window.removeEventListener("mousemove", onMouseMove);
    window.removeEventListener("mouseup", onMouseUp);
  };
}

function openPreview(item, listContext = null) {
  if (Array.isArray(listContext) && listContext.length > 0) {
    state.previewList = listContext;
    state.previewIndex = listContext.findIndex((x) => x.id === item.id);
  } else if (state.previewList.length > 0 && state.previewList.some((x) => x.id === item.id)) {
    state.previewIndex = state.previewList.findIndex((x) => x.id === item.id);
  } else {
    state.previewList = [item];
    state.previewIndex = 0;
  }

  const idxText =
    state.previewList.length > 1 && state.previewIndex >= 0
      ? ` (${state.previewIndex + 1} / ${state.previewList.length})`
      : "";
  $("previewTitle").textContent = `${item.origin ? recLabel(item) + " · " : ""}${item.source_name || "未归属来源"} · ${item.filename}${idxText}`;

  const canNav = state.previewList.length > 1;
  $("btnPreviewPrev").classList.toggle("hidden", !canNav);
  $("btnPreviewNext").classList.toggle("hidden", !canNav);

  const stage = $("previewStage");
  const zoomBar = $("previewZoomBar");
  const keyParam = item.media_key ? `&k=${encodeURIComponent(item.media_key)}` : "";
  const mediaUrl = `/api/media?id=${encodeURIComponent(item.id)}${keyParam}${recOrigin(item)}&variant=ori`;
  if (item.is_video_file) {
    stage.innerHTML = `<video src="${mediaUrl}" controls autoplay playsinline></video>`;
    if (zoomBar) zoomBar.classList.add("hidden");
  } else {
    stage.innerHTML = `<img class="zoomable" id="previewZoomImg" src="${mediaUrl}" alt="${escapeHtml(item.filename)}" draggable="false" />`;
    if (zoomBar) zoomBar.classList.remove("hidden");
    setupPreviewImageZoom($("previewZoomImg"));
  }

  const folders = originFolders(item);
  const target = item.fav_folder || (item.origin ? recTarget(item) : state.targetFavFolder);
  const meta = $("previewMeta");
  meta.innerHTML = `
    <div style="display:flex;align-items:center;gap:10px;">
      ${item.origin ? `<span class="pin-source ${item.platform}">${recLabel(item)}</span>` :
        `<img class="group-avatar" src="/api/avatar?source_id=${encodeURIComponent(item.source_id)}" alt="" />`}
      <div>
        <div style="font-weight:700;font-size:15px;">${escapeHtml(item.source_name || "未归属来源")}</div>
        <div class="muted" style="font-size:12px;">
          ${item.source_remark && item.source_nickname ? `昵称：${escapeHtml(item.source_nickname)} · ` : ""}
          ${item.source_uin ? escapeHtml(item.source_uin) : ""}
        </div>
      </div>
    </div>
    <div class="meta-kv"><span>类型 / 体积</span><strong>${item.media_type === "video" ? "视频" : "图片"} · ${formatBytes(item.total_size)}</strong></div>
    <div class="meta-kv"><span>修改时间</span><strong>${formatTime(item.mtime)}</strong></div>
    ${item.sender_name ? `<div class="meta-kv"><span>发送者</span><strong>${escapeHtml(item.sender_name)}</strong></div>` : ""}
    <div class="meta-kv"><span>关联缩略图</span><strong>${item.linked_thumbs?.length || 0} 个</strong></div>
    <div class="meta-kv"><span>本地文件路径</span><code>${escapeHtml(item.path)}</code></div>
    <div style="margin-top:auto;display:flex;flex-direction:column;gap:8px;">
      <select id="previewFavFolder" class="select full-width">
        ${(folders.length ? folders : [{ name: "默认收藏" }])
          .map(
            (f) => `<option value="${escapeHtml(f.name)}" ${target === f.name ? "selected" : ""}>收藏夹：${escapeHtml(f.name)}</option>`
          )
          .join("")}
      </select>
      <button class="btn ${item.is_favorite ? "btn-warning" : "btn-secondary"}" id="btnPreviewFav">${item.is_favorite ? `★ 已收藏于「${escapeHtml(item.fav_folder || "默认收藏")}」（取消）` : "☆ 加入该收藏夹（防误删）"}</button>
      <button class="btn btn-secondary" id="btnPreviewReveal">在资源管理器中定位</button>
      <button class="btn btn-danger-soft" id="btnPreviewDelete">移入回收站</button>
      <button class="btn btn-danger" id="btnPreviewPermanent">彻底删除</button>
    </div>
  `;

  $("previewFavFolder").onchange = async (e) => {
    const newFolder = e.target.value;
    if (!isCompanion(item)) state.targetFavFolder = newFolder;
    syncFavFolderSelects();
    if (item.is_favorite) {
      if (!await toggleFavorite([item.id], true, newFolder, item)) return;
      item.fav_folder = newFolder;
      $("btnPreviewFav").textContent = `★ 已收藏于「${newFolder}」（取消）`;
    }
  };
  $("btnPreviewFav").onclick = async () => {
    const selectedFolder = $("previewFavFolder").value || state.targetFavFolder || "默认收藏";
    const nextFav = !item.is_favorite;
    const passFolder = nextFav && state.autoClassifyOnFav && selectedFolder === "默认收藏" ? null : selectedFolder;
    const res = await toggleFavorite([item.id], nextFav, passFolder, item);
    if (!res) return;
    const actualFolder = (res && res.folder) || selectedFolder;
    item.is_favorite = nextFav;
    item.fav_folder = nextFav ? actualFolder : "";
    if (nextFav && $("previewFavFolder") && [...$("previewFavFolder").options].some((o) => o.value === actualFolder)) {
      $("previewFavFolder").value = actualFolder;
    }
    $("btnPreviewFav").textContent = nextFav ? `★ 已收藏于「${actualFolder}」（取消）` : "☆ 加入该收藏夹（防误删）";
    $("btnPreviewFav").className = `btn ${nextFav ? "btn-warning" : "btn-secondary"}`;
  };
  $("btnPreviewReveal").onclick = async () => {
    try {
      await apiPost("/api/reveal", { item_id: item.id, origin: item.origin });
    } catch (e) {
      showToast(e.message);
    }
  };
  updatePreviewSelection();
  $("btnPreviewDelete").onclick = async () => {
    if (await performDelete([item.id], false, item)) closeDeletedPreview();
  };
  $("btnPreviewPermanent").onclick = async () => {
    if (await performDelete([item.id], true, item)) closeDeletedPreview();
  };

  $("previewModal").classList.remove("hidden");
}

function closeDeletedPreview() {
  $("previewStage").replaceChildren();
  $("previewModal").classList.add("hidden");
}

function navigatePreview(delta) {
  if ($("previewModal").classList.contains("hidden")) return;
  if (!state.previewList || state.previewList.length <= 1) return;
  const len = state.previewList.length;
  const nextIdx = (state.previewIndex + delta + len) % len;
  state.previewIndex = nextIdx;
  openPreview(state.previewList[nextIdx], state.previewList);
}

function removeGridCardsInPlace(idList) {
  if (!idList || !idList.length) return;
  const rmSet = new Set(idList);
  state.currentItems = state.currentItems.filter((x) => !rmSet.has(x.id));
  state.allFilteredIds = state.allFilteredIds.filter((x) => !rmSet.has(x));
  if (Array.isArray(state.previewList) && state.previewList.length) {
    state.previewList = state.previewList.filter((x) => !rmSet.has(x.id));
  }
  const grid = $("mediaGrid");
  if (!grid) return;
  idList.forEach((id) => {
    const card = grid.querySelector(`.media-card[data-id="${CSS.escape(id)}"]`);
    if (card) {
      card.style.transition = "opacity 0.16s ease, transform 0.16s ease";
      card.style.opacity = "0";
      card.style.transform = "scale(0.92)";
      card.style.pointerEvents = "none";
      setTimeout(() => {
        card.remove();
        if (!grid.querySelector(".media-card") && state.currentItems.length === 0) {
          if (state.hasMorePages && state.infiniteScroll) {
            if (state.sidebarMode === "ai") loadAiItems(true);
            else loadItems(true);
          } else {
            grid.innerHTML = `<div class="empty-hint" style="grid-column:1/-1;">当前筛选条件下没有图片或视频</div>`;
          }
        }
      }, 160);
    }
  });
}

function updateGridCardFavoriteInPlace(itemIds, favorite, res) {
  const idSet = new Set(itemIds);
  const grid = $("mediaGrid");
  const isAi = state.sidebarMode === "ai";
  const shouldRemove =
    (isAi && state.aiExcludeFav && favorite) ||
    (isAi && state.aiOnlyFav && !favorite) ||
    (!isAi && state.onlyFav && !favorite) ||
    (!isAi && state.onlyFav && state.activeFavFolder !== "all" && favorite && res?.folder &&
      res.folder !== state.activeFavFolder &&
      (state.favDirect || !favPath(res.folder).some(f => f.name === state.activeFavFolder)));

  if (shouldRemove) {
    removeGridCardsInPlace(itemIds);
    return;
  }

  const nextFolder = favorite ? (res && res.folder) || state.targetFavFolder || "默认收藏" : "";
  state.currentItems.forEach((it) => {
    if (!idSet.has(it.id)) return;
    it.is_favorite = favorite;
    it.fav_folder = nextFolder;
    if (!grid) return;
    const card = grid.querySelector(`.media-card[data-id="${CSS.escape(it.id)}"]`);
    if (!card) return;
    const favBtn = card.querySelector(".media-fav-btn");
    if (favBtn) {
      favBtn.classList.toggle("active", favorite);
      favBtn.dataset.favState = favorite ? "1" : "0";
      favBtn.textContent = favorite ? "★" : "☆";
      favBtn.title = favorite ? "取消收藏" : "加入收藏（防误删）";
    }
    const metaRight = card.querySelector(".media-meta-row span:last-child");
    if (metaRight) {
      const thumbHint = it.linked_thumbs?.length ? ` (+${it.linked_thumbs.length}缩略图)` : "";
      metaRight.textContent = nextFolder
        ? `★ ${nextFolder}${thumbHint}`
        : `${it.sender_name || it.category || ""}${thumbHint}`;
    }
  });
}

async function toggleFavorite(itemIds, favorite, folder = null, item = null) {
  if (!itemIds.length) return null;
  if (!item && itemIds.some(id => state.favOwners.has(id))) {
    const groups = ownerGroups(itemIds);
    if (favorite && folder && groups.some(([owner]) => !originFolders(owner).some(f => f.name === folder))) {
      showToast("部分账号没有此收藏夹，请选共有的收藏夹或按账号操作");
      return null;
    }
    let result = null;
    for (const [owner, ids] of groups) {
      result = await toggleFavorite(ids, favorite, folder, owner);
      if (!result) return null;
    }
    return result;
  }
  const isManualFolder = Boolean(folder);
  const targetFolder = folder || state.targetFavFolder || "默认收藏";
  const shouldAutoClassify = Boolean(favorite && state.autoClassifyOnFav && !isManualFolder);
  try {
    const res = await apiPost("/api/favorite", {
      item_ids: itemIds,
      favorite,
      folder: targetFolder,
      auto_classify: shouldAutoClassify,
      origin: item?.origin,
    });
    if (isCompanion(item)) {
      for (const sources of [state.recSources, state.favSources]) {
        const source = sources[item.origin];
        if (source) {
          source.folders = res.fav_folders;
          source.favorite_count = res.favorite_count;
        }
      }
      refreshFavoriteButton();
      renderFavFolderBar();
      syncFavFolderSelects();
    } else {
      updateFavoriteBadge(res.favorite_count, res.fav_folders);
    }
    if (state.sidebarMode === "discover") renderGroupList();
    if (favorite) {
      const assigned = res.assigned_folders || {};
      const entries = Object.entries(assigned);
      if (res.auto_classified && entries.length > 1) {
        const detail = entries.map(([k, v]) => `${k} ${v}`).join("、");
        showToast(`★ 已自动分类收藏 ${itemIds.length} 项（${detail}）`);
      } else if (res.auto_classified) {
        showToast(`★ 已自动归类收藏到「${res.folder}」（防误删保护）`);
      } else {
        showToast(`★ ${item?.origin ? recLabel(item) + " · " : ""}已收藏 ${itemIds.length} 项到「${res.folder}」（防误删保护）`);
      }
    } else {
      showToast(`已取消收藏 ${itemIds.length} 项`);
    }
    if (state.sidebarMode === "session") {
      await loadSessions();
    } else if (state.sidebarMode === "discover") {
      // card already dismissed cleanly in discover mode
    } else if (state.sidebarMode === "similar") {
      // keep similar cards in place
    } else {
      // Update single card(s) in-place or smoothly remove & shift following cards up (no full refresh)
      updateGridCardFavoriteInPlace(itemIds, favorite, res);
    }
    return res;
  } catch (err) {
    showToast(`收藏操作失败：${err.message}`);
    return null;
  }
}

async function performDelete(ids, permanent, item = null, notices = null) {
  if (!ids.length) return false;
  if (!item && ids.some(id => state.favOwners.get(id))) {
    const results = [];
    let removed = false;
    for (const [owner, batch] of ownerGroups(ids)) {
      if (await performDelete(batch, permanent, owner, results)) removed = true;
    }
    if (results.length) showToast(results.join(" ｜ "));
    return removed;
  }
  const notify = message => notices ? notices.push(message) : showToast(message);
  const dislike = !permanent && state.dislikeOnRecycle;
  const needConfirm = permanent || !state.skipRecycleConfirm;
  if (needConfirm) {
    const favHint = state.skipFavoritesOnDelete ? "（已收藏文件会自动跳过保护）" : "";
    const actionText = permanent
      ? `确定要【彻底删除】选中的 ${ids.length} 项吗？此操作不可恢复！${favHint}`
      : `确定要将选中的 ${ids.length} 项移入内置回收站吗？${dislike ? "成功移入的媒体会同时标记为「不喜欢」。" : ""}${favHint}`;
    if (!window.confirm((item?.origin ? recLabel(item) + " · " : "") + actionText)) return;
  }

  try {
    const res = await apiPost("/api/delete", {
      item_ids: ids,
      origin: item?.origin,
      include_thumbs: $("chkIncludeThumbs").checked,
      permanent,
      skip_favorites: state.skipFavoritesOnDelete,
      dislike_on_recycle: dislike,
    });
    const actuallyRemovedIds = res.removed_ids ?? ids.filter(id =>
      res.deleted_paths.includes(state.currentItems.find(it => it.id === id)?.path)
    );
    actuallyRemovedIds.forEach((id) => state.selectedIds.delete(id));
    if (isCompanion(item)) {
      const source = state.favSources[item.origin];
      if (source) source.folders = res.state.fav_folders;
      renderFavFolderBar();
    } else applySummary(res.state, {
      skipSidebarRender: state.sidebarMode === "ai" || state.sidebarMode === "similar" || state.sidebarMode === "discover",
    });
    if (state.sidebarMode === "ai") {
      // Remove deleted cards in-place so remaining cards shift up smoothly without resetting scroll
      removeGridCardsInPlace(actuallyRemovedIds);
    } else if (state.sidebarMode === "similar") {
      // Remove deleted items in-place without triggering a full similar-image rescan
      const delSet = new Set(actuallyRemovedIds);
      state.simRedundantIds = state.simRedundantIds.filter((x) => !delSet.has(x));
      state.simGroups = state.simGroups
        .map((g) => {
          const leftMembers = g.members.filter((m) => !delSet.has(m.id));
          const leftRemove = g.remove_ids.filter((id) => !delSet.has(id));
          const leftSave = leftMembers.filter((m) => !m.is_keep).reduce((a, b) => a + (b.total_size || 0), 0);
          return {
            ...g,
            members: leftMembers,
            count: leftMembers.length,
            remove_ids: leftRemove,
            save_bytes: leftSave,
          };
        })
        .filter((g) => g.members.length >= 2);
      renderSimilarGroupCards();
    } else if (state.sidebarMode === "discover") {
      // Replace deleted cards in-place from reserve queue without reflowing the grid
      actuallyRemovedIds.forEach((id) => {
        const card = $("recMasonryGrid").querySelector(`.pin-card[data-pin-id="${CSS.escape(id)}"]`);
        if (card) replacePinCardInPlace(card, id);
      });
    } else if (state.sidebarMode === "session") {
      await loadSessions();
    } else {
      // Remove deleted cards in-place so remaining cards shift up smoothly without resetting scroll
      removeGridCardsInPlace(actuallyRemovedIds);
    }
    updateActionBar();
    const result = permanent
      ? res.deleted_count && `已彻底删除 ${res.deleted_count} 个文件，释放 ${formatBytes(res.freed_bytes)}`
      : res.trashed_items && `已移入回收站 ${res.trashed_items} 项`;
    notify((item?.origin ? recLabel(item) + " · " : "") + cleanupResult(res, result));
    return actuallyRemovedIds.length > 0;
  } catch (err) {
    notify(`清理失败：${err.message}`);
    return false;
  }
}

function switchSidebarMode(mode) {
  gridSelection.cancel();
  recRequest++;
  state.sidebarMode = mode;
  gridRequest++;
  syncMediaTypeSwitch();
  $("sidebarModeTabs").querySelectorAll(".mode-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.mode === mode);
  });
  const isSession = mode === "session";
  const isAi = mode === "ai";
  const isDiscover = mode === "discover";
  const isSimilar = mode === "similar";
  $("groupTypeTabs").classList.toggle("hidden", mode !== "source");
  $("groupSearchInput").classList.toggle("hidden", isSession || isAi || isDiscover || isSimilar);
  document.querySelector(".main-panel > .toolbar").classList.toggle("hidden", isSession || isAi || isDiscover || isSimilar);
  $("aiToolbar").classList.toggle("hidden", !isAi);
  $("similarToolbar").classList.toggle("hidden", !isSimilar);
  $("recToolbar").classList.toggle("hidden", !isDiscover);
  $("activeGroupBar").classList.toggle("hidden", isSession || isDiscover || isSimilar);
  $("mediaGrid").classList.toggle("hidden", isSession || isDiscover || isSimilar);
  $("sessionToolbar").classList.toggle("hidden", !isSession);
  $("sessionList").classList.toggle("hidden", !isSession);
  $("similarList").classList.toggle("hidden", !isSimilar);
  $("recMasonryWrap").classList.toggle("hidden", !isDiscover);
  if (!isAi && state.aiPollTimer) {
    clearInterval(state.aiPollTimer);
    state.aiPollTimer = null;
  }
  if (isSession) {
    state.sessionPage = 1;
    renderFavFolderBar();
    renderGroupList();
    loadSessions();
  } else if (isSimilar) {
    state.simPage = 1;
    renderFavFolderBar();
    renderGroupList();
    loadSimilarGroups();
  } else if (isDiscover) {
    setupRecSource();
    state.recPage = 1;
    renderFavFolderBar();
    syncFavFolderSelects();
    renderGroupList();
    loadDiscoverFeed();
  } else if (isAi) {
    state.page = 1;
    renderFavFolderBar();
    refreshAiStatus(true);
  } else if (mode === "feature") {
    state.activeSourceId = "all";
    state.activeFeatureId = "all";
    state.page = 1;
    renderFavFolderBar();
    loadFeatureGroups();
    loadItems();
  } else {
    state.activeFeatureId = "all";
    if (mode === "source") {
      state.month = "all";
      $("filterMonth").value = "all";
    } else {
      state.activeSourceId = "all";
    }
    state.page = 1;
    renderFavFolderBar();
    renderGroupList();
    loadItems();
  }
}

async function loadSimilarGroups(append = false) {
  const list = $("similarList");
  if (!append) {
    $("simMetaInfo").textContent = "正在比对全库视觉向量，请稍候...";
    list.innerHTML = `<div class="empty-hint">正在使用 CLIP 向量比对全库相似图...</div>`;
  }
  try {
    const qs = new URLSearchParams({
      threshold: state.simThreshold,
      sort: state.simSort,
      hide_video_thumbs: state.hideVideoThumbs ? "1" : "0",
      exclude_gif: state.simExcludeGif ? "1" : "0",
      page: String(state.simPage),
      page_size: "20",
    });
    const data = await apiGet(`/api/ai/similar?${qs.toString()}`);
    state.simRedundantIds = data.redundant_ids || [];
    const incoming = data.groups || [];
    state.simGroups = append ? [...state.simGroups, ...incoming] : incoming;

    if (data.indexed_count < 2) {
      $("simMetaInfo").textContent = "尚未完成 AI 建库";
      list.innerHTML = `<div class="empty-hint">请先在左侧「AI 聚拢」完成图片建库，即可进行视觉相似图检查。</div>`;
      renderPagination(0, 1, 20);
      return;
    }
    if (!data.group_count) {
      $("simMetaInfo").textContent = `已比对 ${data.indexed_count} 张图 · 未发现相似度 ≥ ${Math.round(data.threshold * 100)}% 的相似图`;
      list.innerHTML = `<div class="empty-hint">当前阈值下没有发现相似图，可适当调低相似度阈值（如 92%）。</div>`;
      renderPagination(0, 1, 20);
      return;
    }

    $("simMetaInfo").innerHTML =
      `发现 <strong>${data.group_count}</strong> 组相似图 · 默认保留高清，可清理低清副本 <strong>${data.redundant_count}</strong> 张（释放 <strong>${formatBytes(data.redundant_bytes)}</strong>）`;

    renderSimilarGroupCards();
    renderPagination(data.group_count, data.page, data.page_size, append);
  } catch (err) {
    $("simMetaInfo").textContent = `相似图分析失败：${err.message}`;
  }
}

function renderSimilarGroupCards() {
  const list = $("similarList");
  const allCollapsed =
    state.simGroups.length > 0 && state.simGroups.every((g) => state.simCollapsedIds.has(g.group_id));
  const toggleAllBtn = $("btnSimToggleAllCollapse");
  if (toggleAllBtn) {
    toggleAllBtn.textContent = allCollapsed ? "全部展开" : "全部折叠";
  }

  list.innerHTML = state.simGroups
    .map((g) => {
      const collapsed = state.simCollapsedIds.has(g.group_id);
      const membersHtml = collapsed
        ? ""
        : `<div class="sim-member-grid">${g.members
            .map((m) => {
              const badge = m.is_keep
                ? `<span class="badge badge-remark" style="position:absolute;top:6px;left:6px;z-index:2;">✓ 保留高清</span>`
                : `<span class="badge" style="position:absolute;top:6px;left:6px;z-index:2;background:rgba(239,68,68,0.88);color:#fff;">待删 · ${m.sim_pct}%</span>`;
              return `
            <div class="sim-member ${m.is_keep ? "is-keep" : "is-remove"}">
              <div class="sim-member-thumb" data-sim-preview="${escapeHtml(m.id)}" data-sim-gid="${escapeHtml(g.group_id)}">
                ${badge}
                <span class="media-size-tag">${formatBytes(m.total_size)}</span>
                ${renderThumbMedia(m)}
              </div>
              <div class="sim-member-foot">
                <div class="muted" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${escapeHtml(m.month)} · ${escapeHtml(m.quality.toUpperCase())}${m.is_favorite ? " · ★" : ""}</div>
                ${
                  m.is_keep
                    ? `<span style="color:#6ee7b7;font-weight:600;">当前保留版本</span>`
                    : `<button type="button" class="btn btn-sm btn-ghost" style="padding:3px 6px;font-size:11px;" data-sim-switch-keep="${escapeHtml(g.group_id)}" data-sim-mid="${escapeHtml(m.id)}">改留这张</button>`
                }
              </div>
            </div>
          `;
            })
            .join("")}</div>`;

      return `
        <div class="session-card">
          <div class="session-card-head">
            <div style="cursor:pointer;display:flex;align-items:center;gap:10px;" data-sim-collapse="${escapeHtml(g.group_id)}">
              <span class="badge badge-unassigned" style="font-size:12px;">${collapsed ? "▸ 展开" : "▾ 折叠"}</span>
              <div>
                <div class="session-title">相似图组（共 ${g.count} 张）</div>
                <div class="muted" style="font-size:12px;margin-top:2px;">清理其余 ${g.remove_ids.length} 张低清副本预计释放 <strong>${formatBytes(g.save_bytes)}</strong></div>
              </div>
            </div>
            <div class="session-actions">
              <button class="btn btn-sm btn-danger-soft" data-sim-recycle-grp="${escapeHtml(g.group_id)}">清理本组低清（回收站）</button>
              <button class="btn btn-sm btn-danger" data-sim-delete-grp="${escapeHtml(g.group_id)}">本组彻底删除</button>
            </div>
          </div>
          ${membersHtml}
        </div>
      `;
    })
    .join("");

  const gMap = new Map(state.simGroups.map((g) => [g.group_id, g]));

  list.querySelectorAll("[data-sim-collapse]").forEach((el) => {
    el.addEventListener("click", () => {
      const gid = el.dataset.simCollapse;
      if (state.simCollapsedIds.has(gid)) state.simCollapsedIds.delete(gid);
      else state.simCollapsedIds.add(gid);
      renderSimilarGroupCards();
    });
  });

  list.querySelectorAll("[data-sim-switch-keep]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const g = gMap.get(btn.dataset.simSwitchKeep);
      const newKeepId = btn.dataset.simMid;
      if (!g) return;
      g.keep_id = newKeepId;
      g.members.forEach((m) => {
        m.is_keep = m.id === newKeepId;
      });
      g.remove_ids = g.members.filter((m) => !m.is_keep).map((m) => m.id);
      g.save_bytes = g.members.filter((m) => !m.is_keep).reduce((a, b) => a + (b.total_size || 0), 0);
      renderSimilarGroupCards();
    });
  });

  list.querySelectorAll("[data-sim-preview]").forEach((box) => {
    box.addEventListener("click", () => {
      const g = gMap.get(box.dataset.simGid);
      if (!g) return;
      const ctxList = g.members.map((m) => ({
        ...m,
        source_id: "unassigned",
        source_name: m.is_keep ? "相似图对比 · 当前保留高清" : `相似图对比 · 相似度 ${m.sim_pct}%`,
        path: "",
        linked_thumbs: [],
      }));
      const target = ctxList.find((x) => x.id === box.dataset.simPreview);
      if (target) {
        openPreview(target, ctxList);
      }
    });
  });

  list.querySelectorAll("[data-sim-recycle-grp]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const g = gMap.get(btn.dataset.simRecycleGrp);
      if (g && g.remove_ids.length) {
        await performDelete(g.remove_ids, false);
      }
    });
  });

  list.querySelectorAll("[data-sim-delete-grp]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const g = gMap.get(btn.dataset.simDeleteGrp);
      if (g && g.remove_ids.length) {
        await performDelete(g.remove_ids, true);
      }
    });
  });
}

function recLabel(item) {
  return item.platform === "wechat" ? "微信" : "QQ";
}

function recOrigin(item) {
  return item.origin ? "&origin=" + encodeURIComponent(item.origin) : "";
}

function isCompanion(item) {
  return Boolean(item?.origin && item.platform !== state.summary?.platform);
}

function recTarget(item) {
  const folder = state.recFavFolder !== "all" ? state.recFavFolder : state.targetFavFolder;
  const folders = originFolders(item);
  return folders?.some(f => f.name === folder) ? folder : "默认收藏";
}

function recFolders() {
  if (state.sidebarMode !== "discover" || !Object.keys(state.recSources).length) return state.favFolders;
  const counts = new Map();
  for (const source of Object.values(state.recSources)) {
    for (const f of source.primary ? state.favFolders : source.folders) {
      counts.set(f.name, (counts.get(f.name) || 0) + f.count);
    }
  }
  return Array.from(counts, ([name, count]) => ({ name, count }));
}

function setupRecSource() {
  const select = $("recSource");
  const main = state.summary;
  const peers = otherAccounts();
  select.replaceChildren(new Option(main ? "仅当前" + recLabel(main) : "仅当前账号", ""));
  const prefs = loadSavedPrefs();
  for (const acc of peers) {
    const suffix = peers.length > 1 ? " · " + acc.uin : "";
    select.add(new Option("QQ + 微信混源" + suffix, acc.account_dir));
  }
  if (peers.length && prefs.rec_mixed !== false) {
    const peer = pairedAccount();
    if (peer) select.value = peer.account_dir;
  }
  select.disabled = !peers.length;
  select.title = peers.length ? "选择参与推荐的账号，收藏和回收按原账号保存" : "未检测到另一平台账号";
  state.recSources = {};
}

let recRequest = 0;

function nextRecPage() {
  if (!state.recPending && state.recSnapshot && state.recReservePage < state.recPages) {
    const snapshot = state.recSnapshot;
    const page = state.recReservePage + 1;
    state.recPending = apiGet(`/api/ai/recommend?snapshot=${snapshot}&page=${page}&page_size=48`)
      .then(data => {
        if (state.recSnapshot !== snapshot) return;
        state.recReservePage = page;
        state.recReserveQueue.push(...data.items);
      })
      .finally(() => {
        if (state.recSnapshot === snapshot) state.recPending = null;
      });
  }
  return state.recPending;
}

function buildPinCardInnerHtml(it) {
  const keyParam = it.media_key ? `&k=${encodeURIComponent(it.media_key)}` : "";
  const mediaHtml = it.is_video_file
    ? `<video src="/api/media?id=${encodeURIComponent(it.id)}${keyParam}${recOrigin(it)}&variant=ori" preload="auto" muted playsinline onloadedmetadata="if(this.duration>0.1)this.currentTime=0.1" onseeked="this.pause()"></video>`
    : `<img src="/api/media?id=${encodeURIComponent(it.id)}${keyParam}${recOrigin(it)}&variant=ori" alt="${escapeHtml(it.filename)}" loading="lazy" />`;
  return `
    <div class="pin-media" data-pin-preview="${escapeHtml(it.id)}">
      <span class="pin-source ${it.platform}" title="${escapeHtml(state.recSources[it.origin]?.account)}">${recLabel(it)}</span>
      <span class="pin-match-badge">匹配 ${it.rec_score}%</span>
      ${mediaHtml}
    </div>
    <div class="pin-foot">
      <span class="pin-meta">${formatBytes(it.total_size)} · ${escapeHtml(it.month || "")}</span>
      <div class="pin-actions">
        <button type="button" class="pin-btn pin-btn-like" data-pin-like="${escapeHtml(it.id)}" title="收藏到${recLabel(it)}的「${escapeHtml(recTarget(it))}」">★</button>
        <button type="button" class="pin-btn pin-btn-dislike" data-pin-dismiss="${escapeHtml(it.id)}" title="中立跳过（仅隐藏此图，不影响品味权重）">⏭</button>
        <button type="button" class="pin-btn pin-btn-dislike" data-pin-dislike="${escapeHtml(it.id)}" title="不喜欢（隐藏并减少此类画风推荐）">👎</button>
        <button type="button" class="pin-btn pin-btn-trash" data-pin-trash="${escapeHtml(it.id)}" title="移入内置回收站">♻</button>
      </div>
    </div>
  `;
}

async function replacePinCardInPlace(cardEl, oldId) {
  if (!cardEl?.isConnected || cardEl.classList.contains("dismissing")) return;
  cardEl.classList.add("dismissing");
  if (!state.recReserveQueue.length) {
    try { await nextRecPage(); } catch (err) { showToast(err.message); }
  }
  if (!cardEl.isConnected || state.sidebarMode !== "discover") return;
  const nextItem = state.recReserveQueue.shift();
  const idx = state.recItems.findIndex((x) => x.id === oldId);
  if (!nextItem) {
    if (idx >= 0) state.recItems.splice(idx, 1);
    setTimeout(() => cardEl.remove(), 200);
    return;
  }
  if (idx >= 0) state.recItems[idx] = nextItem;
  else state.recItems.push(nextItem);

  setTimeout(() => {
    cardEl.dataset.pinId = nextItem.id;
    cardEl.innerHTML = buildPinCardInnerHtml(nextItem);
    bindPinCardEvents(cardEl, nextItem);
    cardEl.classList.remove("dismissing");
  }, 160);
}

function bindPinCardEvents(cardEl, item) {
  const box = cardEl.querySelector("[data-pin-preview]");
  if (box) {
    box.addEventListener("click", () => {
      clearTimeout(state.hoverTimer);
      closeHoverLightbox();
      openPreview(item, state.recItems);
    });
    box.addEventListener("mouseenter", () => {
      if (state.hoverPreviewSec <= 0) return;
      clearTimeout(state.hoverTimer);
      state.hoverTimer = setTimeout(() => {
        if (!$("previewModal").classList.contains("hidden")) return;
        openHoverLightbox(item, box, cardEl);
      }, Math.round(state.hoverPreviewSec * 1000));
    });
    box.addEventListener("mouseleave", (e) => {
      clearTimeout(state.hoverTimer);
      const overlay = $("hoverOriginOverlay");
      if (overlay && !overlay.classList.contains("hidden") && overlay.contains(e.relatedTarget)) return;
      closeHoverLightbox();
    });
  }

  const likeBtn = cardEl.querySelector("[data-pin-like]");
  if (likeBtn) {
    likeBtn.addEventListener("click", async () => {
      if (await toggleFavorite([item.id], true, recTarget(item), item)) {
        replacePinCardInPlace(cardEl, item.id);
      }
    });
  }

  const dismissBtn = cardEl.querySelector("[data-pin-dismiss]");
  if (dismissBtn) {
    dismissBtn.addEventListener("click", async () => {
      try {
        await apiPost("/api/dismiss", { item_ids: [item.id], origin: item.origin, dismiss: true });
        replacePinCardInPlace(cardEl, item.id);
        showToast("⏭ 已中立跳过并替补新图");
      } catch (err) {
        showToast(err.message);
      }
    });
  }

  const dislikeBtn = cardEl.querySelector("[data-pin-dislike]");
  if (dislikeBtn) {
    dislikeBtn.addEventListener("click", async () => {
      try {
        await apiPost("/api/dislike", { item_ids: [item.id], origin: item.origin, dislike: true });
        replacePinCardInPlace(cardEl, item.id);
        showToast("👎 已标记不喜欢并替补新图");
      } catch (err) {
        showToast(err.message);
      }
    });
  }

  const trashBtn = cardEl.querySelector("[data-pin-trash]");
  if (trashBtn) {
    trashBtn.addEventListener("click", async () => {
      await performDelete([item.id], false, item);
    });
  }
}

async function loadDiscoverFeed(append = false, navigate = false) {
  const grid = $("recMasonryGrid");
  const request = append ? recRequest : ++recRequest;
  try {
    let incoming;
    if (append) {
      if (!state.recReserveQueue.length) await nextRecPage();
      if (request !== recRequest || state.sidebarMode !== "discover") return;
      incoming = state.recReserveQueue.splice(0);
      state.recPage = state.recReservePage;
      state.recItems.push(...incoming);
    } else {
      const peer = $("recSource").value;
      const qs = new URLSearchParams({
        separate: state.recSeparate ? "1" : "0",
        fav_folder: state.recFavFolder, min_kb: state.recMinKb, seed: String(state.recSeed),
        hide_video_thumbs: state.hideVideoThumbs ? "1" : "0",
        page: String(state.recPage), page_size: "48",
      });
      if (navigate && state.recSnapshot) qs.set("snapshot", state.recSnapshot);
      else if (peer) {
        qs.set("peer", peer);
        if (loadSavedPrefs().include_emoji) qs.set("peer_emoji", "1");
      }
      state.hasMorePages = false;
      state.recPending = null;
      state.recSnapshot = "";
      state.recReserveQueue = [];
      state.recItems = [];
      grid.replaceChildren();
      $("pagination").classList.add("hidden");
      $("recMetaInfo").textContent = peer ? "正在合并 QQ 和微信的推荐，首次读取另一账号需要一些时间…" : "正在计算推荐…";
      const data = await apiGet(`/api/ai/recommend?${qs}`);
      if (request !== recRequest || state.sidebarMode !== "discover") return;
      if (!data.sources) throw new Error("请重启清理器以启用新版推荐");
      state.recSnapshot = data.snapshot;
      state.recSources = data.sources;
      if (peer) {
        state.favSources = data.sources;
        refreshFavoriteButton();
      }
      state.recTotal = data.total;
      state.recReservePage = data.page;
      state.recPages = Math.ceil(data.total / 48);
      incoming = data.items;
      state.recItems = [...incoming];
      syncFavFolderSelects();
      renderGroupList();
      const counts = Object.values(data.sources).map(s => recLabel(s) + " " + s.count).join(" · ");
      const reason = data.cold_start ? "暂无已建库的收藏" : `${data.seed_count} 项收藏`;
      $("recMetaInfo").textContent = data.separate
        ? "分库打分 ｜ " + Object.values(data.sources).map(s =>
            `${recLabel(s)} ${s.count}（${s.seed_count} 收藏 · ${s.dislike_count} 不喜欢）`).join(" · ")
        : `${peer ? "共同打分 ｜ " : ""}${counts} ｜ ${reason} · ${data.dislike_count} 项不喜欢`;
      if (!data.total) {
        grid.innerHTML = '<div class="empty-hint">没有符合条件的推荐。可放宽大小筛选，或到各账号的「AI 聚拢」建库。</div>';
      }
    }
    incoming.forEach(it => {
      const card = document.createElement("div");
      card.className = "pin-card";
      card.dataset.pinId = it.id;
      card.innerHTML = buildPinCardInnerHtml(it);
      bindPinCardEvents(card, it);
      grid.appendChild(card);
    });
    renderPagination(state.recTotal, state.recPage, 48, append);
  } catch (err) {
    if (request === recRequest) $("recMetaInfo").textContent = `加载推荐失败：${err.message}`;
  }
}

async function triggerPullToRefresh() {
  const bar = $("pullRefreshBar");
  const txt = $("pullRefreshText");
  if (bar) {
    bar.style.height = "36px";
    bar.classList.add("ready");
  }
  if (txt) txt.textContent = "↻ 正在刷新...";

  try {
    if (state.sidebarMode === "discover") {
      state.recSeed = Math.floor(Math.random() * 1000000) + 1;
      state.recPage = 1;
      await loadDiscoverFeed();
      showToast("🔄 下拉已为你换一批新推荐！");
    } else if (state.sidebarMode === "ai") {
      state.page = 1;
      await refreshAiStatus(true);
      showToast("🔄 已刷新当前 AI 聚拢");
    } else if (state.sidebarMode === "similar") {
      state.simPage = 1;
      await loadSimilarGroups();
      showToast("🔄 已重新比对相似图");
    } else if (state.sidebarMode === "session") {
      state.sessionPage = 1;
      await loadSessions();
      showToast("🔄 已刷新连发会话");
    } else {
      state.page = 1;
      await loadItems();
      showToast("🔄 已刷新当前列表");
    }
  } finally {
    setTimeout(() => {
      if (bar) {
        bar.style.height = "0px";
        bar.classList.remove("ready");
      }
    }, 260);
  }
}

async function triggerLoadNextPageOnScroll() {
  if (!state.infiniteScroll || !state.hasMorePages || state.isLoadingMore) return;
  state.isLoadingMore = true;
  try {
    if (state.sidebarMode === "ai") {
      state.page++;
      await loadAiItems(true);
    } else if (state.sidebarMode === "discover") {
      await loadDiscoverFeed(true);
    } else if (state.sidebarMode === "similar") {
      state.simPage++;
      await loadSimilarGroups(true);
    } else if (state.sidebarMode !== "session") {
      state.page++;
      await loadItems(true);
    }
  } finally {
    state.isLoadingMore = false;
  }
}

async function refreshAiStatus(alsoQuery = false) {
  const hvt = state.hideVideoThumbs ? "1" : "0";
  try {
    state.aiStatus = await apiGet(`/api/ai/status?threshold=${encodeURIComponent(String(state.aiThreshold))}&hide_video_thumbs=${hvt}`);
    renderGroupList();
    if (state.aiStatus.running && !state.aiPollTimer) {
      state.aiPollTimer = setInterval(async () => {
        const curHvt = state.hideVideoThumbs ? "1" : "0";
        state.aiStatus = await apiGet(`/api/ai/status?threshold=${encodeURIComponent(String(state.aiThreshold))}&hide_video_thumbs=${curHvt}`);
        renderGroupList();
        if (state.aiStatus.indexed_in_current > 0) {
          await loadAiItems();
        }
        if (!state.aiStatus.running) {
          clearInterval(state.aiPollTimer);
          state.aiPollTimer = null;
          showToast("AI 视觉建库扫描已完成！");
        }
      }, 2000);
    }
    if (alsoQuery) {
      await loadAiItems();
    }
  } catch (err) {
    showToast(`读取 AI 状态失败：${err.message}`);
  }
}

function renderAiSidebar(container) {
  const st = state.aiStatus;
  if (!st) {
    container.innerHTML = `<div class="empty-hint">正在加载内置 AI 模型状态...</div>`;
    return;
  }
  const total = Math.max(1, st.total_indexable || 0);
  const indexed = st.indexed_in_current || 0;
  const remaining = st.remaining_unindexed !== undefined ? st.remaining_unindexed : Math.max(0, (st.total_indexable || 0) - indexed);
  const pct = Math.min(100, Math.round((indexed / total) * 100));
  const presets = st.presets || [{ id: "beauty", parent: "", label: "人像写真", count: 0, total_bytes: 0 }];
  const topPresets = presets.filter((p) => !p.parent);
  const childrenByParent = new Map();
  presets.forEach((p) => {
    if (p.parent) {
      if (!childrenByParent.has(p.parent)) childrenByParent.set(p.parent, []);
      childrenByParent.get(p.parent).push(p);
    }
  });
  const maxPresetBytes = Math.max(1, ...topPresets.map((p) => p.total_bytes || 0));

  container.innerHTML = `
    <div class="ai-status-card">
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <strong>内置 CLIP 小模型</strong>
        <span class="badge badge-remark">${escapeHtml(st.provider || "就绪")}</span>
      </div>
      <div class="muted">
        已建库：<strong>${indexed}</strong> / ${st.total_indexable || 0} 张（${pct}%）
        ${remaining > 0 ? `· 剩余 <strong>${remaining}</strong> 张可续传` : "· 全部就绪 ✓"}
        ${st.running ? `<br/>本次进度：${st.done}/${st.total} · ${st.speed} 张/秒 · 剩 ${st.eta_seconds}s` : ""}
        ${st.last_error ? `<br/><span style="color:#fca5a5;">${escapeHtml(st.last_error)}</span>` : ""}
      </div>
      <div class="ai-progress-track"><div class="ai-progress-fill" style="width:${pct}%"></div></div>
      ${
        st.running
          ? `<div style="display:flex;gap:8px;"><button class="btn btn-sm btn-danger-soft" id="btnAiStop" style="flex:1;">暂停并保存断点</button></div>`
          : remaining > 0
          ? `<div style="display:flex;gap:6px;">
              <select id="aiStepSelect" class="select" style="width:112px;padding:5px 6px;font-size:12px;">
                <option value="500">续扫 500 张</option>
                <option value="2000">续扫 2000 张</option>
                <option value="0" selected>全部续扫</option>
              </select>
              <button class="btn btn-sm btn-primary" id="btnAiStart" style="flex:1;">${indexed > 0 ? "断点续传建库" : "开始 AI 建库"}</button>
            </div>`
          : `<div style="display:flex;gap:8px;"><button class="btn btn-sm btn-secondary" id="btnAiStart" style="flex:1;" disabled>全部已建库 ✓</button></div>`
      }
    </div>
    ${topPresets
      .map((p) => {
        const barPct = p.total_bytes > 0 ? Math.max(4, Math.round((p.total_bytes / maxPresetBytes) * 100)) : 0;
        const iconMap = {
          beauty: ["像", "linear-gradient(135deg,#ec4899,#8b5cf6)"],
          anime: ["漫", "linear-gradient(135deg,#a855f7,#6366f1)"],
          game: ["游", "linear-gradient(135deg,#06b6d4,#2563eb)"],
          meme: ["梗", "linear-gradient(135deg,#f59e0b,#ea580c)"],
          screenshot: ["截", "#475569"],
          life_people: ["人", "linear-gradient(135deg,#10b981,#0d9488)"],
          pet: ["宠", "linear-gradient(135deg,#fb923c,#db2777)"],
          food: ["食", "linear-gradient(135deg,#f97316,#dc2626)"],
          scenery: ["景", "linear-gradient(135deg,#22c55e,#0284c7)"],
          goods: ["物", "linear-gradient(135deg,#6366f1,#0ea5e9)"],
        };
        const [ico, bg] = iconMap[p.id] || ["AI", "#334155"];
        const subs = childrenByParent.get(p.id) || [];
        const isExpanded =
          state.aiExpandAll ||
          state.expandedAiParents.has(p.id) ||
          state.aiPreset === p.id ||
          subs.some((c) => c.id === state.aiPreset);
        const subHtml =
          subs.length && isExpanded
            ? `<div class="ai-sub-branches">${subs
                .map(
                  (c) => `
              <button type="button" class="ai-sub-chip ${!state.aiCustomQuery && state.aiPreset === c.id ? "active" : ""}" data-ai-preset="${escapeHtml(c.id)}" data-ai-parent="${escapeHtml(p.id)}" title="${escapeHtml(c.label)} · ${formatBytes(c.total_bytes || 0)}">
                <span>${escapeHtml(c.label)}</span>
                <span class="sub-cnt">${c.count || 0}</span>
              </button>`
                )
                .join("")}</div>`
            : "";
        return `
      <div class="group-item ${!state.aiCustomQuery && state.aiPreset === p.id ? "active" : ""}" data-ai-preset="${escapeHtml(p.id)}" data-ai-top="1">
        <div class="group-avatar" style="display:flex;align-items:center;justify-content:center;background:${bg};font-weight:700;">${ico}</div>
        <div class="group-info">
          <div class="group-name-row">
            <span class="group-name">${escapeHtml(p.label)}</span>
            ${subs.length ? `<span class="badge badge-unassigned">${isExpanded ? "▾" : "▸"} ${subs.length}</span>` : ""}
          </div>
          <div class="group-sub">阈值 ≥${Math.round(state.aiThreshold * 100)}% 实时聚拢</div>
          <div class="group-bar-wrap"><div class="group-bar-fill" style="width:${barPct}%"></div></div>
        </div>
        <div class="group-metrics">
          <div class="group-size">${formatBytes(p.total_bytes || 0)}</div>
          <div class="group-count">${p.count || 0} 项</div>
        </div>
      </div>${subHtml}`;
      })
      .join("")}
  `;

  const startBtn = $("btnAiStart");
  if (startBtn && !startBtn.disabled) {
    startBtn.onclick = async () => {
      try {
        const stepSel = $("aiStepSelect");
        const maxItems = stepSel ? Number(stepSel.value) : 0;
        showToast(maxItems > 0 ? `已启动分步建库（本次最多 ${maxItems} 张），可随时暂停续传...` : "已启动全量断点续传建库...");
        state.aiStatus = await apiPost("/api/ai/start", { max_items: maxItems });
        await refreshAiStatus(true);
      } catch (err) {
        showToast(`启动失败：${err.message}`);
      }
    };
  }
  const stopBtn = $("btnAiStop");
  if (stopBtn) {
    stopBtn.onclick = async () => {
      state.aiStatus = await apiPost("/api/ai/stop", {});
      renderGroupList();
      showToast("已暂停 AI 扫描（已扫进度已自动保存）");
    };
  }

  container.querySelectorAll("[data-ai-preset]").forEach((el) => {
    el.addEventListener("click", () => {
      const pid = el.dataset.aiPreset;
      if (el.dataset.aiTop === "1") {
        if (state.aiPreset === pid && state.expandedAiParents.has(pid)) {
          state.expandedAiParents.delete(pid);
        } else {
          state.expandedAiParents.add(pid);
        }
      } else if (el.dataset.aiParent) {
        state.expandedAiParents.add(el.dataset.aiParent);
      }
      state.aiPreset = pid;
      savePrefs({ ai_preset: pid });
      state.aiCustomQuery = "";
      $("aiCustomQuery").value = "";
      state.page = 1;
      renderGroupList();
      loadAiItems();
    });
  });
}

async function loadAiItems(append = false) {
  if (state.sidebarMode !== "ai") return;
  const request = ++gridRequest;
  const qs = new URLSearchParams({
    preset: state.aiPreset,
    q: state.aiCustomQuery,
    threshold: String(state.aiThreshold),
    sort: state.aiSort,
    min_kb: state.aiMinKb,
    media_type: state.aiMediaType,
    only_fav: state.aiOnlyFav ? "1" : "0",
    exclude_fav: state.aiExcludeFav ? "1" : "0",
    hide_video_thumbs: state.hideVideoThumbs ? "1" : "0",
    page: String(state.page),
    page_size: String(state.pageSize),
  });
  const data = await apiGet(`/api/ai/query?${qs.toString()}`);
  if (request !== gridRequest) return;
  const incoming = data.items || [];
  state.currentItems = append ? [...state.currentItems, ...incoming] : incoming;
  state.allFilteredIds = data.all_ids || [];
  incoming.forEach((it) => state.selectedSizes.set(it.id, it.total_size));

  $("activeGroupTitle").textContent = `AI 聚拢 · ${data.label}`;
  $("activeGroupMeta").textContent =
    data.indexed_count === 0
      ? "尚未建库：请点击左侧「开始 AI 建库扫描」"
      : `已建库 ${data.indexed_count} 张中命中 ${data.total} 项 · ${formatBytes(data.total_bytes)}`;

  renderMediaGrid(append);
  renderPagination(data.total, data.page, data.page_size, append);
}

async function loadSessions() {
  const qs = new URLSearchParams({
    gap_minutes: $("sessGapMinutes").value,
    min_count: $("sessMinCount").value,
    sort: $("sessSort").value,
    only_unassigned: $("sessOnlyUnassigned").checked ? "1" : "0",
    hide_video_thumbs: state.hideVideoThumbs ? "1" : "0",
    page: String(state.sessionPage),
    page_size: "20",
  });
  const data = await apiGet(`/api/sessions?${qs.toString()}`);
  $("sessSummaryMeta").textContent =
    `共 ${data.total} 组连发会话 · ${data.total_items} 项 · ${formatBytes(data.total_bytes)}`;

  const list = $("sessionList");
  if (!data.sessions.length) {
    list.innerHTML = `<div class="empty-hint">当前筛选条件下没有符合的连发会话（可调低“最少项数”或取消“仅看未归类”）</div>`;
    renderPagination(0, 1, 20);
    return;
  }

  list.innerHTML = data.sessions
    .map((s) => {
      const timeRange =
        formatTime(s.start_time) === formatTime(s.end_time)
          ? formatTime(s.start_time)
          : `${formatTime(s.start_time)} ~ ${formatTime(s.end_time).slice(11)}`;
      const thumbs = s.preview_items
        .map(
          (p) => `
          <div class="session-thumb-item" data-sess-preview="${escapeHtml(p.id)}" title="${escapeHtml(p.filename)}">
            ${p.media_type === "video" ? `<span class="media-type-tag">▶ 视频</span>` : ""}
            ${renderThumbMedia(p)}
          </div>`
        )
        .join("");

      return `
        <div class="session-card" data-sess-id="${escapeHtml(s.session_id)}">
          <div class="session-card-head">
            <div>
              <div class="session-title">${escapeHtml(timeRange)}</div>
              <div class="muted" style="font-size:12px;margin-top:2px;">
                共 ${s.count} 项（${s.image_count} 图 · ${s.video_count} 视） · 占用 <strong>${formatBytes(s.total_bytes)}</strong>
              </div>
            </div>
            <div class="session-actions">
              <button class="btn btn-sm btn-primary" data-sess-assign="${escapeHtml(s.session_id)}">整叠归类到群/好友</button>
              <button class="btn btn-sm btn-danger-soft" data-sess-recycle="${escapeHtml(s.session_id)}">整叠移入回收站</button>
              <button class="btn btn-sm btn-danger" data-sess-permanent="${escapeHtml(s.session_id)}">整叠彻底根除</button>
            </div>
          </div>
          <div class="session-thumbs">${thumbs}</div>
        </div>
      `;
    })
    .join("");

  const sessMap = new Map(data.sessions.map((s) => [s.session_id, s]));

  list.querySelectorAll("[data-sess-assign]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const s = sessMap.get(btn.dataset.sessAssign);
      if (s) openAssignModal(s.item_ids);
    });
  });
  list.querySelectorAll("[data-sess-recycle]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const s = sessMap.get(btn.dataset.sessRecycle);
      if (!s) return;
      await performDelete(s.item_ids, false);
      await loadSessions();
    });
  });
  list.querySelectorAll("[data-sess-permanent]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const s = sessMap.get(btn.dataset.sessPermanent);
      if (!s) return;
      await performDelete(s.item_ids, true);
      await loadSessions();
    });
  });
  list.querySelectorAll("[data-sess-preview]").forEach((box) => {
    box.addEventListener("click", () => {
      const id = box.dataset.sessPreview;
      openPreview({
        id,
        filename: box.title || id,
        media_type: box.querySelector(".media-type-tag") ? "video" : "image",
        total_size: 0,
        mtime: 0,
        source_id: "unassigned",
        source_name: "连发会话预览",
        path: "",
        linked_thumbs: [],
      });
    });
  });

  renderPagination(data.total, data.page, data.page_size);
}

function openAssignModal(itemIds) {
  state.pendingAssignIds = itemIds || [];
  $("assignCountHint").textContent = `将把这 ${state.pendingAssignIds.length} 项归类到指定好友或群，并自动保存到本地（重启软件不丢失）。`;
  const existing = (state.summary?.groups || []).filter((g) => g.type !== "unassigned");
  $("assignQuickChips").innerHTML = existing
    .slice(0, 12)
    .map(
      (g) => `<button type="button" class="chip" data-chip-name="${escapeHtml(g.nickname || g.display_name)}" data-chip-type="${escapeHtml(g.type)}" data-chip-remark="${escapeHtml(g.remark || "")}">${escapeHtml(g.display_name)}</button>`
    )
    .join("");
  $("assignQuickChips").querySelectorAll(".chip").forEach((c) => {
    c.addEventListener("click", () => {
      $("assignType").value = c.dataset.chipType;
      $("assignName").value = c.dataset.chipName;
      $("assignRemark").value = c.dataset.chipRemark;
    });
  });
  $("assignModal").classList.remove("hidden");
}

function bindEvents() {
  gridSelection = bindGridSelection();
  // Sidebar view mode (source vs session vs month)
  $("sidebarModeTabs").querySelectorAll(".mode-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchSidebarMode(btn.dataset.mode));
  });

  // Session toolbar filters
  const reloadSessionsFirst = () => {
    state.sessionPage = 1;
    loadSessions();
  };
  $("sessGapMinutes").addEventListener("change", reloadSessionsFirst);
  $("sessMinCount").addEventListener("change", reloadSessionsFirst);
  $("sessSort").addEventListener("change", reloadSessionsFirst);
  $("sessOnlyUnassigned").addEventListener("change", reloadSessionsFirst);

  // Assign modal
  $("btnCloseAssign").addEventListener("click", () => $("assignModal").classList.add("hidden"));
  $("btnCancelAssign").addEventListener("click", () => $("assignModal").classList.add("hidden"));
  $("btnConfirmAssign").addEventListener("click", async () => {
    const name = $("assignName").value.trim();
    if (!name) {
      showToast("请填写群名称或好友昵称");
      return;
    }
    try {
      const res = await apiPost("/api/assign-group", {
        item_ids: state.pendingAssignIds,
        name,
        type: $("assignType").value,
        remark: $("assignRemark").value.trim(),
      });
      applySummary(res.state);
      $("assignModal").classList.add("hidden");
      showToast(`已将 ${res.updated} 项归类到「${name}」并持久化保存`);
      if (state.sidebarMode === "session") {
        await loadSessions();
      } else {
        await loadItems();
      }
    } catch (err) {
      showToast(err.message);
    }
  });

  // Junk cache cleaner modal
  const loadJunk = async () => {
    $("junkList").innerHTML = `<div class="empty-hint">正在统计日志和临时缓存大小...</div>`;
    try {
      const res = await apiGet("/api/junk");
      $("junkList").innerHTML = (res.targets || [])
        .map(
          (t) => `
          <label class="junk-item">
            <div style="display:flex;align-items:center;gap:10px;">
              <input type="checkbox" class="junk-chk" value="${escapeHtml(t.key)}" ${t.file_count > 0 ? "checked" : ""} />
              <div>
                <div style="font-weight:600;font-size:14px;">${escapeHtml(t.label)}</div>
                <div class="muted" style="font-size:12px;">${t.file_count} 个文件 · ${escapeHtml(t.path)}</div>
              </div>
            </div>
            <strong>${formatBytes(t.total_bytes)}</strong>
          </label>`
        )
        .join("");
    } catch (err) {
      $("junkList").innerHTML = `<div class="empty-hint">统计失败：${escapeHtml(err.message)}</div>`;
    }
  };
  $("btnJunkClean").addEventListener("click", () => {
    $("junkModal").classList.remove("hidden");
    loadJunk();
  });
  $("btnCloseJunk").addEventListener("click", () => $("junkModal").classList.add("hidden"));
  const runCleanJunk = async (permanent) => {
    const keys = [...document.querySelectorAll(".junk-chk:checked")].map((c) => c.value);
    if (!keys.length) {
      showToast("请先勾选要清理的项目");
      return;
    }
    const msg = permanent
      ? "确定要【彻底删除】选中的 QQ 日志/临时缓存吗？"
      : "确定要将选中的 QQ 日志/临时缓存移入回收站吗？";
    if (!window.confirm(msg)) return;
    try {
      showToast("正在清理中，请稍候...");
      const res = await apiPost("/api/clean-junk", { keys, permanent });
      showToast(cleanupResult(res, res.deleted_count && `已清理 ${res.deleted_count} 个文件，释放 ${formatBytes(res.freed_bytes)}`));
      await loadJunk();
    } catch (err) {
      showToast(`清理失败：${err.message}`);
    }
  };
  $("btnJunkRecycle").addEventListener("click", () => runCleanJunk(false));
  $("btnJunkPermanent").addEventListener("click", () => runCleanJunk(true));

  // Group type tabs
  $("groupTypeTabs").querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      $("groupTypeTabs").querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
      btn.classList.add("active");
      state.groupType = btn.dataset.type;
      state.activeSourceId = "all";
      state.page = 1;
      renderGroupList();
      loadItems();
    });
  });

  $("groupSearchInput").addEventListener("input", (e) => {
    state.groupSearch = e.target.value;
    renderGroupList();
  });

  // Filters
  const reloadFromFirst = () => {
    state.page = 1;
    loadItems();
  };
  for (const button of $("mediaTypeSwitch").children) {
    button.addEventListener("click", () => changeMediaType(button.value));
  }
  $("filterMediaType").addEventListener("change", e => changeMediaType(e.target.value));
  $("aiMediaType").addEventListener("change", e => changeMediaType(e.target.value));
  $("filterMonth").addEventListener("change", (e) => {
    state.month = e.target.value;
    reloadFromFirst();
  });
  $("filterMinMb").addEventListener("change", (e) => {
    state.minMb = e.target.value;
    savePrefs({ filter_min_mb: state.minMb });
    reloadFromFirst();
  });
  $("filterSort").addEventListener("change", (e) => {
    state.sort = e.target.value;
    savePrefs({ filter_sort: state.sort });
    reloadFromFirst();
  });
  $("filterOnlyDup").addEventListener("change", (e) => {
    state.onlyDup = e.target.checked;
    reloadFromFirst();
  });
  $("filterOnlyFav").addEventListener("change", (e) => {
    state.onlyFav = e.target.checked;
    state.favCurrentOnly = false;
    if (!state.onlyFav) {
      state.activeFavFolder = "all";
      state.favDirect = false;
    }
    renderFavFolderBar();
    reloadFromFirst();
  });
  const onToggleHideVideoThumbs = async (checked) => {
    state.hideVideoThumbs = checked;
    savePrefs({ hide_video_thumbs: checked });
    syncSettingsUI();
    state.page = 1;
    state.sessionPage = 1;
    state.simPage = 1;
    state.recPage = 1;
    try {
      const cur = await apiGet(`/api/state?hide_video_thumbs=${checked ? "1" : "0"}`);
      if (cur && cur.account_dir) {
        applySummary(cur, {
          skipSidebarRender: state.sidebarMode === "ai" || state.sidebarMode === "similar" || state.sidebarMode === "discover",
        });
      }
    } catch {
      // non-fatal
    }
    if (state.sidebarMode === "ai") {
      refreshAiStatus(true);
    } else if (state.sidebarMode === "session") {
      loadSessions();
    } else if (state.sidebarMode === "similar") {
      loadSimilarGroups();
    } else if (state.sidebarMode === "discover") {
      loadDiscoverFeed();
    } else {
      loadItems();
    }
  };
  $("filterHideVideoThumbs").addEventListener("change", (e) => onToggleHideVideoThumbs(e.target.checked));
  $("aiHideVideoThumbs").addEventListener("change", (e) => onToggleHideVideoThumbs(e.target.checked));

  let searchDebounce = null;
  $("itemSearchInput").addEventListener("input", (e) => {
    clearTimeout(searchDebounce);
    searchDebounce = setTimeout(() => {
      state.itemSearch = e.target.value;
      reloadFromFirst();
    }, 220);
  });

  // Selection buttons
  $("btnSelectPage").addEventListener("click", () => {
    state.currentItems.forEach((it) => state.selectedIds.add(it.id));
    renderMediaGrid();
    updateActionBar();
  });
  $("btnSelectAllFiltered").addEventListener("click", () => {
    state.allFilteredIds.forEach((id) => state.selectedIds.add(id));
    renderMediaGrid();
    updateActionBar();
    showToast(`已选中当前筛选的全部 ${state.allFilteredIds.length} 项`);
  });
  $("btnClearSelect").addEventListener("click", clearSelection);
  $("btnCancelSelection").addEventListener("click", clearSelection);
  $("btnPreviewCancelSelection").addEventListener("click", clearSelection);
  $("btnAiClearSelect").addEventListener("click", clearSelection);

  // Pagination
  $("btnPrevPage").addEventListener("click", () => {
    if (state.sidebarMode === "session") {
      if (state.sessionPage > 1) {
        state.sessionPage--;
        loadSessions();
      }
    } else if (state.sidebarMode === "similar") {
      if (state.simPage > 1) {
        state.simPage--;
        loadSimilarGroups();
      }
    } else if (state.sidebarMode === "discover") {
      if (state.recPage > 1) {
        state.recPage--;
        loadDiscoverFeed(false, true);
      }
    } else if (state.sidebarMode === "ai") {
      if (state.page > 1) {
        state.page--;
        loadAiItems();
      }
    } else if (state.page > 1) {
      state.page--;
      loadItems();
    }
  });
  $("btnNextPage").addEventListener("click", () => {
    if (state.sidebarMode === "session") {
      state.sessionPage++;
      loadSessions();
    } else if (state.sidebarMode === "similar") {
      state.simPage++;
      loadSimilarGroups();
    } else if (state.sidebarMode === "discover") {
      state.recPage++;
      loadDiscoverFeed(false, true);
    } else if (state.sidebarMode === "ai") {
      state.page++;
      loadAiItems();
    } else {
      state.page++;
      loadItems();
    }
  });

  // AI Toolbar events
  let aiRangeTimer = null;
  $("aiThresholdRange").addEventListener("input", (e) => {
    const pct = Number(e.target.value);
    $("aiThresholdVal").textContent = `${pct}%`;
    state.aiThreshold = pct / 100;
    savePrefs({ ai_threshold: state.aiThreshold });
    state.page = 1;
    clearTimeout(aiRangeTimer);
    aiRangeTimer = setTimeout(() => refreshAiStatus(true), 120);
  });
  $("aiSort").addEventListener("change", (e) => {
    state.aiSort = e.target.value;
    savePrefs({ ai_sort: state.aiSort });
    state.page = 1;
    loadAiItems();
  });
  $("aiMinKb").addEventListener("change", (e) => {
    state.aiMinKb = e.target.value;
    savePrefs({ ai_min_kb: state.aiMinKb });
    state.page = 1;
    loadAiItems();
  });
  $("aiOnlyFav").addEventListener("change", (e) => {
    state.aiOnlyFav = e.target.checked;
    savePrefs({ ai_only_fav: state.aiOnlyFav });
    if (state.aiOnlyFav && state.aiExcludeFav) {
      state.aiExcludeFav = false;
      $("aiExcludeFav").checked = false;
      savePrefs({ ai_exclude_fav: false });
    }
    state.page = 1;
    loadAiItems();
  });
  $("aiExcludeFav").addEventListener("change", (e) => {
    state.aiExcludeFav = e.target.checked;
    savePrefs({ ai_exclude_fav: state.aiExcludeFav });
    if (state.aiExcludeFav && state.aiOnlyFav) {
      state.aiOnlyFav = false;
      $("aiOnlyFav").checked = false;
      savePrefs({ ai_only_fav: false });
    }
    state.page = 1;
    loadAiItems();
  });
  $("btnAiRunQuery").addEventListener("click", () => {
    state.aiCustomQuery = $("aiCustomQuery").value.trim();
    state.page = 1;
    renderGroupList();
    loadAiItems();
  });
  $("aiCustomQuery").addEventListener("keydown", (e) => {
    if (e.key === "Enter") $("btnAiRunQuery").click();
  });
  $("btnAiSelectPage").addEventListener("click", () => {
    state.currentItems.forEach((it) => state.selectedIds.add(it.id));
    renderMediaGrid();
    updateActionBar();
  });
  $("btnAiSelectAll").addEventListener("click", () => {
    state.allFilteredIds.forEach((id) => state.selectedIds.add(id));
    renderMediaGrid();
    updateActionBar();
    showToast(`已选中全部 ${state.allFilteredIds.length} 个 AI 命中项`);
  });
  $("btnAiFaceCluster").addEventListener("click", () => {
    if (!state.allFilteredIds.length) {
      showToast("当前没有 AI 命中项可按人脸整合");
      return;
    }
    state.clusterContext = "ai";
    if ($("favClusterModalTitle")) {
      $("favClusterModalTitle").textContent = "👤 AI 整理 · 按相似人脸 / 风格整合";
    }
    $("favClusterModal").classList.remove("hidden");
    syncFavClusterThresholdOptions();
    loadFavSubClusters();
  });
  $("btnAiFavAll").addEventListener("click", () => {
    if (!state.allFilteredIds.length) {
      showToast("当前没有 AI 命中项");
      return;
    }
    toggleFavorite(state.allFilteredIds, true);
  });

  // Delete & Favorite buttons
  $("actionFavFolderSelect").addEventListener("change", (e) => {
    state.targetFavFolder = e.target.value;
    savePrefs({ target_fav_folder: state.targetFavFolder });
  });
  $("btnFavSelected").addEventListener("click", () =>
    toggleFavorite([...state.selectedIds], true, $("actionFavFolderSelect").value)
  );
  $("btnDeleteRecycle").addEventListener("click", () =>
    performDelete([...state.selectedIds], false)
  );
  $("btnDeletePermanent").addEventListener("click", () =>
    performDelete([...state.selectedIds], true)
  );

  // Similar image checker events
  $("simThreshold").addEventListener("change", (e) => {
    state.simThreshold = e.target.value;
    savePrefs({ sim_threshold: state.simThreshold });
    state.simPage = 1;
    loadSimilarGroups();
  });
  $("simSort").addEventListener("change", (e) => {
    state.simSort = e.target.value;
    savePrefs({ sim_sort: state.simSort });
    state.simPage = 1;
    loadSimilarGroups();
  });
  $("simExcludeGif").addEventListener("change", (e) => {
    state.simExcludeGif = e.target.checked;
    savePrefs({ sim_exclude_gif: state.simExcludeGif });
    state.simPage = 1;
    loadSimilarGroups();
  });
  $("btnSimRefresh").addEventListener("click", () => {
    state.simPage = 1;
    loadSimilarGroups();
  });
  $("btnSimToggleAllCollapse").addEventListener("click", () => {
    const allCollapsed =
      state.simGroups.length > 0 && state.simGroups.every((g) => state.simCollapsedIds.has(g.group_id));
    if (allCollapsed) {
      state.simCollapsedIds.clear();
    } else {
      state.simGroups.forEach((g) => state.simCollapsedIds.add(g.group_id));
    }
    renderSimilarGroupCards();
  });
  $("btnSimRecycleAll").addEventListener("click", async () => {
    if (!state.simRedundantIds.length) return;
    await performDelete(state.simRedundantIds, false);
  });
  $("btnSimDeleteAll").addEventListener("click", async () => {
    if (!state.simRedundantIds.length) return;
    await performDelete(state.simRedundantIds, true);
  });

  // Infinite scroll listeners across all main scrollable views
  const bindInfiniteScroll = (el) => {
    if (!el) return;
    el.addEventListener("scroll", () => {
      if (!state.infiniteScroll || !state.hasMorePages || state.isLoadingMore) return;
      if (el.scrollTop + el.clientHeight >= el.scrollHeight - 180) {
        triggerLoadNextPageOnScroll();
      }
    });
  };
  bindInfiniteScroll($("mediaGrid"));
  bindInfiniteScroll($("recMasonryWrap"));
  bindInfiniteScroll($("similarList"));

  // Pull-to-refresh at top (supports both mouse wheel overscroll at top & touch drag)
  let wheelPullAccum = 0;
  let wheelResetTimer = null;
  let isPullRefreshing = false;
  const WHEEL_THRESHOLD = 280;

  const bindPullToRefresh = (el) => {
    if (!el) return;
    el.addEventListener(
      "wheel",
      (e) => {
        if (isPullRefreshing || gridSelection.active()) return;
        if (el.scrollTop <= 0 && e.deltaY < 0) {
          wheelPullAccum += Math.abs(e.deltaY);
          const ratio = Math.min(1, wheelPullAccum / WHEEL_THRESHOLD);
          const bar = $("pullRefreshBar");
          const txt = $("pullRefreshText");
          if (bar) {
            bar.style.height = `${Math.round(ratio * 38)}px`;
            bar.classList.toggle("ready", ratio >= 1);
          }
          if (txt) {
            txt.textContent =
              ratio >= 1
                ? state.sidebarMode === "discover"
                  ? "↻ 触发换一批！"
                  : "↻ 触发刷新！"
                : state.sidebarMode === "discover"
                ? "↓ 继续向上滚轮换一批..."
                : "↓ 继续向上滚轮刷新...";
          }
          clearTimeout(wheelResetTimer);
          if (wheelPullAccum >= WHEEL_THRESHOLD) {
            wheelPullAccum = 0;
            isPullRefreshing = true;
            triggerPullToRefresh().finally(() => {
              setTimeout(() => {
                isPullRefreshing = false;
              }, 500);
            });
          } else {
            wheelResetTimer = setTimeout(() => {
              wheelPullAccum = 0;
              if (bar && !isPullRefreshing) {
                bar.style.height = "0px";
                bar.classList.remove("ready");
              }
            }, 420);
          }
        } else if (wheelPullAccum > 0) {
          wheelPullAccum = 0;
          const bar = $("pullRefreshBar");
          if (bar && !isPullRefreshing) {
            bar.style.height = "0px";
            bar.classList.remove("ready");
          }
        }
      },
      { passive: true }
    );

    let touchStartY = 0;
    let touchPull = 0;
    el.addEventListener(
      "touchstart",
      (e) => {
        if (el.scrollTop <= 0 && e.touches.length === 1) {
          touchStartY = e.touches[0].clientY;
          touchPull = 0;
        }
      },
      { passive: true }
    );
    el.addEventListener(
      "touchmove",
      (e) => {
        if (!touchStartY || isPullRefreshing) return;
        const dy = e.touches[0].clientY - touchStartY;
        if (el.scrollTop <= 0 && dy > 10) {
          touchPull = dy;
          const ratio = Math.min(1, dy / 90);
          const bar = $("pullRefreshBar");
          const txt = $("pullRefreshText");
          if (bar) {
            bar.style.height = `${Math.round(ratio * 40)}px`;
            bar.classList.toggle("ready", ratio >= 1);
          }
          if (txt) {
            txt.textContent = ratio >= 1 ? "↻ 松手立即刷新" : "↓ 下拉刷新";
          }
        }
      },
      { passive: true }
    );
    el.addEventListener("touchend", () => {
      if (touchPull >= 90 && !isPullRefreshing) {
        isPullRefreshing = true;
        triggerPullToRefresh().finally(() => {
          setTimeout(() => {
            isPullRefreshing = false;
          }, 500);
        });
      } else if (!isPullRefreshing) {
        const bar = $("pullRefreshBar");
        if (bar) {
          bar.style.height = "0px";
          bar.classList.remove("ready");
        }
      }
      touchStartY = 0;
      touchPull = 0;
    });
  };
  bindPullToRefresh($("mediaGrid"));
  bindPullToRefresh($("recMasonryWrap"));
  bindPullToRefresh($("similarList"));
  bindPullToRefresh($("sessionList"));

  $("btnCloseFavCluster").addEventListener("click", () => $("favClusterModal").classList.add("hidden"));
  $("favClusterMode").addEventListener("change", () => {
    syncFavClusterThresholdOptions();
    loadFavSubClusters();
  });
  $("favClusterThreshold").addEventListener("change", loadFavSubClusters);

  // Topbar Discover Feed, My Favorites & Built-in Trash Bin
  $("btnDiscoverFeed").addEventListener("click", () => switchSidebarMode("discover"));
  $("recSource").addEventListener("change", (e) => {
    const peer = state.accounts.find(a => a.account_dir === e.target.value);
    if (peer && peer.account_dir !== pairedAccount()?.account_dir) state.favSources = {};
    savePrefs({ rec_mixed: Boolean(peer), rec_fav_folder: "all",
      ...(peer ? { ["rec_peer_" + peer.platform]: peer.account_dir } : {}) });
    refreshFavoriteButton();
    state.recFavFolder = "all";
    state.recPage = 1;
    state.recSources = {};
    syncFavFolderSelects();
    renderGroupList();
    loadDiscoverFeed();
  });
  $("recFavFolder").addEventListener("change", (e) => {
    state.recFavFolder = e.target.value;
    savePrefs({ rec_fav_folder: state.recFavFolder });
    renderGroupList();
    state.recPage = 1;
    loadDiscoverFeed();
  });
  $("recMinKb").addEventListener("change", (e) => {
    state.recMinKb = e.target.value;
    savePrefs({ rec_min_kb: state.recMinKb });
    state.recPage = 1;
    loadDiscoverFeed();
  });
  $("btnRecRefresh").addEventListener("click", () => {
    state.recSeed = Math.floor(Math.random() * 1000000) + 1;
    state.recPage = 1;
    loadDiscoverFeed();
    $("recMasonryWrap").scrollTo({ top: 0, behavior: "smooth" });
    showToast("已为你换一批新的高匹配推荐！");
  });
  $("btnRecClearDismissed").addEventListener("click", async () => {
    if (!window.confirm("确定要清空当前账号的所有「中立跳过」记录并恢复显示吗？")) return;
    try {
      await apiPost("/api/dismiss", { clear_all: true });
      state.recPage = 1;
      loadDiscoverFeed();
      showToast("已重置当前账号的跳过记录");
    } catch (err) {
      showToast(err.message);
    }
  });
  $("btnRecClearDislikes").addEventListener("click", async () => {
    if (!window.confirm("确定要清空当前账号的所有「不喜欢」记录并恢复推荐吗？")) return;
    try {
      await apiPost("/api/dislike", { clear_all: true });
      state.recPage = 1;
      loadDiscoverFeed();
      showToast("已重置当前账号的不喜欢记录");
    } catch (err) {
      showToast(err.message);
    }
  });
  $("btnMyFavorites").addEventListener("click", () => openMyFavoritesView());
  $("btnTrashBin").addEventListener("click", openTrashModal);
  $("btnCloseTrash").addEventListener("click", () => $("trashModal").classList.add("hidden"));
  $("btnTrashRestoreAll").addEventListener("click", () => {
    const allIds = state.trashEntries.map((e) => e.trash_id);
    if (allIds.length) restoreTrash(allIds);
  });
  $("btnTrashEmptyAll").addEventListener("click", () => {
    if (state.trashEntries.length) deleteTrashPermanent([], true);
  });

  // Settings modal & recycle-confirm quick toggle
  $("chkSkipRecycleConfirm").addEventListener("change", (e) => {
    state.skipRecycleConfirm = e.target.checked;
    savePrefs({ skip_recycle_confirm: state.skipRecycleConfirm });
    syncSettingsUI();
  });
  $("chkDislikeOnRecycle").addEventListener("change", (e) => {
    state.dislikeOnRecycle = e.target.checked;
    savePrefs({ dislike_on_recycle: state.dislikeOnRecycle });
    syncSettingsUI();
  });
  $("chkIncludeThumbs").addEventListener("change", (e) => {
    savePrefs({ include_thumbs_delete: e.target.checked });
    syncSettingsUI();
  });
  $("btnSettings").addEventListener("click", () => {
    syncSettingsUI();
    $("settingsModal").classList.remove("hidden");
    $("settingsModal").querySelector(".modal-body").scrollTop = 0;
  });
  $("btnCloseSettings").addEventListener("click", () => $("settingsModal").classList.add("hidden"));
  $("btnSaveSettings").addEventListener("click", () => {
    const peer = otherAccounts().find(a => a.account_dir === $("setPairedAccount").value);
    const peerChanged = peer?.account_dir !== pairedAccount()?.account_dir;
    const scoringChanged = state.recSeparate !== $("setRecSeparate").checked;
    if (otherAccounts().length > 1 && !peer && (!$("setFavSeparate").checked || scoringChanged || peerChanged)) {
      showToast("请先选择要配对的账号");
      return;
    }
    if (peerChanged || state.favSeparate !== $("setFavSeparate").checked) {
      state.activeFavFolder = "all";
      state.favDirect = state.favCurrentOnly = false;
      state.favSources = {};
    }
    state.favSeparate = $("setFavSeparate").checked;
    state.recSeparate = $("setRecSeparate").checked;
    state.skipRecycleConfirm = $("setSkipRecycleConfirm").checked;
    state.dislikeOnRecycle = $("setDislikeOnRecycle").checked;
    state.skipFavoritesOnDelete = $("setSkipFavorites").checked;
    $("chkIncludeThumbs").checked = $("setIncludeThumbs").checked;
    state.gridDensity = $("setGridDensity").value;
    state.pageSize = Number($("setPageSize").value) || 60;
    state.aiExpandAll = $("setAiExpandAll").checked;
    state.hideVideoThumbs = $("setHideVideoThumbs").checked;
    state.autoIncrementalAi = $("setAutoIncrementalAi").checked;
    state.infiniteScroll = $("setInfiniteScroll").checked;
    if ($("setAutoClassifyOnFav")) state.autoClassifyOnFav = $("setAutoClassifyOnFav").checked;
    state.hoverPreviewSec = Number($("setHoverPreviewSec").value) || 0;
    state.trashExpireDays = Number($("setTrashExpireDays").value) || 0;
    savePrefs({
      fav_separate: state.favSeparate,
      rec_separate: state.recSeparate,
      ...(peer ? { ["rec_peer_" + peer.platform]: peer.account_dir } : {}),
      ...(peerChanged || scoringChanged ? { rec_mixed: true } : {}),
      skip_recycle_confirm: state.skipRecycleConfirm,
      dislike_on_recycle: state.dislikeOnRecycle,
      skip_favorites_on_delete: state.skipFavoritesOnDelete,
      include_thumbs_delete: $("chkIncludeThumbs").checked,
      grid_density: state.gridDensity,
      page_size: state.pageSize,
      ai_expand_all: state.aiExpandAll,
      hide_video_thumbs: state.hideVideoThumbs,
      auto_incremental_ai: state.autoIncrementalAi,
      infinite_scroll: state.infiniteScroll,
      auto_classify_on_fav: state.autoClassifyOnFav,
      hover_preview_sec: state.hoverPreviewSec,
      trash_expire_days: state.trashExpireDays,
    });
    syncSettingsUI();
    setupIncrementalWatcher();
    $("settingsModal").classList.add("hidden");
    showToast("设置已保存并立即生效");
    refreshLibraryViews();
  });
  function refreshLibraryViews() {
    refreshFavoriteButton();
    renderFavFolderBar();
    state.page = 1;
    if (state.sidebarMode === "discover") {
      switchSidebarMode("discover");
    } else if (state.sidebarMode === "ai") {
      refreshAiStatus(true);
    } else if (state.sidebarMode === "session") {
      loadSessions();
    } else {
      loadItems();
    }
  }
  $("btnResetPrefs").addEventListener("click", () => {
    if (!window.confirm("确定要恢复所有界面和扫描设置为默认值吗？（不会删除你的收藏和归类）")) return;
    localStorage.removeItem(CONFIG_STORAGE_KEY);
    state.favSeparate = true;
    state.recSeparate = state.favCurrentOnly = state.favDirect = false;
    state.activeFavFolder = state.recFavFolder = "all";
    state.favSources = {};
    state.skipRecycleConfirm = false;
    state.dislikeOnRecycle = true;
    state.skipFavoritesOnDelete = true;
    state.gridDensity = "normal";
    state.pageSize = 60;
    state.aiExpandAll = false;
    state.hideVideoThumbs = false;
    state.autoIncrementalAi = true;
    state.infiniteScroll = true;
    state.hoverPreviewSec = 1.2;
    state.trashExpireDays = 7;
    setupIncrementalWatcher();
    $("chkIncludeThumbs").checked = true;
    syncSettingsUI();
    refreshLibraryViews();
    showToast("已恢复默认设置");
  });

  // A scan changes the active account on the server and cannot be dismissed mid-switch.
  $("sourceProgress").addEventListener("cancel", e => e.preventDefault());
  // Demo & Config modal
  $("btnDemo").addEventListener("click", loadDemo);
  $("btnBannerDemo").addEventListener("click", loadDemo);

  const openConfig = () => {
    if (state.summary?.account_dir && !state.summary.is_demo) selectAccount(state.summary.account_dir);
    $("configModal").classList.remove("hidden");
  };
  $("btnConfig").addEventListener("click", openConfig);
  $("btnBannerConfig").addEventListener("click", openConfig);
  $("btnCloseConfig").addEventListener("click", () => $("configModal").classList.add("hidden"));
  $("btnCancelConfig").addEventListener("click", () => $("configModal").classList.add("hidden"));
  $("cfgAccountSelect").addEventListener("change", (e) => {
    selectAccount(e.target.value);
    $("sourceFeedback").textContent = "";
  });
  $("cfgAccountDir").addEventListener("input", e => {
    selectAccount(e.target.value);
    $("sourceFeedback").textContent = "";
  });

  async function withSourceControlsLocked(action) {
    const controls = $("configModal").querySelectorAll("input, button, select");
    controls.forEach(el => el.disabled = true);
    try {
      await action();
    } catch (err) {
      $("sourceFeedback").textContent = err.message;
      $("sourceHelp").open = true;
    } finally {
      controls.forEach(el => el.disabled = false);
    }
  }
  $("btnDetectAccounts").onclick = () => withSourceControlsLocked(() => detectAccounts());
  $("btnLocateAccount").onclick = () => withSourceControlsLocked(() => {
    const dir = $("cfgAccountDir").value.trim();
    if (!dir) throw new Error("请先粘贴存储路径，或点击「浏览」。");
    return detectAccounts(dir);
  });
  $("btnPickAccount").onclick = () => withSourceControlsLocked(async () => {
    const res = await apiPost("/api/pick-folder", { account: true });
    if (res.folder_path) {
      selectAccount(res.folder_path);
      await detectAccounts(res.folder_path);
    }
  });
  $("btnStartScan").onclick = () => withSourceControlsLocked(async () => {
    const dir = $("cfgAccountDir").value.trim();
    if (!dir) throw new Error("请先选择 QQ 或微信账号。");
    if (!(await detectAccounts(dir))) return;
    const scanCfg = {
      account_dir: $("cfgAccountDir").value,
      decrypted_db_dir: $("cfgDecryptedDbDir").value.trim(),
      mapping_json_path: $("cfgMappingJson").value.trim(),
      merge_thumbs: $("cfgMergeThumbs").checked,
      include_emoji: $("cfgIncludeEmoji").checked,
      include_file_media: $("cfgIncludeFile").checked,
    };
    const account = state.accounts.find(a => a.account_dir === scanCfg.account_dir);
    await switchAccount(account, scanCfg);
  });

  $("btnClosePreview").addEventListener("click", () => {
    $("previewStage").innerHTML = "";
    $("previewModal").classList.add("hidden");
  });
  $("btnPreviewPrev").addEventListener("click", (e) => {
    e.stopPropagation();
    navigatePreview(-1);
  });
  $("btnPreviewNext").addEventListener("click", (e) => {
    e.stopPropagation();
    navigatePreview(1);
  });
  // Click backdrop or press Esc to close any modal
  [
    "settingsModal",
    "configModal",
    "dedupModal",
    "batchMatchModal",
    "assignModal",
    "junkModal",
    "trashModal",
    "favClusterModal",
  ].forEach((mid) => {
    const el = $(mid);
    if (el) {
      el.addEventListener("click", (e) => {
        if (e.target === el) el.classList.add("hidden");
      });
    }
  });

  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (e.repeat || e.isComposing || e.defaultPrevented) return;
      if (gridSelection.active()) {
        gridSelection.cancel();
        return;
      }
      if (!$("previewModal").classList.contains("hidden")) {
        $("previewStage").innerHTML = "";
        $("previewModal").classList.add("hidden");
        return;
      }
      if (!document.querySelector(".modal-backdrop:not(.hidden), dialog[open]")) {
        if (e.target.closest?.("input:not([type=checkbox]), textarea, select, [contenteditable=true]")) return;
        if (state.selectedIds.size) clearSelection();
        return;
      }
      ["settingsModal", "configModal", "dedupModal", "batchMatchModal", "assignModal", "junkModal", "trashModal", "favClusterModal"].forEach(
        (mid) => $(mid)?.classList.add("hidden")
      );
      return;
    }
    if ($("previewModal").classList.contains("hidden")) return;
    const tag = (e.target && e.target.tagName) || "";
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
    if (e.key === "ArrowLeft" || e.key === "a" || e.key === "A") {
      e.preventDefault();
      navigatePreview(-1);
    } else if (e.key === "ArrowRight" || e.key === "d" || e.key === "D") {
      e.preventDefault();
      navigatePreview(1);
    }
  });
  $("previewModal").addEventListener("click", (e) => {
    if (e.target === $("previewModal")) {
      $("previewStage").innerHTML = "";
      $("previewModal").classList.add("hidden");
    }
  });

  // Batch MD5 match modal
  const showMatchResult = (res) => {
    state.lastBatchMatchedIds = res.matched_ids || [];
    const box = $("batchMatchResult");
    box.classList.remove("hidden");
    $("batchMatchSummary").innerHTML =
      `共检测 <strong>${res.sample_count}</strong> 个样本文件 → 精准命中 当前账号媒体 <strong>${res.matched_count}</strong> 项` +
      `（含 <strong>${res.matched_thumb_count}</strong> 个关联缩略图），合计可释放 <strong>${formatBytes(res.matched_bytes)}</strong>。`;
  };

  $("btnBatchMatch").addEventListener("click", () => {
    $("batchMatchModal").classList.remove("hidden");
  });
  $("btnCloseBatchMatch").addEventListener("click", () => {
    $("batchMatchModal").classList.add("hidden");
  });
  $("btnPickFolder").addEventListener("click", async () => {
    try {
      const res = await apiPost("/api/pick-folder", {});
      if (res.folder_path) {
        $("batchFolderInput").value = res.folder_path;
      }
    } catch (err) {
      showToast(err.message);
    }
  });
  $("btnRunFolderMatch").addEventListener("click", async () => {
    const folder = $("batchFolderInput").value.trim();
    if (!folder) {
      showToast("请先选择或填写文件夹路径");
      return;
    }
    try {
      showToast("正在批量计算 MD5 并反查当前账号目录...");
      const res = await apiPost("/api/match-folder", { folder_path: folder });
      showMatchResult(res);
    } catch (err) {
      showToast(`反查失败：${err.message}`);
    }
  });

  const handleDroppedFiles = async (fileList) => {
    const files = Array.from(fileList || []);
    if (!files.length) return;
    showToast(`正在读取 ${files.length} 个文件并计算 MD5 反查...`);
    const payload = [];
    for (const f of files) {
      if (f.size > 30 * 1024 * 1024) {
        // Large files: send filename key directly; recommend folder mode for huge videos
        payload.push({ name: f.name });
        continue;
      }
      const buf = await f.arrayBuffer();
      const bytes = new Uint8Array(buf);
      let bin = "";
      for (let i = 0; i < bytes.length; i += 8192) {
        bin += String.fromCharCode(...bytes.subarray(i, i + 8192));
      }
      payload.push({ name: f.name, content_base64: btoa(bin) });
    }
    try {
      const res = await apiPost("/api/match-files", { files: payload });
      showMatchResult(res);
    } catch (err) {
      showToast(`反查失败：${err.message}`);
    }
  };

  const dropZone = $("batchDropZone");
  dropZone.addEventListener("click", () => $("batchFileInput").click());
  $("batchFileInput").addEventListener("change", (e) => handleDroppedFiles(e.target.files));
  dropZone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropZone.classList.add("dragover");
  });
  dropZone.addEventListener("dragleave", () => dropZone.classList.remove("dragover"));
  dropZone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropZone.classList.remove("dragover");
    handleDroppedFiles(e.dataTransfer.files);
  });

  $("btnBatchAssign").addEventListener("click", async () => {
    if (!state.lastBatchMatchedIds.length) {
      showToast("没有命中的文件可归类");
      return;
    }
    const name = $("batchAssignName").value.trim();
    if (!name) {
      showToast("请先填写群名称或好友备注");
      return;
    }
    try {
      const res = await apiPost("/api/assign-group", {
        item_ids: state.lastBatchMatchedIds,
        name,
        type: $("batchAssignType").value,
      });
      applySummary(res.state);
      state.sidebarMode = "source";
      syncMediaTypeSwitch();
      state.activeSourceId = res.source_id;
      state.page = 1;
      renderGroupList();
      await loadItems();
      $("batchMatchModal").classList.add("hidden");
      showToast(`已将 ${res.updated} 项归类到「${name}」`);
    } catch (err) {
      showToast(err.message);
    }
  });

  $("btnBatchSelectOnly").addEventListener("click", () => {
    state.lastBatchMatchedIds.forEach((id) => state.selectedIds.add(id));
    renderMediaGrid();
    updateActionBar();
    $("batchMatchModal").classList.add("hidden");
    showToast(`已勾选 ${state.lastBatchMatchedIds.length} 个命中项`);
  });

  $("btnBatchRecycle").addEventListener("click", async () => {
    if (!state.lastBatchMatchedIds.length) return;
    await performDelete(state.lastBatchMatchedIds, false);
    $("batchMatchModal").classList.add("hidden");
  });

  $("btnBatchPermanent").addEventListener("click", async () => {
    if (!state.lastBatchMatchedIds.length) return;
    await performDelete(state.lastBatchMatchedIds, true);
    $("batchMatchModal").classList.add("hidden");
  });

  // Auto Dedup modal
  const loadDedupAnalysis = async () => {
    const strategy = $("dedupStrategy").value;
    $("dedupSummaryText").textContent = "正在分析重复文件...";
    $("dedupList").innerHTML = "";
    try {
      const res = await apiGet(`/api/duplicates?strategy=${encodeURIComponent(strategy)}&limit=120`);
      state.dedupRedundantIds = res.redundant_ids || [];
      if (res.redundant_count === 0) {
        $("dedupSummaryText").innerHTML = "太棒了！当前目录没有检测到重复的 MD5 副本。";
        $("dedupList").innerHTML = `<div class="empty-hint">未发现重复文件</div>`;
        return;
      }
      $("dedupSummaryText").innerHTML =
        `发现 <strong>${res.group_count}</strong> 组重复（共 ${res.total_items} 项） · 每组保留最优 1 份，可安全清理多余副本 ` +
        `<strong>${res.redundant_count}</strong> 项，预计释放 <strong>${formatBytes(res.redundant_bytes)}</strong>` +
        `${res.group_count > res.preview_groups.length ? `（下方仅预览前 ${res.preview_groups.length} 组，一键清理将覆盖全部 ${res.redundant_count} 项）` : ""}`;

      $("dedupList").innerHTML = res.preview_groups
        .map((g) => {
          const keep = g.keep;
          const removeRows = g.remove
            .map(
              (r) => `
              <div class="dedup-row dedup-row-remove">
                <span class="dedup-path" title="${escapeHtml(r.rel_path)}">
                  <span class="badge" style="background:rgba(239,68,68,0.25);color:#fca5a5;">待删</span>
                  ${escapeHtml(r.month)} · ${escapeHtml(r.quality.toUpperCase())} · ${escapeHtml(r.rel_path)}
                </span>
                <strong style="flex-shrink:0;">${formatBytes(r.total_size)}</strong>
              </div>`
            )
            .join("");
          return `
            <div class="dedup-group-card">
              <img class="dedup-thumb" src="/api/media?id=${encodeURIComponent(keep.id)}&variant=thumb" alt="" loading="lazy" />
              <div class="dedup-rows">
                <div class="dedup-row dedup-row-keep">
                  <span class="dedup-path" title="${escapeHtml(keep.rel_path)}">
                    <span class="badge badge-remark">保留</span>
                    ${escapeHtml(keep.month)} · ${escapeHtml(keep.quality.toUpperCase())} · ${escapeHtml(keep.rel_path)}
                  </span>
                  <strong style="flex-shrink:0;">${formatBytes(keep.total_size)}</strong>
                </div>
                ${removeRows}
              </div>
            </div>
          `;
        })
        .join("");
    } catch (err) {
      $("dedupSummaryText").textContent = `分析失败：${err.message}`;
    }
  };

  $("btnAutoDedup").addEventListener("click", () => {
    $("dedupModal").classList.remove("hidden");
    loadDedupAnalysis();
  });
  $("btnCloseDedup").addEventListener("click", () => $("dedupModal").classList.add("hidden"));
  $("dedupStrategy").addEventListener("change", () => {
    savePrefs({ dedup_strategy: $("dedupStrategy").value });
    loadDedupAnalysis();
  });

  $("btnDedupSelectOnly").addEventListener("click", () => {
    if (!state.dedupRedundantIds.length) return;
    state.dedupRedundantIds.forEach((id) => state.selectedIds.add(id));
    renderMediaGrid();
    updateActionBar();
    $("dedupModal").classList.add("hidden");
    showToast(`已勾选 ${state.dedupRedundantIds.length} 个多余重复副本`);
  });

  $("btnDedupRecycle").addEventListener("click", async () => {
    if (!state.dedupRedundantIds.length) return;
    await performDelete(state.dedupRedundantIds, false);
    await loadDedupAnalysis();
  });

  $("btnDedupPermanent").addEventListener("click", async () => {
    if (!state.dedupRedundantIds.length) return;
    await performDelete(state.dedupRedundantIds, true);
    await loadDedupAnalysis();
  });
}

window.addEventListener("DOMContentLoaded", init);
