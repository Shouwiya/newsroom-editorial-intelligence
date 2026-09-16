# Beta classification and retrieval audit — 17 September 2026

## Bottom line

The report uses deterministic metadata rules, not a trained AI full-episode classifier. Synthetic videos are intentionally constructed around those rules. The search cross-encoder is a relevance reranker, not a clip/full classifier. Its scores are not classification confidence.

## 1. Exact implementation locations

- `apps/api/app/services/program_matching.py`: `evaluate_video_match`, `_schedule_applies`, `apply_automatic_match`, `manually_correct_match` identify the program.
- `apps/api/app/services/upload_classification.py`: `_rule_decision`, `evaluate_upload_classification`, `apply_automatic_classification`, `manually_correct_classification`, `run_classification_for_channel` identify the upload type.
- `apps/api/app/models.py`: `VideoProgramMatch`, `VideoUploadClassification` and associated rules/history persist decisions.
- `apps/api/app/services/beta_program_report.py`: `build_beta_program_report`, `episode_date_from_title`, `eligibility` construct fixtures and enforce beta report inclusion.
- `apps/api/app/services/beta_program_dataset.py`: `seed_program_dataset`, `stored_program_report` persist synthetic observations and assemble the current beta report.
- `apps/api/app/services/collection.py`: collection invokes automatic matching/classification only when derivation is allowed.
- `apps/api/app/api/upload_classification.py`: evaluate, manual correction and rule-management routes.
- `apps/api/app/services/stored_reports.py`: `_video_row` and report assembly consume persisted classifications for the real report path.

## 2. Does the generator prelabel videos?

It knows the intended type before generating each example. It creates program aliases/rules and titles containing markers such as `Clip` or `Full Program`, then actually calls the shared matching and classification evaluators. `seed_program_dataset` persists their returned decisions, not an independently learned prediction. Intended types also influence synthetic duration, delay and growth patterns.

Thus neither extreme is accurate: the report does not simply invent labels on read, but this is not a blind classification benchmark either. Seeding directly inserts evaluated match/classification records and does not exercise every history/review-queue side effect of the normal automatic-application functions.

## 3–5. Fields, priorities and thresholds

Program matching is restricted to active programs on the video's channel. In priority order it uses official playlist membership, exact normalized title alias, approved title contains/regex rules, then a contained alias supported by an expected upload window. Ambiguous candidates at the same priority remain unresolved. Text normalization includes Unicode normalization, case folding, punctuation handling and collapsed whitespace.

Schedule checks use publication timestamp, schedule timezone, effective dates, weekday and expected upload start/end, including midnight-crossing windows. A broadcast-time label alone is not an upload window.

Classification requires a stored program match. Approved active rules are evaluated in this order: playlist, title contains, title regex. A matching priority returns its configured type; conflicts at that priority produce unknown. Lower-priority contradictory rules are not combined with the winning rule. Playlist confidence 1 and title confidence .95 are constants, not calibrated probabilities.

Without an approved rule, exact alias + expected upload window + duration at least 1,200 seconds can suggest full program. Contained alias + structured title + expected upload window + duration at most 900 seconds can suggest clip. These are only suggestions: classification remains unknown/pending review, with .4 supporting confidence rather than confirmation. Manual classifications are preserved by automatic application.

Approved rules short-circuit these duration suggestions. Description, thumbnail, audio, transcript, face detection, views, LLM output and reranker scores are not classification inputs.

The beta report adds a separate inclusion check: one unambiguous supported title date must match the selected episode date; duration must be positive; full program must be 1,200–7,200 seconds inclusive; clip must be no longer than 1,800 seconds. Missing views exclude evidence. More than one otherwise eligible full upload excludes all full candidates rather than selecting the longest. These checks do not overwrite the stored type.

Examples of failure or conservative exclusion:

| Example | Consequence |
|---|---|
| 45-second `Full Program` teaser | Approved marker can store full; beta duration filter excludes it. |
| `Full Program available tonight` in a short promo | Contains rule can incorrectly classify full. |
| 60-minute upload mentioning `Clip` | Can store clip; beta excludes overlong clip. |
| Genuine 18-minute full show | Beta excludes it below 20 minutes. |
| Genuine 35-minute segment | Beta excludes it above 30 minutes. |
| Two legitimate full-program parts | Beta excludes both, without stitching them. |
| Wrongly assigned official playlist | Higher-priority playlist may override contradictory title evidence. |
| Urdu title or unfamiliar naming without configured rules | Often unknown rather than confidently classified. |

## 6–8. Synthetic versus real report path

| Stage | Synthetic beta | Real YouTube path |
|---|---|---|
| Inputs | Controlled fictional titles, dates, durations and snapshots | Collected public metadata and configured mappings |
| Decision engine | Shared evaluators during seeding | Shared evaluators during permitted collection/re-evaluation |
| Persistence | Seeded match/type records | Automatic/manual records and normal history/review behavior |
| Report read | Stored type plus dynamic beta eligibility/date/snapshot checks | Stored type; does not reuse all beta duration/title-date inclusion rules |
| Policy | Isolated synthetic DEMO provenance | External approval and existing deployment/organization derivation gates apply |

