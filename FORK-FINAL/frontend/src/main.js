import { api } from "./services/api.js";
import { FORMS, FORM_CHOICES, productStructure } from "./headphone-structure.js";
import { createStructureStage } from "./structure-stage.js";

const SESSION_KEY = "fork-final.active-session";
const MAX_SELECTION = 3;
const EXAMPLE_PRODUCTS = ["sony-wf1000xm5", "b-69c5ae49"];

const SHORT_FLOW = new URLSearchParams(window.location.search).get("flow") !== "classic";
const SHORT_LABELS = {
  commute: "地铁 / 公交通勤", office: "办公 / 学习", exercise: "运动 / 户外", daily: "日常听音",
  any_fit: "都可以，按表现比较", no_in_ear: "拒绝入耳式", no_headphone: "不戴头戴式",
  anc: "主动降噪", comfort: "佩戴舒适", battery: "单次续航", connection: "设备连接",
  awareness: "听见周围环境", sound: "音质", strong_anc: "必须有强降噪", prefer_anc: "降噪是加分项",
  ios: "只连接 iPhone", android: "只连接安卓手机", phone_and_computer: "手机和电脑同时连",
  device_unsure: "暂不确定设备", no_budget: "暂不设上限", no_minimum: "只作参考",
  finish_short: "查看结论",
};

const OPTION_LABELS = {
  ios: "iPhone / iOS",
  android: "安卓手机",
  computer: "电脑 / 笔记本",
  console: "游戏主机",
  player: "专业播放器",
  other: "其他设备",
  unknown: "不确定 / 跳过",
  "3.5mm": "3.5mm 音频孔",
  usb_c: "USB-C 接口",
  lightning: "Lightning 接口",
  in_ear: "入耳式",
  semi_in_ear: "半入耳式",
  open_hook: "开放挂耳式",
  ear_clip: "开放耳夹式",
  over_ear: "头戴包耳式",
  on_ear: "头戴压耳式",
  bone_conduction: "骨传导",
};

const STAGE_ORDER = ["现状", "使用探索", "痛点与取舍", "结论"];

const app = {
  view: "entry",
  session: null,
  selectedQuickCandidates: [],
  showAllCandidates: false,
  isBusy: false,
  lastActionFn: null,
  inspectedProduct: null,
  resumeOnLoad: true,
};

const el = {
  views: {
    entry: document.getElementById("view-entry"),
    branch: document.getElementById("view-branch"),
    workbench: document.getElementById("view-workbench"),
    result: document.getElementById("view-result"),
  },
  navItems: Array.from(document.querySelectorAll("[data-nav-stage]")),
  brandHome: document.getElementById("brandHome"),
  backendStatusBadge: document.getElementById("backendStatusBadge"),
  recordCount: document.getElementById("recordCount"),
  btnRecordDrawer: document.getElementById("btnRecordDrawer"),
  recordDrawer: document.getElementById("recordDrawer"),
  btnCloseDrawer: document.getElementById("btnCloseDrawer"),
  drawerBody: document.getElementById("drawerBody"),

  // Entry
  entryForm: document.getElementById("entryForm"),
  entryInput: document.getElementById("entryInput"),
  entryCatalogNote: document.getElementById("entryCatalogNote"),
  entryDomainNotice: document.getElementById("entryDomainNotice"),
  btnCategoryHeadphone: document.getElementById("btnCategoryHeadphone"),
  btnStartExample: document.getElementById("btnStartExample"),
  btnRetryCatalog: document.getElementById("btnRetryCatalog"),

  // Branch
  btnBackToEntry: document.getElementById("btnBackToEntry"),
  branchNeed: document.getElementById("branchNeed"),
  quickSearchInput: document.getElementById("quickSearchInput"),
  quickSearchDropdown: document.getElementById("quickSearchDropdown"),
  selectedCandidatesList: document.getElementById("selectedCandidatesList"),
  btnStartQuick: document.getElementById("btnStartQuick"),
  btnStartExplore: document.getElementById("btnStartExplore"),

  // Workbench
  curChapterBadge: document.getElementById("curChapterBadge"),
  answeredCountBadge: document.getElementById("answeredCountBadge"),
  poolCountBadge: document.getElementById("poolCountBadge"),
  budgetBadge: document.getElementById("budgetBadge"),
  toggleConservativeSkip: document.getElementById("toggleConservativeSkip"),
  btnStepBack: document.getElementById("btnStepBack"),
  workbenchErrorBanner: document.getElementById("workbenchErrorBanner"),
  workbenchErrorText: document.getElementById("workbenchErrorText"),
  btnRetryAction: document.getElementById("btnRetryAction"),

  candidatesPanelTitle: document.getElementById("candidatesPanelTitle"),
  turnRankReason: document.getElementById("turnRankReason"),
  rankModeTag: document.getElementById("rankModeTag"),
  stageSummaryBanner: document.getElementById("stageSummaryBanner"),
  candidateCardsContainer: document.getElementById("candidateCardsContainer"),
  expandCandidatesWrap: document.getElementById("expandCandidatesWrap"),
  btnToggleAllCandidates: document.getElementById("btnToggleAllCandidates"),

  singleProduct: document.getElementById("singleProduct"),
  candidatePanel: document.getElementById("candidatePanel"),
  candidateSpecsDetails: document.getElementById("candidateSpecsDetails"),
  candidateSpecs: document.getElementById("candidateSpecs"),
  selectionNotice: document.getElementById("selectionNotice"),
  startError: document.getElementById("startError"),
  knowledgePanel: document.getElementById("knowledgePanel"),

  qNodeId: document.getElementById("qNodeId"),
  btnWhyAsk: document.getElementById("btnWhyAsk"),
  qWhyBox: document.getElementById("qWhyBox"),
  btnCustomNote: document.getElementById("btnCustomNote"),
  customNoteBox: document.getElementById("customNoteBox"),
  customNoteInput: document.getElementById("customNoteInput"),
  btnSubmitCustomNote: document.getElementById("btnSubmitCustomNote"),
  qPromptText: document.getElementById("qPromptText"),
  qControlArea: document.getElementById("qControlArea"),

  // Result
  resultContainer: document.getElementById("resultContainer"),

  // Transition
  pageTransition: document.getElementById("pageTransition"),
  opsPhase: document.getElementById("opsPhase"),
  opsTitle: document.getElementById("opsTitle"),
  opsMeta: document.getElementById("opsMeta"),
};

const structure = createStructureStage(document.getElementById("structureStage"));

// View transitions
const VIEW_TITLES = {
  entry: "入口",
  branch: "品类确认",
  workbench: "判断工作台",
  result: "消费结论",
};

let transitionTimer = null;

function setViewImmediate(viewName) {
  const changed = app.view !== viewName;
  if (app.view === "workbench" && viewName !== "workbench") structure.clear();
  app.view = viewName;
  document.documentElement.dataset.state = viewName;
  Object.entries(el.views).forEach(([k, sec]) => {
    const active = k === viewName;
    sec.hidden = !active;
    sec.classList.toggle("is-active", active);
  });
  el.navItems.forEach((item) => {
    const active = item.dataset.navStage === (viewName === "branch" ? "entry" : viewName);
    item.classList.toggle("is-active", active);
    if (active) item.setAttribute("aria-current", "step");
    else item.removeAttribute("aria-current");
  });
  if (changed) window.scrollTo(0, 0);
}

