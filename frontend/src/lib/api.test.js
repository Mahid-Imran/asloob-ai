import { beforeEach, describe, expect, it, vi } from "vitest";
import { api, setCSRF } from "./api";

const response = (data, status = 200) => ({
  ok: status < 400,
  status,
  json: async () => data,
});
beforeEach(() => {
  setCSRF(null);
  vi.stubGlobal("fetch", vi.fn());
});

describe("authenticated API transport", () => {
  it("downloads authenticated binary files while preserving JSON errors", async () => {
    setCSRF("download-csrf");
    const blob = new Blob(["docx"], { type: "application/octet-stream" });
    fetch.mockResolvedValueOnce({ ok: true, status: 200, blob: async () => blob });
    await expect(api("/api/reports/one/export", { method: "POST", responseType: "blob", json: { approved: true } })).resolves.toBe(blob);
    expect(fetch.mock.calls[0][1].responseType).toBeUndefined();
    expect(fetch.mock.calls[0][1].headers.get("X-CSRF-Token")).toBe("download-csrf");
    fetch.mockResolvedValueOnce(response({ detail: "Approve replacements first." }, 422));
    await expect(api("/api/reports/one/export", { method: "POST", responseType: "blob" })).rejects.toMatchObject({ status: 422, message: "Approve replacements first." });
  });
  it("bootstraps CSRF for a mutation and always sends same-origin cookies", async () => {
    fetch
      .mockResolvedValueOnce(response({ csrf_token: "fresh-token" }))
      .mockResolvedValueOnce(response({ user: { id: "one" } }));
    await api("/api/auth/login", {
      method: "POST",
      json: { email: "writer@example.com", password: "test password" },
    });
    expect(fetch.mock.calls[0][0]).toBe("/api/auth/csrf");
    const options = fetch.mock.calls[1][1];
    expect(options.credentials).toBe("same-origin");
    expect(options.headers.get("X-CSRF-Token")).toBe("fresh-token");
    expect(options.headers.get("Content-Type")).toBe("application/json");
    expect(JSON.parse(options.body).email).toBe("writer@example.com");
  });
  it("leaves multipart boundaries to the browser", async () => {
    setCSRF("session-csrf");
    fetch.mockResolvedValue(response({ id: "job" }, 202));
    const body = new FormData();
    body.append("file", new File(["%PDF"], "Urdu.pdf"));
    await api("/api/analyses", { method: "POST", body });
    expect(fetch.mock.calls[0][1].body).toBe(body);
    expect(fetch.mock.calls[0][1].headers.has("Content-Type")).toBe(false);
    expect(fetch.mock.calls[0][1].headers.get("X-CSRF-Token")).toBe(
      "session-csrf",
    );
  });
  it("does not attach CSRF to a read and exposes actionable validation errors", async () => {
    fetch.mockResolvedValue(
      response(
        { detail: [{ loc: ["body", "password"], msg: "Too short" }] },
        422,
      ),
    );
    await expect(api("/api/plans")).rejects.toMatchObject({
      status: 422,
      message: "password: Too short",
    });
    expect(fetch.mock.calls[0][1].headers.has("X-CSRF-Token")).toBe(false);
  });
  it("announces an expired private session without treating a wrong password as session expiry", async () => {
    const listener = vi.fn();
    window.addEventListener("asloob:unauthorized", listener);
    fetch.mockResolvedValue(response({ detail: "Sign in to continue." }, 401));
    await expect(api("/api/reports")).rejects.toMatchObject({ status: 401 });
    expect(listener).toHaveBeenCalledTimes(1);
    setCSRF("csrf");
    await expect(
      api("/api/auth/login", { method: "POST", json: {} }),
    ).rejects.toMatchObject({ status: 401 });
    expect(listener).toHaveBeenCalledTimes(1);
    window.removeEventListener("asloob:unauthorized", listener);
  });
  it("clears the cached token after logout/reset so the next account obtains a new token", async () => {
    setCSRF("old-session");
    setCSRF(null);
    fetch
      .mockResolvedValueOnce(response({ csrf_token: "new-session" }))
      .mockResolvedValueOnce(response({ ok: true }));
    await api("/api/auth/signup", { method: "POST", json: {} });
    expect(fetch.mock.calls[1][1].headers.get("X-CSRF-Token")).toBe(
      "new-session",
    );
  });
});
