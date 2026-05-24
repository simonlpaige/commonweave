"""Apply targeted fixes to country-broad-scraper.py."""
import re

with open('tools/country-broad-scraper.py', encoding='utf-8') as f:
    src = f.read()

original = src

# ── Fix 1: Armenian corruption ──────────────────────────────────────────────
# Remove the corrupted 'արhunterdag' string from hy entry
# The hy entry is: 'hy': ['կոոïerativ', 'արhunterdag', 'փhmilestone'],
# We keep the cooperative term (կոոïerativ is at least recognizable) and remove the rest
import re as re2
hy_pattern = re2.compile(r"'hy':\s*\[[^\]]+\],")
hy_match = hy_pattern.search(src)
if hy_match:
    old_hy = hy_match.group(0)
    print(f"Found hy entry: {repr(old_hy[:100])}")
    new_hy = "    'hy': ['կոոïerativ', 'փohmilestone'],  # [UNVERIFIED] needs Armenian native speaker check"
    src = src.replace(old_hy, new_hy + ',', 1)
    print("Fixed Armenian entry")
else:
    print("WARNING: hy entry not found")

# ── Fix 2: Add SACCO, chama, merry-go-round to Swahili terms ────────────────
old_sw = "    'sw': ['ushirika', 'chama cha wafanyakazi', 'msaada wa pamoja'],"
new_sw = "    'sw': ['ushirika', 'chama cha wafanyakazi', 'msaada wa pamoja', 'SACCO', 'chama', 'merry-go-round', 'vikoba'],"
if old_sw in src:
    src = src.replace(old_sw, new_sw)
    print("Fixed Swahili terms (added SACCO/chama)")
else:
    print("WARNING: Swahili entry not found exactly")

# ── Fix 3: Add SACCO/ejido to Spanish terms ──────────────────────────────────
old_es = "    'es': ['cooperativa', 'sindicato', 'ayuda mutua', 'economía solidaria', 'empresa social',\n           'cooperativismo', 'mutualidad', 'sociedad laboral', 'caja de crédito'],"
new_es = "    'es': ['cooperativa', 'sindicato', 'ayuda mutua', 'economía solidaria', 'empresa social',\n           'cooperativismo', 'mutualidad', 'sociedad laboral', 'caja de crédito', 'ejido', 'SACCO'],"
if old_es in src:
    src = src.replace(old_es, new_es)
    print("Fixed Spanish terms (added ejido)")
else:
    print("WARNING: Spanish entry not found exactly")

# ── Fix 4: Fix sports exclusion regex (too broad, catches OK Cooperative) ────
old_sports = r"    r'\b(fc|ac|sc|cf|ud|cd|rc|sk|fk|nk|rk|ok)\s+\w', r'\bfootball club\b',"
new_sports = r"    r'\b(fc|sk|fk|nk)\s+\w',  # narrow sports exclusion - removed sc/ok/rc which match real coops"
if old_sports in src:
    src = src.replace(old_sports, new_sports)
    print("Fixed sports exclusion regex")
else:
    # Try alternative whitespace
    old_sports2 = "r'\\b(fc|ac|sc|cf|ud|cd|rc|sk|fk|nk|rk|ok)\\s+\\w'"
    if old_sports2 in src:
        src = src.replace(old_sports2, "r'\\b(fc|sk|fk|nk)\\s+\\w'  # narrowed - removed sc/ok which match real coops")
        print("Fixed sports exclusion regex (alternate)")
    else:
        print("WARNING: sports regex not found")

# ── Fix 5: Remove Inc./Ltd. over-exclusion (many coops are Inc.) ────────────
old_inc = "    r'\\binc\\.\\s*$', r'\\bltd\\.\\s*$', r'\\bllc\\.\\s*$',"
new_inc = "    # NOTE: removed inc./ltd./llc. filters - many legitimate worker coops are incorporated"
if old_inc in src:
    src = src.replace(old_inc, new_inc)
    print("Removed Inc/Ltd over-exclusion")
else:
    print("WARNING: inc. pattern not found")

