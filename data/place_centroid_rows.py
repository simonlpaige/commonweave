"""
Stop a country centroid from standing in for a location.

phase1_geocode.py gave every row outside the United States its country's
centroid when it had nothing better. For the United Kingdom that put 11,399
rows on one point in rural Scotland (55.38, -3.44), which the map drew as
its largest cluster.

For one country at a time (default GB), this script looks at the rows that
sit exactly on that country's centroid and does one of two things:

  1. If the row has a recorded city, and the database itself knows where
     that city is - at least MIN_SUPPORT other active rows in the same
     country with the same city name and coordinates of their own - the row
     is moved to the median of those coordinates. It is marked
     location_precision = 'city' and geo_source = 'city_centroid'.

  2. Otherwise the row keeps its coordinates and is marked
     location_precision = 'country'. The map build leaves country-precision
     rows off the map. They stay in the directory and in search.

Nothing is geocoded from an organization's name, no outside service is
called, no country code is changed, and no row is deleted. A city value
that is a building or a region simply finds no supporting rows and falls
under 2.

Safe to run again: rows moved earlier are no longer on the centroid, and
rows left there are re-checked against whatever the database now knows.

    COMMONWEAVE_DB=/path/to.db python data/place_centroid_rows.py --dry-run
    COMMONWEAVE_DB=/path/to.db python data/place_centroid_rows.py --country GB
"""
import argparse
import json
import os
import sqlite3
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase1_geocode import COUNTRY_CENTROIDS

MIN_SUPPORT = 3  # same threshold build_city_centroids.py uses for a published city centroid


def city_key(value):
    return ' '.join((value or '').split()).casefold()


def city_points(db, country, centroid, columns):
    """city -> [(lat, lon), ...] for rows with coordinates of their own."""
    precision = "AND (location_precision IS NULL OR location_precision NOT IN ('country','city','postcode_district'))" \
        if 'location_precision' in columns else ''
    rows = db.execute(
        f"""SELECT city, lat, lon FROM organizations
            WHERE country_code = ? AND status = 'active'
              AND lat IS NOT NULL AND lon IS NOT NULL
              AND NOT (lat = ? AND lon = ?)
              AND city IS NOT NULL AND TRIM(city) != '' {precision}""",
        (country, centroid[0], centroid[1])).fetchall()
    buckets = defaultdict(list)
    for city, lat, lon in rows:
        buckets[city_key(city)].append((lat, lon))
    return buckets


def city_centroids(db, country, centroid, columns):
    """city -> (lat, lon, supporting rows), from rows with coordinates of their own."""
    return {key: (round(statistics.median(p[0] for p in pts), 4),
                  round(statistics.median(p[1] for p in pts), 4), len(pts))
            for key, pts in city_points(db, country, centroid, columns).items() if len(pts) >= MIN_SUPPORT}


def place(db, country='GB', dry_run=False):
    columns = {row[1] for row in db.execute('PRAGMA table_info(organizations)')}
    if 'location_precision' not in columns:
        raise RuntimeError('organizations lacks location_precision; run data/migrations/005_recovered_schema_columns.py first')
    if country not in COUNTRY_CENTROIDS:
        raise ValueError(f'No centroid recorded for {country} in phase1_geocode.COUNTRY_CENTROIDS')
    centroid = COUNTRY_CENTROIDS[country]
    known = city_centroids(db, country, centroid, columns)

    rows = db.execute(
        """SELECT rowid, id, name, city, status FROM organizations
           WHERE country_code = ? AND lat = ? AND lon = ?""",
        (country, centroid[0], centroid[1])).fetchall()

    now = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    moves, stays = [], []
    placed_by_city, unplaced_cities = Counter(), Counter()
    for rowid, _id, _name, city, _status in rows:
        key = city_key(city)
        if key and key in known:
            lat, lon, _support = known[key]
            moves.append((lat, lon, rowid))
            placed_by_city[' '.join(city.split())] += 1
        else:
            stays.append((rowid,))
            if key:
                unplaced_cities[' '.join(city.split())] += 1

    if not dry_run:
        stamp = ', updated_at=?' if 'updated_at' in columns else ''
        extra = (now,) if stamp else ()
        db.executemany(
            f"""UPDATE organizations SET lat=?, lon=?, location_precision='city',
                       geo_source='city_centroid'{stamp} WHERE rowid=?""",
            [(lat, lon) + extra + (rowid,) for lat, lon, rowid in moves])
        db.executemany(
            f"""UPDATE organizations SET location_precision='country'{stamp}
                WHERE rowid=? AND (location_precision IS NULL OR location_precision != 'country')""",
            [extra + rowid for rowid in stays])
        db.commit()

    return {
        'country': country,
        'centroid': {'lat': centroid[0], 'lon': centroid[1]},
        'rows_on_centroid': len(rows),
        'placed_at_city_centroid': len(moves),
        'placed_by_city': dict(sorted(placed_by_city.items())),
        'left_off_map_country_precision': len(stays),
        'left_off_map_with_a_city_value_the_database_cannot_place': dict(sorted(unplaced_cities.items())),
        'left_off_map_with_no_city': len(stays) - sum(unplaced_cities.values()),
        'min_supporting_rows_for_a_city_centroid': MIN_SUPPORT,
        'dry_run': dry_run,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--db', default=os.environ.get('COMMONWEAVE_DB'),
                    help='database to change (default: COMMONWEAVE_DB); there is no implicit default')
    ap.add_argument('--country', default='GB', help='ISO alpha-2 country whose centroid pile to resolve')
    ap.add_argument('--dry-run', action='store_true', help='report only; write nothing')
    ap.add_argument('--report', help='also write the summary to this JSON file')
    args = ap.parse_args()
    if not args.db:
        sys.exit('Name the database: set COMMONWEAVE_DB or pass --db. Nothing was changed.')
    path = Path(args.db).resolve()
    if not path.is_file():
        sys.exit(f'Database missing: {path}. Nothing was changed.')

    db = sqlite3.connect(path.as_uri() + ('?mode=ro' if args.dry_run else '?mode=rw'), uri=True)
    summary = place(db, country=args.country.upper(), dry_run=args.dry_run)
    db.close()
    summary['database'] = str(path)

    print(f"{'[DRY RUN] ' if args.dry_run else ''}{summary['country']} rows on the country centroid "
          f"({summary['centroid']['lat']}, {summary['centroid']['lon']}): {summary['rows_on_centroid']:,}")
    print(f"  placed at a city centroid: {summary['placed_at_city_centroid']:,}")
    for city, n in summary['placed_by_city'].items():
        print(f'    {n:>4}  {city}')
    print(f"  left off the map (country precision): {summary['left_off_map_country_precision']:,}")
    print(f"    of which with no city recorded: {summary['left_off_map_with_no_city']:,}")
    for city, n in summary['left_off_map_with_a_city_value_the_database_cannot_place'].items():
        print(f'    {n:>4}  city value not placeable from the database: {city}')
    if args.report:
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
        print(f'  report: {args.report}')


if __name__ == '__main__':
    main()
