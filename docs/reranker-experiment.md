# Phase 3B: two-stage retrieval experiment (no generation)

The existing 80-question benchmark and validation/test story split are unchanged. This test
split has already been examined in Phase 3A: this is a predeclared comparison on that same split,
not a fresh blind benchmark. Do not tune the reranker threshold against these test results.

## Implementation

- Stage one: unchanged local BGE-small embeddings and FAISS IndexFlatIP; retrieve **10** chunks.
- Stage two: local `cross-encoder/ms-marco-MiniLM-L6-v2` (canonical model name for the requested
  MiniLM L-6 reranker), revision `233902d25c440f23af6f7d6e94d2946bac0bee0a`.
- Uses Hugging Face AutoTokenizer/AutoModelForSequenceClassification on CPU, four threads,
  batches of four question/passage pairs, inference mode, safetensors, no remote model code.
- Input passage is the same truthful title/channel context plus transcript text used by stage one.
  Reference answers and relevance annotations are never model inputs or index entries.
- Outputs **raw logits**, not sigmoid probabilities. Descending score determines order; original
  FAISS rank breaks exact ties. Original cosine, source metadata, timestamps and FAISS rank remain.
- Overlong pairs fail explicitly, rather than silently truncating evidence. No new chunking,
  corpus changes, FAISS rebuild or embedding fine-tuning is performed.
- Model cache: `data/synthetic-reranker-model/`. Pair-result cache:
  `data/synthetic-reranker-results/`. Keys include tenant, source snapshot, model revisions, query,
  ordered chunk IDs and passage hashes. Cache payloads have checksum checks and atomic publication.
  Changed content/model/scope cannot reuse old results. Existing stale-source checks apply before
  search and after scoring. Cache contains synthetic experiment data only; no live DB writes.

`search_with_gate` in `app/services/synthetic_reranker.py` applies a matching frozen reranker
policy and returns either `evidence_candidates` (top five) or `insufficient_evidence` (empty
evidence). A passing relevance score is not proof that the question is answered.

## Evaluation protocol

The old cosine policy is reused unchanged (0.7847883403301239). Reranker calibration searches
only the 40 validation questions and enumerates observed score midpoints plus all/none boundaries.
Objective fixed before scoring: maximum balanced accuracy; ties favor precision, then a higher
threshold. This is the same selection rule as Phase 3A, on a **different score scale**.

The calibration artifact is written before the separate test command runs. Test evaluation does
not call threshold selection. Policy checks bind benchmark hash, source snapshot, tenant, models,
candidate count and validation story IDs. Existing annotations require the correct transcript,
channel where specified, and evidence segments. A source appearing at rank 10 does not count
toward Recall@5 or accepted-evidence precision.

Reports include both raw retrieval and gated answerability metrics, top-10 candidates, score
distributions, ranking improvements/regressions, false abstentions, false acceptances and timings.
Timings exclude model loading; cache-hit flags distinguish real inference from cached reads.

## Commands

Run from the repository root in the existing `venv/retrieval` environment. The first reranker
load downloads public model files; it does not upload source text. After that, set
`$env:HF_HUB_OFFLINE='1'` for a fully offline run.

```powershell
$corpusOrg = & venv/retrieval/Scripts/python.exe -c "import sqlite3; c=sqlite3.connect('file:artifacts/synthetic-transcript-corpus-v1/synthetic-transcripts.sqlite3?mode=ro',uri=True); print(c.execute('select id from organizations').fetchone()[0]); c.close()"
$scopeArgs = @('--database','artifacts/synthetic-transcript-corpus-v1/synthetic-transcripts.sqlite3','--organization-id',$corpusOrg,'--index','data/synthetic-retrieval-v1','--references','artifacts/synthetic-transcript-corpus-v1/reference-manifest.json')
venv/retrieval/Scripts/python.exe -m app.evaluate_reranker calibrate @scopeArgs --policy artifacts/synthetic-transcript-corpus-v1/evidence-gate-policy-v1.json --output artifacts/synthetic-transcript-corpus-v1/reranker-policy-v1.json
venv/retrieval/Scripts/python.exe -m app.evaluate_reranker test @scopeArgs --policy artifacts/synthetic-transcript-corpus-v1/reranker-policy-v1.json --output artifacts/synthetic-transcript-corpus-v1/reranker-test-v1.json
```

Output files must not already exist. Use new filenames for intentional reproductions, and do not
modify thresholds/benchmarks after viewing test results while claiming the same test is held out.

## Why a cross-encoder is different

A **bi-encoder** encodes passages ahead of time and encodes a query separately. FAISS compares
those vectors cheaply. No passage tokens interact with query tokens during those encodings.

A **cross-encoder** reads a question and one passage in the same transformer input. Tokens can
attend across both texts, producing a pair-specific relevance score. Ten candidates need ten
pair evaluations; passage scores cannot be precomputed independently of the query. That is why
reranking is more expensive, and why it operates on a shortlist rather than the whole corpus.

