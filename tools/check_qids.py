import sqlite3, json
db = sqlite3.connect('data/commonweave_directory.db')
c = db.cursor()
c.execute("SELECT id, name, description, website, lat, lon, raw_json FROM organizations WHERE raw_json LIKE '%wikidata_qid%' LIMIT 5")
for r in c.fetchall():
    rj = json.loads(r[6] or '{}')
    print(f'id={r[0][:30]} desc={bool(r[2])} site={bool(r[3])} lat={r[4]} qid={rj.get("wikidata_qid","?")}')

c.execute("SELECT COUNT(*) FROM organizations WHERE raw_json LIKE '%wikidata_qid%' AND (description IS NULL OR description = '')")
print('Missing desc with QID:', c.fetchone()[0])
c.execute("SELECT COUNT(*) FROM organizations WHERE raw_json LIKE '%wikidata_qid%' AND (website IS NULL OR website = '')")
print('Missing site with QID:', c.fetchone()[0])
c.execute("SELECT COUNT(*) FROM organizations WHERE raw_json LIKE '%wikidata_qid%' AND lat IS NULL")
print('Missing lat with QID:', c.fetchone()[0])
# Check the actual condition the enricher query uses
c.execute("""SELECT COUNT(*) FROM organizations 
    WHERE raw_json LIKE '%wikidata_qid%'
    AND (description IS NULL OR description = ''
         OR website IS NULL OR website = ''
         OR lat IS NULL OR lon IS NULL)""")
print('Total matching enrich query:', c.fetchone()[0])
