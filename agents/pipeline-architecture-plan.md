# Commonweave Pipeline Architecture Plan
**Author:** Pipeline Architect subagent  
**Date:** 2026-05-23  
**Based on:** Direct code review of all pipeline tools  

---

## Executive Summary

The pipeline isn't broken — it's architecturally Wikimedia-dependent in a world where the Global South is systematically underrepresented on Wikidata and Wikipedia. India has 81 orgs because India has 81 notable-enough cooperatives on Wikidata, not because India has 81 cooperatives. The actual number is in the hundreds of thousands. This is not a scraper tuning problem. It is a source selection problem. The fix requires parallel ingest modules that hit government registries directly, not an infinite pass over the same Wikimedia corpus.

---

## 1. What's Actually Broken: Root Cause Analysis

### 1.1 The Wikimedia Ceiling

All three active sources are Wikimedia-based:
- Source 1: Wikidata SPARQL (`scrape_wikidata_sparql()`, lines 607–636 in `country-broad-scraper.py`)
- Source 2: Wikipedia category walk (`scrape_wikipedia_categories()`, lines 737–870)
- Source 3: Wikipedia org search in local languages (`scrape_wikipedia_org_search()`, lines 875–934)

Wikidata has deep coverage of European/Anglophone cooperatives (European social economy has decades of academic documentation that feeds Wikidata). It has thin coverage of Indian SHGs, African SACCOs, Indonesian koperasi, and Latin American solidarity economy. Wikipedia categories reflect the same bias. **Running these sources harder cannot fix a structural data gap.**

Concretely:
- India has ~95,000 Primary Agricultural Credit Societies (PACS) — registered, documented, government-tracked. Wikidata knows about maybe 20.
- India has 12+ million Self-Help Groups. Wikidata has a handful.
- Indonesia has 120,000+ registered koperasi with the Ministry of Cooperatives. Wikidata has ~37 that made it through our SPARQL queries.
- Kenya has 22,000+ SACCOs registered with SASRA. Wikidata has a few dozen.
- Sub-Saharan Africa has an estimated 150,000 cooperative societies. The entire continent is at ~600 in the DB.

### 1.2 The SPARQL LIMIT Wall

`make_combined_sparql()` at line 607 has `LIMIT {limit}` defaulting to 400. For populous cooperative countries, this caps discovery at 400 Wikidata items — which is already 0.4% of the Indian PACS alone. The limit exists to avoid Wikidata timeout (90s on large result sets), but the architectural consequence is that large-cooperative-density countries get the same 400 items as small ones.

### 1.3 `better-ingest-agent.js` Targets the Wrong Countries

`thinCountries()` in `better-ingest-agent.js` (line ~80) selects countries with `count <= maxExisting` (default: 3). This means:
- Countries with ≤3 orgs → targeted by the agent
- India (81 orgs) → **not targeted**
- Indonesia (37 orgs) → **not targeted**
- Nigeria (probably 20+) → **not targeted**

The agent that was designed for "coverage repair" explicitly excludes the countries with the biggest coverage gaps, because they already passed the "thin" threshold via the handful of orgs Wikidata happened to know about.

### 1.4 India's Language Routing is Wrong

`COUNTRY_LANGUAGES['IN'] = ['hi', 'en']` (line ~202 in country-broad-scraper.py).

India has 22 scheduled languages. Tamil cooperatives have a separate rich history. Bengal has its own cooperative movement. Karnataka has Nandini dairy cooperatives. Gujarat has Amul and SEWA. Marathi cooperative housing is massive. Only Hindi and English Wikipedia are ever queried for India.

### 1.5 Tamil, Amharic, Yoruba, Telugu, Kannada Missing from Wikipedia Router

`WIKIPEDIA_LANG_EDITIONS` (lines ~250-259) is the gating list for which Wikipedia editions get searched. Present in `MULTILINGUAL_ORG_TERMS` but **absent from `WIKIPEDIA_LANG_EDITIONS`**:

| Language | Code | Significance | Gap |
|----------|------|--------------|-----|
| Tamil | `ta` | Tamil Nadu coop movement, Sri Lanka | Not queried |
| Amharic | `am` | Ethiopia (primary language) | Not queried |
| Telugu | `te` | Andhra Pradesh/Telangana | Not queried |
| Kannada | `kn` | Karnataka | Not queried |
| Yoruba | `yo` | SW Nigeria, Benin | Not in `MULTILINGUAL_ORG_TERMS` either |
| Hausa | `ha` | N Nigeria, Niger, Chad | Not present anywhere |
| Igbo | `ig` | SE Nigeria | Not present anywhere |
| Odia | `or` | Odisha, India | Not present anywhere |
| Sinhala | `si` | Sri Lanka | In `MULTILINGUAL_ORG_TERMS`, not in Wikipedia router |
| Malay | `ms` | In Wikipedia router ✓ | Present |

### 1.6 Alignment Filter is English-Centric

`HARD_INCLUDE` patterns in `drip-inserter.py` (lines ~196-210):

```python
HARD_INCLUDE = [
    r'\b(cooperative|cooperativa|coöperatie|Genossenschaft|kooperativ|koperasi)\b',
    r'\b(credit union|caisse|shinkin|SACCO)\b',
    r'\b(mutual aid|mutuelle|gegenseitige Hilfe|mutuo soccorso|msaada wa pamoja)\b',
    ...
]
```

This catches Indonesian (`koperasi`), Swahili (`ushirika`, `msaada wa pamoja`), and a handful of European variants. But **absent**:
- Hindi: `सहकारी`, `सहकारी समिति`, `स्वयं सहायता`
- Tamil: `கூட்டுறவு`
- Bengali: `সমবায়`
- Arabic: `تعاونية`
- Amharic: `ህብረት ሥራ`
- Yoruba: (no terms at all)

An org described in Hindi or Tamil script that hits the drip filter will fall through to the LLM gate (qwen2.5:1.5b with an English-only prompt). If Ollama isn't running (`--filter` not passed), these orgs slide through unscored. If it is running, the 1.5B model may not correctly evaluate non-Latin-script descriptions.

### 1.7 The QID Gap for India/Africa-Specific Org Types

The `country-broad-scraper.py` `ORG_CLASSES` list is comprehensive for European org types but missing several that are dominant in Global South coverage:

