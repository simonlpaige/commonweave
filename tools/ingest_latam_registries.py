#!/usr/bin/env python3
"""
Commonweave Latin America Solidarity Economy Ingest
====================================================
Tier 1 sources — everything here is structurally aligned by legal definition.

Sources:
  1. Ecuador SEPS (Superintendencia de Economía Popular y Solidaria)
     - ~14,000 non-financial EPS orgs + ~1,200 financial cooperatives
     - URL: https://www.seps.gob.ec/ -> Catastro Organizaciones EPS
     - Access: Public downloadable catastro (XLS/CSV) or web search
     - Status: URL verification needed (seps.gob.ec portal confirmed live)

  2. Argentina INAES (Instituto Nacional de Asociativismo y Economía Social)
     - ~22,000 cooperatives and mutual societies
     - URL: https://www.inaes.gob.ar/
     - Access: Public registry, HTML search at registro.inaes.gob.ar

  3. Mexico Ejidos (Registro Agrario Nacional - RAN)
     - ~32,000 ejidos and comunidades agrarias
     - URL: https://www.ran.gob.mx/
     - Access: PHINA system (public land registry)

  4. Colombia SuperSolidaria (Superintendencia de la Economía Solidaria)
     - ~10,000 cooperatives, mutuales, fondos de empleados
     - URL: https://www.supersolidaria.gov.co/es/emprendedor/listado-de-entidades
     - Access: Public searchable registry

Usage:
  python tools/ingest_latam_registries.py --source seps [--apply] [--limit 500]
  python tools/ingest_latam_registries.py --source inaes [--apply] [--limit 500]
  python tools/ingest_latam_registries.py --source all [--apply] [--limit 2000]

NOTE: All these sources require initial URL verification. Run --dry-run first.
This script implements the framework; sources are added as endpoints are verified.
"""

import json, sqlite3, hashlib, time, re, os, sys, urllib.request, urllib.parse
from datetime import datetime, timezone

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SCRIPT_DIR)
DB_PATH = os.path.join(ROOT, 'data', 'commonweave_directory.db')
REPORT_DIR = os.path.join(ROOT, 'data', 'latam_ingest_reports')
USER_AGENT = 'CommonweaveLatAmIngest/1.0 (https://commonweave.earth; research tool)'

APPLY = '--apply' in sys.argv
SOURCE = next((sys.argv[sys.argv.index('--source')+1] for i,a in enumerate(sys.argv) if a=='--source'), 'all')
LIMIT = int(next((sys.argv[sys.argv.index('--limit')+1] for i,a in enumerate(sys.argv) if a=='--limit'), '500'))

os.makedirs(REPORT_DIR, exist_ok=True)

def now_iso():
    return datetime.now(timezone.utc).isoformat()

def sha_id(s):
    return hashlib.sha1(s.encode()).hexdigest()[:16]

def fetch(url, retries=3):
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return r.read().decode('utf-8', errors='replace')
        except Exception as e:
            if attempt < retries - 1:
                time.sleep(3 * (attempt + 1))
            else:
                return None

def load_existing_names(conn, country_code):
    c = conn.cursor()
    c.execute("SELECT lower(name) FROM organizations WHERE country_code=?", (country_code,))
    return {row[0] for row in c.fetchall()}

