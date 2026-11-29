"""
Map data pipeline.

Reads the directory database and writes the files the map loads:

    data/map/orgs.geojson          the points
    data/map/stats.json            single source of truth for public counts
    data/map/unplaced.json         ids of tiered rows left off for want of a location
    data/map/schema.edge.json      edge schema stub
    data/search/map_points_v2.json compact points (input to build_hexbins.py)
    data/search/map_edges.json     derived proximity edges (legacy alias)
    data/search/map_aggregates.json per-country and per-state aggregates

Usage:
    COMMONWEAVE_DB=/path/to/commonweave_directory.db python data/build_map_v2.py
    python data/build_map_v2.py --db /path/to/commonweave_directory.db

The database is opened read-only. Paths are relative to this clone; nothing
points at another checkout.

Which rows go on the map is decided in map_rows.py: active, not merged,
coordinates that mean a location, and a recorded tier of A, B or C.

Tiers are read from the database. This script does not work a tier out from
anything else, and an activity code in the tier column is not a tier. Rows
with no recorded tier are counted in stats.json under `off_map` and left off.
`--assign-tiers` keeps the original completeness rules for a database that
still has the `quality_tier`, `review_status` and `scored_pass` columns; a
database rebuilt from public exports does not, and the flag refuses there.

Rows whose coordinates are only a country centroid (location_precision =
'country') are left off the map and counted, instead of being stacked on one
point. They stay in the directory and in search, and their ids are listed in
data/map/unplaced.json.

data/repair_map_points.py applies the same two rules to a published file when
no database is at hand, and its --check mode runs in CI. This script's output
passes that check with nothing left to repair.

Known gap: there is no coordinate masking for sensitive groups here. Every
exported row keeps 4-decimal coordinates (about 11 m) and `rc` (risk_context)
is passed through for a renderer to act on, but nothing is jittered or
withheld by this script.

By default only the properties the published map already carries are written
(id, n, f, m, t, cc, st, ci, src, rc, plus `pr`, the location precision, where
one is recorded). `--include-details` also writes website, description, revenue,
contact URL and verification date. Invitation links (WhatsApp, Discord,
Telegram) are never written.
"""
import argparse
import json
import math
import os
import sys
from collections import defaultdict, Counter
from datetime import datetime, timezone
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import map_rows

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SEARCH_DIR = os.path.join(ROOT, 'data', 'search')
MAP_DIR = os.path.join(ROOT, 'data', 'map')

# Framework sections
SECTIONS = [
    'democracy', 'cooperatives', 'healthcare', 'food', 'education',
    'housing_land', 'conflict', 'energy_digital', 'recreation_arts', 'ecology'
]

# Complementary section pairs (cross-section edges)
COMPLEMENTARY = {
    ('food', 'housing_land'), ('food', 'cooperatives'), ('food', 'ecology'),
    ('housing_land', 'cooperatives'), ('housing_land', 'democracy'),
    ('healthcare', 'education'), ('healthcare', 'conflict'),
    ('energy_digital', 'cooperatives'), ('energy_digital', 'democracy'),
    ('education', 'democracy'), ('ecology', 'food'),
}

# Hosts whose links are invitations to join a group, not a public website.
INVITE_HOSTS = {'chat.whatsapp.com', 'discord.gg', 't.me'}

# Precisions that mean "somewhere in this town or postcode district", drawn on its centroid.
CENTROID_PRECISIONS = ('city', 'postcode_district')

LEGACY_TIER_COLUMNS = {'quality_tier', 'review_status', 'scored_pass'}


def haversine_km(lat1, lon1, lat2, lon2):
    """Fast haversine distance in km."""
    R = 6371
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat/2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon/2)**2
    return R * 2 * math.asin(math.sqrt(a))


def is_invite_link(website):
    if not website:
        return False
    raw = website if '://' in website else 'https://' + website
    try:
        return (urlsplit(raw).hostname or '').lower() in INVITE_HOSTS
    except ValueError:
        return False


