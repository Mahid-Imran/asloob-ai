import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../lib/api";
import {
  CheckerPage,
  ReportPage,
  ReportsPage,
  SystemPage,
  exactSimilarity,
  safeSourceURL,
} from "./WorkspacePages";

const auth = vi.hoisted(() => ({
  user: { id: "owner-one", name: "Urdu Writer", email_verified: true },
}));
vi.mock("../lib/api", () => ({ api: vi.fn() }));
vi.mock("../context/AuthContext", () => ({ useAuth: () => auth }));

const billing = {
  plan: { id: "free", name: "Free" },
  usage: {
    used: 1,
    limit: 5,
    remaining: 4,
    period_end: "2027-01-01T00:00:00Z",
  },
};
const summary = {
  total_sentences: 3,
  total_words: 30,
  exact_words: 10,
  exact_sentences: 1,
  semantic_sentences: 1,
  original_sentences: 1,
  overall_plagiarism_percentage: 100,
  exact_plagiarism_percentage: 33.33,
  semantic_plagiarism_percentage: 40,
  original_percentage: 26.67,
  semantic_threshold_percentage: 83,
};
const job = {
  id: "report-one",
  status: "completed",
  file_name: "<script>document.pdf</script>",
  created_at: "2026-12-02T10:00:00Z",
  summary,
  report: {
    summary,
    exact_database_points: 45595328,
    exact_database_collection: "asloob_exact_full",
    semantic_database_vectors: 100000,
    exact_matches: [
      {
        page_number: 1,
        uploaded_sentence: "<img src=x onerror=alert(1)>",
        matched_text: "ایک مثال",
        sources: [
          { url: "javascript:alert(1)" },
          { url: "https://example.com/reference" },
        ],
      },
    ],
    semantic_matches: [
      {
        page_number: 1,
        uploaded_sentence: "یہ ایک الگ خیال ہے",
        matched_text: "معنی کی ایک مثال",
        similarity_percentage: 88.5,
        sources: [],
      },
    ],
    original: [{ page_number: 2, uploaded_sentence: "یہ عبارت غیر مماثل ہے" }],
  },
};
const health = {
  ok: true,
  exact_database: {
    ok: true,
    points: 45595328,
    collection: "asloob_exact_full",
  },
  semantic_database: { ok: true, vector_count: 100000 },
};

function LocationProbe() {
  return <output aria-label="Current route">{useLocation().pathname}</output>;
}
function mount(Component, path = "/reports") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <LocationProbe />
      <Routes>
        <Route
          path="/report/:id"
          element={
            Component === ReportPage ? (
              <ReportPage />
            ) : (
              <div>Report destination</div>
            )
          }
        />
        <Route path="*" element={<Component />} />
      </Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  api.mockReset();
  auth.user = { id: "owner-one", name: "Urdu Writer", email_verified: true };
  api.mockImplementation(async (path) => {
    if (path === "/api/reports") return { reports: [job] };
    if (path === "/api/billing") return billing;
    if (path === "/api/health") return health;
    if (path.startsWith("/api/reports/")) return job;
    if (path === "/api/analyses") return { id: "new-report", status: "queued" };
    throw new Error(`Unexpected request ${path}`);
  });
});

describe("originality report evidence", () => {
  it("never uses a historical combined percentage as the main score", () => {
    expect(
      exactSimilarity({
        exact_plagiarism_percentage: 0,
        overall_plagiarism_percentage: 100,
      }),
    ).toBe(0);
    expect(
      exactSimilarity({
        total_words: 40,
        exact_words: 10,
        overall_plagiarism_percentage: 100,
      }),
    ).toBe(25);
    expect(exactSimilarity({ overall_plagiarism_percentage: 100 })).toBe(0);
    expect(safeSourceURL("javascript:alert(1)")).toBe("");
    expect(safeSourceURL("data:text/html,bad")).toBe("");
    expect(safeSourceURL("https://example.com/source")).toBe(
      "https://example.com/source",
    );
  });

  it("renders separate scores, escaped document text, real coverage, and safe source links", async () => {
    mount(ReportPage, "/report/report-one");
    await screen.findByRole("heading", { name: "Originality report" });
    expect(screen.getAllByText("33.33%")).toHaveLength(2);
    expect(
      screen.getByText("Semantic coverage (separate)"),
    ).toBeInTheDocument();
    expect(screen.getByText("40%")).toBeInTheDocument();
    expect(screen.queryByText("100%")).not.toBeInTheDocument();
    expect(screen.getByText("45,595,328 sentences")).toBeInTheDocument();
    expect(screen.getByText("100,000 embeddings")).toBeInTheDocument();
    expect(
      screen.getByText("<img src=x onerror=alert(1)>"),
    ).toBeInTheDocument();
    expect(document.querySelector("img")).toBeNull();
    expect(
      screen.getByRole("link", { name: "https://example.com/reference" }),
    ).toHaveAttribute("rel", "noopener noreferrer");
    expect(document.querySelector('a[href^="javascript:"]')).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: /Unmatched/ }));
    expect(screen.getByText("یہ عبارت غیر مماثل ہے")).toBeInTheDocument();
    expect(
      screen.queryByText("<img src=x onerror=alert(1)>"),
    ).not.toBeInTheDocument();
  });
});

