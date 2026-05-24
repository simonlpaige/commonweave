# Commonweave India Coverage Expansion Plan
**Status:** Complete - ready for implementation
**Current count:** 81 orgs | **Target:** 5,000+ orgs
**Root cause identified:** Single shallow pass on 2026-04-23, language coverage missing 9 Indian languages, state marked complete after 29 inserts.

---

## Why 81 Orgs Is Embarrassingly Wrong

India has:
- **95,000+ registered cooperatives** under MSCS Act alone
- **8.5 lakh (850,000)** cooperative societies across all registries  
- **12 million self-help groups** (SHGs) - the world's largest microfinance network
- **86,000+ Farmer Producer Organizations** (FPOs) as of 2024
- **1.3 lakh** PACS (Primary Agricultural Credit Societies)
- The oldest continuous cooperative legislation in the world (1904 Co-operative Credit Societies Act)

The gap is 100% a pipeline problem.

---

## Immediate Fixes (Already Implemented)

### 1. Language Expansion
`COUNTRY_LANGUAGES['IN']` was `['hi','en']`. Now expanded to 11 languages:
- `hi` Hindi, `en` English, `ta` Tamil, `te` Telugu, `kn` Kannada
- `ml` Malayalam, `mr` Marathi, `gu` Gujarati, `pa` Punjabi, `bn` Bengali, `or` Odia

### 2. Wikipedia Edition Coverage
Added to `WIKIPEDIA_LANG_EDITIONS`: `ta`, `te`, `kn`, `ml`, `mr`, `gu`, `pa`, `or`

All major Indian language Wikipedias now covered. Tamil Wikipedia alone has substantial cooperative/civil society coverage.

### 3. State Reset
India reset from `completed: true` to `completed: false`. Will re-enter the scraping queue.

### 4. New Wikidata QIDs
Added to `ORG_CLASSES` (high India yield):
- `Q1002854` - self-help group
- `Q3491321` - farmer producer organization
- `Q7224673` - panchayati raj institution
- `Q2831984` - community forest
- `Q3002294` - waqf

---

## Data Sources: Priority Stack

### TIER 1 — Structural Goldmines (everything qualifies by definition)
These sources produce only aligned orgs. No alignment filter needed beyond confirming cooperative/mutual-aid legal form.

| Source | URL | Access | Est. Orgs | Complexity |
|--------|-----|--------|-----------|------------|
| **FPO Registry (SFAC/DAC)** | https://www.sfacindia.com/FPOs.aspx | Scrape HTML table | 5,000–15,000 named FPOs | Medium |
| **eNAM FPO list** | https://enam.gov.in/web/dashboard/trade-data | API endpoint exists | 3,000+ FPOs with location | Medium |
| **NCUI member list** | https://www.ncui.coop/affiliated-members | Scrape/manual | 800–1,000 state federations | Easy |
| **IFFCO member societies** | https://www.iffco.in/en | HTML scrape | 500 primary societies | Easy |
| **Wikidata SPARQL (new QIDs)** | query.wikidata.org | SPARQL | 200–500 new orgs | Easy |
| **Wikipedia categories (Indian langs)** | ta/te/kn/ml/mr/gu.wikipedia.org | Category API | 500–2,000 orgs | Easy |

**Action:** Run country-broad-scraper.py `--country IN --apply` immediately. The new QIDs + 11 languages should find 500-2,000 orgs in the first pass.

### TIER 2 — Registry Data (requires alignment filter)
These have massive org counts but need keyword scoring to separate aligned from generic NGOs.

| Source | URL | Access | Raw Count | Aligned Est. | Complexity |
|--------|-----|--------|-----------|--------------|------------|
| **NGO Darpan** | https://ngodarpan.gov.in | JSON XHR (no official API) | 200,000+ | 3,000–8,000 | Hard |
| **data.gov.in cooperative datasets** | https://data.gov.in (search: cooperative) | Download CSV | varies | 500–2,000 | Medium |
| **Ministry of Cooperation portal** | https://cooperation.gov.in | Scrape/PDF | Unknown | TBD | Hard |
| **NABARD Annual Report appendices** | https://www.nabard.org | PDF extraction | 3,000+ district data | 500–1,000 | Hard |

