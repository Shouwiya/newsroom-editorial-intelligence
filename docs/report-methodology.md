# Stored-data report methodology

## Basic reporting boundary

`report-v2` is the launch-safe reporting path. It reads only records already
stored in the application database and makes zero YouTube, OAuth, SMTP, model,
or other provider requests while generating a report. Set
`BASIC_REPORTING_ENABLED=true` (the default) to make it available.

Basic reporting is independent of the advanced YouTube-derived-intelligence
gate. It remains available when all of these are false:

- `ADVANCED_DERIVED_INTELLIGENCE_ENABLED`
- `AI_TOPIC_CLUSTERING_ENABLED`
- `AI_VIDEO_CLASSIFICATION_ENABLED`
- `AI_RECOMMENDATION_PHRASING_ENABLED`
- the legacy `ADVANCED_DERIVED_METRICS_ENABLED` gate

Basic reports may contain stored original metadata, stored public lifetime
totals, direct source links, deterministic Program Registry mappings, stored
clip/full/unknown classifications, channel freshness, and differences between
stored observations. They do not contain AI topic inference, model-generated
classification, recommendation phrasing, causation claims, revenue estimates,
unique reach, audience demographics, or guaranteed outcomes.

## Report types and inputs

- **Daily:** the previous 24 hours ending at the supplied cutoff or generation
  time.
- **48-hour:** the previous 48 hours.
- **Weekly:** the previous seven days.
- **Custom:** an explicit UTC start/end window up to 31 days.
- **Broadcast slot:** one `Asia/Karachi` calendar day plus an effective-dated
  Program Registry broadcast time.

Every type may select active monitored channels and one of `current`, `6h`,
`12h`, `24h`, or `48h` view checkpoints. Leaving channels unselected includes
all active monitored channels. Inactive channels are not included.

## Persisted snapshot semantics

Each generation creates a new immutable report row. The row stores:

- normalized generation configuration;
- UTC coverage start/end and data cutoff;
- report and snapshot-schema versions;
- channel coverage and freshness evidence;
- the exact video, mapping, classification, checkpoint, and observation values
  rendered at generation time;
- printable HTML and normalized CSV content;
- approval and delivery state; and
- an optional source-report ID when regenerated.

Regeneration uses the stored configuration and creates a new report. It never
overwrites the prior snapshot. Approval changes workflow metadata only; it does
not recalculate or mutate snapshot content.

## Views and movement

`Current views` is the latest valid snapshot matching the video's canonical
provenance and observed no later than the report cutoff. It is a public
lifetime total, not views gained during the report period.

6-hour and 24-hour movement use two stored observations and the tolerance rules
in `observation-metrics.md`. Missing or out-of-tolerance observations remain
unavailable. Negative differences remain labeled source corrections and are
not interpreted as negative audience activity.

Program totals use the selected current/checkpoint value:

- clip views: sum of mapped `clip_chunk` uploads;
- full-program views: sum of mapped `full_program` uploads; and
- combined upload views: sum of all mapped uploads with a qualifying selected
  value.

Combined upload views may count the same viewer across multiple uploads. Never
describe this value as reach, unique viewers, or total audience.

## Program and incomplete-mapping behavior

Slot reports select active Program Registry schedules whose weekday,
effective dates, and broadcast time match the requested date/slot. Reports
retain original YouTube titles and direct links. A missing Program Registry
match or upload classification does not block the report: the row appears in
`Unassigned uploads` or as `unknown`, with its stored review state.

Program/channel ranking is deterministic within the snapshot and uses the
selected checkpoint total. Programs with no qualifying uploads remain visible
for slot completeness but do not receive a rank.

## Freshness

The report records generation time, latest system collection activity, latest
successful channel refresh, fresh/overdue/missing active-channel counts, and a
per-channel reason. Overdue status uses each channel's configured cadence
multiplied by the configured stale grace factor. A recent global collection
does not make an overdue channel look fresh.

## Artifacts, approval, and delivery

The printable HTML and normalized CSV are generated from the persisted report
snapshot. CSV cells beginning with spreadsheet formula characters are escaped.
When `REPORT_STORAGE_PATH` is configured, artifacts are written atomically.

Editors and administrators can approve or return a report to draft. SMTP is a
separate, credential-gated delivery step; generation never requires SMTP and
does not send automatically.

## Legacy reports and compliance gates

`report-v1` rows retain their original fail-closed policy behavior. A legacy
row marked as policy-dependent can be hidden or blocked after policy
revocation. `report-v2` basic stored-data rows carry both
`snapshot_schema_version=stored-report-v2` and an explicit
`requires_live_youtube_policy=false` methodology marker. These markers apply
only to the bounded basic fields above; they do not authorize advanced
intelligence.

The platform treats advanced live YouTube-derived intelligence as unavailable
until runtime configuration, organization acceptance, use-case evidence, and
the repository's compliance review requirements are satisfied. Basic report
availability does not assert that an advanced use case is approved.
