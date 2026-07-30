#!/bin/sh
set -eu

mkdir -p /backups
temporary=""

cleanup() {
  status=$?
  trap - EXIT INT TERM
  if [ -n "${temporary}" ]; then
    rm -f "${temporary}"
  fi
  exit "${status}"
}

trap cleanup EXIT INT TERM

while true; do
  timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
  target="/backups/gnn_${timestamp}.dump"
  temporary="${target}.partial"
  checksum="${target}.sha256"
  rm -f "${temporary}"
  pg_dump \
    --host=postgres \
    --username="${POSTGRES_USER}" \
    --dbname="${POSTGRES_DB}" \
    --format=custom \
    --compress=9 \
    --file="${temporary}"
  mv "${temporary}" "${target}"
  temporary=""
  sha256sum "${target}" > "${checksum}"
  touch /backups/.backup-heartbeat
  find /backups -type f -name 'gnn_*.dump' -mtime "+${BACKUP_RETENTION_DAYS}" -delete
  find /backups -type f -name 'gnn_*.dump.sha256' -mtime "+${BACKUP_RETENTION_DAYS}" -delete
  sleep 86400
done
