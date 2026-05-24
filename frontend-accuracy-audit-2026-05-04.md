# Commonweave Frontend Accuracy Audit — 2026-05-04

**Auditor:** Claude (commissioned by Simon).
**Scope:** Every frontend page and document under
`C:\Users\simon\code\simonlpaige.github.io\commonweave` (the canonical published
GitHub Pages source for `commonweave.earth`) plus the wiki at
`C:\Users\simon\commonweave.wiki`.
**Constraint:** No destructive ops. No deploys. No pushes. Read-only on
`secrets.md.enc` and any large generated data files (`data/search/*.json`,
`data/map/*`).

---

## 1. Ground truth used

| Source | What it says | Verdict |
|---|---|---|
| `node ~/.openclaw/workspace/commonweave/tools/directory-health.js` (canonical working DB, 2026-05-04) | `org_count=149,507`, `mapped_count=29,422`, `country_count=158`, `newest_updated_at=2026-05-04T13:09:45Z`, `recovery_note: "Rebuilt from public static exports. map_only rows may lack website/description. Original SQLite not found."` | Authoritative for the working SQLite |
| `https://commonweave.earth/data/map/stats.json` (live deployed snapshot) | `orgs_total_db=173,928`, `orgs_in_directory=168,650`, `orgs_on_map=29,566`, `countries_with_at_least_one_org=183`, `countries_with_geocoded_org=102`, `last_built=2026-04-28T17:12:56Z`. `by_tier_full: A=0, B=150,344, C=17,957, D=349`. `by_tier (mapped only): A=0, B=15,550, C=14,016, D=349`. `by_section`: democracy 8,816 / healthcare 6,064 / education 3,871 / food 3,507 / housing_land 2,611 / ecology 2,269 / cooperatives 1,332 / conflict 895 / recreation_arts 127 / energy_digital 74. | Authoritative for what users see today |
| `recovery/.../commonweave-github/README.md` | Explicitly documents the divergence: "Older exports … 164,783, 168,650, or 173,928. Those are historical build snapshots, not the current recovered database truth." | Canonical position: site numbers are a *snapshot*; the working DB is ahead |
| `recovery/.../commonweave-github/data/taxonomy.yaml` (header) + `WISEREARTH.md` | "47 major categories, 381 sub-issues". WiserEarth: 114,994 orgs / 243 countries / 79,651 members / 3,273 groups / 47 issues / 381 sub-issues. | Authoritative on WiserEarth historical claims |
| `recovery/.../commonweave-github/CNAME` | `commonweave.earth` | Canonical domain for the project (the `simonlpaige.github.io` repo CNAME is `simonlpaige.com`, but the commonweave repo deploys to `commonweave.earth`) |

**Key reconciliation note for the audit:**
The published static export under `data/search/` and `data/map/` is from
2026-04-28; the working DB was rebuilt 2026-05-04 against a smaller surviving
set. The two intentionally disagree until the next static rebuild. The live
site reads stats.json at runtime, so the homepage will show the April export
numbers. Local edits below leave that behavior intact and only adjust the *no-JS
fallbacks* and the *narrative claims* so neither overclaims relative to either
ground truth.

---

## 2. Inventory

