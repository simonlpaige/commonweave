"""
build_edges.py: produce data/map/edges.json (and data/map/circuits.json) from
the directory database plus three curated files:

  - data/federations.yaml      (federation hub -> member rules)
  - data/relationships.csv     (manual verified pair-wise partnerships)
  - data/circuits.yaml         (named multi-org "solution circuits")

Edge types emitted:
  - same_section_proximity        (derived: coordination between peers)
  - cross_section_complementarity (derived: complementary sections + models)
  - circuit_candidate             (derived: group jointly fills a circuit's roles)
  - federation_membership         (curated, from federations.yaml)
  - verified_relationship         (curated, from relationships.csv)

Derived pair score (edge weight, 0..1) -- v2, 2026-07-02 red-team rewrite:

    edge_score =
        0.40 * complementarity     # section-pair matrix WITH reasons, model-aware
      + 0.35 * proximity           # exp(-km / 29)  (~20 km half-life)
      + 0.15 * data_quality        # tier letter when trustworthy, else field proxy
      + 0.10 * capacity_diversity  # different model_type = division of labor

Deliberate non-features (red-team 2026-07-02):
  - NO name similarity term. Shared name tokens indicate homonyms / dedup
    candidates, not partners. Name matching lives in the dedup pipeline.
  - NO "same country" pseudo-signal dressed up as shared_resources.

Evidence floors (derived pair edges are dropped unless):
  - both orgs geocoded (by construction),
  - both orgs have a known framework_area,
  - each org has a model_type OR a >= 40 char description.

Derived pair edges below WEAK_LINK_FLOOR (0.60) are suppressed unless --weak.
Curated edges always pass through. Circuit candidates have their own floor
(circuits.yaml defaults.min_score).

Outputs:
  data/map/edges.json     (list of edge objects per data/map/schema.edge.json)
  data/map/circuits.json  (top circuit candidates per country, human-readable)

Test usage against the read-only backup (never writes the DB - opened mode=ro):
  python3 data/build_edges.py \
      --db data/commonweave_directory.db.backup-before-ingest-bridge-20260506-093809 \
      --country GB \
      --out /tmp/edges_test.json \
      --circuits-out data/circuit_candidates_preview.json
"""
import argparse
import csv
import hashlib
import json
import math
import os
import re
import sqlite3
import sys
import time
from collections import defaultdict, Counter
from datetime import datetime, timezone

try:
    import yaml
except ImportError:
    print("PyYAML required: pip install pyyaml", file=sys.stderr)
    sys.exit(1)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
DB_PATH = os.path.join(ROOT, 'data', 'commonweave_directory.db')
MAP_DIR = os.path.join(ROOT, 'data', 'map')
FEDERATIONS_YAML = os.path.join(ROOT, 'data', 'federations.yaml')
RELATIONSHIPS_CSV = os.path.join(ROOT, 'data', 'relationships.csv')
CIRCUITS_YAML = os.path.join(ROOT, 'data', 'circuits.yaml')
DEFAULT_OUT = os.path.join(MAP_DIR, 'edges.json')
DEFAULT_CIRCUITS_OUT = os.path.join(MAP_DIR, 'circuits.json')

SECTIONS = [
    'democracy', 'cooperatives', 'healthcare', 'food', 'education',
    'housing_land', 'conflict', 'energy_digital', 'recreation_arts', 'ecology'
]

# Section-pair complementarity WITH a stated reason. A pair is only worth the
# full complementarity weight when the two orgs also differ in model_type
# (different capacities = something to trade). This is the pairwise shadow of
# the richer role-based circuits in data/circuits.yaml.
COMPLEMENTARY = {
    ('food', 'housing_land'): 'food production and land access reinforce each other',
    ('food', 'cooperatives'): 'cooperative structure can carry local food distribution',
    ('food', 'ecology'): 'regenerative growing links food supply to land health',
    ('housing_land', 'cooperatives'): 'cooperative labor and finance can build on secured land',
    ('housing_land', 'democracy'): 'land decisions need organized community voice',
    ('healthcare', 'education'): 'health education multiplies clinical capacity',
    ('healthcare', 'conflict'): 'crisis response requires both care and de-escalation',
    ('healthcare', 'democracy'): 'neighborhood networks extend clinical reach',
    ('energy_digital', 'cooperatives'): 'community energy runs on cooperative ownership',
    ('energy_digital', 'democracy'): 'energy transitions need civic anchors',
    ('education', 'democracy'): 'civic capacity is built through education',
    ('education', 'cooperatives'): 'technical education incubates new cooperatives',
    ('ecology', 'housing_land'): 'stewardship and tenure keep land healthy and in use',
}

