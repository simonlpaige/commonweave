import json, sqlite3, pathlib, hashlib, datetime, shutil
root = pathlib.Path(r'C:\Users\simon\.openclaw\workspace\commonweave')
clone = root/'recovery/2026-05-04-live-export/commonweave-github'
db_path = root/'data/commonweave_directory.db'
if not db_path.exists():
    raise SystemExit(f'Missing DB: {db_path}')
backup = db_path.with_suffix(db_path.suffix + '.backup-before-enhance-20260504')
if not backup.exists():
    shutil.copy2(db_path, backup)
now = datetime.datetime.utcnow().replace(microsecond=0).isoformat() + 'Z'
con = sqlite3.connect(db_path)
cur = con.cursor()

def scalar(sql, args=()):
    return cur.execute(sql, args).fetchone()[0]

def clean(v):
    return '' if v is None else str(v).strip()

def key(cc, st, city, name, website=''):
    return (clean(cc).upper(), clean(st).upper(), clean(city).lower(), clean(name).lower(), clean(website).lower())

def stable_id(prefix, parts):
    raw = '|'.join(clean(p) for p in parts)
    return prefix + hashlib.sha1(raw.encode('utf-8','ignore')).hexdigest()[:16]

before = {
    'orgs': scalar('select count(*) from organizations'),
    'mapped': scalar('select count(*) from organizations where lat is not null and lon is not null'),
    'countries': scalar("select count(distinct country_code) from organizations where country_code is not null and country_code != ''"),
}
existing_ids = {r[0] for r in cur.execute('select id from organizations')}
existing_keys = set()
for row in cur.execute("select country_code,state_province,city,name,coalesce(website,'') from organizations"):
    existing_keys.add(key(*row))

# Add map-only records absent from search exports. These do not recover descriptions/websites,
# but they restore the map layer and country coverage from public static exports.
map_path = clone/'data/search/map_points_v2.json'
points = json.loads(map_path.read_text(encoding='utf-8')) if map_path.exists() else []
inserted_map_only = 0
updated_coords = 0
for p in points:
    oid = clean(p.get('id'))
    name = clean(p.get('n'))
    if not name:
        continue
    cc = clean(p.get('cc')).upper()
    st = clean(p.get('st')).upper()
    city = clean(p.get('ci'))
    lat = p.get('la')
    lon = p.get('lo')
    k = key(cc, st, city, name)
    if oid in existing_ids:
        cur.execute("update organizations set lat=coalesce(lat, ?), lon=coalesce(lon, ?), geo_source=coalesce(geo_source, 'map_points_v2'), framework_area=coalesce(framework_area, ?), model_type=coalesce(model_type, ?), tier=coalesce(tier, ?), source=coalesce(source, ?), updated_at=? where id=?", (lat, lon, p.get('f'), p.get('m'), p.get('t'), p.get('src'), now, oid))
        updated_coords += 1
        continue
    if k in existing_keys:
        cur.execute("update organizations set lat=coalesce(lat, ?), lon=coalesce(lon, ?), geo_source=coalesce(geo_source, 'map_points_v2'), framework_area=coalesce(framework_area, ?), model_type=coalesce(model_type, ?), tier=coalesce(tier, ?), source=coalesce(source, ?), updated_at=? where upper(coalesce(country_code,''))=? and upper(coalesce(state_province,''))=? and lower(coalesce(city,''))=? and lower(coalesce(name,''))=?", (lat, lon, p.get('f'), p.get('m'), p.get('t'), p.get('src'), now, cc, st, city.lower(), name.lower()))
        updated_coords += 1
        continue
    new_id = oid or stable_id('map_', [cc, st, city, name, lat, lon])
    if new_id in existing_ids:
        new_id = stable_id('map_', [cc, st, city, name, lat, lon, inserted_map_only])
    cur.execute('''insert into organizations (
        id,name,description,website,city,state_province,country,country_code,ntee_code,
        framework_area,model_type,tier,source,source_file,annual_revenue,lat,lon,geo_source,
        status,legibility,raw_json,created_at,updated_at
    ) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''', (
        new_id, name, '', '', city, st, cc, cc, None,
        p.get('f'), p.get('m'), p.get('t'), p.get('src'), 'map_points_v2.json', None, lat, lon, 'map_points_v2',
        'active', 'map_only', json.dumps(p, ensure_ascii=False), now, now
    ))
    existing_ids.add(new_id); existing_keys.add(k); inserted_map_only += 1

# Record source/stat metadata.
stats_path = clone/'data/map/stats.json'
stats = json.loads(stats_path.read_text(encoding='utf-8')) if stats_path.exists() else {}
cur.execute("create table if not exists recovery_meta (key text primary key, value text)")
meta = {
    'enhanced_at': now,
    'enhancement_script': str(pathlib.Path(__file__)),
    'backup_before_enhance': str(backup),
    'map_only_records_inserted': str(inserted_map_only),
    'coordinate_rows_touched': str(updated_coords),
    'stats_orgs_in_directory': str(stats.get('orgs_in_directory','')),
    'stats_orgs_on_map': str(stats.get('orgs_on_map','')),
    'stats_last_built': str(stats.get('last_built','')),
    'fidelity_warning': 'Rebuilt from public static exports. map_only rows may lack website/description. Original SQLite not found.'
}
cur.executemany('insert or replace into recovery_meta (key,value) values (?,?)', meta.items())
con.commit()
after = {
    'orgs': scalar('select count(*) from organizations'),
    'mapped': scalar('select count(*) from organizations where lat is not null and lon is not null'),
    'countries': scalar("select count(distinct country_code) from organizations where country_code is not null and country_code != ''"),
    'map_only': scalar("select count(*) from organizations where legibility='map_only'"),
}
print(json.dumps({'db': str(db_path), 'backup': str(backup), 'before': before, 'after': after, 'inserted_map_only': inserted_map_only, 'updated_coords': updated_coords, 'target_stats': stats}, indent=2))
con.close()
