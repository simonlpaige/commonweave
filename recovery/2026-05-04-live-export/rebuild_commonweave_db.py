import json, sqlite3, pathlib, hashlib, datetime, re
root = pathlib.Path(r'C:\Users\simon\.openclaw\workspace\commonweave')
clone = root/'recovery/2026-05-04-live-export/commonweave-github'
db_path = root/'data/commonweave_directory.db'
if db_path.exists():
    raise SystemExit(f'Will not overwrite existing DB: {db_path}')
search_dir = clone/'data/search'
map_points_path = search_dir/'map_points_v2.json'
coord_by_id = {}
coord_by_key = {}
if map_points_path.exists():
    for p in json.loads(map_points_path.read_text(encoding='utf-8')):
        name = p.get('n') or ''
        cc = p.get('cc') or ''
        st = p.get('st') or ''
        city = p.get('ci') or ''
        key = (cc.upper(), st.upper(), city.strip().lower(), name.strip().lower())
        coord_by_key[key] = p
        if p.get('id'):
            coord_by_id[p['id']] = p

skip = {'index.json','map_aggregates.json','map_edges.json','map_meta.json','map_points.json','map_points_v2.json'}
files = sorted(p for p in search_dir.glob('*.json') if p.name not in skip)
now = datetime.datetime.utcnow().replace(microsecond=0).isoformat() + 'Z'
conn = sqlite3.connect(db_path)
c = conn.cursor()
c.execute('PRAGMA journal_mode=WAL')
c.execute('''CREATE TABLE organizations (
    id TEXT PRIMARY KEY,
    name TEXT,
    description TEXT,
    website TEXT,
    city TEXT,
    state_province TEXT,
    country TEXT,
    country_code TEXT,
    ntee_code TEXT,
    framework_area TEXT,
    model_type TEXT,
    tier TEXT,
    source TEXT,
    source_file TEXT,
    annual_revenue REAL,
    lat REAL,
    lon REAL,
    geo_source TEXT,
    status TEXT DEFAULT 'active',
    legibility TEXT DEFAULT 'unknown',
    raw_json TEXT,
    created_at TEXT,
    updated_at TEXT
)''')
c.execute('CREATE INDEX idx_org_country ON organizations(country_code)')
c.execute('CREATE INDEX idx_org_country2 ON organizations(country)')
c.execute('CREATE INDEX idx_org_state ON organizations(state_province)')
c.execute('CREATE INDEX idx_org_framework ON organizations(framework_area)')
c.execute('CREATE INDEX idx_org_status ON organizations(status)')
c.execute('''CREATE TABLE sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT,
    url TEXT,
    org_count INTEGER,
    coverage TEXT,
    last_pulled TEXT,
    notes TEXT
)''')
c.execute('''CREATE TABLE framework_areas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT UNIQUE,
    name TEXT,
    description TEXT
)''')
areas = [
 ('democracy','Democratic Infrastructure & Governance','Civic participation, voting, transparency, human rights, governance'),
 ('cooperatives','Wealth Distribution / UBI / Cooperatives','Worker-owned orgs, mutual aid, basic income, credit unions, solidarity economy'),
 ('healthcare','Healthcare','Community health, mental health, medical research, disability'),
 ('food','Food Distribution & Sovereignty','Food banks, agroecology, food sovereignty, hunger, seed saving'),
 ('education','Education','Schools, literacy, open education, libraries, training'),
 ('housing_land','Housing & Land Stewardship','Affordable housing, community land trusts, homelessness, land rights'),
 ('conflict','Conflict Resolution & Restorative Justice','Peacebuilding, mediation, restorative justice, prison reform'),
 ('energy_digital','Energy & Digital Commons','Community energy, renewable co-ops, open source, digital rights'),
 ('recreation_arts','Recreation, Art & Humanities','Arts, culture, museums, public space, creative commons'),
 ('ecology','Ecological Restoration & Environment','Conservation, rewilding, climate, biodiversity, watershed'),
 ('cross_cutting','Cross-Cutting / Human Services','Multi-area, international development, philanthropy, public benefit'),
]
c.executemany('INSERT INTO framework_areas (code,name,description) VALUES (?,?,?)', areas)

def file_region(meta, path):
    stem = path.stem
    if stem.startswith('US_') and stem != 'US_meta':
        return 'US', stem[3:]
    return meta.get('country_code') or stem, meta.get('state') or ''

def stable_id(cc, st, org, ordinal):
    raw = '|'.join([cc or '', st or '', org.get('n') or org.get('name') or '', org.get('c') or org.get('city') or '', org.get('w') or org.get('website') or '', str(ordinal)])
    return 'rec_' + hashlib.sha1(raw.encode('utf-8','ignore')).hexdigest()[:16]

