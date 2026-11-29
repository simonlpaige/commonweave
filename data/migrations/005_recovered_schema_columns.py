"""
Migration 005: add the columns the pipeline scripts expect to a database that
was rebuilt from public exports.

The working database is a 2026-05-04 rebuild from the published JSON files
(see its `recovery_meta` table), so it lacks columns the original local
database had. This adds them, empty. It never fills them with guesses, never
rewrites `id`, and never deletes anything.

Added when missing:
  source_id            TEXT   id in the source system (ingest scripts)
  alignment_score      INTEGER keyword score (ingest scripts)
  date_added           TEXT   when an ingest script inserted the row
  tags                 TEXT   source-supplied tags
  merged_into          TEXT   id of the surviving row (TEXT: ids are text here)
  merged_sources       TEXT   JSON list of source identities folded into a row
  evidence_url         TEXT   page that supports the row
  evidence_fetched_at  TEXT
  tier_source          TEXT   where a row's tier value came from
  location_precision   TEXT   precision of lat/lon (same name the review
                              pipeline and the public-export audit use)

Idempotent: a second run adds nothing. The database must be named
explicitly, and should be a backed-up copy:

    COMMONWEAVE_DB=/path/to/commonweave_directory.db \
        python data/migrations/005_recovered_schema_columns.py
    python data/migrations/005_recovered_schema_columns.py --db /path/to.db --dry-run
"""
import argparse
import os
import sqlite3
import sys
from pathlib import Path

COLUMNS = [
    ('source_id', 'TEXT'),
    ('alignment_score', 'INTEGER'),
    ('date_added', 'TEXT'),
    ('tags', 'TEXT'),
    ('merged_into', 'TEXT'),
    ('merged_sources', 'TEXT'),
    ('evidence_url', 'TEXT'),
    ('evidence_fetched_at', 'TEXT'),
    ('tier_source', 'TEXT'),
    ('location_precision', 'TEXT'),
]

INDEXES = [
    ('idx_org_source_identity', 'organizations(source, source_id)'),
]


def migrate(db, dry_run=False):
    """Add missing columns and indexes. Returns (added, already_present)."""
    existing = {row[1] for row in db.execute('PRAGMA table_info(organizations)')}
    if not existing:
        raise ValueError('No organizations table in this database')
    added, present = [], []
    for name, sql_type in COLUMNS:
        if name in existing:
            present.append(name)
            continue
        if not dry_run:
            db.execute(f'ALTER TABLE organizations ADD COLUMN {name} {sql_type}')
        added.append(name)
    if not dry_run:
        for name, target in INDEXES:
            db.execute(f'CREATE INDEX IF NOT EXISTS {name} ON {target}')
        db.commit()
    return added, present


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--db', default=os.environ.get('COMMONWEAVE_DB'),
                    help='database to migrate (default: COMMONWEAVE_DB); there is no implicit default')
    ap.add_argument('--dry-run', action='store_true', help='report what would be added; write nothing')
    args = ap.parse_args()
    if not args.db:
        sys.exit('Name the database: set COMMONWEAVE_DB or pass --db. Nothing was changed.')
    path = Path(args.db).resolve()
    if not path.is_file():
        sys.exit(f'Database missing: {path}. Nothing was changed.')

    mode = 'ro' if args.dry_run else 'rw'
    db = sqlite3.connect(path.as_uri() + f'?mode={mode}', uri=True)
    before = db.execute('SELECT COUNT(*) FROM organizations').fetchone()[0]
    added, present = migrate(db, dry_run=args.dry_run)
    after = db.execute('SELECT COUNT(*) FROM organizations').fetchone()[0]
    db.close()

    print(f"{'[DRY RUN] ' if args.dry_run else ''}Migration 005 on {path}")
    print(f'  rows before: {before:,}  rows after: {after:,}')
    print(f"  added: {', '.join(added) or '(none)'}")
    print(f"  already present: {', '.join(present) or '(none)'}")
    if before != after:
        sys.exit('Row count changed during a column-only migration. Investigate before continuing.')


if __name__ == '__main__':
    main()