**Alignment filter for NGO Darpan:** Use these keyword signals in org name/description:
- **Strong positive:** सहकारी, cooperative, mahila samiti, SHG, FPO, कृषि, किसान, वन समिति, ग्राम
- **Negative:** hospital trust, educational society, religious, temple, church, mosque trust, welfare foundation (without cooperative structure)

**NGO Darpan access pattern (no official API):**
```python
# POST to their search endpoint:
url = "https://ngodarpan.gov.in/index.php/ajaxpage/getData_ajax/"
payload = {"sSearch": "cooperative", "iDisplayStart": 0, "iDisplayLength": 100}
# Response: JSON with org data. Paginate through with iDisplayStart.
# Rate limit: 1 req/3s to be safe
```

### TIER 3 — Sectoral Networks (deep but manual/semi-automated)

| Source | Coverage | Access Method |
|--------|----------|---------------|
| **Kudumbashree** (Kerala) | 295,000 microenterprises | Scrape kudumbashree.org district pages |
| **AMUL/GCMMF village dairies** | 3.6M farmer-member societies | Annual report + district co-op lists |
| **NAFED member cooperatives** | National commodity cooperatives | Website member list |
| **JEEViKA** (Bihar SHGs) | 1.3M SHGs in Bihar | jivika.bih.nic.in - HTML scrape |
| **PRADAN partner groups** | 30,000+ SHGs in 9 states | pradan.net publications |
| **Self-Reliance Cooperative** networks | State-level data | State government portals |

### TIER 4 — Academic/Open Data
- **NSS 77th Round** (2019): Cooperative societies survey data - aggregated only, not org-level
- **IRMA** (Institute of Rural Management Anand): Research papers with org lists
- **CSDS** datasets: Not publicly accessible, contact required
- **Open data.gov.in:** Search for "FPO", "PACS", "cooperative" - yields some district-level CSVs

---

## Language-Specific Search Terms (Wikipedia + Wikidata)

| Language | Script | Key Terms | Wikipedia Coverage |
|----------|--------|-----------|-------------------|
| Hindi | Devanagari | सहकारी समिति, श्रमिक सहकारी, स्वयं सहायता समूह | Medium |
| Tamil | Tamil | கூட்டுறவு சங்கம், தொழிலாளர் சங்கம் | Good |
| Telugu | Telugu | సహకార సంఘం, కూలీ సంఘం | Medium |
| Kannada | Kannada | ಸಹಕಾರ ಸಂಘ, ರೈತ ಸಹಕಾರ | Medium |
| Malayalam | Malayalam | സഹകരണ സംഘം, കുടുംബശ്രീ | Good (Kerala-specific) |
| Marathi | Devanagari | सहकारी संस्था, शेतकरी सहकारी | Good (Maharashtra tradition) |
| Gujarati | Gujarati | સહકારી, ખેડૂત સહકારી | Good (Amul tradition) |
| Punjabi | Gurmukhi | ਸਹਿਕਾਰੀ, ਕਿਸਾਨ ਸਭਾ | Medium |
| Bengali | Bengali | সমবায় সমিতি, কৃষক সমবায় | Medium |
| Urdu | Nastaliq | کوآپریٹو سوسائٹی, باہمی امداد | Lower |

---

## Cultural/Structural Considerations

### SHGs at Scale (12M+ groups)
SHGs are collectives of 10-20 women, not formally registered orgs. **Do not bulk-ingest individual SHGs.**
Instead: ingest the **federations and promoter organizations** (PRADAN, JEEViKA, Kudumbashree apex body, NABARD-linked SHG federations). Each represents thousands of groups.