| QID | Label | Why it matters |
|-----|-------|----------------|
| **Q277610** | workers' cooperative | Distinct from Q1164282 in Wikidata subclass tree; different orgs appear under each |
| **Q8436** | self-help group | Dominant org type in India, Bangladesh, sub-Saharan Africa. ~12M in India alone. |
| **Q100865038** | Farmer Producer Organization | India-specific; NABARD-promoted FPOs, 10,000+ exist |
| **Q4830453** | business cooperative | Catches commercial cooperatives not classified under worker/agricultural |
| **Q134161** | cooperative (broader) | Q4539 is already present but Q134161 may catch different subclass chains |
| **Q3661426** | agricultural cooperative (variant) | Indian/South Asian agricultural cooperative subclass |
| **Q1195141** | credit union (canonical) | Q1365976 is present but Q1195141 is the more canonical QID; may surface different items |
| **Q48204** | cooperative enterprise | Broader catch-all that may surface African/Asian variants |
| **Q5460607** | charitable foundation | Catches more foundation variants than Q613107/Q157031 |

**`better-ingest-agent.js` has a shorter QID list** (8 classes vs 30+ in scraper) — if the agent runs as the primary repair tool, it's operating at 25% QID coverage. See `ORG_CLASSES` in `better-ingest-agent.js` lines ~50-60.

### 1.8 Dedup Strategy is Too Naive for Transliteration

Current dedup in `dedup_candidates()` (country-broad-scraper.py, lines ~937-963):
```python
if name_low in seen_names:
    continue
```

And in `drip-inserter.py` `is_duplicate()`:
```python
SELECT id FROM organizations WHERE lower(name)=? AND country_code=? LIMIT 1
```

This is exact-lowercase-match. Problems:
- "IFFCO" ≠ "Indian Farmers Fertiliser Cooperative" ≠ "इफको" — all three could enter the DB as separate records
- "Amul" ≠ "Anand Milk Union Limited" ≠ "AMUL Dairy"
- "SEWA" ≠ "Self-Employed Women's Association"
- Wikipedia article title vs registry name vs colloquial name

---

## 2. QID Coverage Audit

### 2.1 QIDs Present in `country-broad-scraper.py` ORG_CLASSES

| QID | Label | In Scraper | In better-ingest-agent |
|-----|-------|-----------|----------------------|
| Q4539 | cooperative | ✓ | ✓ |
| Q1164282 | worker cooperative | ✓ | ✓ |
| Q1120762 | agricultural cooperative | ✓ | ✓ |
| Q16970192 | consumer cooperative | ✓ | ✗ |
| Q1129318 | housing cooperative | ✓ | ✓ |
| Q1365976 | credit union | ✓ | ✓ |
| Q215380 | cooperative bank | ✓ | ✗ |
| Q2738039 | social cooperative | ✓ | ✗ |
| Q1748779 | community interest company | ✓ | ✗ |
| Q23901820 | mutual aid society | ✓ | ✓ |
| Q2671529 | friendly society | ✓ | ✗ |
| Q6030596 | mutual organization | ✓ | ✗ |
| Q1778766 | building society | ✓ | ✗ |
| Q1371819 | community land trust | ✓ | ✗ |
| Q1066739 | community-supported agriculture | ✓ | ✗ |
| Q1750854 | social enterprise | ✓ | ✓ |
| Q414147 | trade union | ✓ | ✗ |
| Q163740 | nonprofit organization | ✓ | ✗ |
| Q613107 | foundation | ✓ | ✗ |
| Q157031 | private foundation | ✓ | ✗ |
| Q4232932 | environmental organization | ✓ | ✗ |
| Q726551 | food bank | ✓ | ✗ |
| Q180253 | community centre | ✓ | ✗ |
| Q178790 | microfinance institution | ✓ | ✗ |
| Q4287745 | time bank | ✓ | ✗ |
| Q1058645 | community garden | ✓ | ✗ |
| Q1078765 | community health center | ✓ | ✗ |
| Q728509 | folk high school | ✓ | ✗ |
| Q63489204 | indigenous community organization | ✓ | ✗ |
| Q6882932 | savings bank | ✓ | ✗ |
| Q15936229 | federation of cooperatives | ✓ | ✗ |

### 2.2 QIDs Missing That Would Help Global South Coverage

| QID | Label | Priority | Why |
|-----|-------|----------|-----|
| **Q8436** | self-help group | 🔴 CRITICAL | 12M+ in India, millions in SSA; dominant informal finance vehicle |
| **Q100865038** | Farmer Producer Organization | 🔴 CRITICAL | India-specific, 10,000+ registered FPOs |
| **Q277610** | workers' cooperative | 🟠 HIGH | Distinct subclass; catches different Wikidata items than Q1164282 |
| **Q4830453** | business cooperative | 🟠 HIGH | Catches commercial cooperative variants in Latin America, Africa |
| **Q3661426** | agricultural cooperative (variant) | 🟡 MEDIUM | Indian/Asian subclass tree — may surface orgs missed by Q1120762 |
| **Q1195141** | credit union (canonical) | 🟡 MEDIUM | More canonical QID; verify overlap with Q1365976 |
| **Q134161** | cooperative (broad) | 🟡 MEDIUM | Broader catch; may surface regional variants |
| **Q48204** | cooperative enterprise | 🟡 MEDIUM | Alternative top-level cooperative class |
| **Q5460607** | charitable foundation | 🟡 MEDIUM | Covers more foundation types |
| **Q1529323** | savings and credit cooperative | 🟡 MEDIUM | SACCO-specific Wikidata class |

### 2.3 QID Effectiveness by Region (Estimated)

Based on Wikidata structure and observed DB results:

| QID | Yield (India) | Yield (Indonesia) | Yield (Nigeria) | Yield (Sub-Saharan Africa) |
|-----|--------------|------------------|-----------------|--------------------------|
| Q4539 cooperative | Low (few notabilized) | Medium | Low | Low |
| Q8436 self-help group | **Very High** (if added) | Medium | Medium | High |
| Q100865038 FPO | **High** (if added) | N/A | N/A | N/A |
| Q1120762 agri cooperative | Low-Medium | Medium | Low | Medium |
| Q1365976 credit union | Low | Low | Medium (SACCOs?) | Medium |
| Q163740 nonprofit | Medium | Low-Medium | Low | Low |
| Q1750854 social enterprise | Low | Low | Low | Low |

The honest conclusion: even with all QIDs added, Wikidata will never surface the 95,000 Indian PACS or the 120,000 Indonesian koperasi. These need government registry APIs.

---

## 3. Language Coverage Audit

### 3.1 Languages Active in SPARQL Label Service

`SPARQL_LANG_LIST` (line ~561 in country-broad-scraper.py):
```
en,es,fr,pt,de,ar,ru,zh,ja,ko,hi,bn,sw,tr,fa,id,vi,nl,pl,it,uk,cs,ro,hu,ca,sv,da,fi,el,he,ms
```