# Distance decay: exp(-km / DECAY_KM). DECAY_KM = 29 gives a ~20 km half-life.
# Rationale (red-team 2026-07-02): operational partnership - shared projects,
# labor, logistics - happens within a metro commute envelope (~20-30 km). The
# old 72 km half-life kept 38% weight at 100 km, silently linking different
# metros. In the hand-labeled precision sample every plausible-useful pair sat
# within 32 km and the median was ~2.6 km.
DECAY_KM = 29.0
MAX_PROX_KM = 50
MAX_EDGES_PER_ORG = 5
WEAK_LINK_FLOOR = 0.60

QUALITY_MAP = {'A': 1.0, 'B': 0.7, 'C': 0.4}
_TIER_OK = re.compile(r'^(tier_)?[abc]$', re.I)


def haversine_km(lat1, lon1, lat2, lon2):
    R = 6371
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    return R * 2 * math.asin(math.sqrt(a))


def proximity_score(dist_km):
    return math.exp(-dist_km / DECAY_KM)


def confidence_band(w):
    if w >= 0.66:
        return 'high'
    if w >= 0.33:
        return 'medium'
    return 'low'


def canonical_org_id(raw_id):
    """Return the id exactly as the node exporter uses it.

    Current DBs store prefixed TEXT ids ('org_762096', 'rec_ab12...',
    'candidate-...') which data/map/orgs.geojson uses verbatim. Legacy DBs
    stored bare integers; those get the historical 'org_' prefix. Never
    double-prefix (the pre-rewrite code emitted 'org_org_*' against current
    schemas, which dangled 100% of new edges)."""
    s = str(raw_id)
    if re.fullmatch(r'\d+', s):
        return f'org_{s}'
    return s


def table_columns(db, table):
    return {r[1] for r in db.execute(f'PRAGMA table_info({table})').fetchall()}


def load_orgs(db, country=None):
    """Pull every active geocoded org. Edges only ever live between these.

    Schema-adaptive: works with the live schema (quality_tier) and the
    2026-05 backup schema (tier, partially polluted with NTEE codes).
    Returns dict raw_db_id -> org dict.
    """
    cols = table_columns(db, 'organizations')
    tier_col = 'quality_tier' if 'quality_tier' in cols else ('tier' if 'tier' in cols else None)
    tier_sel = f", {tier_col}" if tier_col else ", NULL"
    where = ["status='active'", 'lat IS NOT NULL', 'lon IS NOT NULL']
    params = []
    if country:
        where.append('country_code = ?')
        params.append(country)
    sql = f"""
        SELECT id, name, lat, lon, framework_area, country_code,
               model_type, description, website{tier_sel}
        FROM organizations
        WHERE {' AND '.join(where)}
    """
    orgs = {}
    for row in db.execute(sql, params):
        org_id, name, lat, lon, area, cc, model, desc, website, tier = row
        tier = (tier or '').strip()
        if _TIER_OK.match(tier):
            tier_letter = tier.replace('tier_', '').upper()
        else:
            tier_letter = ''  # unknown / polluted (e.g. NTEE codes in 'tier')
        orgs[org_id] = {
            'id': canonical_org_id(org_id),
            '_db_id': org_id,
            'name': name or '',
            'lat': lat,
            'lon': lon,
            'f': area or '',
            'cc': cc or '',
            'm': (model or '').strip(),
            'desc_ok': len((desc or '').strip()) >= 40,
            'website_ok': bool((website or '').strip()),
            'tier': tier_letter,
            '_text': ((name or '') + ' ' + (desc or ''))[:2000].lower(),
        }
    return orgs


def org_quality(p):
    """0..1 data quality for one org. Tier letter when trustworthy, else a
    field-completeness proxy (the backup's tier column is 20% NTEE junk)."""
    if p['tier'] in QUALITY_MAP:
        return QUALITY_MAP[p['tier']]
    q = 0.0
    if p['m']:
        q += 0.4
    if p['desc_ok']:
        q += 0.3
    if p['website_ok']:
        q += 0.3
    return q


def passes_evidence_floor(p):
    """Minimum evidence to be allowed into a derived edge at all."""
    return bool(p['f']) and (bool(p['m']) or p['desc_ok'])


def complement_reason(f1, f2):
    return COMPLEMENTARY.get((f1, f2)) or COMPLEMENTARY.get((f2, f1))


