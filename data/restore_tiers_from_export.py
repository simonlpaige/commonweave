"""
Restore recorded tiers for rows whose tier column holds an activity code.

The working database was rebuilt from public exports on 2026-05-04. For
about ten thousand rows the rebuild put the NTEE-style activity code (K31,
L20, E32 ...) into `tier`, so the map hid them. The last map export made
from the original database is `data/map/orgs.geojson` at commit a33bb86
(2026-04-28). Every feature in it has a tier of B or C.

This script copies a tier back from that export into the database, using
the same rule `data/repair_map_points.py` applies to the published file, so
the two agree:

  - the key is the organization's coordinates, name and source, as exported
    (name cut to 80 characters, coordinates rounded to 4 decimals);
  - a tier is restored only when every export feature with that key carries
    the same tier. Where they disagree, or there is none, the row gets no
    tier.

A restored row gets the exported tier and a `tier_source` note saying where
it came from and how strong the match was: one export feature and one
database row, or a key shared by several (chapters of one organization
placed on one city centroid). A row that cannot be restored gets no tier:
`tier` is set to NULL and `tier_source` says why. The activity code is never
read as a tier, and it is not lost: it stays in `ntee_code` (copied there
first if that is empty).

Rows this script left without a tier on an earlier run are looked at again,
so a second run settles on the same result. Rows with a valid tier
(A/B/C/D), an otherwise empty tier, or the value `candidate` are not
touched.

    COMMONWEAVE_DB=/path/to.db python data/restore_tiers_from_export.py --dry-run
    COMMONWEAVE_DB=/path/to.db python data/restore_tiers_from_export.py
    ... --export-file some/orgs.geojson      # read a file instead of git
"""
import argparse
import json
import os
import sqlite3
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPORT_REV = 'a33bb86'
EXPORT_PATH = 'data/map/orgs.geojson'
VALID_TIERS = ('A', 'B', 'C', 'D')
# Values in the tier column that are neither a tier nor an activity code.
NOT_A_CODE = ('candidate',)
# How an earlier run of this script marked a row it could not restore.
CLEARED_PREFIX = 'no tier: column held activity code '


def match_key(name, lat, lon, source):
    """Coordinates, name and source, compared the way repair_map_points.py does."""
    return (round(float(lon), 4), round(float(lat), 4),
            (name or '')[:80].strip().lower(), (source or '').strip().lower())


def load_export(rev=EXPORT_REV, path=EXPORT_PATH, export_file=None):
    if export_file:
        raw = Path(export_file).read_bytes()
        label = str(export_file)
    else:
        raw = subprocess.run(['git', '-C', str(ROOT), 'show', f'{rev}:{path}'],
                             capture_output=True, check=True).stdout
        label = f'{path} at commit {rev}'
    return json.loads(raw.decode('utf-8'))['features'], label


def export_index(features):
    """key -> list of tiers recorded for that key in the export."""
    index = defaultdict(list)
    for feature in features:
        coords = (feature.get('geometry') or {}).get('coordinates') or []
        prop = feature.get('properties') or {}
        if len(coords) < 2:
            continue
        index[match_key(prop.get('n'), coords[1], coords[0], prop.get('src'))].append(prop.get('t'))
    return index


