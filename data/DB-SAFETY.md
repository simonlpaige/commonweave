# Database safety rules

*Written after the 2026-07-02 incident. Read this before writing any script
that touches `data/commonweave_directory.db`.*

## What happened

On 2026-07-02 the working DB intermittently read as **"database disk image is
malformed"** (even `sqlite_master` was unreadable) when queried from a Linux
sandbox over the workspace mount, while scheduled agents on the Windows host
(drip-inserter, source-discovery, wikidata-ingest) were actively writing to
it. Hours later the same file passed a full `integrity_check` with all data
present. Stale `-shm`/`-wal` files from foreign runtimes were found next to
the DB and its backups.

Root cause: **SQLite file locking does not work across a synced
Windows↔Linux mount.** Two runtimes each believed they had safe access. The
"corruption" we observed was a torn read; with worse timing it becomes real,
unrecoverable corruption. Several near-misses are visible in the logs.

## The rules

1. **One writer at a time.** Every writer must hold `data/.db-writer.lock`
   (create with O_EXCL; JSON body `{pid, script, started}`; delete on exit;
   locks older than 30 min may be broken). Python writers: use
   `data/db_guard.py::writer_connection()` which does all of this.
2. **Writers run on the host only.** Never write to the DB through a
   sandbox/VM/mount path. If an agent runs anywhere other than the Windows
   host, it must not open the DB for writing at all.
3. **Readers on foreign runtimes copy first.** From a sandbox or any mounted
   view: `cp` the DB to local disk (e.g. `/tmp/`), run `PRAGMA
   integrity_check` on the copy, then query the copy read-only. Never open
   the live mounted file, not even `mode=ro` — a read-only open still creates
   `-shm`/`-wal` and can tear.
4. **Checkpoint on exit.** Writers finish with `PRAGMA
   wal_checkpoint(TRUNCATE)` so the main file is self-contained for the next
   file-level reader/backup (db_guard does this).
5. **Backups are integrity-gated.** Use `python3 data/db_guard.py backup`
   (refuses to back up a failing DB, verifies the copy, rotates keep=5).
   A backup of a corrupted file is worse than no backup: it silently replaces
   your last good one. The pre-existing manual backups in `data/` are kept.
6. **Exports gate on quality.** Public rebuilds run
   `python3 data/quality_gate.py && <export>` so junk-name or duplicate
   regressions stop the publish instead of shipping.

## For JS agents

`tools/` and `agents/` JS writers must implement the same lock-file protocol
(step 1) before opening the DB. Until they do, schedule them so they cannot
overlap each other or the Python writers (cron spacing is not a guarantee —
long runs overlap the next slot; check the lock).