inserted = 0
by_file = []
seen_ids = set()
for path in files:
    data = json.loads(path.read_text(encoding='utf-8', errors='replace'))
    orgs = data.get('orgs') if isinstance(data, dict) else (data if isinstance(data, list) else [])
    if not orgs: continue
    cc, st_from_file = file_region(data if isinstance(data, dict) else {}, path)
    cc = (cc or '').upper()
    st_from_file = (st_from_file or '').upper()
    count_before = inserted
    for i, org in enumerate(orgs):
        if not isinstance(org, dict): continue
        name = org.get('n') or org.get('name') or org.get('title') or ''
        if not name: continue
        city = org.get('c') or org.get('city') or org.get('ci') or ''
        st = (org.get('st') or org.get('state') or st_from_file or '').upper()
        oid = org.get('id') or stable_id(cc, st, org, i)
        if oid in seen_ids:
            oid = stable_id(cc, st, org, i)
        seen_ids.add(oid)
        mp = coord_by_id.get(oid) or coord_by_key.get((cc, st, city.strip().lower(), name.strip().lower())) or {}
        lat = org.get('lat') or org.get('la') or mp.get('la')
        lon = org.get('lon') or org.get('lo') or mp.get('lo')
        framework = org.get('f') or org.get('framework_area') or mp.get('f')
        model = org.get('m') or org.get('model_type') or mp.get('m')
        tier = org.get('tier') or org.get('t') or mp.get('t')
        source = org.get('src') or org.get('source') or data.get('source') or mp.get('src')
        desc = org.get('d') or org.get('description') or ''
        website = org.get('w') or org.get('website') or ''
        ntee = org.get('t') if (cc == 'US' and isinstance(org.get('t'), str) and len(org.get('t')) <= 10) else org.get('ntee_code')
        revenue = org.get('r') or org.get('annual_revenue')
        c.execute('''INSERT INTO organizations (
            id,name,description,website,city,state_province,country,country_code,ntee_code,
            framework_area,model_type,tier,source,source_file,annual_revenue,lat,lon,geo_source,
            status,legibility,raw_json,created_at,updated_at
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''', (
            oid, name, desc, website, city, st, cc, cc, ntee, framework, model, tier, source, path.name,
            revenue, lat, lon, 'map_points_v2' if lat and lon else None, 'active', 'unknown',
            json.dumps(org, ensure_ascii=False), now, now
        ))
        inserted += 1
    by_file.append((path.name, inserted-count_before))

for name, n in by_file:
    c.execute('INSERT INTO sources (name,url,org_count,coverage,last_pulled,notes) VALUES (?,?,?,?,?,?)',
              (name, f'https://github.com/simonlpaige/commonweave/blob/master/data/search/{name}', n, 'recovered from public search export', now, 'Rebuilt after local SQLite DB missing'))
conn.commit()
# metadata sanity
stats = {}
sp = clone/'data/map/stats.json'
if sp.exists():
    stats = json.loads(sp.read_text(encoding='utf-8'))
c.execute('''CREATE TABLE recovery_meta (key TEXT PRIMARY KEY, value TEXT)''')
meta = {
 'rebuilt_at': now,
 'source_repo': 'https://github.com/simonlpaige/commonweave',
 'source_clone': str(clone),
 'source_search_files': str(len(files)),
 'inserted_organizations': str(inserted),
 'stats_orgs_in_directory': str(stats.get('orgs_in_directory','')),
 'stats_orgs_on_map': str(stats.get('orgs_on_map','')),
 'stats_last_built': str(stats.get('last_built','')),
 'note': 'Recovered from public static JSON exports, not the original local-only SQLite file. Some internal columns may be absent.'
}
c.executemany('INSERT INTO recovery_meta (key,value) VALUES (?,?)', meta.items())
conn.commit()
print(json.dumps({
 'db': str(db_path),
 'inserted': inserted,
 'files': len(files),
 'with_coords': c.execute('SELECT COUNT(*) FROM organizations WHERE lat IS NOT NULL AND lon IS NOT NULL').fetchone()[0],
 'countries': c.execute("SELECT COUNT(DISTINCT country_code) FROM organizations WHERE country_code IS NOT NULL AND country_code != ''").fetchone()[0],
 'stats_orgs_in_directory': stats.get('orgs_in_directory'),
 'stats_orgs_on_map': stats.get('orgs_on_map')
}, indent=2))
conn.close()
