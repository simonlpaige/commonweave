import json, sqlite3, pathlib, hashlib, datetime, shutil
root = pathlib.Path(r'C:\Users\simon\.openclaw\workspace\commonweave')
clone = root/'recovery/2026-05-04-live-export/commonweave-github'
db_path = root/'data/commonweave_directory.db'
backup = db_path.with_suffix(db_path.suffix + '.backup-before-enhance-20260504')
if not backup.exists(): shutil.copy2(db_path, backup)
now = datetime.datetime.now(datetime.UTC).replace(microsecond=0).isoformat().replace('+00:00','Z')
con = sqlite3.connect(db_path)
cur = con.cursor()
cur.execute('create index if not exists idx_org_recovery_key on organizations(country_code,state_province,city,name)')
cur.execute('create index if not exists idx_org_latlon on organizations(lat,lon)')

def scalar(sql): return cur.execute(sql).fetchone()[0]
def clean(v): return '' if v is None else str(v).strip()
def stable_id(parts): return 'map_' + hashlib.sha1('|'.join(clean(x) for x in parts).encode('utf-8','ignore')).hexdigest()[:16]

before={'orgs':scalar('select count(*) from organizations'),'mapped':scalar('select count(*) from organizations where lat is not null and lon is not null'),'countries':scalar("select count(distinct country_code) from organizations where country_code is not null and country_code != ''")}
existing_ids=set(r[0] for r in cur.execute('select id from organizations'))
existing_keys=set((clean(cc).upper(), clean(st).upper(), clean(ci).lower(), clean(n).lower()) for cc,st,ci,n in cur.execute("select country_code,state_province,city,name from organizations"))
points=json.loads((clone/'data/search/map_points_v2.json').read_text(encoding='utf-8'))
# Bulk update coordinates by id where ids match.
updates=[]; inserts=[]
for p in points:
    oid=clean(p.get('id')); name=clean(p.get('n'))
    if not name: continue
    cc=clean(p.get('cc')).upper(); st=clean(p.get('st')).upper(); city=clean(p.get('ci'))
    lat=p.get('la'); lon=p.get('lo')
    if oid and oid in existing_ids:
        updates.append((lat,lon,p.get('f'),p.get('m'),p.get('t'),p.get('src'),now,oid)); continue
    k=(cc,st,city.lower(),name.lower())
    if k in existing_keys:
        # skip slow non-id update. Most existing rows already got coordinates by first rebuild key join.
        continue
    new_id=oid or stable_id([cc,st,city,name,lat,lon])
    if new_id in existing_ids: new_id=stable_id([cc,st,city,name,lat,lon,len(inserts)])
    inserts.append((new_id,name,'','',city,st,cc,cc,None,p.get('f'),p.get('m'),p.get('t'),p.get('src'),'map_points_v2.json',None,lat,lon,'map_points_v2','active','map_only',json.dumps(p,ensure_ascii=False),now,now))
    existing_ids.add(new_id); existing_keys.add(k)
cur.executemany("update organizations set lat=coalesce(lat, ?), lon=coalesce(lon, ?), geo_source=coalesce(geo_source, 'map_points_v2'), framework_area=coalesce(framework_area, ?), model_type=coalesce(model_type, ?), tier=coalesce(tier, ?), source=coalesce(source, ?), updated_at=? where id=?", updates)
cur.executemany('''insert into organizations (id,name,description,website,city,state_province,country,country_code,ntee_code,framework_area,model_type,tier,source,source_file,annual_revenue,lat,lon,geo_source,status,legibility,raw_json,created_at,updated_at) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''', inserts)
stats=json.loads((clone/'data/map/stats.json').read_text(encoding='utf-8'))
cur.execute('create table if not exists recovery_meta (key text primary key, value text)')
meta={'enhanced_at':now,'enhancement_script':str(pathlib.Path(__file__)),'backup_before_enhance':str(backup),'map_only_records_inserted':str(len(inserts)),'coordinate_id_updates_attempted':str(len(updates)),'stats_orgs_in_directory':str(stats.get('orgs_in_directory','')),'stats_orgs_on_map':str(stats.get('orgs_on_map','')),'stats_last_built':str(stats.get('last_built','')),'fidelity_warning':'Rebuilt from public static exports. map_only rows may lack website/description. Original SQLite not found.'}
cur.executemany('insert or replace into recovery_meta (key,value) values (?,?)', meta.items())
con.commit()
after={'orgs':scalar('select count(*) from organizations'),'mapped':scalar('select count(*) from organizations where lat is not null and lon is not null'),'countries':scalar("select count(distinct country_code) from organizations where country_code is not null and country_code != ''"),'map_only':scalar("select count(*) from organizations where legibility='map_only'")}
print(json.dumps({'db':str(db_path),'backup':str(backup),'before':before,'after':after,'inserted_map_only':len(inserts),'coordinate_updates_attempted':len(updates),'target_orgs':stats.get('orgs_in_directory'),'target_mapped':stats.get('orgs_on_map')}, indent=2))
con.close()
