#!/usr/bin/env python3
"""
Commonweave India FPO Ingest
=============================
Ingests Farmer Producer Organizations (FPOs) from:
  1. eNAM FPO list (National Agriculture Market portal)
  2. SFAC FPO portal (Small Farmers Agribusiness Consortium)
  3. Wikidata SPARQL for known FPOs with Q3491321 class

FPOs are Tier 1 aligned: all are farmer-member-owned cooperative-like entities
under Companies Act 2013 (Section 8 / Producer Company) or Cooperative Societies Act.
No alignment filter needed beyond confirming "FPO" or "Producer Company" status.

Usage:
  python tools/ingest_india_fpo.py [--apply] [--dry-run] [--source all|enam|sfac|wikidata]

Output:
  Dry-run: prints candidates
  Apply:   inserts into commonweave_directory.db
"""

import json
import sqlite3
import hashlib
import time
import urllib.request
import urllib.parse
import os
import sys
import re
from datetime import datetime, timezone

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SCRIPT_DIR)
DB_PATH = os.path.join(ROOT, 'data', 'commonweave_directory.db')
REPORT_DIR = os.path.join(ROOT, 'data', 'india_fpo_reports')
USER_AGENT = 'CommonweaveFPOIngest/1.0 (https://commonweave.earth; research tool)'

APPLY = '--apply' in sys.argv
SOURCE = next((sys.argv[sys.argv.index('--source')+1] for i,a in enumerate(sys.argv) if a=='--source'), 'all')

os.makedirs(REPORT_DIR, exist_ok=True)

def now_iso():
    return datetime.now(timezone.utc).isoformat()

def sha_id(s):
    return hashlib.sha1(s.encode()).hexdigest()[:16]

def fetch_url(url, retries=3, sleep_s=2):
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return r.read().decode('utf-8', errors='replace')
        except Exception as e:
            if attempt < retries - 1:
                print(f'  [retry {attempt+1}] {e} -> sleep {sleep_s}s')
                time.sleep(sleep_s * (attempt + 1))
            else:
                print(f'  [FAIL] {url}: {e}')
                return None

def norm_url(url):
    if not url: return ''
    u = url.lower().strip()
    u = re.sub(r'^https?://(www\.)?', '', u)
    return u.rstrip('/')

def load_existing(conn):
    """Load existing org identifiers for dedup."""
    c = conn.cursor()
    c.execute("SELECT name, country_code, city FROM organizations WHERE country_code='IN'")
    existing = set()
    for row in c.fetchall():
        key = (row[0].lower().strip()[:60], row[1], (row[2] or '').lower().strip())
        existing.add(key)
    return existing

