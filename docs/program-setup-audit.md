# Program setup and daily-report audit — 27 October 2026

Scope: inspect the reference and current path, then improve structured setup only.
No new classifier, collection, report totals, live YouTube policy gates or model training.

## Reference scope

Read directly from `reference/SM Analytics.xlsx`, sheet `M - Th`, headers B1:F1,
B21:F21 and B39:F39. The workbook remains unchanged.

| Slot | GNN | Geo | ARY | Samaa | Dunya |
| --- | --- | --- | --- | --- | --- |
| 7 PM | Khabar Hai | Report Card | The Reporters | Straight Talk | Nuqta e Nazar |
| 8 PM | LWDSM | Capital Talk | Off the Record | Nadeem Malik | On the Front |
| 10 PM | News Edge | Shahzaib Khanzada | Khabar | Red Line | Kamran Khan |

The sheet contains chunk rows, a full-program row, view sums and summaries. It does
not supply video IDs, ground-truth episode relationships, typical durations or
playlists. Its sheet name suggests Monday–Thursday, not verified current schedules.
Do not fabricate missing settings or treat this historical sheet as current ground truth.

## Current path and gaps

- `models.py`: Program, ProgramAlias, ProgramHost, ProgramSchedule already hold
  tenant/channel identity, aliases, playlist, days, slot, timezone and effective periods.
- `api/programs.py`: GET/POST/PATCH registry endpoints; administrator + CSRF for writes;
  `services/program_registry.py` validates channel ownership, names, playlists and schedules.
  The known-group import expands some workbook shorthand (LWDSM, Nadeem Malik,
  Shahzaib Khanzada, Kamran Khan). It is a preset, not a workbook parser. Confirm aliases.
- `services/program_matching.py:evaluate_video_match`: channel-scoped playlist,
  alias/rule and schedule evidence for program identity. Identity is not episode type.
- `services/upload_classification.py:evaluate_upload_classification`: existing production
  rules; duration/window evidence only suggests types. These routines are policy-gated.
- `services/beta_ml_classification.py`: separate synthetic-only frozen ML adapter and
  stored predictions. No real-video accuracy is established by setup changes.
- `services/beta_program_dataset.py:stored_program_report`: reads stored predictions;
  ML-only report mode excludes non-ML rows. Groups dates using title dates or publication
  fallback (plus the existing local synthetic-date shift). Duplicate full candidates and
  ambiguous mappings remain excluded. Grouping dates are not verified broadcast dates.
- Fixed beta slots currently rely on dataset markers in Program.notes. Custom report
  slots match channel + normalized program name. Adding a registry entry does not generate
  observations, create a report slot, rerun the frozen ML model, or identify missing parents.
- `services/beta_report_slots.py`: the beta + time button stores five-channel report
  headings in Organization.branding. It is not the identification registry.
- `beta_report_export.py`, `beta_report_template.py`, `scripts/export-program-report.mjs`:
  export the report into the reference layout. No workbook modifications in this task.

## Implemented setup

- Reports links directly to `/programs#new-program`; the existing + time control remains
  labelled as report grouping, distinct from identification setup.
- Program form exposes aliases, playlist and structured schedules without hiding them
  under Advanced. Days are explicit checkboxes; time/date/numeric inputs are typed.
- Removes the duplicate simple-time input that could overwrite a detailed schedule.
  New schedules do not silently assume Monday–Thursday. Effective-dated history remains.
- Adds optional `typical_duration_min_minutes` / `typical_duration_max_minutes` to Program,
  API create/update/read/candidate approval, form submission and read-only details.
  Whole minutes 1–1440; blanks remain null; partial PATCH checks retained bounds.
- Duration hints are saved configuration only in this step, NOT new classifier rules.
  Existing matching, ML feature versions and report inclusion logic are unchanged.
- Existing role, CSRF, tenant scoping, auditing and theme styles are reused.
- Browser save/reload testing exposed an existing alias/host unique-key collision on
  whole-form edits. Registry updates now retain unchanged alias/host rows and reconcile
  additions/removals instead of deleting/reinserting every row. Repeated saves are tested.

## Database deployment

Migration `20261027_0017` adds two nullable columns; existing records keep null values.
Run `alembic upgrade head` against the intended migrated database before deploying this
code. This task tests migrations on disposable databases, not the permanent local database.
Older synthetic beta databases created with `create_all` may have no Alembic version;
do not blindly stamp them or run all migrations over existing tables. Back up and inspect
their schema before bringing them under migrations. Fresh disposable databases work directly.

## Verification

- Full backend: 354 passed (retrieval environment); one upstream AnyIO deprecation warning.
- Full frontend: 259 passed with two workers. The first default-parallel run had one
  timeout in the existing beta report test; the complete rerun passed without changing timeouts.
- Typecheck, lint, mypy, Ruff and formatting checks passed.
- Chromium create/edit/reload workflow passed against disposable data. Layout checks
  and screenshots covered 1440, 768 and 360 pixels in dark and light themes; desktop-dark
  and mobile-light screenshots were visually inspected. No horizontal overflow detected.
- Clean disposable SQLite migration chain and Alembic drift check passed; migration
  upgrade/downgrade preserves existing rows in its regression test.
- Canonical verifier remains blocked at npm audit: Next.js critical, sharp high and
  source-map-js high advisories. These were not bypassed or upgraded in this scope.
- Permanent database and reference workbook were not modified. No commit or push.

## Next boundary

Obtain real labelled reports/uploads. Then separately implement and evaluate reliable
broadcast-date/parent matching, connecting configured duration hints to a validated
classifier and automatic report scheduling. Do not call this configuration change an
accuracy improvement or automatic daily-report completion.
