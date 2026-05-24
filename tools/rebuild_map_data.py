"""
rebuild_map_data.py

Rebuilds all map data files from the live DB using the current schema.
Works around the alignment_score / quality_tier columns that were lost
in the 2026-05-04 DB recovery.

Outputs (written to WORKSPACE data dirs, then copied by sync-frontend-stats.js):
  data/search/map_points.json       - compact point array (legacy map reader)
  data/search/map_points_v2.json    - compact point array (v2 map reader)
  data/search/map_meta.json         - counts + breakdowns
  data/search/map_aggregates.json   - country/state aggregates
  data/map/orgs.geojson             - FeatureCollection for MapLibre
  data/map/stats.json               - single source of truth for public counts
"""

import sqlite3
import json
import os
from collections import defaultdict, Counter
from datetime import datetime, timezone

DB_PATH    = r'C:\Users\simon\.openclaw\workspace\commonweave\data\commonweave_directory.db'
SEARCH_DIR = r'C:\Users\simon\.openclaw\workspace\commonweave\data\search'
MAP_DIR    = r'C:\Users\simon\.openclaw\workspace\commonweave\data\map'

# Sections recognised by the frontend
SECTIONS = [
    'democracy', 'cooperatives', 'healthcare', 'food', 'education',
    'housing_land', 'conflict', 'energy_digital', 'recreation_arts', 'ecology'
]

# Map from DB framework_area values to canonical frontend section names
AREA_MAP = {
    'democratic_sovereignty': 'democracy',
    'universal_sufficiency':  'food',
    'transparency_by_default': 'democracy',
    'ecological_equilibrium':  'ecology',
    'economic_democracy':      'cooperatives',
}

def canonical_section(area):
    if not area:
        return 'unknown'
    if area in SECTIONS:
        return area
    return AREA_MAP.get(area, 'unknown')

os.makedirs(SEARCH_DIR, exist_ok=True)
os.makedirs(MAP_DIR, exist_ok=True)

print('Connecting to DB...')
db = sqlite3.connect(DB_PATH)
db.row_factory = sqlite3.Row
c = db.cursor()

# Totals (all orgs, not just mapped)
c.execute('SELECT COUNT(*) FROM organizations')
orgs_total_db = c.fetchone()[0]

c.execute('SELECT COUNT(DISTINCT country_code) FROM organizations WHERE country_code IS NOT NULL AND country_code != ""')
countries_any = c.fetchone()[0]

c.execute('SELECT COUNT(DISTINCT country_code) FROM organizations WHERE lat IS NOT NULL AND lon IS NOT NULL AND country_code IS NOT NULL AND country_code != ""')
countries_geocoded = c.fetchone()[0]

print(f'Total orgs in DB: {orgs_total_db:,}')
print(f'Countries (any): {countries_any}')
print(f'Countries (geocoded): {countries_geocoded}')

# Fetch all mapped orgs
print('Fetching mapped orgs...')
c.execute("""
    SELECT id, name, description, website, city, state_province, country_code,
           framework_area, model_type, tier, source, lat, lon,
           COALESCE(risk_context, 'normal') as risk_context
    FROM organizations
    WHERE lat IS NOT NULL AND lon IS NOT NULL
      AND lat != '' AND lon != ''
    ORDER BY id
""")
rows = c.fetchall()
print(f'Mapped orgs: {len(rows):,}')

# Build points
points = []
section_counts = Counter()
country_counts = Counter()
state_counts   = Counter()
tier_counts    = Counter()

for r in rows:
    try:
        la = float(r['lat'])
        lo = float(r['lon'])
    except (TypeError, ValueError):
        continue

    sec = canonical_section(r['framework_area'])
    section_counts[sec] += 1
    if r['country_code']:
        country_counts[r['country_code']] += 1
    if r['state_province'] and r['country_code'] == 'US':
        state_counts[r['state_province']] += 1
    t = r['tier'] or 'C'
    tier_counts[t] += 1

    points.append({
        'id':  r['id'],
        'n':   r['name'] or '',
        'f':   sec,
        'm':   r['model_type'] or '',
        't':   t,
        'cc':  r['country_code'] or '',
        'st':  r['state_province'] or '',
        'ci':  r['city'] or '',
        'src': r['source'] or '',
        'rc':  r['risk_context'] or 'normal',
        'la':  round(la, 4),
        'lo':  round(lo, 4),
    })

print(f'Valid points built: {len(points):,}')

# --- map_points.json (legacy format - flat array without la/lo labels) ---
map_points_path = os.path.join(SEARCH_DIR, 'map_points.json')
# Legacy format uses coordinate-indexed array: [id, name, lat, lon, section, tier, country]
legacy_points = [
    [p['id'], p['n'], p['la'], p['lo'], p['f'], p['t'], p['cc']]
    for p in points
]
with open(map_points_path, 'w', encoding='utf-8') as f:
    json.dump(legacy_points, f, separators=(',', ':'))
