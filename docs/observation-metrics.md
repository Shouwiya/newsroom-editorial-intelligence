# Observation-based view performance

View-performance fields are calculated independently from valid, source-matching database
snapshots. They are not YouTube-provided metrics and do not consume API quota when read,
sorted, or exported.

The Video Explorer uses sustained pace over a rolling one-hour target as its default sort.
Recent pace over 15 minutes is a short-term launch signal. Raw view gains use rolling six-
and 24-hour targets. Each result includes the actual observation duration and a status:
`available`, `provisional`, `unavailable`, or `source_correction`.

## Window rules

| Metric | Target | Minimum interval | Preferred tolerance | Maximum tolerance |
| --- | ---: | ---: | ---: | ---: |
| Recent pace | 15m | 5m | +/-3m | +/-10m |
| Sustained pace | 1h | 30m | +/-15m | +/-30m |
| Views gained | 6h | 4h | +/-45m | +/-2h |
| Views gained | 24h | 20h | +/-2h | +/-4h |

The closest eligible stored observation is used. A result outside the preferred tolerance is
provisional. A result outside the maximum tolerance, or below the minimum interval, has a
null value and an explicit reason. Duplicate timestamps are resolved deterministically and
zero-length intervals are not calculated. Negative changes remain visible as source
corrections and are not described as negative audience activity.

## Publication-age checkpoints

The 6h, 12h, 24h, and 48h checkpoints use tolerances of 90 minutes, two hours, three hours,
and six hours respectively. Values in the outer half of a tolerance are provisional. If no
stored observation falls within the tolerance, the checkpoint is unavailable; no exact value
is interpolated or fabricated.

Video age buckets are `0_1h`, `1_3h`, `3_6h`, `6_12h`, `12_24h`, `1_3d`, `3_7d`, and
`7d_plus`. CSV exports include the calculated values, statuses, actual window durations,
checkpoint values, age bucket, and a calculation-basis label.
