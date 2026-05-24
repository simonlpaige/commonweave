# Commonweave: Global South Coverage Expansion Plan

**Prepared by:** Global South Coverage Specialist
**Date:** 2026-05-23
**Status:** Initial Plan. Note: The `web_search` tool was unavailable during plan creation. All URLs, API endpoints, and data portal links require verification as a first implementation step. This plan is based on synthesizing the provided regional intelligence.

---

## Part 1: Global & Cross-Regional Sources

This section covers umbrella organizations and global platforms that can provide data across multiple target regions.

### 1. International Cooperative Alliance (ICA)
- **Sources**:
    1.  **ICA Member Directory**: The ICA's primary directory consists of national-level apex organizations, federations, and unions, not individual cooperatives. This is a crucial source for identifying the main cooperative players in each country.
    2.  **World Cooperative Monitor**: An annual report produced by ICA and Euricse. It profiles the world's largest cooperatives (Top 300) and provides sectoral analysis. While focused on large enterprises, it helps identify major, economically significant co-ops.
- **Data Access**: Manual browsing of the website's member directory and parsing of the Monitor's reports (PDF/web).
- **Alignment Filter**: Low. Most members are large, traditional co-ops. The value is in identifying national federations whose own member lists might be more accessible and aligned.
- **Complexity**: Easy to access, Hard to get granular, aligned data from.

### 2. RIPESS (Intercontinental Network for the Promotion of the Social Solidarity Economy)
- **Sources**:
    1.  **RIPESS Member Networks**: Directory of continental and national SSE networks. Like the ICA, this is a source for finding secondary sources (the member lists of the national networks).
    2.  **RIPESS Resource Hub/Mapping Initiatives**: Check for any global or regional maps of SSE organizations they have published.
- **Data Access**: Website browsing.
- **Alignment Filter**: High. RIPESS members are explicitly part of the solidarity economy movement, which aligns directly with Commonweave's framework.
- **Complexity**: Medium. Requires navigating to and then investigating each national member network.

### 3. OpenStreetMap (OSM)
- **Sources**: The global, crowd-sourced map database.
- **Data Access**: **Overpass Turbo API**. This is a powerful query interface for the raw OSM dataset.
- **Implementation**:
    - Craft queries to find nodes, ways, and relations with specific tags.
    - Key tags: `office=cooperative`, `social_facility=community_centre`, `social_facility=social_centre`, `shop=greengrocer` + `organic=yes`, `landuse=allotments`.
    - Run these queries for the bounding boxes of major cities in target regions.
- **Alignment Filter**: Medium. The data is self-tagged and informal. A `community_centre` could be anything, but those in certain neighborhoods might be highly-aligned mutual aid hubs. Requires manual review or a secondary filtering layer.
- **Estimated Count**: Potentially 1,000-5,000 relevant points of interest across all target regions.
- **Complexity**: Medium. Requires expertise in the Overpass QL query language.
- **ToS/Legal**: Data is under the Open Data Commons Open Database License (ODbL). We can use it freely with attribution.

### 4. Other Global Sources
- **CIVICUS**: A global alliance of civil society organizations. Lower alignment probability than RIPESS, likely contains many traditional NGOs. Action: check their member directory for keyword filtering.
- **Global Giving**: The prompt notes an existing ingest script. Action: Run the script, focusing the query on the target regions and framework areas, and analyze the resulting coverage.

---

## Part 2: Regional Ingest Plans

### REGION 1: Southeast Asia (Indonesia, Philippines, Vietnam, Thailand, Myanmar)
- **Best Sources**:
    1.  **Indonesia - Kementerian Koperasi dan UKM**: The Ministry of Cooperatives is the primary source. Action: Locate the official `kemenkopukm.go.id` domain and search for a public data portal or "Data Koperasi" section.
    2.  **Philippines - Cooperative Development Authority (CDA)**: The government registry for Filipino co-ops. Action: Find the official `cda.gov.ph` website and look for a "Master List of Cooperatives" or a searchable database.
    3.  **Wikidata**: Query for instances of `koperasi`, `kooperatiba`, `hợp tác xã`.
- **Key Search Terms**: `koperasi` (Indonesian), `gotong-royong` (mutual aid), `kooperatiba` (Tagalog), `Bayanihan` (community spirit), `hợp tác xã` (Vietnamese), `สหกรณ์` (Thai).
- **Estimated Org Count**: 10,000+. Indonesia alone has over 100,000 registered co-ops. The key challenge is filtering.
- **Alignment Filter Approach**:
    - **Tier 1 (High Alignment)**: Orgs found through `gotong-royong` or `Bayanihan` networks.
    - **Tier 2 (Filtering Needed)**: From government registries, prioritize based on official cooperative "type" (e.g., Worker, Producer, Consumer, Community-Based) and filter names by keywords (e.g., "Sarinah," "Adil," "Makmur").
