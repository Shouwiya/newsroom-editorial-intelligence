# Quota and operating-cost budget

## Purpose

Quota is a shared operational constraint for the configured Google project.
The implementation tracks and checks it globally; it must never be evaded with
multiple disposable projects, identity rotation, or hidden retry loops.

## Implemented quota ledger

`quota_usage` stores one row per Pacific-time quota day and endpoint, with
cumulative units and request count. The implemented endpoint cost table assigns
one unit to `channels.list`, `playlistItems.list`, `videos.list`, and
`search.list`. Confirm those values against Google's [current official quota
calculator](https://developers.google.com/youtube/v3/determine_quota_cost)
before live activation because Google can change costs.

The service computes:

```text
remaining = configured daily quota - recorded units
```

Before an official channel collection starts, the service conservatively
checks estimated cost for channel resolution, bounded playlist traversal,
discovered-video detail pages, and age-tier refresh batches. Each dispatched
provider request then records its actual endpoint cost, including retries and
pagination. On PostgreSQL, a transaction-scoped advisory lock serializes the
daily global budget check/update so parallel organizations cannot independently
spend the same remaining units.

This release does not persist a separate in-flight reservation row, per-job
quota allocation, or emergency-reserve balance. A transaction that later rolls
back may also roll back its quota row, so the ledger is a conservative
application guardrail rather than a provider-billing reconciliation system.

## Reset and thresholds

The quota date and reset are calculated in `America/Los_Angeles`, including
daylight-saving changes. The API reports the corresponding UTC reset instant.
`YOUTUBE_QUOTA_WARNING_PERCENT` and
`YOUTUBE_QUOTA_CRITICAL_PERCENT` are set to 75 and 90 in `.env.example`; if
both variables are omitted, the application settings defaults are 80 and 95:

- below warning: `normal`;
- at or above warning: `warning`;
- at or above critical: `critical` and quota status is marked degraded;
- a low-priority job whose projection reaches critical is deferred;
- any job whose estimate exceeds recorded remaining units is rejected.

The workflow evaluator emits organization-scoped warning/critical alerts for
every organization when the global quota crosses a threshold. Identical alerts
are suppressed for `ALERT_COOLDOWN_MINUTES` (120 minutes by default), not
permanently.

There is also a separate application-side
`YOUTUBE_SEARCH_DAILY_LIMIT` (default 100 calls). Routine known-channel
tracking does not call `search.list`.

## Collection cost shape

Each public collection cycle currently includes:

1. one `channels.list` request, because channel metadata and the uploads
   playlist are refreshed every cycle;
2. up to four `playlistItems.list` pages for the initial backfill; an
   incremental walk starts at ten pages and a pending-backlog cursor can expand
   later scans by ten pages at a time, up to 50 pages (2,500 playlist IDs),
   then fails closed without advancing the stored high-water cursor if the old
   boundary is still absent and another page exists;
3. `videos.list` requests in batches of at most 50 for discovered and
   age-tier-due known video IDs.

Known-video refresh defaults are 20 minutes (under 6 hours old), 90 minutes
(6–24 hours), 210 minutes (24–48 hours), 540 minutes (2–7 days), and 1,440
minutes for older videos. One cycle selects no more than
`MAX_REFRESH_VIDEOS_PER_CYCLE` (default 500) per channel.

Capacity plans must therefore include channel refresh on every cycle, bounded
playlist pages, video batches, retries, and a safety margin. “Twenty channels”
is not itself a safe capacity assumption.

## Operator checks

The authenticated `/api/system/quota` endpoint returns the global day, used,
limit, remaining, percentage, status, reset, search calls remaining, and
per-endpoint units/requests.

```powershell
docker compose logs --since 24h api worker scheduler |
  Select-String -Pattern 'quota|deferred|rate_limit'
```

For an authenticated Analyst, Editor, or Administrator session:

```powershell
Invoke-RestMethod `
  -Method Get `
  -Uri 'http://localhost:8080/api/system/quota' `
  -WebSession $session
```

Do not repeatedly run manual collection when blocked. Correct the credential
or configured limit, wait for the reported reset, and retry once the cause is
understood.

## Monetary cost visibility

`/api/system/costs` reports the configured monthly operating/model budgets,
current YouTube quota usage, and report count. Hosted-model tokens, SMTP cost,
storage bytes/requests, and worker CPU are explicitly uninstrumented or
cost-unknown; the API does not infer a monetary total.

The current pilot defaults to deterministic analysis, local report storage, and
disabled SMTP. Budget settings are guardrail metadata, not invoices and not a
complete provider-cost enforcement system.