function transitionTo(viewName, afterFn) {
  const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (!el.pageTransition || reduced) {
    setViewImmediate(viewName);
    if (typeof afterFn === "function") afterFn();
    return;
  }

  const fromTitle = VIEW_TITLES[app.view] || "入口";
  const toTitle = VIEW_TITLES[viewName] || "判断";
  const idxMap = { entry: "01", branch: "02", workbench: "03", result: "04" };
  el.opsPhase.textContent = `PHASE ${idxMap[viewName] || "01"}`;
  el.opsTitle.textContent = toTitle;
  el.opsMeta.textContent = `${fromTitle} → ${toTitle}`;

  window.clearTimeout(transitionTimer);
  el.pageTransition.classList.remove("is-active", "is-in", "is-out");
  void el.pageTransition.offsetWidth;
  el.pageTransition.classList.add("is-active", "is-in");

  transitionTimer = window.setTimeout(() => {
    setViewImmediate(viewName);
    if (typeof afterFn === "function") afterFn();
    el.pageTransition.classList.remove("is-in");
    el.pageTransition.classList.add("is-out");
    transitionTimer = window.setTimeout(() => {
      el.pageTransition.classList.remove("is-active", "is-out");
    }, 240);
  }, 220);
}

// --- Initialization & Health Check ---
async function init() {
  bindStaticEvents();
  if (await refreshCatalog()) await restoreSession();
}

async function refreshCatalog() {
  el.btnRetryCatalog.hidden = true;
  el.entryCatalogNote.textContent = "正在连接耳机库…";
  try {
    const health = await api.health();
    if (!health.decision_engine_ready || !Number.isInteger(health.catalog?.total)) throw new Error();
    el.backendStatusBadge.textContent = `耳机库 · ${health.catalog.total} 款`;
    el.backendStatusBadge.className = "status-pill is-ok";
    el.entryCatalogNote.textContent = `耳机库已连接，收录 ${health.catalog.total} 款`;
    return true;
  } catch {
    el.backendStatusBadge.textContent = "耳机库未连接";
    el.backendStatusBadge.className = "status-pill is-err";
    el.entryCatalogNote.textContent = "耳机库暂时连不上";
    el.btnRetryCatalog.hidden = false;
    return false;
  }
}

function bindStaticEvents() {
  el.brandHome.addEventListener("click", () => { if (!app.isBusy) transitionTo("entry"); });
  window.addEventListener("pagehide", (event) => { if (!event.persisted) structure.clear(); });
  el.btnBackToEntry.addEventListener("click", () => transitionTo("entry"));
  el.btnCategoryHeadphone.addEventListener("click", () => openPicker());
  document.getElementById("btnFirstPurchase").addEventListener("click", () => startDecisionSession("explore", [], el.entryDomainNotice));
  el.btnStartExample.addEventListener("click", () => startDecisionSession("quick", EXAMPLE_PRODUCTS, el.entryDomainNotice));
  el.btnRetryCatalog.addEventListener("click", async () => {
    if (await refreshCatalog()) await restoreSession();
  });
  bindDiagramGallery();
  positionQuestionOnMobile();

  el.entryForm.addEventListener("submit", (e) => {
    e.preventDefault();
    if (app.isBusy) return;
    const text = el.entryInput.value.trim();
    el.entryDomainNotice.hidden = true;
    const lower = text.toLowerCase();
    const isNonHeadphone = /(电脑|笔记本|显示器|键盘|鼠标|手机|平板|相机|职业|跳槽)/.test(lower) && !/(耳机|earbud|airpods|buds|sony|bose|自由|降噪|佩戴)/.test(lower);
    if (isNonHeadphone) {
      el.entryDomainNotice.hidden = false;
      el.entryDomainNotice.textContent = "目前支持耳机选购。可以搜索型号，或先体验一组对比。";
      return;
    }
    const need = /想买|想要|通勤|预算|运动|跑步|办公|上课|睡觉|怎么选|推荐/.test(text) || text.length > 45;
    openPicker(null, { need: text, query: need ? "" : text });
  });

  let searchTimer = null;
  let searchVersion = 0;
  el.quickSearchInput.addEventListener("input", () => {
    clearTimeout(searchTimer);
    const version = ++searchVersion;
    const q = el.quickSearchInput.value.trim();
    el.quickSearchDropdown.hidden = true;
    if (!q) return;
    searchTimer = setTimeout(async () => {
      const current = () => version === searchVersion && el.quickSearchInput.value.trim() === q;
      try {
        const res = await api.search(q, 8);
        if (current()) renderSearchDropdown(res.results || []);
      } catch (_) {
        if (current()) renderSearchDropdown([], "型号查询暂时不可用。可以改用需求探索，或返回首页后重试连接。");
      }
    }, 180);
  });

  el.btnStartQuick.addEventListener("click", () => {
    const ids = app.selectedQuickCandidates.map((c) => c.id);
    startDecisionSession("quick", ids);
  });

  el.btnStartExplore.addEventListener("click", () => {
    startDecisionSession("explore", []);
  });

  el.btnStepBack.addEventListener("click", handleStepBack);
  el.btnToggleAllCandidates.addEventListener("click", () => {
    app.showAllCandidates = !app.showAllCandidates;
    if (!app.showAllCandidates && !app.session.workbench_products.slice(0, 3).some((item) => item.product_id === app.inspectedProduct)) {
      app.inspectedProduct = null;
    }
    renderProducts(app.session);
    if (app.showAllCandidates) {
      el.candidateCardsContainer.scrollTop = 0;
      el.candidateCardsContainer.focus({ preventScroll: true });
    }
  });

  el.btnWhyAsk.addEventListener("click", () => {
    el.qWhyBox.hidden = !el.qWhyBox.hidden;
  });

  el.btnCustomNote.addEventListener("click", () => {
    el.customNoteBox.hidden = !el.customNoteBox.hidden;
  });

  el.btnSubmitCustomNote.addEventListener("click", () => {
    const text = el.customNoteInput.value.trim();
    if (!text || !app.session || app.isBusy) return;
    const sessionId = app.session.session_id;
    const requestId = crypto.randomUUID();
    runSessionAction(async () => {
      const response = await api.customNote({ sessionId, text, requestId });
      app.session = response.session;
      el.customNoteInput.value = "";
      el.customNoteBox.hidden = true;
      updateRecordDrawer();
      el.btnCustomNote.focus();
    });
  });

  el.btnRetryAction.addEventListener("click", () => {
    if (typeof app.lastActionFn === "function") {
      el.workbenchErrorBanner.hidden = true;
      app.lastActionFn();
    }
  });

  el.btnRecordDrawer.addEventListener("click", () => {
    updateRecordDrawer();
    if (!el.recordDrawer.open) el.recordDrawer.showModal();
  });
  el.btnCloseDrawer.addEventListener("click", () => el.recordDrawer.close());
  el.recordDrawer.addEventListener("click", (event) => {
    if (event.target === el.recordDrawer) el.recordDrawer.close();
  });
  el.recordDrawer.addEventListener("close", () => el.btnRecordDrawer.focus());
}

function bindDiagramGallery() {
  const gallery = document.getElementById("diagramGallery");
  const picker = document.getElementById("diagramForm");
  const image = document.getElementById("diagramImage");
  const original = document.getElementById("diagramOriginal");
  const error = document.getElementById("diagramError");
  for (const form of Object.values(FORMS)) picker.add(new Option(form.label, form.id));
  picker.value = "in-ear";
  function display() {
    const form = FORMS[picker.value];
    error.hidden = true;
    image.hidden = true;
    original.hidden = true;
    image.alt = `${form.label}结构拆解图`;
    original.href = form.diagram;
    image.src = form.diagram;
  }
  image.addEventListener("load", () => { image.hidden = false; original.hidden = false; });
  image.addEventListener("error", () => { error.hidden = false; });
  picker.addEventListener("change", display);
  document.getElementById("btnBrowseDiagrams").addEventListener("click", () => {
    app.resumeOnLoad = false;
    if (!image.hasAttribute("src") || !error.hidden) display();
    if (!gallery.open) gallery.showModal();
  });
}

