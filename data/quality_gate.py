#!/usr/bin/env python3
"""
quality_gate.py - fast pre-export data quality gate for the directory DB.

Run BEFORE rebuilding public exports (map/search/releases):

    python3 data/quality_gate.py                     # gate the live DB
    python3 data/quality_gate.py --db /tmp/cw.db     # gate a snapshot copy

Prints a quality report and exits nonzero when a HARD gate fails, so it can
guard automated export pipelines:

    python3 data/quality_gate.py && python3 data/build_map_v2.py ...

HARD gates (exit 1):
  - PRAGMA integrity_check fails
  - junk-name rate more than doubles vs baseline
  - exact-dupe rate more than doubles vs baseline
  - >1% of rows missing BOTH name and source (unattributable junk)

SOFT gates (warn only): NULL-rate drift, tier pollution, provenance vagueness.

Baselines measured 2026-07-03 on the 165,143-row DB (red-team audit). Update
them deliberately when the pipeline genuinely improves; never loosen them to
make a failing run pass.
"""
import argparse
import sqlite3
import sys

# Measured 2026-07-03 (red-team). Rates are fractions of total rows.
BASELINE = {
    'junk_name_rate': 158 / 165143,          # ~0.10%
    'exact_dupe_rate': 3192 / 165143,        # ~1.9%
    'tier_pollution_rate': 3500 / 165143,    # NTEE codes in tier col (~2.1%)
    'null_framework_rate': 5800 / 165143,    # ~3.5%
    'null_country_rate': 5223 / 165143,      # ~3.2%
}

JUNK_NAME_SQL = """
SELECT COUNT(*) FROM organizations
WHERE LENGTH(TRIM(COALESCE(name,''))) < 4
   OR name LIKE 'Redirecting to %'
   OR name LIKE '%http://%' OR name LIKE '%https://%'
   OR name LIKE '%](%'                       -- markdown fragments
   OR name LIKE '%lorem%'
   OR name LIKE '%???%'
"""


def rate(n, total):
    return (n / total) if total else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--db', default='data/commonweave_directory.db')
    ap.add_argument('--strict', action='store_true',
                    help='Also fail on SOFT gate warnings')
    args = ap.parse_args()

    db = sqlite3.connect(f'file:{args.db}?mode=ro', uri=True)
    hard_fail = []
    warn = []

    # 1. integrity
    res = db.execute('PRAGMA integrity_check(5)').fetchall()
    ok = len(res) == 1 and res[0][0] == 'ok'
    print(f"integrity_check: {'ok' if ok else res[:3]}")
    if not ok:
        hard_fail.append('integrity_check failed')

    total = db.execute('SELECT COUNT(*) FROM organizations').fetchone()[0]
    print(f"rows: {total:,}")

    # 2. junk names
    junk = db.execute(JUNK_NAME_SQL).fetchone()[0]
    r = rate(junk, total)
    print(f"junk names: {junk:,} ({100*r:.2f}%)  [baseline {100*BASELINE['junk_name_rate']:.2f}%]")
    if r > 2 * BASELINE['junk_name_rate']:
        hard_fail.append(f'junk-name rate {100*r:.2f}% > 2x baseline')

    # 3. exact dupes (name+country)
    dupes = db.execute("""
        SELECT COALESCE(SUM(c-1),0) FROM (
          SELECT COUNT(*) c FROM organizations
          GROUP BY LOWER(TRIM(name)), country_code HAVING c > 1)""").fetchone()[0]
    r = rate(dupes, total)
    print(f"exact name+country dupes: {dupes:,} ({100*r:.2f}%)  [baseline {100*BASELINE['exact_dupe_rate']:.2f}%]")
    if r > 2 * BASELINE['exact_dupe_rate']:
        hard_fail.append(f'dupe rate {100*r:.2f}% > 2x baseline')

    # 4. unattributable rows
    unattr = db.execute("""
        SELECT COUNT(*) FROM organizations
        WHERE (name IS NULL OR TRIM(name)='')
          AND (source IS NULL OR TRIM(source)='')""").fetchone()[0]
    print(f"rows missing name AND source: {unattr:,}")
    if rate(unattr, total) > 0.01:
        hard_fail.append('>1% rows missing both name and source')

    # 5. soft: NULL rates + tier pollution + provenance
    for col, key in (('framework_area', 'null_framework_rate'),
                     ('country_code', 'null_country_rate')):
        nn = db.execute(f"SELECT COUNT(*) FROM organizations WHERE {col} IS NULL OR TRIM({col})=''").fetchone()[0]
        r = rate(nn, total)
        flag = '  <-- drifting' if r > 1.5 * BASELINE[key] else ''
        print(f"NULL {col}: {nn:,} ({100*r:.2f}%)  [baseline {100*BASELINE[key]:.2f}%]{flag}")
        if flag:
            warn.append(f'NULL {col} rate drifting: {100*r:.2f}%')

    polluted = db.execute("""
        SELECT COUNT(*) FROM organizations
        WHERE tier IS NOT NULL AND TRIM(tier) != ''
          AND UPPER(TRIM(tier)) NOT IN ('A','B','C','D','CANDIDATE',
                                        'TIER_A','TIER_B','TIER_C')""").fetchone()[0]
    r = rate(polluted, total)
    flag = '  <-- drifting' if r > 1.5 * BASELINE['tier_pollution_rate'] else ''
    print(f"tier pollution (non-letter values, e.g. NTEE codes): {polluted:,} ({100*r:.2f}%){flag}")
    if flag:
        warn.append('tier pollution drifting')

    vague = db.execute("""
        SELECT COUNT(*) FROM organizations
        WHERE source = 'Field research + Wikidata'""").fetchone()[0]
    print(f"vague provenance ('Field research + Wikidata'): {vague:,} ({100*rate(vague,total):.1f}%)")

    # 6. geocoding
    geo = db.execute("SELECT COUNT(*) FROM organizations WHERE lat IS NOT NULL AND lon IS NOT NULL").fetchone()[0]
    print(f"geocoded: {geo:,} ({100*rate(geo,total):.1f}%)")

    print()
    if hard_fail:
        print("HARD GATE FAILED:")
        for h in hard_fail:
            print(f"  - {h}")
        sys.exit(1)
    if warn:
        print("warnings:")
        for w in warn:
            print(f"  - {w}")
        if args.strict:
            sys.exit(1)
    print("quality gate: PASS")


if __name__ == '__main__':
    main()
