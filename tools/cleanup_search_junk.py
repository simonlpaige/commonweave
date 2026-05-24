"""Clean up CirrusSearch junk - scientific papers, technical documents, etc."""
import sqlite3, re

db = sqlite3.connect('data/commonweave_directory.db')
c = db.cursor()

# Get all CirrusSearch inserts
c.execute("""
    SELECT id, name, country_code FROM organizations
    WHERE created_at > '2026-05-16T22:00:00'
    AND source LIKE '%wikidata-search%'
""")
rows = c.fetchall()
print(f"CirrusSearch inserts: {len(rows)}")

JUNK_PATTERNS = [
    r'\bCooperative a[a-z]{3,}\b',  # "Cooperative adsorption...", "Cooperative adaptation..."
    r'\bCooperative A[a-z]{3,}\b',
    r'for (Vehicle|Connected|Platoon|System|Lower|Output)',
    r'confers resistance',
    r'supply chain\b',
    r'cruise control',
    r'RFC \d+:',
    r'advertising in\b',
    r'Aged Care from the',
    r'legal tools for',
    r'extension work\.',
    r'Surveillance Training',
    r'Instruction\b',
    r'\b(journal|proceedings|conference|symposium|workshop|report|paper|thesis|dissertation)\b',
    r'ISOC/IETF',
]

to_delete = []
kept = []
for oid, name, cc in rows:
    is_junk = False
    for pat in JUNK_PATTERNS:
        if re.search(pat, name, re.IGNORECASE):
            is_junk = True
            break
    if is_junk:
        to_delete.append(oid)
    else:
        kept.append((cc, name))

print(f"Junk to delete: {len(to_delete)}, Keeping: {len(kept)}")
print("Keeping:")
for cc, name in kept:
    print(f"  [{cc}] {name[:60]}")

if to_delete:
    placeholders = ','.join('?' for _ in to_delete)
    c.execute(f"DELETE FROM organizations WHERE id IN ({placeholders})", to_delete)
    db.commit()
    print(f"\nDeleted {len(to_delete)} junk records.")

db.close()