function positionQuestionOnMobile() {
  const narrow = matchMedia("(max-width: 700px)");
  const dock = document.getElementById("questionDock");
  const stage = document.getElementById("structureStage");
  const desktopSlot = document.createComment("question dock desktop position");
  dock.before(desktopSlot);
  function position() {
    const focused = dock.contains(document.activeElement) ? document.activeElement : null;
    if (narrow.matches) stage.before(dock);
    else desktopSlot.after(dock);
    focused?.focus({ preventScroll: true });
  }
  narrow.addEventListener("change", position);
  position();
}

function renderSearchDropdown(items, emptyText = "未找到这个型号。确认拼写，或从需求开始探索。") {
  el.quickSearchDropdown.innerHTML = "";
  if (!items.length) {
    const notice = document.createElement("div");
    notice.className = "search-opt";
    notice.setAttribute("role", "status");
    notice.textContent = emptyText;
    el.quickSearchDropdown.append(notice);
    el.quickSearchDropdown.hidden = false;
    return;
  }
  items.forEach((item) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "search-opt";
    const poolText = item.pool === "candidate" ? "" : " [待核实]";
    btn.innerHTML = `<span><strong>${escapeHtml(item.name)}</strong>${poolText}</span><span>${escapeHtml(priceText(item))}</span>`;
    btn.addEventListener("click", () => {
      if (!app.selectedQuickCandidates.some((c) => c.id === item.id)) {
        if (app.selectedQuickCandidates.length >= MAX_SELECTION) {
          el.selectionNotice.textContent = "已选满三款。移除一款后可继续添加。";
          return;
        }
        app.selectedQuickCandidates.push(item);
        renderSelectedChips();
      }
      el.quickSearchInput.value = "";
      el.quickSearchDropdown.hidden = true;
    });
    el.quickSearchDropdown.appendChild(btn);
  });
  el.quickSearchDropdown.hidden = false;
}

function renderSelectedChips() {
  el.selectedCandidatesList.innerHTML = "";
  app.selectedQuickCandidates.forEach((c) => {
    const chip = document.createElement("span");
    chip.className = "cand-chip";
    chip.innerHTML = `${escapeHtml(c.name)} <button type="button" aria-label="移除 ${escapeHtml(c.name)}">×</button>`;
    chip.querySelector("button").addEventListener("click", () => {
      app.selectedQuickCandidates = app.selectedQuickCandidates.filter((x) => x.id !== c.id);
      renderSelectedChips();
    });
    el.selectedCandidatesList.appendChild(chip);
  });
  el.btnStartQuick.disabled = app.isBusy || app.selectedQuickCandidates.length === 0;
  el.selectionNotice.textContent = `已选 ${app.selectedQuickCandidates.length} / ${MAX_SELECTION} 款`;
}

// Session state follows the last successful server response.
function storeSession(sessionId) {
  try {
    if (sessionId) sessionStorage.setItem(SESSION_KEY, sessionId);
    else sessionStorage.removeItem(SESSION_KEY);
  } catch { /* The current session remains usable when storage is disabled. */ }
}

async function restoreSession() {
  let sessionId;
  try { sessionId = sessionStorage.getItem(SESSION_KEY); } catch { return; }
  if (!app.resumeOnLoad || !sessionId || app.view !== "entry" || app.session || app.isBusy) return;
  try {
    const data = await api.getSession(sessionId);
    if (app.resumeOnLoad && app.view === "entry" && !app.session && !app.isBusy) acceptSession(data);
  } catch (error) {
    if (!app.resumeOnLoad) return;
    if (error.status === 404) storeSession(null);
    el.entryDomainNotice.textContent = error.status === 404 ? "上次判断已结束，请重新开始。" : "暂时无法恢复上次判断，可以刷新重试。";
    el.entryDomainNotice.hidden = false;
  }
}

function acceptSession(data) {
  const prior = app.session;
  app.session = data;
  if (prior?.session_id !== data.session_id && app.view === "workbench") structure.clear();
  if (!prior || data.session_id !== prior.session_id || data.revision !== prior.revision) {
    app.inspectedProduct = null;
  }
  storeSession(data.session_id);
  updateRecordDrawer();
  const view = data.status === "completed" ? "result" : "workbench";
  const render = () => {
    if (app.session !== data) return;
    if (view === "result") renderResult(data);
    else renderSession(data);
  };
  if (app.view !== view) transitionTo(view, () => {
    render();
    if (view === "workbench") el.qPromptText.focus({ preventScroll: true });
  });
  else render();
}

async function startDecisionSession(mode, userProductIds, errorTarget = el.startError) {
  if (app.isBusy) return;
  app.resumeOnLoad = false;
  app.isBusy = true;
  errorTarget.hidden = true;
  renderSelectedChips();
  el.btnStartExplore.disabled = true;
  el.btnStartExample.disabled = true;
  try {
    const data = await api.startSession({
      mode, userProductIds, conservativeSkip: Boolean(el.toggleConservativeSkip.checked),
      flow: SHORT_FLOW ? "short-1" : "classic",
    });
    app.showAllCandidates = false;
    el.workbenchErrorBanner.hidden = true;
    acceptSession(data);
  } catch (error) {
    errorTarget.textContent = errorTarget === el.entryDomainNotice
      ? "暂时无法开始对比。请重试，或先看耳机结构图。"
      : error.message;
    errorTarget.hidden = false;
  } finally {
    app.isBusy = false;
    el.btnStartExplore.disabled = false;
    el.btnStartExample.disabled = false;
    renderSelectedChips();
  }
}

async function runSessionAction(action) {
  if (app.isBusy) return;
  app.isBusy = true;
  app.lastActionFn = () => runSessionAction(action);
  el.workbenchErrorBanner.hidden = true;
  try {
    await action();
  } catch (error) {
    if (error.code === "REVISION_CONFLICT" && app.session) {
      try {
        acceptSession(await api.getSession(app.session.session_id));
        return;
      } catch (refreshError) { showError(refreshError.message); return; }
    }
    showError(error.message);
  } finally {
    app.isBusy = false;
  }
}

function submitQuestionAnswer(nodeId, answer) {
  if (!app.session) return;
  const { session_id: sessionId, revision } = app.session;
  const idempotencyKey = `${sessionId}:${revision}:${nodeId}`;
  return runSessionAction(async () => acceptSession(await api.answer({ sessionId, nodeId, answer, revision, idempotencyKey })));
}

function submitPairwiseChoice(comparisonId, chosen) {
  if (!app.session) return;
  const { session_id: sessionId, revision } = app.session;
  return runSessionAction(async () => acceptSession(await api.compare({ sessionId, comparisonId, chosen, revision })));
}

function submitConflictAction(conflictId, action, newValue = null) {
  if (!app.session) return;
  const { session_id: sessionId, revision } = app.session;
  return runSessionAction(async () => acceptSession(await api.conflict({ sessionId, conflictId, action, newValue, revision })));
}

function handleStepBack() {
  if (!app.session) return;
  const { session_id: sessionId, revision } = app.session;
  return runSessionAction(async () => acceptSession(await api.back({ sessionId, revision })));
}