def score_derived(p1, p2, dist_km):
    """v2 weighted score in [0,1]. Returns (score, kind, reason)."""
    same_section = bool(p1['f']) and p1['f'] == p2['f']
    reason = complement_reason(p1['f'], p2['f'])
    models_differ = bool(p1['m']) and bool(p2['m']) and p1['m'] != p2['m']

    if reason:
        complementarity = 1.0 if models_differ else 0.8
        kind = 'complementary'
    elif same_section:
        # Peers: coordination value, capped well below complementarity.
        complementarity = 0.55 if models_differ else 0.35
        kind = 'same_section'
    else:
        return None

    proximity = proximity_score(dist_km)
    quality = min(org_quality(p1), org_quality(p2))
    diversity = 1.0 if models_differ else 0.0

    score = (
        0.40 * complementarity
        + 0.35 * proximity
        + 0.15 * quality
        + 0.10 * diversity
    )
    return round(min(score, 1.0), 4), kind, reason


def _model_phrase(p):
    return p['m'].replace('_', ' ') if p['m'] else 'organization'


def build_proximity_edges(orgs, weak=False):
    """Same-section + complementary pair edges with the v2 score."""
    today_iso = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    points = [p for p in orgs.values() if passes_evidence_floor(p)]

    # Performance + correctness: orgs stacked on country/state centroid dumps
    # (e.g. 11.4k GB orgs on one coordinate) would generate O(n^2) haversine
    # calls inside a single grid cell only to be discarded by the dist<0.5
    # guard. Drop them up front - a fake shared coordinate is not proximity.
    coord_counts = Counter((round(p['lat'], 3), round(p['lon'], 3)) for p in points)
    city_coords = load_city_centroid_coords()
    dump_coords = {c for c, cnt in coord_counts.items()
                   if cnt > 25 and c not in city_coords}
    if dump_coords:
        before = len(points)
        points = [p for p in points
                  if (round(p['lat'], 3), round(p['lon'], 3)) not in dump_coords]
        print(f"  proximity: excluded {before - len(points):,} orgs on "
              f"{len(dump_coords)} centroid dumps")

    CELL = 0.5  # ~50km cells
    grid = defaultdict(list)
    for p in points:
        cell = (int(p['lat'] / CELL), int(p['lon'] / CELL))
        grid[cell].append(p)

    edges = []
    edge_count = defaultdict(int)
    seen = set()

    for cell, cell_points in grid.items():
        neighbours = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                neighbours.extend(grid.get((cell[0] + dx, cell[1] + dy), []))
        for p1 in cell_points:
            if edge_count[p1['_db_id']] >= MAX_EDGES_PER_ORG:
                continue
            cands = []
            for p2 in neighbours:
                if str(p1['_db_id']) >= str(p2['_db_id']):
                    continue
                key = (p1['_db_id'], p2['_db_id'])
                if key in seen:
                    continue
                dist = haversine_km(p1['lat'], p1['lon'], p2['lat'], p2['lon'])
                if dist > MAX_PROX_KM or dist < 0.5:
                    continue
                result = score_derived(p1, p2, dist)
                if not result:
                    continue
                score, kind, reason = result
                if not weak and score < WEAK_LINK_FLOOR:
                    continue
                cands.append((dist, score, p2, kind, reason, key))
            cands.sort(key=lambda x: -x[1])  # highest score first
            for dist, score, p2, kind, reason, key in cands[:MAX_EDGES_PER_ORG]:
                if edge_count[p1['_db_id']] >= MAX_EDGES_PER_ORG:
                    break
                if edge_count[p2['_db_id']] >= MAX_EDGES_PER_ORG:
                    continue
                if kind == 'same_section':
                    edge_type = 'same_section_proximity'
                    explanation = (
                        f"Peers in {p1['f'].replace('_', ' ')} "
                        f"({_model_phrase(p1)} + {_model_phrase(p2)}) "
                        f"within {round(dist, 1)} km - coordination candidates."
                    )
                else:
                    edge_type = 'cross_section_complementarity'
                    explanation = (
                        f"{_model_phrase(p1).capitalize()} ({p1['f'].replace('_', ' ')}) + "
                        f"{_model_phrase(p2)} ({p2['f'].replace('_', ' ')}) "
                        f"within {round(dist, 1)} km - {reason}."
                    )
                a, b = sorted([p1['id'], p2['id']])
                edges.append({
                    'id': f'edge_{a}_{b}',
                    'source_id': p1['id'],
                    'target_id': p2['id'],
                    'edge_type': edge_type,
                    'weight': score,
                    'confidence': confidence_band(score),
                    'derived': True,
                    'explanation': explanation,
                    'created_at': today_iso,
                    'source_script': 'data/build_edges.py',
                    'evidence': [{'type': 'inference', 'value': f'distance={round(dist, 1)}km'}],
                    'f': p1['f'],
                })
                seen.add(key)
                edge_count[p1['_db_id']] += 1
                edge_count[p2['_db_id']] += 1
    return edges


