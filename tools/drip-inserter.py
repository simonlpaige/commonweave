#!/usr/bin/env python3
"""
Commonweave Drip Inserter
==========================
Slow-and-steady org inserter. Reads from the ingest queue and inserts at
a controlled rate (default: 1 org per minute). Runs indefinitely until
the queue is empty or --max-inserts is hit.

The broad scraper fills the queue; this drains it at a sustainable pace
that won't hammer APIs or create backpressure on the DB.

Usage:
  python tools/drip-inserter.py [options]

Options:
  --apply              Write to DB (default: dry-run)
  --rate N             Orgs per minute (default: 1; use 60 for 1/sec)
  --max-inserts N      Stop after N inserts (default: unlimited)
  --filter             Run LLM relevance filter before inserting (recommended)
  --filter-threshold N Archive orgs below this score (default: 35)
  --model MODEL        Ollama model for relevance filter (default: qwen2.5:1.5b)
  --once               Process queue once and exit (no loop)
  --report-dir DIR     Report directory (default: data/drip_reports/)
"""

import json
import sqlite3
import sys
import time
import re
import os
import urllib.request
import urllib.parse
from datetime import datetime, timezone
import hashlib

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT       = os.path.dirname(SCRIPT_DIR)
DB_PATH    = os.path.join(ROOT, 'data', 'commonweave_directory.db')
QUEUE_PATH = os.path.join(ROOT, 'data', 'ingest_queue.json')
FEEDBACK_PATH = os.path.join(ROOT, 'data', 'scraper-feedback.json')
REPORT_DIR = os.path.join(ROOT, 'data', 'drip_reports')

def flag(name): return name in sys.argv
def opt(name, default):
    try: i = sys.argv.index(name); return sys.argv[i+1]
    except (ValueError, IndexError): return default

APPLY            = flag('--apply')
RATE_PER_MIN    = float(opt('--rate', '1'))
MAX_INSERTS     = int(opt('--max-inserts', '999999'))
USE_FILTER      = flag('--filter')
FILTER_THRESHOLD= int(opt('--filter-threshold', '35'))
LLM_MODEL       = opt('--model', 'qwen2.5:1.5b')
ONCE_MODE       = flag('--once')
REPORT_DIR_OPT  = opt('--report-dir', REPORT_DIR)

OLLAMA_URL = 'http://localhost:11434/api/generate'
USER_AGENT = 'CommonweaveInserter/1.0 (https://commonweave.earth)'

def now_iso():
    return datetime.now(timezone.utc).isoformat()

def sha_id(s):
    return hashlib.sha1(s.encode()).hexdigest()[:16]

def load_json(path, default):
    try:
        with open(path, encoding='utf-8', errors='replace') as f:
            return json.load(f)
    except Exception:
        return default

def save_json(path, data):
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write('\n')

# ─── Feedback tracker ─────────────────────────────────────────────────────────

def load_feedback():
    return load_json(FEEDBACK_PATH, {
        'version': 1,
        'sources': {},        # source_key -> {found, inserted, filtered, avg_score}
        'classes': {},        # wikidata_class_qid -> {found, inserted, filtered, avg_score}
        'countries': {},      # country_code -> {found, inserted, filtered}
        'patterns': {
            'high_yield_terms': [],   # search terms that consistently found good orgs
            'junk_terms': [],         # terms that consistently found junk
            'junk_name_patterns': [], # regex patterns found in filtered-out org names
        },
        'updated_at': now_iso(),
    })

def save_feedback(fb):
    fb['updated_at'] = now_iso()
    save_json(FEEDBACK_PATH, fb)

def record_insert(fb, org, score=None):
    """Update feedback after successful insert."""
    src = (org.get('source') or 'unknown').split(':')[1] if ':' in (org.get('source') or '') else (org.get('source') or 'unknown')
    cc  = org.get('country_code', 'XX')
    rj  = org.get('raw_json') or {}
    cls = rj.get('wikidata_class_qid') or rj.get('class_qid') or 'unknown'

    for key, bucket in [('sources', src), ('classes', cls), ('countries', cc)]:
        if bucket not in fb[key]:
            fb[key][bucket] = {'found': 0, 'inserted': 0, 'filtered': 0, 'scores': []}
        fb[key][bucket]['inserted'] += 1
        if score is not None:
            fb[key][bucket]['scores'].append(score)
            # Keep only last 100 scores per bucket
            fb[key][bucket]['scores'] = fb[key][bucket]['scores'][-100:]

