# Clip and Full-Program Classification

Upload classification is separate from YouTube event type. Each stored video may be classified
as `clip`, `full_program`, `unknown`, or `excluded`.

Automatic decisions require an administrator-approved Program Registry rule. Approved playlist
rules run before approved title contains or bounded-regex rules. Conflicting rules return
`unknown` and create a review item. The service does not use fuzzy or semantic matching.

Program aliases, title structure, effective upload windows, and duration are retained as
supporting evidence when no approved rule applies. They may suggest a review direction but never
silently classify the video. Duration is never sufficient by itself.

Manual administrator corrections store the reviewer, basis, confidence, timestamp, and history,
and automated reruns do not overwrite them. Unknown results and multiple same-program/date full
uploads are synchronized into the administrative review queue. No fixed clip count is imposed.

Classification runs over stored data and consumes zero YouTube API quota. Deleted, private, or
unavailable videos keep their stored classification and evidence for later reporting; their
availability remains a separate source field.
