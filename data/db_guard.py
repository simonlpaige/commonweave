#!/usr/bin/env python3
"""
db_guard.py - single-writer discipline for commonweave_directory.db.

WHY THIS EXISTS (incident 2026-07-02): the working DB intermittently read as
"database disk image is malformed" while multiple scheduled agents
(drip-inserter, source-discovery, wikidata-ingest) wrote to it concurrently
and other tooling read it across a Windows<->Linux mount. SQLite's locking is
only reliable on a single OS with a real filesystem; over a synced mount,
concurrent access corrupts (or fakes corruption via stale -shm/-wal).

RULES (see data/DB-SAFETY.md):
  1. Exactly ONE writer at a time, enforced by the lock file data/.db-writer.lock.
  2. Writers run on the HOST only (where the cron agents live), never through
     a sandbox/VM mount.
  3. Readers on any other runtime COPY the file first, then query the copy.
  4. Backups only happen after integrity_check passes.

Usage for Python writers:

    from db_guard import writer_connection

    with writer_connection() as db:      # acquires lock, sets pragmas
        db.execute("INSERT ...")
        db.commit()
    # lock released, WAL checkpointed

JS writers must honor the same lock file: create data/.db-writer.lock with
O_EXCL containing {pid, script, started}; delete it when done; treat a lock
younger than STALE_MINUTES as "someone else is writing, back off".
"""
import json
import os
import sqlite3
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timezone

DATA_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(DATA_DIR, 'commonweave_directory.db')
LOCK_PATH = os.path.join(DATA_DIR, '.db-writer.lock')
STALE_MINUTES = 30          # a lock older than this is presumed crashed
BUSY_TIMEOUT_MS = 15000


class WriterBusy(RuntimeError):
    pass


def _lock_info():
    try:
        with open(LOCK_PATH, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def acquire_lock(script_name, wait_seconds=60):
    """Create the lock file exclusively; wait briefly for a running writer."""
    deadline = time.time() + wait_seconds
    while True:
        try:
            fd = os.open(LOCK_PATH, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                json.dump({
                    'pid': os.getpid(),
                    'script': script_name,
                    'started': datetime.now(timezone.utc).isoformat(),
                }, f)
            return
        except FileExistsError:
            info = _lock_info()
            started = info.get('started', '')
            stale = False
            try:
                t = datetime.fromisoformat(started)
                stale = (datetime.now(timezone.utc) - t).total_seconds() > STALE_MINUTES * 60
            except Exception:
                stale = True
            if stale:
                sys.stderr.write(f"db_guard: breaking stale lock from {info}\n")
                try:
                    os.remove(LOCK_PATH)
                except FileNotFoundError:
                    pass
                continue
            if time.time() > deadline:
                raise WriterBusy(f"another writer holds the lock: {info}")
            time.sleep(2)


def release_lock():
    try:
        os.remove(LOCK_PATH)
    except FileNotFoundError:
        pass


@contextmanager
def writer_connection(db_path=DB_PATH, script_name=None, wait_seconds=60):
    """Locked, pragma-hardened connection for WRITERS."""
    script_name = script_name or os.path.basename(sys.argv[0] or 'unknown')
    acquire_lock(script_name, wait_seconds=wait_seconds)
    db = None
    try:
        db = sqlite3.connect(db_path, timeout=BUSY_TIMEOUT_MS / 1000)
        db.execute(f'PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}')
        db.execute('PRAGMA journal_mode = WAL')
        db.execute('PRAGMA synchronous = NORMAL')
        yield db
        db.commit()
        # Fold the WAL back into the main file so cross-runtime readers (and
        # file-level backups) see one consistent file, not db+wal+shm.
        db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
    finally:
        if db is not None:
            db.close()
        release_lock()


def integrity_ok(db_path=DB_PATH):
    db = sqlite3.connect(f'file:{db_path}?mode=ro', uri=True)
    try:
        res = db.execute('PRAGMA integrity_check(5)').fetchall()
        return len(res) == 1 and res[0][0] == 'ok'
    finally:
        db.close()


def safe_backup(db_path=DB_PATH, backup_dir=None, keep=5):
    """Integrity-gated backup with rotation. Returns backup path or None."""
    if not integrity_ok(db_path):
        sys.stderr.write("db_guard: REFUSING backup - integrity_check failed\n")
        return None
    backup_dir = backup_dir or os.path.join(DATA_DIR, 'backups')
    os.makedirs(backup_dir, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
    dest = os.path.join(backup_dir, f'commonweave_directory.{stamp}.db')
    src = sqlite3.connect(f'file:{db_path}?mode=ro', uri=True)
    dst = sqlite3.connect(dest)
    try:
        src.backup(dst)          # page-level consistent copy, even mid-write
    finally:
        dst.close()
        src.close()
    if not integrity_ok(dest):
        sys.stderr.write("db_guard: backup FAILED post-copy integrity check\n")
        os.remove(dest)
        return None
    # rotate
    backups = sorted(f for f in os.listdir(backup_dir)
                     if f.startswith('commonweave_directory.') and f.endswith('.db'))
    for old in backups[:-keep]:
        os.remove(os.path.join(backup_dir, old))
    return dest


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'backup':
        p = safe_backup()
        print(p or 'backup refused')
        sys.exit(0 if p else 1)
    print('integrity:', 'ok' if integrity_ok() else 'FAILED')
    print('lock:', _lock_info() or 'free')
