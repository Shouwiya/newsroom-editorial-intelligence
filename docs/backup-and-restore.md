# Backup and restore

## Recovery objectives and authority

PostgreSQL is the authoritative operational record. Report artifacts are also
backed up when they cannot be regenerated exactly. Redis contains queue/cache
state and is not a substitute for database-backed job records.

Initial single-machine targets are:

- recovery point objective: no more than 24 hours of database changes;
- recovery time objective: four hours after a replacement host is available;
- 14 daily local dumps by default, plus an encrypted off-host copy;
- a restore drill before go-live and at least quarterly.

The deployment operator must choose the off-host destination and owner. A dump left only on the
same laptop does not protect against disk loss, theft, or ransomware.

## Automatic Compose backup

The production profile starts the `backup` service. It immediately creates a
compressed PostgreSQL custom-format dump and SHA-256 sidecar in
`BACKUP_HOST_PATH`, then repeats every 24 hours and removes files older than
`BACKUP_RETENTION_DAYS`.

Configure an explicit host path in `.env`, preferably a different encrypted
disk or synchronized backup mount:

```dotenv
BACKUP_HOST_PATH=/srv/gnn-backups
BACKUP_RETENTION_DAYS=14
```

Start and inspect:

```powershell
docker compose --profile production up -d backup
docker compose logs --since 24h backup
Get-ChildItem -LiteralPath .\backups -File |
  Sort-Object LastWriteTime -Descending |
  Select-Object -First 10 Name,Length,LastWriteTime
```

If `BACKUP_HOST_PATH` is not `.\backups`, inspect that exact configured path.
The loop's creation of a checksum is not a restore test.

## Manual database backup

From the repository root, first resolve the exact container and target:

```powershell
$backupStamp = Get-Date -Format 'yyyyMMddTHHmmssZ'
$backupDirectory = New-Item -ItemType Directory -Force -Path .\backups
$postgresContainer = docker compose ps -q postgres
$backupFile = Join-Path $backupDirectory.FullName "gnn_manual_$backupStamp.dump"
```

Abort if `$postgresContainer` is empty. Create the dump inside PostgreSQL, copy
it out without passing binary data through PowerShell text redirection, and
hash it:

```powershell
docker compose exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc -f /tmp/gnn_manual.dump'
docker cp "${postgresContainer}:/tmp/gnn_manual.dump" $backupFile
docker compose exec -T postgres rm -f /tmp/gnn_manual.dump
Get-FileHash -Algorithm SHA256 -LiteralPath $backupFile |
  Format-List Algorithm,Hash,Path
```

Copy the dump and its recorded hash to the approved encrypted off-host
destination. Never put database passwords in filenames, command history, or
backup logs.

## Report artifact backup

Copy the report directory from the API container:

```powershell
$reportBackup = Join-Path $backupDirectory.FullName "reports_$backupStamp"
docker compose cp api:/var/lib/gnn/reports $reportBackup
```

The current release has no S3-compatible adapter. If one is implemented for a
cloud deployment, add its exact backup/restore procedure and enable bucket
versioning, encryption, lifecycle rules, and an account/region-separated
replication or backup policy. Do not assume object storage is automatically
backed up.

## Safe restore drill

Always restore into an isolated test database first. The following procedure
deletes only a database explicitly named `gnn_restore_test`; verify that exact
name before running it.

```powershell
$restoreFile = (Resolve-Path .\backups\gnn_manual_YYYYMMDDTHHMMSSZ.dump).Path
$postgresContainer = docker compose ps -q postgres

docker compose exec -T postgres sh -c 'dropdb --if-exists -U "$POSTGRES_USER" gnn_restore_test'
docker compose exec -T postgres sh -c 'createdb -U "$POSTGRES_USER" gnn_restore_test'
docker cp $restoreFile "${postgresContainer}:/tmp/gnn_restore_test.dump"
docker compose exec -T postgres sh -c 'pg_restore -U "$POSTGRES_USER" -d gnn_restore_test --no-owner --no-privileges /tmp/gnn_restore_test.dump'
docker compose exec -T postgres rm -f /tmp/gnn_restore_test.dump
```

Verify migration revision `20260730_0003`, organization/user counts, channels,
public and owned Analytics snapshots, OAuth credential rows (without exposing
their encrypted payloads), jobs, reports, recommendations, audit records, and
representative foreign-key relationships against the source. Record drill
date, dump hash, duration, result, and operator. Remove the isolated test
database only after evidence is captured:

```powershell
docker compose exec -T postgres sh -c 'dropdb -U "$POSTGRES_USER" gnn_restore_test'
```

## Production recovery

Production restore is a controlled incident, not an automatic retry:

1. Stop API mutations, worker, and scheduler while leaving PostgreSQL
   available:

   ```powershell
   docker compose stop api worker scheduler
   ```

2. Preserve a new dump of the damaged/current database when possible.
3. Verify the chosen backup checksum, timestamp, schema revision, and incident
   recovery point.
4. Restore first on an isolated host/database and validate it.
5. Obtain the operational owner's approval for the exact production database
   replacement.
6. Restore using the tested procedure appropriate to the target platform.
7. Run `alembic upgrade head` only if the restored revision is older than the
   deployed application.
8. Start API, then worker and scheduler, and verify readiness, data freshness,
   job idempotency, report storage, and audit continuity.
9. Document the data-loss window and re-authorize OAuth only if encryption keys
   were not recovered.

For managed PostgreSQL, prefer the provider's point-in-time restore into a new
instance, validate it, then switch application secrets/endpoints. Record the
exact provider commands in the client-specific runbook.

## Backup monitoring

Alert if a dump is missing for more than 26 hours, zero-sized, lacks a matching
hash, cannot be copied off-host, or has not been restore-tested within the
required interval. Monitor backup filesystem capacity separately from the
PostgreSQL volume. Backup success is never inferred solely from a running
container.

The backup container and restore sequence were not runtime-verified in the
handoff environment because the Docker daemon was unavailable. A target-host
restore drill remains mandatory before production.