**30 languages.** This is genuinely good. Hindi, Bengali, Swahili, Indonesian, Arabic, Chinese, Japanese, Korean — all present. The label service helps surface non-English names, but **it only helps for items that already exist on Wikidata**. It does nothing for orgs not on Wikidata.

### 3.2 `WIKIPEDIA_LANG_EDITIONS` Coverage

Present: `fr de es pt it nl pl sv ru ja ko zh ar tr fa hi bn vi id ms th uk cs ro hu ca da fi no bg sk hr sr sl lt lv et he sw el eu gl`

**Missing editions that have cooperative-relevant content:**
| Code | Language | Wikipedia size | Notable cooperative categories |
|------|----------|---------------|-------------------------------|
| `ta` | Tamil | 157K articles | கூட்டுறவு (cooperatives), SEWA, Tamil Nadu coop movement |
| `am` | Amharic | 18K articles | Ethiopian cooperatives (thin but nonzero) |
| `te` | Telugu | 78K articles | Andhra Pradesh cooperatives |
| `kn` | Kannada | 29K articles | Karnataka milk federations, Nandini |
| `si` | Sinhala | 23K articles | Sri Lanka cooperative societies |
| `yo` | Yoruba | 35K articles | Yoruba cooperative concepts |
| `ha` | Hausa | 16K articles | Northern Nigeria cooperative forms |
| `ur` | Urdu | 173K articles | Pakistan cooperatives (ur.wikipedia.org is large) |
| `ml` | Malayalam | 66K articles | Kerala coop movement (Kerala is world-famous for cooperatives) |

**Kerala** is one of the most cooperative-dense regions on earth. Malayalam Wikipedia is 66K articles and never queried. This is a concrete fix with estimated 100+ candidate articles.

### 3.3 India's `COUNTRY_LANGUAGES` Under-Coverage

Current: `'IN':['hi','en']`

India Wikipedia editions with cooperative content that are available in `MULTILINGUAL_ORG_TERMS`:
- `hi` (Hindi) ✓ routed
- `bn` (Bengali) — in org terms, NOT routed for India despite West Bengal having enormous cooperative sector
- `ta` (Tamil) — in org terms, NOT in Wikipedia editions at all
- `te` (Telugu) — in org terms, NOT in Wikipedia editions at all
- `mr` (Marathi) — in org terms, NOT routed for India
- `gu` (Gujarati) — in org terms (`સહકારી`), NOT routed; Gujarat is home to Amul
- `pa` (Punjabi) — in org terms, NOT routed
- `kn` (Kannada) — NOT in Wikipedia editions
- `ml` (Malayalam) — in org terms, NOT in Wikipedia editions; Kerala cooperative movement

**Proposed India `COUNTRY_LANGUAGES` fix:**
```python
'IN':['hi','bn','ta','te','mr','gu','ml','en'],
```
Plus add `ta`, `te`, `ml`, `kn`, `ur` to `WIKIPEDIA_LANG_EDITIONS`.

### 3.4 Wikipedia Category Gaps for Target Languages

Categories that exist and are being missed:

**Hindi Wikipedia (`hi`):**
- `सहकारी संस्थाएँ` (cooperative organizations)
- `भारत की सहकारी समितियाँ` (cooperative societies of India)
- `कृषि सहकारी समितियाँ` (agricultural cooperative societies)
- `स्वयं सहायता समूह` (self-help groups)

**Tamil Wikipedia (`ta`):**
- `கூட்டுறவு சங்கங்கள்` (cooperative associations)
- `தமிழ்நாடு கூட்டுறவு` (Tamil Nadu cooperatives)

**Bengali Wikipedia (`bn`):**
- `সমবায় সমিতি` (cooperative societies)
- `বাংলাদেশের সমবায় সমিতি`

**Indonesian Wikipedia (`id`) — present but underused:**
- `Koperasi di Indonesia`
- `Koperasi simpan pinjam` (savings and loan cooperatives)

**Japanese Wikipedia (`ja`) — present but underused:**
- `協同組合` (cooperative)
- `農業協同組合` (agricultural cooperative / JA)
- `生活協同組合` (consumer cooperative / Coop)
- `労働者協同組合` (worker cooperative)

**Korean Wikipedia (`ko`):**
- `협동조합` (cooperative)
- `신용협동조합` (credit cooperative)
- `사회적 기업` (social enterprise)

**Swahili Wikipedia (`sw`):**
- `Ushirika` (cooperative)
- `SACCOS`

These should be added to `WP_CATEGORY_TEMPLATES_EN` as per-language overrides, since the current template system only does English-language category names.

---

## 4. Alignment Filter Analysis

### 4.1 Current Filter Architecture

The drip-inserter uses a two-stage gate (lines ~196-250 in drip-inserter.py):

**Stage 1 — HARD_EXCLUDE (regex, fast):** Rejects government, military, sports, archive junk.  
**Stage 2 — HARD_INCLUDE (regex, fast):** Passes obvious cooperatives/mutual aid.  
**Stage 3 — LLM (qwen2.5:1.5b):** Scores ambiguous cases 0-100, threshold 35.

### 4.2 False Negative Risk for Global South

HARD_INCLUDE English-plus coverage:
- European languages: Good (German, French, Italian, Dutch, Spanish variants present)
- Indonesian: `koperasi` ✓
- Swahili: `ushirika` ✓, `msaada wa pamoja` ✓
- Polish, Estonian, Finnish: ✓

**Missing from HARD_INCLUDE:**
```python
# Hindi/Urdu
r'\b(सहकारी|سہکاری|स्वयं सहायता|ضخیرہ)\b'
# Tamil  
r'\b(கூட்டுறவு|சங்கம்)\b'
# Bengali
r'\bসমবায়\b'
# Arabic (present in MULTILINGUAL_ORG_TERMS but not HARD_INCLUDE)
r'\bتعاونية\b'
# Amharic
r'\bህብረት ሥራ\b'
# Malayalam
r'\bസഹകരണ\b'
# Telugu
r'\bసహకార\b'
# Japan-specific forms
r'\b(農協|生協|労協|JA)\b'
```

### 4.3 The LLM Prompt is English-Only

`RELEVANCE_PROMPT` in drip-inserter.py (line ~163):
```
Screen this organization for the Commonweave directory...
INCLUDE: cooperatives, credit unions, mutual aid...
```

