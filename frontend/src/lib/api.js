let csrfToken = null;
let sessionRevision = 0;
let pendingCSRF = null;

export class ApiError extends Error {
  constructor(message, status, data) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.data = data;
  }
}

export function setCSRF(token) {
  csrfToken = token || null;
  sessionRevision += 1;
  pendingCSRF = null;
}

async function ensureCSRF() {
  if (csrfToken) return csrfToken;
  if (!pendingCSRF) {
    const revision = sessionRevision;
    pendingCSRF = fetch("/api/auth/csrf", {
      credentials: "same-origin",
      cache: "no-store",
    })
      .then(async (response) => {
        const data = await response.json();
        if (!response.ok || !data.csrf_token)
          throw new ApiError(
            "Your secure session could not start. Please refresh and try again.",
            response.status,
            data,
          );
        if (revision === sessionRevision) csrfToken = data.csrf_token;
        return data.csrf_token;
      })
      .finally(() => {
        if (revision === sessionRevision) pendingCSRF = null;
      });
  }
  return pendingCSRF;
}

export async function api(path, options = {}) {
  const method = String(options.method || "GET").toUpperCase();
  const headers = new Headers(options.headers || {});
  const init = {
    ...options,
    method,
    headers,
    credentials: "same-origin",
    cache: "no-store",
  };
  delete init.responseType;
  if (options.json !== undefined) {
    headers.set("Content-Type", "application/json");
    init.body = JSON.stringify(options.json);
    delete init.json;
  }
  if (!["GET", "HEAD", "OPTIONS"].includes(method))
    headers.set("X-CSRF-Token", await ensureCSRF());
  const revision = sessionRevision;
  const response = await fetch(path, init);
  if (response.ok && options.responseType === "blob") return response.blob();
  let data = {};
  if (response.status !== 204) {
    try {
      data = await response.json();
    } catch {
      throw new ApiError(
        "The server returned an unreadable response. Please try again.",
        response.status,
      );
    }
  }
  if (!response.ok) {
    let message =
      typeof data.detail === "string"
        ? data.detail
        : typeof data.message === "string"
          ? data.message
          : "Please check your details and try again.";
    if (Array.isArray(data.detail))
      message = data.detail
        .map((item) => `${item.loc?.at(-1) || "Field"}: ${item.msg}`)
        .join(". ");
    if (
      response.status === 401 &&
      !["/api/auth/login", "/api/auth/me"].includes(path) &&
      revision === sessionRevision
    )
      window.dispatchEvent(new CustomEvent("asloob:unauthorized"));
    throw new ApiError(message, response.status, data);
  }
  if (data.csrf_token && revision === sessionRevision)
    csrfToken = data.csrf_token;
  return data;
}
