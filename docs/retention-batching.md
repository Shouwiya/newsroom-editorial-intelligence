# SQLite retention batching

The local worker stopped on 28 October 2026 before scheduling collection because
retention expanded about 33,194 video IDs into one SQL `IN` clause. This Python's
SQLite build allows 32,766 bound parameters per statement. This is not a limit on
stored videos and does not indicate a rejected YouTube API key.

`app/services/retention.py` now uses `_retention_rows` for every variable-sized ID
list, including linked classifications/reviews and authorization revocation.
IDs are deduplicated and processed sequentially in batches of 500. Filters consume
additional parameters; 500 leaves headroom even under the older 999 limit.
For 33,194 IDs, each affected relation takes `ceil(33194 / 500) = 67` queries rather
than one oversized query. Empty ID scopes issue no query. Public snapshot expiry
and provenance are filtered by SQL, avoiding loading fresh snapshots for cleanup.

All batches complete in the existing transaction. No retention duration changes,
silent truncation, inter-batch commits, invented observations, or delayed deletion
were added. Existing daily scheduling and lease remain unchanged. Sleeping between
batches would hold the transaction open longer and delay collection unnecessarily.
This bounds SQL parameters, not total process memory: matching rows are still
materialized; very large deployments may need a separately designed resumable purge.

Disposable regression tests lower SQLite's real connection limit to 999 and use
1,201 target videos plus a second tenant. They cover dry-run/execution agreement,
complete processing across batches, preservation of recent public snapshots,
tenant isolation, idempotence, caller rollback, authorization revocation and duplicate
IDs. Existing retention tests cover linked evidence, user-authored data and artifacts.

## Recovery verification (28 October 2026)

- Full backend suite passed (359 existing tests plus three batching cases); focused
  retention tests, Ruff, formatting and mypy passed.
- Read-only dry run against the local database completed in 2.32 seconds and found
  no currently expired records. The oversized query had failed even with zero work.
- A SQLite backup was made and passed `quick_check` before restarting services.
  It is local/ignored, not committed; it needs normal backup retention handling.
- The normal retention cycle completed with zero deletions/redactions. All five
  newly scheduled collection jobs succeeded: SAMAA, Geo, ARY, Dunya and GNN.
  Their refresh timestamps were 11:39:38–11:40:52 AM PKT. The local worker remains
  running under the existing 15-minute scheduler. No schema migration was applied.
