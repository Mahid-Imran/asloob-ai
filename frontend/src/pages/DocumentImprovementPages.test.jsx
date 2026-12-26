import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { beforeEach, expect, it, vi } from "vitest";
import { api } from "../lib/api";
import { DocumentImprovementPage, DocumentParaphraseHome } from "./DocumentImprovementPages";

vi.mock("../lib/api", () => ({ api: vi.fn() }));
vi.mock("../context/AuthContext", () => ({ useAuth: () => ({ user: { id: "owner" } }) }));
const review = { file_name: "Urdu.pdf", document_available: true, generation_configured: true, jobs: [],
  inspection: { status: "completed", reviewed_sentences: 3, error: null },
  notice: "Review citations before changing wording.", export_notice: "PDF layout and images are not preserved.",
  suggestions: [{ sentence_id: 2, page_number: 1, text: "Original third sentence", reason: "Exact match", eligible: true }] };
const job = { id: "rewrite", status: "completed", items: [{ sentence_id: 2, page_number: 1, text: "Original third sentence", status: "ready",
  result: { alternatives: [{ id: 1, text: "Replacement third sentence", status: "needs_review", warnings: ["Review meaning."] }] } }] };
beforeEach(() => {
  api.mockReset();
  api.mockImplementation(async (path, options) => {
    if (path.endsWith("/improvements")) return review;
    if (path.endsWith("/rewrites") && options?.method === "POST") return { id: "rewrite" };
    if (path.endsWith("/rewrites/rewrite")) return job;
    if (path.endsWith("/export")) return new Blob(["docx"]);
    if (path === "/api/reports") return { reports: [{ id: "one", file_name: "Urdu.pdf", status: "completed" }] };
    throw new Error(`Unexpected request ${path}`);
  });
});
function mount(path = "/improve/one") {
  return render(<MemoryRouter initialEntries={[path]}><Routes><Route path="/improve/:reportId" element={<DocumentImprovementPage />} /><Route path="/paraphrase" element={<DocumentParaphraseHome />} /></Routes></MemoryRouter>);
}
it("starts from plagiarism reports and never generates on page load", async () => {
  mount("/paraphrase");
  expect(screen.getByRole("link", { name: /Upload PDF and check/ })).toHaveAttribute("href", "/checker");
  expect(await screen.findByRole("link", { name: /Urdu.pdf/ })).toHaveAttribute("href", "/report/one");
  expect(api.mock.calls.every(([, options]) => !options?.method)).toBe(true);
});
it("proposes the sentences itself and generates only after the user says yes", async () => {
  const createURL = vi.fn(() => "blob:download"), revokeURL = vi.fn();
  vi.stubGlobal("URL", class extends URL { static createObjectURL = createURL; static revokeObjectURL = revokeURL; });
  const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  mount();
  await screen.findByText("Original third sentence");
  expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Yes, paraphrase the suggested parts" })).toBeEnabled();
  expect(api.mock.calls.every(([, options]) => !options?.method)).toBe(true);
  await userEvent.click(screen.getByRole("button", { name: "Yes, paraphrase the suggested parts" }));
  expect(api).toHaveBeenCalledWith("/api/reports/one/rewrites", { method: "POST", json: { sentence_ids: [2] } });
  await screen.findByText("Replacement third sentence");
  const download = screen.getByRole("button", { name: "Approve replacements and download DOCX" });
  expect(screen.getByRole("radio", { name: "Keep original sentence 3" })).toBeChecked();
  expect(download).toBeDisabled();
  await userEvent.click(screen.getByRole("radio", { name: "Use alternative 1 for sentence 3" }));
  await userEvent.click(download);
  await waitFor(() => expect(createURL).toHaveBeenCalled());
  expect(api).toHaveBeenCalledWith("/api/reports/one/rewrites/rewrite/export", { method: "POST", responseType: "blob", json: { approved: true, replacements: [{ sentence_id: 2, alternative_id: 1 }] } });
  expect(screen.getByText(/original plagiarism report still applies/)).toBeInTheDocument();
  click.mockRestore(); vi.unstubAllGlobals();
});
it("requires reupload for reports without retained original text", async () => {
  api.mockResolvedValue({ ...review, document_available: false });
  mount();
  expect(await screen.findByRole("link", { name: /Upload and analyze the PDF again/ })).toHaveAttribute("href", "/checker");
  expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Yes, paraphrase the suggested parts" })).toBeDisabled();
});

