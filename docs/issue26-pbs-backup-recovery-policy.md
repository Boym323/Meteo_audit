# Historical PBS recovery policy — superseded, do not execute

This document previously proposed checking PBS and database backup
recoverability. The binding owner decision in
[`issue26-owner-decision-ignore-backups.md`](issue26-owner-decision-ignore-backups.md)
on 2026-11-23 supersedes that procedure.

MariaDB/PBS backup creation, inspection, verification, and restore tests are
outside Meteo_audit. Do not run the former commands, request backup evidence,
or use backup recoverability as a project blocker. The owner accepted that
risk. Rollback of an individual approved change remains required and uses its
own transaction/audit evidence; this is separate from database disaster
recovery.