def assign_tiers(db):
    """Original completeness rules. Only for a database that has the columns
    they read; called only with --assign-tiers. Writes quality_tier."""
    c = db.cursor()

    c.execute("UPDATE organizations SET quality_tier = NULL WHERE status='active'")

    # Tier A: reviewed rows with both description and website
    c.execute("""UPDATE organizations SET quality_tier = 'tier_a'
                 WHERE status='active' AND review_status='reviewed'
                 AND description IS NOT NULL AND description != ''
                 AND website IS NOT NULL AND website != ''""")
    tier_a = c.rowcount

    # Tier B: sourced rows with enough public detail to show on the map
    c.execute("""UPDATE organizations SET quality_tier = 'tier_b'
                 WHERE status='active' AND quality_tier IS NULL
                 AND (
                      (description IS NOT NULL AND description != '')
                      OR (review_status='reviewed' AND website IS NOT NULL AND website != '')
                      OR source IN ('web_research', 'manual_curation', 'ProPublica')
                  )""")
    tier_b = c.rowcount

    # Tier C: passed the keyword scorer but has not been reviewed
    c.execute("""UPDATE organizations SET quality_tier = 'tier_c'
                 WHERE status='active' AND quality_tier IS NULL
                 AND scored_pass = 1""")
    tier_c = c.rowcount

    # Tier D: everything else that's active
    c.execute("""UPDATE organizations SET quality_tier = 'tier_d'
                 WHERE status='active' AND quality_tier IS NULL""")
    tier_d = c.rowcount

    db.commit()
    print(f"Assigned tiers: A {tier_a:,}  B {tier_b:,}  C {tier_c:,}  D {tier_d:,}")


def read_tier_counts(db, columns):
    """Recorded tiers across active, unmerged rows. 'none' is no recorded tier."""
    c = db.cursor()
    c.execute(f"""SELECT {map_rows.tier_sql(columns)} AS t, COUNT(*)
                  FROM organizations WHERE {map_rows.active_sql(columns)} GROUP BY t""")
    counts = {t: 0 for t in map_rows.ALL_TIERS}
    counts['none'] = 0
    for tier, n in c.fetchall():
        counts[tier if tier in map_rows.ALL_TIERS else 'none'] += n
    print(f"Tier A (curated):    {counts['A']:>8,}")
    print(f"Tier B (matched):    {counts['B']:>8,}")
    print(f"Tier C (inferred):   {counts['C']:>8,}")
    print(f"Tier D (unverified): {counts['D']:>8,}")
    print(f"No recorded tier:    {counts['none']:>8,}")
    return counts


def read_off_map_counts(db, columns):
    """Active rows with coordinates that are deliberately not drawn, and why."""
    c = db.cursor()
    tier = map_rows.tier_sql(columns)
    active = map_rows.active_sql(columns)
    tiers = ','.join(f"'{t}'" for t in map_rows.MAP_TIERS)
    has_coords = 'lat IS NOT NULL AND lon IS NOT NULL'
    out = {'no_recorded_tier': 0, 'tier_d': 0, 'country_centroid_only': 0}
    c.execute(f"""SELECT COUNT(*) FROM organizations
                  WHERE {active} AND {map_rows.located_sql(columns)} AND {tier} IS NULL""")
    out['no_recorded_tier'] = c.fetchone()[0]
    c.execute(f"""SELECT COUNT(*) FROM organizations
                  WHERE {active} AND {map_rows.located_sql(columns)} AND {tier} = 'D'""")
    out['tier_d'] = c.fetchone()[0]
    if 'location_precision' in columns:
        marks = ','.join(f"'{p}'" for p in map_rows.OFF_MAP_PRECISIONS)
        c.execute(f"""SELECT COUNT(*) FROM organizations
                      WHERE {active} AND {has_coords} AND location_precision IN ({marks})
                        AND {tier} IN ({tiers})""")
        out['country_centroid_only'] = c.fetchone()[0]
        c.execute(f"""SELECT country_code, COUNT(*) FROM organizations
                      WHERE {active} AND {has_coords} AND location_precision IN ({marks})
                        AND {tier} IN ({tiers})
                      GROUP BY country_code ORDER BY 2 DESC""")
        out['country_centroid_only_by_country'] = {cc or '': n for cc, n in c.fetchall()}
    return out