# ---------------------------------------------------------------------------
# Curated edges (federations.yaml / relationships.csv)
# ---------------------------------------------------------------------------

def build_org_ref_index(orgs):
    """Map every plausible spelling of an org reference to the raw db id.

    Curated files historically referenced integer ids ('org_762096' /
    hub_id: 762096) while the current DB stores prefixed TEXT ids. Accept:
    raw db id, canonical id, bare number, 'org_<n>'."""
    idx = {}
    for raw_id, p in orgs.items():
        raw_s = str(raw_id)
        idx[raw_s] = raw_id
        idx[p['id']] = raw_id
        m = re.fullmatch(r'org_(\d+)', raw_s)
        if m:
            idx[m.group(1)] = raw_id
    return idx


def resolve_ref(idx, ref):
    if ref is None:
        return None
    s = str(ref).strip()
    if s in idx:
        return idx[s]
    if re.fullmatch(r'\d+', s) and f'org_{s}' in idx:
        return idx[f'org_{s}']
    m = re.fullmatch(r'org_(\d+)', s)
    if m and m.group(1) in idx:
        return idx[m.group(1)]
    return None


def build_federation_edges(orgs, db):
    """Read federations.yaml and emit federation_membership edges from each
    member org to the hub. Skips federations whose hub is not geocoded."""
    if not os.path.exists(FEDERATIONS_YAML):
        print("  federations.yaml missing, skipping federation edges")
        return []
    with open(FEDERATIONS_YAML, 'r', encoding='utf-8') as f:
        cfg = yaml.safe_load(f)
    today_iso = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    idx = build_org_ref_index(orgs)

    edges = []
    c = db.cursor()
    for fed in cfg.get('federations', []):
        hub_key = resolve_ref(idx, fed.get('hub_id'))
        if hub_key is None:
            print(f"  skipping {fed.get('name')}: hub {fed.get('hub_id')} not geocoded/active")
            continue
        hub = orgs[hub_key]
        members = fed.get('members') or {}
        member_ids = set()
        if 'from_source' in members:
            src = members['from_source']
            c.execute("""SELECT id FROM organizations
                         WHERE source = ? AND status='active'
                           AND lat IS NOT NULL AND lon IS NOT NULL""", (src,))
            for (mid,) in c.fetchall():
                if mid != hub_key and mid in orgs:
                    member_ids.add(mid)
        for mid in members.get('member_ids', []) or []:
            resolved = resolve_ref(idx, mid)
            if resolved and resolved != hub_key:
                member_ids.add(resolved)

        for mid in member_ids:
            m = orgs[mid]
            a, b = sorted([hub['id'], m['id']])
            explanation = (
                f"{m['name']} is listed as a member of {fed.get('short') or fed.get('name')}."
            )
            edges.append({
                'id': f'edge_fed_{a}_{b}',
                'source_id': m['id'],
                'target_id': hub['id'],
                'edge_type': 'federation_membership',
                'weight': 0.9,
                'confidence': 'high',
                'derived': False,
                'explanation': explanation,
                'created_at': today_iso,
                'source_script': 'data/build_edges.py (federations.yaml)',
                'evidence': [
                    {'type': 'registry', 'value': fed.get('source_url', fed.get('name', ''))},
                ],
                'f': hub['f'],
                'federation': fed.get('short') or fed.get('name'),
            })
        print(f"  {fed.get('short') or fed.get('name')}: {len(member_ids)} federation_membership edges")
    return edges