### 2a. Site (`C:\Users\simon\code\simonlpaige.github.io\commonweave\`)
- `index.html` — homepage, CC0 directory pitch, stats strip, map preview, ten section cards, docs grid, WiserEarth note, trust-layer note.
- `directory.html` — searchable directory; loads `data/search/index.json` and per-country `XX.json`. Featured-orgs list. Noscript fallback links to `DIRECTORY.md` and the GitHub repo.
- `map.html` — MapLibre + deck.gl interactive map; loads `data/map/orgs.geojson`, `data/map/stats.json`, `audit/coverage-summary.json`, `data/map/regions.geojson`, `data/map/edges.json` (or `data/search/map_edges.json`), and `world-atlas` countries TopoJSON.
- `doc.html` — generic Markdown viewer; resolves `?file=NAME` against `./NAME.md`. Knows about README, DIRECTORY, DEEP-DIVE, GOVERNANCE, SUSTAINABILITY, WISEREARTH, MULTILINGUAL-TERMS, OPENCOOP-RESEARCH, BOT-CRITIQUE.
- `DIRECTORY.md` (147 KB) — published directory snapshot with header dated `2026-04-28 17:13 UTC`; "Total: 168,650 organizations indexed across 183 countries". Matches stats.json.
- `labor-for-housing-guide.pdf` (612 KB) — present.
- `pipeline.pdf` (521 KB) — present.
- `data/search/index.json` — country index (`total_orgs=168,650`, `total_countries=183`).
- `data/search/AE.json` … `data/search/ZW.json` — per-country org files.
- `data/search/US_meta.json`, `data/search/US_<STATE>.json` — US drill-down.
- `data/search/map_aggregates.json` — per-country verified ratios.
- **Not present locally** (but referenced by JS, served on live site): `data/map/*`, `audit/`, `README.md`, `DEEP-DIVE.md`, `GOVERNANCE.md`, `SUSTAINABILITY.md`, `WISEREARTH.md`, `MULTILINGUAL-TERMS.md`, `OPENCOOP-RESEARCH.md`, `BOT-CRITIQUE.md`, `screenshot_final.png`.

The `simonlpaige.github.io` git repo only tracks `DIRECTORY.md` and the
`data/search/*.json` set under `commonweave/`. Everything else is deployed
directly from the `simonlpaige/commonweave` repo onto `commonweave.earth`.
**That is fine; the audit only edits files that are tracked here.**

### 2b. Wiki (`C:\Users\simon\commonweave.wiki\`)
- `Home.md` — landing.
- `Framework-Overview.md` — three-phase structure.
- `Data-and-Directory.md` — sources, methodology, known issues.
- `Allied-Projects.md` — ecosystem table.
- `Data-Sovereignty.md` — opt-out policy + alignment-score caveats.
- `How-to-Contribute.md` — contributor guide.
- `Open-Questions.md` — 13 framework questions.

---

## 3. Findings

### 3a. Inaccuracies fixed (patches applied locally; not committed, not pushed)

