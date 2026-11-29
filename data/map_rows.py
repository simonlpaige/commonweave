"""
Shared row selection for the map build scripts.

build_map_v2.py, build_edges.py, build_regions.py and build_city_centroids.py
all need the same answer to "which rows go on the map?". They used to spell
it out separately against columns (`quality_tier`, `merged_into`) that a
database rebuilt from public exports does not have. This module answers it
once, from whichever columns the database actually has, and opens the
database read-only so a map build cannot change it.

A row is on the map when all of these hold:
  - status is 'active' and it has not been merged into another row;
  - it has coordinates, and they are not a country centroid standing in for
    a location (location_precision = 'country');
  - it has a recorded tier of A, B or C.

The tier is read, never worked out here. In particular an activity code in
the tier column is not a tier: such a row has no tier and stays off the map.
"""
import os
import sqlite3
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent
MAP_TIERS = ('A', 'B', 'C')
ALL_TIERS = ('A', 'B', 'C', 'D')
# Coordinate precisions that are not a location and are never drawn.
OFF_MAP_PRECISIONS = ('country',)

# Two framework areas are stored under an older name in a database rebuilt
# from the search export. These are renames, not reclassifications: the map
# published on 2026-05-22 shows every one of its 9,583 `democratic_sovereignty`
# rows as `democracy` and every one of its 1,264 `economic_democracy` rows as
# `cooperatives`, with no exceptions. Any other value is passed through as it
# is; an empty one becomes 'unknown'. Nothing is assigned a section here.
SECTION_ALIASES = {
    'democratic_sovereignty': 'democracy',
    'economic_democracy': 'cooperatives',
}


def canonical_section(area):
    if not area:
        return 'unknown'
    return SECTION_ALIASES.get(area, area)


def resolve_db_path(cli_value=None):
    """--db, then COMMONWEAVE_DB, then this clone's own data directory.

    Never another checkout's database, and never a silently created empty one.
    """
    raw = cli_value or os.environ.get('COMMONWEAVE_DB') or str(DATA_DIR / 'commonweave_directory.db')
    path = Path(raw).resolve()
    if not path.is_file():
        raise FileNotFoundError(
            f'Database missing: {path}. Pass --db or set COMMONWEAVE_DB to a reviewed copy.')
    return path


def connect_readonly(path):
    return sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True)


def table_columns(db, table='organizations'):
    return {row[1] for row in db.execute(f'PRAGMA table_info({table})')}


def tier_sql(columns):
    """SQL expression giving 'A'/'B'/'C'/'D', or NULL when no tier is recorded."""
    # quality_tier is the column the original schema's tier rules write; a
    # database rebuilt from public exports has only `tier`.
    if 'quality_tier' in columns:
        return ("(CASE quality_tier WHEN 'tier_a' THEN 'A' WHEN 'tier_b' THEN 'B' "
                "WHEN 'tier_c' THEN 'C' WHEN 'tier_d' THEN 'D' END)")
    if 'tier' in columns:
        return "(CASE WHEN tier IN ('A','B','C','D') THEN tier END)"
    return 'NULL'


def not_merged_sql(columns):
    clause = "status != 'merged'"
    if 'merged_into' in columns:
        clause += " AND (merged_into IS NULL OR merged_into = 0 OR merged_into = '')"
    return f'({clause})'


def located_sql(columns):
    """Coordinates present and precise enough to draw."""
    clause = 'lat IS NOT NULL AND lon IS NOT NULL'
    if 'location_precision' in columns:
        marks = ','.join(f"'{p}'" for p in OFF_MAP_PRECISIONS)
        clause += f" AND (location_precision IS NULL OR location_precision NOT IN ({marks}))"
    return f'({clause})'


def active_sql(columns):
    return f"(status = 'active' AND {not_merged_sql(columns)})"


def map_where(columns):
    tiers = ','.join(f"'{t}'" for t in MAP_TIERS)
    return f"({active_sql(columns)} AND {located_sql(columns)} AND {tier_sql(columns)} IN ({tiers}))"


def optional(columns, name, fallback='NULL'):
    """Column name if the table has it, else a NULL placeholder with that alias."""
    return name if name in columns else f'{fallback} AS {name}'


def public_id(db_id):
    """Id used in published files. Text ids are published as they are;
    integer ids keep the historical org_<n> form."""
    if isinstance(db_id, int):
        return f'org_{db_id}'
    text = str(db_id)
    return f'org_{text}' if text.isdigit() else text
