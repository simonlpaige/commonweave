#!/usr/bin/env python3
"""
Commonweave Connection Finder
Finds and weights relationships between organizations in the directory.

How it works
------------
Rather than brute-forcing all 2-billion+ pairs, the tool uses SQL-backed
blocking to generate only plausible candidate pairs, then scores each with
Python.  Rounds are processed in order; each round picks a different blocking
criterion.

Rounds (in order):
  1. same-city    - orgs in the same city + country
  2. same-sector  - orgs with same framework_area in same country
  3. same-model   - orgs with same model_type in same country
  4. geo-nearby   - orgs whose lat/lon bounding-box overlaps (~50 km grid)
  5. cross-sector - top-scored orgs per sector across country borders (global)

State is persisted to connection_finder_state.json so runs can be interrupted
and resumed.  Each run processes one batch (default 1000 candidate pairs).

Connection weights
------------------
  sector_sim  (0-1)  framework_area + model_type + ntee_code overlap
  geo_sim     (0-1)  haversine decay (halves every ~72 km) or city/country match
  name_sim    (0-1)  Jaccard on word tokens
  scale_match (0-1)  penalty for very different org reach-scales

  composite = 0.35*sector + 0.30*geo + 0.20*name + 0.15*scale

Connections with composite < 0.15 are discarded as noise.

Org scale classification
------------------------
Each org is classified as one of:
  hyperlocal | neighborhood | city | regional | national | international

The classification is written to an org_scales table so it can be queried
separately (e.g. "find all city-scale food co-ops in Brazil").

Usage
-----
  python connection-finder.py                # one batch (1000 pairs)
  python connection-finder.py --batch 2000   # bigger batch
  python connection-finder.py --status       # progress report, then exit
  python connection-finder.py --reset        # clear all state + connections
"""

import sqlite3
import json
import math
import re
import sys
import argparse
from datetime import datetime, timezone
from pathlib import Path

# -------------------------------------------------------------------------
# Paths
# -------------------------------------------------------------------------

SCRIPT_DIR = Path(__file__).resolve().parent
DB_PATH    = SCRIPT_DIR.parent / "data" / "commonweave_directory.db"
STATE_PATH = SCRIPT_DIR.parent / "data" / "connection_finder_state.json"

# -------------------------------------------------------------------------
# Scale classification
# -------------------------------------------------------------------------

# Ordered from smallest to largest
SCALE_ORDER = ["hyperlocal", "neighborhood", "city", "regional", "national", "international"]

SCALE_KEYWORDS = {
    "international": [
        "international", "global", "worldwide", "world", "transnational",
        "multinational", "continental", "intercontinental", "pan-",
    ],
    "national": [
        "national", "federation", "alliance", "confederation", "federal",
        "country-wide", "nationwide",
    ],
    "regional": [
        "regional", "district", "county", "province", "state", "territory",
        "departmental", "oblast", "prefecture",
    ],
    "city": [
        "city", "urban", "municipal", "metropolitan", "metro", "town", "borough",
    ],
    "neighborhood": [
        "neighborhood", "neighbourhood", "community", "local", "village",
        "commune", "quarter", "parish", "barrio", "quartier",
    ],
    "hyperlocal": [
        "block", "street", "household", "building", "campus", "farm",
        "school", "church", "masjid", "temple",
    ],
}

# Approximate physical radius (km) for each scale - used for reach overlap
SCALE_REACH_KM = {
    "hyperlocal":    1,
    "neighborhood":  5,
    "city":         50,
    "regional":    300,
    "national":   1500,
    "international": 10_000,
}


def classify_scale(name: str, description: str) -> str:
    """Classify org reach using keyword scan. Returns scale string."""
    text = ((name or "") + " " + (description or "")).lower()
    # Check from broadest to narrowest so "international" beats "community"
    for scale in ["international", "national", "regional", "city", "neighborhood", "hyperlocal"]:
        for kw in SCALE_KEYWORDS[scale]:
            if kw in text:
                return scale
    return "neighborhood"  # sensible default - most orgs are local


# -------------------------------------------------------------------------
# Similarity functions
# -------------------------------------------------------------------------

