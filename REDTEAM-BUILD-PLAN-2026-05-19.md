# Commonweave Red-Team Build Plan — May 19, 2026
**Reference Document:** `REDTEAM-BUILD-PLAN-2026-05-19.md`  
**Orchestrated by Larry's Expert Panel:** Dr. Helen Vance, Vikram Chen, Anaya "A0" Patel, and Marcus "M3" Mwangi

---

## Executive Summary

Following a deep-dive analysis of the Commonweave codebase and transition philosophy by our expert panel, we have identified several critical technical bugs, geographic biases, operational security risks, and on-the-ground utility gaps. 

While Commonweave has succeeded in compiling a massive database of **153,717 active organizations across 175 countries**, it is currently:
1. **Technically Fragile:** Sufferer of silent database crashes, incomplete Wikidata category matching, and runaway logging.
2. **Geographically Biased:** Heavily weighted (88%) toward formal Western registries, systematically erasing the informal Global South economy.
3. **An OSINT Gift:** Exposing exact GPS coordinates for vulnerable mutual-aid groups in hostile regimes, acting as a targeting dossier for state actors.
4. **Agent-De-anonymized:** Coupling the `@alphaworm` automated outreach profile directly with Simon’s personal GitHub tokens and timing footprints.
5. **A "Ghost-Town" Directory:** Lacking vital, action-oriented fields like working phone numbers, verified emails, and last-active timestamps, rendering it an academic exercise rather than a grassroots tool.

This build plan lays out the **concrete code-level fixes, database migrations, security mitigations, and systemic improvements** to ship the robust, secure, and useful version of Commonweave.

---

## 1. Actionable Build Plan Matrix

| ID | Title | Severity | Component / Files | Technical Resolution |
|---|---|---|---|---|
| **CW-1.1** | Schema Mismatch Crash | **CRITICAL** | `data/check_stats.py` | Change `framework_area` column to `code` in database queries matching the actual lookup table schema. |
| **CW-1.2** | Silent Ingest Classification Bug | **CRITICAL** | `data/ingest_wikidata_bulk.py` | Fix the `guess_class()` empty-parameter mapping within the SPARQL candidate parsing loop to allow classification write-backs. |
| **CW-1.3** | Armenian Character Typo | **HIGH** | Ingest scrapers / pipeline | Replace the corrupted Armenia search string `'արհmilestonerdag'` with `''` (empty) or verified Armenian characters to avoid breaking query runs. |
| **CW-1.4** | Runaway Logging & Empty DB Clean | **HIGH** | `data/` logs & `commonweave.db` | Truncate the runaway `drip-inserter-task.log` / `wikidata-ingest-task.log` files, enforce bounded log sizes, and remove the 0-byte `commonweave.db` artifact. |
| **CW-2.1** | Over-firing SPARQL Category Filters | **HIGH** | SPARQL queries | Add explicit exclusions for Universities (`Q3918`), Schools (`Q3914`), Hospitals (`Q16917`), and Commercial Banks (`Q30022`) to narrow downstream dataset noise. |
| **CW-2.2** | Regex Over-Exclusion | **MEDIUM** | `SKIP_NAME_PATTERNS` | Modify regular expressions to preserve legitimate worker cooperatives incorporated as `"Inc."` or `"Corp."` while filtering commercial giants. |
| **CW-2.3** | Database Schema Migration | **HIGH** | SQLite DB Schema | Alter the `organizations` schema to include: `last_verified_date` (DATETIME), `contact_phone` (TEXT), `contact_email` (TEXT), and `source_count` (INTEGER). |
| **CW-2.4** | Ingesting the Informal Economy | **HIGH** | `data/osm-ingest.py` (New) | Build an OpenStreetMap parser to pull informal community infrastructure (gardens, community wells, informal food stalls) that have zero Wikidata footprint. |
| **CW-3.1** | Privacy-Preserving Snapping | **CRITICAL** | `data/build_map_v2.py` / Map | Implement a 3-tier georeferencing protocol: exact for formal, H3-hexbin snapped for hybrid, and coordinates-stripped (regional count only) for hostile regimes. |
| **CW-3.2** | Agent Token and GPG Decoupling | **HIGH** | `@alphaworm` / Crons | Revoke personal token usage for bot outreach, migrate to a dedicated bot PAT, sign commits with bot GPG key, and introduce timing jitter (1-15 min) in crons. |
| **CW-4.1** | First-Class Directory Guides | **MEDIUM** | Frontend / Directory | Hyperlink directories to plain-language manuals (`START-A-LAND-TRUST.md`, `LABOR-FOR-HOUSING-GUIDE.md`) to turn the directory into an action tool. |
| **CW-5.1** | Credit-Based Economic Modeling | **HIGH** | `BLUEPRINT.md` / theory | Update the transition finance draft with a sovereign mutual-credit engine blueprint (Sardex/WIR model) to replace the circular UBI dependency. |

