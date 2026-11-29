#!/usr/bin/env bash
set -euo pipefail
printf 'UTC: '; date -u +%FT%TZ
df -hT /
df -B1 /
printf '\nMounts\n'
findmnt -R /
printf '\nMajor directories (allocated, top 40)\n'
du -x -B1 -d2 /opt /root /var/lib/loucka-camera /srv/loucka-preview 2>/dev/null | sort -n | tail -40
printf '\nJournal\n'
journalctl --disk-usage
printf '\nOpen deleted files\n'
if command -v lsof >/dev/null; then lsof +L1 2>/dev/null || true; else echo 'lsof unavailable'; fi
printf '\nZFS properties unavailable in an unprivileged LXC; run the host commands from the report.\n'
printf '\nThis script does not delete, compact, import, or change retention.\n'