def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in km."""
    R = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi    = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def geo_similarity(a: dict, b: dict):
    """
    Return (geo_sim 0-1, distance_km or None).
    Uses haversine when both orgs have coordinates, otherwise city/country text match.
    """
    la, lo_a = a.get("lat"), a.get("lon")
    lb, lo_b = b.get("lat"), b.get("lon")

    if la and lo_a and lb and lo_b:
        d = haversine_km(la, lo_a, lb, lo_b)
        # Exponential decay: ~1.0 at 0 km, ~0.5 at 50 km, ~0.04 at 250 km
        return math.exp(-d / 72.0), d

    # Text fallback
    if (a.get("country_code") or "") != (b.get("country_code") or ""):
        return 0.05, None  # different countries = very weak geo link

    # Same country - check city
    city_a = (a.get("city") or "").lower().strip()
    city_b = (b.get("city") or "").lower().strip()
    if city_a and city_b and city_a == city_b:
        return 0.75, None
    return 0.25, None  # same country but different / unknown city


_STOP = {"the", "of", "and", "for", "in", "to", "a", "an", "is", "its",
         "with", "by", "or", "on", "at", "de", "la", "le", "et", "des", "les"}


def _tokens(text: str) -> set:
    return {w for w in re.findall(r"[a-z]+", (text or "").lower())
            if len(w) > 2 and w not in _STOP}


def name_similarity(name_a: str, name_b: str) -> float:
    """Jaccard similarity on word tokens."""
    ta, tb = _tokens(name_a), _tokens(name_b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def sector_similarity(a: dict, b: dict) -> float:
    """Similarity from framework_area, model_type, ntee_code."""
    score = 0.0

    fa, fb = a.get("framework_area") or "", b.get("framework_area") or ""
    if fa and fa == fb:
        score += 0.55
    elif fa and fb:
        # partial match via token overlap on area names
        ta = set(fa.lower().replace("_", " ").split())
        tb = set(fb.lower().replace("_", " ").split())
        if ta & tb:
            score += 0.20

    ma, mb = a.get("model_type") or "", b.get("model_type") or ""
    if ma and ma == mb:
        score += 0.35

    na, nb = a.get("ntee_code") or "", b.get("ntee_code") or ""
    if na and nb:
        if na == nb:
            score += 0.10
        elif na[0] == nb[0]:  # same NTEE category letter
            score += 0.05

    return min(score, 1.0)


def scale_match_weight(scale_a: str, scale_b: str) -> float:
    """1.0 for same scale; -0.25 per step apart (floor 0)."""
    ia = SCALE_ORDER.index(scale_a) if scale_a in SCALE_ORDER else 1
    ib = SCALE_ORDER.index(scale_b) if scale_b in SCALE_ORDER else 1
    return max(0.0, 1.0 - abs(ia - ib) * 0.25)


def score_pair(a: dict, b: dict, scale_a: str, scale_b: str):
    """
    Score a candidate pair.
    Returns (composite, sector_sim, geo_sim, name_sim, sc_match, dist_km)
    or None if composite < threshold.
    """
    sec  = sector_similarity(a, b)
    geo, dist = geo_similarity(a, b)
    name = name_similarity(a["name"], b["name"])
    sc   = scale_match_weight(scale_a, scale_b)

    composite = 0.35 * sec + 0.30 * geo + 0.20 * name + 0.15 * sc
    if composite < 0.15:
        return None
    return composite, sec, geo, name, sc, dist


# -------------------------------------------------------------------------
# DB setup
# -------------------------------------------------------------------------

def ensure_schema(conn: sqlite3.Connection):
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS org_connections (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            org_a      TEXT NOT NULL,
            org_b      TEXT NOT NULL,
            score      REAL NOT NULL,
            sector_sim REAL,
            geo_sim    REAL,
            name_sim   REAL,
            scale_match REAL,
            scale_a    TEXT,
            scale_b    TEXT,
            distance_km REAL,
            created_at TEXT,
            UNIQUE(org_a, org_b)
        );
        CREATE INDEX IF NOT EXISTS idx_conn_score ON org_connections(score DESC);
        CREATE INDEX IF NOT EXISTS idx_conn_a     ON org_connections(org_a);
        CREATE INDEX IF NOT EXISTS idx_conn_b     ON org_connections(org_b);

        CREATE TABLE IF NOT EXISTS org_scales (
            org_id     TEXT PRIMARY KEY,
            scale      TEXT NOT NULL,
            reach_km   REAL NOT NULL,
            classified_at TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_scale ON org_scales(scale);
    """)
    conn.commit()


# -------------------------------------------------------------------------
# State management
# -------------------------------------------------------------------------

def load_state() -> dict:
    if STATE_PATH.exists():
        with open(STATE_PATH) as f:
            return json.load(f)
    return {
        "round": "city",      # city | sector | model | geo | cross_sector | done
        "offset": 0,          # current offset within round query
        "pairs_processed": 0,
        "connections_found": 0,
        "started_at": _now(),
        "updated_at": _now(),
    }


