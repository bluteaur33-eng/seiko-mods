#!/bin/sh
# Daily compressed pg_dump with retention. Copy ./backups off the server too (see README).
set -eu
while true; do
  f="/backups/copilot-$(date -u +%Y%m%dT%H%M%SZ).sql.gz"
  if pg_dump -h postgres -U copilot copilot | gzip > "$f.partial"; then
    mv "$f.partial" "$f"
    echo "backup ok: $f"
  else
    echo "backup FAILED" >&2
  fi
  find /backups -name 'copilot-*.sql.gz' -mtime +"${BACKUP_RETENTION_DAYS}" -delete
  find /backups -name '*.partial' -delete
  sleep 86400
done
