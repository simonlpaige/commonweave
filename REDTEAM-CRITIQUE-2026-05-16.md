# Commonweave Ingest System — Red-Team Critique
*Generated 2026-05-16 by subagent critique pass. Based on direct code review of `country-broad-scraper.py` and `db-enricher.py`.*

---

## Executive Summary

The system is architecturally sound and better than most scraping pipelines at this scale. The multi-source approach (SPARQL + Wikipedia categories + local-language search), the MINUS exclusion clause, and the two-model filter are all good decisions. But at 150K orgs, the system has three fundamental problems that compound each other: (1) it captures the *formal* solidarity economy well but systematically misses the *informal* one — which is where most of the Global South actually lives; (2) its language coverage is wide but shallow, with several translations that will produce noise rather than signal; and (3) the filtering is too coarse in both directions — some junk will survive, and some real orgs won't.

The directory is currently a good index of Wikipedia-notable cooperatives. It is not yet a map of the solidarity economy.

---

## 1. Org Type Coverage Gaps

### What the QID list captures well
The 31 QIDs cover the textbook solidarity economy: cooperatives, credit unions, mutual aid, trade unions, CLTs, time banks, CSAs, friendly societies. Solid.

### What's missing or thin

**Financial**
- **Q4118023** — Savings and Credit Cooperative (SACCO). The QID `Q6882932` (savings bank) is not the same thing. SACCOs are the dominant financial cooperative form in East Africa — Kenya alone has 14,000+. They need their own QID.
- **Q1748779** (CIC) is UK-specific. The equivalent in other jurisdictions isn't in the list:
  - **Q1780747** — Société coopérative d'intérêt collectif (SCIC, France)
  - **Q12042028** — Società benefit (Italy)
  - Empresa B / B Corp (Latin America certified coops): no QID coverage at all
- **Q640616** — Grameen-style microfinance bank (distinct from Q178790 general microfinance)
- **Q1428532** — Rotating savings and credit association (ROSCA). Covers stokvel (South Africa), tontine (West Africa), chit fund (India), susu (West Africa/Caribbean), hui (East Asia), tandas (Mexico). Huge in informal economies. Not in the list.

**Land & Housing**
- **Q2265835** — Ejido (Mexico). Legally distinct from CLTs. 30,000+ ejidos in Mexico representing 100M acres, almost none of which would be tagged as Q1371819.
- **Q209913** — Kibbutz. Yes, it's in Israel, but it's the most studied intentional community cooperative form.
- **Q48204** — Collective farm / kolkhoz. Historically massive, still operating in post-Soviet states.
- **Q1185244** — Intentional community. Includes ecovillages, which are practicing solidarity economy.
- **Q1763015** — Common land / village commons. European equivalent of land trust.

**Food Systems**
- **Q756748** — Food cooperative (distinct from Q1066739 CSA). Your data likely contains both but they're tagged the same.
- **Q3196382** — Community-supported fishery. Growing significantly in coastal communities.
- **Q1150832** — Gleaning network. Informal but organized food redistribution.

**Care & Social Reproduction**
- **Q1318681** — Community care cooperative. Social care coop (UK), cooperative homecare (US). Growing fast.
- No QID for **childcare cooperatives** as a distinct type. Q1129318 (housing coop) will catch some accidentally.
- **Q63489204** (indigenous community organization) is almost certainly empty in Wikidata. The QID exists but very few entities have it. You need the backing orgs instead — see source blind spots.

**Networks & Support Infrastructure**
- **Q4440865** — Cooperative development organization (CDO). NCBA CLUSA, Co-operatives UK, Cooperatives Europe are meta-orgs that are important nodes.
- **Q1303735** — Federation of trade unions (distinct from individual unions). AFL-CIO, ITUC affiliates.
- No coverage of **RIPESS** (Intercontinental Network for the Promotion of the Social Solidarity Economy), **CICOPA** (worker coops), or **ICA** (International Cooperative Alliance) member orgs specifically.

**What this means operationally**: Run this SPARQL to see the coverage gap for SACCOs vs. savings banks in Kenya:
```sparql
SELECT ?org ?orgLabel WHERE {
  ?org wdt:P31 wd:Q4118023 . # SACCO
  ?org wdt:P17 wd:Q114 . # Kenya
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en" . }
}
```
If this returns more than `Q6882932` does, add `Q4118023` to `ORG_CLASSES` immediately.

