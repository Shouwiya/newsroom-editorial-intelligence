# Newsroom Editorial Intelligence

An independent competitive-video intelligence and newsroom decision-system
prototype. It is not sponsored, owned, or officially commissioned by Gourmet
News Network or any other configured customer workspace.

This repository implements an evidence-first newsroom workspace: official
YouTube collection, metric snapshots, comparable-age analysis, quota-aware
jobs, editorial recommendations, outcome accountability, alerts, and
scheduled/on-demand daily and 48-hour reports. Public competitor metrics,
workspace-authorized analytics, derived intelligence, manual inputs, and synthetic
demo records remain separate and visibly attributed.

The current release has immutable Alembic revisions `20260729_0001`,
`20260730_0002`, and `20260730_0003`. It includes session-version revocation,
local-account password change/reset paths, the OAuth
connect/refresh/revoke/review lifecycle, and a bounded manual owned-channel
Analytics collection endpoint. Cloud report storage and automated
owned-analytics scheduling are not implemented.

## Private AI classifier demo — real metadata

**Development checkpoint (17 December 2026):** the beta now includes the real-data
daily report and channel-specific evidence work described in the
[program evidence register](docs/program-evidence-register.md), including a separate
[Off the Record case study](docs/ary-off-record-evidence.md). Private source snapshots,
labels, databases and trained model artifacts are not included in Git. Real metadata
expires after 30 days and must be refreshed; copying an old snapshot does not renew it.
The latest production build compiled but stopped at Next.js's security guard.
Upgrade affected dependencies and re-run the security checks before public deployment;
this upload is a beta source checkpoint, not a security-cleared production release.

Double-click **Launch AI Website Beta.cmd** and open `http://127.0.0.3:4421/reports`.
The existing website now has **Excel report demo** and **Real-data AI review** tabs.
The original synthetic worksheet and `.xlsx` download remain separate from real
predictions. The optional standalone screen remains at `http://127.0.0.1:4441/`
via **Launch Private AI Demo.cmd**, which also generates result files if missing.
The research view applies the frozen BGE + LightGBM classifier
to 5,415 saved real uploads from 22–28 October 2026 PKT. It includes class probabilities, proposed
program/episode groups, unresolved inboxes, filters and a prediction/review CSV.
It does not change the official site, production gates or databases. The model
was trained/calibrated on synthetic metadata: **real-data accuracy is not measured**.
See [scope, launch instructions and limitations](docs/private-classifier-demo.md).
Program-specific observations and pending checks are tracked in the
[program evidence register](docs/program-evidence-register.md).
For the separate, label-gated real-data training preparation, see
[real clip/full training](docs/real-upload-training.md). No real-trained model has
replaced the current demo yet.
The [GNN playlist experiment](docs/playlist-grouping-research.md) adds optional
playlist-assisted show matching and tentative episode links using cached real
evidence for all three reference GNN shows: Khabar Hai, LWDSM and News Edge.
Official playlists were discovered and ownership checked via the API; overlapping
lists are deduplicated. It leaves the model's clip/full predictions unchanged.
The real-data tab also provides a daily reference-layout preview, one-day `.xlsx`
downloads and all seven daily workbooks in a ZIP. Missing program/episode matches
remain blank; all filled real-data values are explicitly unverified predictions.
In real-data Excel downloads, blue underlined chunk/full-program counts open the
corresponding YouTube upload. Numeric formulas, sums, charts and reference cell
sizes are preserved. Blank/total cells and synthetic records have no video links.
The on-screen real worksheet uses the same blue YouTube links. Its separate
"Inspect upload evidence" disclosure retains matching notes and model details.

## AI Beta demo — synthetic transcript retrieval

**Real-data report pilot:** use **Launch Real Report Demo.cmd**, then open
`http://127.0.0.4:4431/reports`. This separate instance contains 2,500 real API
uploads across five channels, raw evidence and CSV export. Program/episode/type
assignments remain unconfirmed; it does not claim trained real-data classification.
The synthetic demo below is preserved separately. See [real report demo](docs/real-report-demo.md).

For the bounded real-metadata preparation step, see
[report metadata pilot](docs/metadata-pilot.md): 500 videos per reference channel,
2,500 total, isolated SQLite and Excel-readable CSV/JSON exports with a separate
blank labeling sheet. It does not fetch videos, train a model or enable real-data
classification. The synthetic AI website below remains unchanged.