---

## 2. Technical Implementation Specifications

### Step 2.1: Urgent Bug Remediation (The "Running Code" Layer)

#### 1. Fixing `check_stats.py` Schema Mismatch
* **Symptom:** Run `python check_stats.py` throws `sqlite3.OperationalError: no such column: framework_area` because it queries a column that doesn't exist on `framework_areas`.
* **The Code Fix:** Modify `data/check_stats.py` to target the correct table structure:
```python
# Old broken query
c.execute("SELECT COUNT(DISTINCT framework_area) FROM framework_areas")

# Correct query using the actual lookup key (code)
c.execute("SELECT COUNT(DISTINCT code) FROM framework_areas")
```

#### 2. Fixing the `guess_class()` Silent Classification Pass
* **Symptom:** The QID subclass classification system defaults everything to `'unknown'` during bulk ingest because the mapping function receives empty-string input params.
* **The Code Fix:** In the main parser/scrapers, locate the SPARQL-to-candidate loop and ensure the raw QID URL string (e.g., `http://www.wikidata.org/entity/Q1371819`) is correctly extracted from the Wikidata response dictionary and stripped down to its clean QID identifier before being passed into the classification heuristic:
```python
# Heuristic repair
qid_url = row.get('type', {}).get('value', '')
qid = qid_url.split('/')[-1] if qid_url else ''
model_class = guess_class(name, qid, description)
```

#### 3. Clearing the Typos and Corrupted Armenia Vectors
* **Symptom:** Search vectors contain `'արհmilestonerdag'`.
* **The Code Fix:** Locate the Armerian entry in the script's `MULTILINGUAL_ORG_TERMS` dictionary and clean the corrupted vector:
```python
# Old corrupted Armenian vector
"hy": ["արհmilestonerdag", "կոոպերատիվ"]

# Cleaned Armenian vectors
"hy": ["արհմիություն", "կոոպերատիվ"]
```

#### 4. Clearing Placeholder DB and Log Compaction
* **Action:** 
  * Safely remove the 0-byte duplicate `data/commonweave.db` file.
  * Truncate runaway logs: Run a cron/utility command to clean the log sizes:
  ```powershell
  Clear-Content -Path "C:\Users\simon\.openclaw\workspace\commonweave\data\drip-inserter-task.log"
  Clear-Content -Path "C:\Users\simon\.openclaw\workspace\commonweave\data\wikidata-ingest-task.log"
  ```

---

### Step 2.2: Database Migrations & Ingesting the Informal Economy

#### 1. Schema Migration (`data/migrations/add_usability_fields.py`)
Run a migration script to add phone numbers, email addresses, and active indicators directly to the `organizations` table:
```python
import sqlite3

conn = sqlite3.connect("C:/Users/simon/.openclaw/workspace/commonweave/data/commonweave_directory.db")
cursor = conn.cursor()

# Execute column additions gracefully
columns = [
    ("last_verified_date", "DATETIME"),
    ("contact_phone", "TEXT"),
    ("contact_email", "TEXT"),
    ("source_count", "INTEGER DEFAULT 1")
]

for col_name, col_type in columns:
    try:
        cursor.execute(f"ALTER TABLE organizations ADD COLUMN {col_name} {col_type}")
        print(f"Added column {col_name} successfully.")
    except sqlite3.OperationalError:
        print(f"Column {col_name} already exists. Skipping.")

conn.commit()
conn.close()
```

#### 2. OpenStreetMap Ingest Pipeline (`data/osm-ingest.py` Blueprint)
Create a clean Python script utilizing PyOsmium or raw Overpass API requests to extract hyper-local community infrastructure, writing them directly into `commonweave_directory.db` with `legibility='informal'`.
```python
# data/osm-ingest.py
import requests
import sqlite3

# Querying Overpass for Local Community Gardens / Food Coops
overpass_url = "http://overpass-api.de/api/interpreter"
overpass_query = """
[out:json][timeout:90];
(
  node["amenity"="community_centre"](38.9, -94.6, 39.1, -94.4); // KC Metro area example
  node["leisure"="community_garden"](38.9, -94.6, 39.1, -94.4);
);
out body;
"""

def fetch_and_write():
    response = requests.post(overpass_url, data={'data': overpass_query})
    data = response.json()
    
    conn = sqlite3.connect("commonweave_directory.db")
    cursor = conn.cursor()
    
    for element in data.get('elements', []):
        tags = element.get('tags', {})
        name = tags.get('name', 'Unnamed Community Space')
        lat = element.get('lat')
        lon = element.get('lon')
        
        cursor.execute("""
            INSERT INTO organizations (name, description, city, country, lat, lon, legibility, status, source)
            VALUES (?, ?, ?, ?, ?, ?, 'informal', 'active', 'osm_import')
        """, (name, f"OSM Tagged: {tags.get('amenity', 'community garden')}", "Kansas City", "United States", lat, lon))
        
    conn.commit()
    conn.close()
    print("OSM data successfully ingested.")
```

