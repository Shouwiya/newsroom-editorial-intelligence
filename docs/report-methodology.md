# Report methodology

## Report types

- **Daily:** the configurable preceding operating window, normally generated
  at a set `Asia/Karachi` time.
- **48-hour:** the preceding 48-hour operating window, available on-demand and
  through the configured `48_hour` or `daily_and_48_hour` cadence.
- **Weekly:** a seven-day window accepted by the report service/CLI, without a
  scheduled strategy-specific template.

Every report stores its UTC coverage start/end, generation time, report type,
renderer version, content/evidence payload, channel freshness summary, local
artifact location, recipients, and delivery state. Source provenance is kept on
video/evidence rows, and methodology records whether current live-YouTube
policy authorization is required to access the report. The scheduler uses the
organization's local reporting time and an idempotent cadence boundary;
regeneration creates a new report row without replacing historical rows.

## Inclusion and comparison

Uploads are included by actual publication timestamp. Statistics are selected
at a documented report cutoff and never replaced by a later lifetime total.
Comparable-age metrics use the tolerance and minimum sample rules in
`scoring-methodology.md`. Missing and hidden fields remain missing.

The current `report-v1` is a point-in-window evidence report, not a completed
period-over-period analytical comparison. It uses the latest valid snapshot
whose source matches the video's canonical provenance and that was observed no
later than the cutoff; that lifetime total must not be described as views
gained during the report window. “Monitored” always refers only to configured
channels.

## Current report-v1 content

1. Deterministic executive count of monitored uploads, active channels,
   alerts, and recommendations intersecting the window.
2. Per-channel upload count, observed lifetime views at cutoff, missing
   snapshots, and provenance.
3. Up to ten videos ordered by their latest qualifying observed views.
4. Up to ten recent recommendations whose generated/validity interval
   intersects the report window and whose status is `recommended`, `accepted`,
   or `in_production`, with action, confidence, deadline, status, and an
   evidence sample. `published`, `measuring`, `completed`, `rejected`, and
   `expired` rows are outcome/closed states and are excluded.
5. Active alerts, source/demo warnings, freshness, and methodology limitations.

Owned Analytics snapshots, period-over-period deltas, model narratives, and
hosted language summaries are not included in the current report renderer.

## Artifacts and delivery

The canonical artifact is responsive, print-friendly HTML. CSV contains the
report's video table and provenance columns. When `REPORT_STORAGE_PATH` is set,
both are written atomically to the local filesystem; the API also serves print
HTML and CSV directly. No PDF renderer or S3/object-storage adapter is included.

If active channel/video provenance, recommendation evidence, or alert evidence
requires the live-YouTube policy gate, generation requires both deployment
authorization and current organization acceptance. Removing acceptance
immediately makes report detail, print HTML, CSV export, and email delivery
return 409 `report_live_data_policy_blocked`; SMTP is not contacted and the
delivery row is not changed. The archive list omits policy-dependent rows after
revocation and does not search their stored content. Demo/manual-only reports
remain available. Legacy/external rows without the explicit methodology marker
and without recognizable row provenance fail closed as policy-dependent;
regenerate or explicitly classify them under a reviewed migration. This access
gate does not delete already written local artifact files, which remain part
of the separate host-access and lineage-deletion boundary.

SMTP delivery is disabled until host, port, TLS mode, sender, credentials, and
recipients are configured and tested. The current report row stores recipients
and final delivery status; it does not persist SMTP response text or an attempt
ledger. Slack, Teams, Telegram, and similar delivery integrations are not
implemented. Production startup requires TLS whenever SMTP is configured and
validates paired host/sender and username/password settings; STARTTLS uses the
platform's verified default certificate context.

## Generation commands

Generate a daily report:

```powershell
docker compose exec api python -m app.cli generate-report --type daily
```

Inspect the worker and scheduler:

```powershell
docker compose logs --since 30m api worker scheduler
```

An Analyst, Editor, or Administrator can synchronously create a report with
`POST /api/reports/generate`; successful creation does not deliver it. Confirm
its local artifact location/freshness and invoke the separate delivery endpoint
only when SMTP is configured. A failed generation does not mutate earlier
reports. API report creation and its audit record commit atomically; the CLI,
seed path, and scheduler explicitly commit their own report transaction.

## Report acceptance

Fixture-based report tests need no live credentials and cover report
generation, source warnings, local artifacts, CSV, and delivery states. Live
SMTP remains credential-gated; owned-analytics sections, hosted summaries,
period comparisons, PDF, and weekly strategy templates are not implemented.
