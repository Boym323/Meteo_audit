# NAS archive transfer runbook — manifest 2026-11-29

Use the existing protected manifest at `/root/meteo-audit/NAS_ARCHIVE_MANIFEST_2026-11-29.csv`; do not regenerate the inventory. Its 327 entries include one path under `final-database-backups/`, which is expressly excluded: do not inspect, hash, copy, test, or delete that item. The remaining 326 unique audit artifacts total 3,767,324,795 logical bytes / 2,930,281,472 allocated bytes according to the existing manifest. Require an approved persistent archive location with at least 4.0 GB free (prefer 5 GB), read/write access, and an approved NAS identity before mounting. Paths below use placeholders; do not put passwords in shell history or command arguments. Artifact archival is separate from MariaDB/PBS backup handling.

## Mount an approved share

For SMB, create a root-only credentials file from the secret manager and then:

```sh
install -d -m 0700 /mnt/audit-archive
mount -t cifs //<NAS>/<approved-share> /mnt/audit-archive \
  -o vers=3.1.1,rw,credentials=/root/.config/nas-audit-credentials,seal,serverino
findmnt /mnt/audit-archive
df -B1 /mnt/audit-archive
```

For NFSv4:

```sh
install -d -m 0700 /mnt/audit-archive
mount -t nfs4 -o rw,hard,timeo=600,retrans=2 <NAS>:/<approved-export> /mnt/audit-archive
findmnt /mnt/audit-archive
df -B1 /mnt/audit-archive
```

For an approved SSH destination, use a dedicated SSH key from the secret manager and rsync over SSH; do not mount an unapproved home directory. Confirm the remote path is a persistent NAS volume before copying.

## Copy and verify before cleanup

Create a manifest-relative transfer list without altering the source CSV:

```sh
python3 - <<'PY'
import csv
with open('/root/meteo-audit/NAS_ARCHIVE_MANIFEST_2026-11-29.csv', newline='') as f, open('/run/audit-archive-files.txt','w') as out:
    for r in csv.DictReader(f):
        if '/final-database-backups/' in r['source_path']: continue
        out.write(r['source_path'].lstrip('/')+'\n')
PY
rsync -aH --numeric-ids --files-from=/run/audit-archive-files.txt / /mnt/audit-archive/meteorological-audits/2026-11-29/
```

Run the following verifier against the mounted archive; it checks every destination SHA-256 and byte size against the existing private manifest:

```sh
python3 - <<'PY'
import csv,hashlib,os,sys
manifest='/root/meteo-audit/NAS_ARCHIVE_MANIFEST_2026-11-29.csv'
root='/mnt/audit-archive/meteorological-audits/2026-11-29'
bad=[]
with open(manifest,newline='') as f:
  for r in csv.DictReader(f):
    if '/final-database-backups/' in r['source_path']: continue
    p=os.path.join(root,r['source_path'].lstrip('/'))
    if not os.path.isfile(p) or os.path.getsize(p)!=int(r['logical_bytes']): bad.append((p,'size/missing')); continue
    h=hashlib.sha256()
    with open(p,'rb') as src:
      for b in iter(lambda:src.read(1024*1024),b''): h.update(b)
    if h.hexdigest()!=r['sha256']: bad.append((p,'sha256'))
print('verified',326-len(bad),'failed',len(bad))
for p,why in bad: print(why,p)
sys.exit(bool(bad))
PY
```

Then test each ZIP with `unzip -t` and each SQLite audit artifact using `sqlite3 -readonly FILE 'PRAGMA integrity_check;'` (require exactly `ok`). Do not inspect DB dump/backup artifacts. Perform a read-back copy of representative archived audit artifacts to a temporary local path and compare SHA-256; for critical SQLite/ZIP evidence, read back all of them. Record archive path, manifest SHA, per-file hashes, date, associated Git commit/DB audit receipt, and a file-level retrieval command in a private receipt. This validates audit-artifact readability, not database backup or restore.

Only after all 326 audit artifacts pass, representative read-back succeeds, service/path references show no dependencies, and the archive can be read after remount, remove specific verified redundant copies using a reviewed list. Keep the NAS master manifest/receipt outside the batch being removed. No local copy is deleted by this runbook automatically. Do not remove the excluded DB-backup path under this audit procedure.