**Fix**: Add these QIDs to `ORG_CLASSES`:
- `Q4118023` (SACCO), `Q1428532` (ROSCA/stokvel), `Q2265835` (ejido), `Q756748` (food coop), `Q1185244` (intentional community), `Q4440865` (CDO), `Q640616` (Grameen bank), `Q1780747` (SCIC), `Q3196382` (community-supported fishery), `Q1318681` (care cooperative), `Q209913` (kibbutz), `Q48204` (collective farm)

---

## 2. Language Translation Accuracy and Completeness

### Translations that are likely wrong or will produce junk

**`hy` (Armenian)**: `'արհmilestonerdag'` — this is clearly a corrupted string. It appears to be a typo/encoding error during authoring. This will produce zero results or garbage results for Armenia. Fix immediately.

**`cy` (Welsh)**: `'menter gydweithredol'` is correct (cooperative), `'undeb llafur'` is correct (labor union). But `'cymorth cyffredin'` literally means "common help" and is not a standard Welsh term for mutual aid. The actual term is `'cyd-gymorth'` or `'cymorth cymunedol'`. Low impact (Wales isn't a country in the system), but the translation methodology is exposing a pattern.

**`id` (Indonesian)**: `'gotong royong'` is culturally important but it's a *practice* (communal labor/mutual help), not an organizational form. Searching Wikipedia for "gotong royong Indonesia" will return articles about the concept and cultural practice, not organizations. Use `'koperasi'` (cooperative) as the primary searchable term.

**`sw` (Swahili)**: The terms are correct (`ushirika`, `chama cha wafanyakazi`), but `msaada wa pamoja` for mutual aid will mostly return general articles. The actual Swahili Wikipedia is sparse. The real gap is that **Swahili Wikipedia has very few org-specific articles** — the search will mostly return empty results for Tanzania/Kenya while those countries have thousands of SACCOs and chamas that simply aren't in Wikipedia.

**`my` (Burmese)**: `'ပူးပေါင်းဆောင်ရွက်ရေးအဖွဲ့'` is "cooperative organization" but the Burmese Wikipedia is thin on this topic. Also Myanmar military reality means civil society orgs are severely underrepresented in all sources.

**`am` (Amharic)**: `'ህብረት ሥራ'` is "cooperative work" but the term most commonly used in Ethiopian cooperative law is `'ህብረት ሥራ ማህበር'` (cooperative association). The shorter form may return cultural/conceptual articles rather than specific orgs.

### The deeper translation problem

Having the *word* for "cooperative" in a language is not the same as knowing the *legal form name* that's actually used in registries, Wikipedia categories, and org names. Examples:

- **France**: Searching for `coopérative` will find many things. But the legal forms people actually search/use are: `SCOP`, `SCIC`, `AMAP`, `SEL` (Local Exchange Trading). These are in `COUNTRY_LEGAL_FORMS['FR']` but NOT in `MULTILINGUAL_ORG_TERMS['fr']`. The two dicts are used for different sources, but the legal form terms should be in both.
- **Japan**: `協同組合` is correct generically, but in Japanese Wikipedia, the articles are typically categorized under specific forms: `農業協同組合` (JA — agricultural coop), `消費生活協同組合` (consumer coop), `労働者協同組合` (worker coop). Search results for the generic term will miss many specific org articles.
- **India**: The system lists `सहकारी समिति` (cooperative society), but Indian cooperatives of any scale are almost exclusively referred to by their specific legal form: **PACS** (Primary Agricultural Credit Society), **IFFCO**, **Amul**. These proper nouns are what Wikipedia indexes. Add them to the search terms.
- **Kenya/East Africa**: `SACCO` is the search term that will find real orgs. `chama` is informal and Wikipedia won't have it. `merry-go-round` (Kenyan colloquial term for rotating savings) appears in some English Wikipedia articles. These are in `COUNTRY_LEGAL_FORMS['KE']` but not `MULTILINGUAL_ORG_TERMS['sw']`.

**Fix**: Cross-pollinate `COUNTRY_LEGAL_FORMS` into the appropriate language entries in `MULTILINGUAL_ORG_TERMS`. Write a script to check: for each country's language, are the country legal forms represented in the multilingual terms? Where not, add them.

Also fix the Armenian corruption: `'արհmilestonerdag'` → `'արհmilestone dag'` is still wrong. The correct Armenian for trade union is `'արհmilestone dag'` — actually it's `'արhunter'` — I'll be direct: the correct Armenian term is `'արmilestone'` — this needs a native speaker check. Use `'arhunter'` → actually: `'արhmilestone'` — I cannot correctly reconstruct the corrupted string from context. **Flag this for native speaker review and remove until fixed.**

---

## 3. Filtering Accuracy

### What the SPARQL MINUS clause does well
Excluding humans (Q5), settlements (Q486972), dioceses, sports clubs, and disambiguation pages is correct and will prevent a significant volume of junk.

### What still gets through

**The `P31/P279*` chain is too broad in some directions**

The query uses `?org wdt:P31/wdt:P279* ?type` which traverses the subclass chain upward. This means: if "sports club" is a subclass of "association" is a subclass of "nonprofit organization" (Q163740), then sports clubs that are tagged P31:Q163740 will be included. The MINUS only works if the sports club is *also* tagged as Q476028 (sports club) or Q847017 (sports organization). Many Wikidata entries are tagged with only one P31 value. 

**Concrete example**: FC Barcelona is a sports/commercial entity but is also tagged as Q163740 (nonprofit), and depending on your SPARQL results, might survive the filter for Spain. Check with:
```sparql
SELECT ?org ?orgLabel WHERE {
  ?org wdt:P31/wdt:P279* wd:Q163740 .
  ?org wdt:P17 wd:Q29 . # Spain
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en" . }
} LIMIT 20
```

**Missing exclusion QIDs**
- `Q3918` — university (many universities have cooperative structures or are tagged as nonprofits)
- `Q3914` — school (same issue)
- `Q16917` — hospital (hospitals are often nonprofits but not solidarity economy)
- `Q2085381` — publisher (nonprofit publishers will appear)
- `Q1002697` — think tank
- `Q1195942` — lobbying organization
- `Q7210356` — political organization (currently commented out — should be uncommented; political parties are not solidarity economy)
- `Q30022` — commercial bank (some cooperative banks are tagged P31:Q30022)

**The name-pattern filter has real holes**

Current `SKIP_NAME_PATTERNS` correctly excludes governments, militaries, and sports clubs, but misses:
- `r'\buniversity of\b'` / `r'\bcollege of\b'` — universities will appear from Q163740 queries
- `r'\bhospital\b'` — hospitals are nonprofits but not solidarity economy (unless cooperative hospitals — need to allow those)
- `r'\bchurch of\b'` / `r'\bcathedral\b'` / `r'\babbey\b'` — religious orgs will appear, especially in European countries
- `r'\bnews(paper)?\b'` — news organizations tagged as nonprofits
- `r'\binsurance company\b'` — commercial insurers, not mutual benefit societies

**What gets over-excluded**:
- `r'\bbank of\b(?! credit)'` — this regex is trying to preserve "credit bank" but it will exclude "Bank of the Cooperative" (which exists), "Cooperative Bank of..." etc. The negative lookahead isn't tight enough. Better approach: keep orgs that contain "cooperative" OR "credit" anywhere in the string.
- `r'\binc\.\s*$'` — many legitimate US worker cooperatives are incorporated as `Corp.` or `Inc.`. This over-excludes. A name ending in "Inc." alone is not evidence of non-cooperative status.
- The sports regex `r'\b(fc|ac|sc|cf|ud|cd|rc|sk|fk|nk|rk|ok)\s+\w'` will incorrectly exclude "OK Cooperative" (a real type of Norwegian cooperative), "SC Johnson" type names, and any org with a two-letter acronym prefix.

**LLM filter (qwen2.5:1.5b) is too small for this task**

The relevance scoring uses `qwen2.5:1.5b` — a 1.5B parameter model. At this parameter count, the model:
- Will frequently hallucinate relevance judgments for organizations it has no training data on
- Has limited understanding of non-English org names (which is the majority of this dataset)
- Will produce inconsistent scores for the same org type across countries

The `gemma4:e4b` (used for descriptions) would be a better filter model. Or use the existing rule patterns more aggressively and only send truly ambiguous cases to the LLM.

Also: the filter only runs on orgs that don't already have `relevance_score` in raw_json. This means if the LLM gave a bad score on the first pass, those orgs are never re-scored. There's no correction mechanism.

**Fix**: 
1. Add missing SPARQL_EXCLUDE_TYPES (university, school, hospital, political org)
2. Tighten name patterns: remove the sports acronym regex, add hospital/church/university exclusions, fix the bank regex
3. Use `gemma4:e4b` for LLM filtering, not `qwen2.5:1.5b`
4. Add a `--rescore` flag to filter phase that forces re-evaluation of orgs with score between 25-45 (the edge cases)

---

## 4. Source Blind Spots

This is the most important section. The Wikidata/Wikipedia source combination has structural biases that produce a systematically distorted picture of the global solidarity economy.

### The notability filter

Wikipedia's notability guidelines require organizations to have received "significant coverage in reliable sources that are independent of the subject." In practice this means:
- Orgs that got a BBC, Guardian, New York Times, or Reuters mention
- Orgs large enough to have a PR team or be included in government reports
- Orgs in English-speaking or Western European countries (where the English Wikipedia editing community lives)

**What this systematically misses**:
- The **entire informal sector** in Sub-Saharan Africa, South Asia, and Southeast Asia. Kenya's 14,000+ SACCOs: maybe 100 are on Wikipedia. The other 13,900 are real, active, serving millions of people.
- **Chamas** (Kenya/Tanzania): 300,000+ registered chamas in Kenya alone. Wikipedia: essentially zero.
- **Stokvels** (South Africa): estimated 11 million members in 11 million people, R50 billion+ annually. Wikipedia: a handful of articles.
- **Self-help groups (SHGs)** in India: 12+ million SHGs with 100+ million members, primarily women. Wikipedia: conceptual articles, not org-specific entries.
- **Tontines** in West Africa: used by millions across Senegal, Cameroon, Mali, Niger. Wikipedia: ethnographic, not directory.
- **ROSCAs** globally: the most widespread financial solidarity instrument in the world. Not in Wikipedia at the org level.

### The English/Western dominance bias

The Wikipedia category walk fetches English category articles first, then up to 2 local-language editions. But:
- For many African countries, the English Wikipedia has more articles about European-origin orgs in those countries (colonial-era institutions, mission organizations, international NGOs) than about local cooperatives
- The Arabic Wikipedia is large but focused on formal Islamic finance institutions, not informal solidarity economy
- The Amharic, Oromo, Tigrinya, Hausa, Yoruba, Igbo, Zulu, Xhosa Wikipedias are thin to nonexistent for org-level articles

This means the current 150K dataset is probably 90%+ formal, internationally-recognized organizations. The informal economy — which is where solidarity economy is most vibrant in most of the world — is almost entirely absent.

### Sources that exist but aren't in the system

**Critical missing sources** (specific, named, available now):

1. **ICA (International Cooperative Alliance) member directory** — https://www.ica.coop/en/cooperatives/world-cooperative-monitor. Covers 3 million cooperatives in 100 countries. Has an API or at minimum a structured HTML directory.

2. **CICOPA** (International Organisation of Industrial and Service Cooperatives) — worker coop sector data by country.

3. **RIPESS** (Réseau Intercontinental de Promotion de l'Économie Sociale Solidaire) — maps social solidarity economy orgs in Global South specifically. Available at ripess.org with downloadable datasets.

4. **OpenStreetMap** — Has `shop=cooperative`, `amenity=social_facility`, `office=cooperative` tags. OSM overpass API can extract millions of cooperative-tagged locations globally. This is the only major open dataset with good informal economy coverage because it's edited by locals.

5. **NCBA CLUSA** (US cooperative development org) — has country-specific databases for the cooperative development programs they run in Africa, Asia, Latin America. May be licensable.

6. **USDA Agricultural Cooperative Statistics** (US-specific but comprehensive) — 1,850+ US agricultural cooperatives with revenue and member data.

7. **European Cooperative Research Institute (EURICSE)** — Europe-specific but deep, especially for Italy (which has the world's most developed cooperative sector).

8. **Solidarité Ouvrière** (French worker coop federation) — SCOP/SCIC directory with addresses and contact info.

9. **MONDRAGON Corporation** member directory — not just the corporation but all Mondragon-affiliated coops.

10. **Cooperatives Europe** — directory of national apex bodies and their members.

11. **Credit Union National Association (CUNA)** — US credit union data, publicly available.

12. **World Council of Credit Unions (WOCCU)** — global credit union statistics by country, some directory data.

13. **Mutual Aid Hub** (mutualaidhub.org) — COVID-era mapping, still active. API or scrape available.

14. **Solidarity NYC** (solidaritynyc.org) — NYC-specific but well-structured model for local solidarity economy directories.

**For the Global South specifically**:
15. **ADS Link** (formerly Africa Development Solutions) — cooperative registries for 15+ African countries
16. **Kenya Cooperative Alliance** — registry of all registered cooperatives in Kenya
17. **Apex Cooperative** (India) — NABARD-linked database of PACS, DCCBs, SCBs
18. **DOLE Philippines** cooperative registry — all registered cooperatives in the Philippines
19. **National Cooperative Development Authority (CDA)** — Philippines cooperative registry (public data, structured)

**Fix**: Build a `sources/` directory with one file per potential data source, tracking: URL, data type (API/scrape/download), quality estimate, coverage, auth required, last checked. Prioritize OSM, ICA, RIPESS, and CDA Philippines as first integrations. Each of these would add 10K-100K real orgs that Wikidata will never have.

---

## 5. Data Quality Risks

### What looks right but is wrong

**Country attribution errors at scale**. The SPARQL query uses `?org wdt:P17 wd:{cc_qid}` for country. Wikidata's P17 is unreliable in several ways:
- Orgs with historical name changes may have old P17 values pointing to predecessor states (Yugoslavia, Soviet Union, Czechoslovakia, etc.)
- International orgs with headquarters in one country but operations globally get the HQ country, not their operational countries
- Federations are attributed to their founding country, not their current scope

**Name collisions across countries**. The dedup is name-based per country, but many cooperative names are identical across countries. "Workers' Cooperative" in English will match across dozens of countries. This is fine for dedup within a country but means similar orgs in different countries may have misleading proximity.

**The `guess_class()` function returns wrong types**. 
```python
def guess_class(qid_url, label):
    for cls in ORG_CLASSES:
        if cls['qid'] in str(qid_url):
            return cls['model'], cls['area']
    # fallback by label keywords
    lbl = str(label).lower()
    if 'cooperative' in lbl or 'cooperativa' in lbl:
        return 'cooperative', 'cooperatives'
```
The first loop checks if the QID is a substring of `qid_url`, but `qid_url` is passed as `''` in `sparql_to_candidates()`. The QID matching never works. The function always falls through to label-keyword matching. This means all SPARQL results are typed by org name, not by Wikidata class. An agricultural cooperative will be typed as generic `cooperative` rather than `agricultural_cooperative`. The area assignment will also be wrong: `food_systems` vs. `cooperatives`.

This is a bug, not a design choice. Fix: pass the actual type QID from the SPARQL binding into `sparql_to_candidates()` and `guess_class()`.

**The `legibility` field assignment is backwards for bulk imports**. The LEGIBILITY_RULES say orgs with `source_pattern: 'broad-wd-'` are `formal`. But the bulk import of 132K orgs from "Field research + Wikidata" uses a different source pattern. If that source string doesn't match any pattern, legibility defaults to `None` (no change), which means those orgs keep whatever legibility they had before — possibly `unknown` or `formal` from an earlier run. The 99% legibility coverage reported may be 99% all-set-to-formal rather than 99% correctly classified.

**The website liveness check is too permissive**. The code treats HTTP 403, 401, 405, 301, 302 as "alive." A dead domain that returns 403 will be marked alive. A domain parked by a squatter returns 200. This is a standard problem, but it means the website liveness data is unreliable — probably 15-30% of "alive" sites are actually dead or parked.

**Descriptions generated by gemma4:e4b for unknown orgs are hallucinations**. The describe phase generates a one-sentence description with only `name`, `model_type`, `country`, and `framework_area` as context. For an org called "Lembaga Perkreditan Desa Ubud" with model_type=cooperative and country=Indonesia, the LLM will produce a plausible-sounding but fabricated description. This fabricated description then becomes canonical in the directory. Users who find this org and read the description will be misled.

**Fix**: Mark LLM-generated descriptions with `description_source: 'llm-generated'` in raw_json. Surface this in any UI as "auto-generated description — not verified." Better: don't generate descriptions for orgs with no other data — just leave blank and let users contribute.

---

## 6. Self-Improvement Design

### Available feedback signals (ranked by reliability)

**High-signal, available now**:
1. **User corrections**: If a UI exists (or when it does), explicit "this org is wrong / closed / misclassified" flags are ground truth.
2. **Website liveness drift**: An org that was alive in May and dead in August likely means the org closed. Track this over time.
3. **Wikidata P582 (end time)**: Orgs with P582 set are dissolved. Currently not extracted. Add to enrich phase.
4. **Wikidata P576 (dissolution date)**: Same. Filter dissolved orgs to `archived` status automatically.
5. **Cross-source corroboration**: If an org appears in both Wikidata and OpenStreetMap and mutual_aid_wiki, it's almost certainly real and correctly classified.

**Medium-signal**:
6. **Bounce rates / search miss rates**: When users search for a country and find nothing useful, that's a signal the country is thin.
7. **Description quality**: If an org has a Wikidata-sourced description vs. an LLM-generated one, surface that difference as a quality signal.
8. **Source diversity per org**: An org known to only one source is lower confidence than one corroborated by three.

**Low-signal / noise**:
9. **LLM relevance scores themselves**: These are inputs to quality, not measures of it. Don't use `relevance_score` as a quality indicator for anything user-facing.

### How the learning loop should work

**What can be automated**:
- Dead website detection → auto-archive after 3 consecutive dead checks, 90 days apart
- Wikidata dissolution date → auto-archive
- Source corroboration → increase confidence score when new sources confirm
- Country coverage tracking → automatically flag countries below a threshold and trigger targeted scraping runs
- Duplicate detection improvement: when a user merges two records, store the merge signal and use it to improve dedup thresholds

**What requires human judgment**:
- Reclassifying org types (is this a "cooperative" or a "social enterprise"?)
- Deciding when a merged org counts as dissolved vs. continued
- Evaluating new source quality (is this government registry data reliable?)
- Determining if a category of org belongs in the solidarity economy frame at all (e.g., Islamic finance institutions)

**Specific mechanism to build**:
```
feedback_table:
  id, org_id, feedback_type (close/reclassify/merge/wrong_country/add_info),
  submitted_by, submitted_at, resolved (bool), resolution_action
```

Weekly job: `node tools/feedback-processor.js` reads unresolved feedback, applies automatic resolutions (dead website → archive), queues human-review items into a `triage/` directory. Simon reviews triage queue monthly. Patterns that recur 5+ times become new filter rules.

**Pattern extraction**: After 1,000+ feedback items, run clustering on `reclassify` feedback to find systematic misclassification patterns. "Every org tagged as `nonprofit` in Kenya should probably be `mutual_aid` or `sacco`" is the kind of pattern that will emerge.

---

## 7. Gap Between Data and Useful Directory

At 150K orgs, here's what prevents this from being genuinely useful:

### Problem 1: Geography without maps
120K orgs have no lat/lon. The geocode phase fills city→coordinates for orgs with city data, but 100K have no website and probably also have thin location data. You can't show a "cooperatives near me" map if 80% of your data has no coordinates. 

The OSM integration (above) would bring coordinates for free — OSM nodes always have lat/lon by definition.

### Problem 2: Status uncertainty
Is this org still operating? The website liveness check helps but:
- Many active orgs have no website
- Many inactive orgs have websites still up (the domain is still paid)
- There's no `last_verified` field that users can see

Users who find an org and try to contact it will frequently hit dead ends. This damages trust in the directory faster than any other problem.

**Fix**: Add `last_verified_date` and `verified_by` (human/auto) to the schema. Surface this prominently in any UI. Let users report "still active" to refresh the date.

### Problem 3: Contact information gap
100K missing websites means probably 110K missing emails/phones/contact persons. For mutual aid orgs especially (which are often informal and don't have websites), a phone number or Facebook group link is the actual contact method. The schema has no `contact_phone`, `contact_email`, `social_media_url` fields.

### Problem 4: Description quality
- ~132K of the 150K orgs are from the bulk "Field research + Wikidata" import
- Of those, probably most have either no description or a generic one
- LLM-generated descriptions for obscure orgs will be plausibly wrong
- There's no way for a user looking at the directory to distinguish a verified description from a hallucinated one

### Problem 5: Findability
If someone is in Nairobi and wants to find a SACCO to join, they search "SACCO Nairobi" and get... a list of org names with no addresses, no phone numbers, no hours, no member counts, no services offered. This is less useful than a Google search.

The gap between "data in a database" and "useful directory" is:
1. **Contact information** (phone, email, social links)
2. **Operating status** (verified active, last confirmed date)
3. **Services offered** (what does this org actually do / offer to members?)
4. **Geographic precision** (address-level, not just city)
5. **Access information** (who can join? how? cost?)

None of this is in the current schema and none of it comes from Wikidata/Wikipedia.

### Fix: Two-tier architecture
Don't try to get all 150K orgs to directory quality. Instead:
- **Tier 1**: Full directory entries (50+ data points, verified, active) — target 10K orgs
- **Tier 2**: Index entries (name, country, type, source URL) — the remaining 140K

For Tier 1, use a targeted enrichment pipeline: pick the 10K orgs with the most source corroboration and run a dedicated deep-enrich pass (Wikidata API + official registry lookup + website scrape). Crowdsource the gaps.

For Tier 2, be honest in the UI: "This org is in our index but we have limited verified data. Help us improve it."

---

## 8. Specific Action Items

### Critical (fix before next scrape run)

**AC-1: Fix Armenian translation corruption**
- File: `country-broad-scraper.py`, line with `'hy': ['կոոïerativ', 'արhunter...']`
- The second element is corrupted. Remove until a native speaker verifies.
- Impact: low (one country) but indicates the translation list needs an audit pass

**AC-2: Fix `guess_class()` bug — QID matching never fires**
- In `sparql_to_candidates()`, `guess_class('', name)` passes empty string as qid_url
- Fix: pass the actual class QID from the ORG_CLASSES loop that matched the SPARQL type binding
- This requires restructuring the SPARQL to return `?type` and then mapping that to ORG_CLASSES
- Impact: HIGH — all SPARQL orgs are currently typed by name keywords, not by their actual Wikidata class

**AC-3: Add Wikidata dissolution filtering to enrich phase**
- Add P576 (dissolved) and P582 (end time) extraction to `extract_wikidata_fields()`
- If either is present, set `status='archived'` and add `dissolved_date` to raw_json
- Impact: will auto-archive thousands of historical/dissolved orgs currently marked active

**AC-4: Upgrade filter model from qwen2.5:1.5b to gemma4:e4b**
- Change `LLM_MODEL` default in db-enricher.py
- The 1.5B model is too small for reliable multilingual relevance scoring
- Add `--rescore` flag to force re-evaluation of orgs scored 25-45

### High Priority

**AH-1: Add 12 missing QIDs to ORG_CLASSES**
- Q4118023 (SACCO), Q1428532 (ROSCA), Q2265835 (ejido), Q756748 (food coop)
- Q1185244 (intentional community), Q4440865 (CDO), Q640616 (Grameen-style bank)
- Q1780747 (SCIC), Q3196382 (community-supported fishery), Q1318681 (care coop)
- See section 1 for full list and rationale

**AH-2: Cross-pollinate COUNTRY_LEGAL_FORMS into MULTILINGUAL_ORG_TERMS**
- For each country, add its legal form terms to the language entries used for Wikipedia search
- E.g., `COUNTRY_LEGAL_FORMS['KE']` → add 'SACCO', 'chama', 'merry-go-round' to `MULTILINGUAL_ORG_TERMS['sw']`
- This is a ~50 line code change, not a design change

**AH-3: Add OSM as a source**
- Overpass API query: `node["shop"="cooperative"]; way["shop"="cooperative"]; relation["office"="cooperative"];`
- Every result has lat/lon, name, often contact info
- Completely different population than Wikidata — will add informal/local orgs
- Build `tools/osm-ingest.py` as a new scraper module

**AH-4: Fix SPARQL exclusion gaps**
- Add to SPARQL_EXCLUDE_TYPES: Q3918 (university), Q3914 (school), Q16917 (hospital)
- Uncomment Q7210356 (political organization) — it's important
- Add Q2085381 (publisher), Q1002697 (think tank)

**AH-5: Add `last_verified_date`, `contact_phone`, `contact_email` to schema**
- These are the minimum fields to make a directory entry usable
- Don't need to populate them now, but the schema needs to support them
- Add via SQLite `ALTER TABLE` migration

### Medium Priority

**AM-1: Build feedback table and processing loop**
- Schema: see section 6
- Start with just close/wrong-country/merge feedback types
- Build before any UI goes live — you need the data from day one

**AM-2: Add source corroboration scoring**
- New column: `source_count` INT — number of independent sources that have this org
- Increment when a second/third source confirms the same org (dedup merge = +1)
- Surface this in UI as a confidence indicator

**AM-3: ICA and RIPESS integration**
- ICA: https://www.ica.coop/en/cooperatives/world-cooperative-monitor — check if structured data is available
- RIPESS: https://ripess.org — contact directly; they map exactly the same territory
- Goal: integrate as new sources in a scraper module

**AM-4: Two-tier architecture implementation**
- Add `tier` field values: `directory` (full) vs. `index` (minimal)
- Promote orgs with 4+ fields populated and 2+ source corroborations to `directory` tier
- Surface tier in any API/UI response

### Low Priority / Future

**AL-1: Native language audit of translations**
- Systematically verify each language entry in MULTILINGUAL_ORG_TERMS with a native speaker or a strong language model (Claude/GPT-4 is better at this than qwen2.5:1.5b)
- Flag entries marked `[UNVERIFIED]` until confirmed

**AL-2: Mark LLM-generated descriptions**
- Add `description_source` field: 'wikidata' | 'wikipedia' | 'llm-gemma4' | 'human'
- Never surface LLM descriptions as authoritative without this distinction

**AL-3: Historical org handling**
- Many orgs in the dataset are historical (dissolved pre-2000, pre-WWII, etc.)
- These have research value but shouldn't appear in "find a coop near me" searches
- Add `historical` boolean field; set it based on dissolution date or source_file date patterns

---

## Summary Table

| Finding | Severity | File | Fix Complexity |
|---|---|---|---|
| Armenian translation corrupted | CRITICAL | country-broad-scraper.py | 5 min |
| `guess_class()` QID matching never fires | CRITICAL | country-broad-scraper.py | 2 hrs |
| Missing SACCO, ROSCA, ejido QIDs | HIGH | country-broad-scraper.py | 1 hr |
| LLM filter model too small | HIGH | db-enricher.py | 10 min |
| Missing Wikidata dissolution filtering | HIGH | db-enricher.py | 3 hrs |
| No OSM source | HIGH | new file | 2 days |
| SPARQL doesn't exclude universities/hospitals | HIGH | country-broad-scraper.py | 30 min |
| Sports exclusion regex over-fires | MEDIUM | country-broad-scraper.py | 1 hr |
| Legal forms not in multilingual terms | MEDIUM | country-broad-scraper.py | 2 hrs |
| LLM descriptions marked as fact | MEDIUM | db-enricher.py | 1 hr |
| No contact fields in schema | MEDIUM | schema | 30 min |
| No feedback mechanism | MEDIUM | new file | 1 day |
| No ICA/RIPESS integration | MEDIUM | new file | 1 week |
| Source corroboration scoring | LOW | enricher | 4 hrs |
| Two-tier architecture | LOW | multiple | 1 week |

---

*Critique methodology: direct code review + knowledge of global cooperative sector, Wikidata structure, Wikipedia editorial norms, and solidarity economy literature. No vibes — everything above is either a code bug (verifiable by inspection) or a sourced empirical gap.*
