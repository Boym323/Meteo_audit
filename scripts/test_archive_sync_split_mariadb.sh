#!/usr/bin/env bash
set -euo pipefail
repo_root="$(cd "$(dirname "$0")/.." && pwd)"
test_python="${METEO_TEST_PYTHON:-}"
if [[ -z "$test_python" ]]; then
  if [[ -x /opt/meteo-audit/.venv/bin/python ]]; then test_python=/opt/meteo-audit/.venv/bin/python; else test_python=python3; fi
fi
tmpdir="$(mktemp -d /tmp/archive-sync-split-mariadb.XXXXXX)"
data_dir="$tmpdir/data"
socket_path="$tmpdir/mysql.sock"
pid_file="$tmpdir/mariadb.pid"
cleanup() {
  if [[ -S "$socket_path" ]]; then mariadb-admin --no-defaults --socket="$socket_path" --user=root shutdown >/dev/null 2>&1 || true; fi
  if [[ -f "$pid_file" ]]; then kill "$(cat "$pid_file")" >/dev/null 2>&1 || true; fi
  rm -rf "$tmpdir"
}
trap cleanup EXIT
install -d -o mysql -g mysql "$data_dir"
chown mysql:mysql "$tmpdir"
mariadb-install-db --no-defaults --user=mysql --datadir="$data_dir" --auth-root-authentication-method=normal >/dev/null
mariadbd --no-defaults --user=mysql --datadir="$data_dir" --socket="$socket_path" --pid-file="$pid_file" \
  --skip-networking --skip-log-error --innodb-buffer-pool-size=64M --max-connections=30 >/dev/null 2>&1 &
for _ in $(seq 1 100); do
  if mariadb-admin --no-defaults --socket="$socket_path" --user=root ping >/dev/null 2>&1; then break; fi
  sleep .1
done
mariadb-admin --no-defaults --socket="$socket_path" --user=root ping >/dev/null
METEO_AUDIT_MARIADB_TEST=1 METEO_AUDID_MARIADB_SOCKET="$socket_path" \
  PYTHONPATH="$repo_root/src" "$test_python" -m unittest discover -s "$repo_root/tests/integration" -p test_archive_sync_split_mariadb.py -v
