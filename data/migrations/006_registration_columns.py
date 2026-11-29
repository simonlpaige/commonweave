"""
Migration 006: give a database rebuilt from public exports the two columns
that hold an official registration number.

The original database had `registration_id` and `registration_type` (see the
schema table in DATA.md); ingest_gov_registry.py wrote a charity's registered
number there. The working database is a rebuild from the published JSON files
and lost them. data/match_charity_register.py needs somewhere to record the
registered charity number that supports a match.

Added when missing, empty:
  registration_id    TEXT  official registration number (charity number, EIN, ...)
  registration_type  TEXT  which register the number is from, e.g. charity_commission_ew

Nothing is filled in, no row is changed or deleted. Idempotent. The database
must be named explicitly, and should be a backed-up copy:

    COMMONWEAVE_DB=/path/to/commonweave_directory.db \
        python data/migrations/006_registration_columns.py
    python data/migrations/006_registration_columns.py --db /path/to.db --dry-run
"""
import argparse
import os
import sqlite3
import sys
from pathlib import Path

COLUMNS = [
    ('registration_id', 'TEXT'),
    ('registration_type', 'TEXT'),
]

INDEXES = [
    ('idx_org_registration', 'organizations(registration_type, registration_id)'),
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

    print(f"{'[DRY RUN] ' if args.dry_run else ''}Migration 006 on {path}")
    print(f'  rows before: {before:,}  rows after: {after:,}')
    print(f"  added: {', '.join(added) or '(none)'}")
    print(f"  already present: {', '.join(present) or '(none)'}")
    if before != after:
        sys.exit('Row count changed during a column-only migration. Investigate before continuing.')


if __name__ == '__main__':
    main()