- **Implementation Complexity**: **Hard**. The sheer volume of data from government sources, combined with language barriers and likely lack of APIs, will make this a significant data engineering challenge.
- **ToS/Legal Concerns**: Public government data should be usable, but check for any specific restrictions on bulk harvesting.

### REGION 2: Sub-Saharan Africa (Nigeria, Kenya, Ethiopia, etc.)
- **Best Sources**:
    1.  **Kenya - State Department for Co-operatives**: The government body managing the registry of cooperatives and SACCOs. Action: Find the official website and look for a public list or database.
    2.  **Nigeria - Corporate Affairs Commission (CAC)**: Nigeria's company registry. Action: Investigate their public search portal; it may require per-entity searches, making bulk collection difficult.
    3.  **ICA-Africa / ICMIF**: The regional arms of the global federations. Action: Check their websites for member lists or reports on cooperatives in the region.
- **Key Search Terms**: `ushirika` (Swahili), `SACCOS` (Savings and Credit Co-op), `chama` (Swahili for group/association), `tontine`, `GIE` (Groupements d'Intérêt Économique), `egbe ajose` (Yoruba).
- **Estimated Org Count**: 5,000 - 15,000. Large numbers of SACCOs and agricultural co-ops.
- **Alignment Filter Approach**:
    - Distinguish between financial co-ops (SACCOs, credit unions) and non-financial ones (producer, housing, consumer).
    - Prioritize non-financial co-ops.
    - For financial co-ops, look for those with a community development or social mission explicitly stated.
    - Informal networks like `chama` and `tontine` are harder to find but are highly aligned with mutual aid principles.
- **Implementation Complexity**: **Medium to Hard**. Data is fragmented across many nations. Francophone West Africa (GIEs) and Anglophone East Africa (SACCOs) require different approaches.
- **ToS/Legal Concerns**: Some national registries may charge fees for data access.

### REGION 3: MENA + Central Asia
- **Best Sources**:
    1.  **Morocco - Office du Développement de la Coopération (ODCO)**: The primary government body for Moroccan cooperatives. Action: Locate the `odco.gov.ma` portal and search for their "Annuaire des coopératives."
    2.  **Turkey - Kooperatif Bilgi Sistemi (KOOPBİS)**: The e-government system for cooperatives. Action: Investigate public access to this system.
    3.  **Wikidata**: Query using Arabic, Persian, and Turkish terms.
- **Key Search Terms**: `تعاونية` (Arabic: ta'awuniyya), `اقتصاد تضامني` (solidarity economy), `kooperatif` (Turkish), `dayanışma` (solidarity), `تعاونی` (Persian: ta'avoni).
- **Estimated Org Count**: 2,000 - 5,000. Morocco is a known leader in the region. Data from Central Asia will be sparse.
- **Alignment Filter Approach**:
    - Focus on sectors outside of agriculture, which dominates the official registries. Look for housing, consumer, and worker cooperatives.
    - Research `Dayanışma` networks in Turkey, as these are often highly aligned solidarity economy actors.
- **Implementation Complexity**: **Medium**. Language and right-to-left text are technical hurdles. Data availability for Central Asia is low.
- **ToS/Legal Concerns**: Be aware of the political context; some governments may be sensitive about data on civil society organizations.

### REGION 4: East Asia (China, Japan, South Korea)
- **Best Sources**:
    1.  **Japan - National NPO Directory**: The Cabinet Office of Japan has a searchable database of registered NPOs. Action: Find this portal and assess export options.
    2.  **South Korea - Ministry of Employment and Labor / Korea Social Enterprise Promotion Agency**: These bodies manage data on social cooperatives and enterprises. Action: Find their websites and look for public data.
    3.  **Wikidata**: This is the **primary source for China** to avoid access issues. Query for QIDs related to `合作社` (cooperative), `社会企业` (social enterprise), etc.
- **Key Search Terms**: `農協`/`生協` (Japan: Nōkyō/Seikyō), `労働者協同組合` (worker co-op), `사회적 협동조합` (social co-op), `마을기업` (village enterprise), `合作社` (China: hézuòshè).
- **Estimated Org Count**: 10,000+. Japan's consumer and agricultural co-op movements are massive. South Korea has a well-defined social economy sector.
- **Alignment Filter Approach**:
    - **Japan**: Focus on consumer (`Seikyō`), worker, and NPO data over the giant agricultural (`Nōkyō`) federations. The Ibasho network is highly aligned.
    - **South Korea**: The "social cooperative" (`사회적 협동조합`) and "village enterprise" (`마을기업`) designations are strong indicators of alignment.
    - **China**: Stick to Wikidata-sourced entities that have clear descriptions matching our framework.
- **Implementation Complexity**: **Medium**. The data is structured and often online, but requires language-specific knowledge to parse and filter correctly.
- **ToS/Legal Concerns**: Direct scraping of Chinese government sites is not advised. Stick to public, international sources like Wikidata.

### REGION 5: Latin America (Mexico, Colombia, Peru, Bolivia, Ecuador, Argentina)
- **Best Sources**:
    1.  **Ecuador - Superintendencia de Economía Popular y Solidaria (SEPS)**: The prompt indicates a **PUBLIC API EXISTS**. This is the highest priority target in the region. Action: Locate the SEPS developer portal or API documentation.
    2.  **Argentina - INAES (Instituto Nacional de Asociativismo y Economía Social)**: The national registry. Action: Find the `inaes.gob.ar` website and look for their public data/registry section.
    3.  **Mexico - Registro Agrario Nacional (RAN)**: Manages data on the `ejido` system. Action: Investigate the RAN and PROCEDE datasets for publicly accessible lists of ejidos.
- **Key Search Terms**: `Economía Popular y Solidaria` (EPS), `ejido`, `cooperativa`, `empresa recuperada por sus trabajadores` (ERT), `comunidades campesinas`.
- **Estimated Org Count**: 15,000+. The EPS legal framework in Ecuador and Bolivia, plus the ejido system in Mexico and ERTs in Argentina, represent a massive and highly-aligned dataset.
- **Alignment Filter Approach**:
    - **Tier 1 (High Alignment)**: Anything from SEPS in Ecuador, ERTs in Argentina, and entities explicitly classified under "Economía Popular y Solidaria" or "Economía Social."
    - **Tier 2 (Filtering Needed)**: General cooperative registries (`SuperSolidaria` in Colombia, `INAES` in Argentina) should be filtered by type (prioritizing worker, housing, community services).
- **Implementation Complexity**: **Easy to Medium**. The existence of an API in Ecuador is a major advantage. Other countries have well-maintained web portals. This region likely offers the best return on investment.
- **ToS/Legal Concerns**: Generally low; many of these countries have legal frameworks promoting the visibility of the solidarity economy.

### REGION 6: South Asia (Pakistan, Bangladesh, Nepal, Sri Lanka)
- **Best Sources**:
    1.  **Bangladesh - Department of Cooperatives (বাংলাদেশ সমবায় অধিদপ্তর)**: The primary government registry. Action: Find the official website and search for a cooperative directory.
    2.  **Nepal - Department of Cooperatives (सहकारी विभाग)**: The government registry for Nepal. Action: Find the official website and search for public data.
    3.  **BRAC and Grameen Bank Networks**: These are massive NGOs, not government bodies. They are not co-ops, but they facilitate vast networks of community organizations, village savings groups, etc. Action: Explore their websites for publications, reports, or maps of the community groups they work with.
- **Key Search Terms**: `samity`/`সমবায়` (Bengali), `सहकारी` (Nepali), Community Forestry User Groups (CFUGs), `tola sudhar samiti` (neighborhood improvement committee).
- **Estimated Org Count**: 20,000+. The scale of BRAC, Grameen, and the CFUG movement in Nepal is immense.
- **Alignment Filter Approach**:
    - The **14,000+ CFUGs in Nepal** are highly aligned with the "Land & Housing" and "Ecological Restoration" frameworks. This is a priority dataset.
    - For government registries, filter by cooperative type.
    - For BRAC/Grameen, the challenge is that the individual groups they support may not have a formal legal identity. The data may be aggregated in reports rather than available as a raw list.
- **Implementation Complexity**: **Hard**. Similar to Southeast Asia, the scale is enormous, and the data is likely to be in non-digital or hard-to-access formats (e.g., PDFs in local languages).
- **ToS/Legal Concerns**: None anticipated for public data, but data from NGOs like BRAC may be proprietary.

---
## Part 3: Next Steps

1.  **Verification**: Assign a researcher to a time-boxed discovery sprint (1-2 weeks) to verify the URLs and data access methods for the "Best Sources" identified in each region.
2.  **Prioritization**: Based on the verification findings, prioritize the regions for implementation. **Latin America should be the top priority** due to the high likelihood of accessible, highly-aligned data (especially the SEPS API in Ecuador).
3.  **Pilot Projects**:
    - **API Pilot**: Begin immediate work on integrating the Ecuador SEPS API.
    - **Scraping Pilot**: Target the Moroccan ODCO or Argentine INAES web portals.
    - **Manual/Wikidata Pilot**: Focus on populating data for China and Japan using Wikidata queries.
4.  **Develop Alignment Classifiers**: Use the pilot data to train a simple keyword/rules-based classifier to help sort organizations from the large government registries.
