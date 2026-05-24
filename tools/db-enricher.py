#!/usr/bin/env python3
"""
Commonweave DB Enricher & Relevance Filter
===========================================
Two-phase pipeline that improves existing org records and removes irrelevant ones.

Phases (run all with --phase all, or pick one):

  enrich    - Fill missing fields using Wikidata entity data (for orgs with known QIDs)
  geocode   - City+country -> lat/lon via Nominatim (free, no API key)
  describe  - Generate descriptions for orgs missing them, using local Ollama LLM
  filter    - Score relevance via local LLM; flag low-score orgs as 'archived'
  legibility- Set legibility field based on source patterns (no LLM needed)
  website   - HEAD-check websites; flag dead ones in raw_json

Usage:
  python tools/db-enricher.py [options]

Options:
  --apply              Write changes to DB (default: dry-run)
  --phase PHASE        Which phase to run: enrich|geocode|describe|filter|legibility|website|all
  --max N              Max orgs to process per phase (default: 500)
  --batch N            Batch size for Wikidata lookups (default: 50)
  --model MODEL        Ollama model for LLM tasks (default: qwen2.5:1.5b)
  --rich-model MODEL   Ollama model for description generation (default: gemma4:e4b)
  --filter-threshold N Relevance score below which to archive (default: 30)
  --country CC         Process only this country
  --report-dir DIR     Report output directory (default: data/enricher_reports/)
"""

import json
import sqlite3
import sys
import time
import re
import os
import urllib.request
import urllib.parse
import urllib.error
from datetime import datetime, timezone

# ─── Paths ────────────────────────────────────────────────────────────────────
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT       = os.path.dirname(SCRIPT_DIR)
DB_PATH    = os.path.join(ROOT, 'data', 'commonweave_directory.db')
REPORT_DIR = os.path.join(ROOT, 'data', 'enricher_reports')

# ─── CLI ──────────────────────────────────────────────────────────────────────
def flag(name): return name in sys.argv
def opt(name, default):
    try: i = sys.argv.index(name); return sys.argv[i+1]
    except (ValueError, IndexError): return default

APPLY             = flag('--apply')
PHASE             = opt('--phase', 'all')
MAX_ORGS          = int(opt('--max', '500'))
BATCH_SIZE        = int(opt('--batch', '50'))
LLM_MODEL        = opt('--model', 'qwen2.5:1.5b')
RICH_LLM_MODEL   = opt('--rich-model', 'gemma4:e4b')
FILTER_THRESHOLD  = int(opt('--filter-threshold', '30'))
ONLY_COUNTRY      = opt('--country', None)
REPORT_DIR_OPT    = opt('--report-dir', REPORT_DIR)

WIKIDATA_ENTITY  = 'https://www.wikidata.org/wiki/Special:EntityData/{qid}.json'
NOMINATIM_URL    = 'https://nominatim.openstreetmap.org/search'
OLLAMA_URL       = 'http://localhost:11434/api/generate'
USER_AGENT       = 'CommonweaveEnricher/1.0 (https://commonweave.earth; research tool)'

# ─── Utilities ────────────────────────────────────────────────────────────────
def now_iso():
    return datetime.now(timezone.utc).isoformat()