function showError(msg) {
  if (app.view === "result") {
    const banner = el.resultContainer.querySelector("[data-result-error]");
    banner.querySelector("span").textContent = msg;
    banner.hidden = false;
    return;
  }
  el.workbenchErrorText.textContent = msg;
  el.workbenchErrorBanner.hidden = false;
}

// --- Render Workbench ---
function renderSession(data) {
  if (!data) return;
  const short = data.flow === "short-1";
  el.curChapterBadge.textContent = short ? "快速判断" : data.chapter || "00";
  document.querySelector(".stage-overview-bar").hidden = short;
  el.toggleConservativeSkip.closest("label").hidden = short;
  el.answeredCountBadge.textContent = String(data.progress?.answered || 0);

  const counts = data.candidate_counts || {};
  el.poolCountBadge.textContent = `合格 ${counts.eligible ?? 0} / 待核实 ${counts.pending ?? 0} / 已排除 ${counts.excluded ?? 0}`;
  el.budgetBadge.textContent = data.budget?.max ? `预算 ≤ ¥${data.budget.max}` : data.history?.some((event) => event.answer === "no_budget") ? "预算不限" : "预算待确认";
  el.btnStepBack.disabled = !(data.history || []).some((entry) => entry.type !== "note");

  // Stage overview cards
  const curStageIdx = STAGE_ORDER.indexOf(data.stage);
  document.querySelectorAll("[data-overview-stage]").forEach((card) => {
    const st = card.dataset.overviewStage;
    const idx = STAGE_ORDER.indexOf(st);
    card.classList.toggle("is-current", idx === curStageIdx);
    card.classList.toggle("is-done", idx < curStageIdx);
    const labelEl = document.getElementById(`ov-status-${st}`);
    if (labelEl) {
      labelEl.textContent = idx < curStageIdx ? "已完成" : idx === curStageIdx ? "进行中" : "待判断";
    }
  });

  // Stage summary banner
  if (data.stage_rank_updated && data.stage_summary?.completed_chapter) {
    el.stageSummaryBanner.hidden = false;
    el.stageSummaryBanner.textContent = `已完成第 ${data.stage_summary.completed_chapter} 章（${data.stage_summary.stage_name}），已按累计需求权重重算阶段榜。`;
  } else {
    el.stageSummaryBanner.hidden = true;
  }

  if (short) {
    el.turnRankReason.textContent = counts.pending ? "待核实的型号不会作为确定推荐。" : "按已确认的要求比较。";
    el.rankModeTag.textContent = "本轮候选";
  } else {
    el.rankModeTag.textContent = data.budget?.max ? "回合局部榜" : "本次选款";
    el.turnRankReason.textContent = data.budget?.max ? (data.turn_rank_reason || "按本回合已确认的条件比较") : "确认预算后开始排名";
  }

  renderProducts(data);
  renderKnowledge(data);
  renderQuestionOrEvent(data);
  updateRecordDrawer();
}

const REASONS = {
  price_unknown: "可购价待核实",
  price_conditional: "优惠价待核实",
  price_expired: "报价已过期",
  strong_anc_unverified: "强降噪待实测",
  no_listening_anc: "无主动听音降噪",
  multipoint_unverified: "手机和电脑双连待核实",
  no_multipoint: "无通用多点连接",
  p0_incomplete: "关键资料待核实",
  form_unknown: "形态待核实",
  interface_unknown: "连接接口待核实",
  battery_single_unknown: "同条件续航待核实",
  manual_excluded: "已移除",
  over_budget: "超出预算",
  excluded_form: "形态不符合要求",
  missing_required_interface: "缺少必需接口",
  below_min_hours: "单次续航不足",
  incompatible: "与主要设备不兼容",
  compat_unknown: "兼容性待核实",
};

const currency = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });
function priceText(item) {
  if (item.display_prices?.length) {
    return item.display_prices.map(({ value, label }) => `¥${currency.format(value)} ${label}`).join(" / ");
  }
  if (item.budget_quote) return `¥${currency.format(item.budget_quote.value)} 核实可购`;
  if (item.ref_price) return `¥${currency.format(item.ref_price)} 参考`;
  const historical = item.price_offers?.find((offer) => offer.verification === "historical");
  return historical ? `¥${currency.format(historical.value)} 历史参考` : "价格待核实";
}
const reasonsText = (codes) => [...new Set((codes || []).map((code) => REASONS[code.split(":")[0]] || code))].join("、");

function specValue(product, key, suffix) {
  const value = product.specs?.[key]?.value;
  return typeof value === "number" ? `${value} ${suffix}` : "待核实";
}

function batteryText(product) {
  const anc = product.specs?.battery_single_anc_on_h?.value;
  return typeof anc === "number" ? `${anc} h（开启降噪）` : specValue(product, "battery_single_h", "h");
}

function ancText(product) {
  const value = product.features?.anc;
  if (value === true) return "支持";
  if (value === false && product.features?.anc_status === "known") return "不支持";
  return "待核实";
}

function safeUrl(value) {
  if (typeof value !== "string" || !value) return "";
  try {
    const url = new URL(value, window.location.origin);
    if (url.origin === window.location.origin || url.protocol === "https:") return url.href;
  } catch { /* Invalid source data has no link. */ }
  return "";
}

function receiptPhoto(item) {
  const src = safeUrl(item.image);
  return src ? `<img class="receipt-photo" src="${escapeHtml(src)}" alt="${escapeHtml(item.name)}">` : "";
}

function openPicker(product, { need = "", query = "" } = {}) {
  if (app.isBusy) return;
  app.resumeOnLoad = false;
  app.selectedQuickCandidates = product ? [{ ...product, id: product.product_id }] : [];
  el.branchNeed.textContent = need;
  el.branchNeed.hidden = !need || need === query;
  el.quickSearchInput.value = query;
  el.quickSearchDropdown.hidden = true;
  el.startError.hidden = true;
  renderSelectedChips();
  transitionTo("branch", () => {
    if (!need || query) el.quickSearchInput.focus();
    else document.getElementById("branchTitle").focus();
    el.quickSearchInput.dispatchEvent(new Event("input"));
  });
}

function renderSingleProduct(product) {
  const specs = [
    productStructure(product).label,
    batteryText(product) !== "待核实" ? `续航 ${batteryText(product)}` : "",
    specValue(product, "weight_g", "g") !== "待核实" ? specValue(product, "weight_g", "g") : "",
    product.state !== "eligible" ? reasonsText(product.reason_codes) : "",
  ].filter(Boolean).join(" · ");
  const source = safeUrl(product.identity_url || product.specs?.battery_single_anc_on_h?.source_url || product.specs?.battery_single_h?.source_url || product.price_offers?.[0]?.url);
  const offers = renderPriceRows(product.display_prices);
  el.singleProduct.innerHTML = `
    <div><p class="workbench-kicker">TARGET / 单品判断</p>
      <h1>${escapeHtml(product.name)} <span>${priceText(product)}</span></h1>
      <p>${escapeHtml(specs)}</p>
      ${offers ? `<details class="product-offers"><summary>查看报价来源与条件</summary>${offers}</details>` : ""}</div>
    <div class="product-heading-actions">
      ${source ? `<a href="${escapeHtml(source)}" target="_blank" rel="noopener">公开资料 ↗</a>` : ""}
      <button type="button" data-pick="replace">↻ 换一个</button><button type="button" data-pick="add">＋ 添加对比</button>
    </div>`;
  el.singleProduct.querySelector('[data-pick="replace"]').addEventListener("click", () => openPicker());
  el.singleProduct.querySelector('[data-pick="add"]').addEventListener("click", () => openPicker(product));
}

