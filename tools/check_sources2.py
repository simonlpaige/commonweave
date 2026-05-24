import sqlite3, json
db = sqlite3.connect('data/commonweave_directory.db')
c = db.cursor()
# Check what source_file looks like for various sources
c.execute("SELECT source, source_file, raw_json FROM organizations WHERE source_file IS NOT NULL AND source_file != '' LIMIT 3")
for r in c.fetchall():
    print(f"source={r[0][:40]}")
    print(f"  source_file={r[1][:100]}")
    rj = json.loads(r[2] or '{}') if r[2] else {}
    print(f"  raw_json_keys={list(rj.keys())[:8]}")
    print()

# What's in source_file for wikidata sources?
c.execute("SELECT source_file, raw_json FROM organizations WHERE source LIKE '%wikidata%' LIMIT 3")
for r in c.fetchall():
    print(f"  wikidata source_file={r[0][:100]}")
    rj = json.loads(r[1] or '{}') if r[1] else {}
    print(f"  raw_json_keys={list(rj.keys())[:8]}")
    print(f"  sample raw: {str(rj)[:200]}")
    print()

# Check what has missing desc/site/lat
c.execute("SELECT COUNT(id) FROM organizations WHERE description IS NULL OR description = ''")
print('Missing desc:', c.fetchone()[0])
c.execute("SELECT COUNT(id) FROM organizations WHERE website IS NULL OR website = ''")
print('Missing site:', c.fetchone()[0])
c.execute("SELECT COUNT(id) FROM organizations WHERE lat IS NULL")
print('Missing lat:', c.fetchone()[0])

# Check for orgs with source_file as wikidata URL
c.execute("SELECT COUNT(id) FROM organizations WHERE source_file LIKE '%wikidata.org%'")
print('With wikidata source_file:', c.fetchone()[0])

# Check a sample of source_file values from Field Research + Wikidata
c.execute("SELECT source_file, raw_json FROM organizations WHERE source = 'Field research + Wikidata' AND (website IS NULL OR website = '') LIMIT 3")
for r in c.fetchall():
    print(f"  source_file={r[0]}")
    rj = json.loads(r[1] or '{}') if r[1] else {}
    print(f"  raw_json={str(rj)[:200]}")
    print()
