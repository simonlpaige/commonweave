# Commonweave Global South Expansion — Red-Team Critique

**Prepared by:** Alignment Guard (Red Team)
**Date:** 2026-05-23
**Plans Reviewed:** India Coverage Plan (HALTED template), Global South Coverage Plan (unverified), Pipeline Architecture Plan (MISSING — never written)

---

## State of Play Before Red-Teaming

| Metric | Value |
|---|---|
| Total orgs in directory | 154,480 |
| India orgs | 81 (Tier B: 22, Tier C: 51, null: 8) |
| All Global South targets combined | 987 |
| BR + AU + US + UK | 141,898 (91.8% of total) |
| India coverage plan | **HALTED** — agent could not access web, plan is an empty template |
| Global South plan | Written without web access, all URLs/endpoints unverified |
| Pipeline architecture plan | **DOES NOT EXIST** |
| Current pipeline layers | GlobalGiving, OpenCorporates, Wikidata SPARQL, ICA Co-ops Connect |

**Bottom line:** The plans are proposing to go from 987 Global South orgs to ~50,000+ without a working research pipeline, without verified source endpoints, and without an alignment filter strategy. The gap between planning rhetoric and operational reality is the biggest risk.

---

## Part 1: Critical Risks (Would Actively Harm the Directory)

### 🔴 CRITICAL-1: Alignment Inflation at Scale

**The risk:** If Commonweave ingests 50,000 Indian orgs from NGO Darpan or 100,000 Indonesian koperasi from government registries, the directory's signal-to-noise ratio collapses. Most entries in these registries are NOT aligned with Commonweave's framework.

**Why this is critical:**
- Commonweave's central value proposition is *curated alignment* — not a phone book. If you can't trust that an entry in the directory represents cooperative/mutual-aid/commons-based work, the directory is worse than useless: it's actively misleading.
- The frameworks' own ATTACK-VECTORS.md already identifies this as **AV-INT-4 (Sloppy Data Accumulation)** with the exact warning: "Volume becomes the metric. Records get added without verification. The directory inflates and trustworthiness collapses."
- FALSIFIERS.md has **F-PROJ-2** which will directly test whether the directory over-relies on formal registries.
- The India plan's own Section 7 ("Alignment Filter Calibration") says "this is a strategic task that depends heavily on the nature of the data discovered" — but then lists ZERO filter criteria. The Global South plan mentions alignment filters only in passing (e.g., "prioritize based on official cooperative type").

**Specific failure modes by source:**

| Proposed Source | Alignment Risk | Why |
|---|---|---|
| NGO Darpan (India) | **EXTREME** | 200K+ registered entities. Government welfare delivery, religious orgs, professional associations, corporate CSR fronts all register here. Maybe 5-10% are cooperative/mutual-aid aligned. |
| NABARD PACS (India) | **HIGH** | 100K+ Primary Agricultural Credit Societies. Most are credit-only, little democratic governance in practice, many are paper entities. |
| Kemenkop UKM (Indonesia) | **EXTREME** | 100K+ registered koperasi. Most are savings/trading groups, not cooperatives with democratic governance. Many are dormant. |
| KOOPBİS (Turkey) | **MEDIUM** | Government registry. Housing and agricultural co-ops dominate; worker/consumer co-ops need filtering. |
| BRAC/Grameen networks | **HIGH** | These are massive NGOs facilitating community groups. Individual groups lack legal identity. Data is aggregated, not listable. |
| China Wikidata | **CRITICAL** | In China, the state defines what counts as a cooperative. Most "合作社" are state-organized, not autonomous. |

**What would actually happen at scale:** An engineer runs `ingest_india.py` against NGO Darpan, pulls 50,000 rows, applies a naive keyword filter ("cooperative" OR "mutual" OR "community"), and 15,000 records land in the directory. Then 5,000 are actually government welfare distribution points, 3,000 are dormant NGOs that haven't filed in 5 years, 2,000 are religious trusts, 500 are corporate CSR fronts — and nobody checks because "we don't have the bandwidth to review 50,000 records." The directory's alignment signal is permanently degraded.