it("offers a Local Qwen3 review for existing sources without rewriting anything", async () => {
  api.mockImplementation(async (path, options) => {
    if (path.endsWith('/inspection')) return { queued: true };
    return { ...review, inspection: { status: 'not_started' }, suggestions: [] };
  });
  mount();
  const button = await screen.findByRole('button', { name: 'Review document with Local Qwen3' });
  expect(api.mock.calls.some(([, options]) => options?.method === 'POST')).toBe(false);
  await userEvent.click(button);
  expect(api).toHaveBeenCalledWith('/api/reports/one/inspection', { method: 'POST' });
  expect(api.mock.calls.some(([path]) => path.endsWith('/rewrites'))).toBe(false);
});

it("lets users leave a document unchanged when Local Qwen3 recommends no changes", async () => {
  api.mockResolvedValue({ ...review, suggestions: [] });
  mount();
  expect(await screen.findByText(/Local Qwen3 did not recommend any sentences/)).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'No, keep my document unchanged' })).toHaveAttribute('href', '/report/one');
  expect(screen.getByRole('button', { name: 'Yes, paraphrase the suggested parts' })).toBeDisabled();
});

it('keeps the file unchanged when the user says no without creating a rewrite', async () => {
  mount();
  const no = await screen.findByRole('link', { name: 'No, keep my document unchanged' });
  await userEvent.click(no);
  expect(api.mock.calls.some(([, options]) => options?.method === 'POST')).toBe(false);
});

it('proposes the next group without asking users to select sentences or repeat finished parts', async () => {
  api.mockImplementation(async (path, options) => {
    if (path.endsWith('/improvements')) return { ...review, generated_sentence_ids: [0, 1], suggestions: Array.from({ length: 8 }, (_, id) => ({ sentence_id: id, page_number: 1, text: `Sentence ${id}`, reason: 'Improve clarity', eligible: true })) };
    if (options?.method === 'POST') return { id: 'rewrite' };
    return job;
  });
  mount();
  await screen.findByText(/Further suggestions remaining: 1/);
  expect(screen.queryByRole('checkbox')).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Yes, paraphrase the suggested parts' }));
  expect(api).toHaveBeenCalledWith('/api/reports/one/rewrites', { method: 'POST', json: { sentence_ids: [2, 3, 4, 5, 6] } });
});

it("retries unfinished sentences only and preserves completed alternatives in history", async () => {
  let retried = false;
  api.mockImplementation(async (path, options) => {
    if (path.endsWith('/improvements')) return review;
    if (path.endsWith('/rewrites') && options?.method === 'POST') { retried = true; return { id: 'next' }; }
    if (path.endsWith('/rewrites/next')) return job;
    return { ...job, status: 'failed', error: 'Provider unavailable', items: [
      ...job.items.map((item) => ({ ...item, sentence_id: 0 })),
      { sentence_id: 2, page_number: 1, text: 'Unfinished sentence', status: 'skipped', result: null },
    ] };
  });
  mount('/improve/one?rewrite=failed');
  await userEvent.click(await screen.findByRole('button', { name: 'Retry unfinished sentences (1)' }));
  await waitFor(() => expect(retried).toBe(true));
  expect(api).toHaveBeenCalledWith('/api/reports/one/rewrites', { method: 'POST', json: { sentence_ids: [2] } });
});
