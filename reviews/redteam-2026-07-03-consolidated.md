# Red-team + rebuild, 2026-07-02/03 (consolidated report)

Scope: philosophy/framing, outreach (attraction + grassroots), the map,
org-connection finding, ingest/refinement, and technical security, frontend
and backend. Fixes were applied in the same pass; this documents what was
found, what changed, and what remains.

Method note: four parallel red-team agents were launched twice on 07-02 and
died against session limits both times; one round left partial work
(circuits.yaml, the build_edges v2 rewrite, the OUTREACH.md automation
policy, map.html Phase-1 hardening edits — the last truncated mid-write,
see F7). Everything else here was done inline on 07-03 and every inherited
change was reviewed, tested, and where needed repaired before being kept.

---

## Headline findings (severity ▼)

**F1 · CRITICAL · Concurrent multi-runtime DB access tears the database.**
The working DB read as "database disk image is malformed" (sqlite_master
unreadable) for hours on 07-02 while host cron agents (drip-inserter,
source-discovery, wikidata-ingest) wrote to it; it later read clean. Root
cause: SQLite locking is not reliable across the Windows-host ↔ sandbox
mount; readers on one side during writes on the other get torn views, and a
file-level copy taken mid-write is corrupt (reproduced 5/5 during this
work). With worse timing this becomes real, unrecoverable corruption.
*Fixed:* `data/db_guard.py` (single-writer lock file, WAL + busy_timeout,
checkpoint-on-exit, integrity-gated rotating backups), wired into
drip-inserter; `data/DB-SAFETY.md` rules (host-only writers, copy-first
readers, gated backups); exports run only against integrity-checked
snapshot copies. *Remains:* wire the same lock protocol into the JS agents
(source-discovery-loop, better-ingest) and schedule `db_guard.py backup`.

**F2 · CRITICAL · The publish pipeline was schema-broken; public numbers
frozen since May.** `data/build_map_v2.py` queried five columns that no
longer exist (`quality_tier`, `alignment_score`, `review_status`,
`scored_pass`, `merged_into`); `tools/rebuild_map_data.py` was a second,
diverged exporter; `build_search_index.py` had a hardcoded `C:\Users\...`
path; landing page said 153,426 while the DB held 165,143. *Fixed:*
build_map_v2 is now schema-adaptive and the single canonical exporter
(rebuild_map_data.py is a delegating shim), section names canonicalized via
AREA_MAP so the ~121k abstract-taxonomy rows stay filterable, search index
builder made portable (`COMMONWEAVE_DB` env), full export rebuilt from a
verified snapshot: **163,625 active orgs / 29,378 mapped / 102 countries**,
stats live in `data/map/stats.v3.json` and all pages read it at runtime.
*Remains:* the host's scheduled sync-frontend-stats job publishes from a
separate checkout at `C:/Users/simon/code/commonweave` — confirm it picks up
these fixes on its next run (its step-1 rebuild now delegates to the fixed
exporter), and reconcile that checkout with this one.