def insert_org(conn, org, existing_names):
    key = org['name'].lower().strip()[:80]
    if key in existing_names:
        return False
    c = conn.cursor()
    try:
        c.execute("""
            INSERT INTO organizations
              (name, description, website, city, state_province, country, country_code,
               framework_area, model_type, source, legibility, raw_json)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            org['name'], org.get('description', ''), org.get('website', ''),
            org.get('city', ''), org.get('state_province', ''),
            org.get('country', ''), org.get('country_code', ''),
            org.get('framework_area', 'cooperatives'), org.get('model_type', 'cooperative'),
            org.get('source', 'ingest_latam_registries'), org.get('legibility', 'formal'),
            json.dumps(org.get('raw', {})),
        ))
        conn.commit()
        existing_names.add(key)
        return True
    except Exception as e:
        print(f'  [DB error] {org["name"]}: {e}')
        return False

# ─── Ecuador SEPS ──────────────────────────────────────────────────────────────

SEPS_ORG_TYPE_MAP = {
    'Cooperativa de Ahorro y Crédito': ('cooperatives', 'credit_union'),
    'Cooperativa de Producción': ('food_systems', 'agricultural_cooperative'),
    'Cooperativa de Consumo': ('cooperatives', 'consumer_cooperative'),
    'Cooperativa de Servicios': ('cooperatives', 'cooperative'),
    'Cooperativa de Vivienda': ('housing_land', 'housing_cooperative'),
    'Asociación': ('cooperatives', 'mutual_aid'),
    'Fundación': ('cooperatives', 'foundation'),
    'Caja de Ahorro y Crédito': ('cooperatives', 'credit_union'),
    'Caja Comunal': ('cooperatives', 'mutual_aid'),
}

def ingest_seps_ecuador():
    """
    Ecuador SEPS - Catastro Organizaciones EPS.
    
    The SEPS public catastro is available at:
    https://www.seps.gob.ec/ -> Organizaciones de EPS -> Catastro Organizaciones EPS
    
    Download options: Excel/CSV export of all registered EPS organizations.
    
    Known catastro URL patterns (verify first):
    - https://www.seps.gob.ec/wp-content/uploads/catastro-oeps-[date].xlsx
    - https://app.seps.gob.ec/catastro/organizaciones
    
    This implementation tries known endpoints and falls back to web search.
    """
    print('\n[SEPS Ecuador] Fetching catastro...')
    
    # Try known API patterns - SEPS has had several portal versions
    endpoints_to_try = [
        'https://www.seps.gob.ec/wp-content/uploads/2024/01/Catastro_OEPS.xlsx',
        'https://app.seps.gob.ec/catastro',
        'https://servicios.seps.gob.ec/catastro-oeps.json',
        # SEPS also exposes data through Ecuador's national open data portal
        'https://datos.gob.ec/api/3/action/datastore_search?resource_id=seps-catastro-oeps&limit=100',
    ]
    
    for url in endpoints_to_try:
        print(f'  Trying: {url}')
        raw = fetch(url)
        if raw and len(raw) > 200:
            print(f'  -> Got response ({len(raw)} bytes)')
            # Parse based on content type
            if raw.strip().startswith('{'):
                return parse_seps_json(raw, url)
            elif 'PK' in raw[:4]:  # XLSX magic bytes
                print('  -> XLSX file detected. Use pandas: pd.read_excel(url)')
                print('  -> Install: pip install openpyxl pandas')
                return parse_seps_xlsx_url(url)
            else:
                print('  -> HTML response - manual verification needed')
    
    print('  [INFO] SEPS catastro URL needs manual verification.')
    print('  [INFO] Steps:')
    print('  [INFO]   1. Visit https://www.seps.gob.ec/')
    print('  [INFO]   2. Navigate: Organizaciones de EPS -> Catastro Organizaciones EPS')
    print('  [INFO]   3. Download the Excel/CSV file')
    print('  [INFO]   4. Run: python tools/ingest_latam_registries.py --source seps-local --file /path/to/catastro.xlsx --apply')
    print('  [INFO] Expected: ~14,000 non-financial + ~1,200 financial EPS orgs in Ecuador')
    return []

def parse_seps_json(raw, source_url):
    """Parse SEPS JSON catastro response."""
    try:
        data = json.loads(raw)
    except:
        return []
    
    # Handle datos.gob.ec CKAN API format
    if 'result' in data and 'records' in data.get('result', {}):
        records = data['result']['records']
    elif isinstance(data, list):
        records = data
    else:
        records = []
    
    orgs = []
    for r in records[:LIMIT]:
        name = r.get('NOMBRE', r.get('nombre', r.get('razon_social', '')))
        if not name:
            continue
        
        org_type_raw = r.get('TIPO', r.get('tipo', r.get('tipo_organizacion', '')))
        framework, model = SEPS_ORG_TYPE_MAP.get(org_type_raw, ('cooperatives', 'cooperative'))
        
        orgs.append({
            'name': name,
            'description': f"{org_type_raw} registrada en la Superintendencia de Economía Popular y Solidaria del Ecuador",
            'city': r.get('CANTON', r.get('canton', r.get('ciudad', ''))),
            'state_province': r.get('PROVINCIA', r.get('provincia', '')),
            'country': 'Ecuador',
            'country_code': 'EC',
            'framework_area': framework,
            'model_type': model,
            'source': f'ingest_latam_registries:seps_ec',
            'legibility': 'formal',
            'raw': {'seps_type': org_type_raw, 'source_url': source_url},
        })
    
    print(f'  -> {len(orgs)} EPS orgs parsed')
    return orgs

def ingest_seps_from_local_file(filepath):
    """
    Parse SEPS catastro from locally-downloaded Excel/CSV.
    Usage: python tools/ingest_latam_registries.py --source seps-local --file catastro.xlsx --apply
    """
    try:
        import pandas as pd
    except ImportError:
        print('  [ERROR] pandas required: pip install pandas openpyxl')
        return []
    
    print(f'\n[SEPS Ecuador] Reading local file: {filepath}')
    
    if filepath.endswith('.xlsx') or filepath.endswith('.xls'):
        df = pd.read_excel(filepath)
    else:
        df = pd.read_csv(filepath, encoding='utf-8-sig')
    
    print(f'  Columns: {list(df.columns[:10])}')
    print(f'  Rows: {len(df)}')
    
    orgs = []
    for _, row in df.head(LIMIT).iterrows():
        # Try common column name patterns
        name = (row.get('NOMBRE') or row.get('Nombre') or row.get('RAZON_SOCIAL') or 
                row.get('razon_social') or row.get('nombre') or '')
        if not name or pd.isna(name):
            continue
        
        org_type = str(row.get('TIPO', row.get('Tipo', row.get('TIPO_ORGANIZACION', ''))))
        framework, model = SEPS_ORG_TYPE_MAP.get(org_type, ('cooperatives', 'cooperative'))
        
        orgs.append({
            'name': str(name).strip(),
            'description': f"{org_type} - Economía Popular y Solidaria, Ecuador",
            'city': str(row.get('CANTON', row.get('canton', row.get('CIUDAD', '')))).strip(),
            'state_province': str(row.get('PROVINCIA', row.get('provincia', ''))).strip(),
            'country': 'Ecuador',
            'country_code': 'EC',
            'framework_area': framework,
            'model_type': model,
            'source': 'ingest_latam_registries:seps_ec_local',
            'legibility': 'formal',
            'raw': {'seps_type': org_type, 'source_file': filepath},
        })
    
    print(f'  -> {len(orgs)} EPS orgs parsed')
    return orgs

# ─── Argentina INAES ──────────────────────────────────────────────────────────

def ingest_inaes_argentina():
    """
    Argentina INAES cooperative registry.
    Public registry: https://inaes.gob.ar/cooperativas
    Also: https://datos.gob.ar/dataset/desarrollo-social-cooperativas-mutuales
    """
    print('\n[INAES Argentina] Fetching cooperatives...')
    
    # Argentina has an open data portal - try it
    endpoints = [
        'https://datos.gob.ar/api/3/action/datastore_search?resource_id=inaes-cooperativas&limit=100',
        'https://datos.gob.ar/dataset/desarrollo-social-cooperativas-mutuales',
    ]
    
    for url in endpoints:
        raw = fetch(url)
        if raw and len(raw) > 200 and '{' in raw:
            try:
                data = json.loads(raw)
                if 'result' in data:
                    records = data['result'].get('records', [])
                    if records:
                        return parse_inaes_records(records, url)
            except:
                pass
    
    print('  [INFO] INAES data requires manual download.')
    print('  [INFO] Steps:')
    print('  [INFO]   1. Visit https://datos.gob.ar/dataset/desarrollo-social-cooperativas-mutuales')
    print('  [INFO]   2. Download CSV for cooperatives')
    print('  [INFO]   3. Run with --file flag')
    print('  [INFO] Expected: ~22,000 cooperatives and mutual societies')
    return []

def parse_inaes_records(records, source_url):
    orgs = []
    for r in records[:LIMIT]:
        name = r.get('denominacion', r.get('nombre', r.get('razon_social', '')))
        if not name:
            continue
        
        sector = r.get('rubro', r.get('sector', r.get('actividad', '')))
        
        orgs.append({
            'name': str(name).strip(),
            'description': f'Cooperativa registrada en INAES Argentina. Sector: {sector}',
            'city': str(r.get('localidad', r.get('ciudad', ''))).strip(),
            'state_province': str(r.get('provincia', '')).strip(),
            'country': 'Argentina',
            'country_code': 'AR',
            'framework_area': 'cooperatives',
            'model_type': 'cooperative',
            'source': 'ingest_latam_registries:inaes_ar',
            'legibility': 'formal',
            'raw': {'sector': sector, 'source_url': source_url},
        })
    
    print(f'  -> {len(orgs)} cooperatives parsed')
    return orgs

# ─── Main ────────────────────────────────────────────────────────────────────

def main():
    print('Commonweave LatAm Registries Ingest')
    print(f'Mode: {"APPLY" if APPLY else "DRY-RUN"} | Source: {SOURCE} | Limit: {LIMIT}')
    
    # Handle local file input
    file_arg = next((sys.argv[sys.argv.index('--file')+1] for i,a in enumerate(sys.argv) if a=='--file'), None)
    
    conn = sqlite3.connect(DB_PATH)
    candidates = []
    
    if SOURCE in ('all', 'seps', 'seps_ec'):
        if file_arg and os.path.exists(file_arg):
            candidates.extend(ingest_seps_from_local_file(file_arg))
        else:
            candidates.extend(ingest_seps_ecuador())
    
    if SOURCE in ('all', 'inaes', 'inaes_ar'):
        candidates.extend(ingest_inaes_argentina())
    
    if SOURCE == 'seps-local' and file_arg:
        candidates.extend(ingest_seps_from_local_file(file_arg))
    
    # Group by country for dedup
    by_country = {}
    for org in candidates:
        cc = org['country_code']
        by_country.setdefault(cc, {'orgs': [], 'existing': None})
        by_country[cc]['orgs'].append(org)
    
    inserted = skipped = 0
    for cc, data in by_country.items():
        existing = load_existing_names(conn, cc)
        for org in data['orgs']:
            if APPLY:
                if insert_org(conn, org, existing):
                    inserted += 1
                    if inserted <= 20 or inserted % 100 == 0:
                        print(f'  [INSERT #{inserted}] {org["name"][:50]} ({org["country_code"]})')
                else:
                    skipped += 1
            else:
                print(f'  [DRY-RUN] {org["name"][:60]} ({org["country_code"]}) | {org["source"]}')
    
    report = {'run_at': now_iso(), 'mode': 'apply' if APPLY else 'dry-run',
              'source': SOURCE, 'candidates': len(candidates),
              'inserted': inserted, 'skipped_dedup': skipped}
    
    report_path = os.path.join(REPORT_DIR, f'latam-{now_iso()[:10]}.json')
    os.makedirs(REPORT_DIR, exist_ok=True)
    with open(report_path, 'w') as f:
        json.dump(report, f, indent=2)
    
    print(f'\nInserted: {inserted} | Dedup skipped: {skipped}')
    print(f'Report: {report_path}')
    conn.close()

if __name__ == '__main__':
    main()
