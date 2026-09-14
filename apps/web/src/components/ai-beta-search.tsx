"use client";

import { useState } from "react";
import { apiRequest } from "@/lib/api";

type Hit = { chunk_id: string; title: string; channel: string; text: string;
  start_ms: number; end_ms: number; faiss_rank: number; reranker_score: number };
type SearchResult = { hits: Hit[]; cache_hit: boolean; elapsed_ms: number };
const example = "Which two school totals appear in Public Forum's account of the Brindle leaflet dispute?";
const stamp = (ms: number) => `${Math.floor(ms / 60000)}:${String(Math.floor(ms / 1000) % 60).padStart(2, "0")}`;

export function AiBetaSearch() {
  const [question, setQuestion] = useState(example);
  const [result, setResult] = useState<SearchResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function search(event: React.FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true); setError(""); setResult(null);
    try {
      const cookie = document.cookie.split("; ").find(value => value.startsWith("gnn_csrf_token="));
      const response = await apiRequest<SearchResult>("/ai-beta/search", {
        method: "POST", body: JSON.stringify({ question: question.trim() }),
        headers: { "x-csrf-token": decodeURIComponent(cookie?.split("=").slice(1).join("=") ?? "") },
        signal: AbortSignal.timeout(60000)
      });
      if (response.ok) setResult(response.data);
      else setError(response.error.message);
    } catch { setError("Search could not finish. Check the beta API and try again."); }
    finally { setBusy(false); }
  }
  return <section className="section ai-beta-search">
    <h2>Ask the synthetic corpus</h2>
    <p>100 fictional videos · 5 channels · BGE + FAISS top 10 → MiniLM reranker</p>
    <form onSubmit={search} className="ai-beta-form">
      <label htmlFor="ai-question">Your question</label>
      <textarea id="ai-question" value={question} onChange={event => setQuestion(event.target.value)}
        minLength={3} maxLength={500} required rows={3} disabled={busy} />
      <button type="submit" className="button" disabled={busy || question.trim().length < 3}>
        {busy ? "Searching and reranking…" : "Find evidence"}
      </button>
    </form>
    <p role="status" aria-live="polite">{busy ? "Reading the ten closest passages locally. This may take a moment on slower PCs." :
      result ? `${result.hits.length} candidates · ${(result.elapsed_ms / 1000).toFixed(2)}s · ${result.cache_hit ? "cached reranking" : "local inference"}` : "No generated answer. Inspect the evidence before drawing conclusions."}</p>
    {error && <p role="alert">{error}</p>}
    {result && <div className="ai-beta-results">
      <p>Relevance scores are not answer confidence. No calibrated answerability gate is applied to this regenerated demo corpus.</p>
      {result.hits.map((hit, index) => <article className="section" key={hit.chunk_id}>
        <p>SYNTHETIC · Candidate {index + 1} · {hit.channel}</p>
        <h3>{hit.title}</h3>
        <p>{stamp(hit.start_ms)}–{stamp(hit.end_ms)} · FAISS rank {hit.faiss_rank} → reranked {index + 1} · score {hit.reranker_score.toFixed(3)}</p>
        <details open={index === 0}><summary>Read timestamped source passage</summary><p className="ai-beta-passage">{hit.text}</p></details>
      </article>)}
    </div>}
  </section>;
}