function renderProducts(data) {
  const products = data.workbench_products || [];
  const single = data.presentation_mode === "single" && products.length === 1;
  const exploring = !data.selected_product_ids?.length;
  el.singleProduct.hidden = !single;
  el.candidatePanel.hidden = single || data.presentation_mode === "exploded";
  el.candidatePanel.closest(".decision-workspace").dataset.layout =
    el.candidatePanel.hidden ? "structure" : app.showAllCandidates ? "list" : "cards";
  if (single) renderSingleProduct(products[0]);
  if (!el.candidatePanel.hidden) renderCandidateCards(products, data, exploring);

  const inspected = products.find((item) => item.product_id === app.inspectedProduct);
  const displayed = inspected || products.find((item) => item.rank === 1) || products[0];
  const stageKey = `${data.session_id}:${data.revision}`;
  structure.render({
    product: displayed,
    multi: !single && Boolean(displayed),
    inspected: Boolean(inspected),
    exampleForm: FORM_CHOICES[data.form_preference],
    modules: data.answered_highlight?.length ? data.answered_highlight : (data.next_highlight || []),
  }, { reset: stageKey !== renderedStage });
  renderedStage = stageKey;
}

let renderedStage;

function renderCandidateCards(products, data, exploring) {
  const container = el.candidateCardsContainer;
  const expanded = app.showAllCandidates;
  el.candidatesPanelTitle.textContent = expanded ? "候选排名" : exploring ? "当前候选" : "本次比较的耳机";
  const visible = expanded ? products : products.slice(0, 3);
  el.expandCandidatesWrap.hidden = products.length === 0;
  el.btnToggleAllCandidates.textContent = expanded ? "↑ 收起排名" : `查看更多排名${products.length > 3 ? ` · ${products.length} 款` : ""} ↓`;
  el.btnToggleAllCandidates.setAttribute("aria-expanded", String(expanded));
  el.candidateSpecsDetails.hidden = exploring || !expanded || !products.length;
  if (!expanded) el.candidateSpecsDetails.open = false;
  const scroll = container.scrollTop;
  const focused = container.contains(document.activeElement) ? document.activeElement.dataset.pid : null;
  if (expanded) {
    container.tabIndex = 0;
    container.setAttribute("role", "region");
  } else {
    container.removeAttribute("tabindex");
    container.removeAttribute("role");
  }
  container.style.setProperty("--card-columns", String(Math.min(3, Math.max(1, visible.length))));

  if (!visible.length) {
    container.innerHTML = '<p class="comparison-brief">当前条件下暂无合格或待核实的候选。</p>';
    el.candidateSpecs.replaceChildren();
    return;
  }

  const firstRects = new Map([...container.querySelectorAll("[data-pid]")].map((card) => [card.dataset.pid, card.getBoundingClientRect()]));
  const active = app.inspectedProduct || products.find((item) => item.rank === 1)?.product_id || products[0].product_id;
  container.replaceChildren(...visible.map((item) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "comparison-card";
    button.dataset.pid = item.product_id;
    button.dataset.state = item.state;
    button.classList.toggle("is-leader", item.rank === 1);
    button.setAttribute("aria-pressed", String(active === item.product_id));
    const outcome = item.state === "eligible" ? "" : reasonsText(item.reason_codes);
    const rank = item.rank ? String(item.rank).padStart(2, "0") : "—";
    const origin = item.is_user_candidate ? "你选的" : item.is_suggested ? "系统补位" : "";
    button.innerHTML = `
      <span class="candidate-rank" aria-label="${item.rank ? `第 ${item.rank} 名` : "暂无名次"}">${rank}</span>
      <span class="candidate-label"><strong>${escapeHtml(item.name)}</strong><span>${escapeHtml(productStructure(item).label)}</span></span>
      <span class="candidate-meta"><span class="candidate-price">${escapeHtml(priceText(item))}</span>${outcome ? `<span class="candidate-status" title="${escapeHtml(outcome)}">${escapeHtml(outcome)}</span>` : ""}</span>
      ${origin ? `<span class="candidate-origin">${origin}</span>` : ""}`;
    button.addEventListener("click", () => {
      app.inspectedProduct = item.product_id;
      for (const card of container.children) card.setAttribute("aria-pressed", String(card === button));
      structure.render({ product: item, multi: true, inspected: true, modules: data.next_highlight || [] });
    });
    return button;
  }));
  if (expanded) container.scrollTop = scroll;
  if (focused) [...container.children].find((card) => card.dataset.pid === focused)?.focus({ preventScroll: true });
  if (!expanded && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
    for (const card of container.children) {
      const first = firstRects.get(card.dataset.pid);
      if (!first) continue;
      const last = card.getBoundingClientRect();
      const x = first.x - last.x, y = first.y - last.y;
      if (Math.abs(x) + Math.abs(y) > 2) card.animate([{ transform: `translate(${x}px,${y}px)` }, { transform: "none" }], { duration: 230, easing: "ease-out" });
    }
  }
  const rows = [["佩戴形态", (item) => productStructure(item).label], ["主动降噪", ancText], ["单次续航", batteryText], ["重量", (item) => specValue(item, "weight_g", "g")]];
  el.candidateSpecs.innerHTML = el.candidateSpecsDetails.hidden ? "" : `<table aria-label="产品参数对照"><thead><tr><th scope="col">维度</th>
    ${visible.map((item) => `<th scope="col">${escapeHtml(item.name)}</th>`).join("")}</tr></thead><tbody>
    ${rows.map(([label, read]) => `<tr><th scope="row">${label}</th>${visible.map((item) => `<td>${escapeHtml(read(item))}</td>`).join("")}</tr>`).join("")}
    </tbody></table>`;
}

function renderKnowledge(data) {
  const science = document.getElementById("scienceKnowledge");
  const zhihu = document.getElementById("zhihuKnowledge");
  const k = data.knowledge_events?.[0];
  const topics = data.zhihu_topics || [];
  el.knowledgePanel.hidden = !k && !topics.length;
  science.hidden = !k;
  science.innerHTML = k ? `
    <h4>科学依据提示 · ${escapeHtml(k.title)}</h4>
    <p style="margin:4px 0;">${escapeHtml(k.conclusion || k.definition)}</p>
    <details>
      <summary style="cursor:pointer;color:var(--accent-blue);">展开条件与局限说明</summary>
      <p style="margin:6px 0 0;"><strong>适用条件：</strong>${escapeHtml(k.applicable_conditions || "常规使用")}</p>
      <p style="margin:4px 0 0;"><strong>局限性：</strong>${escapeHtml(k.limitations || "以实际佩戴与实测为准")}</p>
    </details>
  ` : "";

  zhihu.hidden = !topics.length;
  if (zhihu.dataset.session !== data.session_id) {
    zhihu.replaceChildren();
    zhihu.dataset.session = data.session_id;
  }
  for (const row of [...zhihu.children]) {
    if (!topics.some((topic) => topic.id === row.dataset.topic)) row.remove();
  }
  for (const topic of topics) {
    if ([...zhihu.children].some((row) => row.dataset.topic === topic.id)) continue;
    const row = document.createElement("details");
    row.dataset.topic = topic.id;
    row.innerHTML = `<summary>知乎怎么说 · ${escapeHtml(topic.label)}</summary><div class="zhihu-content" aria-live="polite"></div>`;
    const content = row.lastElementChild;
    let loaded = false;
    let loading = false;
    row.addEventListener("toggle", async () => {
      if (!row.open || loaded || loading) return;
      loading = true;
      content.textContent = "正在查询知乎…";
      try {
        const response = await api.zhihuTopic(data.session_id, topic.id);
        if (!row.isConnected) return;
        const messages = {
          live: "知乎站内搜索 · 接口摘要",
          cached: "知乎站内搜索 · 缓存摘要",
          empty: "站内搜索暂未找到结果，以下为留档资料。",
          unconfigured: "尚未配置实时搜索，以下为留档资料。",
          rate_limited: "知乎搜索暂时限流，以下为留档资料。",
          unavailable: "知乎搜索暂不可用，以下为留档资料。",
        };
        content.innerHTML = `<p>${escapeHtml(response.guide)}</p>
          <p class="zhihu-status">${escapeHtml(messages[response.status])}</p>
          ${response.results.map(renderZhihuSource).join("")}
          ${response.evidence_note ? `<p class="zhihu-status">资料边界：${escapeHtml(response.evidence_note)}</p>` : ""}
          <p class="zhihu-status">知乎留档 · 按接口摘要整理</p>${renderZhihuSource(response.reference)}
          ${(response.related_references || []).map(renderZhihuSource).join("")}`;
        loaded = true;
      } catch {
        content.textContent = "暂时无法读取知乎内容。可以继续答题，或收起后重新展开。";
      } finally {
        loading = false;
      }
    });
    zhihu.append(row);
  }
}