print(f'map_points.json: {os.path.getsize(map_points_path)/1024/1024:.1f} MB ({len(legacy_points):,} points)')

# --- map_points_v2.json (compact dict array, same as build_map_v2 output) ---
pts_v2_path = os.path.join(SEARCH_DIR, 'map_points_v2.json')
export_v2 = [{k: v for k, v in p.items()} for p in points]
with open(pts_v2_path, 'w', encoding='utf-8') as f:
    json.dump(export_v2, f, separators=(',', ':'))
print(f'map_points_v2.json: {os.path.getsize(pts_v2_path)/1024/1024:.1f} MB ({len(export_v2):,} points)')

# --- orgs.geojson (FeatureCollection for MapLibre) ---
geojson_path = os.path.join(MAP_DIR, 'orgs.geojson')
features = []
for p in points:
    feat = {
        'type': 'Feature',
        'id': p['id'],
        'geometry': {
            'type': 'Point',
            'coordinates': [p['lo'], p['la']],
        },
        'properties': {k: v for k, v in p.items() if k not in ('lo', 'la')},
    }
    features.append(feat)
with open(geojson_path, 'w', encoding='utf-8') as f:
    json.dump({'type': 'FeatureCollection', 'features': features}, f, separators=(',', ':'))
print(f'orgs.geojson: {os.path.getsize(geojson_path)/1024/1024:.1f} MB ({len(features):,} features)')

# --- map_meta.json ---
meta = {
    'total': len(points),
    'by_area': dict(sorted(section_counts.items(), key=lambda x: -x[1])),
    'by_country': dict(sorted(country_counts.items(), key=lambda x: -x[1])[:30]),
    'by_state': dict(sorted(state_counts.items(), key=lambda x: -x[1])[:10]),
}
meta_path = os.path.join(SEARCH_DIR, 'map_meta.json')
with open(meta_path, 'w', encoding='utf-8') as f:
    json.dump(meta, f, indent=2)
print(f'map_meta.json: {os.path.getsize(meta_path)} bytes')

# --- map_aggregates.json (country + state aggregates for choropleth) ---
c.execute("""
    SELECT country_code,
           COUNT(*) as cnt,
           COUNT(CASE WHEN lat IS NOT NULL AND lon IS NOT NULL THEN 1 END) as mapped
    FROM organizations
    WHERE country_code IS NOT NULL AND country_code != ''
    GROUP BY country_code
""")
country_aggs = {r['country_code']: {'total': r['cnt'], 'mapped': r['mapped']} for r in c.fetchall()}

c.execute("""
    SELECT state_province,
           COUNT(*) as cnt,
           COUNT(CASE WHEN lat IS NOT NULL AND lon IS NOT NULL THEN 1 END) as mapped
    FROM organizations
    WHERE country_code = 'US' AND state_province IS NOT NULL AND state_province != ''
    GROUP BY state_province
""")
state_aggs = {r['state_province']: {'total': r['cnt'], 'mapped': r['mapped']} for r in c.fetchall()}

aggs = {
    'countries': country_aggs,
    'us_states': state_aggs,
    'tier_counts': dict(tier_counts),
    'sections': SECTIONS,
    'total_points': len(points),
}
aggs_path = os.path.join(SEARCH_DIR, 'map_aggregates.json')
with open(aggs_path, 'w', encoding='utf-8') as f:
    json.dump(aggs, f, indent=2)
print(f'map_aggregates.json: {os.path.getsize(aggs_path)/1024:.0f} KB')

# --- stats.json (single source of truth for public counts) ---
stats = {
    'orgs_total_db': orgs_total_db,
    'orgs_in_directory': orgs_total_db,
    'orgs_on_map': len(points),
    'countries_with_at_least_one_org': countries_any,
    'countries_with_geocoded_org': countries_geocoded,
    'by_tier': {
        'A_curated':         tier_counts.get('A', 0),
        'B_verified':        tier_counts.get('B', 0),
        'C_inferred':        tier_counts.get('C', 0),
        'D_unverified_off_map': tier_counts.get('D', 0),
    },
    'by_section': dict(sorted(section_counts.items(), key=lambda kv: -kv[1])),
    'by_country': dict(sorted(country_counts.items(), key=lambda kv: -kv[1])[:50]),
    'sections': SECTIONS,
    'last_built': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
    'last_built_date': datetime.now(timezone.utc).strftime('%Y-%m-%d'),
    'source_script': 'commonweave/tools/rebuild_map_data.py',
}
stats_path = os.path.join(MAP_DIR, 'stats.json')
with open(stats_path, 'w', encoding='utf-8') as f:
    json.dump(stats, f, indent=2)
print(f'stats.json: {os.path.getsize(stats_path)/1024:.1f} KB')

db.close()
print('\nDone. Run sync-frontend-stats.js to copy to repo and push.')
