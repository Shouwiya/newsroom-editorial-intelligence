# Public YouTube video format classification

The public collector stores a broad database type (`standard`, `short`, `livestream`, or
`premiere`) and a canonical livestream lifecycle state (`upcoming`, `live`, or `completed`).
The API exposes the more useful display/filter formats:

- `standard`
- `short`
- `upcoming_livestream`
- `live_now`
- `completed_livestream`
- `livestream` (aggregate filter and legacy fallback)
- `premiere` (retained for manually classified or legacy records)

## Livestream evidence

The collector requests `snippet.liveBroadcastContent` together with
`liveStreamingDetails.scheduledStartTime`, `actualStartTime`, `actualEndTime`, and
`concurrentViewers` from `videos.list`.

Classification order:

1. `liveBroadcastContent=live` -> live now.
2. `liveBroadcastContent=upcoming` -> upcoming livestream.
3. `actualEndTime` -> completed livestream.
4. `actualStartTime` with `liveBroadcastContent=none` -> completed livestream.
5. `actualStartTime` without a completion signal -> live now.
6. `scheduledStartTime` -> upcoming livestream.

Live evidence takes priority over Shorts evidence.

## Shorts evidence

The YouTube Data API does not provide a definitive Shorts boolean. The collector therefore
uses conservative, auditable signals:

- an explicit `#shorts`, `#youtubeshorts`, or `#ytshorts` marker in the title or description;
- a corresponding tag; or
- portrait thumbnail metadata combined with an eligible duration (up to 60 seconds for
  legacy uploads, or up to 180 seconds for uploads on/after 15 October 2024).

Duration alone never changes a regular upload into a Short.

## Backfill

Every classification writes `source_audit.format_classification.version`. Existing public
records without the current version are prioritized by the normal quota-safe refresh
scheduler. The backfill therefore runs in bounded `videos.list` batches and does not bypass
quota reserve, circuit breaker, or collection leases.

The permanent database does not need a schema migration because broad type and lifecycle
state already have storage columns. Existing records become precise as their metadata is
refreshed.
