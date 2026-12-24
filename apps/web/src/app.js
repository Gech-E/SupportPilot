import { api, ApiError } from "./api.js";
import { authView } from "./components/auth-view.js";
import { dashboardView } from "./components/dashboard-view.js";
import { landingView } from "./components/landing-view.js";
import { setupView } from "./components/setup-view.js";
import { createThemeController } from "./theme.js";

const root = document.querySelector("#app");
const theme = createThemeController();
const WORKSPACE_PAGES = new Set(["overview", "answers", "knowledge", "analytics", "settings"]);

function pageFromHash(hash) {
  const page = hash.replace(/^#/, "");
  return WORKSPACE_PAGES.has(page) ? page : "overview";
}

const state = {
  authMode: "landing",
  authError: "",
  user: null,
  workspaces: [],
  workspace: null,
  documents: [],
  messages: [],
  answerPending: false,
  analytics: null,
  analyticsDays: 30,
  activePage: pageFromHash(window.location.hash),
  notice: "",
  setupError: "",
};

function render() {
  if (!state.user && state.authMode === "landing") root.innerHTML = landingView();
  else if (!state.user) root.innerHTML = authView({ mode: state.authMode, error: state.authError });
  else if (!state.workspace) root.innerHTML = setupView({ user: state.user, error: state.setupError });
  else root.innerHTML = dashboardView(state);
  document.documentElement.dataset.brand = state.workspace?.brand_color ?? "sand";
  theme.apply();
  bindEvents();
}

function bindEvents() {
  document.querySelector("#theme-toggle")?.addEventListener("click", () => theme.toggle());
  document.querySelectorAll("[data-action='show-auth'], [data-action='switch-auth']").forEach((button) => {
    button.addEventListener("click", () => {
      state.authMode = button.dataset.mode
        ?? (state.authMode === "login" ? "signup" : "login");
      state.authError = "";
      render();
      document.querySelector("#email")?.focus();
    });
  });
  document.querySelector("#auth-form")?.addEventListener("submit", handleAuth);
  document.querySelector("#workspace-form")?.addEventListener("submit", handleCreateWorkspace);
  document.querySelector("#workspace-select")?.addEventListener("change", (event) => {
    const nextWorkspace = state.workspaces.find((item) => item.id === event.target.value);
    if (nextWorkspace) void selectWorkspace(nextWorkspace);
  });
  document.querySelector("#settings-form")?.addEventListener("submit", handleSaveSettings);
  document.querySelector("#analytics-period")?.addEventListener("change", handleAnalyticsPeriod);
  document.querySelector("#question-form")?.addEventListener("submit", handleQuestion);
  document.querySelector("#question-input")?.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      event.currentTarget.form.requestSubmit();
    }
  });
  document.querySelector("#file-input")?.addEventListener("change", handleFileSelection);
  document.querySelectorAll("[data-prompt]").forEach((button) => {
    button.addEventListener("click", () => {
      const input = document.querySelector("#question-input");
      input.value = button.dataset.prompt ?? "";
      input.focus();
    });
  });
  document.querySelectorAll("[data-action='logout']").forEach((button) => {
    button.addEventListener("click", handleLogout);
  });
  const uploadZone = document.querySelector(".upload-zone");
  uploadZone?.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      document.querySelector("#file-input")?.click();
    }
  });
}

function errorMessage(error) {
  return error instanceof ApiError ? error.message : "Something went wrong. Please try again.";
}

async function handleAuth(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const values = new FormData(form);
  const credentials = {
    email: String(values.get("email") ?? "").trim(),
    password: String(values.get("password") ?? ""),
  };
  const submit = form.querySelector("[type='submit']");
  submit.disabled = true;
  submit.textContent = state.authMode === "signup" ? "Creating account…" : "Signing in…";
  state.authError = "";
  try {
    if (state.authMode === "signup") await api.signup(credentials);
    else await api.login(credentials);
    await loadSession();
  } catch (error) {
    state.authError = errorMessage(error);
    render();
  }
}

async function loadSession() {
  const session = await api.me();
  state.user = session.user;
  state.workspaces = session.workspaces;
  const workspace = state.workspaces.find((item) => item.id === state.workspace?.id)
    ?? state.workspaces[0]
    ?? null;
  if (workspace) {
    await selectWorkspace(workspace, false);
    render();
  }
  else {
    state.workspace = null;
    state.documents = [];
    render();
  }
}

async function selectWorkspace(workspace, shouldRender = true) {
  state.workspace = workspace;
  state.messages = [];
  state.answerPending = false;
  state.analytics = null;
  state.notice = "";
  const results = await Promise.allSettled([
    api.getWorkspace(workspace.id),
    api.listDocuments(workspace.id),
    api.workspaceAnalytics(workspace.id, state.analyticsDays),
  ]);
  if (state.workspace?.id !== workspace.id) return;
  const [details, documents, analytics] = results;
  if (details.status === "fulfilled") state.workspace = details.value;
  else state.notice = errorMessage(details.reason);
  if (documents.status === "fulfilled") state.documents = documents.value;
  else {
    state.documents = [];
    state.notice = errorMessage(documents.reason);
  }
  if (analytics.status === "fulfilled") state.analytics = analytics.value;
  if (shouldRender) render();
}