describe("semantic meaning review", () => {
  it("keeps an unconfirmed candidate visible without labeling it a semantic match", async () => {
    const reviewed = structuredClone(job);
    reviewed.report.semantic_matches = [];
    reviewed.report.original[0].semantic_review = {
      status: "needs_review",
      candidate_text: "Candidate with different meaning",
      source_url: "javascript:alert(1)",
    };
    api.mockResolvedValue(reviewed);
    mount(ReportPage, "/report/report-one");
    await screen.findByText("Review suggested");
    expect(screen.getByText(/equivalent meaning was not confirmed/)).toBeInTheDocument();
    expect(screen.getByText("Candidate with different meaning")).toBeInTheDocument();
    expect(screen.queryByText("Semantic match")).not.toBeInTheDocument();
    expect(document.querySelector('a[href^="javascript:"]')).toBeNull();
  });
});

describe("document upload", () => {
  it("validates a PDF and posts the actual File in FormData before navigating to its job", async () => {
    mount(CheckerPage, "/checker");
    await screen.findByText("Ready to analyze your document");
    const input = screen.getByLabelText("Choose an Urdu PDF");
    fireEvent.change(input, {
      target: {
        files: [new File(["bad"], "notes.txt", { type: "text/plain" })],
      },
    });
    expect(
      screen.getByText("Choose a non-empty PDF no larger than 25 MB."),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Analyze document" }),
    ).toBeDisabled();
    const file = new File(["%PDF-test"], "urdu.pdf", {
      type: "application/pdf",
    });
    fireEvent.change(input, { target: { files: [file] } });
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Analyze document" }),
      ).toBeEnabled(),
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Analyze document" }),
    );
    await screen.findByText("Report destination");
    const call = api.mock.calls.find(([path]) => path === "/api/analyses");
    expect(call[1].method).toBe("POST");
    expect(call[1].body).toBeInstanceOf(FormData);
    expect(call[1].body.get("file").name).toBe("urdu.pdf");
    expect(screen.getByLabelText("Current route")).toHaveTextContent(
      "/report/new-report",
    );
  });

  it("keeps analysis disabled when the real monthly allowance is exhausted", async () => {
    api.mockImplementation(async (path) =>
      path === "/api/billing"
        ? { ...billing, usage: { ...billing.usage, used: 5, remaining: 0 } }
        : health,
    );
    mount(CheckerPage, "/checker");
    await screen.findByText(/You’ve used this month’s allowance/);
    fireEvent.change(screen.getByLabelText("Choose an Urdu PDF"), {
      target: { files: [new File(["%PDF-test"], "urdu.pdf")] },
    });
    expect(
      screen.getByRole("button", { name: "Analyze document" }),
    ).toBeDisabled();
    expect(api.mock.calls.some(([path]) => path === "/api/analyses")).toBe(
      false,
    );
  });
});

