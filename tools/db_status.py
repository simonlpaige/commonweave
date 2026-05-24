import sqlite3
db = sqlite3.connect('data/commonweave_directory.db')
c = db.cursor()
c.execute('SELECT COUNT(*) FROM organizations')
total = c.fetchone()[0]
c.execute("SELECT COUNT(*) FROM organizations WHERE created_at > '2026-05-16T22:00:00'")
new_today = c.fetchone()[0]
c.execute("SELECT COUNT(*) FROM organizations WHERE legibility != 'unknown'")
leg_set = c.fetchone()[0]
c.execute('SELECT COUNT(DISTINCT country_code) FROM organizations')
countries = c.fetchone()[0]
c.execute("SELECT COUNT(*) FROM organizations WHERE status='archived'")
archived = c.fetchone()[0]
print(f'Total orgs: {total}')
print(f'New today: {new_today}')
print(f'Legibility set (not unknown): {leg_set} ({100*leg_set//total}%)')
print(f'Countries: {countries}')
print(f'Archived (filtered out): {archived}')
