import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  ForgotPasswordPage,
  HomePage,
  LoginPage,
  ResetPasswordPage,
  SignupPage,
  VerifyEmailPage,
  safeNextDestination,
} from "./PublicPages";
import { api } from "../lib/api";
import { useAuth } from "../context/AuthContext";

vi.mock("../lib/api", () => ({ api: vi.fn() }));
vi.mock("../context/AuthContext", () => ({ useAuth: vi.fn() }));

let auth;
function Location() {
  const location = useLocation();
  return (
    <output aria-label="Current route">
      {location.pathname}
      {location.search}
    </output>
  );
}
function view(component, path) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="*" element={component} />
      </Routes>
      <Location />
    </MemoryRouter>,
  );
}
beforeEach(() => {
  vi.clearAllMocks();
  auth = {
    user: null,
    config: { google_enabled: false, development: false },
    plans: [{ id: "free" }, { id: "pro" }],
    setSession: vi.fn(),
    refreshUser: vi.fn().mockResolvedValue(null),
  };
  useAuth.mockImplementation(() => auth);
});

it("lets visitors explore exact and semantic examples without submitting a document", async () => {
  view(<HomePage />, "/home");
  const exact = screen.getByRole("button", { name: "Exact matches" });
  const meaning = screen.getByRole("button", { name: "Meaning insights" });
  expect(exact).toHaveAttribute("aria-pressed", "true");
  expect(screen.getByText("Illustrative report preview")).toBeInTheDocument();
  await userEvent.click(meaning);
  expect(meaning).toHaveAttribute("aria-pressed", "true");
  expect(exact).toHaveAttribute("aria-pressed", "false");
  expect(screen.getByText(/They stay separate from the exact score/)).toBeInTheDocument();
  expect(api).not.toHaveBeenCalled();
  expect(document.querySelector('[lang="ur"][dir="rtl"]')).not.toBeNull();
  await userEvent.click(exact);
  expect(screen.getByText(/This is the main similarity score/)).toBeInTheDocument();
});