def record_filtered(fb, org, score):
    """Update feedback after org was filtered out."""
    src = org.get('source', 'unknown')
    cc  = org.get('country_code', 'XX')
    name = (org.get('name') or '').strip()

    for key, bucket in [('sources', src), ('countries', cc)]:
        if bucket not in fb[key]:
            fb[key][bucket] = {'found': 0, 'inserted': 0, 'filtered': 0, 'scores': []}
        fb[key][bucket]['filtered'] += 1

    # Extract name patterns from consistently filtered orgs
    if score is not None and score < 20 and name:
        # Find common word patterns in junk names
        words = re.findall(r'\b\w{4,}\b', name.lower())
        for w in words[:5]:
            if w not in fb['patterns']['junk_name_patterns']:
                fb['patterns']['junk_name_patterns'].append(w)
        # Trim list
        fb['patterns']['junk_name_patterns'] = fb['patterns']['junk_name_patterns'][-200:]

# ─── LLM relevance filter ────────────────────────────────────────────────────

RELEVANCE_PROMPT = """Screen this organization for the Commonweave directory (global cooperative/mutual-aid/solidarity economy map).

INCLUDE: cooperatives, credit unions, mutual aid, trade unions, food banks, community land trusts, social enterprises, environmental orgs, community health, indigenous orgs, foundations serving public benefit.
EXCLUDE: government agencies, military, political parties, commercial corps, sports clubs, historical sites, individual people, academic papers.

Name: {name}
Type: {model_type}
Country: {country}
Description: {description}

Reply: SCORE: <0-100> | REASON: <one line>"""