async function handleAnalyticsPeriod(event) {
  const days = Number(event.currentTarget.value);
  if (!state.workspace || !Number.isInteger(days)) return;
  state.analyticsDays = days;
  state.analytics = null;
  try {
    state.analytics = await api.workspaceAnalytics(state.workspace.id, days);
    state.notice = "";
  } catch (error) {
    state.notice = errorMessage(error);
  }
  render();
}

async function handleSaveSettings(event) {
  event.preventDefault();
  if (!state.workspace) return;
  const form = event.currentTarget;
  const values = new FormData(form);
  const submit = form.querySelector("[type='submit']");
  submit.disabled = true;
  submit.textContent = "Saving…";
  const changes = {
    name: String(values.get("name") ?? "").trim(),
    brand_color: String(values.get("brand_color") ?? "sand"),
    confidence_threshold: Number(values.get("confidence_threshold")),
    allowed_origins: String(values.get("allowed_origins") ?? "")
      .split(/\r?\n/).map((origin) => origin.trim()).filter(Boolean),
  };
  try {
    state.workspace = await api.updateWorkspace(state.workspace.id, changes);
    state.workspaces = state.workspaces.map((item) => item.id === state.workspace.id
      ? { ...item, name: state.workspace.name }
      : item);
    state.notice = "Workspace settings saved.";
  } catch (error) {
    state.notice = errorMessage(error);
  }
  render();
}

async function handleCreateWorkspace(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const submit = form.querySelector("[type='submit']");
  submit.disabled = true;
  submit.textContent = "Creating workspace…";
  state.setupError = "";
  state.activePage = "overview";
  if (window.location.hash !== "#overview") window.location.hash = "#overview";
  try {
    const created = await api.createWorkspace({
      name: String(new FormData(form).get("name") ?? "").trim(),
    });
    state.workspaces = [...state.workspaces, { id: created.id, name: created.name, role: "owner" }];
    await selectWorkspace(state.workspaces[state.workspaces.length - 1]);
    state.notice = "Your workspace is ready. Add a document to get started.";
    render();
  } catch (error) {
    state.setupError = errorMessage(error);
    render();
  }
}

async function handleQuestion(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const input = form.querySelector("#question-input");
  const question = input.value.trim();
  if (!question || !state.workspace) return;
  const send = form.querySelector(".send-button");
  const responseIndex = state.messages.length + 1;
  state.messages.push({ kind: "question", text: question });
  state.messages.push({ kind: "answer", loading: true });
  state.answerPending = true;
  input.value = "";
  send.disabled = true;
  render();
  document.querySelector("#chat-thread")?.lastElementChild?.scrollIntoView({ block: "end" });
  try {
    const result = await api.answer(state.workspace.id, question);
    state.messages[responseIndex] = { kind: "answer", result };
    try {
      state.analytics = await api.workspaceAnalytics(state.workspace.id, state.analyticsDays);
    } catch {
      state.analytics = null;
    }
  } catch (error) {
    state.messages[responseIndex] = { kind: "answer", error: errorMessage(error) };
  }
  state.answerPending = false;
  render();
  document.querySelector("#chat-thread")?.lastElementChild?.scrollIntoView({ behavior: "smooth", block: "end" });
  document.querySelector("#question-input")?.focus();
}

async function handleFileSelection(event) {
  const input = event.currentTarget;
  const file = input.files?.[0];
  input.value = "";
  if (!file || !state.workspace) return;
  if (file.size > 10 * 1024 * 1024) {
    state.notice = "That file is larger than 10 MB. Choose a smaller document.";
    render();
    return;
  }
  state.notice = `Uploading ${file.name}…`;
  render();
  try {
    const uploaded = await api.uploadDocument(state.workspace.id, file);
    state.documents = [uploaded, ...state.documents];
    state.notice = `${uploaded.filename} is uploading and will be ready in a moment.`;
    render();
    void pollDocument(uploaded.id, uploaded.filename, state.workspace.id);
  } catch (error) {
    state.notice = errorMessage(error);
    render();
  }
}

async function pollDocument(documentId, filename, workspaceId) {
  for (let attempt = 0; attempt < 30; attempt += 1) {
    await new Promise((resolve) => window.setTimeout(resolve, 1_500));
    if (state.workspace?.id !== workspaceId) return;
    try {
      const documents = await api.listDocuments(workspaceId);
      const previousStatus = state.documents.find((item) => item.id === documentId)?.status;
      state.documents = documents;
      const document = documents.find((item) => item.id === documentId);
      if (!document || document.status === "indexed") {
        state.notice = `${filename} is indexed and ready for questions.`;
        render();
        return;
      }
      if (document.status === "failed") {
        state.notice = `${filename} could not be indexed. Check the file and try again.`;
        render();
        return;
      }
      if (document.status !== previousStatus) render();
    } catch (error) {
      state.notice = errorMessage(error);
      render();
      return;
    }
  }
  state.notice = `${filename} is still processing. Refresh the knowledge base in a moment.`;
  render();
}

async function handleLogout() {
  try {
    await api.logout();
  } catch {
    // Clear this browser session even if the API is unreachable.
  }
  state.user = null;
  state.workspaces = [];
  state.workspace = null;
  state.documents = [];
  state.messages = [];
  state.authMode = "login";
  state.authError = "";
  render();
}

async function start() {
  window.addEventListener("hashchange", () => {
    state.activePage = pageFromHash(window.location.hash);
    if (state.user && state.workspace) render();
  });
  render();
  try {
    await loadSession();
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 401) {
      state.authError = errorMessage(error);
      render();
    }
  }
}

void start();
