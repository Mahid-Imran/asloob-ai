import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import DepthSurface from "./DepthSurface";

afterEach(() => vi.unstubAllGlobals());

it("keeps its controls usable without requesting motion when reduced motion is enabled", async () => {
  const frame = vi.fn();
  vi.stubGlobal("requestAnimationFrame", frame);
  vi.stubGlobal("matchMedia", vi.fn(() => ({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() })));
  const click = vi.fn();
  render(<DepthSurface data-testid="surface"><button onClick={click}>Explore report</button></DepthSurface>);
  fireEvent.pointerMove(screen.getByTestId("surface"), { clientX: 20, clientY: 20 });
  await userEvent.click(screen.getByRole("button", { name: "Explore report" }));
  expect(click).toHaveBeenCalledOnce();
  expect(frame).not.toHaveBeenCalled();
});

it("cancels pending decorative work and media subscriptions on unmount", () => {
  const cancel = vi.fn(), remove = vi.fn();
  vi.stubGlobal("requestAnimationFrame", vi.fn(() => 17));
  vi.stubGlobal("cancelAnimationFrame", cancel);
  vi.stubGlobal("matchMedia", vi.fn((query) => ({ matches: !query.includes("reduced-motion"), addEventListener: vi.fn(), removeEventListener: remove })));
  const { unmount } = render(<DepthSurface data-testid="surface">A document</DepthSurface>);
  fireEvent.pointerMove(screen.getByTestId("surface"));
  unmount();
  expect(cancel).toHaveBeenCalledWith(17);
  expect(remove).toHaveBeenCalledTimes(2);
});