def ollama_score(org, timeout=20):
    """Score org relevance with local LLM. Returns (score, reason)."""
    prompt = RELEVANCE_PROMPT.format(
        name=(org.get('name') or '')[:100],
        model_type=(org.get('model_type') or 'nonprofit')[:50],
        country=(org.get('country') or '')[:50],
        description=(org.get('description') or '')[:200],
    )
    payload = json.dumps({
        'model': LLM_MODEL,
        'prompt': prompt,
        'stream': False,
        'options': {'temperature': 0.05, 'num_predict': 80},
    }).encode()
    try:
        req = urllib.request.Request(
            OLLAMA_URL, data=payload,
            headers={'Content-Type': 'application/json'},
            method='POST'
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            text = json.loads(resp.read())['response'].strip()
        m = re.search(r'SCORE:\s*(\d+)', text, re.IGNORECASE)
        score = int(m.group(1)) if m else 50
        m2 = re.search(r'REASON:\s*(.+)', text, re.IGNORECASE)
        reason = m2.group(1).strip() if m2 else text[:100]
        return score, reason
    except Exception:
        return 50, 'llm-unavailable'

def check_ollama():
    try:
        with urllib.request.urlopen(
            urllib.request.Request('http://localhost:11434/', headers={'User-Agent': USER_AGENT}),
            timeout=3
        ): return True
    except Exception:
        return False

# ─── Hard relevance rules (fast path before LLM) ────────────────────────────

HARD_EXCLUDE = [
    # Scraper artifacts, not organizations (red-team 2026-07-03: 96 junk rows
    # in DB traced to queue items like 'Redirecting to https://...').
    r'^redirecting to\b', r'https?://', r'\]\(', r'\.xlsx?\b',
    r'^\d+(st|nd|rd|th) annual\b', r'spreadsheet',
    r'NAID\s+\d+', r'^cooperative agreement', r'^cooperative agreements',
    r'\barchdiocese\b', r'\bdiocese\b', r'\bparish\b',
    r'in (ancient|roman|medieval|byzantine|ottoman)\b',
    r'football club', r'sports club', r'basketball club',
    r'\b(ministry|minister|department of|government of)\b',
    r'\b(military|armed forces|army|navy|air force)\b',
    r'\b(police|constabulary|sheriff)\b',
    r'record group\b', r'archival record', r'national archive',
]

HARD_INCLUDE = [
    r'\b(cooperative|cooperativa|co\u00f6peratie|Genossenschaft|kooperativ|koperasi)\b',
    r'\b(credit union|caisse|shinkin|SACCO)\b',
    r'\b(mutual aid|mutuelle|gegenseitige Hilfe|mutuo soccorso|msaada wa pamoja)\b',
    r'\b(trade union|labor union|syndicat|sindicato|Gewerkschaft|vakbond)\b',
    r'\b(community land trust)\b',
    r'\b(social enterprise|impresa sociale|empresa social)\b',
    r'\b(food bank|banque alimentaire)\b',
    r'\b(ushirika|sp\u00f3\u0142dzielnia|zadruga|\u00fchistu|osuuskunta)\b',
    # Indian language cooperative terms (Hindi/Tamil/Bengali/Telugu/Kannada/Malayalam/Marathi/Gujarati)
    r'\u0938\u0939\u0915\u093e\u0930\u0940',        # Hindi: sahakari (cooperative)
    r'\u0938\u0939\u0915\u093e\u0930\u0940 \u0938\u092e\u093f\u0924\u093f',  # Hindi: sahakari samiti
    r'\u0938\u094d\u0935\u092f\u0902 \u0938\u0939\u093e\u092f\u0924\u093e',  # Hindi: self-help group
    r'\u0b95\u0bc2\u0b9f\u0bcd\u0b9f\u0bc1\u0bb1\u0bb5\u0bc1',              # Tamil: cooperative
    r'\u09b8\u09ae\u09ac\u09be\u09af\u09bc',                                 # Bengali: samabay (cooperative)
    r'\u0c38\u0c39\u0c15\u0c3e\u0c30',                                       # Telugu: sahakara
    r'\u0ca6\u0cb9\u0c95\u0cbe\u0cb0',                                       # Kannada: sahakara
    r'\u0d38\u0d39\u0d15\u0d30\u0d23',                                      # Malayalam: sahakarana
    r'\u0938\u0939\u0915\u093e\u0930\u0940 \u0938\u0902\u0938\u094d\u0925\u093e',  # Marathi: sahakari sanstha
    r'\u0a38\u0a39\u0a15\u0a3e\u0a30\u0a40',                                # Gujarati: sahakari
    # Arabic/Persian/Turkish cooperative terms
    r'\u062a\u0639\u0627\u0648\u0646\u064a\u0629',                           # Arabic: ta'awuniyya
    r'\u062a\u0639\u0627\u0648\u0646\u06cc',                                 # Persian: ta'avoni
    r'kooperatif',                                                              # Turkish
    # East African cooperative terms
    r'\b(chama|tontine|iqqub|susu|stokvel|SACCO|SACCOS|ujamaa)\b',
    # FPO / SHG (India-specific structural cooperative types)
    r'\b(FPO|SHG|PACS|NABARD|Kudumbashree|JEEViKA|SEWA|AMUL|IFFCO)\b',
    # Latin America solidarity economy
    r'\b(ejido|cooperativa|econom\u00eda solidaria|economia solid\u00e1ria|EPS)\b',
    # Japanese cooperative terms
    r'\u5354\u540c\u7d44\u5408',   # kyodo kumiai
    r'\u751f\u5354',               # seikyo (consumer coop)
    r'\u8fb2\u5354',               # nokyo (agricultural coop)
    # Korean cooperative terms
    r'\ud611\ub3d9\uc870\ud569',   # hyeoptong johap
    # Indonesian terms beyond koperasi
    r'\b(gotong.royong|koperasi|usaha bersama)\b',
]

def quick_check(org):
    """Returns True=include, False=exclude, None=needs LLM."""
    text = f"{org.get('name','')} {org.get('description','')}".lower()
    for pat in HARD_EXCLUDE:
        if re.search(pat, text, re.IGNORECASE):
            return False
    for pat in HARD_INCLUDE:
        if re.search(pat, text, re.IGNORECASE):
            return True
    return None  # uncertain

# ─── Database ─────────────────────────────────────────────────────────────────

# Single-writer discipline (see data/DB-SAFETY.md). db_guard acquires the
# shared writer lock, sets busy_timeout + WAL, and checkpoints on release, so
# this inserter can't tear the file while other agents/readers are active.
sys.path.insert(0, os.path.join(ROOT, 'data'))
try:
    import db_guard
except ImportError:
    db_guard = None

def get_db():
    if db_guard is not None:
        db_guard.acquire_lock('drip-inserter.py')
    db = sqlite3.connect(DB_PATH, timeout=15)
    db.execute('PRAGMA busy_timeout = 15000')
    db.execute('PRAGMA journal_mode = WAL')
    db.row_factory = sqlite3.Row
    return db

def close_db(db):
    try:
        db.commit()
        db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        db.close()
    finally:
        if db_guard is not None:
            db_guard.release_lock()

def norm_url(url):
    if not url: return ''
    u = url.lower().strip()
    u = re.sub(r'^https?://(www\.)?', '', u)
    return u.rstrip('/')

def is_duplicate(db, name, website, cc):
    name_low = name.lower()
    cur = db.execute(
        "SELECT id FROM organizations WHERE lower(name)=? AND country_code=? LIMIT 1",
        (name_low, cc)
    )
    if cur.fetchone():
        return True
    if website:
        wu = norm_url(website)
        if len(wu) > 5:
            cur = db.execute(
                "SELECT id FROM organizations WHERE "
                "lower(replace(replace(rtrim(website,'/'), 'https://',''), 'http://',''))=? LIMIT 1",
                (wu,)
            )
            if cur.fetchone():
                return True
    return False

# Canonical framework_area values. The DB currently mixes two taxonomies
# (map sections like 'housing_land' + framework buckets like
# 'democratic_sovereignty') and at least one junk campaign tag
# ('coverage repair', 9.6k rows). New inserts normalize; anything
# unrecognized becomes 'unknown' instead of inventing a new category.
FRAMEWORK_CANON = {
    'healthcare', 'education', 'food', 'housing_land', 'ecology',
    'democracy', 'cooperatives', 'conflict', 'energy_digital',
    'recreation_arts', 'labor', 'justice',
    'democratic_sovereignty', 'universal_sufficiency',
    'transparency_by_default', 'unknown',
}

def canon_framework(v):
    v = (v or 'unknown').strip().lower().replace(' ', '_').replace('-', '_')
    return v if v in FRAMEWORK_CANON else 'unknown'

def insert_org(db, c):
    oid = c.get('id') or f"drip-{sha_id(c.get('name','') + c.get('country_code','') + now_iso())}"
    ts = now_iso()
    db.execute(
        "INSERT OR IGNORE INTO organizations "
        "(id,name,description,website,city,state_province,country,country_code,"
        "framework_area,model_type,tier,source,source_file,status,legibility,"
        "raw_json,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            oid,
            (c.get('name') or '')[:500],
            (c.get('description') or '')[:1000],
            (c.get('website') or '')[:500],
            (c.get('city') or '')[:200],
            (c.get('state_province') or '')[:200],
            (c.get('country') or '')[:200],
            (c.get('country_code') or '')[:10],
            canon_framework(c.get('framework_area'))[:100],
            (c.get('model_type') or 'unknown')[:100],
            'candidate',
            (c.get('source') or 'drip-inserter')[:200],
            (c.get('source_file') or '')[:500],
            'active',
            (c.get('legibility') or 'unknown')[:50],
            json.dumps(c.get('raw_json') or {}, ensure_ascii=False)[:4000],
            ts, ts,
        )
    )
    return oid