Neither model is a factual verifier. MS MARCO passage-ranking training is not the same task as
determining answer sufficiency in this synthetic newsroom corpus.

Primary reference: [MiniLM model card](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2).

## Measured results — September 14, 2026

Artifacts: `artifacts/synthetic-transcript-corpus-v1/reranker-policy-v1.json` and
`artifacts/synthetic-transcript-corpus-v1/reranker-test-v1.json`.
Both contain per-question evidence and scores; evaluation annotations remain outside the index.

The validation-only threshold is **0.4133826717734337 raw logit**, the midpoint between
0.2237710803747177 and 0.6029942631721497. It maximized validation balanced accuracy under
the predeclared selection rule: TP 19, FP 10, FN 1, TN 10; balanced accuracy 72.5%, precision
65.5%, recall 95%. The policy was frozen before the separate, single held-out evaluation.
There was no subsequent threshold tuning. The unchanged cosine threshold is 0.7847883403301239.

Held-out results: 40 questions, comprising 20 answerable and 20 unanswerable questions.

| Metric | FAISS / cosine gate | FAISS + reranker / logit gate |
| --- | ---: | ---: |
| Recall@1, before gating | 95% | 90% |
| Recall@3, before gating | 100% | 100% |
| Recall@5, before gating | 100% | 100% |
| Answerability precision | 100% (4/4) | 77.8% (14/18) |
| Answerability recall | 20% | 70% |
| Balanced accuracy | 60% | 75% |
| Specificity | 100% | 80% |
| False abstentions | 16 | 6 |
| Failures to abstain | 0 | 4 |
| TP / FP / FN / TN | 4 / 0 / 16 / 20 | 14 / 4 / 6 / 16 |

This is a trade-off, not an across-the-board improvement: the gate retains substantially more
valid evidence, but lets four unsupported questions through, and top-one retrieval regresses.
One answerable query improved in rank and two worsened. Both regressions moved the correct
chunk from first to second place; related chunks from the right video were not sufficient evidence.

Test answerable logits range from -5.299 to 6.671 (median 2.224); unanswerable logits range
from -6.845 to 5.329 (median -0.665). Considerable overlap remains. These are relevance scores,
not calibrated probabilities or reliable proof of answer sufficiency.

### Concrete examples and query walkthrough

Question: “Which two school totals appear in Public Forum's account of the Brindle leaflet dispute?”

1. BGE encodes this query independently of the stored passage vectors. FAISS selects ten chunks.
2. The required synthetic Public Forum chunk was initially second, cosine approximately 0.629.
   The first result was a later chunk of the same video, not the required evidence.
3. MiniLM reads each question/passage pair together. The required chunk moves to first with
   raw score 1.038599, exceeding the frozen 0.413383 threshold.
4. The service returns evidence candidates, not a generated answer. The source spans 00:00–04:40;
   its 01:20–02:00 segment contains 40 schools in the leaflet versus 28 in the signed schedule.
5. An additional offline service check confirmed an actual pair-cache hit and this same result.

Ranking damage: “In the Pine Crossing Neighbourhood Desk item, what did the two named residents
ask for?” and “What distinction between proposed and approved sailings appears in Evidence Review's
Willow Port coverage?” both move the required chunk from rank one to two.

False acceptance: “Which engineering firm was selected to repair Stonewick's canals?” scores
2.440, although the passage names no selected firm. “Which street is the new Maple Quay market
located on?” scores 3.008 without an actual street-name answer.

False abstention: “Find Civic Ledger's retraction about Larkhaven's fleet size: what were the two
figures?” scores -0.740 despite evidence for 18 draft / 12 approved. The Brindle pupil-lunch
application-deadline question scores -5.299 despite evidence for 4 November 2025.

### Cost and verification

All 40 held-out requests were uncached. Median stage-one retrieval was **109 ms**, with an
additional **530 ms** median reranking; mean combined time was approximately **643 ms**.
These local CPU measurements exclude model loading and are not a general hardware benchmark.
Cross-encoding costs more because each query requires ten joint transformer evaluations;
FAISS mostly compares already-computed passage vectors. Repeated query/passage pairs are cached.

- Full backend suite: **314 passed**, with one upstream Starlette/AnyIO deprecation warning.
- API formatting, Ruff lint and mypy passed.
- Canonical verifier **failed** at production dependency audit: existing Next.js critical and
  sharp high-severity findings. These were not bypassed or upgraded in this retrieval-only task.
- No frontend changes or frontend tests in this phase.
- No live database writes, migrations, UI, answer generation, LangGraph, deployment, commits or pushes.

Stop here: this experiment does not establish production-ready answerability. The benchmark is
small and synthetic, and its test stories were already inspected in Phase 3A. A future evidence
verification layer needs separate evaluation; it has not been implemented here.