describe("React account entry flows", () => {
  it("keeps password mismatches local and never submits unconfirmed credentials", async () => {
    const user = userEvent.setup();
    view(<SignupPage />, "/signup");
    await user.type(screen.getByLabelText("Full name"), "Urdu Writer");
    await user.type(
      screen.getByLabelText("Email address"),
      "writer@example.com",
    );
    await user.type(
      screen.getByLabelText("Password", { exact: true }),
      "SecurePassword123",
    );
    await user.type(
      screen.getByLabelText("Confirm password", { exact: true }),
      "DifferentPassword123",
    );
    await user.click(
      screen.getByRole("button", { name: "Create free account" }),
    );
    expect(screen.getByRole("alert")).toHaveTextContent(
      "passwords do not match",
    );
    expect(api).not.toHaveBeenCalled();
    expect(
      screen.getByRole("button", { name: "Continue with Google" }),
    ).toBeDisabled();
  });

  it("submits a real signup and sends an unverified account to email verification", async () => {
    const user = userEvent.setup();
    const result = {
      user: { id: "writer", email_verified: false },
      csrf_token: "server-token",
      verification_sent: true,
    };
    api.mockResolvedValue(result);
    view(<SignupPage />, "/signup");
    await user.type(screen.getByLabelText("Full name"), "Urdu Writer");
    await user.type(
      screen.getByLabelText("Email address"),
      "writer@example.com",
    );
    await user.type(
      screen.getByLabelText("Password", { exact: true }),
      "SecurePassword123",
    );
    await user.type(
      screen.getByLabelText("Confirm password", { exact: true }),
      "SecurePassword123",
    );
    await user.click(
      screen.getByRole("button", { name: "Create free account" }),
    );
    await waitFor(() =>
      expect(api).toHaveBeenCalledWith("/api/auth/signup", {
        method: "POST",
        json: {
          name: "Urdu Writer",
          email: "writer@example.com",
          password: "SecurePassword123",
        },
      }),
    );
    expect(auth.setSession).toHaveBeenCalledWith(result);
    await waitFor(() => expect(screen.getByLabelText("Current route")).toHaveTextContent(
      "/verify-email",
    ));
  });

  it("restores a safe destination after login", async () => {
    const user = userEvent.setup();
    api.mockResolvedValue({
      user: { id: "writer", email_verified: true },
      csrf_token: "server-token",
    });
    view(<LoginPage />, "/login?next=checker");
    await user.type(
      screen.getByLabelText("Email address"),
      "writer@example.com",
    );
    await user.type(
      screen.getByLabelText("Password", { exact: true }),
      "SecurePassword123",
    );
    await user.click(
      screen.getByRole("button", { name: "Log in", exact: true }),
    );
    await waitFor(() =>
      expect(screen.getByLabelText("Current route")).toHaveTextContent(
        "/checker",
      ),
    );
    for (const value of [
      "https://evil.example",
      "//evil.example",
      "/\\evil.example",
      "javascript:alert(1)",
      "checker?next=https://evil.example",
    ])
      expect(safeNextDestination(value, auth.plans)).toBe("");
    expect(safeNextDestination("checkout?plan=pro", auth.plans)).toBe(
      "/checkout?plan=pro",
    );
    expect(
      safeNextDestination("checkout?plan=pro&redirect=evil", auth.plans),
    ).toBe("");
  });

  it("verifies only on confirmation, refreshes identity, and removes the token from navigation", async () => {
    const user = userEvent.setup();
    api.mockResolvedValue({ verified: true });
    view(<VerifyEmailPage />, "/verify-email?token=one-use-email-token");
    expect(api).not.toHaveBeenCalled();
    await user.click(
      screen.getByRole("button", { name: "Verify email address" }),
    );
    await waitFor(() =>
      expect(api).toHaveBeenCalledWith("/api/auth/verify-email", {
        method: "POST",
        json: { token: "one-use-email-token" },
      }),
    );
    expect(auth.refreshUser).toHaveBeenCalled();
    expect(screen.getByLabelText("Current route")).toHaveTextContent(
      "/verify-email",
    );
    expect(screen.getByLabelText("Current route")).not.toHaveTextContent(
      "token",
    );
    expect(
      screen.getByRole("heading", { name: "Your email is verified." }),
    ).toBeInTheDocument();
  });

  it("clears client session and CSRF after the server resets a password", async () => {
    const user = userEvent.setup();
    api.mockResolvedValue({ message: "Updated" });
    view(<ResetPasswordPage />, "/reset-password?token=one-use-reset-token");
    await user.type(
      screen.getByLabelText("New password", { exact: true }),
      "ReplacementPassword123",
    );
    await user.type(
      screen.getByLabelText("Confirm new password", { exact: true }),
      "ReplacementPassword123",
    );
    await user.click(
      screen.getByRole("button", { name: "Reset password", exact: true }),
    );
    await waitFor(() =>
      expect(auth.setSession).toHaveBeenCalledWith({
        user: null,
        csrf_token: null,
      }),
    );
    expect(api).toHaveBeenCalledWith("/api/auth/reset-password", {
      method: "POST",
      json: {
        token: "one-use-reset-token",
        password: "ReplacementPassword123",
      },
    });
    expect(
      screen.getByRole("heading", { name: "Password updated." }),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Current route")).not.toHaveTextContent(
      "token",
    );
  });

  it("requests password recovery through the real email endpoint and shows its neutral response", async () => {
    const user = userEvent.setup();
    api.mockResolvedValue({
      message: "If an account exists, reset instructions have been sent.",
    });
    view(<ForgotPasswordPage />, "/forgot-password");
    await user.type(
      screen.getByLabelText("Email address"),
      "writer@example.com",
    );
    await user.click(screen.getByRole("button", { name: "Send reset link" }));
    await waitFor(() =>
      expect(api).toHaveBeenCalledWith("/api/auth/forgot-password", {
        method: "POST",
        json: { email: "writer@example.com" },
      }),
    );
    expect(
      screen
        .getByText("If an account exists, reset instructions have been sent.")
        .closest('[role="status"]'),
    ).toBeInTheDocument();
  });

  it("does not restore a session after an abandoned login finishes", async () => {
    const user = userEvent.setup();
    let finish;
    api.mockImplementation(
      () =>
        new Promise((resolve) => {
          finish = resolve;
        }),
    );
    const page = view(<LoginPage />, "/login");
    await user.type(
      screen.getByLabelText("Email address"),
      "writer@example.com",
    );
    await user.type(
      screen.getByLabelText("Password", { exact: true }),
      "SecurePassword123",
    );
    await user.click(
      screen.getByRole("button", { name: "Log in", exact: true }),
    );
    page.unmount();
    finish({
      user: { id: "writer", email_verified: true },
      csrf_token: "old-response-token",
    });
    await Promise.resolve();
    expect(auth.setSession).not.toHaveBeenCalled();
  });
});
