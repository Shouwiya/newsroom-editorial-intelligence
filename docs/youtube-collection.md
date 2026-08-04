# YouTube collection

## Collection policy

Automated YouTube collection uses the official YouTube Data API. The collector
does not browse or parse YouTube pages, use account cookies, rotate identities,
shard quota between projects, download audiovisual content, or obtain captions
through unofficial means.

The collection boundary supports:

- `YouTubeOfficialProvider` for public channel and video data.
- A dedicated organization-scoped owned Analytics service, advertised by
  `YouTubeOwnedAnalyticsProvider`, for separately authorized GNN data.
- `ManualImportProvider` for a controlled CSV/JSON contingency.
- `DemoProvider` for explicitly synthetic pilot data.

Public/manual business services consume typed provider results rather than
Google client or HTTP response objects. Owned analytics uses its own service so
OAuth credentials and owned-channel/video constraints are enforced inside the
organization-scoped database transaction.

## Live credential gate

Public collection requires a Google Cloud project with YouTube Data API v3
enabled and a restricted server-side API key. Configure it in `.env`; never put
the key in a `NEXT_PUBLIC_*` variable or browser bundle. Until the key is
present and live mode is explicitly selected, official collection is
`not_configured`, not healthy.

Owned analytics additionally requires an OAuth web client, approved redirect
URIs, enabled YouTube Analytics API, least-privilege scopes, and authorization
by the GNN channel owner. OAuth tokens are encrypted at rest and are not part of
the public collector. Connect/status/callback/refresh/revoke/disconnect are
implemented. Collection remains an explicit manual trigger rather than a
scheduled job. The status response exposes the authorization-review deadline;
after the configured 1–30 day interval (28 days in `.env.example`), token
refresh and owned collection fail closed until an administrator reconnects.

## Official endpoint sequence

For a configured channel:

1. On every collection cycle, resolve/refresh it with `channels.list`,
   requesting only required fields from `snippet`, `contentDetails`, and
   `statistics`.
2. Refresh channel metadata and
   `contentDetails.relatedPlaylists.uploads`, and replace a configured
   handle/URL tail with the provider-resolved immutable `UC...` ID. If another
   row in the organization already owns that ID, return
   `duplicate_resolved_channel` before batch/cursor persistence.
3. Discover uploads with `playlistItems.list`, `maxResults=50`, the uploads
   playlist ID, pagination, and narrow `fields`.
4. On a channel's first collection, walk newest-first only through
   `INITIAL_COLLECTION_LOOKBACK_HOURS=24`, stopping as soon as the ordered
   uploads playlist reaches an older item. A 50-page hard limit fails closed
   without advancing the cursor if an unusually busy requested window cannot
   be completed safely. Later collections walk newest-first until the persisted
   last-seen-video high-water boundary is reached. Incremental traversal begins
   with ten pages; if the old boundary is not reached, a
   durable pending cursor preserves the old boundary and candidate new
   high-water mark. Later cycles restart at the newest page and expand the scan
   by ten pages at a time, up to 50 pages (2,500 playlist IDs). If the boundary
   is still absent and another page exists at that cap, collection returns
   `youtube_upload_backlog_too_large` without advancing the committed cursor.
   Provider page tokens exist only during one request and are never persisted
   as the durable cursor.
5. Fetch discovered video IDs in batches of at most 50 through `videos.list`,
   using the required portions of `snippet`, `contentDetails`, `statistics`,
   `status`, and `liveStreamingDetails`.
6. Upsert stable metadata by canonical YouTube video ID and append a statistic
   snapshot.
7. Append channel statistics from the same cycle's `channels.list` response.

`search.list` is not used by routine channel tracking.

Counts hidden by YouTube are stored as `null`, not zero. Shorts, premiere, and
live classifications are recorded only when the response supports them;
otherwise the type is `unknown`.

## Idempotency and consistency

Scheduled work uses a stable task-derived idempotency key across retries. API
callers can supply a key; without one, the API creates a unique key for that
manual run. A database job record is created before provider work. A recoverable,
per-organization/channel database lease prevents overlap across local workers
and production Celery workers and renews every third of
`COLLECTION_LOCK_TTL_SECONDS` (1,800 seconds by default). Each renewal records
the job heartbeat and lease duration. Overlap returns
`collection_in_progress`; renewal or ownership loss cancels provider work and
returns `collection_lock_lost` before batch/cursor persistence. Database
uniqueness remains the final correctness boundary.

- Videos are unique by channel and YouTube video ID; channel ownership supplies
  the organization boundary.
- Snapshots are unique by video, source, and configured observation bucket.
- Repeating a successful job does not create duplicate videos or snapshots.
- Metadata changes are applied only after validation and retain a safe audit
  representation or hash.
- A failed refresh records the error and leaves the previous valid metadata and
  snapshots intact.
- Collection cursors/high-water marks advance only after the corresponding
  page and database transaction succeed.
- Deleted, private, or unavailable responses change availability state; they
  do not erase historical statistics.