An isolated local experiment: **100 fictional videos, five fictional channels, 20 overlapping
stories and 1,000 timestamped transcript segments**. Includes competing framing, corrections
and deliberately missing facts. No copied YouTube transcripts or live records are used.

**Local beta only:** the 29 October canonical check passed both npm lockfile audits,
but stopped at the installed `.venv` Python vulnerability audit (48 findings across
10 packages). The retrieval environment does not have the audit extra installed.
Do not treat this snapshot as a security-cleared public deployment.

Implemented: BGE-small embeddings, FAISS top-10 retrieval, local MiniLM cross-encoder reranking,
content-aware caches, stale-index checks and validation-calibrated evidence-gating experiments.
**Not implemented:** generated answers, a chatbot UI, LangGraph or production AI deployment.

### Launch on Windows

**Website version:** after the setup below, double-click **Launch AI Website Beta.cmd**.
Open `http://127.0.0.3:4421/ai` and sign in with `admin@demo.gnn.local` /
`DemoPassword!123` (local synthetic beta credentials only). The same website shell includes
Today, Competitors, Video Explorer and Reports plus **AI Lab · Synthetic** in the sidebar.
This reuses the application code rather than maintaining a divergent copy.

The beta API listens on loopback port 4420; its website uses host 127.0.0.3 and port 4421,
separate browser cookies, `.next-ai-beta` output, and `data/ai-website-beta` storage. It creates
100 fictional videos/transcripts and simulated view observations, including deliberate gaps.
Dashboard publication times are relative to first creation; transcript scenario dates remain
fictional. No collector is launched, so fixtures do not pretend to be continuously refreshed.
Existing fixtures persist across launches; no live database is seeded or migrated.

**Reports now uses stored synthetic videos**, not a disconnected preview. The beta adds seven
days of program/clip scenarios with burst, slow-growth, delayed and plateau view histories,
missing full episodes and observation gaps. These are fictional test curves, not calibrated
YouTube behavior. Choose an episode date in Reports and download a formula-backed Excel
workbook with source evidence. The original 100 transcripts and retrieval index remain separate
from these additional metadata-only videos. See [program report details](docs/program-report-beta.md)
for the local Excel runtime requirement and limitations.

The AI endpoint is mounted only by the separate beta application factory. It requires login,
CSRF and the beta organization's session, rejects tenant selectors, and serializes model work
to avoid overlapping expensive inference. It does not apply the old evaluation policy to this
new corpus. Search results are unverified candidates, not generated answers or live news.

Use **Stop AI Website Beta.cmd** to stop only its tracked processes; data is retained.
Logs: `data/ai-website-beta/api.error.log` and `web.error.log`. First startup may take several
minutes for model downloads/index building. Only expose this security-unreviewed beta locally.
The original `Launch AI Beta.cmd` remains the terminal-only demo described below.

One-time setup from the repository root (Python 3.11/3.12):

```powershell
python -m venv venv/retrieval
venv/retrieval/Scripts/python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cpu
venv/retrieval/Scripts/python.exe -m pip install -e 'apps/api[retrieval,dev]'
```

Double-click **Launch AI Beta.cmd**. It opens an interactive terminal demo, creates a separate
synthetic corpus under `data/ai-beta-corpus`, builds its index and lets you ask questions.
The first launch downloads model weights and builds embeddings; later launches reuse caches.
Close the window or type `exit` to stop. It does not start the website, collector or worker.
The existing website launcher remains unchanged. No API keys are required.

Try: `Which two school totals appear in Public Forum's account of the Brindle leaflet dispute?`
Results show fictional source text, transcript IDs, timestamps, original FAISS ranks and reranker
scores. **They are evidence candidates, not verified answers.** The launcher does not transplant
the evaluation's frozen gate onto a regenerated corpus with different source identities.

For scripted use: `powershell -ExecutionPolicy Bypass -File scripts/ai-beta.ps1 -Question "Your question"`.
The live SQLite database and real YouTube data are never used. Databases, model weights and
runtime caches are deliberately excluded from Git. Portable synthetic corpus JSON and the measured
evaluation reports are included under `artifacts/synthetic-transcript-corpus-v1/`.

### Honest evaluation and corpus improvement