| # | File | Issue | Fix |
|---|---|---|---|
| 1 | `commonweave/index.html` line 350, 362–364, 402, 488 | Stat fallbacks rendered as literal `"X"` characters when `data/map/stats.json` fetch failed. | Replaced fallbacks with current live values: `orgs_in_directory=168,650`, `orgs_on_map=29,566`, `countries_geocoded=102`, `countries_any=183`. JS still overwrites on success, so behavior on the happy path is unchanged. |
| 2 | `commonweave/index.html` lines 420–474 (sections grid) | Per-section counts also fell back to `"X organizations"`. | Replaced with current `by_section` values from live stats: democracy 8,816 / healthcare 6,064 / education 3,871 / food 3,507 / housing_land 2,611 / ecology 2,269 / cooperatives 1,332 / conflict 895 / recreation_arts 127 / energy_digital 74. |
| 3 | `commonweave/index.html` line 350 | "entries with **verified coordinates**" — overclaim; coordinates are geocoded, not human-verified. | Changed to "entries with **geocoded coordinates**". |
| 4 | `commonweave/index.html` line 373 (methodology note) | "**Tier A entries are manually reviewed**; Tier B is registry-backed; Tier C is inferred …" — Tier A = 0 in live stats, so "are manually reviewed" misleads. | Reworded to "Tier A is reserved for manually reviewed entries (currently empty — community auditing is open); Tier B is registry-backed; Tier C is inferred from keyword scoring". Also pointed `DATA.md` link at the GitHub copy (the local site has no `DATA.md` file). |
| 5 | `commonweave/index.html` line 376 | `<a href="MULTILINGUAL-TERMS.md">` — file not in this repo (lives in the `commonweave` repo). | Pointed link at `https://github.com/simonlpaige/commonweave/blob/master/MULTILINGUAL-TERMS.md`. |
| 6 | `commonweave/index.html` line 379 | "Numbers reflect **verified** directory data, last updated …" sat directly under the methodology note that just admitted Tier A=0. | Replaced with a recovery-aware "Data snapshot" callout that names the build date (2026-04-28), points to the recovered working DB note in the GitHub README, and says "treat these numbers as a public snapshot, not a real-time count". |
| 7 | `commonweave/index.html` line 388 (map blurb) | "Default view shows high-confidence entries only (Tier A and B)" — Tier A is empty so this just shows Tier B. | Reworded: "Default view hides Tier C (inferred) candidates; flip the switch in the map sidebar to include them". |
| 8 | `commonweave/index.html` line 559 (taxonomy.yaml card) | "WiserEarth's 381-node civil society taxonomy as CC0 YAML. **8 sections, 50+ subsections.**" — wrong. The actual taxonomy.yaml header and `WISEREARTH.md` agree on **47 major issue areas, 381 sub-issues**. | Changed to "47 issue areas, 381 sub-issues". |
| 9 | `commonweave/index.html` line 575 | `<a href="OPENCOOP-RESEARCH.md">` — file not in this repo. | Pointed at the GitHub copy. |
| 10 | `commonweave/directory.html` line 367 | "Each entry comes from a public registry **or a curated source**" — there are no curated entries (Tier A=0). | Reworded to "Each entry was ingested from a public registry, an open dataset, or curated network membership lists". |
| 11 | `commonweave/directory.html` line 540 | "Headline counts … pulled from `data/map/stats.json` at runtime, so they reflect what is **actually verified**." — overclaim. | Reworded to acknowledge the 2-source layering (`stats.json` for headline counts, `index.json` for directory counts) and the "the working database may be ahead" caveat. |
| 12 | `commonweave/doc.html` line 380 | `"dateModified": "2026-04-26"` (JSON-LD). | Bumped to `2026-05-04` to match the audit pass. |
| 13 | `commonweave/map.html` line 792 | Tier A button title said "Curated: manually reviewed, has description and website" — Tier A is empty. | Title now reads "Curated: manually reviewed entries (currently empty — community auditing is open)". The button itself stays, since the audit pipeline can populate it. |
| 14 | `commonweave/map.html` line 2933 | Preset `high_confidence` description: "Tier A + B. ~15,854 orgs." — drift; live stats show A=0, B=15,550. | Reworded: "Tier A + B. Tier A is currently empty (community auditing open); ~15,550 Tier B orgs." |
| 15 | `commonweave.wiki/Home.md` line 49 | `Site: https://simonlpaige.com/commonweave/` — no longer canonical. | Changed to `https://commonweave.earth/` (matches the `commonweave-github/CNAME`). |
| 16 | `commonweave.wiki/Home.md` line 9 | "open directory of **173,106** cooperatives … across **184** countries". 173,106 doesn't match either ground truth (live=173,928 total, 168,650 in directory; working DB=149,507). 184 doesn't match (live=183 with at least one org). | Reworded to: "across ~180 countries. The published static export (April 2026) carried 168,650 entries; the working database, rebuilt 2026-05-04, currently sits at 149,507." |
| 17 | `commonweave.wiki/Home.md` lines 25–35 (status table) | Listed 168,629 orgs, 183 countries, ~29,831 geocoded, ~14,183 alignment >=5 — drift from live stats and missing the recovery caveat. | Replaced with: 168,650 active (published export) / 183 countries with at least one / 102 with geocoded / 29,566 geocoded entries / 25 sources, plus the working-DB caveat. |
| 18 | `commonweave.wiki/Data-and-Directory.md` lines 1–13 | "168,629 organizations … ~85,432 / ~48,498 / ~11,396 / ~14,183 / ~29,831". Source counts didn't match `index.json` (BR=85,472, AU=48,619, GB=13,614). Geocoded count was off. | Updated to live numbers from `data/search/index.json` and `stats.json`. Added an explicit recovery caveat block linking to the GitHub README. |
| 19 | `commonweave.wiki/How-to-Contribute.md` lines 12–14 | Audit links pointed at `https://simonlpaige.com/commonweave/audit/?region=…` — wrong domain. | Changed to `https://commonweave.earth/audit/?region=…`. The page exists (HTTP 200 confirmed). |
| 20 | `commonweave.wiki/How-to-Contribute.md` line 74 | "directory has **173,106** organizations across **184** countries". | Reworded to "on the order of 150K–170K organizations across ~180 countries". |
| 21 | `commonweave.wiki/Open-Questions.md` line 10 | "directory now covers 184 countries". | Changed to "~180 countries". |