function renderZhihuSource(source) {
  const url = safeUrl(source.url);
  const title = escapeHtml(source.title);
  return `<article>${url ? `<a href="${escapeHtml(url)}" target="_blank" rel="noopener">${title} ↗</a>` : title}
    <p>${escapeHtml(source.author || "知乎作者")} · ${escapeHtml(source.summary)}</p></article>`;
}

function renderQuestionOrEvent(data) {
  el.qWhyBox.hidden = true;
  el.btnWhyAsk.hidden = false;
  el.qControlArea.innerHTML = "";
  el.qControlArea.dataset.kind = data.next_question?.kind || "";

  // 1. Conflict Event (08.01 / runtime)
  if (data.conflict) {
    const cfl = data.conflict;
    el.qNodeId.textContent = "08.01 · 约束冲突复核";
    el.qPromptText.textContent = cfl.neutral_explanation;
    el.qWhyBox.textContent = `冲突字段：${(cfl.conflicting_fields || []).join("、")}`;

    (cfl.allowed_actions || []).forEach((act) => {
      if (act.action === "relax_budget") {
        const wrap = document.createElement("div");
        wrap.className = "money-row";
        wrap.innerHTML = `
          <input id="relaxBudgetInput" type="number" class="search-input" style="width:140px" placeholder="新预算上限(元)" min="50" />
          <button type="button" class="btn-primary btn-sm">确认调整预算</button>
        `;
        wrap.querySelector("button").addEventListener("click", () => {
          const val = Number(wrap.querySelector("input").value);
          if (val > 0) submitConflictAction(cfl.conflict_id, "relax_budget", val);
        });
        el.qControlArea.appendChild(wrap);
      } else {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn-choice";
        btn.textContent = act.label;
        btn.addEventListener("click", () => submitConflictAction(cfl.conflict_id, act.action));
        el.qControlArea.appendChild(btn);
      }
    });
    return;
  }

  // 2. Pairwise Preference Comparison (09.01)
  if (data.comparison) {
    const pw = data.comparison;
    el.qNodeId.textContent = "09.01 · 中性偏好权衡";
    el.qPromptText.textContent = pw.prompt;
    el.qWhyBox.textContent = "用于在多个均已激活的需求维度间确定相对重要性，不展示品牌或价格暗示。";

    const btnL = document.createElement("button");
    btnL.type = "button";
    btnL.className = "btn-yn";
    btnL.textContent = pw.left.label;
    btnL.addEventListener("click", () => submitPairwiseChoice(pw.comparison_id, pw.left.attribute_id));

    const btnR = document.createElement("button");
    btnR.type = "button";
    btnR.className = "btn-yn";
    btnR.textContent = pw.right.label;
    btnR.addEventListener("click", () => submitPairwiseChoice(pw.comparison_id, pw.right.attribute_id));

    const btnTie = document.createElement("button");
    btnTie.type = "button";
    btnTie.className = "btn-choice";
    btnTie.textContent = "同等重要";
    btnTie.addEventListener("click", () => submitPairwiseChoice(pw.comparison_id, "tie"));

    const btnSkip = document.createElement("button");
    btnSkip.type = "button";
    btnSkip.className = "btn-choice";
    btnSkip.textContent = "跳过此组";
    btnSkip.addEventListener("click", () => submitPairwiseChoice(pw.comparison_id, "skip"));

    el.qControlArea.append(btnL, btnR, btnTie, btnSkip);
    return;
  }

  // 3. Normal 91-Node Question
  const q = data.next_question;
  if (!q) return;

  if (data.flow === "short-1") {
    renderShortQuestion(q, data);
    return;
  }
  el.qNodeId.textContent = `${q.id} · 第${q.chapter}章`;
  el.qPromptText.textContent = q.question;
  el.qWhyBox.textContent = q.notes || `当前问题关联维度：${(q.attributes || []).join("、") || "基础情境确认"}`;

  if (q.kind === "boolean") {
    const btnYes = document.createElement("button");
    btnYes.type = "button";
    btnYes.className = "btn-yn";
    btnYes.textContent = "是 / YES";
    btnYes.addEventListener("click", () => submitQuestionAnswer(q.id, true));

    const btnNo = document.createElement("button");
    btnNo.type = "button";
    btnNo.className = "btn-yn";
    btnNo.textContent = "否 / NO";
    btnNo.addEventListener("click", () => submitQuestionAnswer(q.id, false));

    el.qControlArea.append(btnYes, btnNo);
  } else if (q.kind === "money") {
    const row = document.createElement("div");
    row.className = "money-row";
    [200, 300, 500, 1000, 1500, 2000].forEach((amt) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "btn-choice";
      b.textContent = `¥${amt}`;
      b.addEventListener("click", () => submitQuestionAnswer(q.id, amt));
      row.appendChild(b);
    });
    const inp = document.createElement("input");
    inp.type = "number";
    inp.className = "search-input";
    inp.style.width = "140px";
    inp.placeholder = "自定义金额(元)";
    inp.min = "50";
    const sub = document.createElement("button");
    sub.type = "button";
    sub.className = "btn-primary btn-sm";
    sub.textContent = "确认金额";
    sub.addEventListener("click", () => {
      const v = Number(inp.value);
      if (v > 0) submitQuestionAnswer(q.id, v);
    });
    row.append(inp, sub);
    el.qControlArea.appendChild(row);
  } else if (q.kind === "choice") {
    (q.options || []).forEach((opt) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "btn-choice";
      b.textContent = OPTION_LABELS[opt] || opt;
      b.addEventListener("click", () => submitQuestionAnswer(q.id, opt));
      el.qControlArea.appendChild(b);
    });
  } else if (q.kind === "text") {
    const inp = document.createElement("input");
    inp.type = "text";
    inp.className = "search-input";
    inp.style.flex = "1";
    inp.placeholder = "请输入具体说明（可直接跳过）";
    const sub = document.createElement("button");
    sub.type = "button";
    sub.className = "btn-primary btn-sm";
    sub.textContent = "提交";
    sub.addEventListener("click", () => submitQuestionAnswer(q.id, inp.value.trim() || "unknown"));
    el.qControlArea.append(inp, sub);
  } else if (q.kind === "product_input") {
    const wrap = document.createElement("div");
    wrap.style.width = "100%";
    wrap.innerHTML = `
      <div class="search-box-wrap" style="margin-bottom:8px;">
        <input id="inlineProdSearch" class="search-input" type="text" placeholder="输入型号关键词搜索..." autocomplete="off" />
        <div id="inlineProdDrop" class="search-dropdown" hidden></div>
      </div>
      <div id="inlineProdChips" class="selected-chips" style="margin-bottom:8px;"></div>
      <p id="inlineProdNotice" class="picker-notice" role="status">可选 1–3 款耳机</p>
      <button id="inlineProdSubmit" type="button" class="btn-primary btn-sm">确认候选并继续</button>
    `;
    el.qControlArea.appendChild(wrap);
    const chosen = [];
    const sInp = wrap.querySelector("#inlineProdSearch");
    const drop = wrap.querySelector("#inlineProdDrop");
    const chips = wrap.querySelector("#inlineProdChips");
    const notice = wrap.querySelector("#inlineProdNotice");
    function showChosen() {
      chips.replaceChildren(...chosen.map((item, index) => {
        const chip = document.createElement("span");
        chip.className = "cand-chip";
        chip.innerHTML = `${escapeHtml(item.name)} <button type="button" aria-label="移除 ${escapeHtml(item.name)}">×</button>`;
        chip.lastElementChild.addEventListener("click", () => { chosen.splice(index, 1); showChosen(); });
        return chip;
      }));
      notice.textContent = `已选 ${chosen.length} / ${MAX_SELECTION} 款`;
    }
    sInp.addEventListener("input", async () => {
      const kw = sInp.value.trim();
      if (!kw) { drop.hidden = true; return; }
      const res = await api.search(kw, 6).catch(() => ({ results: [] }));
      if (sInp.value.trim() !== kw || !wrap.isConnected) return;
      drop.innerHTML = "";
      (res.results || []).forEach((it) => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "search-opt";
        b.textContent = `${it.name} (${priceText(it)})`;
        b.addEventListener("click", () => {
          if (!chosen.some((x) => x.id === it.id)) {
            if (chosen.length >= MAX_SELECTION) {
              notice.textContent = "已选满三款。移除一款后可继续添加。";
              return;
            }
            chosen.push(it);
            showChosen();
          }
          sInp.value = "";
          drop.hidden = true;
        });
        drop.appendChild(b);
      });
      drop.hidden = !(res.results || []).length;
    });
    wrap.querySelector("#inlineProdSubmit").addEventListener("click", () => {
      submitQuestionAnswer(q.id, chosen.map((x) => x.id));
    });
  }
}