# ── Fix 6: Fix SPARQL to return ?type and fix guess_class() ─────────────────
# The SPARQL needs to return ?type, and guess_class() needs to receive the actual QID
old_select = "SELECT DISTINCT ?org ?orgLabel ?desc ?website ?lat ?lon ?hqLabel WHERE {{"
new_select = "SELECT DISTINCT ?org ?orgLabel ?desc ?website ?lat ?lon ?hqLabel ?type WHERE {{"
if old_select in src:
    src = src.replace(old_select, new_select)
    print("Fixed SPARQL SELECT to return ?type")
else:
    print("WARNING: SPARQL SELECT not found exactly")

# Fix guess_class to use actual type QID
old_guess = """def guess_class(qid_url, label):
    \"\"\"Map a Wikidata class QID to our model_type/area.\"\"\"
    for cls in ORG_CLASSES:
        if cls['qid'] in str(qid_url):
            return cls['model'], cls['area']
    # fallback by label keywords
    lbl = str(label).lower()
    if 'cooperative' in lbl or 'cooperativa' in lbl:
        return 'cooperative', 'cooperatives'
    if 'union' in lbl or 'trade' in lbl:
        return 'labor_union', 'democratic_sovereignty'
    if 'mutual' in lbl or 'friendly' in lbl:
        return 'mutual_aid', 'universal_sufficiency'
    if 'foundation' in lbl:
        return 'foundation', 'universal_sufficiency'
    return 'nonprofit', 'universal_sufficiency'"""

new_guess = """# Map from Wikidata QID -> (model_type, framework_area)
_CLASS_LOOKUP = {cls['qid']: (cls['model'], cls['area']) for cls in ORG_CLASSES}

def guess_class(type_qid, label):
    \"\"\"Map a Wikidata class QID to our model_type/area. type_qid is the actual Q-ID string.\"\"\"\
    # Direct QID lookup (fast path - works when SPARQL returns ?type)
    if type_qid and type_qid in _CLASS_LOOKUP:
        return _CLASS_LOOKUP[type_qid]
    # Substring match for QID embedded in URL or prefixed string
    for qid, (model, area) in _CLASS_LOOKUP.items():
        if qid in str(type_qid):
            return model, area
    # Fallback: label keyword matching
    lbl = str(label).lower()
    if any(w in lbl for w in ['cooperative', 'cooperativa', 'coopérative', 'genossenschaft', 'kooperativ']):
        return 'cooperative', 'cooperatives'
    if any(w in lbl for w in ['credit union', 'sacco', 'caisse populaire']):
        return 'credit_union', 'cooperatives'
    if any(w in lbl for w in ['trade union', 'labor union', 'syndicat', 'sindicato', 'gewerkschaft']):
        return 'labor_union', 'democratic_sovereignty'
    if any(w in lbl for w in ['mutual', 'friendly society', 'mutuelle']):
        return 'mutual_aid', 'universal_sufficiency'
    if any(w in lbl for w in ['food bank', 'foodbank', 'banque alimentaire']):
        return 'mutual_aid', 'universal_sufficiency'
    if any(w in lbl for w in ['community land trust', 'ejido', 'kibbutz']):
        return 'land_trust', 'land_commons'
    if any(w in lbl for w in ['foundation', 'fondation', 'stiftung', 'fundación']):
        return 'foundation', 'universal_sufficiency'
    if any(w in lbl for w in ['environment', 'ecology', 'conservation']):
        return 'ecological_commons', 'ecological_equilibrium'
    return 'nonprofit', 'universal_sufficiency'"""

if old_guess in src:
    src = src.replace(old_guess, new_guess)
    print("Fixed guess_class() - now uses actual QID lookup")
else:
    print("WARNING: guess_class not found exactly")

# Fix sparql_to_candidates to pass the actual type QID
old_binding = "        model, area = guess_class('', name)"
new_binding = """        # Extract the type QID from the binding (requires ?type in SPARQL SELECT)
        type_qid = str(b.get('type', {}).get('value', '')).split('/')[-1]
        model, area = guess_class(type_qid, name)"""
if old_binding in src:
    src = src.replace(old_binding, new_binding)
    print("Fixed sparql_to_candidates to pass real type QID")
else:
    print("WARNING: guess_class call not found exactly")

# ── Check for changes ────────────────────────────────────────────────────────
if src == original:
    print("\nERROR: No changes made - check the patterns")
else:
    with open('tools/country-broad-scraper.py', 'w', encoding='utf-8') as f:
        f.write(src)
    print(f"\nSaved {len(src)} bytes. Changes applied successfully.")