On the existing 40-question held-out story split, reranking achieved **90% Recall@1 and 100%
Recall@3/@5**, versus FAISS-only 95% / 100% / 100%. Its validation-selected gate achieved
77.8% answerability precision, 70% recall and 75% balanced accuracy, with six false abstentions
and four failures to abstain. This is a small synthetic benchmark, not real-news accuracy.
See [full methodology, failures and timings](docs/reranker-experiment.md).

To improve synthetic data, add original scenarios with varied transcript lengths and language,
similar-topic distractors, correction chains and explicitly absent answers. Use separately authored
questions and hold out entire new stories; do not rewrite this benchmark to inflate its score.
Version new corpora and recalibrate on validation only. Keep reference answers out of embeddings
and model inputs. This release documents that improvement path; it does not alter the evaluated
corpus or pretend the proposed expansion has already happened.

Details: [transcript schema/generator](docs/synthetic-transcripts.md),
[retrieval/indexing](docs/synthetic-retrieval.md), [evidence gating](docs/evidence-gating.md).

## Repository layout

```text
apps/
  api/       FastAPI, SQLAlchemy, Alembic, Celery, collectors and analysis
  web/       Next.js/TypeScript newsroom application
docs/        Product, methodology, compliance, security and operations
infra/       Reverse proxy and backup services
scripts/     Cross-service verification helpers
compose.yaml Single-machine production profile
```

## Fastest credential-free start

Prerequisites: Docker Desktop with Compose v2 (or Docker Engine on Linux), at
least 4 GB available RAM, and port 8080 free.

```powershell
Copy-Item .env.example .env
```

Edit `.env` and replace all `CHANGE_ME` values. Set
`POSTGRES_PASSWORD_URLENCODED` to the percent-encoded form of the same password
used by `POSTGRES_PASSWORD`. For an evaluation environment, leave
`DEMO_MODE=true`; synthetic fixtures will be clearly labeled and no live
YouTube call is made.

```powershell
docker compose up -d --build
docker compose ps
docker compose logs --tail 100 api worker scheduler
```

Open <http://localhost:8080>. The API schema is available at
<http://localhost:8080/api/docs>. Sign in with
`BOOTSTRAP_ADMIN_EMAIL`/`BOOTSTRAP_ADMIN_PASSWORD` from `.env`.
Local users can rotate their password under **Settings → Account password**;
the change revokes all existing sessions and requires a new sign-in. Operators
can use the interactive `python -m app.cli reset-password --email ...` command
for lockout recovery.

Stop the stack without deleting data:

```powershell
docker compose down
```

Deleting volumes is destructive and is deliberately not part of the normal
shutdown command.

## Native development

Prerequisites: Node.js 20.9+, npm 10+, and Python 3.11.

### Windows one-click launch

After completing the one-time dependency setup below and configuring the root
`.env`, double-click **`Launch Newsroom.cmd`** in the repository root. It starts
the API, local worker/scheduler, and Next.js in hidden background processes,
waits for both web services, and opens <http://127.0.0.1:3000> automatically.
Launching it again reuses the running application instead of creating duplicate
processes.

Double-click **`Stop Newsroom.cmd`** to stop only the processes recorded by the
launcher. Runtime output is retained under the ignored `logs/local-launch/`
directory for troubleshooting. The launcher uses the existing root `.env` and
does not run migrations, reset data, or print provider credentials.

```powershell
Copy-Item .env.example .env
npm.cmd install
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e "apps/api[dev]"
```

For a zero-service development database, set these values in `.env`:

```dotenv
DATABASE_URL=sqlite+pysqlite:///./gnn_dev.sqlite3
REDIS_URL=
DATABASE_WORKER_MODE=true
REPORT_STORAGE_PATH=./reports
```

Initialize and seed the API from `apps/api`:

```powershell
Set-Location apps/api
..\..\.venv\Scripts\python.exe -m alembic upgrade head
..\..\.venv\Scripts\python.exe -m app.cli bootstrap
```

With `DEMO_MODE=true`, `bootstrap` creates the clearly labeled synthetic
fixtures idempotently. With demo mode disabled, it creates only configured
bootstrap data and never synthetic records.

Return to the repository root and start the API, durable database worker with
scheduler ownership, and web application together:

```powershell
Set-Location ../..
npm.cmd run dev:local
```