// --- Render Final Result ---
function renderShortQuestion(q, data) {
  const area = el.qControlArea;
  const step = data.progress.answered + 1;
  el.qNodeId.textContent = q.id === "s.review" ? "最后一步" : `第 ${step} 步`;
  el.qPromptText.textContent = q.question;
  el.qWhyBox.textContent = q.notes || "";
  el.qWhyBox.hidden = !q.notes;
  el.btnWhyAsk.hidden = !q.notes;

  function choice(label, value, primary = false) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = primary ? "btn-primary" : "btn-choice";
    button.textContent = label;
    button.addEventListener("click", () => submitQuestionAnswer(q.id, value));
    return button;
  }
  if (q.id === "s.review") {
    const summary = document.createElement("ul");
    summary.className = "short-review";
    for (const answer of data.history.filter((event) => event.type === "answer")) {
      const item = document.createElement("li");
      item.textContent = answer.node_id === "s.budget" && typeof answer.answer === "number" ?
        `预算 ≤ ¥${currency.format(answer.answer)}` : recordValue(answer.answer);
      summary.append(item);
    }
    area.append(summary);
  }
  if (q.kind === "money") {
    area.append(...[200, 300, 500, 1000, 1500, 2000].map((amount) => choice(`¥${amount}`, amount)));
    const form = document.createElement("form");
    form.className = "money-row";
    form.innerHTML = '<input class="search-input" name="amount" required type="number" min="1" max="1000000" step="0.01" aria-label="自定义预算" placeholder="自定义预算（元）"><button type="submit" class="btn-primary">确认金额</button>';
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      submitQuestionAnswer(q.id, Number(form.elements.amount.value));
    });
    area.append(form, choice(SHORT_LABELS.no_budget, "no_budget"));
    return;
  }
  if (q.kind === "short_battery") {
    const form = document.createElement("form");
    form.className = "money-row";
    form.innerHTML = '<input class="search-input" type="number" name="hours" required min="0.5" max="120" step="0.5" aria-label="至少持续听音小时" placeholder="至少几小时"><select class="search-input" name="anc_mode" aria-label="听音降噪状态"><option value="on">开启主动降噪</option><option value="off">关闭主动降噪</option></select><button type="submit" class="btn-primary">确认时长</button>';
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      submitQuestionAnswer(q.id, { hours: Number(form.elements.hours.value), anc_mode: form.elements.anc_mode.value });
    });
    area.append(form, choice(SHORT_LABELS.no_minimum, "no_minimum"));
    return;
  }
  area.append(...q.options.map((value) => choice(SHORT_LABELS[value], value, q.id === "s.review")));
}

function renderPriceRows(prices = []) {
  if (!prices.length) return "";
  return `<ul class="quote-lines">${prices.map((offer) => {
    const url = safeUrl(offer.url);
    const details = [offer.platform, offer.date, offer.condition].filter(Boolean).join(" · ");
    return `<li><strong>¥${currency.format(offer.value)}</strong> ${escapeHtml(offer.label)}
      <span>${escapeHtml(details)}${url ? ` <a href="${escapeHtml(url)}" target="_blank" rel="noopener">报价原页 ↗</a>` : ""}</span></li>`;
  }).join("")}</ul>`;
}

function renderDecisionDetails(details) {
  if (!details?.cards.length) return "";
  const states = { eligible: "符合已核要求", pending: "待核实", excluded: "已排除" };
  function list(items) {
    return items.map((item) => {
      const url = safeUrl(item.url);
      return `<li>${escapeHtml(item.text)}${url ? ` <a href="${escapeHtml(url)}" target="_blank" rel="noopener">${escapeHtml(item.label || "原始出处")} ↗</a>` : ""}</li>`;
    }).join("");
  }
  return `<section class="short-result" aria-label="选购依据">${details.cards.map((card) => `<article class="receipt-block short-result-card">
    <header><h2>${escapeHtml(card.name)}</h2><span data-state="${card.state}">${states[card.state]}</span></header>
    ${card.prices?.length ? `<div><h3>报价来源</h3>${renderPriceRows(card.prices)}</div>` : ""}
    ${[["适合在哪", card.matches], ["要接受的取舍", card.tradeoffs], ["需要确认", card.checks]].filter(([, items]) => items.length).map(([label, items]) =>
      `<div><h3>${label}</h3><ul>${list(items)}</ul></div>`).join("")}
  </article>`).join("")}</section>`;
}

