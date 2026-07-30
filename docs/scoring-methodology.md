# Scoring methodology

GNN distinguishes public source facts, transparent calculations, editorial
input, and model estimates. Derived metric records include provenance,
observation window, sample size, thresholds, and known limitations; raw/list
responses expose the source and freshness fields relevant to their schema.

## Transparent metrics

- Video age: `observation_time - published_time`.
- Lifetime views/hour: `views / max(age_hours, 0.5)`. It is flagged low
  confidence for very young videos.
- Windowed velocity: `(views_b - views_a) / hours_between(a, b)`.
- Acceleration: recent comparable-window velocity minus the preceding
  comparable-window velocity.
- Public engagement: `(likes + comments) / max(views, 1)`. This is interaction,
  not viewer satisfaction.
- Channel-relative ratio: observed views at age *t* divided by the channel's
  median historical views at a comparable age. The current baseline requires
  at least five comparable videos.
- Share of monitored attention: a channel's views on videos published in the
  chosen window divided by the configured set's equivalent views. It does not
  represent all YouTube.
- Topic saturation: distinct monitored channels and uploads covering a
  canonical topic within a configured window.

Snapshots are matched to a requested age only inside an explicit tolerance.
The system does not invent a one-hour measurement and the current calculation
path does not interpolate missing observations. The snapshot schema retains an
`estimated` flag so any future estimation can remain explicit.

## Momentum baseline

The deterministic baseline combines recent velocity change and comparable-age
channel performance, evaluated in this order:

- `insufficient_data`: fewer than two valid snapshots.
- `breakout`: channel-relative ratio is at least 1.75 and recent velocity is
  positive.
- `accelerating`: the difference between the latest and preceding interval
  velocities is greater than both 10 views/hour and 25% of the preceding
  interval velocity.
- `emerging`: the video is at most six hours old and recent velocity is
  positive, after the earlier checks do not match.
- `underperforming`: channel-relative ratio is below 0.60.
- `slowing`: the velocity difference is below -10 views/hour.
- `stable`: none of the preceding rules matches.

The current `baseline-v1` thresholds are code-versioned constants included in
the explanation payload (for example breakout ratio 1.75 and underperformance
ratio 0.60). They are not organization-editable and are not claims of
causality.

## Recommendations

The deterministic evidence builder requires a measurable development, a GNN
coverage gap or workflow issue, relevant monitored examples, a useful deadline,
and a measurable outcome. Suggested titles are directions constrained by
editor-supplied verified facts. Recommendations always state unavailable
competitor metrics and use ranges rather than point forecasts. The supported
`requested_outputs` values are `title_directions`, `thumbnail_brief`, and
`publication_window`; omitted outputs are stored as empty/not-requested.
`preferred_format` replaces the default format direction, while an
`editorial_angle` is appended to the action and grounds the first title.

For live YouTube API Data, new metric generation and direct per-video derived
fields are disabled unless the deployment sets the policy flag/timestamp and
the organization records a reviewed policy reference plus administrator
acceptance. Video list/export ordering and filters follow that gate, and
persisted recommendation content/outcomes, topic analytics, policy-tagged
alerts, and API-served reports are suppressed after acceptance removal. Stored
list-filter membership and host-level report artifact files are not yet fully
retracted; see the explicit production blocker in `compliance.md`. Technical
gates are still not platform or legal permission.
Any future predictive model must use chronological train/validation/test
splits, rolling backtests, channel/topic cold-start segments, baseline
comparisons, calibration, and a version registry. No random future-leaking
split is permitted.
