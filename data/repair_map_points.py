"""
repair_map_points.py: repair the published map points file in place, without
the directory database.

Why this exists: when this was written, the script that last wrote
data/map/orgs.geojson (stats.json named it as tools/rebuild_map_data.py) was
not in this repository, and the directory database is not either. Two defects
in the published file can still be repaired from data that is in the
repository.

Since then data/build_map_v2.py writes the file from the database, where the
same two repairs have been applied (data/restore_tiers_from_export.py and
data/place_centroid_rows.py), and it also writes data/map/unplaced.json.
This script stays as the CI check (--check) and for repairing a published
file when no database is at hand:

  1. Tier field. Features whose `t` is not A/B/C/D (activity codes copied into
     the tier column) get the tier they carried in a reference export made
     from the original database. A tier is restored only when the feature
     matches reference features on coordinates + name + source and every
     match agrees on one tier. A tier is never inferred from an activity code.
     Features with no agreed match are taken off the map and counted.

  2. Country-centroid pile. Features sitting exactly on a country centroid
     are moved to a documented city centroid (data/map/city_centroids.json)
     when their city has one that is not itself the country centroid, and get
     `pr: "city"`. The rest are taken off the map and counted; they stay in
     the directory and search exports.

Outputs:
  data/map/orgs.geojson   repaired points
  data/map/stats.json     map-derived counts recomputed, plus `map_repair`
  data/map/unplaced.json  ids taken off the map, with the reason for each

Usage:
  python data/repair_map_points.py                 # repair (reference from git)
  python data/repair_map_points.py --reference f   # repair from a saved export
  python data/repair_map_points.py --check         # verify only, exit 1 on defect
"""
import argparse
import json
import os
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import date

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
MAP_DIR = os.path.join(ROOT, 'data', 'map')
POINTS_PATH = os.path.join(MAP_DIR, 'orgs.geojson')
STATS_PATH = os.path.join(MAP_DIR, 'stats.json')
CENTROIDS_PATH = os.path.join(MAP_DIR, 'city_centroids.json')
UNPLACED_PATH = os.path.join(MAP_DIR, 'unplaced.json')
DISTRICTS_PATH = os.path.join(ROOT, 'data', 'sources', 'uk_postcode_districts.json')

VALID_TIERS = ('A', 'B', 'C', 'D')

# Last export made from the original database, before the May 2026 rebuild.
REFERENCE_COMMIT = 'a33bb86'
REFERENCE_FILE = 'data/map/orgs.geojson'

# Country centroids that exports have used as a fallback position. Only
# countries listed here are unstacked; add one when its pile is reviewed.
COUNTRY_CENTROIDS = {
    'GB': (-3.44, 55.38),
}

# Above this many points on one coordinate, the coordinate must be a
# documented city centroid (AGENT-TASKS acceptance criterion).
MAX_SHARED = 50

SCRIPT_NAME = 'data/repair_map_points.py'


def coords(feature):
    lon, lat = feature['geometry']['coordinates'][:2]
    return (lon, lat)


def match_key(feature):
    p = feature['properties']
    return (coords(feature),
            (p.get('n') or '').strip().lower(),
            (p.get('src') or '').strip().lower())


def load_reference(path=None):
    if path:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)['features']
    raw = subprocess.run(
        ['git', 'show', f'{REFERENCE_COMMIT}:{REFERENCE_FILE}'],
        cwd=ROOT, check=True, capture_output=True).stdout
    return json.loads(raw.decode('utf-8'))['features']


def restore_tiers(features, reference):
    """Set `t` from the reference where the match is unambiguous.

    Returns (kept_features, restored_counter, dropped) where dropped is a
    list of (feature, reason).
    """
    ref_tiers = defaultdict(set)
    for f in reference:
        ref_tiers[match_key(f)].add(f['properties'].get('t'))

    kept, dropped, restored = [], [], Counter()
    for f in features:
        if f['properties'].get('t') in VALID_TIERS:
            kept.append(f)
            continue
        tiers = ref_tiers.get(match_key(f), set())
        if len(tiers) == 1 and next(iter(tiers)) in VALID_TIERS:
            tier = next(iter(tiers))
            f['properties']['t'] = tier
            restored[tier] += 1
            kept.append(f)
        elif not tiers:
            dropped.append((f, 'tier_not_in_reference'))
        else:
            dropped.append((f, 'tier_ambiguous_in_reference'))
    return kept, restored, dropped


def city_lookup(centroids):
    """(country, CITY) -> (lon, lat), skipping entries on a country centroid."""
    out = {}
    for c in centroids:
        pos = (c['lon'], c['lat'])
        if pos == COUNTRY_CENTROIDS.get(c['country']):
            continue
        out[(c['country'], (c['city'] or '').strip().upper())] = pos
    return out


def unstack_centroids(features, centroids):
    """Move or drop features that sit on a listed country centroid."""
    cities = city_lookup(centroids)
    kept, dropped, moved = [], [], Counter()
    for f in features:
        p = f['properties']
        cc = p.get('cc')
        if COUNTRY_CENTROIDS.get(cc) != coords(f):
            kept.append(f)
            continue
        city = (p.get('ci') or '').strip().upper()
        pos = cities.get((cc, city)) if city else None
        if pos:
            f['geometry']['coordinates'] = [pos[0], pos[1]]
            p['pr'] = 'city'
            moved[cc] += 1
            kept.append(f)
        else:
            dropped.append((f, 'no_usable_locality'))
    return kept, moved, dropped


