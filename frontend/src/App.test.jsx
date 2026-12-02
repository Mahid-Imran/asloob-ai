import { render, screen } from "@testing-library/react";
import {
  MemoryRouter,
  Outlet,
  Route,
  Routes,
  useLocation,
} from "react-router-dom";
import { beforeEach, expect, it, vi } from "vitest";
import { RequireAuth } from "./App";
import { useAuth } from "./context/AuthContext";
vi.mock("./context/AuthContext", () => ({ useAuth: vi.fn() }));

function Destination() {
  const location = useLocation();
  return (
    <p>
      {location.pathname}
      {location.search}
    </p>
  );
}
function Guard({ verified = true }) {
  return (
    <MemoryRouter initialEntries={["/report/private-report"]}>
      <Routes>
        <Route element={<RequireAuth verified={verified} />}>
          <Route path="report/:id" element={<h1>Private report</h1>} />
        </Route>
        <Route path="login" element={<Destination />} />
        <Route path="verify-email" element={<Destination />} />
      </Routes>
    </MemoryRouter>
  );
}
beforeEach(() => useAuth.mockReturnValue({ loading: false, user: null }));
it("redirects guests to login and preserves the requested private route", () => {
  render(<Guard />);
  expect(
    screen.getByText("/login?next=%2Freport%2Fprivate-report"),
  ).toBeInTheDocument();
  expect(screen.queryByText("Private report")).not.toBeInTheDocument();
});
it("gates unverified accounts before a private component can mount", () => {
  useAuth.mockReturnValue({ user: { id: "one", email_verified: false } });
  render(<Guard />);
  expect(screen.getByText("/verify-email")).toBeInTheDocument();
});
it("allows an unverified account into routes explicitly reserved for account settings", () => {
  useAuth.mockReturnValue({ user: { id: "one", email_verified: false } });
  render(<Guard verified={false} />);
  expect(
    screen.getByRole("heading", { name: "Private report" }),
  ).toBeInTheDocument();
});
it("renders private content for a verified account and holds it during session bootstrap", () => {
  useAuth.mockReturnValue({ user: { id: "one", email_verified: true } });
  const view = render(<Guard />);
  expect(
    screen.getByRole("heading", { name: "Private report" }),
  ).toBeInTheDocument();
  view.unmount();
  useAuth.mockReturnValue({ loading: true, user: null });
  render(<Guard />);
  expect(screen.getByRole("status")).toHaveTextContent("Opening your account");
  expect(
    screen.queryByText("/login?next=%2Freport%2Fprivate-report"),
  ).not.toBeInTheDocument();
});