def save_state(state: dict):
    state["updated_at"] = _now()
    with open(STATE_PATH, "w") as f:
        json.dump(state, f, indent=2)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# -------------------------------------------------------------------------
# Candidate pair queries per round
# -------------------------------------------------------------------------

# Each round uses a different blocking key to produce candidate pairs.
# We use LIMIT/OFFSET for batching.

ROUND_QUERIES = {
    "city": """
        SELECT a.id as aid, b.id as bid
        FROM organizations a
        JOIN organizations b ON
            a.id < b.id
            AND a.city IS NOT NULL AND a.city != ''
            AND a.city = b.city
            AND a.country_code = b.country_code
        LIMIT ? OFFSET ?
    """,
    "sector": """
        SELECT a.id as aid, b.id as bid
        FROM organizations a
        JOIN organizations b ON
            a.id < b.id
            AND a.framework_area IS NOT NULL AND a.framework_area != ''
            AND a.framework_area = b.framework_area
            AND a.country_code = b.country_code
            AND (a.city IS NULL OR b.city IS NULL OR a.city != b.city)
        LIMIT ? OFFSET ?
    """,
    "model": """
        SELECT a.id as aid, b.id as bid
        FROM organizations a
        JOIN organizations b ON
            a.id < b.id
            AND a.model_type IS NOT NULL AND a.model_type != ''
            AND a.model_type = b.model_type
            AND a.country_code = b.country_code
            AND (a.framework_area IS NULL OR b.framework_area IS NULL
                 OR a.framework_area != b.framework_area)
        LIMIT ? OFFSET ?
    """,
    "geo": """
        SELECT a.id as aid, b.id as bid
        FROM organizations a
        JOIN organizations b ON
            a.id < b.id
            AND a.lat IS NOT NULL AND b.lat IS NOT NULL
            AND ABS(a.lat - b.lat) < 0.5
            AND ABS(a.lon - b.lon) < 0.5
        LIMIT ? OFFSET ?
    """,
    "cross_sector": """
        SELECT a.id as aid, b.id as bid
        FROM organizations a
        JOIN organizations b ON
            a.id < b.id
            AND a.framework_area IS NOT NULL AND a.framework_area != ''
            AND a.framework_area = b.framework_area
            AND a.country_code != b.country_code
        LIMIT ? OFFSET ?
    """,
}

ROUND_ORDER = ["city", "sector", "model", "geo", "cross_sector"]


def fetch_org(conn: sqlite3.Connection, org_id: str) -> dict | None:
    row = conn.execute(
        "SELECT id, name, description, city, country_code, framework_area, model_type, ntee_code, lat, lon "
        "FROM organizations WHERE id = ?",
        (org_id,)
    ).fetchone()
    return dict(row) if row else None


def get_or_classify_scale(conn: sqlite3.Connection, org: dict) -> str:
    """Return cached scale or compute + cache it."""
    row = conn.execute("SELECT scale FROM org_scales WHERE org_id = ?", (org["id"],)).fetchone()
    if row:
        return row[0]
    scale = classify_scale(org["name"], org.get("description") or "")
    conn.execute(
        "INSERT OR REPLACE INTO org_scales (org_id, scale, reach_km, classified_at) VALUES (?,?,?,?)",
        (org["id"], scale, SCALE_REACH_KM[scale], _now())
    )
    return scale


# -------------------------------------------------------------------------
# Main batch runner
# -------------------------------------------------------------------------

