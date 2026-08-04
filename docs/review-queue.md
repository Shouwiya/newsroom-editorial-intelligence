# Administrative Review Queue

The review queue stores deterministic exceptions and editorial proposals separately from
canonical Program Registry data. Approving an item records the decision and its audit history;
it never applies a proposed alias, host, name, or schedule automatically.

Stored-data synchronization creates review items for unresolved program matches, ambiguous
livestream-versus-Premiere evidence, and matched uploads outside explicit effective upload
windows. The operation is idempotent and consumes zero YouTube API quota. It resolves open
items when their source condition disappears and reopens source-resolved items if it recurs.

Editors and administrators may propose aliases, possible program names, host or slot changes,
duplicate full-program candidates, and uncertain clip/full-program classifications. Automatic
detection for the last two depends on the Phase 7 classification model and is not fabricated.

Only administrators may approve, reject, edit and approve, defer, or reopen an item. Every
transition stores the prior and next status, actor, note, edited proposal, and timestamp. Closed
decisions remain queryable. Tenant validation ensures supplied channel, video, and program
targets belong to the same organization and channel.
