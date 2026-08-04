# Public YouTube video event classification

The collector stores event type, lifecycle state, and the source of the type decision as
separate fields. This distinction matters because the public YouTube Data API exposes live
event lifecycle details but does not provide a documented, reliable field that always
distinguishes a livestream from a prerecorded Premiere.

Event types are `standard`, `short`, `livestream`, `premiere`, and
`live_event_unconfirmed`. Lifecycle states are `not_applicable`, `upcoming`, `in_progress`,
and `completed`. Classification sources are `api_confirmed`, `admin_confirmed`, `inferred`,
and `unconfirmed`.

## Public API evidence

The collector requests `snippet.liveBroadcastContent` and the available
`liveStreamingDetails` fields, including scheduled, actual start, actual end, and concurrent
viewer values. Those fields establish lifecycle state. On their own they do not establish
whether the event is a livestream or a Premiere, so newly collected live-event records are
stored as `live_event_unconfirmed` and sent to administrator review.

Titles, tags, words such as "live" or "premiere", and emoji are never treated as definitive
event-type proof. Administrators can confirm `livestream` or `premiere`; the application
records the reviewer, time, note, and audit history. A disputed decision can be reopened.

## Shorts evidence

The public API does not expose a definitive Shorts boolean. The collector uses conservative,
auditable supporting signals: an explicit Shorts marker in title, description, or tags; or
portrait thumbnail metadata combined with an eligible duration. Duration alone never turns a
regular upload into a Short, and the source remains `inferred`.

## Backfill and compatibility

The schema migration deterministically maps legacy lifecycle values to the new state field.
Legacy records previously labelled `livestream` or `premiere` are marked for review and
treated as type-unconfirmed unless an administrator subsequently confirms them. Existing
format filter values remain accepted, while explicit event type, state, source, and review
filters are also available. The backfill uses stored fields only and consumes no YouTube API
quota.