def read_unplaced(db, columns):
    """Rows that qualify for the map on tier but have no location to draw.

    Same shape as the file data/repair_map_points.py writes: counts, sources
    and ids per reason. Rows with no recorded tier are not listed here; they
    are counted in stats.json under off_map.
    """
    out = {'counts': {}, 'by_source': {}, 'ids': {}}
    if 'location_precision' not in columns:
        return out
    tiers = ','.join(f"'{t}'" for t in map_rows.MAP_TIERS)
    marks = ','.join(f"'{p}'" for p in map_rows.OFF_MAP_PRECISIONS)
    rows = db.execute(f"""
        SELECT id, source FROM organizations
        WHERE {map_rows.active_sql(columns)} AND lat IS NOT NULL AND lon IS NOT NULL
          AND location_precision IN ({marks}) AND {map_rows.tier_sql(columns)} IN ({tiers})
          AND id IS NOT NULL AND id != ''
    """).fetchall()
    if rows:
        reason = 'no_usable_locality'
        out['counts'][reason] = len(rows)
        sources = Counter(source or '' for _, source in rows)
        out['by_source'][reason] = dict(sorted(sources.items(), key=lambda kv: (-kv[1], kv[0])))
        out['ids'][reason] = sorted(map_rows.public_id(org_id) for org_id, _ in rows)
    return out


def build_map_points(db, columns, include_details=False):
    """Extract map points: the rows map_rows.map_where() selects."""
    c = db.cursor()
    opt = lambda name: map_rows.optional(columns, name)
    c.execute(f"""
        SELECT id, name, lat, lon, framework_area, model_type, website, description,
               country_code, state_province, annual_revenue, source,
               {map_rows.tier_sql(columns)} AS tier_letter,
               city, {opt('contact_url')}, {opt('risk_context')}, {opt('last_verified_at')},
               {opt('location_precision')}
        FROM organizations
        WHERE {map_rows.map_where(columns)}
        ORDER BY
            CASE tier_letter WHEN 'A' THEN 0 WHEN 'B' THEN 1 ELSE 2 END,
            annual_revenue DESC NULLS LAST,
            id
    """)

    points = []
    points_by_id = {}

    for row in c.fetchall():
        (org_id, name, lat, lon, area, mtype, website, desc, cc, state, revenue,
         source, tier_letter, city, contact_url, risk_context, last_verified, precision) = row

        # Truncate fields
        if website:
            website = website.replace('https://', '').replace('http://', '').rstrip('/')
            if len(website) > 60:
                website = website[:60]
        if desc and len(desc) > 150:
            desc = desc[:150].rsplit(' ', 1)[0] + '...'

        point = {
            # Stable id on the wire so URL state can reference an org. Used by
            # selectedId in the map's URL hash and by edge source_id/target_id.
            'id': map_rows.public_id(org_id),
            'n': (name or '')[:80],
            'la': round(lat, 4),
            'lo': round(lon, 4),
            # Empty values are passed through as 'unknown' / ''. A missing
            # section or country is not replaced with a guess.
            'f': map_rows.canonical_section(area),
            'm': mtype or 'nonprofit',
            't': tier_letter,
            'cc': cc or '',
            'st': state or '',
            'ci': city or '',
        }
        if source: point['src'] = source
        # `pr` is the key data/repair_map_points.py writes for a placed point.
        if precision: point['pr'] = precision
        if include_details:
            if website and not is_invite_link(website): point['w'] = website
            if desc: point['d'] = desc
            if revenue and revenue > 0: point['r'] = int(revenue)
            if contact_url and not is_invite_link(contact_url): point['cu'] = contact_url
            if last_verified: point['lv'] = last_verified
        # Always include risk_context so the renderer can decide later whether
        # to jitter or hide. Default 'normal' makes the field cheap to ship.
        point['rc'] = risk_context or 'normal'

        points.append(point)
        points_by_id[point['id']] = point

    print(f"\nMap points: {len(points):,}")
    tier_counts = Counter(p['t'] for p in points)
    for t in map_rows.MAP_TIERS:
        print(f"  Tier {t}: {tier_counts.get(t, 0):,}")

    return points, points_by_id