---

### 🔴 CRITICAL-2: No Pipeline Architecture Exists for These Sources

**The risk:** The plans list ~40 proposed data sources across 6 regions. Current ingest pipeline handles exactly 4 source types: GlobalGiving (API), OpenCorporates (API), Wikidata (SPARQL), and ICA Co-ops (HTML scrape). None of the proposed sources (NGO Darpan, SEPS Ecuador, Kemenkop UKM, RCS state registries, OSM Overpass, ODCO Morocco, INAES Argentina, CDA Philippines, etc.) have working scrapers.

**Why this is critical:**
- The "Pipeline Architecture Plan" — the third document the expansion depends on — DOES NOT EXIST. The team was asked to build it, and it was never created.
- Building a single robust ingest module for a government registry (with ToS compliance, rate limiting, error handling, dedup, alignment filtering) takes days to weeks of engineering work.
- 40 new sources × conservative 3 days each = 120 days of engineering work, assuming clean data access. Many of these sources won't have APIs, won't allow bulk export, or will require per-entity lookup.
- The Global South plan acknowledges this implicitly: its "Next Steps" section says to assign a researcher to a "1-2 week time-boxed discovery sprint" to VERIFY the URLs first. That hasn't been done. We're planning implementation before discovery.

**Specific technical blockers:**
- **NGO Darpan**: Research required on API/bulk export existence. Indian government portals are notorious for CAPTCHAs, session tokens, and anti-scraping measures.
- **SEPS Ecuador**: The plan says "PUBLIC API EXISTS" but the agent couldn't verify this. If true, this is the best lead — but it's unconfirmed.
- **China sources**: The plan correctly says "direct scraping of Chinese government sites is not advised" — but then provides no alternative data path.
- **Nepal CFUGs**: 14,000 Community Forestry User Groups. Almost certainly not available as structured data. Likely PDFs in Nepali.
- **OSM Overpass**: Powerful but requires per-city bounding-box queries. Returns points of interest tagged `community_centre` or `social_facility` — these could be anything from a mutual aid hub to a wedding venue.

---

### 🔴 CRITICAL-3: State Capture and Surveillance Risk (China, Ethiopia, MENA)

**The risk:** Ingesting organizations from state-controlled registries in authoritarian or semi-authoritarian contexts could:
1. Populate the directory with state-controlled entities that masquerade as cooperatives
2. Expose genuinely independent organizing to government surveillance
3. Create a false impression of civil society pluralism in countries where none exists

**Why this is critical:**
- Commonweave's ATTACK-VECTORS.md **AV-EXT-2** explicitly covers state surveillance risk: "A state actor scrapes the directory to identify and target organizers." The countermeasures listed (no street-level addresses, `legibility=unknown` for sensitive groups, country-level exclusion lists) are designed for EXISTING entries — not for a mass ingest that would ADD to the surveillance surface.
- China: Most entities labeled "合作社" (cooperative) on Wikidata are state-organized agricultural cooperatives that function as government extension arms, not autonomous democratic organizations. Including them as "cooperatives" is factually misleading.
- Ethiopia: The government's cooperative promotion policy (Proclamation No. 985/2016) was designed to extend state control over agricultural producers, not to foster autonomous cooperation. During the Tigray conflict (2020-2022), many cooperative structures were used for mobilization, not mutual aid.
- MENA: Morocco's ODCO is a legitimate cooperative registry, but the political context matters. Independent civil society organizations in the region face varying levels of surveillance and restriction. Adding Moroccan co-ops is probably fine; adding Syrian, Iranian, or Egyptian orgs requires extreme care.

**The Kudumbashree problem (illustrative):**
The India plan lists Kudumbashree (Kerala) as a target source. Kudumbashree IS a remarkable women's empowerment and poverty reduction program — 4.5 million women organized into neighborhood groups. It's arguably one of the most aligned state-sponsored programs in the world. But it IS state-sponsored — it was created by the Kerala State Poverty Eradication Mission, funded through the state budget, and operates within the panchayat raj system.

