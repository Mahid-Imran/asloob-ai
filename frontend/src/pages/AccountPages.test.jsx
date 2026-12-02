import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AccountPage, BillingPage, CheckoutPage } from "./AccountPages";
import { api } from "../lib/api";
import { useAuth } from "../context/AuthContext";

vi.mock("../lib/api", () => ({ api: vi.fn() }));
vi.mock("../context/AuthContext", () => ({ useAuth: vi.fn() }));
let auth;
const plans = [
  {
    id: "free",
    name: "Free",
    amount_cents: 0,
    currency: "USD",
    monthly_documents: 5,
    max_file_mb: 25,
    features: ["Private saved reports"],
  },
  {
    id: "pro",
    name: "Pro",
    amount_cents: 1900,
    currency: "USD",
    monthly_documents: 100,
    max_file_mb: 25,
    features: ["Private saved reports"],
  },
];
beforeEach(() => {
  vi.clearAllMocks();
  auth = {
    user: {
      id: "writer",
      name: "<script>bad()</script>",
      email: "writer@example.com",
      email_verified: true,
      plan_id: "free",
      has_password: true,
    },
    plans,
    setSession: vi.fn(),
    logout: vi.fn().mockResolvedValue(undefined),
  };
  useAuth.mockImplementation(() => auth);
});
const view = (component, route = "/account") =>
  render(<MemoryRouter initialEntries={[route]}>{component}</MemoryRouter>);

describe("React account settings and plans", () => {
  it("renders profile text safely and sends only the editable name", async () => {
    const user = userEvent.setup();
    api.mockResolvedValue({ user: { ...auth.user, name: "Writer" } });
    view(<AccountPage />);
    expect(document.querySelector("script")).toBeNull();
    const input = screen.getByLabelText("Full name");
    await user.clear(input);
    await user.type(input, "Writer");
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    await waitFor(() =>
      expect(api).toHaveBeenCalledWith("/api/account/profile", {
        method: "PATCH",
        json: { name: "Writer" },
      }),
    );
    expect(auth.setSession).toHaveBeenCalled();
    expect(screen.getByLabelText("Email address")).toHaveAttribute("readonly");
  });
  it("shows server usage and keeps pending paid requests separate from the active plan", async () => {
    api.mockResolvedValue({
      plan: plans[0],
      usage: {
        used: 2,
        limit: 5,
        remaining: 3,
        period_end: "2027-01-01T00:00:00Z",
      },
      pending_request: { plan_id: "pro" },
    });
    view(<BillingPage />);
    expect(await screen.findByText("3 remaining")).toBeInTheDocument();
    expect(
      screen.getByRole("progressbar", { name: "Monthly document allowance" }),
    ).toHaveAttribute("value", "2");
    expect(screen.getByRole("status")).toHaveTextContent(
      "active plan and allowance stay unchanged",
    );
    expect(auth.setSession).not.toHaveBeenCalled();
  });
  it("persists a paid plan request without changing the active account", async () => {
    const user = userEvent.setup();
    api.mockResolvedValue({
      status: "pending",
      message: "Your request was saved.",
    });
    view(<CheckoutPage />, "/checkout?plan=pro");
    await user.click(screen.getByRole("button", { name: "Save plan request" }));
    await waitFor(() =>
      expect(api).toHaveBeenCalledWith("/api/billing/checkout", {
        method: "POST",
        json: { plan_id: "pro" },
      }),
    );
    expect(screen.getByRole("status")).toHaveTextContent(
      "Your request was saved.",
    );
    expect(auth.setSession).not.toHaveBeenCalled();
    expect(auth.user.plan_id).toBe("free");
    expect(
      screen.queryByRole("button", { name: "Save plan request" }),
    ).not.toBeInTheDocument();
  });

  it("ignores a profile response that arrives after that account leaves the page", async () => {
    const user = userEvent.setup();
    let finish;
    api.mockImplementation(
      () =>
        new Promise((resolve) => {
          finish = resolve;
        }),
    );
    const page = view(<AccountPage />);
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    page.unmount();
    finish({ user: { id: "previous-user", name: "Previous writer" } });
    await Promise.resolve();
    expect(auth.setSession).not.toHaveBeenCalled();
  });
});
