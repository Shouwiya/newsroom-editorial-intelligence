# Phase 2: synthetic transcript retrieval only

This is an offline experiment, not a feature of the real YouTube collection pipeline.
No LLM, generated answer, embeddings API, scraping, UI, or cloud deployment is involved.
All source videos, channels, stories and timestamps are explicitly synthetic.

## Installation (PowerShell, repository root)

Use a separate environment so the running application's dependencies do not change:

```powershell
.venv/Scripts/python.exe -m venv venv/retrieval
venv/retrieval/Scripts/python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cpu
venv/retrieval/Scripts/python.exe -m pip install -e 'apps/api[retrieval,dev]'
```

The first build downloads the public BAAI model from Hugging Face; subsequent embeddings
run locally on CPU. Model downloads do not upload transcripts. For fully offline reruns,
set `HF_HUB_OFFLINE=1` after the model has been cached. CPU threads are capped at four.

## Commands

The following ID lookup reads **corpus.json-independent database ownership**, not reference
answers. Run it against the isolated corpus only:

```powershell
$corpusDb = 'artifacts/synthetic-transcript-corpus-v1/synthetic-transcripts.sqlite3'
$corpusOrg = & venv/retrieval/Scripts/python.exe -c "import sqlite3; c=sqlite3.connect('file:artifacts/synthetic-transcript-corpus-v1/synthetic-transcripts.sqlite3?mode=ro',uri=True); print(c.execute('select id from organizations').fetchone()[0]); c.close()"
$retrievalArgs = @('--database', $corpusDb, '--organization-id', $corpusOrg, '--index', 'data/synthetic-retrieval-v1')
venv/retrieval/Scripts/python.exe -m app.synthetic_retrieval build @retrievalArgs
venv/retrieval/Scripts/python.exe -m app.synthetic_retrieval search @retrievalArgs --question 'What application deadline is stated for fuel vouchers in Mereford?' --top-k 5
venv/retrieval/Scripts/python.exe -m app.synthetic_retrieval evaluate @retrievalArgs --references artifacts/synthetic-transcript-corpus-v1/reference-manifest.json --output artifacts/synthetic-transcript-corpus-v1/retrieval-evaluation.json
```

`--output` must be a **new file**; choose another name for another evaluation.
The service is deliberately not exposed as a web endpoint. The CLI organization argument is
an explicit local operator scope, **not authentication**. Future web integration must obtain
organization identity from the authenticated session, never a user-supplied tenant selector.

## Schema and flow

No migration or database writes are needed. `Transcript` and `TranscriptSegment` remain the
authoritative source. Their phase-1 database status stays `not_indexed`: phase-2 readiness is
external and model-specific, recorded in `data/synthetic-retrieval-v1/index.json`. Readiness is
valid only while its snapshot matches the current source. Search validates that on every call.

1. Open the explicitly supplied SQLite database with `mode=ro`, inside a coherent read transaction.
2. Reject a database containing any real channel/video. Join transcript → video → channel and
   filter by organization; verify synthetic provenance and recompute transcript content hashes.
3. Group adjacent complete segments, targeting 320 tokenizer tokens, maximum 400 including
   the truthful video-title/channel context. Overlap one segment; short final chunks are allowed.
   A single oversized segment fails explicitly rather than being silently truncated. No video
   boundaries are crossed. Timestamps refer to full source segments, not invented word timings.
4. Embed passage text with local `BAAI/bge-small-en-v1.5`, pinned model revision
   `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`, normalized vectors. Model code execution is disabled;
   weights are loaded using safetensors. No annotation/reference file is opened during build/search.
5. Cache vectors with chunk metadata: organization, fictional channel ID/name, video ID/title,
   transcript ID/revision/hash/language/source type, chunk sequence, segment range, millisecond
   timestamps, text, embedding context and tokenizer count. Chunk IDs include all of this metadata.
6. Publish an external manifest atomically. Store vectors as inspectable, checksum-verified NPY
   arrays with pickle disabled. Reconstruct **FAISS IndexFlatIP** from them on load; this avoids
   deserializing arbitrary native FAISS indexes. For this small corpus an exact index is appropriate.
7. Embed the question with the same model, adding BGE's retrieval instruction **only to the query**.
   FAISS returns top-k exact inner-product matches. Normalized inner product equals cosine similarity.
   Return scores and source metadata; do not generate an answer or interpret similarity as confidence.

Unchanged chunks are reused. Revision/hash changes invalidate **all chunks of that transcript**;
removed transcripts disappear from the active index. Tenant, model, source path and chunker are
part of index identity. Queries fail closed on stale source state. A source change during build
aborts publication. A file-existence lock prevents concurrent builders, and atomic manifest
replacement means an interrupted build cannot publish a half-written index.

Old vector generations are retained, but not searched. They are synthetic-only recovery artifacts,
not a real-data retention mechanism. After a process crash, `build.lock` may require manual removal
**after confirming no builder is running**. No general cache cleanup or file deletion tool is added.

## Evaluation interpretation