# ─── Queue management ─────────────────────────────────────────────────────────

def load_queue():
    return load_json(QUEUE_PATH, [])

def save_queue(q):
    save_json(QUEUE_PATH, q)

def pop_pending(q, n=1):
    """Return up to n pending items from queue without removing them yet."""
    pending = [item for item in q if item.get('status') not in ('inserted', 'archived', 'filtered', 'skipped-source-search', 'error')]
    return pending[:n]

def mark_item(q, item_id, status, notes=None):
    """Mark a queue item with a status."""
    for item in q:
        if item.get('id') == item_id:
            item['status'] = status
            if notes:
                item['notes'] = notes
            item['processed_at'] = now_iso()
            break

# ─── Main drip loop ───────────────────────────────────────────────────────────

def seconds_per_org():
    """How many seconds to wait between inserts based on rate."""
    return 60.0 / RATE_PER_MIN

def main():
    os.makedirs(REPORT_DIR_OPT, exist_ok=True)
    ollama_ok = check_ollama()

    print(f"Commonweave Drip Inserter")
    print(f"Mode: {'APPLY' if APPLY else 'DRY-RUN'} | Rate: {RATE_PER_MIN}/min | Filter: {'on' if USE_FILTER else 'off'}")
    print(f"Interval: {seconds_per_org():.0f}s between inserts")
    print(f"Ollama: {'ready' if ollama_ok else 'NOT available - will skip LLM filter'}")
    print()

    db = get_db()
    fb = load_feedback()

    inserted_total = 0
    filtered_total = 0
    skipped_dup    = 0
    run_start      = time.time()

    while inserted_total < MAX_INSERTS:
        queue = load_queue()
        pending = pop_pending(queue, 1)

        if not pending:
            if ONCE_MODE:
                print("Queue empty. Exiting (--once mode).")
                break
            print(f"  Queue empty. Sleeping 60s... (total inserted: {inserted_total})", flush=True)
            time.sleep(60)
            continue

        item = pending[0]
        name    = item.get('name', '')
        cc      = item.get('country_code') or item.get('country', '')[:2].upper()
        website = item.get('website', '')

        # Skip non-org queue items (source-search tasks, etc.)
        if item.get('type') == 'source-search':
            mark_item(queue, item['id'], 'skipped-source-search')
            save_queue(queue)
            continue

        # Duplicate check
        if is_duplicate(db, name, website, cc):
            mark_item(queue, item['id'], 'filtered', 'duplicate')
            save_queue(queue)
            skipped_dup += 1
            continue

        # Relevance filter
        score = None
        reason = None
        quick = quick_check(item)

        if quick is False:
            score, reason = 0, 'hard-exclude'
            mark_item(queue, item['id'], 'filtered', reason)
            save_queue(queue)
            record_filtered(fb, item, score)
            filtered_total += 1
            print(f"  FILTERED [{cc}] {name[:50]} (hard-exclude)", flush=True)
            continue

        if USE_FILTER and ollama_ok and quick is None:
            score, reason = ollama_score(item)
            if score < FILTER_THRESHOLD:
                mark_item(queue, item['id'], 'filtered', f'score:{score} {reason}')
                save_queue(queue)
                record_filtered(fb, item, score)
                filtered_total += 1
                print(f"  FILTERED [{cc}] {name[:50]} (score:{score})", flush=True)
                continue

        # Insert
        if APPLY:
            try:
                insert_org(db, item)
                db.commit()
            except Exception as e:
                print(f"  INSERT ERROR: {e}", flush=True)
                mark_item(queue, item['id'], 'error', str(e))
                save_queue(queue)
                continue

        mark_item(queue, item['id'], 'inserted')
        save_queue(queue)
        record_insert(fb, item, score)
        inserted_total += 1

        score_str = f" score:{score}" if score is not None else ""
        print(f"  {'INSERTED' if APPLY else 'WOULD INSERT'} [{cc}] {name[:55]}{score_str}", flush=True)

        # Save feedback periodically
        if inserted_total % 10 == 0:
            save_feedback(fb)

        if ONCE_MODE or inserted_total >= MAX_INSERTS:
            break

        # Rate control - sleep until next slot
        elapsed = time.time() - run_start
        target  = inserted_total * seconds_per_org()
        if target > elapsed:
            sleep_time = target - elapsed
            print(f"  Sleeping {sleep_time:.0f}s (rate control)...", flush=True)
            time.sleep(sleep_time)

    save_feedback(fb)
    close_db(db)  # commit + WAL checkpoint + release writer lock
    print(f"\nDone. inserted={inserted_total}, filtered={filtered_total}, dup_skips={skipped_dup}")

if __name__ == '__main__':
    try:
        main()
    finally:
        # Never leave the writer lock behind on a crash; other agents would
        # otherwise wait out the 30-minute stale window for nothing.
        if db_guard is not None:
            db_guard.release_lock()