The prompt is entirely in English. An org described as `"সহকারী সমবায় সমিতি, বাংলাদেশ"` with description in Bengali will receive an English classification prompt. qwen2.5:1.5b may pass it (because it understands Bengali somewhat), may fail, may return uncertain scores.

**Fix:** Add multilingual examples to the prompt. Or run Groq's `llama-4-maverick` which has stronger multilingual understanding, for filtering candidates from non-Latin-script countries.

### 4.4 Structural Cooperative Types that Are Alignment-Positive but May Score Low

Some org types are structurally cooperative but don't use cooperative vocabulary:
- **Chama** (Kenya/Tanzania): rotating savings group. Not in any HARD_INCLUDE pattern.
- **Stokvel** (South Africa): rotating credit group. Only partially captured via COUNTRY_LEGAL_FORMS['ZA'] but not in alignment filter.
- **Merry-go-round** (Kenya): another rotating savings form. Zero coverage in filter.
- **FPO / Farmer Producer Organization** (India): Described as "farmer producer organization" which has no cooperative keyword.
- **PACS** (India): Primary Agricultural Credit Society — would match "credit" but not "cooperative" or "credit union."
- **HTX** (Vietnam): Hợp tác xã (cooperative in Vietnamese). `vi` has terms in MULTILINGUAL_ORG_TERMS and `vi` is in WIKIPEDIA_LANG_EDITIONS — this is actually a gap. Vietnam has 26,000+ cooperatives but they're described as HTX.
- **Ejido** (Mexico): Land cooperative form unique to Mexican law. Not in any pattern.
- **Artisanal mining cooperative** (DRC, Zimbabwe): Never catches "cooperative" in name.

**Proposed fix:** Add structural-type patterns to HARD_INCLUDE:
```python
r'\b(SACCO|SACCOS|SACCOL)\b',         # East Africa savings/credit
r'\b(chama|stokvel|tontine|susu|hui)\b',  # rotating savings forms
r'\b(FPO|PACS|HTX|ejido|arteli)\b',   # country-specific formal forms
r'\b(kibbutz|moshav)\b',               # Israeli cooperative forms
r'\b(Landwirtschaft.*genossenschaft|Wohnungsbaugenossenschaft)\b',  # German specifics
```

---

## 5. Architecture Improvements

### 5.A New Specialized Ingest Modules

These are the highest-yield additions. Each hits a direct government registry or structured dataset instead of Wikimedia.

---

#### `ingest_india_registries.py`
**Purpose:** Tap India's multiple cooperative registries which collectively list millions of orgs.  
**Estimated yield:** 500–5,000 new records (conservative, focusing on FPOs + notable cooperatives)  
**Sources:**

1. **NGO Darpan API** (Ministry of Planning)  
   - URL: `https://ngodarpan.gov.in/index.php/ajaxcontroller/api/`  
   - Endpoint: `GET /api/ngo/getngolist?state_id=&sector_id=&keyword=&page=1`  
   - Returns: NGO name, registration number, state, sector, status  
   - Note: Requires POST with `Content-Type: application/x-www-form-urlencoded`. No API key for basic listing.
   - Filter: Sector IDs covering rural development, women empowerment, agriculture, livelihood  
   - Rate: 1 req/3s; paginate with `page` param  

2. **NCDC (National Cooperative Development Corporation) data**  
   - URL: `https://ncdc.gov.in/index1.php?lang=1&level=1&sublinkid=4&lid=112`  
   - Scrape the state-wise cooperative lists (HTML tables)  
   - Each state has a PDF or HTML table of registered primary cooperatives  
   - Target: ~200 national-level cooperatives with websites  

