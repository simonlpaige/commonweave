import sqlite3, json
db = sqlite3.connect('data/commonweave_directory.db')
c = db.cursor()
c.execute("SELECT id, name, raw_json FROM organizations WHERE id LIKE 'better-wikidata-%' LIMIT 3")
for r in c.fetchall():
    rj = json.loads(r[2] or '{}')
    qid = r[0].replace('better-wikidata-', '')
    print(f'id={r[0][:40]} qid_in_id={qid} raw_keys={list(rj.keys())}')
print()
c.execute("SELECT COUNT(id) FROM organizations WHERE id LIKE 'better-wikidata-%'")
print('Orgs with QID in ID:', c.fetchone()[0])
