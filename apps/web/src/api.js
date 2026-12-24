const DEFAULT_API_HOST = typeof window === "undefined" ? "127.0.0.1" : window.location.hostname;
const DEFAULT_API_BASE_URL = `http://${DEFAULT_API_HOST}:8000/api/v1`;

export class ApiError extends Error {
  constructor(message, status = 0, code = "network_error") {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

function readCsrfCookie() {
  const entry = document.cookie.split(";").map((part) => part.trim())
    .find((part) => part.startsWith("sp_csrf="));
  return entry ? decodeURIComponent(entry.slice("sp_csrf=".length)) : "";
}

export function createApiClient({
  baseUrl = DEFAULT_API_BASE_URL,
  fetchImpl = globalThis.fetch,
  getCsrfToken = readCsrfCookie,
} = {}) {
  const normalizedBaseUrl = baseUrl.replace(/\/+$/, "");

  async function request(path, { method = "GET", body, csrf = false } = {}) {
    const headers = {};
    const isForm = typeof FormData !== "undefined" && body instanceof FormData;
    if (body !== undefined && !isForm) headers["Content-Type"] = "application/json";
    if (csrf) {
      const token = getCsrfToken();
      if (!token) throw new ApiError("Your session token is missing. Sign in again.", 403, "csrf_failed");
      headers["X-CSRF-Token"] = token;
    }

    let response;
    try {
      response = await fetchImpl(`${normalizedBaseUrl}${path}`, {
        method,
        credentials: "include",
        headers,
        ...(body === undefined ? {} : { body: isForm ? body : JSON.stringify(body) }),
      });
    } catch {
      throw new ApiError("The SupportPilot API could not be reached. Check that it is running.");
    }

    if (response.status === 204) return null;
    let payload;
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }
    if (!response.ok) {
      throw new ApiError(
        payload?.error?.message ?? `Request failed with status ${response.status}.`,
        response.status,
        payload?.error?.code ?? "request_failed",
      );
    }
    return payload;
  }

  return {
    me: () => request("/me"),
    login: (credentials) => request("/auth/login", { method: "POST", body: credentials }),
    signup: (credentials) => request("/auth/signup", { method: "POST", body: credentials }),
    logout: () => request("/auth/logout", { method: "POST", csrf: true }),
    createWorkspace: (workspace) => request("/workspaces", {
      method: "POST", body: workspace, csrf: true,
    }),
    getWorkspace: (workspaceId) => request(`/workspaces/${workspaceId}`),
    updateWorkspace: (workspaceId, changes) => request(`/workspaces/${workspaceId}`, {
      method: "PATCH", body: changes, csrf: true,
    }),
    listDocuments: (workspaceId) => request(`/workspaces/${workspaceId}/documents`),
    workspaceAnalytics: (workspaceId, days = 30) =>
      request(`/workspaces/${workspaceId}/analytics?days=${days}`),
    uploadDocument: (workspaceId, file) => {
      const form = new FormData();
      form.append("file", file);
      return request(`/workspaces/${workspaceId}/documents`, {
        method: "POST", body: form, csrf: true,
      });
    },
    answer: (workspaceId, question) => request(`/workspaces/${workspaceId}/answers`, {
      method: "POST", body: { question }, csrf: true,
    }),
  };
}

export const api = createApiClient({
  baseUrl: globalThis.SupportPilotConfig?.apiBaseUrl
    ?? (typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get("api"))
    ?? (typeof window === "undefined" ? null : window.localStorage.getItem("supportpilot-api-url"))
    ?? DEFAULT_API_BASE_URL,
});
