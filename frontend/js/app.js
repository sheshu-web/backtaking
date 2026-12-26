import { analyzeApp, checkHealth, exportBlueprintZip, slugifyAppName } from "./api.js";
import { copyText } from "./clipboard.js";
import { SAMPLE_PRESETS } from "./presets.js";
import {
  renderApiTab,
  renderDatabaseTab,
  renderExportTab,
  renderOverviewTab,
  renderPromptTab,
  renderStackTab,
  renderStepsTab,
  renderTreeTab,
} from "./render.js";

const STORAGE_KEY_PREFIX = "deconstruct:steps:";

const state = {
  mode: "url",
  activeTab: "overview",
  blueprint: null,
  checkedSteps: new Set(),
  geminiConfigured: null,
  isLoading: false,
  abortController: null,
  stageTimers: [],
  elapsedTimer: null,
  lastRequest: null,
};

const dom = {
  brandHome: document.getElementById("brandHome"),
  togglePresetsBtn: document.getElementById("togglePresetsBtn"),
  presetStrip: document.getElementById("presetStrip"),
  presetList: document.getElementById("presetList"),
  apiStatusPill: document.getElementById("apiStatusPill"),
  apiStatusDot: document.getElementById("apiStatusDot"),
  apiStatusText: document.getElementById("apiStatusText"),
  keyNoticeBanner: document.getElementById("keyNoticeBanner"),

  analyzeForm: document.getElementById("analyzeForm"),
  modeUrlBtn: document.getElementById("modeUrlBtn"),
  modeTextBtn: document.getElementById("modeTextBtn"),
  urlFieldWrap: document.getElementById("urlFieldWrap"),
  textFieldWrap: document.getElementById("textFieldWrap"),
  urlInput: document.getElementById("urlInput"),
  textInput: document.getElementById("textInput"),
  inputHint: document.getElementById("inputHint"),
  clearInputBtn: document.getElementById("clearInputBtn"),
  analyzeBtn: document.getElementById("analyzeBtn"),
  analyzeBtnLabel: document.getElementById("analyzeBtnLabel"),

  emptyState: document.getElementById("emptyState"),
  loadingState: document.getElementById("loadingState"),
  elapsedTimer: document.getElementById("elapsedTimer"),
  pipelineSteps: document.getElementById("pipelineSteps"),
  stageLabel0: document.getElementById("stageLabel0"),
  loadingTarget: document.getElementById("loadingTarget"),

  errorState: document.getElementById("errorState"),
  errorCode: document.getElementById("errorCode"),
  errorTitle: document.getElementById("errorTitle"),
  errorMessage: document.getElementById("errorMessage"),
  switchModeOnErrorBtn: document.getElementById("switchModeOnErrorBtn"),
  retryBtn: document.getElementById("retryBtn"),

  resultsPanel: document.getElementById("resultsPanel"),
  resultSourceTag: document.getElementById("resultSourceTag"),
  resultModelTag: document.getElementById("resultModelTag"),
  resultAppName: document.getElementById("resultAppName"),
  resultSummary: document.getElementById("resultSummary"),
  resultStats: document.getElementById("resultStats"),
  copyJsonBtn: document.getElementById("copyJsonBtn"),
  headerExportZipBtn: document.getElementById("headerExportZipBtn"),

  tabButtons: Array.from(document.querySelectorAll(".tab-btn")),
  tabPanels: {
    overview: document.getElementById("tab-overview"),
    stack: document.getElementById("tab-stack"),
    tree: document.getElementById("tab-tree"),
    database: document.getElementById("tab-database"),
    api: document.getElementById("tab-api"),
    steps: document.getElementById("tab-steps"),
    prompt: document.getElementById("tab-prompt"),
    export: document.getElementById("tab-export"),
  },
};

function getCheckedStorageKey(blueprint) {
  return `${STORAGE_KEY_PREFIX}${slugifyAppName(blueprint?.app_name)}`;
}

function loadCheckedSteps(blueprint) {
  try {
    const raw = window.localStorage.getItem(getCheckedStorageKey(blueprint));
    if (!raw) return new Set();
    const arr = JSON.parse(raw);
    return new Set(Array.isArray(arr) ? arr : []);
  } catch {
    return new Set();
  }
}

function saveCheckedSteps(blueprint, set) {
  try {
    window.localStorage.setItem(getCheckedStorageKey(blueprint), JSON.stringify(Array.from(set)));
  } catch {
    // Ignore storage quota errors
  }
}