### Gram Sabhas and Panchayati Raj
These are democratic governance bodies (QID Q7224673). Wikipedia has ~300-500 notable PRIs. Ingest the well-documented ones via Wikidata/Wikipedia; skip bulk ingest of all 250,000 gram panchayats.

### Waqf Boards
180,000+ waqf properties under Waqf Act 1995. Waqf institutions that provide community services (hospitals, schools under cooperative management) qualify. Use QID Q3002294 for Wikidata pull.

### Tribal CFRs (Community Forest Rights)
14,000+ community forest rights titles granted under Forest Rights Act 2006. Van Suraksha Samiti (forest protection committees) are highly aligned with ecological restoration framework. Data source: Forest Rights Act implementation reports, state forest departments.

### FCRA Status
FCRA restriction affects ~20,000 orgs. For ingest purposes: do not filter on FCRA status (it's politically loaded). If an org's cooperative structure and community ownership qualifies it, include it. FCRA status can be noted as a metadata flag but shouldn't be an exclusion criterion.

---

## Alignment Filter Calibration for India

### Tier 1 (Always include — structural cooperative)
- Any org registered under: MSCS Act, State Cooperative Societies Act, Multi-State Cooperative Societies Act
- FPOs registered under Companies Act with "farmer" membership
- SEWA affiliates, IFFCO member societies, AMUL village dairies
- Kudumbashree units (state-sponsored but genuinely member-governed)

### Tier 2 (Include if keyword positive)
- NGO Darpan orgs: include if name/description contains: cooperative, sहकारी, SHG, FPO, van suraksha, mahila samiti, kisan, grameen, community forest, participatory
- Filter OUT if primarily: temple trust, educational society, hospital trust, memorial society (without cooperative structure)

### Tier 3 (Exclude or defer to manual review)
- Political party wings (INTUC, AITUC, BMS union federations at national level - keep local unions, skip apex political orgs)
- Corporate CSR foundations
- Orgs with "international" in name but no India operations
- Dormant orgs (last FCRA filing > 5 years, no web presence)

---

## Priority Implementation Sequence

| Step | Action | Est. New India Orgs | Timeline |
|------|--------|---------------------|----------|
| 1 | Run country-broad-scraper `--country IN --apply` (new QIDs + 11 langs) | 500–2,000 | Immediate |
| 2 | Wikidata SPARQL pass: FPO (Q3491321), SHG (Q1002854), PRI (Q7224673) | 200–500 | Day 1 |
| 3 | FPO registry scraper (SFAC + eNAM) | 3,000–8,000 | Week 1 |
| 4 | NGO Darpan filtered scraper | 2,000–5,000 | Week 2 |
| 5 | Kudumbashree + JEEViKA federation-level ingest | 500–1,000 | Week 3 |
| 6 | State-level Wikipedia categories (Tamil, Marathi, Malayalam) | 500–1,500 | Week 4 |

**Conservative target after all steps: 6,000–17,000 India orgs.** Realistic landing: 8,000–10,000 after dedup.

---

## New Scripts Needed

1. **`ingest_india_fpo.py`** — scrape SFAC FPO registry + eNAM FPO list. Yield: 5,000–15,000. Complexity: Medium. All FPOs are Tier 1 aligned.

2. **`ingest_india_ngodarpan.py`** — paginate NGO Darpan XHR API with keyword filter. Yield: 3,000–8,000 after filter. Complexity: Hard. Needs cooperative-keyword scorer.

3. **`ingest_india_kudumbashree.py`** — scrape district-level pages from kudumbashree.org. Yield: 300 district/block federations. Complexity: Medium.

4. **`ingest_india_cfr.py`** — Forest Rights Act CFR title holder list from state forest dept reports. Yield: 500–2,000 community forest groups. Complexity: Hard (PDF extraction mostly).

---

*Plan authored: 2026-05-24 | Next review: after step 1-2 complete*
