import sqlite3, json
db = sqlite3.connect('data/commonweave_directory.db')
c = db.cursor()
# Check most recent inserts
c.execute("""SELECT id, name, country_code, source, created_at 
    FROM organizations 
    WHERE created_at > '2026-05-16T22:20:00' 
    ORDER BY created_at DESC LIMIT 30""")
rows = c.fetchall()
print(f"Recent inserts: {len(rows)}")
for r in rows:
    print(f"  [{r[2]}] {r[1][:50]} | src={r[3][:40]} | {r[4][:19]}")

# Specifically check DZ inserts
c.execute("SELECT COUNT(id) FROM organizations WHERE country_code='DZ' AND created_at > '2026-05-16'")
print(f"\nDZ orgs inserted today: {c.fetchone()[0]}")
c.execute("SELECT name, source FROM organizations WHERE country_code='DZ' AND created_at > '2026-05-16' LIMIT 10")
for r in c.fetchall():
    print(f"  {r[0][:50]} | {r[1][:50]}")

# Check for any non-DZ orgs that got DZ country code
c.execute("SELECT name, source FROM organizations WHERE country_code='DZ' AND source LIKE '%wikipedia-fr%' LIMIT 5")
rows = c.fetchall()
print(f"\nDZ orgs from French Wikipedia: {len(rows)}")
for r in rows:
    print(f"  {r[0][:60]}")