The original manifest has 100 entries, but only 20 distinct answerable questions and 20 distinct
unanswerable questions: five channels discuss each story. Deduplicate question text and accept any
equivalent annotated channel **only when the retrieved chunk actually includes the expected segment**.

Requested Recall@1/@3/@5 means **source-hit rate per question**, as specified in the brief: fraction
of answerable questions with at least one relevant chunk in top-k. It is not recall over every
relevant document. Evaluation opens the reference manifest separately and sends only the question
to retrieval. It rejects references whose tenant or content hashes do not match the index.

Unanswerables are reported separately, with actual retrieved chunks and scores. No threshold,
reranker or abstention mechanism exists. A nearest passage is not necessarily evidence that answers
the question. The template-heavy authored corpus is a smoke benchmark, not proof of real-news
retrieval quality; these metrics must not be advertised as production accuracy.

## Tests

```powershell
venv/retrieval/Scripts/python.exe -m pytest apps/api/tests/test_synthetic_retrieval.py apps/api/tests/test_synthetic_transcripts.py
```

The regular API environment can run source/chunk tests without downloading a model. Vector tests
explicitly require the retrieval extra; run the command above to exercise real FAISS. Unit vector
fixtures use a deterministic test encoder (not BGE); the CLI evaluation uses the actual local BGE
weights. Both are needed, and their results must not be conflated.

## Concepts

An **embedding** is a vector of numbers representing text. BGE is a pretrained transformer encoder:
it processes tokens in context, pools a sentence/passage representation and outputs a fixed-sized
vector trained to place related query/passage pairs near each other. We use its pretrained weights,
not train a new model. It retrieves meaning imperfectly and cannot establish that a claim is true.

**Chunking** decides the evidence units to search. **Cosine similarity** compares vector directions;
normalizing vectors removes length as a factor. **Top-k** is how many candidates are returned, not
how many correct answers exist. A question follows: validation → query embedding → normalized vector
→ FAISS nearest candidates → timestamped synthetic source chunks. There is no generation step.

Primary references: [BGE model card](https://huggingface.co/BAAI/bge-small-en-v1.5),
[FAISS metrics](https://github.com/facebookresearch/faiss/wiki/MetricType-and-distances).

## Measured local run

Run completed September 14, 2026, on the existing 100-video synthetic corpus:

- 100 transcripts → **200 chunks**, 230–354 tokenizer tokens per chunk (mean 286.395).
  The brief's 300–500 chunks was illustrative; no artificial splitting was added to hit that count.
- Actual local BGE-small embeddings, CPU, exact FAISS search.
- First build: 200 embedded / 0 reused. Second build: **0 embedded / 200 reused**.
- 100 reference entries deduplicated into 20 answerable + 20 unanswerable questions.
- Source-hit Recall@1 = **100%**, @3 = **100%**, @5 = **100%** (20/20 each).
- All 20 unanswerables returned candidates. Abstention is **not implemented**.
- Results: `artifacts/synthetic-transcript-corpus-v1/retrieval-evaluation.json`.

There were no answerable top-5 misses in this small benchmark. Do not manufacture three misses
to satisfy a reporting template. These are three **observed failure-to-abstain cases** instead:

| Unanswerable question | Actual top candidate (all SYNTHETIC) | Cosine | Why it does not answer |
| --- | --- | ---: | --- |
| Which contractor won the fuel vouchers contract in Mereford? | Neighbourhood Desk, 00:00–04:40 | 0.7416 | Discusses 900 households, applications and identity checks; no contractor named. |
| Which contractor won the electric bus trial contract in Larkhaven? | Public Forum, 00:00–04:40 | 0.7552 | Discusses the 18-versus-12 bus claim and charging inspections; no contractor named. |
| Which contractor won the flood shelters contract in Cedar Vale? | Public Forum, 00:00–04:40 | 0.7511 | Discusses 14-versus-11 shelters and water testing; no contractor named. |

These are related-topic matches, not verified answers, and **no false answer was generated**.
The reasonably high scores illustrate why similarity alone is not answer confidence.

For a successful question, “What application deadline is stated for fuel vouchers in Mereford?”
retrieved SYNTHETIC Public Forum, 00:00–04:40, cosine **0.8450**. The chunk includes the annotated
deadline segment, whose actual source span is 02:40–03:20 and whose text states **1 November 2025**.
The returned chunk span is wider because evidence is grouped with neighboring context.

Verification: 18 focused transcript/retrieval tests passed; the full backend suite passed
**303 tests** in the retrieval environment, with one upstream Starlette/AnyIO deprecation warning.
API-wide Ruff formatting/lint and mypy (85 source files) passed. The canonical verifier was run
but stopped at its initial npm audit: existing Next.js critical and sharp high-severity advisories.
That failure was not bypassed, and frontend packages were not changed by this phase.

Runtime artifacts and the isolated environment are under already-ignored `data/` and `venv/`.
The permanent database was not migrated, seeded, or modified by these commands. No commit or push
was performed. The original phase-1 corpus remains read-only during build/search/evaluation.
