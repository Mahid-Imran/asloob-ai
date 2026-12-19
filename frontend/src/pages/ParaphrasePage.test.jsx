import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { api } from "../lib/api";
import ParaphrasePage from "./ParaphrasePage";

vi.mock("../lib/api", () => ({ api: vi.fn() }));
vi.mock("../context/AuthContext", () => ({ useAuth: () => ({ user: { id: "owner-one" } }) }));
const original = "پاکستان میں آج موسم خوشگوار ہے۔";
const rewritten = "آج پاکستان کا موسم خوشگوار ہے۔";
const config = { configured: true, provider: "Google Gemini", max_words: 80, max_chars: 1000 };
const completed = {
  id: "rewrite-one", status: "completed", created_at: "2026-12-20T00:00:00Z",
  input: { text: original, alternatives: 2, protected_terms: ["پاکستان"] },
  result: { original_text: original, provider: "Google Gemini", retrieval: { vector_count: 1000000 },
    reference_context: [{ text: "<img src=x onerror=alert(1)>", source_url: "javascript:alert(1)" }],
    alternatives: [{ id: 1, text: rewritten, status: "checks_passed", warnings: [], reference_matches: [] },
      { id: 2, text: "یہ ایک مختلف متبادل عبارت ہے۔", status: "needs_review", warnings: ["Numbers or dates changed."],
        reference_matches: [{ source_url: "javascript:alert(1)" }] }] },
};
const copy = vi.fn();

beforeEach(() => {
  api.mockReset(); copy.mockReset(); copy.mockResolvedValue(undefined);
  Object.defineProperty(navigator, "clipboard", { value: { writeText: copy }, configurable: true });
  api.mockImplementation(async (path, options) => {
    if (path === "/api/paraphrasing/config") return config;
    if (path === "/api/paraphrases" && options?.method === "POST") return { id: completed.id, status: "queued" };
    if (path === "/api/paraphrases") return { jobs: [] };
    if (path === "/api/paraphrases/rewrite-one") return options?.method === "DELETE" ? { deleted: true } : completed;
    throw new Error(`Unexpected request: ${path}`);
  });
});
afterEach(() => vi.useRealTimers());
function mount(path = "/paraphrase") { return render(<MemoryRouter initialEntries={[path]}><ParaphrasePage /></MemoryRouter>); }

it("discloses hosted processing and submits the original text and protected terms", async () => {
  mount();
  await waitFor(() => expect(screen.getByRole("button", { name: "Generate alternatives" })).toBeDisabled());
  expect(screen.getByText(/sends your text and up to two short reference excerpts to Google Gemini/)).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Urdu text"), { target: { value: original } });
  fireEvent.change(screen.getByLabelText(/Keep these words/), { target: { value: "پاکستان" } });
  await waitFor(() => expect(screen.getByRole("button", { name: "Generate alternatives" })).toBeEnabled());
  await userEvent.click(screen.getByRole("button", { name: "Generate alternatives" }));
  await screen.findByRole("region", { name: "Paraphrasing results" });
  expect(api).toHaveBeenCalledWith("/api/paraphrases", { method: "POST", json: { text: original, alternatives: 2, protected_terms: ["پاکستان"] } });
  expect(screen.getByLabelText("Urdu text")).toHaveValue(original);
  expect(screen.getByText(/1,000,000 reference embeddings searched/)).toBeInTheDocument();
});

it("selects and copies an alternative while retaining the original and review warnings", async () => {
  mount("/paraphrase?job=rewrite-one");
  await screen.findByRole("region", { name: "Paraphrasing results" });
  expect(screen.getByText("Review suggested")).toBeInTheDocument();
  expect(screen.getByText("Numbers or dates changed.")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Select alternative 1" }));
  expect(screen.getByLabelText("Your selected wording")).toHaveValue(rewritten);
  await userEvent.click(screen.getByRole("button", { name: "Copy alternative 1" }));
  expect(copy).toHaveBeenCalledWith(rewritten);
  expect(screen.getByLabelText("Urdu text")).toHaveValue(original);
  expect(document.querySelector('a[href^="javascript:"]')).toBeNull();
  await userEvent.click(screen.getByText("Reference context used (1)"));
  expect(screen.getByText("<img src=x onerror=alert(1)>")).toBeInTheDocument();
  expect(document.querySelector("img")).toBeNull();
});

it("does not allow generation when the provider is unconfigured", async () => {
  api.mockImplementation(async (path) => path === "/api/paraphrasing/config" ? { ...config, configured: false } : { jobs: [] });
  mount();
  await screen.findByText(/Google Gemini is not connected yet/);
  fireEvent.change(screen.getByLabelText("Urdu text"), { target: { value: original } });
  expect(screen.getByRole("button", { name: "Generate alternatives" })).toBeDisabled();
  expect(api.mock.calls.some(([, options]) => options?.method === "POST")).toBe(false);
});

it("requires confirmation to remove a saved rewrite", async () => {
  let removed = false;
  api.mockImplementation(async (path, options) => {
    if (path === "/api/paraphrasing/config") return config;
    if (path === "/api/paraphrases") return { jobs: removed ? [] : [completed] };
    if (options?.method === "DELETE") { removed = true; return { deleted: true }; }
    return completed;
  });
  mount();
  await userEvent.click(await screen.findByRole("button", { name: "Delete saved rewrite" }));
  expect(api.mock.calls.some(([, options]) => options?.method === "DELETE")).toBe(false);
  const confirmation = screen.getByRole("group", { name: "Confirm rewrite deletion" });
  await userEvent.click(within(confirmation).getByRole("button", { name: "Delete rewrite" }));
  expect(api).toHaveBeenCalledWith("/api/paraphrases/rewrite-one", { method: "DELETE" });
  await waitFor(() => expect(screen.queryByRole("button", { name: "Delete saved rewrite" })).not.toBeInTheDocument());
});

it("polls a queued job until a result is ready", async () => {
  vi.useFakeTimers();
  let requests = 0;
  api.mockImplementation(async (path) => {
    if (path === "/api/paraphrasing/config") return config;
    if (path === "/api/paraphrases") return { jobs: [] };
    return ++requests === 1 ? { ...completed, status: "queued", result: null } : completed;
  });
  await act(async () => { mount("/paraphrase?job=rewrite-one"); });
  expect(screen.getByText("Your rewrite is in the queue")).toBeInTheDocument();
  await act(async () => { await vi.advanceTimersByTimeAsync(1500); });
  expect(screen.getByRole("region", { name: "Paraphrasing results" })).toBeInTheDocument();
  expect(requests).toBe(2);
});

it("refresh retries a failed job-status request", async () => {
  let requests = 0;
  api.mockImplementation(async (path) => {
    if (path === "/api/paraphrasing/config") return config;
    if (path === "/api/paraphrases") return { jobs: [] };
    if (++requests === 1) throw new Error("Connection interrupted");
    return completed;
  });
  mount("/paraphrase?job=rewrite-one");
  await screen.findByText("Connection interrupted");
  await userEvent.click(screen.getByRole("button", { name: "Refresh" }));
  await screen.findByRole("region", { name: "Paraphrasing results" });
  expect(requests).toBe(2);
});