Provider requests use bounded exponential backoff with jitter and honor a valid
`Retry-After` value within the configured maximum delay. Temporary transport
and 5xx failures may be retried; quota exhaustion, authorization failures, and
other permanent rejections fail without repeated provider calls. Every attempt
is reserved in the application quota ledger before network I/O. Persistent
quota, authorization, and provider circuit breakers pause subsequent calls and
leave the job/correlation record visible.

## Snapshot schedule

When automatic channel collection is enabled for an organization, the
centralized scheduler plans upload discovery and channel-total refreshes every
15 minutes on `Asia/Karachi` quarter-hour boundaries (`:00`, `:15`, `:30`, and
`:45`). The Settings toggle stops new scheduled jobs for that organization;
manual refresh remains available. Known public videos are independently
selected only inside `ACTIVE_VIDEO_OBSERVATION_HOURS=48`:

| Video age | Refresh interval |
|---|---:|
| 0–6 hours | `NEW_VIDEO_REFRESH_MINUTES=15` |
| 6–24 hours | `VIDEO_REFRESH_6_24_MINUTES=30` |
| 24–48 hours | `VIDEO_REFRESH_1_3D_MINUTES=120` |
| Older than 48 hours | No automatic statistics refresh |

At most `MAX_REFRESH_VIDEOS_PER_CYCLE=500` age-tier-due videos are selected for
one channel cycle and IDs are fetched in official API batches of at most 50.
New uploads are persisted with their first available public-statistics
observation and then enter the youngest refresh tier. Snapshot times are UTC;
reports convert to the organization timezone. The system never creates an
artificial one-hour sample and does not interpolate missing observations.
Upcoming and in-progress events remain on the youngest lifecycle cadence even
if their publication timestamp is outside the normal observation horizon.
Completed events age out normally. Paused channels receive no automatic work.

An administrator can deliberately request a longer one-time historical import
through the existing channel refresh endpoint by supplying
`historical_lookback_hours` from 25 through 720. Editors cannot request this
scope. The request is still quota-estimated, rate-limited, audited, traversed
through the uploads playlist, and upserted by YouTube video ID.

## Scheduler ownership and recovery

Scheduler ownership is centralized. Dashboard and API web processes never
start collection schedulers. In production, run exactly one Celery beat
instance alongside one or more Celery workers. Beat plans on Karachi
quarter-hours and only creates durable
database jobs; workers claim those jobs and make the YouTube provider calls.

Because planned work is stored in the database, queued jobs survive process
restarts. If a worker stops after claiming a job, another worker can recover it
after its database lease expires.

## Owned Analytics manual collection

After an administrator connects the organization-owned account, an Analyst,
Editor, or Administrator can use **Collect owned analytics now** in Settings
for the default bounds, or submit an authenticated, CSRF-protected request:

```text
POST /api/owned-analytics/collect
POST /api/owned-analytics/collect?channel_id=<internal-channel-uuid>&lookback_days=7&video_limit=20
```

`lookback_days` is 1–28 and defaults to 28. `video_limit` is 1–50 and defaults
to 50 for each selected active owned channel. The end date is the most recently
completed day in YouTube Analytics' `America/Los_Angeles` reporting timezone.
Only videos already known locally for that owned channel are requested.

The query stores daily estimated watch minutes, average view duration, average
percentage viewed, subscribers gained, and subscribers lost using metric scope
`video_daily_activity_v1` and `GNN Authorized YouTube Analytics` provenance.
It validates that returned video IDs remain inside the requested owned scope
and upserts the same day/video bucket idempotently. Thumbnail impressions and
impression CTR remain `null`: the targeted report does not collect them.
If status is `authorization_review_required`, reconnect the organization
account before retrying; repeated collection calls do not extend the review
deadline.

## Manual and demo data

CSV imports validate an allowlisted MIME declaration, a 5 MiB maximum, UTF-8,
column schema, timestamps, integer ranges, and a 10,000-row maximum. JSON
imports use the same typed row schema and row maximum. In both formats, tags
are stripped, limited to 100 per row, and constrained to 1–100 characters
each. Service-level
organization/provenance rules prevent manual input from silently reclassifying
or overwriting canonical official observations.

Demo seeding is allowed only when `DEMO_MODE=true`:

```powershell
docker compose exec api python -m app.cli seed-demo
```

The interface must label the resulting organization and records as synthetic.
Do not enable demo seeding in a live organization.

## Operations

Run a high-priority collection through the supported CLI:

```powershell
docker compose exec api python -m app.cli collect --priority high
docker compose logs --since 30m api worker scheduler
```

Editors and administrators may request a quota-aware refresh from the channel
page. Requests are enforced server-side: one organization-wide request every
30 minutes by default, no more than two per user per hour or ten per day, and
only one active manual job. Repeated clicks join the existing job. An enqueue
response means accepted, not completed; verify the collection job, record
counts, quota cost, cursor, and last-success timestamp.

Owned Analytics collection is synchronous and manual whether triggered from
Settings or the API; inspect the returned channel/row/create/update counts and
audit record. It is not triggered by `python -m app.cli collect`.

Provider-mocked pagination, retry, quota exhaustion, deletion, idempotency, and
failed-write tests are release requirements and must not need Google
credentials. A live smoke test is a separate activation step and should use a
small, explicitly selected channel before enabling schedules.