def run_batch(batch_size: int = 1000) -> dict:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    ensure_schema(conn)

    state = load_state()
    round_name = state["round"]
    offset = state["offset"]

    if round_name == "done":
        conn.close()
        print("[connection-finder] all rounds complete - nothing to do")
        return state

    pairs_done = 0
    connections_found = 0
    ts = _now()

    while pairs_done < batch_size:
        if round_name not in ROUND_QUERIES:
            round_name = "done"
            break

        sql = ROUND_QUERIES[round_name]
        rows = conn.execute(sql, (batch_size - pairs_done, offset)).fetchall()

        if not rows:
            # Round exhausted - advance
            print(f"  Round '{round_name}' complete at offset {offset}")
            idx = ROUND_ORDER.index(round_name)
            if idx + 1 < len(ROUND_ORDER):
                round_name = ROUND_ORDER[idx + 1]
            else:
                round_name = "done"
            offset = 0
            continue

        for row in rows:
            aid, bid = row["aid"], row["bid"]
            a = fetch_org(conn, aid)
            b = fetch_org(conn, bid)
            if not a or not b:
                pairs_done += 1
                continue

            scale_a = get_or_classify_scale(conn, a)
            scale_b = get_or_classify_scale(conn, b)
            result = score_pair(a, b, scale_a, scale_b)
            pairs_done += 1

            if result:
                composite, sec, geo, name, sc, dist = result
                try:
                    conn.execute(
                        "INSERT OR REPLACE INTO org_connections "
                        "(org_a, org_b, score, sector_sim, geo_sim, name_sim, "
                        "scale_match, scale_a, scale_b, distance_km, created_at) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (aid, bid, round(composite, 4), round(sec, 4), round(geo, 4),
                         round(name, 4), round(sc, 4), scale_a, scale_b,
                         round(dist, 1) if dist is not None else None, ts)
                    )
                    connections_found += 1
                except Exception:
                    pass

        offset += len(rows)

        # Commit every pass to avoid losing work
        conn.commit()

    conn.close()

    state["round"]             = round_name
    state["offset"]            = offset
    state["pairs_processed"]  += pairs_done
    state["connections_found"] = state.get("connections_found", 0) + connections_found
    save_state(state)

    return {
        "pairs": pairs_done,
        "connections": connections_found,
        "round": round_name,
        "offset": offset,
    }


# -------------------------------------------------------------------------
# Status report
# -------------------------------------------------------------------------

def show_status():
    state = load_state()
    conn = sqlite3.connect(DB_PATH)

    total_orgs = conn.execute("SELECT COUNT(*) FROM organizations").fetchone()[0]

    try:
        total_connections = conn.execute("SELECT COUNT(*) FROM org_connections").fetchone()[0]
        top5 = conn.execute(
            "SELECT o1.name, o2.name, c.score, c.scale_a, c.scale_b, c.distance_km "
            "FROM org_connections c "
            "JOIN organizations o1 ON c.org_a = o1.id "
            "JOIN organizations o2 ON c.org_b = o2.id "
            "ORDER BY c.score DESC LIMIT 5"
        ).fetchall()
        scale_dist = conn.execute(
            "SELECT scale, COUNT(*) FROM org_scales GROUP BY scale ORDER BY COUNT(*) DESC"
        ).fetchall()
    except Exception:
        total_connections = 0
        top5 = []
        scale_dist = []

    conn.close()

    print(f"\nConnection Finder Status")
    print(f"  Round:             {state['round']}")
    print(f"  Offset in round:   {state['offset']:,}")
    print(f"  Pairs processed:   {state['pairs_processed']:,}")
    print(f"  Connections found: {state.get('connections_found', total_connections):,}")
    print(f"  DB connections:    {total_connections:,}")
    print(f"  Total orgs:        {total_orgs:,}")
    print(f"  Started:           {state.get('started_at', '?')}")
    print(f"  Updated:           {state.get('updated_at', '?')}")
    if scale_dist:
        print(f"\n  Org scale distribution:")
        for scale, cnt in scale_dist:
            print(f"    {scale:<16} {cnt:,}")
    if top5:
        print(f"\n  Top 5 connections by score:")
        for row in top5:
            dist = f"{row[5]:.0f} km" if row[5] else "?"
            print(f"    {row[2]:.3f}  [{row[3]}-{row[4]}, {dist}]  {row[0][:35]} <-> {row[1][:35]}")
    print()


# -------------------------------------------------------------------------
# Entry point
# -------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Commonweave org connection finder")
    parser.add_argument("--batch",  type=int, default=1000, help="Candidate pairs per run (default 1000)")
    parser.add_argument("--status", action="store_true",   help="Show progress and exit")
    parser.add_argument("--reset",  action="store_true",   help="Clear state and connections, start over")
    args = parser.parse_args()

    if args.status:
        show_status()
        sys.exit(0)

    if args.reset:
        if STATE_PATH.exists():
            STATE_PATH.unlink()
        conn = sqlite3.connect(DB_PATH)
        conn.execute("DROP TABLE IF EXISTS org_connections")
        conn.execute("DROP TABLE IF EXISTS org_scales")
        conn.commit()
        conn.close()
        print("State and connection tables cleared.")
        sys.exit(0)

    result = run_batch(args.batch)
    print(
        f"[connection-finder] pairs={result['pairs']} new_connections={result['connections']} "
        f"round={result['round']} offset={result['offset']:,}"
    )