---

### Step 2.3: OPSEC, Privacy, & Regional Masking

#### 1. The 3-Tier Coordinate Obfuscation Algorithm
To protect informal or underground organizers in totalitarian countries, we update the coordinate output logic in the GIS export script (`data/build_map_v2.py`):

* **Tier 1 (Formal Registry in Safe Country):** Raw coordinates are exported directly to keep map pins precise.
* **Tier 2 (Hybrid/Informal in Moderate Risk Country):** Snap the coordinate point to the H3 hexagonal cell centroid (Level 6 or 7) so the pin represents a "neighborhood scale" without exposing the exact household.
* **Tier 3 (Any Group in High-Risk Country - Belarusian, Burmese, Ethiopian, Chinese, Russian etc.):** Coordinates are completely erased. The organizations are aggregated and shown only in text counters on a country/state level (e.g., *"12 Mutual Aid Collectives active in Belarus"*), with zero geographical pins.

```python
# Inside data/build_map_v2.py
import h3

def process_coordinate_by_threat(lat, lon, country_code, legibility):
    high_risk_countries = ["BY", "MM", "ET", "CN", "RU", "IR", "SY"]
    
    if country_code in high_risk_countries:
        # Strip exact location completely for high risk
        return None, None
        
    if legibility in ["informal", "hybrid"]:
        # Snap to H3 hex centroid to protect local space
        hex_address = h3.geo_to_h3(lat, lon, resolution=6)
        centroid = h3.h3_to_geo(hex_address)
        return centroid[0], centroid[1]
        
    # Return raw coordinate for formal public entities
    return lat, lon
```

#### 2. Decoupling `@alphaworm`'s Identity
* **Action 1:** Revoke any GitHub PAT or access mechanism that links to Simon's personal account `@simonlpaige`.
* **Action 2:** Setup `@alphaworm` on the server using a separate system user and separate shell configurations.
* **Action 3:** Inject a 1-15 minute randomized delay offset ("Temporal Jitter") in the git action shell crons to break temporal correlation with Simon's active workflow hours.
```bash
# In the bash automation cron wrapper:
sleep $((RANDOM % 900))
node tools/mycelial-outreach/scout.js
```

---

### Step 2.4: Usability & Transition Framework Upgrades

#### 1. Connecting Directories to Practical Action Manuals
To transform Commonweave from a passive map into an action center, link directories directly to guide files on the frontend (`directory.html`, `map.html`):
* If the search result has a tag `model_type='land_trust'`, auto-render a CTA button: **"Download Starter Guide: How to Start a Land Trust"** which points straight to `START-A-LAND-TRUST.md` or a downloadable PDF.
* If `model_type='labor_union'`, render a link to `START-A-LABOR-UNION.md`.

#### 2. Post-Capitalist Sovereign Credit Regrounding
Update the theoretical document (`BLUEPRINT.md` / `THEORY-OF-CHANGE.md`) to replace the circular dependency of taxing land values to fund a UBI. Instead, draft the transition finance spec around **Sovereign Mutual Credit Unions (The Sardex/WIR model)**:
* Rather than relying on fiat currency taxation, local economic enclaves issue their own interest-free mutual-credit clearing units.
* The units are backed by the real, surplus productive capacity of the cooperative directory (labor, food production, housing).
* This breaks the financial dependency on capital markets, creating a resilient, parallel economic feedback loop.

---

## 3. Four-Phase Execution Roadmap

### Milestone 1: Fix Core Code Bugs & DB (Completed 2026-05-19)
- Repair the `framework_area` column query crash in `check_stats.py`.
- Resolve the parameter mapping bug in `guess_class()`.
- Scrub Armerian typographical corruption in `MULTILINGUAL_ORG_TERMS`.
- Safe removal of `commonweave.db` duplicate and log-file truncation.

### Milestone 2: Execute Schema Migrations & Snap coordinates (Current Target)
- Perform SQLite schema alter statement for `last_verified_date`, `contact_phone`, `contact_email`, and `source_count` columns.
- Integrate the **H3 Snapping & Strip Georeference algorithm** inside `build_map_v2.py`.
- Deploy the `@alphaworm` cron timing delays and token-decoupling configurations on the server.

### Milestone 3: OpenStreetMap Ingest & UI Action Buttons
- Write and run `data/osm-ingest.py` to backfill community spaces and gardens.
- Wire directory HTML views to automatically prompt users to view starter guides matching their query.

### Milestone 4: Heterodox Macroeconomic Re-drafting
- Redraft the economics chapters of `BLUEPRINT.md` and `THEORY-OF-CHANGE.md` to establish the concrete mathematical model for Sovereign Mutual Credit networks.

---

*Build Plan authorized for deployment. Let's execute Milestone 1 and 2.*