function showView(viewName) {
  dom.emptyState.classList.toggle("is-hidden", viewName !== "empty");
  dom.loadingState.classList.toggle("is-hidden", viewName !== "loading");
  dom.errorState.classList.toggle("is-hidden", viewName !== "error");
  dom.resultsPanel.classList.toggle("is-hidden", viewName !== "results");
}

function setMode(mode) {
  state.mode = mode === "text" ? "text" : "url";
  const isUrl = state.mode === "url";

  dom.modeUrlBtn.classList.toggle("is-active", isUrl);
  dom.modeUrlBtn.setAttribute("aria-selected", String(isUrl));
  dom.modeTextBtn.classList.toggle("is-active", !isUrl);
  dom.modeTextBtn.setAttribute("aria-selected", String(!isUrl));

  dom.urlFieldWrap.classList.toggle("is-hidden", !isUrl);
  dom.textFieldWrap.classList.toggle("is-hidden", isUrl);

  dom.inputHint.textContent = isUrl
    ? "Extracts visible HTML, title, metadata, and tech clues before generating the blueprint."
    : "Include key user flows, data types, or constraints for sharper feature and stack choices.";

  updateClearVisibility();
}

function activeInputElement() {
  return state.mode === "url" ? dom.urlInput : dom.textInput;
}

function updateClearVisibility() {
  const val = activeInputElement().value.trim();
  dom.clearInputBtn.hidden = val.length === 0;
}

function setActiveTab(tabName) {
  state.activeTab = tabName;
  for (const btn of dom.tabButtons) {
    const active = btn.dataset.tab === tabName;
    btn.classList.toggle("is-active", active);
    btn.setAttribute("aria-selected", String(active));
  }
  for (const [key, panel] of Object.entries(dom.tabPanels)) {
    panel.classList.toggle("is-hidden", key !== tabName);
  }
}

function clearPipelineTimers() {
  for (const id of state.stageTimers) {
    window.clearTimeout(id);
  }
  state.stageTimers = [];
  if (state.elapsedTimer) {
    window.clearInterval(state.elapsedTimer);
    state.elapsedTimer = null;
  }
}

function setPipelineStage(activeIdx) {
  const items = Array.from(dom.pipelineSteps.querySelectorAll(".pipeline-step"));
  items.forEach((item, idx) => {
    const stateLabel = item.querySelector(".step-state");
    item.classList.toggle("is-done", idx < activeIdx);
    item.classList.toggle("is-active", idx === activeIdx);
    if (stateLabel) {
      if (idx < activeIdx) stateLabel.textContent = "Done";
      else if (idx === activeIdx) stateLabel.textContent = "In progress";
      else stateLabel.textContent = "Pending";
    }
  });
}

function startLoadingUI(inputType, value) {
  clearPipelineTimers();
  dom.stageLabel0.textContent = inputType === "url" ? "Fetching page" : "Parsing input";
  dom.loadingTarget.textContent =
    inputType === "url" ? `Target: ${value}` : `Spec: ${value.slice(0, 110)}${value.length > 110 ? "…" : ""}`;

  setPipelineStage(0);
  const start = performance.now();
  dom.elapsedTimer.textContent = "0.0s";
  state.elapsedTimer = window.setInterval(() => {
    const elapsed = (performance.now() - start) / 1000;
    dom.elapsedTimer.textContent = `${elapsed.toFixed(1)}s`;
  }, 100);

  // Advance pipeline stage indicators cleanly while the backend call is active
  const stage1Delay = inputType === "url" ? 1800 : 700;
  const stage2Delay = inputType === "url" ? 4500 : 2800;
  state.stageTimers.push(window.setTimeout(() => setPipelineStage(1), stage1Delay));
  state.stageTimers.push(window.setTimeout(() => setPipelineStage(2), stage2Delay));

  state.isLoading = true;
  dom.analyzeBtn.disabled = true;
  dom.analyzeBtnLabel.textContent = "Analyzing…";
  showView("loading");
}

function stopLoadingUI() {
  clearPipelineTimers();
  state.isLoading = false;
  dom.analyzeBtn.disabled = false;
  dom.analyzeBtnLabel.textContent = "Analyze";
}

function showError({ code, title, message, offerTextSwitch }) {
  dom.errorCode.textContent = code || "ERROR";
  dom.errorTitle.textContent = title || "Unable to analyze application";
  dom.errorMessage.textContent = message || "An unexpected error occurred.";
  dom.switchModeOnErrorBtn.hidden = !offerTextSwitch;
  showView("error");
}