def load_json(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default

def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write('\n')

def http_get(url, params=None, headers=None, timeout=30):
    if params:
        url = url + '?' + urllib.parse.urlencode(params)
    hdrs = {'User-Agent': USER_AGENT}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    delays = [3, 8, 20]
    for attempt, delay in enumerate(delays, 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            if e.code in (429, 502, 503) and attempt < len(delays):
                print(f"  [retry {attempt}] HTTP {e.code} -> sleep {delay}s", flush=True)
                time.sleep(delay)
                continue
            raise
        except urllib.error.URLError as e:
            if attempt < len(delays):
                time.sleep(delay)
                continue
            raise

# ─── Database ─────────────────────────────────────────────────────────────────
def get_db():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    return db

def country_filter_sql():
    if ONLY_COUNTRY:
        return f"AND country_code = '{ONLY_COUNTRY.upper()}'"
    return ''

def update_org(db, org_id, fields):
    """Update org fields. fields is a dict of column->value."""
    if not fields:
        return
    set_clauses = ', '.join(f'{k}=?' for k in fields)
    values = list(fields.values()) + [now_iso(), org_id]
    db.execute(
        f"UPDATE organizations SET {set_clauses}, updated_at=? WHERE id=?",
        values
    )

# ─── Phase: legibility assignment (no LLM) ───────────────────────────────────

# Rules for assigning legibility based on source/model_type/raw_json patterns
LEGIBILITY_RULES = [
    # formal = from official registries or Wikidata
    ({'source_patterns': ['wikidata', 'IRS_EO_BMF', 'uk_charity', 'acnc', 'ProPublica',
                          'habitat_affiliates', 'construction_coops', 'wikidata_unions',
                          'wikidata_land_trusts', 'wikidata_subregion', 'ripess',
                          'broad-wd-', 'broad-ws-']},
     'formal'),
    # hybrid = from maps, directories, wikipedia
    ({'source_patterns': ['susy_map', 'transition_network', 'mutual_aid_wiki',
                          'mutual_aid_hub', 'wikipedia', 'broad-wp-']},
     'hybrid'),
    # informal = self-reported / community maps
    ({'source_patterns': ['mutual_aid_hub', 'community_map', 'self_reported']},
     'informal'),
]

def assign_legibility(org):
    """Return legibility string for an org based on source rules."""
    src   = (org['source'] or '').lower()
    oid   = (org['id'] or '').lower()
    check = src + ' ' + oid

    for rule, legibility in LEGIBILITY_RULES:
        for pat in rule.get('source_patterns', []):
            if pat.lower() in check:
                return legibility

    # If model_type says map_only or informal, reflect that
    mt = (org['model_type'] or '').lower()
    if 'map' in mt:
        return 'map_only'

    return None  # no change

def run_phase_legibility(db):
    """Set legibility for orgs where it's 'unknown', based on source rules."""
    cur = db.execute(
        f"SELECT id, source, model_type, raw_json "
        f"FROM organizations WHERE legibility='unknown' {country_filter_sql()} "
        f"LIMIT {MAX_ORGS}"
    )
    orgs = cur.fetchall()
    print(f"  Legibility: {len(orgs)} orgs with unknown legibility")

    updated = 0
    skipped = 0
    for org in orgs:
        new_leg = assign_legibility(org)
        if new_leg:
            if APPLY:
                update_org(db, org['id'], {'legibility': new_leg})
            updated += 1
        else:
            skipped += 1

    if APPLY:
        db.commit()

    print(f"  Legibility: updated={updated}, no-match={skipped} {'(dry-run, not written)' if not APPLY else ''}")
    return {'updated': updated, 'skipped': skipped}

# ─── Phase: Wikidata enrich ───────────────────────────────────────────────────

# Languages to prefer for description extraction, in priority order
DESC_LANG_PRIORITY = ['en', 'es', 'fr', 'pt', 'de', 'ar', 'ru', 'zh', 'ja', 'ko', 'hi',
                       'id', 'tr', 'vi', 'nl', 'it', 'pl', 'sv', 'da', 'fi', 'no',
                       'el', 'he', 'ms', 'th', 'uk', 'cs', 'ro', 'hu']

def extract_wikidata_fields(entity):
    """Extract useful fields from a Wikidata entity JSON."""
    fields = {}
    claims = entity.get('claims', {})

    # Official website (P856)
    p856 = claims.get('P856', [])
    if p856:
        site = p856[0].get('mainsnak', {}).get('datavalue', {}).get('value', '')
        if site:
            fields['website'] = site

    # Headquarters location (P159) -> city
    p159 = claims.get('P159', [])
    if p159:
        hq_id = p159[0].get('mainsnak', {}).get('datavalue', {}).get('value', {}).get('id', '')
        if hq_id:
            fields['_hq_qid'] = hq_id  # resolve separately if needed

    # Coordinate location (P625)
    p625 = claims.get('P625', [])
    if p625:
        coord = p625[0].get('mainsnak', {}).get('datavalue', {}).get('value', {})
        if 'latitude' in coord and 'longitude' in coord:
            fields['lat'] = coord['latitude']
            fields['lon'] = coord['longitude']
            if 'geo_source' not in fields:
                fields['geo_source'] = 'wikidata-enrich'

    # Description - try preferred languages in order
    descriptions = entity.get('descriptions', {})
    for lang in DESC_LANG_PRIORITY:
        if lang in descriptions:
            desc = descriptions[lang].get('value', '').strip()
            if desc:
                fields['description'] = desc
                break

    # Aliases (useful for alternate names / native names)
    aliases = entity.get('aliases', {})
    all_aliases = []
    for lang_aliases in aliases.values():
        for a in lang_aliases[:2]:
            v = a.get('value', '')
            if v:
                all_aliases.append(v)
    if all_aliases:
        fields['_aliases'] = all_aliases[:10]

    return fields

def fetch_wikidata_entity(qid):
    """Fetch Wikidata entity data (CDN-cached, less rate-limited than SPARQL)."""
    url = WIKIDATA_ENTITY.format(qid=qid)
    try:
        data = http_get(url, timeout=15)
        entities = data.get('entities', {})
        return entities.get(qid) or next(iter(entities.values()), None)
    except Exception:
        return None

def extract_qid_from_org(org):
    """Extract Wikidata QID from raw_json or source_file column."""
    # Try raw_json first
    try:
        rj = json.loads(org['raw_json'] or '{}')
        qid = rj.get('wikidata_qid', '')
        if qid:
            return qid
    except Exception:
        pass
    # Try source_file (e.g. https://www.wikidata.org/wiki/Q12345)
    sf = org.get('source_file') or ''
    m = re.search(r'/wiki/(Q\d+)', sf)
    if m:
        return m.group(1)
    # Try id field (broad-wd-Q12345 format)
    oid = org.get('id') or ''
    m2 = re.search(r'(Q\d+)$', oid)
    if m2:
        return m2.group(1)
    return None

def run_phase_enrich(db):
    """Fill missing fields for orgs that have a Wikidata QID (in raw_json, source_file, or id)."""
    cur = db.execute(
        f"""SELECT id, name, description, website, lat, lon, raw_json, source_file
            FROM organizations
            WHERE (
              raw_json LIKE '%wikidata_qid%'
              OR source_file LIKE '%wikidata.org/wiki/Q%'
              OR id LIKE '%broad-wd-Q%'
            )
            AND (description IS NULL OR description = ''
                 OR website IS NULL OR website = ''
                 OR lat IS NULL OR lon IS NULL)
            {country_filter_sql()}
            LIMIT {MAX_ORGS}"""
    )
    orgs = cur.fetchall()
    print(f"  Enrich: {len(orgs)} orgs with QID and missing fields")

    enriched = 0
    errors   = 0

    for org in orgs:
        qid = extract_qid_from_org(org)
        if not qid:
            continue
        try:
            rj = json.loads(org['raw_json'] or '{}')
        except Exception:
            rj = {}

        entity = fetch_wikidata_entity(qid)
        if not entity:
            errors += 1
            continue

        wd_fields = extract_wikidata_fields(entity)
        updates = {}

        if wd_fields.get('website') and (not org['website'] or org['website'].strip() == ''):
            updates['website'] = wd_fields['website']

        if wd_fields.get('description') and (not org['description'] or org['description'].strip() == ''):
            updates['description'] = wd_fields['description'][:1000]

        if wd_fields.get('lat') and org['lat'] is None:
            updates['lat'] = wd_fields['lat']
            updates['lon'] = wd_fields['lon']
            updates['geo_source'] = 'wikidata-enrich'

        # Update raw_json to record enrichment
        if wd_fields.get('_aliases'):
            rj['aliases'] = wd_fields['_aliases']
        rj['enriched_at'] = now_iso()

        if updates:
            updates['raw_json'] = json.dumps(rj, ensure_ascii=False)[:4000]
            if APPLY:
                update_org(db, org['id'], updates)
            enriched += 1

        time.sleep(0.3)  # be polite to Wikidata

    if APPLY:
        db.commit()

    print(f"  Enrich: enriched={enriched}, errors={errors} {'(dry-run)' if not APPLY else ''}")
    return {'enriched': enriched, 'errors': errors}

# ─── Phase: Geocode ───────────────────────────────────────────────────────────

def nominatim_geocode(city, country, country_code):
    """Look up lat/lon for a city using Nominatim."""
    if not city or not country:
        return None, None
    query = f"{city}, {country}"
    try:
        data = http_get(
            NOMINATIM_URL,
            params={'q': query, 'format': 'json', 'limit': '1', 'countrycodes': country_code.lower()},
            headers={'User-Agent': USER_AGENT, 'Accept-Language': 'en'},
            timeout=10
        )
        if data:
            return float(data[0].get('lat', 0) or 0), float(data[0].get('lon', 0) or 0)
    except Exception:
        pass
    return None, None

def run_phase_geocode(db):
    """Geocode orgs that have city+country but no lat/lon."""
    cur = db.execute(
        f"""SELECT id, city, country, country_code
            FROM organizations
            WHERE (lat IS NULL OR lon IS NULL)
            AND city IS NOT NULL AND city != ''
            AND country IS NOT NULL AND country != ''
            {country_filter_sql()}
            LIMIT {MAX_ORGS}"""
    )
    orgs = cur.fetchall()
    print(f"  Geocode: {len(orgs)} orgs with city but no coordinates")

    geocoded = 0
    failed   = 0

    for org in orgs:
        lat, lon = nominatim_geocode(org['city'], org['country'], org['country_code'] or '')
        if lat and lon and lat != 0.0 and lon != 0.0:
            if APPLY:
                update_org(db, org['id'], {'lat': lat, 'lon': lon, 'geo_source': 'nominatim'})
            geocoded += 1
        else:
            failed += 1
        time.sleep(1.1)  # Nominatim rate limit: 1 request/second

    if APPLY:
        db.commit()

    print(f"  Geocode: geocoded={geocoded}, failed={failed} {'(dry-run)' if not APPLY else ''}")
    return {'geocoded': geocoded, 'failed': failed}

# ─── Ollama LLM helper ────────────────────────────────────────────────────────

def ollama_generate(prompt, model=None, timeout=30):
    """Call local Ollama API. Returns generated text or None."""
    model = model or LLM_MODEL
    payload = json.dumps({
        'model': model,
        'prompt': prompt,
        'stream': False,
        'options': {'temperature': 0.1, 'num_predict': 200},
    }).encode()
    try:
        req = urllib.request.Request(
            OLLAMA_URL,
            data=payload,
            headers={'Content-Type': 'application/json', 'User-Agent': USER_AGENT},
            method='POST'
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode())
            return data.get('response', '').strip()
    except Exception as e:
        return None

def check_ollama():
    """Verify Ollama is running."""
    try:
        req = urllib.request.Request('http://localhost:11434/', headers={'User-Agent': USER_AGENT})
        with urllib.request.urlopen(req, timeout=5):
            return True
    except Exception:
        return False

# ─── Phase: Describe ──────────────────────────────────────────────────────────

DESCRIBE_PROMPT = """Write a factual one-sentence description (under 180 characters) for this organization. Be specific about what they do and who they serve. No fluff.

Name: {name}
Type: {model_type}
Country: {country}
Framework area: {framework_area}

Description:"""

def run_phase_describe(db):
    """Generate descriptions for orgs missing them, using local LLM."""
    if not check_ollama():
        print("  Describe: Ollama not running. Skipping.")
        return {'skipped': True}

    cur = db.execute(
        f"""SELECT id, name, model_type, country, framework_area
            FROM organizations
            WHERE (description IS NULL OR description = '' OR length(description) < 20)
            {country_filter_sql()}
            LIMIT {MAX_ORGS}"""
    )
    orgs = cur.fetchall()
    print(f"  Describe: {len(orgs)} orgs missing descriptions")

    generated = 0
    failed    = 0

    for org in orgs:
        prompt = DESCRIBE_PROMPT.format(
            name=org['name'] or '',
            model_type=org['model_type'] or 'nonprofit',
            country=org['country'] or '',
            framework_area=org['framework_area'] or 'civil society',
        )
        text = ollama_generate(prompt, model=RICH_LLM_MODEL, timeout=20)
        if text:
            # Clean up the response - take first sentence/line
            text = text.split('\n')[0].strip()
            text = re.sub(r'^["\']+|["\']+$', '', text).strip()
            if len(text) > 20:
                if APPLY:
                    update_org(db, org['id'], {'description': text[:500]})
                generated += 1
        else:
            failed += 1

    if APPLY:
        db.commit()

    print(f"  Describe: generated={generated}, failed={failed} {'(dry-run)' if not APPLY else ''}")
    return {'generated': generated, 'failed': failed}

# ─── Phase: Relevance Filter ──────────────────────────────────────────────────

# Orgs that clearly don't belong - checked before LLM call (fast path)
HARD_EXCLUDE_PATTERNS = [
    r'\b(ministry|minister|department|government|municipal|municipality)\b',
    r'\b(military|armed forces|army|navy|air force|marines)\b',
    r'\b(police|constabulary|sheriff)\b',
    r'\b(political party|partido|partei|parti)\b(?!.*cooperativ)',  # "partido cooperativo" is fine
    r'\b(stock exchange|stock market|investment bank(?! cooperative))\b',
    r'\b(casino|gambling|lottery)\b',
    r'\b(weapons|munitions|defense contractor)\b',
]

HARD_INCLUDE_PATTERNS = [
    r'\b(cooperative|cooperativa|coöperatie|Genossenschaft|kooperativ|koperasi|sohakari|sahakari)\b',
    r'\b(credit union|caisse|shinkin)\b',
    r'\b(mutual aid|mutualidad|mutuelle|gegenseitige Hilfe|mutuo soccorso)\b',
    r'\b(trade union|labor union|syndicat|sindicato|Gewerkschaft|vakbond|fagforening)\b',
    r'\b(community land trust|land commons|tierra común)\b',
    r'\b(social enterprise|impresa sociale|empresa social)\b',
    r'\b(food bank|banque alimentaire|banco de alimentos)\b',
    r'\b(community garden|huerto comunitario)\b',
    r'\b(time bank|banque du temps)\b',
    r'\b(ushirika|spółdzielnia|zadruга|zadruga|ühistu|osuuskunta)\b',
]

RELEVANCE_PROMPT = """You are screening organizations for a global directory of cooperative, mutual aid, and solidarity economy organizations.

INCLUDE if the organization is any of:
- Cooperative (worker, agricultural, consumer, housing, energy, financial)
- Credit union or cooperative bank
- Mutual aid society or friendly society
- Community land trust
- Labor or trade union
- Food bank, community kitchen, mutual aid network
- Social enterprise with community mission
- Nonprofit serving public benefit (health, education, food, housing, environment)
- Environmental or ecological organization
- Community foundation or development org
- Indigenous community organization

EXCLUDE if the organization is:
- Government agency or department
- Political party (unless explicitly cooperative-focused)
- Military or police
- Commercial corporation (not cooperative structure)
- Individual person's entry
- Pure sports club (unless community-owned)
- Luxury or exclusive club

Organization:
Name: {name}
Type: {model_type}
Country: {country}
Description: {description}

Answer with a number 0-100 (relevance score) and one-sentence reason. Format: SCORE: <number> | REASON: <text>"""

def parse_relevance_response(text):
    """Extract score from LLM response like 'SCORE: 85 | REASON: ...'"""
    if not text:
        return None, None
    m = re.search(r'SCORE:\s*(\d+)', text, re.IGNORECASE)
    score = int(m.group(1)) if m else None
    m2 = re.search(r'REASON:\s*(.+)', text, re.IGNORECASE)
    reason = m2.group(1).strip() if m2 else text[:200]
    return score, reason

def quick_relevance_check(name, desc):
    """Fast rule-based check before LLM call. Returns True=include, False=exclude, None=unsure."""
    text = f"{name} {desc}".lower()
    for pat in HARD_EXCLUDE_PATTERNS:
        if re.search(pat, text, re.IGNORECASE):
            return False
    for pat in HARD_INCLUDE_PATTERNS:
        if re.search(pat, text, re.IGNORECASE):
            return True
    return None  # needs LLM review

def run_phase_filter(db):
    """Score orgs for relevance; archive those scoring below threshold."""
    if not check_ollama():
        print("  Filter: Ollama not running. Skipping LLM filter.")
        print("  Filter: Running rule-based filter only.")

    ollama_ok = check_ollama()

    cur = db.execute(
        f"""SELECT id, name, model_type, country, country_code, description
            FROM organizations
            WHERE status = 'active'
            AND (raw_json NOT LIKE '%relevance_score%' OR raw_json IS NULL)
            {country_filter_sql()}
            LIMIT {MAX_ORGS}"""
    )
    orgs = cur.fetchall()
    print(f"  Filter: {len(orgs)} orgs to score")

    kept     = 0
    archived = 0
    llm_calls = 0

    for org in orgs:
        name = org['name'] or ''
        desc = org['description'] or ''

        # Fast path: rule-based
        quick = quick_relevance_check(name, desc)
        if quick is False:
            # Hard exclude - archive immediately
            rj_update = {'relevance_score': 0, 'relevance_reason': 'rule:hard_exclude', 'filtered_at': now_iso()}
            if APPLY:
                db.execute(
                    "UPDATE organizations SET status='archived', updated_at=? WHERE id=?",
                    (now_iso(), org['id'])
                )
                _update_raw_json_field(db, org['id'], rj_update)
            archived += 1
            continue

        if quick is True:
            # Hard include - keep, update score in raw_json
            rj_update = {'relevance_score': 90, 'relevance_reason': 'rule:hard_include', 'filtered_at': now_iso()}
            if APPLY:
                _update_raw_json_field(db, org['id'], rj_update)
            kept += 1
            continue

        # LLM scoring for ambiguous cases
        if ollama_ok:
            prompt = RELEVANCE_PROMPT.format(
                name=name,
                model_type=org['model_type'] or 'unknown',
                country=org['country'] or '',
                description=desc[:300],
            )
            response = ollama_generate(prompt, model=LLM_MODEL, timeout=25)
            score, reason = parse_relevance_response(response)
            llm_calls += 1

            if score is None:
                score = 50  # default to keep on failure

            rj_update = {
                'relevance_score': score,
                'relevance_reason': reason or '',
                'relevance_model': LLM_MODEL,
                'filtered_at': now_iso(),
            }

            if score < FILTER_THRESHOLD:
                if APPLY:
                    db.execute(
                        "UPDATE organizations SET status='archived', updated_at=? WHERE id=?",
                        (now_iso(), org['id'])
                    )
                archived += 1
            else:
                kept += 1

            if APPLY:
                _update_raw_json_field(db, org['id'], rj_update)
        else:
            # No LLM - keep uncertain orgs (conservative)
            kept += 1

    if APPLY:
        db.commit()

    print(f"  Filter: kept={kept}, archived={archived}, llm_calls={llm_calls} {'(dry-run)' if not APPLY else ''}")
    return {'kept': kept, 'archived': archived, 'llm_calls': llm_calls}

def _update_raw_json_field(db, org_id, extra_fields):
    """Merge extra fields into an org's raw_json."""
    cur = db.execute("SELECT raw_json FROM organizations WHERE id=?", (org_id,))
    row = cur.fetchone()
    try:
        rj = json.loads(row['raw_json'] or '{}') if row else {}
    except Exception:
        rj = {}
    rj.update(extra_fields)
    db.execute(
        "UPDATE organizations SET raw_json=?, updated_at=? WHERE id=?",
        (json.dumps(rj, ensure_ascii=False)[:4000], now_iso(), org_id)
    )

# ─── Phase: Website liveness check ───────────────────────────────────────────

def check_website(url, timeout=10):
    """HEAD request to check if a website is alive. Returns (alive, status_code)."""
    if not url or url.strip() == '':
        return None, None
    url = url.strip()
    if not url.startswith('http'):
        url = 'https://' + url
    try:
        req = urllib.request.Request(
            url,
            method='HEAD',
            headers={'User-Agent': 'Mozilla/5.0 (compatible; CommonweaveBot/1.0)'},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return True, resp.status
    except urllib.error.HTTPError as e:
        # 4xx except 404 often means site is up but redirecting / auth needed
        if e.code in (403, 401, 405, 301, 302):
            return True, e.code
        return False, e.code
    except Exception:
        return False, None

def run_phase_website(db):
    """HEAD-check websites; flag dead ones."""
    cur = db.execute(
        f"""SELECT id, website
            FROM organizations
            WHERE website IS NOT NULL AND website != ''
            AND raw_json NOT LIKE '%website_checked%'
            {country_filter_sql()}
            LIMIT {MAX_ORGS}"""
    )
    orgs = cur.fetchall()
    print(f"  Website: checking {len(orgs)} org websites")

    alive   = 0
    dead    = 0
    errors  = 0

    for org in orgs:
        is_alive, code = check_website(org['website'])
        rj_update = {
            'website_checked': now_iso(),
            'website_alive': is_alive,
            'website_status': code,
        }
        if is_alive is False:
            dead += 1
            rj_update['website_dead'] = True
        elif is_alive is True:
            alive += 1
        else:
            errors += 1

        if APPLY:
            _update_raw_json_field(db, org['id'], rj_update)

        time.sleep(0.5)

    if APPLY:
        db.commit()

    print(f"  Website: alive={alive}, dead={dead}, errors={errors} {'(dry-run)' if not APPLY else ''}")
    return {'alive': alive, 'dead': dead, 'errors': errors}

# ─── Phase runner ─────────────────────────────────────────────────────────────

def run_phase(db, phase_name):
    print(f"\n{'='*50}")
    print(f"Phase: {phase_name.upper()}")
    print('='*50, flush=True)

    if phase_name == 'legibility':
        return run_phase_legibility(db)
    elif phase_name == 'enrich':
        return run_phase_enrich(db)
    elif phase_name == 'geocode':
        return run_phase_geocode(db)
    elif phase_name == 'describe':
        return run_phase_describe(db)
    elif phase_name == 'filter':
        return run_phase_filter(db)
    elif phase_name == 'website':
        return run_phase_website(db)
    else:
        print(f"  Unknown phase: {phase_name}")
        return {}

# ─── Main ─────────────────────────────────────────────────────────────────────

ALL_PHASES = ['legibility', 'enrich', 'geocode', 'describe', 'filter', 'website']

def main():
    os.makedirs(REPORT_DIR_OPT, exist_ok=True)

    print("Commonweave DB Enricher & Relevance Filter")
    print(f"Mode: {'APPLY (writing to DB)' if APPLY else 'DRY-RUN'}")
    print(f"Phase: {PHASE}")
    print(f"DB: {DB_PATH}")
    if ONLY_COUNTRY:
        print(f"Country filter: {ONLY_COUNTRY}")
    print()

    db = get_db()
    report = {
        'generated_at': now_iso(),
        'apply': APPLY,
        'phase': PHASE,
        'results': {},
    }

    phases_to_run = ALL_PHASES if PHASE == 'all' else [PHASE]

    for phase in phases_to_run:
        result = run_phase(db, phase)
        report['results'][phase] = result

    db.close()

    # Write report
    stamp = datetime.now().strftime('%Y-%m-%dT%H-%M-%S')
    report_path = os.path.join(REPORT_DIR_OPT, f'enricher-{stamp}.json')
    md_path     = os.path.join(REPORT_DIR_OPT, f'enricher-{stamp}.md')
    save_json(report_path, report)

    lines = [
        f"# Commonweave DB Enricher Report - {report['generated_at']}",
        '',
        f"Mode: {'apply' if APPLY else 'dry-run'}",
        f"Phases run: {', '.join(phases_to_run)}",
        '',
        '## Results',
    ]
    for phase, result in report['results'].items():
        lines.append(f"\n### {phase}")
        if result:
            for k, v in result.items():
                lines.append(f"- {k}: {v}")
        else:
            lines.append("- (no result)")

    with open(md_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')

    print(f"\n{'='*50}")
    print(f"Done. Report: {md_path}")

if __name__ == '__main__':
    main()
