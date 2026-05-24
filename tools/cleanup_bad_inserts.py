"""
Clean up bad inserts from the first broad-scraper run.
Removes clearly junk orgs (archive documents, ancient settlements, sports clubs, dioceses).
"""
import sqlite3, re

APPLY = True  # set False to dry-run

db = sqlite3.connect('data/commonweave_directory.db')
c = db.cursor()

# Find bad inserts from today's broad scraper run
c.execute("""
    SELECT id, name, country_code, source FROM organizations
    WHERE created_at > '2026-05-16T22:00:00'
    AND source LIKE 'country-broad-scraper%'
""")
rows = c.fetchall()
print(f"Total broad-scraper inserts to check: {len(rows)}")

BAD_PATTERNS = [
    r'NAID\s+\d+',
    r'^cooperative agreement',
    r'^cooperative agreements',
    r'record group\b',
    r'archival record',
    r'national archive',
    r'\bfiles of\b',
    r'^memorandum of\b',
    r'in (ancient|roman|medieval|byzantine|ottoman)\b',
    r'\barchdiocese\b',
    r'\bdiocese\b',
    r'\bparish\b',
    r'(\bFC\b|\bAC\b|\bSC\b|\bSK\b|\bFK\b|\bNK\b) \w',
    r'football club',
    r'sports club',
    r'basketball club',
    r'^roman catholic\b',
    r'\bnumidia\b',
    r'\bantiquity\b',
]

to_delete = []
for oid, name, cc, source in rows:
    text = (name or '').lower()
    for pat in BAD_PATTERNS:
        if re.search(pat, text, re.IGNORECASE):
            to_delete.append((oid, name, cc, pat))
            break

print(f"Bad inserts to remove: {len(to_delete)}")
for oid, name, cc, pat in to_delete[:20]:
    print(f"  [{cc}] {name[:60]} (matched: {pat})")

if APPLY and to_delete:
    ids = [r[0] for r in to_delete]
    placeholders = ','.join('?' for _ in ids)
    c.execute(f"DELETE FROM organizations WHERE id IN ({placeholders})", ids)
    db.commit()
    print(f"\nDeleted {len(to_delete)} bad org records.")
else:
    print(f"\nDry-run: would delete {len(to_delete)} records. Set APPLY=True to delete.")

db.close()