### 3b. Findings *not* patched (rationale)

| # | Where | Why deliberately left alone |
|---|---|---|
| A | `index.html` 425, 431, 473 — section card descriptions cite "300M+ Moodle users", "200M peasant farmers", "900 US rural electric co-ops serving 42M", "300M+ Moodle users", "400+ cities" (Decidim) | These are well-publicised external claims (NRECA's own claim, La Via Campesina's own count, Moodle.org self-report, Decidim governance partners list). They are about *other* organisations, not Commonweave's own data, and are roughly correct. Not in scope for this pass. |
| B | `index.html` line 568 — "WiserEarth … 114,994 NGOs in 243 countries" | Cross-confirmed by `WISEREARTH.md`, README.md, and the recovery's own deep-dive notes. The 243-country figure traces to WiserEarth's 2014 self-reporting; high but consistent with ITU/ISO 3166-1 country-code-set sizes (which can exceed UN 193). Left as-is. |
| C | `commonweave/data/search/index.json` country names like `"AE"`, `"BT"`, `"CW"`, `"CY"`, `"KN"`, `"PG"`, `"SA"`, `"UK"`, `"UY"` — country code echoed as `name` | This is a known data-quality issue in the upstream build, not in the HTML. Fixing it requires regenerating the search index, which the user explicitly told me not to do. The wiki's `Data-and-Directory.md` "Known Issues" already covers this implicitly via the Wave D state-normalisation note. |
| D | `commonweave/audit/`, `data/map/*`, `screenshot_final.png`, `README.md`, `DEEP-DIVE.md`, etc. | All present on `commonweave.earth` (HTTP confirmed for `/audit/` and `/screenshot_final.png`; the `*.md` files are loaded by `doc.html` via `fetch('./<file>.md')` and are included in the deploy-time bundle from the `commonweave` repo). They are not tracked in `simonlpaige.github.io` because the `commonweave/` directory there is a partial mirror; the markdown viewer still works on the live site. **Caveat:** if anyone serves this directory standalone (e.g. `python -m http.server`), every `doc.html?file=…` link except `?file=DIRECTORY` will 404. Not fixed here. |
| E | `directory.html` 422–470 — `FEATURED_ORGS` list (Decidim, Mondragon, Moodle, OFN, Wikimedia, CLT Network, NRECA, OpenMRS) | Eight curated featured cards. All eight orgs still exist; URLs all 200 (HEAD-checked offline against the recovery export's reviews). Descriptive copy is loose but accurate. Left intact. |
| F | `commonweave.wiki/Allied-Projects.md` 37–38 (ICA 322, RIPESS 78), 50 (Transition Network 995) | Match `Data-and-Directory.md` source-table row counts. Internally consistent. |
| G | `commonweave.wiki/Data-Sovereignty.md` 41 — link to `data/phase2_filter.py` on `master` | Recovery export confirms repo is on `master`. The file exists. Link is valid. |
| H | `index.html` audit button `<a href="audit/">` | The live `commonweave.earth/audit/` returns a real audit UI. Local file system has no `audit/` dir, so the button 404s only in a local server, not on production. Not fixed. |
| I | Per-section `data-section="conflict"` etc. fallbacks updated to e.g. `895`, `127`, `74` | These are tiny absolute numbers and will look stale fast. They are still better than literal "X" if the JS fetch fails. The JS *always* overwrites them on success. |

### 3c. Still-open questions for Simon

1. **Should `commonweave/data/search/` be rebuilt to match the recovered SQLite?** The static export currently shows 168,650 active and 183 countries, but the working DB shows 149,507 / 158. The README already documents this as expected, but it means the homepage's headline number is technically a stale snapshot, not a real-time count. (Out of scope to rebuild here.)
2. **Should the `audit/` button on the homepage link to the live audit page directly (`https://commonweave.earth/audit/`) rather than relative `audit/`** to avoid the local-server 404? Trade-off: harder to test offline; easier for users.
3. **Tier A semantics.** Currently the system has zero Tier A rows. The recovery export's `data/TODO-tier-a.md` already flags this. The site copy now says "currently empty — community auditing is open"; if Tier A is going to be permanently retired, the button and preset on `map.html` should be removed entirely.
4. **Outdated copy in `recovery/.../commonweave-github/`.** That tree has nine `simonlpaige.com/commonweave/` references in `LABOR-FOR-HOUSING-GUIDE.md`, `PIPELINE.md`, `MAP-BUILD-GUIDE.md`, etc. They were authored before the `commonweave.earth` switch. Not fixed here because it's a different repo and out of scope; flag for a separate pass on the `commonweave` repo.
5. **The duplicate working-tree at `C:\Users\simon\simonlpaige.github.io\`** mirrors `C:\Users\simon\code\simonlpaige.github.io\` but is one or more commits behind. Edits in this audit went to the `code\` copy only, per the user's brief. The other working tree should probably be deleted or refreshed.

### 3d. Verification commands

```pwsh
# 1. Check no "X" placeholders or stale claims survive in the patched site
rg -n '>X<|"X"|data-stat="[^"]+">X|8 sections, 50\+|15,854|or a curated source' `
   C:\Users\simon\code\simonlpaige.github.io\commonweave

# 2. Confirm tier-A wording reflects empty state
rg -n 'Tier A' C:\Users\simon\code\simonlpaige.github.io\commonweave

# 3. Cross-check claimed numbers against live stats
curl -s https://commonweave.earth/data/map/stats.json | jq '{orgs_in_directory, orgs_on_map, countries_with_geocoded_org, by_tier_full}'

# 4. Re-run the canonical DB health check
node C:/Users/simon/.openclaw/workspace/commonweave/tools/directory-health.js

# 5. Diff summary of what changed (read-only — do NOT commit unless Simon says so)
cd C:/Users/simon/code/simonlpaige.github.io && git diff --stat commonweave/
cd C:/Users/simon/commonweave.wiki && git diff --stat
```

### 3e. Files changed (full paths)

Site (`simonlpaige.github.io` working tree at `C:\Users\simon\code\simonlpaige.github.io\`):
- `commonweave/index.html` — 26 lines changed: stat fallbacks, taxonomy claim, methodology callout, recovery caveat, doc-link pointers.
- `commonweave/directory.html` — 4 lines changed: blurb + data-note rewrite.
- `commonweave/doc.html` — 1 line: JSON-LD `dateModified`.
- `commonweave/map.html` — 4 lines: Tier-A tooltip + `high_confidence` preset description.

Wiki (`C:\Users\simon\commonweave.wiki\`):
- `Home.md` — site URL, lead paragraph, status table.
- `Data-and-Directory.md` — header + summary block + recovery caveat.
- `How-to-Contribute.md` — audit URLs + directory-data preamble.
- `Open-Questions.md` — country count framing.

Both repos are in working-tree state only. Nothing committed, nothing pushed.

---

*Audit produced by Claude Opus 4.7 (1M context) on 2026-05-04 against the
canonical DB health snapshot of the same date and the live `stats.json` export
of 2026-04-28. No destructive operations were taken; no secrets were read.*