**F3 · HIGH · The outreach automation was doing reputational damage.**
Auto-posted GitHub issues to unrelated repos (an English "Latin America"
template as issue #1 on a Czech housing-calculator repo), cold email via
Resend with no suppression list, dry-runs logged as `sent` with duplicate
ledger IDs, zero reply tracking, stale numbers in the template (~24,500 vs
165k). GitHub ToS / GDPR-PECR-CASL exposure on the account that hosts the
whole project. *Fixed:* binding Automation Policy in OUTREACH.md (no
unsolicited issues — retired; lawful-basis + suppression + opt-out for any
email; reply logging within 30 days; dry-run default), hardened
`agents/drip-sender.js` (dry-run default, refuses live without
`agents/data/suppression-list.json`, which now exists), numbers-free
template. *Replacement strategy:* `OUTREACH-ATTRACTION-PLAN.md` — pull-based
mechanisms (circuit introduction briefs, federation health reports,
claim-your-listing badges) with a 30/60/90 sequence and kill-criteria.

**F4 · HIGH · The connection engine couldn't answer its own question.**
"Who could solve bigger problems together?" was modeled as 20% name
similarity (homonym detector, not synergy), 72 km half-life distance decay
(links different metros), no evidence floors, 500 rows total in
org_connections for 165k orgs, 39 curated relationships, 3 federations.
14,611 orgs sit on shared country/state centroid dumps (11,399 on the UK
centroid alone) faking "0 km apart"; national umbrella bodies polluted
local groupings; a food bank filled the "grower" role via the substring
"garden" in its city name. *Fixed:* v2 pair scoring (complementarity matrix
with stated reasons ×0.40, ~20 km half-life proximity ×0.35, data quality
×0.15, capacity diversity ×0.10; name similarity removed by design),
evidence floors, centroid-dump exclusion (also a ~100× speedup),
umbrella-org exclusion, specificity-ranked exclusive role assignment, and —
the substantive upgrade — **solution circuits**: `data/circuits.yaml`
encodes ten documented multi-org patterns; the builder emits
`circuit_candidate` edge cliques plus `data/map/circuits.json` (76 groups,
US/GB/CA/AU, e.g. Hartford: North Hartford CLT + Habitat NC-Connecticut +
American Eagle FCU as a labor-for-housing pipeline). Explanations ride
every edge and surface in the map's detail panel. *Remains:* multilingual
circuit matchers (current keywords are EN + some ES/PT, which is why only 4
countries yield groups); a confirm/reject loop feeding
`relationships.csv`; circuit briefs page (attraction plan mechanism 1).

**F5 · MEDIUM · Ingest quality is decent but drifting, with three leaks.**
Measured on the 165,143-row snapshot: 96 junk names (0.06%) including
"Redirecting to https://..." page titles inserted as organizations; 3,192
exact name+country duplicates (1.9%); tier column polluted with NTEE codes
(9,970 rows, 6%); `"coverage repair"` (a campaign tag, 9.6k rows) living in
framework_area; 80.3% of rows carry the vague provenance "Field research +
Wikidata"; geocoding 17.8%; city only 9%. *Fixed:* junk-name hard-excludes
and framework_area canonicalization in the drip-inserter (the active
writer), `data/quality_gate.py` (integrity, junk, dupes, NULL-drift, tier
pollution; hard-fails on 2× regressions — currently PASS with the tier
warning) to gate exports. *Remains:* dedup_merge run for the 3,192 exact
dupes (safe on name+country+source triplets), provenance backfill, tier
column cleanup, geocoding push (city coverage is the map's binding
constraint).

**F6 · MEDIUM · Security posture: good bones, four gaps.** No hardcoded
secrets found (Resend/GitHub tokens fetched via a secrets accessor); the
one workflow uses plain `pull_request` (safe). Gaps: `doc.html?file=` flowed
unvalidated into a same-origin fetch + markdown render (traversal/render
vector — now allowlisted to known docs); coordinate masking promised in the
May red-team was never implemented (now shipped: 22 high-risk countries
pin-suppressed — 26 pins withheld in this build, reported in stats — plus
org-level `risk_context` coarsening to ~11 km); map tooltips were already
DOM-node-built (good) and the detail panel escapes org strings via escHtml
(verified); CDN scripts remain without SRI (maplibre/d3/turf via unpkg) —
*remains*, pin + hash as follow-up.

**F7 · Structural · The workspace mount corrupts in-place rewrites of
hot files.** Repeatedly observed while working: edits to existing files
(build_edges.py, drip-inserter.py, map.html) served truncated mid-write
snapshots to one side — map.html was live-truncated mid-statement by a
died-mid-edit agent (the deployed map would have been 100% broken; restored
from git tail + verified with `node --check`); freshly rebuilt
orgs.geojson/stats.json were silently reverted to stale copies twice.
Empirical rules that held: new filenames always sync cleanly; whole-file
sandbox-side writes are safer than host-side partial edits; verify parse
after every edit. This is why the canonical stats/points artifacts moved to
**versioned names** (`orgs.v3.geojson`, `stats.v3.json`,
`map_points.v3.json`) — treat build artifacts as immutable-per-version from
now on. Also: `tools/sync-frontend-stats.js` run outside the host
manufactured literal `C:\Users\...` junk files in-repo and clobbered fresh
exports with stale copies (now guarded: aborts when the publish checkout is
absent).

**F8 · Philosophy/honesty · Better than most, two real issues.** The
project's self-critique docs (CRITIQUE, FALSIFIERS, prior red-teams) are
unusually honest, and several prior red-team recommendations were actually
implemented (multilingual terms, map tier legend, prefilled corrections).
The two failures: (a) stat drift — five different org counts across
README/site/OUTREACH template/DB, now unified on stats.v3.json with build
dates and a "quote-the-live-number" rule; (b) the taxonomy schism — the
framework's abstract buckets (democratic_sovereignty, universal_sufficiency,
transparency_by_default) absorbed 121k orgs while the map speaks the
10-section language, papered over by a crude AREA_MAP
(universal_sufficiency→food is a stretch). *Remains:* a deliberate taxonomy
unification — either commit to the 10 sections at ingest time or teach the
frontend the framework buckets; the current mapping is a shim, and it is
now documented as one.

---

## Rebuild summary (all shipped in this pass)

data/map/stats.v3.json: 163,625 active / 29,378 mapped / 102 countries /
6,471 edges (3,367 complementary + 2,864 peer + 228 circuit + 12 verified) /
76 circuit groups / 26 pins withheld for safety. orgs.v3.geojson (10.8 MB,
canonical sections, masked), edges.json (3.1 MB, was 8 MB of noisier links),
circuits.json (new), hexbins + regions rebuilt, full data/search/ reindex,
landing/pipeline/doc pages re-pointed at v3 stats with matching static
fallbacks. Map fixes: search now matches city/state as the placeholder
promises; the connections empty-state speaks human; JS syntax verified.

## Verification performed

quality_gate.py PASS (tier-pollution warning expected and flagged);
integrity_check ok on the export snapshot; build_edges + exporter run
end-to-end from snapshot in ~45 s combined; `node --check` on map.html main
script + assets/js/map/*.js; circuit output hand-sampled (US: plausible
introductions in Hartford/Syracuse/Tulsa/Durham; the earlier
food-bank-as-grower and Alabama-trade-association failures no longer
reproduce); HTML stat spans verified against stats.v3.json.

## Priority queue for next passes

1. Wire db_guard lock protocol into the JS writer agents; schedule gated
   backups. (F1)
2. Confirm the host publish cron runs green with the delegating
   rebuild_map_data shim and retire the second checkout drift. (F2)
3. Run dedup_merge on exact dupes; start provenance backfill. (F5)
4. Multilingual circuit matchers + circuit brief pages; first four briefs
   hand-delivered per the attraction plan. (F4, F3)
5. Taxonomy unification decision. (F8)
6. SRI pinning for CDN scripts. (F6)