Open <http://localhost:3000>. The API schema is available at
<http://localhost:8000/api/docs>. Press Ctrl+C in the launcher terminal to stop
all three processes.

The worker is required: it consumes durable collection jobs and owns the local
quarter-hour scheduler. Starting only Uvicorn and Next.js leaves stored data
unchanged because neither web process performs collection. To inspect each
process separately, use three terminals instead:

```powershell
# apps/api terminal 1
..\..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# apps/api terminal 2 -- run exactly one scheduler owner
..\..\.venv\Scripts\python.exe -m app.local_worker --with-scheduler

# repository-root terminal 3
$env:API_INTERNAL_URL="http://127.0.0.1:8000/api"
$env:NEXT_PUBLIC_API_BASE_URL="http://127.0.0.1:8000/api"
npm.cmd run dev
```

With a blank `YOUTUBE_API_KEY` and `DEMO_MODE=true`, collection refreshes only
the visibly synthetic fixtures. Live public YouTube collection additionally
requires the official provider configuration below.

## Connect official YouTube data

1. Enable YouTube Data API v3 in a Google Cloud project.
2. Restrict a server-side API key to the required API and deployment egress
   addresses where practical.
3. Set `YOUTUBE_API_KEY` and `DEMO_MODE=false`.
4. Add the owned newsroom channel and competitor channels in **Settings → Competitors** using an
   immutable `UC...` ID, handle, or channel URL.
5. Run the initial import from onboarding or:

```powershell
docker compose exec api python -m app.cli collect --priority high
```

Each collection cycle refreshes channel metadata with `channels.list`, starts
upload discovery at the newest playlist page, and walks toward a durable
last-seen-video high-water boundary. It batches `videos.list` for newly
discovered and age-tier-due videos. Short-lived page tokens are never the
durable cursor. Routine tracking does not use search and never scrapes
YouTube. Initial discovery reads at most four playlist pages; incremental
backlog recovery ramps through 10/20/30/40/50 pages and then fails closed
without advancing the committed cursor if the old boundary is still absent.
A renewable per-channel Redis lease prevents overlapping production
collections and aborts before batch/cursor persistence if ownership is lost.

The first successful official collection replaces a configured handle/URL tail
with the provider-resolved immutable `UC...` ID. If that ID is already assigned
to another row in the organization, collection returns
`duplicate_resolved_channel` and persists neither the batch nor cursor; remove
the duplicate inventory row before retrying. Complete this canonicalization
before invoking owned Analytics for a handle-based channel.

Owned analytics additionally requires an OAuth client, exact redirect URI,
consent configuration, authorized channel account, and the environment values
documented in `.env.example`. An administrator connects or revokes the
organization credential from Settings. An Analyst, Editor, or Administrator
can use **Collect owned analytics now** there for the default 28-day/50-video
run, or call the API with narrower bounds:

```text
POST /api/owned-analytics/collect?lookback_days=28&video_limit=50
POST /api/owned-analytics/collect?channel_id=<internal-channel-uuid>&lookback_days=7&video_limit=20
```

The authenticated, CSRF-protected request is limited to 28 completed reporting
days and the 50 most recent locally known videos per active owned channel. It
stores daily watch time, average view duration, average percentage viewed, and
subscriber gains/losses with a separately labeled authorized-analytics provenance.
This targeted report does not collect impressions or impression CTR. With the
example configuration, the stored authorization becomes unusable after 28
days; status reports the deadline, and an administrator must reconnect before
token refresh or collection can continue.

## API request bounds

The generated OpenAPI schema at `/api/docs` is authoritative. Important
operator-facing bounds in this release are:

- `/channels`, `/channels/{id}/videos`, and `/videos` default to 50 rows and
  accept at most 200 per request;
- channel-list summaries use at most the 20 most recent videos per channel:
  `upload_count` is the exact stored count, while `latest_sampled_views` is the
  sampled videos' latest canonical-snapshot sum. Momentum/freshness filters
  scan at most `min(8 × limit, 400)` candidates, return `total=null` unless the
  first scan is complete, and disclose the scope in `evaluation_scope`;
- single-channel detail retains its separate at-most-1,000-video summary and
  exposes that scope;
- `/alerts`, `/jobs`, `/recommendations`, `/reports`, and `/topics` default to
  100 rows and accept at most 500;