def build_edges(points, max_distance_km=50, max_edges_per_org=5):
    """Generate derived proximity edges between nearby same-section and complementary-section orgs."""
    print(f"\nBuilding edges (max {max_distance_km}km, max {max_edges_per_org}/org)...")

    # Only use Tier A and B for edges (higher quality)
    tier_ab = [p for p in points if p['t'] in ('A', 'B')]
    print(f"  Using {len(tier_ab):,} Tier A/B points for edge computation")

    if len(tier_ab) > 15000:
        print(f"  WARNING: {len(tier_ab)} points - edge computation may be slow")

    # Spatial index: group by rough grid cell (~50km cells)
    CELL_SIZE = 0.5  # degrees, roughly 50km at mid-latitudes
    grid = defaultdict(list)
    for p in tier_ab:
        cell = (int(p['la'] / CELL_SIZE), int(p['lo'] / CELL_SIZE))
        grid[cell].append(p)

    edges = []
    edge_count_per_org = defaultdict(int)
    seen_pairs = set()
    today_iso = datetime.now(timezone.utc).strftime('%Y-%m-%d')

    def confidence_band(w):
        # Bucket the numeric weight into the brief's enum: high/medium/low.
        if w >= 0.66:
            return 'high'
        if w >= 0.33:
            return 'medium'
        return 'low'

    for cell, cell_points in grid.items():
        # Check this cell and its 8 neighbors
        neighbor_points = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                ncell = (cell[0] + dx, cell[1] + dy)
                if ncell in grid:
                    neighbor_points.extend(grid[ncell])

        for p1 in cell_points:
            if edge_count_per_org[p1['id']] >= max_edges_per_org:
                continue

            candidates = []
            for p2 in neighbor_points:
                if p1['id'] >= p2['id']:
                    continue
                pair = (p1['id'], p2['id'])
                if pair in seen_pairs:
                    continue

                # Check section relationship
                same_section = p1['f'] == p2['f']
                complementary = (p1['f'], p2['f']) in COMPLEMENTARY or (p2['f'], p1['f']) in COMPLEMENTARY

                if not same_section and not complementary:
                    continue

                dist = haversine_km(p1['la'], p1['lo'], p2['la'], p2['lo'])
                if dist <= max_distance_km and dist > 0.5:  # min 500m to avoid self-links
                    edge_type = 'same_section' if same_section else 'complementary'
                    weight = max(0.1, 1.0 - (dist / max_distance_km))
                    candidates.append((dist, weight, p2, edge_type, pair))

            # Take top N closest. Ids break ties so a rebuild gives the same file.
            candidates.sort(key=lambda x: (x[0], x[2]['id']))
            for dist, weight, p2, edge_type, pair in candidates[:max_edges_per_org]:
                if edge_count_per_org[p1['id']] >= max_edges_per_org:
                    break
                if edge_count_per_org[p2['id']] >= max_edges_per_org:
                    continue

                # Build human-readable explanation
                if edge_type == 'same_section':
                    explanation = f"Both are in the {p1['f']} section and within {round(dist, 1)} km of each other"
                else:
                    explanation = f"Complementary sections ({p1['f']} + {p2['f']}) within {round(dist, 1)} km"

                # Stable edge id, source_id/target_id, explicit numeric weight
                # separate from confidence band, evidence array (empty for
                # derived edges), derived flag.
                a_id, b_id = sorted([p1['id'], p2['id']])
                wnum = round(weight, 3)

                edges.append({
                    'id': f'edge_{a_id}_{b_id}',
                    'source_id': p1['id'],
                    'target_id': p2['id'],
                    # Source/target coords are kept so the existing D3 renderer
                    # can resolve endpoints by coord hash.
                    's': [p1['lo'], p1['la']],
                    't': [p2['lo'], p2['la']],
                    'edge_type': 'same_section_proximity' if edge_type == 'same_section' else 'cross_section_complementarity',
                    'weight': wnum,
                    'confidence': confidence_band(wnum),
                    'derived': True,
                    'evidence': [],
                    'explanation': explanation,
                    'created_at': today_iso,
                    'source_script': 'data/build_map_v2.py',
                    # Compact display fields the renderer already uses:
                    'e': edge_type[0],   # 's' (same) or 'c' (complementary)
                    'f': p1['f'],        # section, drives stroke colour
                    'w': wnum,           # legacy alias of weight; renderer reads .w
                })
                seen_pairs.add(pair)
                edge_count_per_org[p1['id']] += 1
                edge_count_per_org[p2['id']] += 1

    print(f"  Generated {len(edges):,} edges")
    type_counts = Counter(e['e'] for e in edges)
    print(f"    Same-section: {type_counts.get('s', 0):,}")
    print(f"    Complementary: {type_counts.get('c', 0):,}")

    return edges


