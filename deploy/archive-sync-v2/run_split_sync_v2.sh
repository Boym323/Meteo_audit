#!/usr/bin/env bash
set -euo pipefail

credential_dir="${CREDENTIALS_DIRECTORY:?systemd credentials are required}"
source_file="$credential_dir/source.env"
target_file="$credential_dir/target.env"
test -r "$source_file"
test -r "$target_file"

set -a
. "$source_file"
. "$target_file"
set +a

: "${SOURCE_DB_HOST:?missing source database host}"
: "${SOURCE_DB_USER:?missing source reader}"
: "${SOURCE_DB_PASSWORD:?missing source reader credential}"
: "${TARGET_DB_HOST:?missing target database host}"
: "${TARGET_DB_USER:?missing v2 writer}"
: "${TARGET_DB_PASSWORD:?missing v2 writer credential}"

export SOURCE_DB_PORT="${SOURCE_DB_PORT:-3306}" TARGET_DB_PORT="${TARGET_DB_PORT:-3306}"
export PYTHONPATH=/opt/meteo-audit/production-archive-sync-v2/src
lane="${LOUCKA_SYNC_LANE:-FAST}"
exec /opt/meteo-audit/.venv/bin/python /opt/meteo-audit/production-archive-sync-v2/scripts/archive_sync_split_cli.py run-once --lane "$lane" --window-days "${LOUCKA_SYNC_HISTORY_WINDOW_DAYS:-7}"