- `/topics/{id}/timeline` and `/topics/{id}/coverage` use an offset cursor,
  default to 100 rows, and accept at most 500. Topic detail analytics sample at
  most the 100 most recent policy-visible linked videos while returning
  complete population/suppression counts;
- topic lifecycle/coverage/window/attention/relative-performance operations
  evaluate at most eight times the requested topic-page size and disclose that
  bounded scope in `evaluation_scope`; computed sorts are page-local and
  `total` is `null` until the scan is complete;
- `/videos/export.csv` defaults to 10,000 rows and accepts at most 50,000;
- `/videos/{id}/comparables` defaults to 10 rows and accepts at most 50;
- common `q`/`search` text is bounded to 200 characters;
- manual JSON/CSV import accepts at most 10,000 typed rows, and CSV upload also
  has a 5 MiB read limit; imported tags are stripped, limited to 100 per row,
  and each tag must contain 1–100 characters;
- owned Analytics accepts `lookback_days=1..28` and
  `video_limit=1..50` per selected owned channel.

The API process rejects every HTTP request body larger than
`MAX_REQUEST_BODY_BYTES` (10,485,760 bytes by default) before route parsing,
including chunked bodies without `Content-Length`; malformed or conflicting
`Content-Length` is rejected. The included Caddy `/api/*` route independently
enforces a matching `10MiB` ceiling. Keep both limits aligned when replacing
the edge proxy.

`GET /api/users` and the per-video timeline, editorial-note, and owned-Analytics
history endpoints remain unpaginated in this release; see
[known limitations](docs/known-limitations.md) when planning production
capacity.

## Quality gates

Run the complete local suite:

```powershell
.\scripts\verify.ps1
```

Or run services independently:

```powershell
python -m ruff format --check apps/api
python -m ruff check apps/api
python -m mypy --config-file apps/api/pyproject.toml apps/api/app
python -m pytest apps/api/tests
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run test
npm.cmd run build
```

Validate a production Compose render:

```powershell
docker compose config --quiet
```

`verify.ps1` also performs a clean SQLite migration/drift check and browser
smoke tests. Use `-SkipE2E` or `-SkipComposeValidation` only when the omitted
gate is recorded and run separately before release.

## Single-machine production

After setting strong secrets, `SESSION_COOKIE_SECURE=true`, live provider
credentials, backup location, SMTP (if delivery is required), and production
retention/policy acceptance:

```powershell
docker compose --profile production up -d --build
docker compose exec api alembic current
docker compose ps
```

`alembic current` must report `20260804_0013 (head)`. Production startup also
rejects SQLite, a missing/ambiguous worker queue or report storage, demo mode, insecure cookies,
placeholder/short secrets, wildcard/non-HTTPS CORS, and partial OAuth
configuration.

Only the reverse proxy port should be published. Terminate TLS and administer
the machine through a private network such as Tailscale; do not expose
PostgreSQL, Redis, Docker, or administration ports publicly.

See [local deployment](docs/local-deployment.md),
[backup and restore](docs/backup-and-restore.md), and the
[operator runbook](docs/operator-runbook.md) before production use.

For the prepared Railway + Cloudflare architecture, production variables,
reviewer-account procedure, and remaining external blockers, see
[secure public deployment and YouTube review readiness](docs/public-deployment-readiness.md).

## Important limitations

- Competitor impressions, CTR, watch time, retention, revenue, audience
  demographics, and traffic sources are not public.
- Historical velocity cannot be reconstructed before snapshot collection
  begins.
- Predictive models remain inactive until enough genuine, chronologically
  collected data beats the deterministic baselines.
- Live collection, the owned Analytics path, and email delivery still require
  client credentials and target-environment smoke tests.
- Reports are stored only on the configured local filesystem. No S3/object
  storage adapter is included.
- The repository's Compose configuration can be rendered, but the stack was
  not runtime-verified in the current handoff environment because its Docker
  daemon was unavailable.
- The public Privacy and Terms pages describe the prototype truthfully, but
  operator identity/contact, deletion ownership, and final counsel review are
  still required before public use.
- `DEMO_MODE` is synthetic evaluation data and is not editorial evidence.

The full boundary is documented in
[known limitations](docs/known-limitations.md) and
[compliance](docs/compliance.md).