def build_country_aggregates(db, columns):
    """Pre-compute per-country stats for choropleth layer."""
    c = db.cursor()
    tier = map_rows.tier_sql(columns)
    verified = "SUM(CASE WHEN verified=1 THEN 1 ELSE 0 END)" if 'verified' in columns else '0'

    c.execute(f"""
        SELECT country_code, framework_area, COUNT(*), {verified},
               SUM(CASE WHEN {tier} IN ('A','B') THEN 1 ELSE 0 END)
        FROM organizations
        WHERE {map_rows.active_sql(columns)} AND framework_area IS NOT NULL
        GROUP BY country_code, framework_area
    """)

    countries = defaultdict(lambda: {
        'total': 0, 'verified': 0, 'quality': 0,
        'sections': defaultdict(int), 'completeness': 0
    })

    for cc, area, count, verified_n, quality in c.fetchall():
        if not cc:
            continue
        countries[cc]['total'] += count
        countries[cc]['verified'] += (verified_n or 0)
        countries[cc]['quality'] += (quality or 0)
        countries[cc]['sections'][map_rows.canonical_section(area)] += count

    # Compute System Completeness score (0-100)
    for cc, data in countries.items():
        sections_present = len([s for s in SECTIONS if data['sections'].get(s, 0) > 0])
        section_coverage = sections_present / len(SECTIONS)

        # Weight by quality ratio
        quality_ratio = data['quality'] / max(data['total'], 1)

        # Completeness = section coverage * (0.5 + 0.5 * quality_weight)
        data['completeness'] = round(section_coverage * (0.5 + 0.5 * quality_ratio) * 100, 1)
        data['sections_present'] = sections_present

        # Convert sections defaultdict to regular dict for JSON
        data['sections'] = dict(sorted(data['sections'].items()))

    print(f"\nCountry aggregates: {len(countries)} countries")

    # Top 10 by completeness
    top = sorted(countries.items(), key=lambda x: -x[1]['completeness'])[:10]
    print("Top completeness:")
    for cc, data in top:
        print(f"  {cc}: {data['completeness']:.1f}% ({data['sections_present']}/{len(SECTIONS)} sections, {data['total']:,} orgs)")

    return dict(sorted(countries.items()))


def build_state_aggregates(db, columns):
    """Pre-compute per-US-state stats for regional completeness."""
    c = db.cursor()
    tiers = ','.join(f"'{t}'" for t in map_rows.MAP_TIERS)

    c.execute(f"""
        SELECT state_province, framework_area, COUNT(*)
        FROM organizations
        WHERE {map_rows.active_sql(columns)} AND country_code='US' AND state_province IS NOT NULL
          AND framework_area IS NOT NULL AND {map_rows.tier_sql(columns)} IN ({tiers})
        GROUP BY state_province, framework_area
    """)

    states = defaultdict(lambda: {'total': 0, 'sections': defaultdict(int)})

    for state, area, count in c.fetchall():
        states[state]['total'] += count
        states[state]['sections'][map_rows.canonical_section(area)] += count

    for state, data in states.items():
        sections_present = len([s for s in SECTIONS if data['sections'].get(s, 0) > 0])
        data['completeness'] = round((sections_present / len(SECTIONS)) * 100, 1)
        data['sections_present'] = sections_present
        data['sections'] = dict(sorted(data['sections'].items()))

    return dict(sorted(states.items()))


def compute_db_totals(db, columns):
    """Counts that describe the database, not just the map."""
    c = db.cursor()

    # orgs_total_db: every row that has not been merged away. This is the
    # "candidates" number quoted on the homepage.
    c.execute(f"SELECT COUNT(*) FROM organizations WHERE {map_rows.not_merged_sql(columns)}")
    orgs_total_db = c.fetchone()[0]

    # orgs_in_directory: active rows. A subset of total_db.
    c.execute(f"SELECT COUNT(*) FROM organizations WHERE {map_rows.active_sql(columns)}")
    orgs_in_directory = c.fetchone()[0]

    # countries_with_at_least_one_org: every distinct active country code.
    c.execute(f"""SELECT COUNT(DISTINCT country_code)
                  FROM organizations
                  WHERE {map_rows.active_sql(columns)}
                    AND country_code IS NOT NULL AND country_code != ''""")
    countries_with_at_least_one_org = c.fetchone()[0]

    # countries_with_geocoded_org: distinct country codes among the rows that
    # are actually on the map. This is the headline country count.
    c.execute(f"""SELECT COUNT(DISTINCT country_code)
                  FROM organizations
                  WHERE {map_rows.map_where(columns)}
                    AND country_code IS NOT NULL AND country_code != ''""")
    countries_with_geocoded_org = c.fetchone()[0]

    return {
        'orgs_total_db': orgs_total_db,
        'orgs_in_directory': orgs_in_directory,
        'countries_with_at_least_one_org': countries_with_at_least_one_org,
        'countries_with_geocoded_org': countries_with_geocoded_org,
    }


