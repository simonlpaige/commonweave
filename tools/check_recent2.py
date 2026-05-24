import sqlite3
db = sqlite3.connect('data/commonweave_directory.db')
c = db.cursor()
c.execute("""SELECT id, name, country_code, source, created_at 
    FROM organizations 
    WHERE created_at > '2026-05-16T22:00:00' 
    ORDER BY created_at DESC LIMIT 40""")
rows = c.fetchall()
print(f"Recent inserts remaining: {len(rows)}")
for r in rows[:30]:
    print(f"  [{r[2]}] {r[1][:55]} | {r[3][:35]}")
print()

# Count by country
c.execute("""SELECT country_code, COUNT(id) as n FROM organizations 
    WHERE created_at > '2026-05-16T22:00:00' 
    GROUP BY country_code ORDER BY n DESC""")
print("By country:")
for r in c.fetchall():
    print(f"  {r[0]}: {r[1]}")

# Total DB count
c.execute("SELECT COUNT(id) FROM organizations")
print(f"\nTotal DB orgs: {c.fetchone()[0]}")