If Kudumbashree qualifies, where's the line? Does BRAC qualify? Does a Chinese government-organized agricultural cooperative qualify? Does a Turkish state housing cooperative qualify? The framework needs an explicit test for state-affiliated organizations, and the plans provide none.

**Recommendation:** Adopt the three-part test from the task spec:
1. **Is there genuine democratic governance?** (members elect leadership; leadership is accountable)
2. **Is membership voluntary?** (not mandated by the state; exit is possible without penalty)
3. **Is the org independent from state control?** (makes its own decisions; state does not appoint leadership or dictate strategy)

A "no" on any of the three = does not qualify as aligned, regardless of what the registry says.

---

### 🔴 CRITICAL-4: The WiserEarth Lesson Has Not Been Internalized

**The risk:** The expansion plan risks repeating WiserEarth's core failure mode — scale without sustainability, breadth without depth, quantity without verified quality.

**Why this is critical:**
- Commonweave's own documentation cites WiserEarth as a cautionary tale: "depended on one org's philanthropy AND because it tried to be everything to everyone."
- The project currently has ~154K orgs, zero dedicated paid staff, and a founder bottleneck (ATTACK-VECTORS.md AV-INT-1). Adding 50,000+ Global South orgs with no proportional increase in verification capacity is exactly the scale-without-quality pattern.
- The current verification infrastructure is: one curator agent (daily cron) that does basic quarantine + taxonomy fix + 50 geocodes/day. That's adequate for incremental growth. It is not adequate for a 30-50% directory size increase.
- Commonweave hasn't yet solved its existing data quality problems: F-PROJ-1 (edges may be keyword artifacts), F-PROJ-2 (informal groups systematically missing), F-PROJ-3 (alignment scoring potentially unreliable). Adding 50,000 new rows before fixing these foundational issues is building on sand.

**The right sequence is:**
1. Fix existing data quality (alignment scoring, edge provenance, informal/hybrid representation)
2. Build verification infrastructure that scales (automated alignment classification, confidence scoring, periodic sampling)
3. THEN expand coverage — starting with structurally clean sources (Tier 1), moving to filtered sources (Tier 2), and doing manual spot-checks for mixed sources (Tier 3)

---

## Part 2: Medium Risks (Should Address Before Shipping)

### 🟡 MEDIUM-1: Cultural Misrepresentation and Western-Label Imperialism