The beta report is not reclassifying videos on every GET. It selects stored observations at or before the report cutoff (bounded by now and the selected reporting date window), calculates totals and exclusions dynamically, and preserves unavailable totals as null. A label can become stale until re-evaluated. No YouTube API field directly supplies this application's full/clip classification.

Synthetic advantages include explicit English dates/type markers, exact program aliases, fixed five-channel coverage, predictable lengths and known episode relationships. Delays, repeats, missing full episodes, conflicting full candidates and corrections provide useful difficult examples, but they do not constitute measured real-world accuracy.

## Separate AI/retrieval audit

Sources: `apps/api/app/synthetic_transcripts.py`; `apps/api/app/services/synthetic_retrieval.py`, `synthetic_reranker.py`, `evidence_gate.py`; the retrieval/evidence/reranker evaluation scripts; `evaluation/retrieval-hard-v1.json`; saved `artifacts/synthetic-transcript-corpus-v1/reranker-test-v1.json`.

- The corpus is 20 stories across five fictional channels: 100 transcripts but only 20 independent story units. Each follows ten clean, 40-second segments with repeated roles and structure. It lacks ASR errors, Urdu/code-switching, uncertain timestamps, interruptions and real long-program complexity.
- Channel roles and correction positions repeat across stories. Explicit passages say contractor/budget/beneficiary information is absent. This makes abstention easier than naturally incomplete evidence, even though annotation files are not indexed.
- Titles/channel context expose clear topic/place identifiers. Facts recur across channels. About 200 chunks are a small, redundant search space, unlike thousands of near-duplicate evolving reports.
- The harder benchmark has 80 questions, 40 validation and 40 test, split by story. This prevents equivalent story coverage crossing tuning/test groups, but template/style regularities still cross that split. Questions are separately authored, not a blinded independent human benchmark.
- Reference annotations remain outside FAISS. Relevance is checked against expected source and segment coverage. Recall@k counts a hit among expected evidence, not completeness of every requested fact or comparison. There is no generated-answer factuality evaluation because no answer generator is implemented.
- Local BGE-small embeddings and normalized FAISS inner-product search retrieve candidates; the MiniLM cross-encoder jointly scores query/chunk pairs. These are relevance scores, not probabilities of answerability. Thresholds are selected on validation balanced accuracy, with documented tie-breaking, then frozen for test. A balanced synthetic answerable/unanswerable mix does not model production prevalence.
- Saved held-out results (not rerun for this UI change): FAISS Recall@1/@3/@5 = 95%/100%/100%; reranking = 90%/100%/100%. Similarity gate threshold .78478834 gave TP4/FP0/FN16/TN20; reranker threshold .41338267 gave TP14/FP4/FN6/TN16 (precision 77.8%, recall 70%, balanced accuracy 75%). Reranking improved one top result and damaged two. These are not real-news accuracy claims.
- Warm-cache latency excludes model loading and is not a cold-start or large-corpus production benchmark. The held-out set has already been inspected in prior phases; it is not a new blind test for later model choices.
- The website's `/api/ai-beta/search` reranks and returns results; it does not apply the offline evidence gate. Search results therefore do not promise that an answer exists.
- Crucially, the program-report fixtures do not have transcripts attached. The AI index covers the separate synthetic transcript corpus, not all newly generated program/clip videos. Search currently cannot validate their episode relationships.

## Added time/show controls

An administrator can use `+` beside the existing times, enter an HH:MM time and one show title per synthetic channel. `beta_report_slots.py` validates input and saves tenant-scoped configuration in existing Organization branding JSON, preserving other keys. CSRF and role checks apply; duplicate times and cross-tenant channel selectors are rejected. Maximum: 12 additional slots. No migration or real-data write is needed.

A custom slot maps an exact normalized canonical show title on the corresponding synthetic channel. Its time labels a report grouping; it does not automatically infer episodes, filter by upload clock time, create a Program or seed new videos. Unmapped shows correctly remain empty. Excel adds a separate reference-sized first-block worksheet for each custom slot, retaining the original three reference blocks and evidence sheet. Original column widths, row heights, merges and chart styling are reused, with chart-owned style/color parts to preserve native Excel compatibility.

## Verification and boundaries

Backend tests exercise persistence, normalization, tenant isolation, CSRF, authorization, duplicates, invalid input and audit records. Frontend tests exercise the form, normalized payload, selected-tab update, failed-save and read-only behavior. Playwright covers 1440/768/360 dark/light forms; the browser save response is intercepted to avoid leaving QA settings in the running demo, while backend persistence uses disposable databases. Native Excel opens both baseline and custom-sheet export read-only.

This feature does not train a classifier, add automatic program discovery, alter policy gates or fabricate observations for a newly entered show.
