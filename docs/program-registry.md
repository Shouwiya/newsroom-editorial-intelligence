# Program Registry

The Program Registry stores editable newsroom identity and schedule evidence for each
configured channel. It does not call YouTube, modify collected videos, or consume API
quota.

## Data model

- `programs` stores the canonical name, optional official playlist, active state,
  newsroom notes, actor provenance, and timestamps.
- `program_aliases` stores exact approved English, Urdu, mixed, or other-language
  variants as separate records. The canonical name is also stored as an alias.
- `program_hosts` stores optional host names as separate records.
- `program_schedules` stores broadcast days, slot, timezone, effective dates, expected
  upload window, and notes. Retaining non-overlapping effective periods preserves slot
  changes over time.

Names are Unicode-normalized only for equality checks. Display text remains unchanged.
Canonical names and aliases cannot be ambiguous between two programs on the same
channel. Schedule periods cannot overlap on the same broadcast day.

## API and administration

- `GET /api/programs` lists entries and supports `q`, `channel_id`, `slot`, and `active`.
- `POST /api/programs` creates an entry.
- `GET /api/programs/{id}` returns one entry.
- `PATCH /api/programs/{id}` edits identity, schedules, playlist, notes, or state.
- `POST /api/programs/import-known` idempotently imports the supplied 7 PM, 8 PM, and
  10 PM initial groups only for channels already configured in the organization.

Mutations require an administrator, CSRF validation, and produce audit-log records.
The known-group import never creates channels and reports missing channel groups so an
administrator can decide whether to configure them separately.