**The risk:** The expansion plan maps Western concepts ("cooperative," "mutual aid," "solidarity economy") onto Indigenous and customary practices that operate outside these frameworks. The risk is both false positives (labeling the wrong thing) and false negatives (missing the real thing because it doesn't use our labels).

**Specific examples from the plans:**
- **Gotong-royong** (Indonesia): The plan lists this as a "key search term." Gotong-royong is not an organizational form — it's a cultural value of mutual assistance and community cooperation. Searching for "gotong-royong" won't find organizations; it'll find articles about Indonesian culture.
- **Tontine** (West Africa) and **Chama** (East Africa): The plan lists these as search terms. These are rotating savings groups — informal, unregistered, trust-based. They are highly aligned with mutual aid principles but finding them systematically from a web search is nearly impossible. They don't have websites, don't appear in registries, and are deliberately informal.
- **Ubuntu** (Southern Africa): Not mentioned in the plan, but the same category. Ubuntu is a philosophy, not an org type. Searching for it will return think-pieces, not organizations.
- **Bayanihan** (Philippines): Listed as "community spirit." Same problem — it's a cultural value, not a search key for finding organizations.

**The deeper problem:** The entire pipeline is built to find *registered, named, website-having, English-or-searchable-language organizations*. Informal customary practices (ayni in the Andes, iqqub in Ethiopia, susu in West Africa/Caribbean) are structurally invisible to this pipeline. So the expansion will find:
- Every registered SACCO in Kenya (formal, searchable) ✓
- Exactly zero chamas in Kenya (informal, not searchable) ✗

This reinforces the existing registry bias that FALSIFIERS.md F-PROJ-2 already warns about: "If formal-registry records still account for >75% of high-alignment entries, the directory has not corrected for its origin bias."

**What the plan should include:**
- A strategy for *non-registry* sources: mutual-aid network lists, community-mapping projects, Indigenous-community directories (where consent-appropriate)
- A field for "matches customary practice X" (e.g., `customary_form: tontine, chama, ayni`)
- Acknowledgment that some organizational forms will remain invisible to the directory and that this is an explicit limitation, not an accident

---

### 🟡 MEDIUM-2: FCRA and Political Sensitivity in India

**The risk:** India's Foreign Contribution Regulation Act (FCRA) has been used to restrict, surveil, and revoke the licenses of civil society organizations — particularly those working on environmental justice, land rights, labor organizing, and minority rights. The India plan mentions ZERO consideration of FCRA implications.

**Why this matters:**
- Adding an org to Commonweave could theoretically draw attention to it — from a FCRA compliance perspective, being listed in a "global directory" that's funded or maintained from outside India could be used as evidence of "foreign connection."
- Some orgs have had their FCRA licenses revoked or suspended (Amnesty International India, Greenpeace India, etc.). Listing them could be actively harmful or, at minimum, unwelcome.
- The ATTACK-VECTORS.md AV-EXT-2 safety rule says: "When in doubt: less detail, not more." The India plan should include a FCRA-aware ingestion policy.

**Recommendation:** Commonweave should not take a position on FCRA policy. But it should:
1. Flag FCRA-restricted orgs (factual metadata, not political commentary)
2. Default to `legibility=unknown` for orgs operating in politically sensitive sectors in India
3. Honor takedown requests from Indian orgs within 48 hours (per existing AV-EXT-2 countermeasure)
4. Consult with Indian civil society practitioners before bulk ingestion

---

### 🟡 MEDIUM-3: Dormant/Dissolved/Paper Entity Problem

**The risk:** Government cooperative registries are full of entities that exist on paper but not in practice:
- NGO Darpan includes orgs that registered then never filed a return (dormant since registration)
- NABARD PACS includes credit societies that haven't had active membership in years
- Kemenkop UKM includes koperasi that exist only to access government subsidies

**Why this matters:**
- A directory listing 5,000 active orgs and 10,000 paper entities is worse than a directory listing just the 5,000 active ones
- Researchers using the directory would waste time contacting dead orgs
- The map would show false density in areas where actual cooperative activity is thin

**The plan proposes no staleness checks.** No `last_active_date` field. No "check for recent annual report filing." No "verify website resolves and has been updated in the last 2 years."

**Recommendation:** Per source type, add:
- **Government registries**: Check for recent filing/return. If no filing in 3+ years, flag as `status: dormant_risk`
- **Wikidata**: Check for `dissolved, abolished or demolished date` property. Flag entries with no recent edits.
- **Web-scraped entries**: Verify website resolves. Check for copyright year or blog post dates.
- **Manual entries**: Must include `last_verified` date.

---

### 🟡 MEDIUM-4: Deduplication at Scale

**The risk:** Organizations appear in multiple registries. The same Kenyan SACCO could be in the national registry, ICA's directory, OpenStreetMap, and a USAID-funded database. At current scale, this is manageable. At 50,000+ new records with overlapping sources, dedup becomes a major data quality issue.

The current pipeline has basic dedup (matching on name + country), but cross-registry dedup is hard:
- Different names: "Kibera Women's SACCO" vs "Kibera Women Savings and Credit Cooperative Society"
- Different languages: "Coopérative Agricole de Marrakech" vs "Marrakech Agricultural Cooperative"
- Different registries with different IDs

**Recommendation:** The pipeline architecture plan (when it's written) must include:
1. A dedup strategy that runs BEFORE insertion, not after
2. Fuzzy name matching with configurable thresholds per language/region
3. A `duplicate_of` field linking merged entries
4. Source provenance that survives dedup (if org came from 3 sources, all 3 should be recorded)

---

### 🟡 MEDIUM-5: Agent Capability Gap

**The risk:** The agents tasked with building these plans cannot access the web. Both the India coverage agent and the Global South coverage agent reported that `web_search` and `web_fetch` tools failed. The India plan literally says "This plan could not be completed" because of this. The Global South plan was written "without web access" and all URLs require verification.

**Why this matters:**
- You can't build ingest modules for sources you can't verify exist
- You can't assess data access methods (API vs scrape vs manual) without visiting the sites
- You can't estimate scale (how many orgs? what's the data quality?) without seeing the data

**This is a meta-risk about the planning process itself.** If the agents can't do web research, the plans should be built by agents that CAN, or by a human doing the discovery sprint first. Pushing forward with unverified plans from web-disabled agents guarantees rework.

---

## Part 3: Low Risks / Watch List

### 🟢 LOW-1: Wikidata SPARQL Timeouts
The Global South plan mentions Wikidata but doesn't note that SPARQL queries with many results or complex joins can hit the 60-second timeout. This is a known limitation but easily mitigated with pagination and query splitting. Low risk because the current Wikidata ingest already handles this.

### 🟢 LOW-2: Wikipedia Category Scraping ToS
The plan mentions using Wikipedia categories but doesn't address WP's bot policy or usage terms. Low risk if using the Wikimedia API with proper User-Agent and rate limiting — but should be documented.

### 🟢 LOW-3: Right-to-Left Text Handling
The Global South plan notes that Arabic/Persian text handling is a "technical hurdle." Low risk — this is a solved problem in modern tooling. But worth confirming the DB schema handles Arabic text properly (SQLite with UTF-8 does, so this should work).

### 🟢 LOW-4: Regional Coverage Imbalance
The plan proposes ingesting across 6 regions simultaneously. The risk is that Latin America (where data is most accessible and alignment is highest) gets deprioritized in favor of harder regions. The plan itself correctly identifies Latin America as the top priority — maintain that.

---

## Part 4: Source Trust Tier Classification

Based on the sources proposed across both plans:

### Tier 1 — Structurally Aligned (Everything Qualifies)
These sources are either:
- Definitionally aligned (every entry is a cooperative/mutual-aid org by the source's own definition)
- Or limited to organizations that already passed an alignment gate

| Source | Region | Why Tier 1 | Notes |
|---|---|---|---|
| SEPS Ecuador (Economía Popular y Solidaria) | Latin America | The EPS legal framework defines solidarity-economy orgs. Everything in this registry is, by law, part of the solidarity economy. | **Highest priority.** Public API claimed but unverified. Verify immediately. |
| INAES Argentina (filtered to worker/community co-ops) | Latin America | Worker-recovered enterprises (ERTs) and community co-ops are structurally aligned. | Filter required: exclude conventional agricultural/financial co-ops that don't fit framework. |
| RIPESS member networks | Global | RIPESS members are explicitly solidarity-economy actors. | Federation-level only; need to access individual member lists. |
| Ejidos (Mexico, RAN registry) | Latin America | Ejidos are a form of communal land tenure — structurally aligned with land/housing commons. | ~32,000 ejidos. Need to verify which are active. |
| Kudumbashree (Kerala) | India | 4.5M women in neighborhood groups. Passes the 3-part test (democratic governance ✓, voluntary ✓, state-funded but not state-controlled in operations ✓). | Model it as `legibility: hybrid` — state-adjacent but democratic. |
| SASRA-regulated SACCOs (Kenya) | Africa | By definition, SACCOs are member-owned financial cooperatives. | Filter: non-financial co-ops from the same registry may need Tier 2 classification. |

### Tier 2 — Requires Keyword/Type Filter
These sources contain mostly relevant orgs but include noise that must be filtered:

| Source | Region | Filter Strategy | Risk of Noise |
|---|---|---|---|
| ODCO Morocco (coop directory) | MENA | Filter by coop type: prioritize worker, housing, consumer. Exclude large agricultural marketing co-ops unless they demonstrate democratic governance. | Medium — ~70% agricultural co-ops, some may be aligned |
| CDA Philippines (Master List of Cooperatives) | SE Asia | Filter by type: worker, community-based, consumer. Exclude purely financial co-ops without social mission. | Medium |
| KOOPBİS Turkey | MENA/Central Asia | Filter by sector: housing, consumer, worker. Exclude agricultural sales co-ops. | Medium |
| Nepal CFUGs | South Asia | All CFUGs are community-managed forests — structurally aligned. The issue is data access, not alignment. | Low (alignment risk). High (data access risk). |
| NCUI/IFFCO/NAFED networks (India) | India | These are federations of co-ops. Their member lists are the actual target. Filter by member co-op type. | Medium — large federations include many types of co-ops |
| OSM Overpass (global) | Global | Self-tagged. Filter by tag combination: `office=cooperative` is high-confidence. `social_facility=community_centre` is low-confidence without secondary signal. | High — `community_centre` could be anything |

### Tier 3 — Requires Manual Spot-Check Before Bulk Ingest
These sources contain mixed-entity types and will produce many false positives:

| Source | Region | Why Tier 3 | Recommended Check |
|---|---|---|---|
| NGO Darpan (India) | India | 200K+ entities of all types. Most are NOT cooperative/mutual-aid. | Spot-check 100 random entries. If <20% pass alignment, DO NOT bulk ingest — use targeted keyword search instead. |
| Kemenkop UKM (Indonesia) | SE Asia | 100K+ koperasi. Most are savings/trading groups, not democratic worker/consumer co-ops. | Spot-check 50 entries. Assess democratic governance indicators. |
| NABARD PACS (India) | India | 100K+ credit societies. Many are dormant or paper entities. | Spot-check with staleness filter. Cross-reference with active loan disbursement data. |
| BRAC/Grameen networks (Bangladesh) | South Asia | Individual community groups lack legal identity and public listings. Data exists in internal reports, not public registries. | Do not attempt ingest without explicit partnership. Otherwise, list BRAC/Grameen as umbrella orgs only. |
| China Wikidata entries | East Asia | "Cooperatives" in China are state-organized. Wikidata labels don't capture this distinction. | Every entry needs the 3-part test applied manually. If resources don't exist for this, skip China entirely. |
| Corporate Affairs Commission Nigeria | Africa | General business registry, not cooperative-specific. Co-ops are a small subset. | Test whether cooperative type is filterable in the registry. If not, skip. |
| Ethiopia government co-op registry | Africa | High state capture risk. During 2020-2022 Tigray conflict, co-op structures were used for mobilization. | Do not ingest without Ethiopian civil society consultation. |

### Sources That Should Be SKIPPED Until Further Research

| Source | Reason |
|---|---|
| Any Chinese government registry | State capture risk, no independent verification possible |
| SFAC FPOs (India) | Farmer Producer Organizations are for-profit companies, not cooperatives. The "Farmer Producer Organization" legal form in India is a hybrid — some are genuinely farmer-owned, others are aggregator fronts. |
| Ethiopian government cooperative database | State capture + conflict context risk |
| Global Giving (for this expansion) | Already covered by existing pipeline. The signal is mixed (general NGOs, not specifically cooperative). |

---

## Part 5: Recommended Safeguards

### Safeguard Set A: Alignment (Must Implement Before Any Bulk Ingest)

**A1. Source trust tier classification**
Implement the Tier 1/2/3 system above in code. Sources declared in `source_registry.json` must include `tier`, `alignment_check_required`, and `spot_check_sample_size` fields. The ingest pipeline rejects any source that lacks tier classification.

**A2. Automated alignment scoring for Tier 2/3 sources**
Before inserting Tier 2 or Tier 3 records, run them through an alignment classifier:
- **Positive signals**: democratic governance language, member ownership, community benefit, worker control, mutual aid, solidarity economy, commons management
- **Negative signals**: for-profit, corporate structure, government welfare delivery, religious worship, professional association, single-founder NGO without membership
- **Flag for review**: any record that passes on keyword match alone without positive structural signals

**A3. The three-part test for state-affiliated orgs**
Codify as a function: `passes_state_affiliation_test(org)` returns true only if all three conditions hold: (1) democratic governance, (2) voluntary membership, (3) independence from state control. Failures default to `tier: D` (candidate, not verified) or exclusion depending on context.

**A4. Staleness gates**
Each source type must have a `staleness_check` in its ingest configuration:
- Registry sources: check for recent filing/return within 3 years
- Wikidata: check for `dissolution_date` property
- Web sources: verify HTTP 200, check for recent update indicators
- Orgs failing staleness: insert as `status: dormant_risk`, not `active`

### Safeguard Set B: Safety (Per ATTACK-VECTORS.md)

**B1. Country risk tier classification**
Before ingesting in bulk, classify target countries by civil society operating environment:
- **Green** (safe to ingest): India, Indonesia, Philippines, Kenya, Morocco, Ecuador, Argentina, Mexico, Nepal, Bangladesh, South Korea, Japan, Thailand, Vietnam
- **Yellow** (ingest with elevated care, no street addresses, `legibility=unknown` for sensitive sectors): Turkey, Pakistan, Nigeria, Colombia, Peru, Bolivia, Sri Lanka, Tanzania, Uganda
- **Red** (do not ingest without explicit org consent): China, Ethiopia (current context), Myanmar, Egypt, Iran

**B2. FCRA flag for Indian orgs**
Add a `regulatory_note` field to the schema. For Indian orgs, check FCRA registration status from the FCRA portal and flag if restricted/suspended. This is factual metadata, not political commentary. Use the exact language: "FCRA registration: [active/restricted/suspended/unknown] as of [date]."

**B3. Safe defaults for informal/customary groups**
When adding orgs that match customary forms (chama, tontine, ayni, gotong-royong, ejido, etc.):
- `legibility: informal` (not `unknown` — be explicit)
- No street addresses
- No individual contact names
- Note in `risk_context`: the customary form type and why it was included

### Safeguard Set C: Data Quality (Per AV-INT-4)

**C1. Pre-insertion dedup**
Run fuzzy dedup against existing directory BEFORE insertion, not after. Minimum: Levenshtein distance on name + exact country match. Flag near-duplicates for review.

**C2. Source provenance requirements**
Every ingested record must have:
- `source` (e.g., `ngodarpan`, `seps_ec`, `odco_ma`)
- `source_file` (URL or file path of the raw source data, archived in `data/sources/`)
- `ingest_date`
- `ingest_script` (which script produced this row)

No `source = 'unknown'` records from any batch ingest. Ever.

**C3. Batch size limits**
No single ingest run should insert more than 1,000 new records without a human review gate. The process:
1. Ingest 200 records
2. Human spot-checks 20 (10% sample) for alignment
3. If >80% pass, continue ingest
4. If <80% pass, adjust filters and retry
5. Repeat every 1,000 records

This forces alignment calibration to happen DURING ingest, not after.

### Safeguard Set D: Process

**D1. Discovery before implementation**
Complete the "1-2 week time-boxed discovery sprint" proposed in the Global South plan BEFORE writing any new ingest scripts. Verify:
- Does the data source actually exist at the listed URL?
- Is data accessible (API, CSV export, searchable database, or requires scraping)?
- What's the approximate scale (hundreds, thousands, tens of thousands)?
- What does a sample entry look like (fields, quality, language)?
- Any ToS restrictions on bulk use?

**D2. Pilot with Latin America first**
The Global South plan correctly identifies Latin America as the highest-ROI region (accessible data, high alignment, SEPS API). Start there. Ship one working ingest module for SEPS Ecuador BEFORE attempting any other region. This proves the pipeline architecture works and surfaces the real engineering challenges before scaling to harder sources.

**D3. Pipeline Architecture Plan required**
The missing Pipeline Architecture Plan must be written before any expansion ingest scripts are developed. It should specify:
- Common ingest interface (all scrapers output same schema)
- Alignment filter framework (pluggable per source)
- Dedup strategy
- Error handling and retry logic
- Rate limiting and ToS compliance library
- Monitoring (ingest logs, coverage reports, alignment dashboards)

**D4. Cap the expansion until verification infrastructure catches up**
Current verification infrastructure: curator.js (quarantine + taxonomy fix + 50 geocodes/day). This can handle ~154K records at current growth rate. Proposed expansion would add 20-50K records rapidly. Either:
- Upgrade curator capacity proportionally (more geocodes, more taxonomy fixes, alignment spot-checks), OR
- Cap expansion rate to match verification rate (e.g., max 500 new Global South records/week)

---

## Part 6: Overall Verdict

### Is This Expansion Plan Sound?

**No, in its current state.**

The plans are more gaps than plans. The India plan is an empty template. The Global South plan was written without web access and needs complete verification. The Pipeline Architecture Plan doesn't exist.

However, the DIRECTION is correct. Commonweave's 91.8% concentration in four Western countries (BR/AU/US/UK) is a genuine problem. The 81 Indian orgs and 987 Global South total is a genuine gap. The framework, community, and spirit of the project are solid foundations. The expansion SHOULD happen — just not like this, not yet.

### Minimum Viable Safeguard Set

If I had to ship tomorrow, here's what I'd consider the absolute floor:

1. ✅ **Fix the agent web access problem** — can't build plans without research
2. ✅ **Write the Pipeline Architecture Plan** — it's a dependency for everything else
3. ✅ **Complete the discovery sprint** — verify the top 3 sources per region
4. ✅ **Implement Tier 1/2/3 source classification in ingest config**
5. ✅ **Code the 3-part state-affiliation test**
6. ✅ **Pilot SEPS Ecuador first** — prove the pipeline works on the easiest, highest-ROI source
7. ✅ **Cap batch size at 200 with 10% human spot-check before continuing**
8. ✅ **Add `regulatory_note` field to schema** (for FCRA and similar)

### What Good Looks Like (After Safeguards)

A responsible expansion would look like:
- **Month 1**: Discovery sprint + pipeline architecture plan + SEPS Ecuador pilot (est. 2,000-5,000 tier 1 orgs)
- **Month 2**: INAES Argentina + ODCO Morocco + OSM Overpass pilot cities (est. 5,000-10,000 tier 1-2 orgs)
- **Month 3**: CDA Philippines + Nepal CFUGs (via partner org) + targeted India Wikidata SPARQL (est. 5,000-10,000 tier 1-2 orgs)
- **Ongoing**: Alignment audits, dedup, staleness sweeps, curator capacity upgrades

That's ~15,000-25,000 verified, aligned Global South orgs in 3 months — not 50,000+ unverified ones.

### What Failure Looks Like (Without Safeguards)

A developer writes a scraper for NGO Darpan + Kemenkop UKM over a weekend. It pulls 80,000 records. A naive keyword filter passes 20,000. They land in the directory. Nobody reviews them because "it's too many to check." Six months later, researchers report that Commonweave lists government welfare offices as "mutual aid networks" and corporate CSR fronts as "cooperatives." The alignment signal is permanently degraded. A data journalist writes an exposé. The project loses credibility it can't get back.

**This is not a hypothetical.** It's the exact failure mode that all four critical risks above describe. AV-INT-4. F-PROJ-2. The WiserEarth lesson. The ATTACK-VECTORS file that Commonweave itself wrote to prevent exactly this.

---

*Addendum: This critique should itself be critiqued — run it through the V4 Critique Gate before finalizing.*