def write_edge_schema(path):
    """Stub JSON Schema for an edge object. Phase 2 will fill in detail."""
    schema = {
        '$schema': 'https://json-schema.org/draft/2020-12/schema',
        '$id': 'https://commonweave.earth/data/map/schema.edge.json',
        'title': 'Commonweave Map Edge',
        'description': 'A single relationship between two organizations on the Commonweave map. Phase 1 stub.',
        'type': 'object',
        'required': ['id', 'source_id', 'target_id', 'edge_type', 'weight', 'confidence', 'derived', 'created_at', 'source_script'],
        'properties': {
            'id': {'type': 'string', 'description': 'Stable edge id, typically edge_<source>_<target> with the lexicographically smaller id first.'},
            'source_id': {'type': 'string', 'description': 'Stable id of one endpoint, e.g. org_12345.'},
            'target_id': {'type': 'string', 'description': 'Stable id of the other endpoint.'},
            'edge_type': {
                'type': 'string',
                'enum': [
                    'verified_relationship',
                    'federation_membership',
                    'attestation',
                    'same_section_proximity',
                    'cross_section_complementarity',
                    'shared_resource',
                    'user_need_match',
                ],
                'description': 'The kind of connection. Phase 1 only emits the two proximity types; Phase 2 adds the rest.',
            },
            'weight': {'type': 'number', 'minimum': 0, 'maximum': 1, 'description': 'Numeric strength of the connection in [0,1].'},
            'confidence': {'type': 'string', 'enum': ['high', 'medium', 'low']},
            'derived': {'type': 'boolean', 'description': 'True if generated by an algorithm, false if a human asserted the relationship.'},
            'evidence': {
                'type': 'array',
                'description': 'Pointers to the data that supports this edge. Empty for derived edges in Phase 1.',
                'items': {
                    'type': 'object',
                    'required': ['type', 'value'],
                    'properties': {
                        'type': {'type': 'string', 'enum': ['url', 'registry', 'manual_note', 'wikidata', 'inference']},
                        'value': {'type': 'string'},
                    },
                },
            },
            'explanation': {'type': 'string', 'description': 'Plain-language description of why this edge exists.'},
            'created_at': {'type': 'string', 'format': 'date'},
            'source_script': {'type': 'string', 'description': 'Path to the script that produced this edge.'},
        },
        'additionalProperties': True,
    }
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(schema, f, indent=2)


def coordinate_sharing(points):
    """How many points sit on a coordinate that other points also use."""
    groups = Counter((p['la'], p['lo']) for p in points)
    largest = groups.most_common(1)[0][1] if groups else 0
    # Points recorded as standing on a city or postcode-district centroid are
    # expected to share it. The rest are not, so they are counted apart.
    exact = Counter((p['la'], p['lo']) for p in points if p.get('pr') not in CENTROID_PRECISIONS)
    return {
        'distinct_coordinates': len(groups),
        'points_sharing_a_coordinate': sum(n for n in groups.values() if n >= 2),
        'points_on_coordinates_shared_by_10_or_more': sum(n for n in groups.values() if n >= 10),
        'coordinates_shared_by_more_than_50': sum(1 for n in groups.values() if n > 50),
        'coordinates_with_more_than_50_points_not_recorded_as_a_centroid':
            sum(1 for n in exact.values() if n > 50),
        'points_by_precision': dict(sorted(Counter(p.get('pr') or 'not_recorded' for p in points).items())),
        'largest_group': largest,
    }