def restore(db, features, label, dry_run=False):
    """Returns a summary dict. Writes unless dry_run."""
    columns = {row[1] for row in db.execute('PRAGMA table_info(organizations)')}
    for needed in ('tier', 'tier_source', 'ntee_code'):
        if needed not in columns:
            raise RuntimeError(f'organizations lacks {needed}; run data/migrations/005_recovered_schema_columns.py first')

    index = export_index(features)

    # How many database rows share each key, to say in tier_source how strong
    # a match is. It does not decide whether a tier is restored.
    db_keys = Counter()
    for name, lat, lon, source in db.execute(
            'SELECT name, lat, lon, source FROM organizations WHERE lat IS NOT NULL AND lon IS NOT NULL'):
        db_keys[match_key(name, lat, lon, source)] += 1

    marks = ','.join('?' for _ in VALID_TIERS + NOT_A_CODE)
    targets = db.execute(
        f"""SELECT rowid, id, name, lat, lon, source, tier, ntee_code, tier_source FROM organizations
            WHERE (tier IS NOT NULL AND TRIM(tier) != '' AND tier NOT IN ({marks}))
               OR (tier IS NULL AND tier_source LIKE ?)""",
        VALID_TIERS + NOT_A_CODE + (CLEARED_PREFIX + '%',)).fetchall()

    now = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    summary = {
        'export': label,
        'export_features': len(features),
        'rule': 'coordinates + name + source; every export feature with the key carries the same tier',
        'rows_with_activity_code_in_tier': len(targets),
        'restored': 0,
        'restored_by_tier': Counter(),
        'restored_by_match': Counter(),
        'left_without_tier': 0,
        'left_without_tier_reasons': Counter(),
    }
    updates, clears, code_copies = [], [], []
    for rowid, _id, name, lat, lon, source, tier_value, ntee, earlier_note in targets:
        # The activity code: still in the tier column, or kept in ntee_code by an earlier run.
        code = tier_value if tier_value else (ntee or '').strip()
        if tier_value and not (ntee or '').strip():
            code_copies.append((tier_value, rowid))
        reason = tier = None
        if lat is None or lon is None:
            reason = 'no coordinates to match on'
        else:
            key = match_key(name, lat, lon, source)
            tiers = index.get(key, [])
            agreed = set(tiers)
            if not tiers:
                reason = 'no export feature with this name, coordinates and source'
            elif len(agreed) > 1 or next(iter(agreed)) not in VALID_TIERS:
                reason = 'export features with this name, coordinates and source disagree on the tier'
            else:
                tier = tiers[0]
        if tier:
            if len(tiers) == 1 and db_keys[key] == 1:
                match, detail = 'one_export_feature_one_database_row', 'unique name+coordinates+source match'
            elif db_keys[key] <= len(tiers):
                match = 'shared_key_same_or_fewer_database_rows'
                detail = (f'all {len(tiers)} export features with this name, coordinates and source carry '
                          f'this tier ({db_keys[key]} database rows share them)')
            else:
                match = 'shared_key_more_database_rows_than_export_features'
                detail = (f'all {len(tiers)} export features with this name, coordinates and source carry '
                          f'this tier; {db_keys[key]} database rows share them, more than the export had')
            updates.append((tier, f'restored from {label}; {detail}', now, rowid))
            summary['restored'] += 1
            summary['restored_by_tier'][tier] += 1
            summary['restored_by_match'][match] += 1
        else:
            note = f'{CLEARED_PREFIX}{code}; {reason}'
            if note != earlier_note:
                clears.append((note, now, rowid))
            summary['left_without_tier'] += 1
            summary['left_without_tier_reasons'][reason] += 1

    stamp = ', updated_at=?' if 'updated_at' in columns else ''
    if not dry_run:
        db.executemany('UPDATE organizations SET ntee_code=? WHERE rowid=?', code_copies)
        if stamp:
            db.executemany(f'UPDATE organizations SET tier=?, tier_source=?{stamp} WHERE rowid=?', updates)
            db.executemany(f'UPDATE organizations SET tier=NULL, tier_source=?{stamp} WHERE rowid=?', clears)
        else:
            db.executemany('UPDATE organizations SET tier=?, tier_source=? WHERE rowid=?',
                           [(t, note, rowid) for t, note, _, rowid in updates])
            db.executemany('UPDATE organizations SET tier=NULL, tier_source=? WHERE rowid=?',
                           [(note, rowid) for note, _, rowid in clears])
        db.commit()
    summary['activity_codes_copied_to_ntee_code'] = len(code_copies)
    for key in ('restored_by_tier', 'restored_by_match', 'left_without_tier_reasons'):
        summary[key] = dict(summary[key])
    summary['dry_run'] = dry_run
    return summary


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--db', default=os.environ.get('COMMONWEAVE_DB'),
                    help='database to repair (default: COMMONWEAVE_DB); there is no implicit default')
    ap.add_argument('--rev', default=EXPORT_REV, help='commit holding the export to restore from')
    ap.add_argument('--export-file', help='read this GeoJSON file instead of the commit')
    ap.add_argument('--dry-run', action='store_true', help='report only; write nothing')
    ap.add_argument('--report', help='also write the summary to this JSON file')
    args = ap.parse_args()
    if not args.db:
        sys.exit('Name the database: set COMMONWEAVE_DB or pass --db. Nothing was changed.')
    path = Path(args.db).resolve()
    if not path.is_file():
        sys.exit(f'Database missing: {path}. Nothing was changed.')

    features, label = load_export(rev=args.rev, export_file=args.export_file)
    db = sqlite3.connect(path.as_uri() + ('?mode=ro' if args.dry_run else '?mode=rw'), uri=True)
    summary = restore(db, features, label, dry_run=args.dry_run)
    db.close()
    summary['database'] = str(path)

    print(f"{'[DRY RUN] ' if args.dry_run else ''}Tier restore from {label}")
    print(f"  rows with an activity code in tier: {summary['rows_with_activity_code_in_tier']:,}")
    print(f"  restored: {summary['restored']:,}  {summary['restored_by_tier']}")
    for match, n in sorted(summary['restored_by_match'].items(), key=lambda kv: -kv[1]):
        print(f'    {n:>6,}  {match}')
    print(f"  left without a tier: {summary['left_without_tier']:,}")
    for reason, n in sorted(summary['left_without_tier_reasons'].items(), key=lambda kv: -kv[1]):
        print(f'    {n:>6,}  {reason}')
    if args.report:
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
        print(f'  report: {args.report}')


if __name__ == '__main__':
    main()
