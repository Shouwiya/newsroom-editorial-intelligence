# Synthetic transcript subsystem (phase 1: storage, not RAG)

This corpus is **original fiction**, not retrieved or paraphrased YouTube captions.
No real titles, descriptions, transcript text or network services feed its generator.
Its 20 hand-authored scenario briefs are expanded through five editorial perspectives:
an early bulletin, a correction, resident concerns, competing claims, and document review.
It is a deliberately templated initial evaluation fixture, not representative evidence
of real newsroom coverage or a measured AI benchmark.

## Generate and inspect

From the repository root, choose an output directory that does **not** exist:

```powershell
.venv\Scripts\python.exe -m app.synthetic_transcripts --output artifacts\my-transcript-corpus
```

The parent directory must exist. The command creates:

- `synthetic-transcripts.sqlite3`: isolated database with 5 fictional channels,
  100 fictional video records, 100 transcripts and 1,000 segments; no view snapshots.
- `corpus.json`: readable transcript text, timestamps and hashes.
- `reference-manifest.json`: separate story facts, correction references and answerable/
  unanswerable question expectations. These annotations must not become retrieval input.

All channels are labelled SYNTHETIC and collection-paused, and videos carry DEMO
provenance and visibly synthetic identities. Timestamps are illustrative positions
within fictional 400-second videos, not alignment to a recording. English only.
Repeated stories deliberately share facts and wording: future evaluation should split
by story, not randomly by chunk, and include independently written test questions.

The loader refuses an existing directory and a populated database. It does not use
the live database URL, seed the existing 20,000-video dataset, fetch transcripts,
call a model, or launch the collection worker. No demo login is created by this
corpus-only tool. Inspect the JSON directly or configure a separate authenticated
test application against this disposable database. Do not point the live instance at it.

## Schema

`transcripts`: `id`, unique `video_id` (cascade-delete FK), `source_type=synthetic`,
`language`, `raw_text`, SHA-256 `content_hash`, positive `revision`,
`indexing_status=not_indexed`, `created_at`, `updated_at`.

`transcript_segments`: `id`, `transcript_id` (cascade-delete FK), unique per-transcript
`sequence`, integer `start_ms`, `end_ms`, `text`. Database checks require nonnegative
starts and positive durations. Ingestion also rejects blank text, overlaps, reversed
ordering, empty transcripts and segments beyond the video's duration.

Tenant ownership is inherited from Video → Channel → Organization, not supplied as
a second independently editable organization field. One current transcript per video
is supported. Revision is a change counter, **not** an archive of previous versions.

The additive Alembic revision `20260913_0016` creates only these two tables. It is
tested on disposable databases; this phase does not apply it to the permanent SQLite
database. Both source type and indexing status are intentionally restricted by DB
checks. Supporting another provider or an actual index later needs explicit schema/
service work; this phase cannot pretend it has indexed anything.

## Ingestion flow

1. Validate timestamped input (no LLM or embeddings involved).
2. Require non-production demo settings and match the caller's organization.
3. Require BOTH the video and channel to have synthetic flags and DEMO provenance.
4. Hash canonical JSON containing language, ordered segment text and timestamps.
5. Identical hash: return the existing record without changing timestamps or revision.
6. Changed content: replace segments and raw text in one savepoint, increment revision,
   remain `not_indexed`. The caller owns the outer commit/rollback.

`raw_text` is the newline-joined segment text, avoiding two conflicting inputs.
No transcript means no transcript row. Missing content is not a blank indexed document.
Statistics updates do not invoke ingestion. Retention/collection/reporting are unchanged.
Callers must not place this data into live report or YouTube evidence pipelines.

## Read access

`GET /api/transcripts/{video_id}` requires the existing authenticated session and
scopes through the video's organization. Wrong-tenant and missing records return the
same 404. Non-demo/production instances return 404 before querying the new tables.
The response includes a synthetic warning, source, revision, hash, raw text and ordered
segments. There is deliberately no public ingestion API or new transcript UI in this phase.

## Learning checkpoints

- Change a segment's timestamp and observe the hash change.
- Ingest identical content twice and confirm there is only one transcript/revision.
- Try attaching it to a real-provenance video and observe rejection.

Next phase, only after approval: chunking, embeddings and retrieval. For now all
computation is ordinary Python validation, hashing and database work on the PC.