def main():
    parser = argparse.ArgumentParser(description='Build the map data files from the directory database.')
    parser.add_argument('--db', help='database to read (default: COMMONWEAVE_DB, then data/commonweave_directory.db in this clone)')
    parser.add_argument('--assign-tiers', action='store_true',
                        help='recompute quality_tier with the original completeness rules before export; '
                             'needs the quality_tier, review_status and scored_pass columns and writes to the database')
    parser.add_argument('--include-details', action='store_true',
                        help='also write website, description, revenue, contact URL and verification date')
    args = parser.parse_args()

    db_path = map_rows.resolve_db_path(args.db)
    os.makedirs(SEARCH_DIR, exist_ok=True)
    os.makedirs(MAP_DIR, exist_ok=True)

    print("=" * 60)
    print("COMMONWEAVE MAP DATA PIPELINE")
    print("=" * 60)
    print(f"Database: {db_path}")

    if args.assign_tiers:
        import sqlite3
        rw = sqlite3.connect(db_path.as_uri() + '?mode=rw', uri=True)
        missing = LEGACY_TIER_COLUMNS - map_rows.table_columns(rw)
        if missing:
            rw.close()
            sys.exit('--assign-tiers needs ' + ', '.join(sorted(missing)) + ', which this database does not have. '
                     'Tiers here are read from the tier column; nothing was changed.')
        print("\n--- Step 0: Assigning quality tiers (requested) ---")
        assign_tiers(rw)
        rw.close()

    db = map_rows.connect_readonly(db_path)
    columns = map_rows.table_columns(db)

    # Step 1: Read tiers
    print("\n--- Step 1: Reading recorded tiers ---")
    tier_counts = read_tier_counts(db, columns)
    off_map = read_off_map_counts(db, columns)
    unplaced = read_unplaced(db, columns)

    # Step 2: Build map points
    print("\n--- Step 2: Building map points ---")
    points, points_by_id = build_map_points(db, columns, include_details=args.include_details)

    # Step 3: Build edges
    print("\n--- Step 3: Building network edges ---")
    edges = build_edges(points)

    # Step 4: Country aggregates
    print("\n--- Step 4: Building country aggregates ---")
    country_aggs = build_country_aggregates(db, columns)

    # Step 5: State aggregates
    print("\n--- Step 5: Building US state aggregates ---")
    state_aggs = build_state_aggregates(db, columns)

    # Step 6: DB-level totals for the public-facing stats.json.
    print("\n--- Step 6: Computing DB totals ---")
    db_totals = compute_db_totals(db, columns)
    for k, v in db_totals.items():
        print(f"  {k}: {v:,}")

    db.close()

    export_points = points

    # Per-section and per-country counts on the map (the visible data).
    section_counts = Counter(p['f'] for p in export_points)
    country_counts_on_map = Counter(p['cc'] for p in export_points)
    map_tier_counts = Counter(p['t'] for p in export_points)
    edge_type_counts = Counter(e['edge_type'] for e in edges)

    # Write outputs
    print("\n--- Writing outputs ---")

    pts_path = os.path.join(SEARCH_DIR, 'map_points_v2.json')
    with open(pts_path, 'w', encoding='utf-8') as f:
        json.dump(export_points, f, separators=(',', ':'))
    print(f"  map_points_v2.json: {os.path.getsize(pts_path)/1024:.0f} KB ({len(export_points):,} points)")

    # data/map/orgs.geojson, the FeatureCollection the MapLibre-based map
    # reads. Same fields as the compact JSON above, wrapped as Point Features.
    #
    # Coordinates are explicitly clamped to 4 decimals (~11 m precision) so a
    # future regression in the upstream pipeline can't accidentally start
    # emitting 7-decimal coords and bloat the file by 25%+.
    orgs_geojson_path = os.path.join(MAP_DIR, 'orgs.geojson')
    features = []
    for p in export_points:
        feat = {
            'type': 'Feature',
            'id': p['id'],
            'geometry': {
                'type': 'Point',
                'coordinates': [round(p['lo'], 4), round(p['la'], 4)],
            },
            'properties': {k: v for k, v in p.items() if k not in ('lo', 'la')},
        }
        features.append(feat)
    with open(orgs_geojson_path, 'w', encoding='utf-8') as f:
        json.dump({'type': 'FeatureCollection', 'features': features}, f, separators=(',', ':'))
    print(f"  data/map/orgs.geojson: {os.path.getsize(orgs_geojson_path)/1024:.0f} KB ({len(features):,} features)")

    edges_path = os.path.join(SEARCH_DIR, 'map_edges.json')
    with open(edges_path, 'w', encoding='utf-8') as f:
        json.dump(edges, f, separators=(',', ':'))
    print(f"  map_edges.json: {os.path.getsize(edges_path)/1024:.0f} KB ({len(edges):,} edges)")

    aggs_path = os.path.join(SEARCH_DIR, 'map_aggregates.json')
    aggs = {
        'countries': country_aggs,
        'us_states': state_aggs,
        'tier_counts': {t: tier_counts[t] for t in map_rows.ALL_TIERS},
        'sections': SECTIONS,
        'total_points': len(export_points),
        'total_edges': len(edges),
    }
    with open(aggs_path, 'w', encoding='utf-8') as f:
        json.dump(aggs, f, indent=2)
    print(f"  map_aggregates.json: {os.path.getsize(aggs_path)/1024:.0f} KB")

    # Single source of truth for ALL public counts (homepage hero, README,
    # map UI footer, DIRECTORY.md). Anything that wants to print "X orgs in
    # Y countries" reads this file.
    stats = {
        'orgs_total_db': db_totals['orgs_total_db'],
        'orgs_in_directory': db_totals['orgs_in_directory'],
        'orgs_on_map': len(export_points),
        'countries_with_at_least_one_org': db_totals['countries_with_at_least_one_org'],
        'countries_with_geocoded_org': db_totals['countries_with_geocoded_org'],
        'by_tier': {
            'A_curated': map_tier_counts.get('A', 0),
            'B_verified': map_tier_counts.get('B', 0),
            'C_inferred': map_tier_counts.get('C', 0),
            'D_unverified_off_map': tier_counts.get('D', 0),
        },
        # Whole-directory tier counts so consumers can show on-map vs off-map
        # at once. 'none' is rows with no recorded tier.
        'by_tier_full': {
            'A': tier_counts.get('A', 0),
            'B': tier_counts.get('B', 0),
            'C': tier_counts.get('C', 0),
            'D': tier_counts.get('D', 0),
            'none': tier_counts.get('none', 0),
        },
        # Active rows that have coordinates and are deliberately not drawn.
        'off_map': off_map,
        'coordinates': coordinate_sharing(export_points),
        'by_section': dict(sorted(section_counts.items(), key=lambda kv: (-kv[1], kv[0]))),
        'by_country': dict(sorted(country_counts_on_map.items(), key=lambda kv: (-kv[1], kv[0]))),
        'edges_total': len(edges),
        'edges_by_type': dict(edge_type_counts),
        'sections': SECTIONS,
        'last_built': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'last_built_date': datetime.now(timezone.utc).strftime('%Y-%m-%d'),
        'source_script': 'data/build_map_v2.py',
    }
    stats_path = os.path.join(MAP_DIR, 'stats.json')
    with open(stats_path, 'w', encoding='utf-8') as f:
        json.dump(stats, f, indent=2)
    print(f"  data/map/stats.json: {os.path.getsize(stats_path)/1024:.1f} KB")

    # Ids of tiered rows that are not drawn because they have no location.
    unplaced_path = os.path.join(MAP_DIR, 'unplaced.json')
    with open(unplaced_path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({
            'note': 'Organizations that have a recorded tier but no location precise enough to draw: '
                    'their only coordinates are a country centroid. They are left off the map by '
                    'data/build_map_v2.py and remain in the directory and search exports. Records with '
                    'no recorded tier are counted in stats.json under off_map and are not listed here.',
            'date': datetime.now(timezone.utc).strftime('%Y-%m-%d'),
            **unplaced,
        }, f, indent=1)
    print(f"  data/map/unplaced.json: {sum(unplaced['counts'].values()):,} ids")

    # Edge schema stub.
    schema_path = os.path.join(MAP_DIR, 'schema.edge.json')
    write_edge_schema(schema_path)
    print(f"  data/map/schema.edge.json: {os.path.getsize(schema_path)/1024:.1f} KB")

    print("\n--- Public-facing numbers ---")
    print(f"  Candidates in DB:     {stats['orgs_total_db']:>8,}")
    print(f"  In directory:         {stats['orgs_in_directory']:>8,}")
    print(f"  On the map:           {stats['orgs_on_map']:>8,}")
    print(f"  Off the map, no tier: {off_map['no_recorded_tier']:>8,}")
    print(f"  Off the map, country centroid only: {off_map['country_centroid_only']:>8,}")
    print(f"  Countries (any):      {stats['countries_with_at_least_one_org']:>8,}")
    print(f"  Countries (mapped):   {stats['countries_with_geocoded_org']:>8,}")
    print(f"  Edges:                {stats['edges_total']:>8,}")

    print("\n" + "=" * 60)
    print("DONE")
    print("=" * 60)


if __name__ == '__main__':
    main()