def load_district_centroids(path=DISTRICTS_PATH):
    """(lon, lat) of every postcode-district centroid match_charity_register.py places rows on."""
    if not os.path.exists(path):
        return set()
    with open(path, 'r', encoding='utf-8') as f:
        return {(lon, lat) for lat, lon, _units in json.load(f)['districts'].values()}


def find_defects(features, centroids, districts=()):
    """Return (errors, warnings) for the published points."""
    errors, warnings = [], []
    bad_tier = sum(1 for f in features
                   if f['properties'].get('t') not in VALID_TIERS)
    if bad_tier:
        errors.append(f'{bad_tier} features have a tier other than A/B/C/D')

    for cc, pos in COUNTRY_CENTROIDS.items():
        n = sum(1 for f in features
                if f['properties'].get('cc') == cc and coords(f) == pos)
        if n:
            errors.append(f'{n} {cc} features sit on the country centroid {pos}')

    documented = {(c['lon'], c['lat']) for c in centroids} | set(districts)
    shared = Counter(coords(f) for f in features)
    for pos, n in shared.most_common():
        if n <= MAX_SHARED:
            break
        if pos not in documented:
            warnings.append(f'{n} features share {pos}, which is not a '
                            'documented city or postcode-district centroid')
    return errors, warnings


def recompute_stats(stats, features, repair):
    stats['orgs_on_map'] = len(features)
    tiers = Counter(f['properties']['t'] for f in features)
    by_tier = stats.get('by_tier', {})
    by_tier['A_curated'] = tiers.get('A', 0)
    by_tier['B_verified'] = tiers.get('B', 0)
    by_tier['C_inferred'] = tiers.get('C', 0)
    stats['by_tier'] = by_tier
    stats['by_section'] = dict(
        Counter(f['properties'].get('f') or 'unknown' for f in features).most_common())
    by_country = Counter(f['properties'].get('cc') for f in features
                         if f['properties'].get('cc'))
    # Keep the list as long as the export made it (it publishes a top-N).
    top_n = len(stats.get('by_country') or {}) or None
    stats['by_country'] = dict(by_country.most_common(top_n))
    stats['countries_with_geocoded_org'] = len(by_country)
    stats['map_repair'] = repair
    return stats


def write_json(path, data, **kwargs):
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(data, f, **kwargs)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--check', action='store_true',
                    help='verify the published file and change nothing')
    ap.add_argument('--reference',
                    help='path to a reference orgs.geojson (default: '
                         f'git show {REFERENCE_COMMIT}:{REFERENCE_FILE})')
    args = ap.parse_args(argv)

    with open(POINTS_PATH, 'r', encoding='utf-8') as f:
        collection = json.load(f)
    with open(CENTROIDS_PATH, 'r', encoding='utf-8') as f:
        centroids = json.load(f)['centroids']
    features = collection['features']

    if args.check:
        errors, warnings = find_defects(features, centroids, load_district_centroids())
        for w in warnings:
            print(f'warning: {w}')
        for e in errors:
            print(f'error: {e}')
        if errors:
            return 1
        print(f'ok: {len(features)} map points, all tiers valid, '
              'no listed country-centroid pile')
        return 0

    before = len(features)
    before_valid = sum(1 for f in features
                       if f['properties'].get('t') in VALID_TIERS)
    features, restored, dropped_tier = restore_tiers(
        features, load_reference(args.reference))
    features, moved, dropped_place = unstack_centroids(features, centroids)
    dropped = dropped_tier + dropped_place

    if not restored and not moved and not dropped:
        print('nothing to repair')
        return 0

    collection['features'] = features
    write_json(POINTS_PATH, collection, separators=(',', ':'))

    reasons = Counter(reason for _, reason in dropped)
    repair = {
        'script': SCRIPT_NAME,
        'date': date.today().isoformat(),
        'tier_reference': f'{REFERENCE_COMMIT}:{REFERENCE_FILE}',
        'points_before': before,
        'points_with_valid_tier_before': before_valid,
        'points_after': len(features),
        'tiers_restored': dict(sorted(restored.items())),
        'moved_to_city_centroid': dict(sorted(moved.items())),
        'taken_off_map': dict(sorted(reasons.items())),
    }
    with open(STATS_PATH, 'r', encoding='utf-8') as f:
        stats = json.load(f)
    write_json(STATS_PATH, recompute_stats(stats, features, repair), indent=2)

    write_json(UNPLACED_PATH, {
        'note': 'Organizations taken off the map by ' + SCRIPT_NAME + '. '
                'They remain in the directory and search exports.',
        'date': repair['date'],
        'counts': repair['taken_off_map'],
        'by_source': {
            reason: dict(Counter(f['properties'].get('src') or ''
                                 for f, r in dropped if r == reason).most_common())
            for reason in sorted(reasons)},
        'ids': {
            reason: sorted(f['properties']['id'] for f, r in dropped if r == reason)
            for reason in sorted(reasons)},
    }, indent=1)

    print(json.dumps(repair, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