describe("report library", () => {
  it("searches reports and confirms deletion through the authenticated API", async () => {
    mount(ReportsPage);
    await screen.findByRole("link", { name: "Open report" });
    await userEvent.type(screen.getByRole("searchbox"), "missing");
    expect(
      screen.getByText("No documents match your search."),
    ).toBeInTheDocument();
    await userEvent.clear(screen.getByRole("searchbox"));
    await userEvent.click(
      screen.getByRole("button", { name: /Delete <script>/ }),
    );
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(
      api.mock.calls.some(([, options]) => options?.method === "DELETE"),
    ).toBe(false);
    await userEvent.click(
      screen.getByRole("button", { name: "Delete report" }),
    );
    await screen.findByText(/Report deleted. Completed analyses still count/);
    expect(api).toHaveBeenCalledWith("/api/reports/report-one", {
      method: "DELETE",
    });
  });

  it("aborts report fetches when their page unmounts", async () => {
    let requestSignal;
    api.mockImplementation((path, options) => {
      requestSignal = options.signal;
      return new Promise(() => {});
    });
    const view = mount(ReportsPage);
    await waitFor(() => expect(requestSignal).toBeDefined());
    expect(requestSignal.aborted).toBe(false);
    view.unmount();
    expect(requestSignal.aborted).toBe(true);
  });

  it("discards a previous account’s response when the signed-in identity changes", async () => {
    let resolveOldAccount;
    const oldAccount = new Promise((resolve) => {
      resolveOldAccount = resolve;
    });
    api
      .mockImplementationOnce(() => oldAccount)
      .mockResolvedValueOnce({
        reports: [{ ...job, id: "report-two", file_name: "Account B.pdf" }],
      });
    const Tree = () => (
      <MemoryRouter>
        <ReportsPage />
      </MemoryRouter>
    );
    const view = render(<Tree />);
    await waitFor(() => expect(api).toHaveBeenCalledTimes(1));
    auth.user = {
      id: "owner-two",
      name: "Another Writer",
      email_verified: true,
    };
    view.rerender(<Tree />);
    await screen.findByText("Account B.pdf");
    await act(async () => resolveOldAccount({ reports: [job] }));
    expect(screen.getByText("Account B.pdf")).toBeInTheDocument();
    expect(screen.queryByText(job.file_name)).not.toBeInTheDocument();
  });
});

describe("expanding semantic coverage", () => {
  const expanding = {
    ...health,
    semantic_database: {
      ok: true,
      backend: "qdrant",
      collection: "asloob_semantic_full",
      source_collection: "asloob_exact_full",
      vector_count: 245678,
      metadata_ready: true,
      threshold_ready: true,
      expansion: {
        status: "running",
        phase: "backfill",
        source_total: 45595328,
        source_scanned: 800000,
        vector_count: 245678,
        legacy_seeded: 95000,
        max_points: 1000000,
        updated_at: "2026-12-06T05:00:00Z",
      },
    },
  };
  it("shows completed semantic vectors separately from the source corpus and live progress", async () => {
    api.mockResolvedValue(expanding);
    mount(SystemPage, "/system");
    const heading = await screen.findByRole("heading", {
      name: "Semantic reference index",
    });
    const card = heading.closest("section");
    expect(within(card).getByText("245,678")).toBeInTheDocument();
    expect(within(card).queryByText("100,000")).not.toBeInTheDocument();
    expect(
      within(card).getByText(/Source: asloob_exact_full/),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", {
        name: "Growing coverage from the exact corpus.",
      }),
    ).toBeInTheDocument();
    expect(screen.getByText("800,000")).toBeInTheDocument();
    expect(screen.getByText("95,000")).toBeInTheDocument();
    expect(
      screen.getByText(/Current stage limit 1,000,000 vectors/),
    ).toBeInTheDocument();
  });
  it("keeps status details visible while a selected semantic index is not ready", async () => {
    const unavailable = {
      ...expanding,
      ok: false,
      semantic_database: {
        ...expanding.semantic_database,
        ok: false,
        vector_count: 0,
        message: "Semantic expansion index is not ready yet.",
      },
    };
    api.mockRejectedValue(
      Object.assign(new Error("Analysis services are not ready."), {
        status: 503,
        data: unavailable,
      }),
    );
    mount(SystemPage, "/system");
    await screen.findByText("Semantic expansion index is not ready yet.");
    expect(
      screen.getByRole("heading", {
        name: "Growing coverage from the exact corpus.",
      }),
    ).toBeInTheDocument();
    expect(screen.getByText("800,000")).toBeInTheDocument();
    expect(
      screen.queryByText("The analysis server could not be reached."),
    ).not.toBeInTheDocument();
  });
});
