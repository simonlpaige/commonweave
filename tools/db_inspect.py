import sqlite3
db = sqlite3.connect('data/commonweave_directory.db')
c = db.cursor()

print('=== SAMPLE ORGS ===')
c.execute('SELECT name, description, country, country_code, framework_area, model_type, legibility, status FROM organizations LIMIT 5')
for r in c.fetchall():
    print(r)

print('\n=== FRAMEWORK AREAS ===')
c.execute('SELECT framework_area, COUNT(*) as n FROM organizations GROUP BY framework_area ORDER BY n DESC LIMIT 20')
for r in c.fetchall():
    print(r)

print('\n=== MODEL TYPES top 20 ===')
c.execute('SELECT model_type, COUNT(*) as n FROM organizations GROUP BY model_type ORDER BY n DESC LIMIT 20')
for r in c.fetchall():
    print(r)

print('\n=== TOP COUNTRIES ===')
c.execute('SELECT country, country_code, COUNT(*) as n FROM organizations GROUP BY country_code ORDER BY n DESC LIMIT 15')
for r in c.fetchall():
    print(r)

print('\n=== MISSING DATA ===')
c.execute("SELECT COUNT(*) FROM organizations WHERE description IS NULL OR description = ''")
print('Missing description:', c.fetchone()[0])
c.execute("SELECT COUNT(*) FROM organizations WHERE website IS NULL OR website = ''")
print('Missing website:', c.fetchone()[0])
c.execute('SELECT COUNT(*) FROM organizations WHERE lat IS NULL OR lon IS NULL')
print('Missing lat/lon:', c.fetchone()[0])
c.execute("SELECT COUNT(*) FROM organizations WHERE city IS NULL OR city = ''")
print('Missing city:', c.fetchone()[0])
c.execute("SELECT COUNT(*) FROM organizations WHERE legibility = 'unknown'")
print('Legibility unknown:', c.fetchone()[0])
c.execute("SELECT COUNT(*) FROM organizations WHERE status = 'candidate'")
print('Status candidate:', c.fetchone()[0])

print('\n=== SOURCES ===')
c.execute('SELECT source, COUNT(*) as n FROM organizations GROUP BY source ORDER BY n DESC LIMIT 15')
for r in c.fetchall():
    print(r)

print('\n=== LEGIBILITY BREAKDOWN ===')
c.execute('SELECT legibility, COUNT(*) as n FROM organizations GROUP BY legibility')
for r in c.fetchall():
    print(r)

print('\n=== STATUS BREAKDOWN ===')
c.execute('SELECT status, COUNT(*) as n FROM organizations GROUP BY status')
for r in c.fetchall():
    print(r)