def build_verified_edges(orgs):
    """Read relationships.csv and emit verified_relationship edges. Both
    endpoints must be geocoded + active; rows that reference an off-map org
    are skipped with a count."""
    if not os.path.exists(RELATIONSHIPS_CSV):
        print("  relationships.csv missing, skipping verified edges")
        return []
    today_iso = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    idx = build_org_ref_index(orgs)
    edges = []
    skipped = 0
    with open(RELATIONSHIPS_CSV, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            sid = resolve_ref(idx, row.get('source_id'))
            tid = resolve_ref(idx, row.get('target_id'))
            if sid is None or tid is None or sid == tid:
                skipped += 1
                continue
            s = orgs[sid]
            t = orgs[tid]
            a, b = sorted([s['id'], t['id']])
            edges.append({
                'id': row.get('id') or f'edge_rel_{a}_{b}',
                'source_id': s['id'],
                'target_id': t['id'],
                'edge_type': 'verified_relationship',
                'weight': 0.95,
                'confidence': 'high',
                'derived': False,
                'explanation': row.get('description') or 'Verified partnership.',
                'created_at': today_iso,
                'source_script': 'data/build_edges.py (relationships.csv)',
                'evidence': [{'type': 'url', 'value': row.get('source_url', '')}],
                'f': s['f'],
                'relationship_type': row.get('relationship_type', ''),
            })
    print(f"  verified_relationship: {len(edges)} edges (skipped {skipped} off-map rows)")
    return edges


# ---------------------------------------------------------------------------
# Circuit candidates (data/circuits.yaml)
# ---------------------------------------------------------------------------

class RoleMatcher:
    def __init__(self, clause):
        self.frameworks = set(clause.get('framework') or [])
        self.models = set(clause.get('model') or [])
        kws = clause.get('keywords') or []
        self.kw_re = None
        if kws:
            parts = [r'\b' + re.escape(k.lower()) for k in kws]
            self.kw_re = re.compile('|'.join(parts))

    def matches(self, p):
        """Return a specificity score: 0 = no match; 1 = framework/model-only
        match; 2+len(kw) = keyword match (longer keywords are more specific).
        Exclusive role assignment uses this so an org lands in the role it
        matches MOST specifically ("food bank" beats "garden"-in-a-city-name)."""
        if self.frameworks and p['f'] not in self.frameworks:
            return 0
        if self.models and p['m'] not in self.models:
            return 0
        if self.kw_re:
            hit = self.kw_re.search(p['_text'])
            if not hit:
                return 0
            return 2 + (hit.end() - hit.start())
        # An empty clause must not match everything.
        return 1 if (self.frameworks or self.models) else 0


def load_circuits():
    if not os.path.exists(CIRCUITS_YAML):
        print("  circuits.yaml missing, skipping circuit candidates")
        return None
    with open(CIRCUITS_YAML, 'r', encoding='utf-8') as f:
        cfg = yaml.safe_load(f)
    defaults = cfg.get('defaults') or {}
    circuits = []
    for c in cfg.get('circuits', []):
        roles = []
        for r in c.get('roles', []):
            clauses = [RoleMatcher(cl) for cl in (r.get('match') or {}).get('any', [])]
            roles.append({
                'key': r['key'],
                'label': r.get('label', r['key']),
                'required': r.get('required', True),
                'clauses': clauses,
            })
        circuits.append({
            'id': c['id'],
            'name': c.get('name', c['id']),
            'problem': (c.get('problem') or '').strip(),
            'evidence': c.get('evidence', ''),
            'explanation': c.get('explanation', 'could work as a circuit'),
            'max_span_km': c.get('max_span_km', defaults.get('max_span_km', 40)),
            'min_score': c.get('min_score', defaults.get('min_score', 0.55)),
            'roles': roles,
        })
    return circuits


def org_role_specificity(p, role):
    """Best specificity across the role's clauses (0 = no match)."""
    best = 0
    for cl in role['clauses']:
        s = cl.matches(p)
        if s > best:
            best = s
    return best


# Umbrella bodies (trade associations, state/national councils, federations)
# coordinate their sectors; they are not neighborhood actors. Including them
# in local circuits produces junk like "Credit Union Coalition of Alabama"
# playing the community-finance role in a Montgomery circuit. They still get
# federation_membership edges - just never circuit membership.
UMBRELLA_RE = re.compile(
    r'\b(national|international|federal|statewide) .{0,40}\b'
    r'(association|council|coalition|federation|network|alliance|league)\b'
    r'|\b(association|council|coalition|federation|alliance|league) of\b'
    r'|\bstate (association|council|board|office)\b', re.I)


def is_umbrella(p):
    return bool(UMBRELLA_RE.search(p['name']))


def load_city_centroid_coords():
    """Known city-centroid coordinates from the map build. Orgs stacked on a
    KNOWN city centroid are genuinely 'same city' — orgs stacked on any OTHER
    heavily shared coordinate are country/state centroid dumps with no usable
    location, and must not be treated as neighbors."""
    path = os.path.join(MAP_DIR, 'city_centroids.json')
    coords = set()
    try:
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        rows = data.get('cities', data) if isinstance(data, dict) else data
        for c in rows if isinstance(rows, list) else []:
            lat = c.get('lat') if isinstance(c, dict) else None
            lon = c.get('lon') if isinstance(c, dict) else None
            if lat is not None and lon is not None:
                coords.add((round(float(lat), 3), round(float(lon), 3)))
    except Exception:
        pass
    return coords


def score_group(members_by_role, circuit):
    """Composite for a filled circuit. members_by_role: {role_key: org}."""
    members = list(members_by_role.values())
    dists = []
    for i in range(len(members)):
        for j in range(i + 1, len(members)):
            dists.append(haversine_km(members[i]['lat'], members[i]['lon'],
                                      members[j]['lat'], members[j]['lon']))
    avg_d = sum(dists) / len(dists) if dists else 0.0
    max_d = max(dists) if dists else 0.0
    # Same-city groups (all members on one city centroid) are real, but
    # "0.0 km" overstates it: treat as ~3 km of intra-city distance so
    # scores differentiate on quality/coverage instead of all pinning at max.
    prox = proximity_score(avg_d if avg_d > 0 else 3.0)
    quality = min(org_quality(m) for m in members)
    optional = [r for r in circuit['roles'] if not r['required']]
    if optional:
        filled_opt = sum(1 for r in optional if r['key'] in members_by_role)
        coverage = 0.8 + 0.2 * (filled_opt / len(optional))
    else:
        coverage = 1.0
    score = 0.55 * prox + 0.25 * quality + 0.20 * coverage
    return round(score, 4), round(avg_d, 1), round(max_d, 1)


def circuit_explanation(circuit, members_by_role):
    parts = []
    for role in circuit['roles']:
        m = members_by_role.get(role['key'])
        if m:
            parts.append(f"{m['name']} ({role['label']})")
    return f"Together: {' + '.join(parts)} {circuit['explanation']}."


def build_circuit_candidates(orgs, circuits):
    """Find groups of nearby orgs that jointly fill a circuit's roles.

    Blocking: ~40 km grid cells; seeds are drawn from the circuit's scarcest
    role; other roles filled by the nearest matching org within max_span_km.
    Groups are greedily accepted best-score-first, disjoint per circuit (an
    org anchors at most one accepted group per circuit)."""
    today_iso = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    pool = [p for p in orgs.values() if passes_evidence_floor(p)]

    # Exclude coordinate dumps: any exact coordinate shared by >25 orgs that
    # is NOT a known city centroid is a country/state fallback (e.g. 11k UK
    # orgs at 55.38,-3.44). Those orgs have no usable location, and "0 km
    # apart" claims built on them are false.
    coord_counts = Counter((round(p['lat'], 3), round(p['lon'], 3)) for p in pool)
    city_coords = load_city_centroid_coords()
    dump_coords = {c for c, n in coord_counts.items()
                   if n > 25 and c not in city_coords}
    before = len(pool)
    pool = [p for p in pool if (round(p['lat'], 3), round(p['lon'], 3)) not in dump_coords]
    if dump_coords:
        print(f"  circuits: excluded {before - len(pool):,} orgs on "
              f"{len(dump_coords)} country/state centroid dumps")

    edges = []
    groups_out = []

    for circuit in circuits:
        # 1. match orgs to roles — EXCLUSIVE assignment: each org fills only
        # the role it matches most specifically. Without this, "Hawaiian
        # Gardens Food Bank" fills the grower role via the keyword "garden"
        # in its city name while obviously being a food-access org.
        role_orgs = {r['key']: [] for r in circuit['roles']}
        spec_by_id = {}
        for p in pool:
            if is_umbrella(p):
                continue
            best_role, best_spec = None, 0
            for r in circuit['roles']:
                s = org_role_specificity(p, r)
                if s > best_spec:
                    best_role, best_spec = r, s
            if best_role is not None:
                role_orgs[best_role['key']].append(p)
                spec_by_id[p['_db_id']] = best_spec
        required = [r for r in circuit['roles'] if r['required']]
        if any(not role_orgs[r['key']] for r in required):
            continue

        # 2. block by grid cell sized to the circuit's span
        cell_deg = max(circuit['max_span_km'] / 111.0, 0.05)
        grids = {}
        for r in circuit['roles']:
            g = defaultdict(list)
            for p in role_orgs[r['key']]:
                g[(int(p['lat'] / cell_deg), int(p['lon'] / cell_deg))].append(p)
            grids[r['key']] = g

        # 3. seed from the scarcest required role
        seed_role = min(required, key=lambda r: len(role_orgs[r['key']]))
        candidates = []
        for seed in role_orgs[seed_role['key']]:
            cell = (int(seed['lat'] / cell_deg), int(seed['lon'] / cell_deg))
            members = {seed_role['key']: seed}
            ok = True
            for r in circuit['roles']:
                if r['key'] == seed_role['key']:
                    continue
                best, best_d = None, None
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        for p in grids[r['key']].get((cell[0] + dx, cell[1] + dy), []):
                            if p['_db_id'] == seed['_db_id']:
                                continue
                            if p['_db_id'] in {m['_db_id'] for m in members.values()}:
                                continue
                            d = haversine_km(seed['lat'], seed['lon'], p['lat'], p['lon'])
                            if d <= circuit['max_span_km'] and (best_d is None or d < best_d):
                                best, best_d = p, d
                if best is not None:
                    members[r['key']] = best
                elif r['required']:
                    ok = False
                    break
            if not ok:
                continue
            # Evidence gate: at least two members must have earned their role
            # via an actual KEYWORD hit (spec >= 2), not just a broad
            # framework/model bucket. Framework-only groups are where the
            # "legal aid network as co-op apex" junk comes from.
            kw_backed = sum(1 for m in members.values()
                            if spec_by_id.get(m['_db_id'], 0) >= 2)
            if kw_backed < 2:
                continue
            score, avg_d, max_d = score_group(members, circuit)
            if score < circuit['min_score']:
                continue
            candidates.append((score, avg_d, max_d, members))

        # 4. greedy accept, disjoint per circuit
        candidates.sort(key=lambda x: -x[0])
        used = set()
        for score, avg_d, max_d, members in candidates:
            ids = {m['_db_id'] for m in members.values()}
            if ids & used:
                continue
            used |= ids
            member_ids_sorted = sorted(m['id'] for m in members.values())
            gid = circuit['id'] + '_' + hashlib.sha1(
                '|'.join(member_ids_sorted).encode()).hexdigest()[:10]
            explanation = circuit_explanation(circuit, members)
            lat_c = sum(m['lat'] for m in members.values()) / len(members)
            lon_c = sum(m['lon'] for m in members.values()) / len(members)
            groups_out.append({
                'group_id': gid,
                'circuit': circuit['id'],
                'circuit_name': circuit['name'],
                'problem': circuit['problem'],
                'evidence': circuit['evidence'],
                'score': score,
                'avg_km': avg_d,
                'span_km': max_d,
                'country': members[list(members)[0]]['cc'],
                'centroid': [round(lat_c, 4), round(lon_c, 4)],
                'explanation': explanation,
                'members': [
                    {
                        'id': m['id'],
                        'name': m['name'],
                        'role': rk,
                        'role_label': next(r['label'] for r in circuit['roles'] if r['key'] == rk),
                        'framework': m['f'],
                        'model': m['m'],
                    }
                    for rk, m in members.items()
                ],
            })
            # clique edges between members
            mlist = list(members.items())
            for i in range(len(mlist)):
                for j in range(i + 1, len(mlist)):
                    a_org, b_org = mlist[i][1], mlist[j][1]
                    a, b = sorted([a_org['id'], b_org['id']])
                    edges.append({
                        'id': f'edge_circuit_{gid}_{a}_{b}',
                        'source_id': a,
                        'target_id': b,
                        'edge_type': 'circuit_candidate',
                        'weight': score,
                        'confidence': confidence_band(score),
                        'derived': True,
                        'explanation': explanation,
                        'created_at': today_iso,
                        'source_script': 'data/build_edges.py (circuits.yaml)',
                        'evidence': [
                            {'type': 'inference', 'value': f'circuit={circuit["id"]} group={gid} span={max_d}km'},
                            {'type': 'manual_note', 'value': f'pattern documented in {circuit["evidence"]}'},
                        ],
                        'circuit': circuit['id'],
                        'group_id': gid,
                    })
    return edges, groups_out


def write_circuits_json(groups, circuits, path, per_country=10, per_circuit_per_country=3):
    """Human-readable top circuit candidates per country for the frontend."""
    by_country = defaultdict(list)
    for g in sorted(groups, key=lambda g: -g['score']):
        by_country[g['country'] or '??'].append(g)
    trimmed = {}
    for cc, gs in by_country.items():
        picked, per_c = [], Counter()
        for g in gs:
            if per_c[g['circuit']] >= per_circuit_per_country:
                continue
            picked.append(g)
            per_c[g['circuit']] += 1
            if len(picked) >= per_country:
                break
        trimmed[cc] = picked
    payload = {
        'generated_at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'source_script': 'data/build_edges.py',
        'note': (
            'Circuit candidates: groups of nearby organizations that jointly fill '
            'the roles of a documented solution circuit. Derived, unverified - '
            'treat as introductions worth making, not existing partnerships.'
        ),
        'circuits': [
            {'id': c['id'], 'name': c['name'], 'problem': c['problem'], 'evidence': c['evidence']}
            for c in circuits
        ],
        'total_candidates': len(groups),
        'candidates_by_country': trimmed,
    }
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(payload, f, indent=1, ensure_ascii=False)
    print(f"Wrote {path} ({os.path.getsize(path) / 1024:.1f} KB, {len(groups)} groups, {len(trimmed)} countries)")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--weak', action='store_true',
                        help=f'Include derived pair edges with score < {WEAK_LINK_FLOOR}')
    parser.add_argument('--db', default=DB_PATH, help='SQLite DB path (opened read-only)')
    parser.add_argument('--country', default='', help='Restrict to one country_code (testing)')
    parser.add_argument('--out', default=DEFAULT_OUT)
    parser.add_argument('--circuits-out', default=DEFAULT_CIRCUITS_OUT,
                        help='Where to write circuits.json (use a *_preview path when testing)')
    parser.add_argument('--no-circuits', action='store_true', help='Skip circuit candidates')
    parser.add_argument('--legacy-out', default='',
                        help='Optional: also write a legacy compact edges file. Empty disables.')
    args = parser.parse_args()

    t0 = time.time()
    os.makedirs(MAP_DIR, exist_ok=True)

    print(f"Loading orgs from {args.db} (read-only)...")
    db = sqlite3.connect(f'file:{os.path.abspath(args.db)}?mode=ro', uri=True)
    orgs = load_orgs(db, country=args.country or None)
    print(f"  {len(orgs):,} geocoded active orgs" + (f" in {args.country}" if args.country else ""))

    print("\nBuilding federation_membership edges...")
    fed_edges = build_federation_edges(orgs, db)

    print("\nBuilding verified_relationship edges...")
    verified_edges = build_verified_edges(orgs)

    print("\nBuilding proximity edges (derived, v2 score)...")
    prox_edges = build_proximity_edges(orgs, weak=args.weak)
    floor_note = f"(score floor {WEAK_LINK_FLOOR})" if not args.weak else "(no score floor: --weak)"
    print(f"  {len(prox_edges):,} proximity edges {floor_note}")

    circuit_edges, circuit_groups = [], []
    if not args.no_circuits:
        print("\nBuilding circuit candidates (circuits.yaml)...")
        circuits = load_circuits()
        if circuits:
            circuit_edges, circuit_groups = build_circuit_candidates(orgs, circuits)
            per_circuit = Counter(g['circuit'] for g in circuit_groups)
            print(f"  {len(circuit_groups):,} circuit groups -> {len(circuit_edges):,} circuit_candidate edges")
            for k, v in per_circuit.most_common():
                print(f"    {k}: {v:,} groups")
            write_circuits_json(circuit_groups, circuits, args.circuits_out)

    db.close()

    # Curated first, then circuits, then pair edges. De-duplicated by id.
    all_edges = verified_edges + fed_edges + circuit_edges + prox_edges
    seen_ids = set()
    deduped = []
    for e in all_edges:
        if e['id'] in seen_ids:
            continue
        seen_ids.add(e['id'])
        deduped.append(e)

    counts = Counter(e['edge_type'] for e in deduped)
    print(f"\nTotal: {len(deduped):,} edges")
    for k, v in counts.most_common():
        print(f"  {k}: {v:,}")

    with open(args.out, 'w', encoding='utf-8') as f:
        json.dump(deduped, f, separators=(',', ':'))
    print(f"\nWrote {args.out} ({os.path.getsize(args.out) / 1024:.1f} KB)")

    if args.legacy_out:
        os.makedirs(os.path.dirname(args.legacy_out), exist_ok=True)
        with open(args.legacy_out, 'w', encoding='utf-8') as f:
            json.dump(deduped, f, separators=(',', ':'))
        print(f"Wrote legacy alias {args.legacy_out}")

    # Patch stats.json ONLY on a real (default-path, unfiltered) build so test
    # runs never touch public counts.
    stats_path = os.path.join(MAP_DIR, 'stats.v3.json')
    is_real_build = (os.path.abspath(args.out) == os.path.abspath(DEFAULT_OUT)) and not args.country
    if is_real_build and os.path.exists(stats_path):
        with open(stats_path, 'r', encoding='utf-8') as f:
            stats = json.load(f)
        stats['edges_total'] = len(deduped)
        stats['edges_by_type'] = dict(counts)
        stats['circuit_groups_total'] = len(circuit_groups)
        stats['edges_built_by'] = 'data/build_edges.py'
        stats['edges_built_at'] = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        with open(stats_path, 'w', encoding='utf-8') as f:
            json.dump(stats, f, indent=2)
        print(f"Patched edge counts into {stats_path}")
    elif not is_real_build:
        print("Test build (custom --out or --country): stats.json left untouched.")

    print(f"\nDone in {time.time() - t0:.1f}s")


if __name__ == '__main__':
    main()
