# Deterministic Program Matching

Video-to-program matching is intentionally conservative and uses stored data in this order:

1. active membership in a Program Registry official playlist;
2. an exact approved alias after Unicode, case, punctuation, and spacing normalization;
3. an administrator-approved contains phrase or bounded regular expression;
4. an approved alias contained in the title plus an explicit effective upload window;
5. an unresolved result requiring review.

Multiple candidates at any stage remain unresolved. The service does not use edit distance,
fuzzy matching, embeddings, semantic grouping, or policy-gated derived intelligence.

Every result stores its method, confidence, evidence, timestamp, and review status. Automated
reruns are idempotent and preserve administrator corrections. Manual corrections append a
history record with the reviewer and basis. Program alias, schedule, and match-rule changes
re-evaluate affected stored videos; this uses no YouTube API quota.

Only registered official program playlists may be confirmed as playlist evidence. Collection
can record observed membership when that evidence is available, but matching itself never
performs an additional YouTube request.