3. **FPO Registry (SFAC / Small Farmers' Agribusiness Consortium)**  
   - URL: `https://www.sfacindia.com/WBFC.aspx` (and state-level NABARD data)  
   - API exists: `https://fpo.gov.in/` — the GoI FPO portal has an open data layer  
   - Returns: FPO name, registration, state, district, commodity  

4. **AMUL federation member list** (web scrape of publicly listed member dairies)  
   - URL: `https://amul.com/m/about-amul-the-taste-of-india`  
   - 18 member dairies; each is a cooperative with name/state/website  

5. **IFFCO member cooperative list**  
   - URL: `https://www.iffco.in/`  
   - IFFCO is a federation of ~35,000 cooperatives; their website lists member societies  

**Dedup strategy:** National registration number (`CIN` or state registration number) as primary key where available, else name+state.

**Alignment mapping:**
- NGO Darpan sector IDs → `framework_area`  
- FPO → `model_type: farmer_producer_org`, `area: food_systems`  
- SHG → `model_type: self_help_group`, `area: cooperatives`  

**Estimated new records:** 300–2,000 depending on API depth reached in first pass.

---

#### `ingest_southeast_asia.py`
**Purpose:** Direct registry access for Indonesian koperasi (120,000+), Philippine cooperatives (25,000+), Vietnamese HTX (26,000+), Thai cooperatives.  
**Estimated yield:** 200–1,000 new records  

**Sources:**

1. **Indonesia — Kementerian Koperasi dan UKM (MoCoopUKM)**
   - Portal: `https://nik.depkop.go.id/` (NIK = National Cooperative Identity)
   - API: `https://nik.depkop.go.id/api/...` — the portal is React-based; API endpoints discoverable in browser network tab
   - Approach: Scrape the province-level listings for `Koperasi Primer` (primary cooperatives)
   - Filter: Active status only; cooperative types matching Commonweave criteria
   - Rate limit: Unknown, conservative 2s delay

2. **Philippines — Cooperative Development Authority (CDA)**
   - Portal: `https://www.cda.gov.ph/`
   - Data: CDA publishes annual statistical reports (PDF) with registered cooperatives by type and region
   - Approach: Download PDFs, extract cooperative name/type/region tables using pdfplumber
   - URL pattern: `https://www.cda.gov.ph/statistics/...`
   - Yield: ~200-500 notable cooperatives (CDA lists ~27,000 total; first pass targets large/active ones)

3. **Vietnam — Liên minh Hợp tác xã (Vietnam Cooperative Alliance)**
   - Portal: `https://vca.org.vn/`
   - Directory: `https://vca.org.vn/Trang-tim-kiem-hop-tac-xa.aspx`
   - Approach: Form POST with province/type filters → HTML table extraction
   - Languages: Vietnamese (`vi`) — use `MULTILINGUAL_ORG_TERMS['vi']` for validation

4. **Thailand — Cooperative Promotion Department**
   - Portal: `https://www.cpd.go.th/`
   - Approach: Province-level cooperative registry pages; Thai language (`th`)

**Alignment mapping:** All koperasi/HTX/coop types → `model_type: cooperative`, sub-type by Indonesian/Vietnamese classification.

---

#### `ingest_africa_coops.py`
**Purpose:** Hit East/West African cooperative registries that are government-backed and accessible.  
**Estimated yield:** 500–3,000 new records  

**Sources:**

1. **Kenya — SASRA (Sacco Societies Regulatory Authority)**
   - Portal: `https://www.sasra.go.ke/`
   - Data: SASRA publishes annual supervised SACCO lists (Excel/CSV downloads)
   - URL: `https://www.sasra.go.ke/index.php/resources/licensed-saccos` — direct Excel download
   - Returns: SACCO name, county, registration number, phone, website  
   - Expected yield: 180–250 licensed SACCOs with metadata

2. **Kenya — Ministry of Cooperatives and Micro Enterprise Development**
   - Portal: `https://www.cooperative.go.ke/`  
   - Cooperative societies registry — HTML or PDF lists by county

3. **Ethiopia — Federal Cooperative Commission**
   - Portal: `https://www.fca.gov.et/`  
   - Annual registry of primary and secondary cooperatives by region  
   - Language: Amharic (`am`) — validate using `MULTILINGUAL_ORG_TERMS['am']`

4. **Tanzania — Tanzania Cooperative Development Commission**
   - Portal: `https://www.tz.coop/` or Ministry of Agriculture  
   - Registered SACCOs and agricultural cooperatives  
   - Key terms: SACCOS, Chama cha Ushirika

5. **Rwanda — Rwanda Cooperative Agency (RCA)**
   - Portal: `https://rca.gov.rw/`  
   - Returns: cooperative name, sector, district, registration status

6. **Ghana — Department of Cooperatives**  
   - Portal under Ministry of Employment; cooperative registry online
   - Expected yield: 50–150 notable cooperatives

7. **ICA Africa member directory**
   - URL: `https://www.ica.coop/en/cooperatives/cooperative-africa`
   - Member organizations listed with name/country/sector/website  
   - Small (100–200 orgs) but high confidence, high alignment

**Alignment mapping:**
- SACCO → `model_type: sacco`, `area: cooperatives`
- Agricultural cooperative → food_systems
- Ushirika terminology → confirm alignment via `MULTILINGUAL_ORG_TERMS['sw']`

---

#### `ingest_latam_registries.py`
**Purpose:** Tap Ecuador's SEPS API (one of the most complete solidarity economy registries in the world), Argentina INAES, Colombia SuperSolidaria.  
**Estimated yield:** 2,000–10,000 new records  

**Sources:**

1. **Ecuador — SEPS (Superintendencia de Economía Popular y Solidaria)**
   - API: `https://servicios.seps.gob.ec/` — SEPS has an open REST API  
   - Endpoint: `GET /api/organizaciones?tipo=COOPERATIVA&page=1&size=100`  
   - Returns: organization name, RUC, sector (cooperativas de ahorro/crédito, producción, consumo, etc.), province, status  
   - Full dataset: ~16,000+ registered solidarity economy entities  
   - **This is the most accessible structured solidarity economy API in Latin America**

2. **Argentina — INAES (Instituto Nacional de Asociativismo y Economía Social)**
   - Portal: `https://www.inaes.gob.ar/`  
   - Dataset: INAES publishes open data with registered cooperatives and mutual associations  
   - URL: `https://datos.gob.ar/dataset/inaes-cooperativas-mutuales` — Argentina's open data portal  
   - Format: CSV download  
   - Returns: name, type (cooperativa/mutual), province, registration number, status  
   - Full dataset: ~22,000 active cooperatives + 7,000 mutuales

3. **Colombia — Supersolidaria**  
   - Portal: `https://www.supersolidaria.gov.co/`  
   - Has a public cooperative registry searchable by department/type  
   - Scrape approach: department-by-department pagination  
   - Expected yield: 200–1,000 notable cooperatives

4. **Brazil — OCB (Organização das Cooperativas Brasileiras)**  
   - Portal: `https://app.ocb.org.br/`  
   - Member cooperative directory by state/sector  
   - Note: Brazil already has decent coverage, but OCB membership list would add ~100 federation-level organizations

5. **Uruguay — INACOOP**  
   - Portal: `https://www.inacoop.org.uy/`  
   - Small dataset but high-quality cooperative registry

**Alignment mapping:** SEPS sector codes → `framework_area` mapping required. Ecuador's taxonomy maps cleanly:
- `Ahorro y crédito` → `cooperatives` (credit union)
- `Producción` → `food_systems` or `cooperatives`
- `Consumo` → `cooperatives` (consumer coop)
- `Servicios` → `solidarity_economy`
- `Vivienda` → `housing_land`

---

#### `ingest_east_asia.py`
**Purpose:** Japan's NPO Cabinet Office database, consumer cooperative federation, Korean social cooperative registry.  
**Estimated yield:** 100–500 new records (Japan/Korea are already somewhat covered but have structured open data)  

**Sources:**

1. **Japan — Cabinet Office NPO Database (Naikakufu NPO Hojin Joho)**
   - URL: `https://www.npo-hiroba.or.jp/` — searchable NPO database
   - API/scrape: `https://api.npo-hiroba.or.jp/api/v1/organizations?page=1&per=100`
   - Filter: Activity fields covering cooperative-relevant sectors (福祉, 環境, まちづくり, etc.)
   - Language: Japanese; validate using `MULTILINGUAL_ORG_TERMS['ja']`
   - Expected yield: 500–2,000 NPOs (filtered from 50,000+ total)

2. **Japan — JCA (Japanese Consumer Cooperative Union)**
   - URL: `https://jccu.coop/eng/`
   - Member list: ~300 member consumer cooperatives with websites
   - Approach: Scrape member directory

3. **Japan — JA (Japan Agricultural Cooperative) prefectural federations**
   - URL: `https://www.zenchu-ja.or.jp/`
   - 47 prefectural JA unions + 600+ primary cooperatives
   - A federation-first pass targeting the 47 prefectural bodies is quick

4. **Korea — Social Cooperative Registry (Ministry of Employment and Labor)**
   - URL: `https://www.cooperatives.go.kr/`
   - Korea has 20,000+ cooperatives registered since 2012 Framework Act
   - API/export: check for open data format at `data.go.kr`

5. **Taiwan — Financial Supervisory Commission cooperative registry**
   - URL: `https://www.fsc.gov.tw/`
   - Lists registered credit cooperatives and farmers associations

---

### 5.B Wikidata Query Improvements

#### Expanded QID List for SPARQL

Add to `ORG_CLASSES` in `country-broad-scraper.py` (after line ~185):

```python
# ADDED: Global South coverage
{'qid':'Q8436',      'label':'self-help group',          'model':'self_help_group',    'area':'cooperatives'},
{'qid':'Q100865038', 'label':'farmer producer org',       'model':'fpo',                'area':'food_systems'},
{'qid':'Q277610',    'label':'workers cooperative',       'model':'worker_cooperative', 'area':'cooperatives'},
{'qid':'Q4830453',   'label':'business cooperative',      'model':'cooperative',        'area':'cooperatives'},
{'qid':'Q3661426',   'label':'agricultural cooperative',  'model':'agricultural_cooperative','area':'food_systems'},
{'qid':'Q1529323',   'label':'savings credit cooperative','model':'sacco',              'area':'cooperatives'},
{'qid':'Q48204',     'label':'cooperative enterprise',    'model':'cooperative',        'area':'cooperatives'},
{'qid':'Q1195141',   'label':'credit union (canonical)',  'model':'credit_union',       'area':'cooperatives'},
{'qid':'Q5460607',   'label':'charitable foundation',     'model':'foundation',         'area':'universal_sufficiency'},
{'qid':'Q134161',    'label':'cooperative (broad)',       'model':'cooperative',        'area':'cooperatives'},
```

Also add `better-ingest-agent.js` ORG_CLASSES to match the scraper's full list (currently at 25% coverage).

#### Language-Specific SPARQL Approaches

For countries with known Wikidata coverage gaps, run a supplemental SPARQL that uses **local-language text search** via CirrusSearch-style Wikidata full-text:

```sparql
SELECT DISTINCT ?org ?orgLabel ?desc WHERE {
  ?org wdt:P17 wd:Q668 .  # India
  ?org rdfs:label ?label .
  FILTER(LANG(?label) = "hi")
  FILTER(CONTAINS(STR(?label), "सहकारी"))
  SERVICE wikibase:label { bd:serviceParam wikibase:language "hi,en". ?org rdfs:label ?orgLabel. }
} LIMIT 200
```

This catches Wikidata items labeled in Hindi that the English-language QID tree misses entirely.

Create a new `scrape_wikidata_local_text()` function that generates these per-language, per-country queries for the top 5 under-covered countries.

#### Better Use of Wikidata Language Label Service

The current `SPARQL_LANG_LIST` (line ~561) already includes 30 languages. The fix is downstream: **the SPARQL results with non-English labels need to be accepted even when the English description field is empty**. Currently, `sparql_to_candidates()` at line ~665 uses `desc` as optional but many Global South orgs have only local-language descriptions on Wikidata. The `desc` field being empty is fine; the name + QID is sufficient for ingest.

---

### 5.C Wikipedia Category Improvements

#### Add Missing Language Editions

Edit `WIKIPEDIA_LANG_EDITIONS` dict (lines ~250-259) to add:
```python
'ta': 'ta',  # Tamil — Tamil Nadu cooperatives, Sri Lanka cooperatives
'te': 'te',  # Telugu — Andhra Pradesh, Telangana
'ml': 'ml',  # Malayalam — Kerala cooperative movement (critical gap)
'kn': 'kn',  # Kannada — Karnataka, Nandini dairy coop
'ur': 'ur',  # Urdu — Pakistan cooperatives
'am': 'am',  # Amharic — Ethiopia
'yo': 'yo',  # Yoruba — SW Nigeria
'si': 'si',  # Sinhala — Sri Lanka
'ha': 'ha',  # Hausa — N Nigeria, Niger
'or': 'or',  # Odia — Odisha, India
```

Also add to `MULTILINGUAL_ORG_TERMS`:
```python
'yo': ['ẹgbẹ́ ajumọṣe', 'ẹgbẹ́ àjọ', 'ẹgbẹ́ alájọpín'],  # Yoruba cooperative terms
'ha': ['ƙungiyar haɗin gwiwa', 'ƙungiyar noma'],          # Hausa cooperative terms
'or': ['ସହକାରୀ', 'ଶ୍ରମ ସଂଘ'],                                # Odia cooperative terms
```

#### Fix India's Language Routing

Edit `COUNTRY_LANGUAGES` (line ~202):
```python
# BEFORE:
'IN':['hi','en'],

# AFTER:
'IN':['hi','bn','ta','te','mr','ml','gu','pa','kn','en'],
```

The scraper already limits to `[:2]` local languages per country (line ~805: `for lang in country_langs[:2]`). That `:2` slice is a hidden bug: **it silently discards 80% of India's relevant language editions**. Change to `:5` or make it configurable (`MAX_LANGS_PER_COUNTRY`).

#### New Category Templates for Non-English Wikipedia

`WP_CATEGORY_TEMPLATES_EN` only contains English-language patterns (lines ~272-296). But for non-English editions, the category names are in the local language. The current approach (line ~843-868) does a free-text search of the local Wikipedia's category namespace to find matching categories. This works but is fragile.

**Proposed: Per-language category templates dict:**

```python
WP_CATEGORY_TEMPLATES_LOCAL = {
    'hi': [
        'भारत की सहकारी समितियाँ',       # Cooperatives in India
        'सहकारी संस्थाएँ',               # Cooperative organizations
        'स्वयं सहायता समूह',             # Self-help groups
        'कृषि सहकारी समितियाँ',          # Agricultural cooperatives
        '{COUNTRY} की सहकारी समितियाँ',  # Cooperatives in [COUNTRY]
    ],
    'ta': [
        'கூட்டுறவு சங்கங்கள்',           # Cooperative associations
        'தமிழ்நாடு கூட்டுறவு',          # Tamil Nadu cooperatives
        'இலங்கை கூட்டுறவுகள்',           # Sri Lanka cooperatives
    ],
    'ml': [
        'കേരളത്തിലെ സഹകരണ സംഘങ്ങൾ',    # Kerala cooperative societies
        'ഇന്ത്യൻ സഹകരണ പ്രസ്ഥാനം',      # Indian cooperative movement
    ],
    'id': [
        'Koperasi di Indonesia',
        'Koperasi simpan pinjam',
        'Koperasi pertanian',
    ],
    'sw': [
        'Ushirika wa Kenya',
        'SACCOS Tanzania',
        'Ushirika wa Afrika Mashariki',
    ],
    'ja': [
        '協同組合',
        '農業協同組合',
        '生活協同組合',
        '日本の協同組合',
    ],
    'ko': [
        '협동조합',
        '대한민국의 협동조합',
        '사회적기업',
    ],
    'zh': [
        '合作社',
        '中国合作社',
        '农村合作社',
    ],
    'vi': [
        'Hợp tác xã Việt Nam',
        'Liên minh Hợp tác xã',
    ],
    'ar': [
        'جمعيات تعاونية',
        'التعاونيات في مصر',
        'الاقتصاد التضامني',
    ],
}
```

The `scrape_wikipedia_categories()` function should be extended to check `WP_CATEGORY_TEMPLATES_LOCAL` for the country's languages before falling back to the search approach.

---

### 5.D Continuous Ingest Scheduler Design

#### Current State Machine

`country_research_state.json` (maintained by `source-discovery-loop.js`):
```json
{
  "run_count": N,
  "seen": { "url-slug|url": "2026-05-23T..." },
  "strategy_cursor": N,
  "wave": 1-5+,
  "cycles_completed": N
}
```

The state machine is wave-based and runs one strategy per 30-minute invocation. It has no per-country depth tracking, no threshold-triggered deepening, and no integration with the DB count of what was actually inserted.

#### Proposed Scheduler Enhancements

**Enhanced state structure:**
```json
{
  "run_count": N,
  "wave": N,
  "cycles_completed": N,
  "strategy_cursor": N,
  "seen": {},
  "per_country": {
    "IN": {
      "db_count_at_last_check": 81,
      "last_checked": "2026-05-23T...",
      "passes_completed": 3,
      "sources_tried": ["sparql", "wikipedia_hi", "wikipedia_en"],
      "last_yield": 2,
      "depth_level": 1,
      "registry_modules_run": []
    }
  },
  "scheduler_config": {
    "thin_pass_interval_minutes": 1,
    "broad_pass_interval_minutes": 5,
    "depth_trigger_threshold": 20,
    "max_depth_level": 5
  }
}
```

**Per-country depth leveling:**

```python
def get_depth_level(country_state):
    """
    Level 1: SPARQL + English Wikipedia
    Level 2: + local-language Wikipedia
    Level 3: + local-language Wikipedia categories (direct)
    Level 4: + local-language Wikidata text search
    Level 5: + registry module (if exists)
    """
    yield_per_pass = country_state.get('last_yield', 0)
    passes = country_state.get('passes_completed', 0)
    if yield_per_pass < 5 and passes >= 2:
        return min(country_state.get('depth_level', 1) + 1, 5)
    return country_state.get('depth_level', 1)
```

**Run cadence:**
- Every 1 minute: thin-country pass (countries with < 20 orgs) — fast SPARQL only
- Every 5 minutes: broad pass (countries with 20–500 orgs) — SPARQL + Wikipedia
- Every 30 minutes: registry module runs (if available for the country)
- Every 60 minutes: deep language pass for India, Indonesia, Nigeria

**Never-repeat-work logic:**
The current `seen` dict tracks URLs found in web search results. This is fine for source-discovery-loop but the scraper has no equivalent. Add a `scraped_country_pass` tracker:

```json
"scraped_passes": {
  "IN:sparql:2026-05-23": true,
  "IN:wikipedia_hi:2026-05-23": true
}
```

Key: `{CC}:{source}:{date}`. Don't re-run a source for a country on the same day unless the DB count changed.

**Auto-deepen:**
```python
def should_deepen(cc, state, db_count):
    cs = state['per_country'].get(cc, {})
    prev_count = cs.get('db_count_at_last_check', 0)
    gain = db_count - prev_count
    if gain < 5 and cs.get('passes_completed', 0) >= 3:
        return True  # Low yield, increase depth
    return False
```

---

### 5.E Dedup Strategy Improvements

#### Current Problems

1. Exact name match: `lower(name) = ?`
2. Exact URL match after normalization
3. No abbreviation expansion
4. No transliteration normalization

#### Proposed Improvements

**1. Phonetic/abbrev pre-check (fast, before insert):**

```python
def abbreviation_expand(name):
    """Check if name could be an abbreviation of an existing org."""
    # Only trigger for ALL-CAPS names or 2-7 char names
    if not name.isupper() or len(name) > 8:
        return []
    # Search DB for orgs where initials match
    # IFFCO -> words starting with I,F,F,C,O
    letters = list(name)
    pattern = r'\b' + r'\w*\s+'.join(letters) + r'\w*\b'
    return pattern

def trigram_similarity(a, b):
    """Simple 3-gram overlap for near-match detection."""
    def trigrams(s):
        s = s.lower()
        return {s[i:i+3] for i in range(len(s)-2)}
    ta, tb = trigrams(a), trigrams(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)
```

**2. Wikidata QID as canonical dedup key:**

When a candidate has a Wikidata QID in `raw_json.wikidata_qid`, check if that QID already exists in the DB's `raw_json` field before doing name/URL matching:

```sql
SELECT id FROM organizations 
WHERE json_extract(raw_json, '$.wikidata_qid') = ?
LIMIT 1
```

This is zero-ambiguity dedup for Wikidata-sourced records. Add a DB index:
```sql
CREATE INDEX IF NOT EXISTS idx_orgs_wikidata_qid 
ON organizations(json_extract(raw_json, '$.wikidata_qid'));
```

**3. Chapter/parent disambiguation flag:**

When an org name contains `[PARENT NAME] [LOCATION]` pattern (common for cooperative federations), tag `legibility: formal` but add `raw_json.chapter_flag: true` and don't dedup against the parent federation.

**4. Script normalization for transliteration:**

For orgs with non-Latin names, store both the original-script name and a transliterated version (using `unidecode` or `transliterate` Python library). Check both against existing records:

```python
import unicodedata
def normalize_for_dedup(name):
    # Remove combining characters, normalize to NFC
    nfc = unicodedata.normalize('NFC', name)
    # Also check ASCII-folded version for Latin-script near-matches
    ascii_folded = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode()
    return nfc.lower(), ascii_folded.lower()
```

---

## 6. Implementation Sequence

**Phase 1 — Fix the active pipeline (1–2 days, highest yield per effort):**

1. **Fix `WIKIPEDIA_LANG_EDITIONS`** to add `ta, te, ml, kn, ur, am, yo, si, ha` — 30 minutes.
2. **Fix `COUNTRY_LANGUAGES['IN']`** to include full language list; change `:2` slice to `:5` — 30 minutes.
3. **Add 10 missing QIDs** to both `country-broad-scraper.py` AND `better-ingest-agent.js` ORG_CLASSES — 1 hour.
4. **Add non-Latin HARD_INCLUDE patterns** to `drip-inserter.py` for Hindi, Tamil, Bengali, Arabic, Amharic — 30 minutes.
5. **Add `WP_CATEGORY_TEMPLATES_LOCAL`** per-language category dict and query it before falling back to text search — 2 hours.
6. **Raise `better-ingest-agent.js` `maxExisting` threshold** from 3 to 100, so India/Indonesia/Nigeria are targeted — 5 minutes.

Expected yield from Phase 1 alone: several hundred new India/Indonesia/Kenya records from Wikipedia categories not currently hit.

**Phase 2 — Registry modules (1 week, massive yield):**

7. **`ingest_latam_registries.py`** — start with Ecuador SEPS API (open, documented, returns ~16,000 records). Argentina INAES CSV download. These two alone could add 2,000+ records.
8. **`ingest_africa_coops.py`** — start with Kenya SASRA (Excel download) and ICA Africa member list. Quick wins.
9. **`ingest_india_registries.py`** — NGO Darpan API pagination; FPO portal. This is the biggest lift but highest ceiling.

**Phase 3 — Scheduler hardening (ongoing):**

10. **Enhanced state machine** with per-country depth tracking.
11. **Wikidata QID index** for zero-ambiguity dedup.
12. **Trigram/abbreviation dedup layer** before insert.

**Phase 4 — East Asia and Southeast Asia (lower urgency, decent yield):**

13. **`ingest_southeast_asia.py`** — Indonesia koperasi portal, Philippine CDA.
14. **`ingest_east_asia.py`** — Japan NPO database, JCA member list.

---

## 7. Estimated Coverage Impact

| Change | Countries affected | Estimated new records |
|--------|-------------------|----------------------|
| Fix Wikipedia language editions (ta, ml, te, etc.) | India, Ethiopia, Nigeria, Sri Lanka | 200–500 |
| Fix India COUNTRY_LANGUAGES + lang slice | India | 300–800 |
| Add 10 new QIDs to SPARQL | Global (all thin countries) | 100–300 |
| Ecuador SEPS API | EC | 500–2,000 |
| Argentina INAES CSV | AR | 1,000–3,000 |
| Kenya SASRA + ICA Africa | KE, TZ, UG, RW, GH, others | 400–1,000 |
| India NGO Darpan + FPO | IN | 500–3,000 |
| Indonesia koperasi portal | ID | 200–1,000 |

**Conservative total Phase 1-3:** +5,000–12,000 records, with India going from 81 to 500+, Kenya from ~20 to 200+, Indonesia from 37 to 200+.

---

## 8. Safety Notes

Per AGENTS.md hard rules, all new ingest modules should:

1. **Default to dry-run.** Never write to DB without `--apply` flag.
2. **Preserve legibility uncertainty.** FPOs and SHGs: `legibility: formal` (they're registered). Rural informal groups found via INGO partner lists: `legibility: unknown`.
3. **Don't expose vulnerable groups.** NGO Darpan includes orgs working with migrants, survivors, and abolitionist causes. Filter by sector; do not bulk-import human rights / survivor support organizations without manual review.
4. **Rate-limit all API calls.** 1–3 second delays between requests. Respect 429 responses with exponential backoff.
5. **Source provenance.** Every record must have `source_file` pointing to the registry URL it came from, not a generic script name.
6. **No invented data.** If an API returns a name but no website, leave `website` empty. Don't construct URLs from org names.
7. **Alignment threshold.** Registry-sourced records with no description should go through the LLM filter with a supplemental prompt: `"This is a registered [FPO/cooperative/SACCO] in [COUNTRY]. Based on registration type alone, should it be included in a directory of cooperative/mutual-aid organizations?"` — this is not the same as the generic relevance prompt and will have different false-positive rates.

---

## 9. Files That Need Editing

| File | Lines | Change |
|------|-------|--------|
| `tools/country-broad-scraper.py` | ~202 | Fix `COUNTRY_LANGUAGES['IN']` |
| `tools/country-broad-scraper.py` | ~250-259 | Add `ta, te, ml, kn, ur, am, yo, si, ha` to `WIKIPEDIA_LANG_EDITIONS` |
| `tools/country-broad-scraper.py` | ~145-185 | Add 10 QIDs to `ORG_CLASSES` |
| `tools/country-broad-scraper.py` | ~805 | Change `country_langs[:2]` to `country_langs[:5]` |
| `tools/country-broad-scraper.py` | New | Add `WP_CATEGORY_TEMPLATES_LOCAL` dict |
| `tools/better-ingest-agent.js` | ~50-60 | Expand `ORG_CLASSES` to match scraper's full list |
| `tools/better-ingest-agent.js` | ~80 | Increase `maxExisting` default to 100 |
| `tools/drip-inserter.py` | ~196-210 | Add non-Latin HARD_INCLUDE patterns |
| `tools/drip-inserter.py` | ~163 | Add multilingual examples to `RELEVANCE_PROMPT` |
| New: `tools/ingest_latam_registries.py` | — | Ecuador SEPS + Argentina INAES |
| New: `tools/ingest_africa_coops.py` | — | Kenya SASRA + ICA Africa |
| New: `tools/ingest_india_registries.py` | — | NGO Darpan + FPO + NCDC |
| New: `tools/ingest_southeast_asia.py` | — | Indonesia + Philippines + Vietnam |
| New: `tools/ingest_east_asia.py` | — | Japan NPO DB + JCA + Korea |

---

## 10. What This Plan Does Not Fix

- **Wikipedia article quality for non-English-language cooperatives.** If there is no Tamil Wikipedia article about a cooperative, walking Tamil Wikipedia categories will find nothing. The registry modules fix this.
- **Wikidata coverage of informal/rural orgs.** SHGs, chamaas, tontines, and stokvels will never be on Wikidata. Only direct registry access reaches them.
- **Political suppression of cooperative data.** Some countries (Myanmar, Eritrea, Belarus) have cooperative registries that aren't accessible or where cooperative associations operate under repression. This is a real gap the pipeline cannot solve without local partners.
- **The alignment question for SHGs.** A self-help group is structurally cooperative but may not frame itself in solidarity economy language. The AGENTS.md hard rule against inventing certainty applies: if an SHG's purpose is ambiguous, `legibility: unknown` is correct.
- **False positive rate.** Adding 10,000 INAES records from Argentina means adding whatever INAES considers a "cooperative" — which may include dormant entities, pure commercial cooperatives with no community purpose, and mis-classified entities. The LLM filter helps but won't catch all of them. Budget for a manual audit pass after each registry module runs.

---

*This plan is based on direct code review of all pipeline tools as they exist on 2026-05-23. All line references are approximate; verify against current file state before editing.*
