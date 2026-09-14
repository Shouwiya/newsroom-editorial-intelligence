# Isolated synthetic load testing

Double-click **Start Test Newsroom.cmd** in the repository root. It generates
20,000 explicitly synthetic videos across five synthetic channels, with mixed ages,
missing/single/multiple observations, unchanged counts, and raw count changes.
Allow time for fixture creation and the first development compilation.

- Test URL: http://127.0.0.2:4411
- Test login: `admin@demo.gnn.local` / `DemoPassword!123`
- Stop: double-click **Stop Test Newsroom.cmd**. This stops only tracked test processes.
- Live application: continues separately at its normal address. No live data is replaced.
- Custom size: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/newsroom-test.ps1 -Videos 50000`
  (100–100,000). Stop the current test instance before requesting a different size.

Every start creates a new `nei-stress-*` directory under Windows TEMP, containing
`synthetic.sqlite3` and process logs. The launcher prints its exact location. Stop
does not erase it. `logs/stress-test-processes.json` tracks only this instance.
The seed command refuses an existing file or a nonempty database. No `.env` file,
live SQLite database, YouTube credentials, or live history is rewritten. The separate
loopback host prevents test login cookies from replacing the normal browser session.
The web compiler cache and API ports are separate as well.

The fixture is for UI/load testing, not YouTube submission evidence. Channel names,
titles and provenance explicitly identify it as synthetic. It has no real thumbnails,
and cannot demonstrate actual YouTube collection reliability. No scheduler is started
for the fixtures; the demo worker can process explicit demo refresh requests. The
test instance has no configured YouTube API/OAuth credentials.

## Video check history

Open **Collection Health → Video check history** (`/system/observations`). The tenant-scoped,
paginated ledger shows last valid stored checks, raw changes between the last two
valid observations, missing comparisons, and age-policy collection eligibility.
Null/missing evidence is never represented as zero change. It is not an API-attempt
log: collection failures and quota/job status remain in Collection Health.

Ordinary available videos are eligible for statistics refresh within the configured
active horizon (currently 48 hours); active/upcoming live events are exceptions.
The interval varies by age (<6 hours, 6–24 hours, then the remaining active horizon).
The UI displays policy eligibility, not a guarantee of the next actual request;
worker availability, paused collection, bounded batches and quota can delay it.
The collector does not classify low-view videos as dead.

Administrators/editors can optionally start one-channel rechecks for one or two hours.
These reuse the existing authenticated, CSRF-protected manual refresh endpoint and
its organization scoping, quota, cooldown and rate limits. There is no new backend
scheduler. Requests are at least 31 minutes apart (longer if the configured cooldown
requires it), never overlap, pause while the tab is hidden, and stop on errors,
expiry, explicit Stop, or leaving/reloading the page. Already queued jobs are not
cancelled. Acceptance does not mean collection completed. Refresh the ledger after
the worker finishes to see newly stored evidence. This does not force old videos
outside the active horizon to be rechecked or recover historical counts that were
never observed.