function renderBlueprint(blueprint) {
  state.blueprint = blueprint;
  state.checkedSteps = loadCheckedSteps(blueprint);

  const meta = blueprint.source_meta || {};
  dom.resultSourceTag.textContent =
    meta.input_type === "url" && meta.source_url ? meta.source_url : "text description";
  dom.resultSourceTag.title = meta.source_url || "Plain-text description";
  dom.resultModelTag.textContent = meta.model ? `model: ${meta.model}` : "";

  dom.resultAppName.textContent = blueprint.app_name || "Untitled Blueprint";
  dom.resultSummary.textContent = blueprint.summary || "";

  const featureCount = Array.isArray(blueprint.core_features) ? blueprint.core_features.length : 0;
  const stackCount = Array.isArray(blueprint.free_stack) ? blueprint.free_stack.length : 0;
  const stepCount = Array.isArray(blueprint.build_steps) ? blueprint.build_steps.length : 0;
  const routeCount = Array.isArray(blueprint.api_routes) ? blueprint.api_routes.length : 0;
  const tableCount = Array.isArray(blueprint.database_schema?.tables)
    ? blueprint.database_schema.tables.length
    : 0;
  const difficultyLevel = blueprint.difficulty?.level || "Medium";
  dom.resultStats.textContent =
    `${featureCount} features · ${stackCount} stack layers · ${stepCount} build steps · ` +
    `${tableCount} tables · ${routeCount} API routes · difficulty ${difficultyLevel}`;

  renderOverviewTab(dom.tabPanels.overview, blueprint);
  renderStackTab(dom.tabPanels.stack, blueprint);
  renderTreeTab(dom.tabPanels.tree, blueprint);
  renderDatabaseTab(dom.tabPanels.database, blueprint);
  renderApiTab(dom.tabPanels.api, blueprint);
  renderPromptTab(dom.tabPanels.prompt, blueprint);
  renderStepsTab(dom.tabPanels.steps, blueprint, state.checkedSteps, (stepNum, checked) => {
    if (checked) state.checkedSteps.add(stepNum);
    else state.checkedSteps.delete(stepNum);
    saveCheckedSteps(blueprint, state.checkedSteps);
  });
  renderExportTab(dom.tabPanels.export, blueprint, () => exportBlueprintZip(blueprint));

  setActiveTab("overview");
  showView("results");
}

async function runAnalysis(inputType, rawValue) {
  const value = rawValue.trim();
  if (!value) {
    activeInputElement().focus();
    showError({
      code: "INPUT",
      title: inputType === "url" ? "Enter a URL to analyze" : "Describe your application",
      message:
        inputType === "url"
          ? "Paste a website or app URL (e.g., https://excalidraw.com) or pick one of the sample presets above."
          : "Write a short description of the application you want to backtrack.",
      offerTextSwitch: false,
    });
    return;
  }

  if (state.abortController) {
    state.abortController.abort();
  }
  state.abortController = new AbortController();
  state.lastRequest = { inputType, value };

  startLoadingUI(inputType, value);

  try {
    const blueprint = await analyzeApp({
      inputType,
      value,
      signal: state.abortController.signal,
    });
    stopLoadingUI();
    renderBlueprint(blueprint);
  } catch (err) {
    if (err.name === "AbortError") {
      return;
    }
    stopLoadingUI();
    const offerTextSwitch = inputType === "url" && err.status === 422;
    showError({
      code: err.code || "ERROR",
      title:
        err.status === 503
          ? "Gemini API key missing"
          : offerTextSwitch
            ? "Could not read target webpage"
            : "Analysis failed",
      message: err.message || "Unexpected error while generating blueprint.",
      offerTextSwitch,
    });
  }
}

function renderPresets() {
  for (const preset of SAMPLE_PRESETS) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "preset-chip";
    btn.innerHTML = "";
    const nameSpan = document.createElement("span");
    nameSpan.textContent = preset.label;
    const tagSpan = document.createElement("span");
    tagSpan.className = "mono";
    tagSpan.textContent = `[${preset.tag}]`;
    btn.append(nameSpan, tagSpan);

    btn.addEventListener("click", () => {
      setMode(preset.mode);
      if (preset.mode === "url") {
        dom.urlInput.value = preset.value;
      } else {
        dom.textInput.value = preset.value;
      }
      updateClearVisibility();
      if (state.geminiConfigured) {
        runAnalysis(preset.mode, preset.value);
      } else {
        activeInputElement().focus();
      }
    });

    dom.presetList.appendChild(btn);
  }
}