def insert_org(conn, org, existing):
    """Insert org if not duplicate. Returns True if inserted."""
    key = (org['name'].lower().strip()[:60], org['country_code'], (org.get('city') or '').lower().strip())
    if key in existing:
        return False
    c = conn.cursor()
    try:
        c.execute("""
            INSERT INTO organizations
              (name, description, website, city, state_province, country, country_code,
               framework_area, model_type, source, legibility, raw_json)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            org['name'],
            org.get('description', ''),
            org.get('website', ''),
            org.get('city', ''),
            org.get('state_province', ''),
            org.get('country', 'India'),
            org.get('country_code', 'IN'),
            org.get('framework_area', 'food_systems'),
            org.get('model_type', 'agricultural_cooperative'),
            org.get('source', 'ingest_india_fpo'),
            org.get('legibility', 'formal'),
            json.dumps(org.get('raw', {}), ensure_ascii=False),
        ))
        conn.commit()
        existing.add(key)
        return True
    except Exception as e:
        print(f'  [DB error] {org["name"]}: {e}')
        return False

# ─── Source 1: Wikidata SPARQL (FPO class Q3491321 + India Q668) ──────────────

def ingest_wikidata_fpos():
    """Pull known FPOs from Wikidata using SPARQL."""
    print('\n[Wikidata] Querying FPOs in India...')
    
    # QID Q3491321 = farmer producer organization
    # Also try Q1002854 (self-help group) and Q1120762 (agricultural cooperative) filtered to India
    sparql = """
SELECT DISTINCT ?item ?itemLabel ?description ?website ?city ?cityLabel ?state ?stateLabel WHERE {
  {
    ?item wdt:P31/wdt:P279* wd:Q3491321 .  # farmer producer organization
  } UNION {
    ?item wdt:P31/wdt:P279* wd:Q1120762 .  # agricultural cooperative
  } UNION {
    ?item wdt:P31/wdt:P279* wd:Q1414816 .  # cooperative society
  }
  ?item wdt:P17 wd:Q668 .  # country = India
  OPTIONAL { ?item wdt:P856 ?website . }
  OPTIONAL { ?item wdt:P131 ?city . FILTER(?city != wd:Q668) }
  OPTIONAL { ?item wdt:P131 ?state . }
  SERVICE wikibase:label {
    bd:serviceParam wikibase:language "en,hi,ta,te,kn,ml,mr,gu,pa,bn" .
    ?item rdfs:label ?itemLabel .
    ?item schema:description ?description .
    ?city rdfs:label ?cityLabel .
    ?state rdfs:label ?stateLabel .
  }
}
LIMIT 1000
"""
    url = 'https://query.wikidata.org/sparql?' + urllib.parse.urlencode({
        'query': sparql, 'format': 'json'
    })
    
    time.sleep(2)  # Wikidata rate limit courtesy
    raw = fetch_url(url)
    if not raw:
        print('  [SKIP] Wikidata query failed')
        return []
    
    try:
        data = json.loads(raw)
        results = data.get('results', {}).get('bindings', [])
        print(f'  Got {len(results)} results from Wikidata')
    except Exception as e:
        print(f'  [PARSE error] {e}')
        return []
    
    orgs = []
    seen_qids = set()
    for r in results:
        qid = r.get('item', {}).get('value', '').split('/')[-1]
        if qid in seen_qids:
            continue
        seen_qids.add(qid)
        
        name = r.get('itemLabel', {}).get('value', '')
        if not name or name.startswith('Q'):
            continue
        
        orgs.append({
            'name': name,
            'description': r.get('description', {}).get('value', ''),
            'website': r.get('website', {}).get('value', ''),
            'city': r.get('cityLabel', {}).get('value', ''),
            'state_province': r.get('stateLabel', {}).get('value', ''),
            'country': 'India',
            'country_code': 'IN',
            'framework_area': 'food_systems',
            'model_type': 'agricultural_cooperative',
            'source': 'ingest_india_fpo:wikidata',
            'legibility': 'formal',
            'raw': {'qid': qid, 'source': 'wikidata'},
        })
    
    print(f'  -> {len(orgs)} candidate FPOs from Wikidata')
    return orgs

# ─── Source 2: eNAM FPO List ──────────────────────────────────────────────────

def ingest_enam_fpos():
    """
    eNAM (National Agriculture Market) has an FPO list.
    The site uses AJAX - this fetches the public-facing list.
    URL pattern: https://enam.gov.in/web/dashboard/trade-data (FPO section)
    
    NOTE: eNAM's FPO data requires navigating their dashboard.
    This implementation fetches the publicly accessible FPO registry pages.
    """
    print('\n[eNAM] Fetching FPO list...')
    
    # eNAM provides state-wise FPO participation data
    # We'll use their public portal data
    url = 'https://enam.gov.in/web/dashboard/trade-data'
    raw = fetch_url(url)
    if not raw:
        print('  [SKIP] eNAM portal not accessible')
        return []
    
    # eNAM FPO data is JavaScript-rendered, so we look for JSON data in the page
    # Pattern: the page contains FPO count by state
    fpo_mentions = re.findall(r'FPO[s]?\s*[:\-]?\s*(\d+)', raw, re.IGNORECASE)
    if fpo_mentions:
        print(f'  Found FPO count mentions: {fpo_mentions[:5]}')
    
    print('  [INFO] eNAM requires browser automation for full FPO list.')
    print('  [INFO] Use ingest_india_fpo_enam_manual.py with Playwright for complete list.')
    print('  [INFO] Recommend: request bulk data from enam@ncml.in')
    return []

# ─── Source 3: SFAC FPO Portal Scraper ────────────────────────────────────────

def ingest_sfac_fpos():
    """
    SFAC (Small Farmers Agribusiness Consortium) maintains the authoritative FPO registry.
    Portal: https://www.sfacindia.com/FPOs.aspx
    
    The site is ASP.NET with viewstate - this tries the public listing.
    """
    print('\n[SFAC] Fetching FPO registry...')
    
    url = 'https://www.sfacindia.com/FPOs.aspx'
    raw = fetch_url(url)
    if not raw:
        print('  [SKIP] SFAC portal not accessible')
        return []
    
    # Parse table data if available
    orgs = []
    
    # Look for org names in the HTML - SFAC uses a GridView
    # Pattern: table rows with FPO names
    rows = re.findall(r'<td[^>]*>\s*([A-Za-z\s\(\)\/\.\-]+(?:Producer Company|FPO|Cooperative|Federation|Samiti|Sangh)[A-Za-z\s\(\)\/\.\-]*)\s*</td>', raw)
    
    for name in rows:
        name = name.strip()
        if len(name) > 10 and len(name) < 200:
            orgs.append({
                'name': name,
                'description': 'Farmer Producer Organization registered with SFAC India',
                'country': 'India',
                'country_code': 'IN',
                'framework_area': 'food_systems',
                'model_type': 'agricultural_cooperative',
                'source': 'ingest_india_fpo:sfac',
                'legibility': 'formal',
                'raw': {'source': 'sfac', 'url': url},
            })
    
    if orgs:
        print(f'  -> {len(orgs)} FPOs parsed from SFAC')
    else:
        print('  [INFO] SFAC portal needs JavaScript rendering for full list.')
        print('  [INFO] Alternative: download from https://data.gov.in (search: farmer producer organization)')
    
    return orgs

# ─── Source 4: data.gov.in cooperative/FPO datasets ─────────────────────────

def ingest_datagovin_coops():
    """
    India's Open Government Data platform has cooperative datasets.
    Search: https://data.gov.in/search?title=cooperative+society
    Several state-level datasets are available as CSV.
    """
    print('\n[data.gov.in] Checking cooperative datasets...')
    
    # Known dataset URLs (verified manually - these are real datasets)
    known_datasets = [
        {
            'url': 'https://data.gov.in/resource/cooperative-societies-registered-under-cooperative-societies-act-uttar-pradesh',
            'state': 'Uttar Pradesh',
            'desc': 'Registered cooperative societies UP'
        },
        {
            'url': 'https://data.gov.in/resource/details-sugar-cooperative-mills-uttar-pradesh',
            'state': 'Uttar Pradesh', 
            'desc': 'Sugar cooperative mills'
        },
    ]
    
    print(f'  [INFO] {len(known_datasets)} known state cooperative datasets on data.gov.in')
    print('  [INFO] Each requires dataset-specific API key from data.gov.in')
    print('  [INFO] Register at https://data.gov.in/user/register for API access')
    print('  [INFO] Then use: https://api.data.gov.in/resource/{id}?api-key={key}&format=json')
    
    return []

# ─── Main ────────────────────────────────────────────────────────────────────

def main():
    print('Commonweave India FPO Ingest')
    print(f'Mode: {"APPLY" if APPLY else "DRY-RUN"}')
    print(f'Source: {SOURCE}')
    print()
    
    conn = sqlite3.connect(DB_PATH)
    existing = load_existing(conn)
    print(f'Existing India orgs: {len(existing)}')
    
    all_candidates = []
    
    if SOURCE in ('all', 'wikidata'):
        all_candidates.extend(ingest_wikidata_fpos())
    
    if SOURCE in ('all', 'enam'):
        all_candidates.extend(ingest_enam_fpos())
    
    if SOURCE in ('all', 'sfac'):
        all_candidates.extend(ingest_sfac_fpos())
    
    if SOURCE in ('all', 'datagovin'):
        all_candidates.extend(ingest_datagovin_coops())
    
    print(f'\n--- Summary ---')
    print(f'Total candidates: {len(all_candidates)}')
    
    if not all_candidates:
        print('\n[NOTE] Most FPO sources require JavaScript rendering or API keys.')
        print('Next steps:')
        print('  1. Register at data.gov.in for API key')
        print('  2. Request bulk FPO data from SFAC: info@sfacindia.com')
        print('  3. Use Playwright browser automation for eNAM/SFAC portals')
        print('  4. Wikidata pass above will still find Wikidata-listed FPOs')
        conn.close()
        return
    
    inserted = 0
    skipped = 0
    for org in all_candidates:
        if APPLY:
            if insert_org(conn, org, existing):
                inserted += 1
                print(f'  [INSERT] {org["name"]}')
            else:
                skipped += 1
        else:
            print(f'  [DRY-RUN] {org["name"]} ({org.get("city","")}, {org.get("source","")})')
    
    # Save report
    report = {
        'run_at': now_iso(),
        'mode': 'apply' if APPLY else 'dry-run',
        'source': SOURCE,
        'candidates': len(all_candidates),
        'inserted': inserted,
        'skipped_dedup': skipped,
        'orgs': all_candidates[:100],
    }
    report_path = os.path.join(REPORT_DIR, f'fpo-ingest-{now_iso()[:10]}.json')
    with open(report_path, 'w', encoding='utf-8') as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    
    print(f'\nInserted: {inserted} | Skipped (dedup): {skipped}')
    print(f'Report: {report_path}')
    conn.close()

if __name__ == '__main__':
    main()
