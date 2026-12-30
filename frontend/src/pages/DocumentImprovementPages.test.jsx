import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { beforeEach, expect, it, vi } from "vitest";
import { api } from "../lib/api";
import { DocumentImprovementPage, DocumentParaphraseHome } from "./DocumentImprovementPages";

vi.mock("../lib/api", () => ({ api: vi.fn() }));
vi.mock("../context/AuthContext", () => ({ useAuth: () => ({ user: { id: "owner" } }) }));
const document = { pages: [{ page_number: 1, segments: [
  { text: "Heading\nUnchanged introduction.\n", highlighted: false },
  { text: "First recommended sentence. Second recommended sentence.", highlighted: true, part_id: 1 },
  { text: "\nUnchanged ending.", highlighted: false },
] }], parts: [{ id: 1, page_number: 1, reasons: ["Repeated wording makes this passage unclear."] }] };
const review = { file_name: "Urdu.pdf", document_available: true, generation_configured: true, jobs: [], document,
  inspection: { status: "completed", reviewed_sentences: 3, error: null }, export_notice: "PDF layout is not preserved.",
  suggestions: [0, 1].map((id) => ({ sentence_id: id, text: "Suggested", eligible: true })) };
const job = { id: "rewrite", status: "completed", document, items: [],
  document_summary: { suggested: 2, processed: 2, updated: 1, retained: 1 } };
beforeEach(() => {
  api.mockReset();
  api.mockImplementation(async (path, options) => {
    if (path.endsWith("/improvements")) return review;
    if (path.endsWith("/rewrites") && options?.method === "POST") return { id: "rewrite" };
    if (path.endsWith("/rewrites/rewrite")) return job;
    if (path.endsWith("/document")) return new Blob(["docx"]);
    if (path === "/api/reports") return { reports: [{ id: "one", file_name: "Urdu.pdf", status: "completed" }] };
    throw new Error(`Unexpected request ${path}`);
  });
});
function mount(path = "/improve/one") {
  return render(<MemoryRouter initialEntries={[path]}><Routes><Route path="/improve/:reportId" element={<DocumentImprovementPage />} /><Route path="/paraphrase" element={<DocumentParaphraseHome />} /><Route path="/report/:reportId" element={<p>Original report</p>} /></Routes></MemoryRouter>);
}
it("starts from plagiarism reports and never generates on page load", async () => {
  mount("/paraphrase");
  expect(await screen.findByRole("link", { name: /Urdu.pdf/ })).toHaveAttribute("href", "/report/one");
  expect(api.mock.calls.every(([, options]) => !options?.method)).toBe(true);
});
it("shows recommended passages within the complete document without sentence controls", async () => {
  mount();
  const paper = await screen.findByLabelText("Document with suggested passages");
  expect(paper).toHaveTextContent("Unchanged introduction.");
  expect(paper).toHaveTextContent("First recommended sentence. Second recommended sentence.");
  expect(paper).toHaveTextContent("Unchanged ending.");
  expect(paper.querySelectorAll("mark")).toHaveLength(1);
  expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
  expect(screen.queryByRole("radio")).not.toBeInTheDocument();
  expect(api.mock.calls.every(([, options]) => !options?.method)).toBe(true);
});
it("one yes handles every suggested part and offers one document download", async () => {
  const createURL = vi.fn(() => "blob:download");
  vi.stubGlobal("URL", class extends URL { static createObjectURL = createURL; static revokeObjectURL = vi.fn(); });
  const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  mount();
  await userEvent.click(await screen.findByRole("button", { name: "Yes, improve my document" }));
  expect(api).toHaveBeenCalledWith("/api/reports/one/rewrites", { method: "POST", json: { whole_document: true } });
  await screen.findByLabelText("Updated document preview");
  expect(screen.queryByRole("radio")).not.toBeInTheDocument();
  expect(screen.getByText(/Some parts could not be confidently rewritten/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Download updated DOCX" }));
  await waitFor(() => expect(createURL).toHaveBeenCalled());
  expect(api).toHaveBeenCalledWith("/api/reports/one/rewrites/rewrite/document", { method: "POST", responseType: "blob" });
  click.mockRestore(); vi.unstubAllGlobals();
});
it("keeps the file unchanged when the user says no", async () => {
  mount();
  await userEvent.click(await screen.findByRole("link", { name: "No, keep it unchanged" }));
  expect(await screen.findByText("Original report")).toBeInTheDocument();
  expect(api.mock.calls.some(([, options]) => options?.method === "POST")).toBe(false);
});
it("supports a whole-document review without triggering a rewrite", async () => {
  api.mockImplementation(async (path) => path.endsWith("/inspection") ? { queued: true } : { ...review, inspection: { status: "not_started" }, suggestions: [] });
  mount();
  await userEvent.click(await screen.findByRole("button", { name: "Review whole document" }));
  expect(api).toHaveBeenCalledWith("/api/reports/one/inspection", { method: "POST" });
  expect(api.mock.calls.some(([path]) => path.endsWith("/rewrites"))).toBe(false);
});
it("does not offer a misleading updated file when every rewrite is uncertain", async () => {
  api.mockImplementation(async (path) => path.endsWith("/improvements") ? review : { ...job, document_summary: { updated: 0, retained: 2 } });
  mount("/improve/one?rewrite=rewrite");
  expect(await screen.findByText("Original wording retained")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Download updated DOCX" })).toBeDisabled();
});
it("shows no-change and missing-source states honestly", async () => {
  api.mockResolvedValue({ ...review, document_available: false, suggestions: [] });
  mount();
  expect(await screen.findByRole("link", { name: /Upload and analyze the PDF again/ })).toHaveAttribute("href", "/checker");
  expect(screen.getByRole("button", { name: "Yes, improve my document" })).toBeDisabled();
  expect(screen.getByText(/No changes recommended/)).toBeInTheDocument();
});