function renderResult(data) {
  const res = data.result;
  if (!res) return;

  const outcomeLabels = {
    buy: "明确主推荐",
    switch: "推荐切换",
    conditional: "条件性建议",
    no_match: "暂无匹配",
    insufficient_data: "关键资料待核实",
    defer: "建议暂缓购买",
    no_purchase: "建议不购买",
  };
  const primary = res.primary;
  const primaryProduct = data.workbench_products?.find((item) => item.product_id === primary?.product_id) || primary;
  const primaryPhoto = primary ? receiptPhoto(primary) : "";
  const selected = (data.workbench_products || []).filter((item) => item.is_user_candidate);
  const alternatives = res.alternatives || [];
  const pending = res.pending_candidates || [];
  const scope = res.comparison_scope || {};
  const adverse = ["no_match", "no_purchase"].includes(res.outcome);
  const summary = !primary || res.outcome === "buy" ? "" : res.summary;
  const recommendationFacts = primary ? [
    ["报价", priceText(primaryProduct)],
    ["佩戴形态", productStructure(primaryProduct).label],
    ["匹配区间", primary.score_range?.join("–")],
    ["证据覆盖", Number.isFinite(primary.coverage) ? `${Math.round(primary.coverage * 100)}%` : ""],
  ].filter(([, value]) => value) : [];

  el.resultContainer.innerHTML = `
    <div class="error-banner" data-result-error hidden role="alert"><span></span></div>
    <article class="decision-receipt">
      <section class="receipt-cover" aria-labelledby="receiptTitle">
        <div class="receipt-summary">
          <p class="receipt-status${adverse ? " is-adverse" : ""}">${escapeHtml(outcomeLabels[res.outcome] || "判断已完成")}</p>
          <h1 id="receiptTitle">${escapeHtml(primary?.name || res.decision_details?.title || res.summary)}</h1>
          ${summary ? `<p>${escapeHtml(summary)}</p>` : ""}
          ${!primary && res.next_step ? `<p>${escapeHtml(res.next_step)}</p>` : ""}
          <div class="receipt-actions">
            <button id="btnResultBack" class="btn-ghost" type="button">← 改上一步</button>
            <button id="btnResultRestart" class="btn-primary" type="button">开启新的决策</button>
          </div>
        </div>
        ${primary ? `<div class="receipt-recommendation">
          ${primaryPhoto}
          <dl>${recommendationFacts.map(([label, value]) => `<div><dt>${label}</dt><dd>${escapeHtml(value)}</dd></div>`).join("")}</dl>
          ${scope.price_disclaimer ? `<p>${escapeHtml(scope.price_disclaimer)}</p>` : ""}
        </div>` : ""}
      </section>

      ${renderDecisionDetails(res.decision_details)}
      <div class="receipt-details${alternatives.length ? "" : " has-no-alternatives"}">
        ${alternatives.length ? `<section class="receipt-block" aria-labelledby="receiptAlternatives">
          <h2 id="receiptAlternatives">合格备选 <span>${alternatives.length} 款</span></h2>
          <ol class="receipt-ranking"${alternatives.length > 5 ? ' tabindex="0" aria-label="滚动查看其余备选"' : ""}>
            ${alternatives.map((item) => `<li>
              <span class="receipt-rank">${String(item.rank).padStart(2, "0")}</span>
              <div><strong>${escapeHtml(item.name)}</strong><p>${escapeHtml((item.non_selection_reasons || []).join("；"))}</p></div>
              <span class="receipt-price">${escapeHtml(priceText(item))}</span>
            </li>`).join("")}</ol>
        </section>` : ""}
        <div class="receipt-side">
          ${selected.length ? `<section class="receipt-block"><h2>你选的型号</h2><ul class="receipt-selected">
            ${selected.map((item) => `<li><strong>${escapeHtml(item.name)}</strong><span data-state="${item.state}">${item.rank ? `第 ${item.rank} 名` : escapeHtml(reasonsText(item.reason_codes) || "待核实")}</span></li>`).join("")}
          </ul></section>` : ""}
          <section class="receipt-block">
            <h2>评估范围</h2>
            <p>${data.selected_product_ids?.length ? "本次比较" : "全库共"} ${scope.catalog_total ?? 0} 款</p>
            <dl class="receipt-counts">
              <div><dt>合格</dt><dd>${scope.eligible_count ?? 0}</dd></div>
              <div><dt>待核实</dt><dd>${scope.pending_count ?? 0}</dd></div>
              <div><dt>已排除</dt><dd>${scope.excluded_count ?? 0}</dd></div>
            </dl>
            ${pending.length ? `<details><summary>待核实型号</summary><ul class="receipt-pending">
              ${pending.map((item) => `<li><strong>${escapeHtml(item.name)}</strong> <span>${escapeHtml(reasonsText(item.reason_codes))}</span></li>`).join("")}</ul></details>` : ""}
            ${!alternatives.length && primary ? '<p class="receipt-note">当前没有其他合格备选。</p>' : ""}
            ${res.weight_note ? `<p class="receipt-note">${escapeHtml(res.weight_note)}</p>` : ""}
          </section>
        </div>
      </div>
    </article>`;

  const photo = el.resultContainer.querySelector(".receipt-photo");
  if (photo?.complete && !photo.naturalWidth) photo.remove();
  photo?.addEventListener("error", () => photo.remove(), { once: true });
  document.getElementById("btnResultBack").addEventListener("click", handleStepBack);
  document.getElementById("btnResultRestart").addEventListener("click", () => {
    app.session = null;
    storeSession(null);
    updateRecordDrawer();
    openPicker();
  });
}

const RECORD_LABELS = {
  true: "是", false: "否", buy: "购买", tie: "同等重要", skip: "跳过", relax_budget: "调整预算",
  relax_in_ear: "接受入耳式", relax_interface: "放宽接口要求", keep_constraints: "维持条件",
  anc: "主动降噪", sound: "音质", battery: "续航", comfort: "佩戴", connection: "连接", awareness: "环境感知",
  microphone: "通话", latency: "延迟", stability: "稳固性", design: "设计",
};

function recordValue(value) {
  if (Array.isArray(value)) return value.map(recordValue).join("、") || "未选型号";
  if (value && typeof value === "object" && Number.isFinite(value.hours)) {
    return `${value.hours} 小时 · ${value.anc_mode === "on" ? "开启" : "关闭"}主动降噪`;
  }
  if (Object.hasOwn(SHORT_LABELS, value)) return SHORT_LABELS[value];
  if (Object.hasOwn(RECORD_LABELS, value)) return RECORD_LABELS[value];
  return Object.hasOwn(OPTION_LABELS, value) ? OPTION_LABELS[value] : String(value ?? "");
}

function updateRecordDrawer() {
  const history = app.session?.history || [];
  el.recordCount.textContent = String(history.length);
  if (!history.length) {
    el.drawerBody.innerHTML = `<p>${app.session ? "这轮判断还没有记录。" : "尚未开始决策。"}</p>`;
    return;
  }
  const items = history.map((event) => {
    const title = { answer: event.question, compare: `${recordValue(event.a)} / ${recordValue(event.b)}`, conflict: "约束冲突复核", note: "补充说明" }[event.type];
    let answer = event.answer ?? event.choice ?? event.action ?? event.text;
    if (event.type === "answer" && ["01.04", "01.05", "s.budget"].includes(event.node_id) && typeof answer === "number") answer = `¥${currency.format(answer)}`;
    if (event.type === "conflict" && event.new_value != null) answer = `${recordValue(answer)} · ¥${currency.format(event.new_value)}`;
    return `<li><span>${escapeHtml(title)}</span><b>${escapeHtml(recordValue(answer))}</b></li>`;
  }).join("");
  el.drawerBody.innerHTML = `<ol>${items}</ol>`;
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

init();
