import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { AiBetaSearch } from "./ai-beta-search";
const request = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api", () => ({ apiRequest: request }));
afterEach(() => { cleanup(); request.mockReset(); });
it("sends the question with CSRF and labels evidence as synthetic, not an answer", async () => {
  document.cookie = "gnn_csrf_token=test-token; path=/";
  request.mockResolvedValue({ ok: true, data: { hits: [{ chunk_id: "a", title: "Fictional bulletin", channel: "SYNTHETIC Public Forum", text: "Fictional evidence only", start_ms: 0, end_ms: 40000, faiss_rank: 2, reranker_score: 1.1 }], cache_hit: true, elapsed_ms: 20 } });
  render(<AiBetaSearch />);
  fireEvent.click(screen.getByRole("button", { name: "Find evidence" }));
  expect(await screen.findByText("Fictional evidence only")).toBeInTheDocument();
  expect(request).toHaveBeenCalledWith("/ai-beta/search", expect.objectContaining({ headers: { "x-csrf-token": "test-token" } }));
  expect(screen.getByText(/No calibrated answerability gate/)).toBeInTheDocument();
});
it("reports API failure and permits retry", async () => {
  request.mockResolvedValue({ ok: false, error: { message: "Please sign in" } });
  render(<AiBetaSearch />);
  fireEvent.click(screen.getByRole("button", { name: "Find evidence" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Please sign in");
  await waitFor(() => expect(screen.getByRole("button", { name: "Find evidence" })).not.toBeDisabled());
});