async function refreshApiStatus() {
  try {
    const health = await checkHealth();
    state.geminiConfigured = Boolean(health.gemini_configured);
    dom.apiStatusDot.className = `status-dot ${state.geminiConfigured ? "is-ready" : "is-warn"}`;
    dom.apiStatusText.textContent = state.geminiConfigured ? "API ready" : "No API key";
    dom.apiStatusPill.title = state.geminiConfigured
      ? `Connected to FastAPI (${health.model})`
      : "FastAPI running, GEMINI_API_KEY missing in .env";
    dom.keyNoticeBanner.classList.toggle("is-hidden", state.geminiConfigured);
  } catch {
    state.geminiConfigured = false;
    dom.apiStatusDot.className = "status-dot is-error";
    dom.apiStatusText.textContent = "API offline";
    dom.apiStatusPill.title = "Start the FastAPI backend on port 8000";
    dom.keyNoticeBanner.classList.add("is-hidden");
  }
}

function bindEvents() {
  dom.modeUrlBtn.addEventListener("click", () => {
    setMode("url");
    dom.urlInput.focus();
  });
  dom.modeTextBtn.addEventListener("click", () => {
    setMode("text");
    dom.textInput.focus();
  });

  dom.urlInput.addEventListener("input", updateClearVisibility);
  dom.textInput.addEventListener("input", updateClearVisibility);

  dom.clearInputBtn.addEventListener("click", () => {
    activeInputElement().value = "";
    updateClearVisibility();
    activeInputElement().focus();
  });

  dom.analyzeForm.addEventListener("submit", (event) => {
    event.preventDefault();
    runAnalysis(state.mode, activeInputElement().value);
  });

  const handleShortcut = (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
      event.preventDefault();
      runAnalysis(state.mode, activeInputElement().value);
    }
  };
  dom.urlInput.addEventListener("keydown", handleShortcut);
  dom.textInput.addEventListener("keydown", handleShortcut);

  dom.togglePresetsBtn.addEventListener("click", () => {
    const isHidden = dom.presetStrip.classList.toggle("is-hidden");
    dom.togglePresetsBtn.setAttribute("aria-expanded", String(!isHidden));
  });

  dom.brandHome.addEventListener("click", (event) => {
    event.preventDefault();
    if (state.isLoading && state.abortController) {
      state.abortController.abort();
      stopLoadingUI();
    }
    if (state.blueprint) {
      showView("results");
    } else {
      showView("empty");
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  });

  dom.retryBtn.addEventListener("click", () => {
    if (state.lastRequest) {
      runAnalysis(state.lastRequest.inputType, state.lastRequest.value);
    } else {
      runAnalysis(state.mode, activeInputElement().value);
    }
  });

  dom.switchModeOnErrorBtn.addEventListener("click", () => {
    setMode("text");
    if (!dom.textInput.value.trim() && dom.urlInput.value.trim()) {
      dom.textInput.value = `Recreate the core functionality of ${dom.urlInput.value.trim()} as a free open-source web app.`;
    }
    updateClearVisibility();
    dom.textInput.focus();
  });

  for (const btn of dom.tabButtons) {
    btn.addEventListener("click", () => {
      setActiveTab(btn.dataset.tab);
    });
  }

  dom.copyJsonBtn.addEventListener("click", () => {
    if (!state.blueprint) return;
    copyText(JSON.stringify(state.blueprint, null, 2), dom.copyJsonBtn);
  });

  dom.headerExportZipBtn.addEventListener("click", async () => {
    if (!state.blueprint) return;
    dom.headerExportZipBtn.disabled = true;
    const orig = dom.headerExportZipBtn.textContent;
    dom.headerExportZipBtn.textContent = "Exporting…";
    try {
      await exportBlueprintZip(state.blueprint);
    } catch (err) {
      setActiveTab("export");
      showError({
        code: "ZIP",
        title: "Failed to export archive",
        message: err.message || "Could not build the ZIP file.",
        offerTextSwitch: false,
      });
    } finally {
      dom.headerExportZipBtn.disabled = false;
      dom.headerExportZipBtn.textContent = orig;
    }
  });
}

function init() {
  renderPresets();
  bindEvents();
  setMode("url");
  refreshApiStatus();
}

init();
