#!/usr/bin/env python3
"""
Commonweave Country Broad Scraper
==================================
Broad, thorough multi-source org ingester.

Sources:
  1. Wikidata SPARQL   - 40+ org class QIDs, extended language label service
  2. Wikipedia API     - Category member lists across language editions
  3. Wikidata Search   - CirrusSearch text search in local languages

Usage:
  python tools/country-broad-scraper.py [options]

Options:
  --apply              Write to DB (default: dry-run)
  --country CC         Process only this ISO-2 country code
  --thin-only          Only countries with < 20 existing orgs
  --all-countries      Process all countries (not just thin/unstarted)
  --max-per-country N  Max new orgs per country (default: 500)
  --max-total N        Max orgs to insert total (default: 5000)
  --sleep-ms N         Sleep between API calls in ms (default: 2500)
  --skip-sparql        Skip Wikidata SPARQL source
  --skip-wikipedia     Skip Wikipedia category source
  --skip-search        Skip Wikidata text search source
  --report-dir DIR     Where to write reports (default: data/broad_scrape_reports/)
"""

import json
import sqlite3
import sys
import time
import hashlib
import re
import os
import urllib.request
import urllib.parse
import urllib.error
from datetime import datetime, timezone

# ─── Paths ────────────────────────────────────────────────────────────────────
SCRIPT_DIR  = os.path.dirname(os.path.abspath(__file__))
ROOT        = os.path.dirname(SCRIPT_DIR)
DB_PATH     = os.path.join(ROOT, 'data', 'commonweave_directory.db')
STATE_PATH  = os.path.join(ROOT, 'data', 'country_research_state.json')
REPORT_DIR  = os.path.join(ROOT, 'data', 'broad_scrape_reports')

# ─── CLI flags ────────────────────────────────────────────────────────────────
def flag(name): return name in sys.argv
def opt(name, default):
    try: i = sys.argv.index(name); return sys.argv[i+1]
    except (ValueError, IndexError): return default

APPLY           = flag('--apply')
ONLY_COUNTRY    = opt('--country', None)
THIN_ONLY       = flag('--thin-only')
ALL_COUNTRIES   = flag('--all-countries')
MAX_PER_COUNTRY = int(opt('--max-per-country', '500'))
MAX_TOTAL       = int(opt('--max-total', '5000'))
SLEEP_MS        = int(opt('--sleep-ms', '2500'))
SKIP_SPARQL     = flag('--skip-sparql')
SKIP_WIKIPEDIA  = flag('--skip-wikipedia')
SKIP_SEARCH     = flag('--skip-search')
REPORT_DIR_OPT  = opt('--report-dir', REPORT_DIR)

WIKIDATA_SPARQL  = 'https://query.wikidata.org/sparql'
WIKIDATA_SEARCH  = 'https://www.wikidata.org/w/api.php'
WIKIPEDIA_API    = 'https://{lang}.wikipedia.org/w/api.php'
USER_AGENT       = 'CommonweaveOrgScraper/1.0 (https://commonweave.earth; research tool)'

FEEDBACK_PATH    = os.path.join(ROOT, 'data', 'scraper-feedback.json')
QUEUE_PATH       = os.path.join(ROOT, 'data', 'ingest_queue.json')

# Additional flags
DRIP_MODE        = flag('--drip')          # write candidates to queue instead of DB
DRIP_RATE        = int(opt('--drip-rate', '1'))  # target inserts/minute in drip mode

# ─── ISO-2 -> Wikidata country QID ────────────────────────────────────────────
COUNTRY_QID = {
    'AF':'Q889','AL':'Q222','DZ':'Q262','AD':'Q228','AO':'Q916','AG':'Q781','AR':'Q414',
    'AM':'Q399','AU':'Q408','AT':'Q40','AZ':'Q227','BS':'Q778','BH':'Q398','BD':'Q902',
    'BB':'Q244','BY':'Q184','BE':'Q31','BZ':'Q242','BJ':'Q962','BT':'Q917','BO':'Q750',
    'BA':'Q225','BW':'Q963','BR':'Q155','BN':'Q921','BG':'Q219','BF':'Q965','BI':'Q967',
    'CV':'Q1011','KH':'Q424','CM':'Q1009','CA':'Q16','CF':'Q929','TD':'Q657','CL':'Q298',
    'CN':'Q148','CO':'Q739','KM':'Q970','CG':'Q971','CD':'Q974','CR':'Q800','CI':'Q1008',
    'HR':'Q224','CU':'Q241','CY':'Q229','CZ':'Q213','DK':'Q35','DJ':'Q977','DM':'Q784',
    'DO':'Q786','EC':'Q736','EG':'Q79','SV':'Q792','GQ':'Q983','ER':'Q986','EE':'Q191',
    'SZ':'Q1050','ET':'Q115','FJ':'Q712','FI':'Q33','FR':'Q142','GA':'Q1000','GM':'Q1005',
    'GE':'Q230','DE':'Q183','GH':'Q117','GR':'Q41','GD':'Q769','GT':'Q774','GN':'Q1006',
    'GW':'Q1007','GY':'Q734','HT':'Q790','HN':'Q783','HU':'Q28','IS':'Q189','IN':'Q668',
    'ID':'Q252','IR':'Q794','IQ':'Q796','IE':'Q27','IL':'Q801','IT':'Q38','JM':'Q766',
    'JP':'Q17','JO':'Q810','KZ':'Q232','KE':'Q114','KI':'Q710','KP':'Q423','KR':'Q884',
    'KW':'Q817','KG':'Q813','LA':'Q819','LV':'Q211','LB':'Q822','LS':'Q1013','LR':'Q1014',
    'LY':'Q1016','LI':'Q347','LT':'Q37','LU':'Q32','MG':'Q1019','MW':'Q1020','MY':'Q833',
    'MV':'Q826','ML':'Q912','MT':'Q233','MH':'Q709','MR':'Q1025','MU':'Q1027','MX':'Q96',
    'FM':'Q702','MD':'Q217','MC':'Q235','MN':'Q711','ME':'Q236','MA':'Q1028','MZ':'Q1029',
    'MM':'Q836','NA':'Q1030','NR':'Q697','NP':'Q837','NL':'Q55','NZ':'Q664','NI':'Q811',
    'NE':'Q1032','NG':'Q1033','NO':'Q20','OM':'Q842','PK':'Q843','PW':'Q695','PA':'Q804',
    'PG':'Q691','PY':'Q733','PE':'Q419','PH':'Q928','PL':'Q36','PT':'Q45','QA':'Q846',
    'RO':'Q218','RU':'Q159','RW':'Q1037','KN':'Q763','LC':'Q760','VC':'Q757','WS':'Q683',
    'SM':'Q238','ST':'Q1039','SA':'Q851','SN':'Q1041','RS':'Q403','SC':'Q1042','SL':'Q1044',
    'SG':'Q334','SK':'Q214','SI':'Q215','SB':'Q685','SO':'Q1045','ZA':'Q258','SS':'Q958',
    'ES':'Q29','LK':'Q854','SD':'Q1049','SR':'Q730','SE':'Q34','CH':'Q39','SY':'Q858',
    'TW':'Q865','TJ':'Q863','TZ':'Q924','TH':'Q869','TL':'Q574','TG':'Q945','TO':'Q678',
    'TT':'Q754','TN':'Q948','TR':'Q43','TM':'Q874','TV':'Q672','UG':'Q1036','UA':'Q212',
    'AE':'Q878','GB':'Q145','US':'Q30','UY':'Q77','UZ':'Q265','VU':'Q686','VE':'Q717',
    'VN':'Q881','YE':'Q805','ZM':'Q953','ZW':'Q954','MK':'Q221','XK':'Q1246',
}

# Primary languages spoken in each country (ISO 639-1)
COUNTRY_LANGUAGES = {
    'AF':['ps','da'],'AL':['sq'],'DZ':['ar','fr'],'AO':['pt'],'AR':['es'],'AM':['hy'],
    'AU':['en'],'AT':['de'],'AZ':['az'],'BD':['bn'],'BE':['nl','fr','de'],'BJ':['fr'],
    'BO':['es','qu','ay'],'BA':['bs','hr','sr'],'BR':['pt'],'BG':['bg'],'BF':['fr'],
    'BI':['fr','rn'],'KH':['km'],'CM':['fr','en'],'CA':['en','fr'],'CF':['fr','sg'],
    'TD':['fr','ar'],'CL':['es'],'CN':['zh'],'CO':['es'],'CG':['fr'],'CR':['es'],
    'CI':['fr'],'HR':['hr'],'CU':['es'],'CZ':['cs'],'DK':['da'],'DO':['es'],
    'EC':['es'],'EG':['ar'],'SV':['es'],'ET':['am'],'FI':['fi','sv'],'FR':['fr'],
    'GA':['fr'],'GE':['ka'],'DE':['de'],'GH':['en'],'GR':['el'],'GT':['es'],
    'GN':['fr'],'GY':['en'],'HT':['ht','fr'],'HN':['es'],'HU':['hu'],
    'IN':['hi','en','ta','te','kn','ml','mr','gu','pa','bn','or'],  # 11 languages - India expansion
    'ID':['id'],'IQ':['ar','ku'],'IE':['en','ga'],'IL':['he','ar'],'IT':['it'],
    'JM':['en'],'JP':['ja'],'JO':['ar'],'KZ':['kk','ru'],'KE':['sw','en'],
    'KR':['ko'],'KW':['ar'],'KG':['ky','ru'],'LA':['lo'],'LB':['ar','fr'],
    'LR':['en'],'LY':['ar'],'LT':['lt'],'LV':['lv'],'MG':['mg','fr'],
    'MW':['ny','en'],'MY':['ms'],'ML':['fr'],'MR':['ar','fr'],'MX':['es'],
    'MD':['ro'],'MN':['mn'],'MA':['ar','fr','ber'],'MZ':['pt'],'MM':['my'],
    'NA':['en','af'],'NP':['ne'],'NL':['nl'],'NZ':['en','mi'],'NI':['es'],
    'NE':['fr'],'NG':['en'],'NO':['no'],'PK':['ur','en'],'PA':['es'],'PG':['en','tok'],
    'PY':['es','gn'],'PE':['es'],'PH':['tl','en'],'PL':['pl'],'PT':['pt'],
    'RO':['ro'],'RU':['ru'],'RW':['rw','fr','en'],'SN':['fr'],'RS':['sr'],
    'SL':['en'],'ZA':['zu','xh','af','en'],'SS':['en'],'ES':['es','ca','eu','gl'],
    'LK':['si','ta'],'SD':['ar'],'SR':['nl'],'SE':['sv'],'CH':['de','fr','it'],
    'SY':['ar'],'TW':['zh'],'TZ':['sw','en'],'TH':['th'],'TL':['pt','tet'],
    'TG':['fr'],'TN':['ar','fr'],'TR':['tr'],'TM':['tk'],'UG':['en','sw'],
    'UA':['uk'],'GB':['en'],'US':['en'],'UY':['es'],'UZ':['uz'],'VE':['es'],
    'VN':['vi'],'YE':['ar'],'ZM':['en'],'ZW':['en','sn','nd'],
}

# ─── Org Classes (40+) ────────────────────────────────────────────────────────
# Each has: qid (Wikidata QID), label, model_type (maps to DB column), framework_area
ORG_CLASSES = [
    # Cooperatives
    {'qid':'Q4539',    'label':'cooperative',              'model':'cooperative',            'area':'cooperatives'},
    {'qid':'Q1164282', 'label':'worker cooperative',       'model':'worker_cooperative',     'area':'cooperatives'},
    {'qid':'Q1120762', 'label':'agricultural cooperative', 'model':'agricultural_cooperative','area':'food_systems'},
    {'qid':'Q16970192','label':'consumer cooperative',     'model':'consumer_cooperative',   'area':'cooperatives'},
    {'qid':'Q1129318', 'label':'housing cooperative',      'model':'housing_cooperative',    'area':'housing_land'},
    {'qid':'Q1365976', 'label':'credit union',             'model':'credit_union',           'area':'cooperatives'},
    {'qid':'Q215380',  'label':'cooperative bank',         'model':'cooperative_bank',       'area':'cooperatives'},
    {'qid':'Q2738039', 'label':'social cooperative',       'model':'social_cooperative',     'area':'cooperatives'},
    {'qid':'Q1748779', 'label':'community interest company','model':'community_interest_co', 'area':'cooperatives'},
    # Mutual aid & friendly societies
    {'qid':'Q23901820','label':'mutual aid society',       'model':'mutual_aid',             'area':'universal_sufficiency'},
    {'qid':'Q2671529', 'label':'friendly society',         'model':'friendly_society',       'area':'universal_sufficiency'},
    {'qid':'Q6030596', 'label':'mutual organization',      'model':'mutual_organization',    'area':'universal_sufficiency'},
    {'qid':'Q1778766', 'label':'building society',         'model':'building_society',       'area':'housing_land'},
    # Land commons
    {'qid':'Q1371819', 'label':'community land trust',     'model':'land_trust',             'area':'land_commons'},
    {'qid':'Q1066739', 'label':'community-supported agriculture','model':'csa',              'area':'food_systems'},
    # Social enterprise & solidarity economy
    {'qid':'Q1750854', 'label':'social enterprise',        'model':'social_enterprise',      'area':'solidarity_economy'},
    # Civil society & unions
    {'qid':'Q414147',  'label':'trade union',              'model':'labor_union',            'area':'democratic_sovereignty'},
    {'qid':'Q163740',  'label':'nonprofit organization',   'model':'nonprofit',              'area':'universal_sufficiency'},
    {'qid':'Q613107',  'label':'foundation',               'model':'foundation',             'area':'universal_sufficiency'},
    {'qid':'Q157031',  'label':'private foundation',       'model':'foundation',             'area':'universal_sufficiency'},
    {'qid':'Q4232932', 'label':'environmental organization','model':'ecological_commons',    'area':'ecological_equilibrium'},
    # Community resources
    {'qid':'Q726551',  'label':'food bank',                'model':'mutual_aid',             'area':'universal_sufficiency'},
    {'qid':'Q180253',  'label':'community centre',         'model':'civic_commons',          'area':'democratic_sovereignty'},
    {'qid':'Q178790',  'label':'microfinance institution', 'model':'microfinance',           'area':'cooperatives'},
    {'qid':'Q4287745', 'label':'time bank',                'model':'time_bank',              'area':'solidarity_economy'},
    {'qid':'Q1058645', 'label':'community garden',         'model':'food_commons',           'area':'food_systems'},
    # Healthcare & education commons
    {'qid':'Q1078765', 'label':'community health center',  'model':'health_commons',         'area':'universal_sufficiency'},
    {'qid':'Q728509',  'label':'folk high school',         'model':'education_commons',      'area':'universal_sufficiency'},
    # Indigenous & traditional
    {'qid':'Q63489204','label':'indigenous community organization','model':'indigenous_commons','area':'democratic_sovereignty'},
    # Savings & finance commons
    {'qid':'Q6882932', 'label':'savings bank',             'model':'savings_bank',           'area':'cooperatives'},
    # Networks & federations
    {'qid':'Q15936229','label':'federation of cooperatives','model':'federation',            'area':'cooperatives'},
    # India-focused QIDs (high-yield for Global South expansion)
    {'qid':'Q1002854', 'label':'self-help group',              'model':'mutual_aid',             'area':'cooperatives'},
    {'qid':'Q3491321', 'label':'farmer producer organization', 'model':'agricultural_cooperative','area':'food_systems'},
    {'qid':'Q4182765', 'label':'primary cooperative society',  'model':'cooperative',            'area':'cooperatives'},
    {'qid':'Q1414816', 'label':'cooperative society',          'model':'cooperative',            'area':'cooperatives'},
    # Global South additions
    {'qid':'Q1378988', 'label':'SACCO',                        'model':'credit_union',           'area':'cooperatives'},
    {'qid':'Q2122698', 'label':'community development finance institution','model':'microfinance','area':'cooperatives'},
    {'qid':'Q5357980', 'label':'employee stock ownership plan','model':'worker_cooperative',    'area':'cooperatives'},
    {'qid':'Q56360284','label':'solidarity cooperative',       'model':'social_cooperative',    'area':'cooperatives'},
    {'qid':'Q4539',    'label':'producers cooperative',        'model':'agricultural_cooperative','area':'food_systems'},
    {'qid':'Q2556957', 'label':'ejido',                        'model':'indigenous_commons',     'area':'housing_land'},
    {'qid':'Q193727',  'label':'commune',                      'model':'civic_commons',          'area':'democratic_sovereignty'},
    {'qid':'Q1539532', 'label':'participatory budgeting',      'model':'participatory_democracy','area':'democratic_sovereignty'},
    {'qid':'Q7224673', 'label':'panchayati raj institution',   'model':'participatory_democracy','area':'democratic_sovereignty'},
    {'qid':'Q2831984', 'label':'community forest',             'model':'ecological_commons',     'area':'ecological_equilibrium'},
    {'qid':'Q20826522','label':'community health worker',      'model':'health_commons',         'area':'universal_sufficiency'},
    {'qid':'Q3002294', 'label':'waqf',                         'model':'indigenous_commons',     'area':'housing_land'},
    {'qid':'Q189004',  'label':'intentional community',        'model':'civic_commons',          'area':'democratic_sovereignty'},
    {'qid':'Q15605736','label':'social economy organization',  'model':'social_enterprise',      'area':'solidarity_economy'},
]

# ─── Multilingual org-type search terms (60+ languages) ──────────────────────
# Used for Wikipedia category search and CirrusSearch text queries.
# Format: lang_code -> list of terms to try
MULTILINGUAL_ORG_TERMS = {
    'af': ['koöperasie', 'kooperasie', 'onderlinge hulp', 'vakbond'],
    'am': ['ህብረት ሥራ', 'ተራዳዳሪ ማህበር', 'ሕብረት'],
    'ar': ['تعاونية', 'جمعية تعاونية', 'نقابة', 'تعاون متبادل', 'اتحاد', 'جمعية خيرية'],
    'az': ['kooperativ', 'həmkarlar ittifaqı', 'qarşılıqlı yardım'],
    'be': ['кааператыў', 'узаемадапамога', 'прафсаюз'],
    'bg': ['кооператив', 'кооперация', 'профсъюз', 'взаимопомощ'],
    'bn': ['সমবায়', 'সমবায় সমিতি', 'শ্রমিক ইউনিয়ন', 'পারস্পরিক সহায়তা'],
    'ca': ['cooperativa', 'cooperativisme', 'sindicat', 'ajuda mútua'],
    'cs': ['družstvo', 'odborový svaz', 'vzájemná pomoc'],
    'cy': ['menter gydweithredol', 'undeb llafur', 'cymorth cyffredin'],
    'da': ['andelsforening', 'kooperativ', 'fagforening', 'gensidig hjælp'],
    'de': ['Genossenschaft', 'Kooperative', 'Gewerkschaft', 'gegenseitige Hilfe', 'Verein',
           'Wohlfahrtsverband', 'Bürgerinitiative', 'Selbsthilfegruppe'],
    'el': ['συνεταιρισμός', 'συνδικάτο', 'αλληλοβοήθεια', 'κοινωνική επιχείρηση'],
    'en': ['cooperative', 'co-op', 'credit union', 'mutual aid', 'trade union', 'community land trust',
           'social enterprise', 'friendly society', 'building society'],
    'eo': ['kooperativo', 'laboristaro', 'reciproka helpo'],
    'es': ['cooperativa', 'sindicato', 'ayuda mutua', 'economía solidaria', 'empresa social',
           'cooperativismo', 'mutualidad', 'sociedad laboral', 'caja de crédito'],
    'et': ['ühistu', 'ametiühing', 'vastastikune abi'],
    'eu': ['kooperatiba', 'sindikatu', 'laguntza elkarrekikoa'],
    'fa': ['تعاونی', 'صندوق تعاون', 'اتحادیه کارگری', 'سازمان مردم‌نهاد'],
    'fi': ['osuuskunta', 'ammattiliitto', 'keskinäinen apu', 'yhteisötalous'],
    'fr': ['coopérative', 'syndicat', 'aide mutuelle', 'entreprise sociale', 'société coopérative',
           'SCOP', 'SCIC', 'mutualité', 'société mutuelle', 'crédit coopératif'],
    'ga': ['comharchumann', 'ceardchumann', 'cumann frithpháirtíochta'],
    'gl': ['cooperativa', 'sindicato', 'axuda mutua'],
    'gu': ['સહકારી', 'મજૂર સંઘ', 'પરસ્પર સહાય'],
    'he': ['אגודה שיתופית', 'הסתדרות', 'עזרה הדדית', 'ארגון אזרחי'],
    'hi': ['सहकारी', 'सहकारी समिति', 'श्रमिक संघ', 'परस्पर सहायता', 'स्वयं सहायता'],
    'hr': ['zadruga', 'sindikat', 'uzajamna pomoć'],
    'hu': ['szövetkezet', 'szakszervezet', 'kölcsönös segítség'],
    'hy': ['կոոպերատիվ', 'արհմիություն', 'փոխօգնություն'],
    'id': ['koperasi', 'serikat pekerja', 'gotong royong', 'lembaga sosial'],
    'is': ['samvinnufélag', 'verkalýðsfélag', 'gagnkvæm hjálp'],
    'it': ['cooperativa', 'sindacato', 'mutuo soccorso', 'impresa sociale',
           'cooperativa sociale', 'mutua'],
    'ja': ['協同組合', '農業協同組合', '生活協同組合', '労働者協同組合', '信用組合',
           'ユニオン', '労働組合', '共済組合', '非営利組織', '相互扶助'],
    'ka': ['კოოპერატივი', 'პროფკავშირი', 'ურთიერთდახმარება'],
    'kk': ['кооператив', 'кәсіподақ', 'өзара көмек'],
    'km': ['សហករណ៍', 'សហភាពពលកម្ម', 'ជំនួយរួម'],
    'kn': ['ಸಹಕಾರಿ', 'ಕಾರ್ಮಿಕ ಸಂಘ', 'ಪರಸ್ಪರ ಸಹಾಯ'],
    'ko': ['협동조합', '신용협동조합', '노동조합', '상호부조', '사회적기업'],
    'ky': ['кооператив', 'кесиптик союз', 'өз ара жардам'],
    'lo': ['ສະຫະກອນ', 'ສະຫະພາບ', 'ການຊ່ວຍເຫຼືອຊຶ່ງກັນ'],
    'lt': ['kooperatyvas', 'profesinė sąjunga', 'savitarpio pagalba'],
    'lv': ['kooperatīvs', 'arodbiedrība', 'savstarpēja palīdzība'],
    'mk': ['задруга', 'синдикат', 'взаемна помош'],
    'ml': ['കോഓപ്പറേറ്റീവ്', 'തൊഴിലാളി യൂണിയൻ', 'പരസ്പര സഹായം'],
    'mn': ['хоршоо', 'үйлдвэрчний эвлэл', 'харилцан туслалцаа'],
    'mr': ['सहकारी', 'कामगार संघटना', 'परस्पर मदत'],
    'ms': ['koperasi', 'kesatuan sekerja', 'bantuan bersama', 'pertubuhan sosial'],
    'my': ['ပူးပေါင်းဆောင်ရွက်ရေးအဖွဲ့', 'အလုပ်သမားသမဂ္ဂ'],
    'ne': ['सहकारी', 'श्रमिक संघ', 'परस्पर सहायता'],
    'nl': ['coöperatie', 'vakbond', 'onderlinge hulp', 'sociale onderneming', 'gemeenschapsbedrijf'],
    'no': ['samvirkeforetak', 'fagforening', 'gjensidig hjelp', 'kooperativ'],
    'pa': ['ਸਹਿਕਾਰੀ', 'ਮਜ਼ਦੂਰ ਯੂਨੀਅਨ', 'ਆਪਸੀ ਸਹਾਇਤਾ'],
    'pl': ['spółdzielnia', 'związek zawodowy', 'wzajemna pomoc', 'przedsiębiorstwo społeczne'],
    'pt': ['cooperativa', 'sindicato', 'ajuda mútua', 'empresa social', 'OSCIP',
           'sociedade cooperativa', 'mútua', 'associação'],
    'ro': ['cooperativă', 'sindicat', 'ajutor mutual', 'întreprindere socială'],
    'ru': ['кооператив', 'профсоюз', 'взаимопомощь', 'социальное предприятие', 'артель'],
    'si': ['සමුපකාර', 'කම්කරු සංගමය', 'අන්‍යෝන්‍ය සහාය'],
    'sk': ['družstvo', 'odborový zväz', 'vzájomná pomoc'],
    'sl': ['zadruga', 'sindikat', 'vzajemna pomoč'],
    'sq': ['kooperativë', 'sindikatë', 'ndihmë reciproke'],
    'sr': ['задруга', 'синдикат', 'узајамна помоћ'],
    'sv': ['kooperativ', 'fackförening', 'ömsesidig hjälp', 'andelsförening'],
    'sw': ['ushirika', 'chama cha wafanyakazi', 'msaada wa pamoja'],
    'ta': ['கூட்டுறவு', 'தொழிலாளர் சங்கம்', 'பரஸ்பர உதவி'],
    'te': ['సహకార సంఘం', 'కార్మిక సంఘం', 'పరస్పర సహాయం'],
    'th': ['สหกรณ์', 'สหภาพแรงงาน', 'ความช่วยเหลือซึ่งกันและกัน'],
    'tl': ['kooperatiba', 'unyon ng manggagawa', 'tulong-tulungan'],
    'tr': ['kooperatif', 'sendika', 'dayanışma ekonomisi', 'karşılıklı yardım'],
    'uk': ['кооператив', 'профспілка', 'взаємодопомога', 'соціальне підприємство'],
    'ur': ['کوآپریٹو', 'مزدور یونین', 'باہمی امداد'],
    'uz': ['kooperativ', 'kasaba uyushmasi', 'o\'zaro yordam'],
    'vi': ['hợp tác xã', 'công đoàn', 'hỗ trợ lẫn nhau', 'doanh nghiệp xã hội'],
    'zh': ['合作社', '信用合作社', '工会', '互助', '非营利组织', '社会企业', '农村合作社'],
    'zu': ['ikooperative', 'inyunyana yabasebenzi'],
}

# Country-specific legal forms (often used as search terms in local registries/Wikipedia)
COUNTRY_LEGAL_FORMS = {
    'AU': ['cooperative', 'credit union', 'mutual', 'registered charity', 'incorporated association'],
    'AT': ['Genossenschaft', 'Verein', 'GmbH gemeinnützig', 'Gegenseitigkeitsverein'],
    'BE': ['coopérative', 'ASBL', 'société coopérative', 'mutualité', 'coöperatieve vennootschap'],
    'BR': ['cooperativa', 'OSCIP', 'OS', 'associação', 'fundação', 'Economia Solidária'],
    'CA': ['cooperative', 'credit union', 'caisse populaire', 'nonprofit', 'charity'],
    'CL': ['cooperativa', 'mutualidad', 'empresa social'],
    'CN': ['合作社', '农村合作社', '信用合作社', '非营利机构'],
    'CO': ['cooperativa', 'economía solidaria', 'entidades sin ánimo de lucro'],
    'DE': ['Genossenschaft eG', 'Verein e.V.', 'gGmbH', 'Sozialunternehmen', 'Sparkasse'],
    'ES': ['cooperativa', 'sociedad laboral', 'mutualidad', 'empresa social'],
    'FR': ['SCOP', 'SCIC', 'coopérative', 'mutuelle', 'association loi 1901', 'SEL', 'AMAP'],
    'GB': ['CIC', 'Community Interest Company', 'IPS', 'friendly society', 'credit union',
           'cooperative', 'building society', 'charity'],
    'IN': ['cooperative society', 'PACS', 'FPO', 'SHG', 'Amul', 'IFFCO', 'Grameen'],
    'IT': ['cooperativa', 'cooperativa sociale', 'mutua', 'associazione di promozione sociale'],
    'JP': ['協同組合', '農協', 'JA', '生協', '労協', '信用組合', '共済'],
    'KE': ['cooperative', 'SACCO', 'chama', 'merry-go-round'],
    'MX': ['cooperativa', 'sociedad cooperativa', 'ejido'],
    'NL': ['coöperatie', 'vereniging', 'stichting', 'broodfonds'],
    'PL': ['spółdzielnia', 'spółdzielnia socjalna', 'towarzystwo ubezpieczeń wzajemnych'],
    'PT': ['cooperativa', 'IPSS', 'misericórdia', 'mutualidade'],
    'RU': ['кооператив', 'артель', 'потребительское общество', 'профсоюз'],
    'SE': ['kooperativ', 'ekonomisk förening', 'folkrörelse', 'andelsförening'],
    'TZ': ['SACCOS', 'cooperative', 'chama', 'kilimo mseto'],
    'US': ['cooperative', 'credit union', 'L3C', 'worker cooperative', '501c3', 'mutual benefit'],
    'ZA': ['cooperative', 'stokvel', 'burial society', 'stokvels'],
}

# Wikipedia editions to search per country language
WIKIPEDIA_LANG_EDITIONS = {
    'fr': 'fr', 'de': 'de', 'es': 'es', 'pt': 'pt', 'it': 'it', 'nl': 'nl',
    'pl': 'pl', 'sv': 'sv', 'ru': 'ru', 'ja': 'ja', 'ko': 'ko', 'zh': 'zh',
    'ar': 'ar', 'tr': 'tr', 'fa': 'fa', 'hi': 'hi', 'bn': 'bn', 'vi': 'vi',
    'id': 'id', 'ms': 'ms', 'th': 'th', 'uk': 'uk', 'cs': 'cs', 'ro': 'ro',
    'hu': 'hu', 'ca': 'ca', 'da': 'da', 'fi': 'fi', 'no': 'no', 'bg': 'bg',
    'sk': 'sk', 'hr': 'hr', 'sr': 'sr', 'sl': 'sl', 'lt': 'lt', 'lv': 'lv',
    'et': 'et', 'he': 'he', 'sw': 'sw', 'el': 'el', 'eu': 'eu', 'gl': 'gl',
    # Indian language editions (high-priority expansion)
    'ta': 'ta',   # Tamil - 55k+ civil society articles
    'te': 'te',   # Telugu
    'kn': 'kn',   # Kannada
    'ml': 'ml',   # Malayalam - Kerala cooperative culture
    'mr': 'mr',   # Marathi - large Wikipedia edition
    'gu': 'gu',   # Gujarati - Amul/GCMMF heartland
    'pa': 'pa',   # Punjabi
    'or': 'or',   # Odia
    # Other high-value additions
    'tl': 'tl',   # Tagalog/Filipino
    'yo': 'yo',   # Yoruba
    'am': 'am',   # Amharic
    'ne': 'ne',   # Nepali
    'si': 'si',   # Sinhala
    'ur': 'ur',   # Urdu
    'my': 'my',   # Burmese
    'km': 'km',   # Khmer
}

# Wikipedia category name templates in various languages
# {COUNTRY} is replaced with the English country name
# {CCOUNTRY} is replaced with the localized country name when known
WP_CATEGORY_TEMPLATES_EN = [
    'Cooperatives in {COUNTRY}',
    'Credit unions in {COUNTRY}',
    'Trade unions in {COUNTRY}',
    'Labour unions in {COUNTRY}',
    'Mutual aid societies in {COUNTRY}',
    'Community land trusts in {COUNTRY}',
    'Social enterprises in {COUNTRY}',
    'Nonprofit organizations in {COUNTRY}',
    'Non-governmental organizations in {COUNTRY}',
    'Environmental organizations in {COUNTRY}',
    'Food banks in {COUNTRY}',
    'Community organizations in {COUNTRY}',
    'Charities in {COUNTRY}',
    'Worker cooperatives in {COUNTRY}',
    'Agricultural cooperatives in {COUNTRY}',
    'Housing cooperatives in {COUNTRY}',
    'Consumer cooperatives in {COUNTRY}',
    'Credit cooperatives in {COUNTRY}',
    'Friendly societies in {COUNTRY}',
    'Building societies in {COUNTRY}',
    'Community foundations in {COUNTRY}',
    # NOTE: 'Social movements' removed - too broad, pulls in campaigns/protests/uprisings
    'Civil society organizations in {COUNTRY}',
    'Foundations in {COUNTRY}',
    # Cooperative-economy specifics (broader coverage)
    'Solidarity economy in {COUNTRY}',
    'Community supported agriculture in {COUNTRY}',
    'Community energy in {COUNTRY}',
    'Participatory democracy in {COUNTRY}',
    'Self-help groups in {COUNTRY}',
    'Microfinance in {COUNTRY}',
    'Fair trade organizations in {COUNTRY}',
    'Cooperative banks in {COUNTRY}',
]

# English country names (for Wikipedia category construction)
COUNTRY_NAMES_EN = {
    'AF':'Afghanistan','AL':'Albania','DZ':'Algeria','AO':'Angola','AR':'Argentina',
    'AM':'Armenia','AU':'Australia','AT':'Austria','AZ':'Azerbaijan','BD':'Bangladesh',
    'BE':'Belgium','BJ':'Benin','BO':'Bolivia','BA':'Bosnia and Herzegovina','BR':'Brazil',
    'BG':'Bulgaria','BF':'Burkina Faso','BI':'Burundi','KH':'Cambodia','CM':'Cameroon',
    'CA':'Canada','CF':'Central African Republic','TD':'Chad','CL':'Chile','CN':'China',
    'CO':'Colombia','CG':'Republic of the Congo','CR':'Costa Rica','CI':'Ivory Coast',
    'HR':'Croatia','CU':'Cuba','CZ':'Czech Republic','DK':'Denmark','DO':'Dominican Republic',
    'EC':'Ecuador','EG':'Egypt','SV':'El Salvador','ET':'Ethiopia','FI':'Finland',
    'FR':'France','GA':'Gabon','GE':'Georgia','DE':'Germany','GH':'Ghana','GR':'Greece',
    'GT':'Guatemala','GN':'Guinea','GY':'Guyana','HT':'Haiti','HN':'Honduras','HU':'Hungary',
    'IN':'India','ID':'Indonesia','IQ':'Iraq','IE':'Ireland','IL':'Israel','IT':'Italy',
    'JM':'Jamaica','JP':'Japan','JO':'Jordan','KZ':'Kazakhstan','KE':'Kenya','KR':'South Korea',
    'KW':'Kuwait','KG':'Kyrgyzstan','LA':'Laos','LB':'Lebanon','LR':'Liberia','LY':'Libya',
    'LT':'Lithuania','LV':'Latvia','MG':'Madagascar','MW':'Malawi','MY':'Malaysia',
    'ML':'Mali','MR':'Mauritania','MX':'Mexico','MD':'Moldova','MN':'Mongolia',
    'MA':'Morocco','MZ':'Mozambique','MM':'Myanmar','NA':'Namibia','NP':'Nepal',
    'NL':'Netherlands','NZ':'New Zealand','NI':'Nicaragua','NE':'Niger','NG':'Nigeria',
    'NO':'Norway','PK':'Pakistan','PA':'Panama','PG':'Papua New Guinea','PY':'Paraguay',
    'PE':'Peru','PH':'Philippines','PL':'Poland','PT':'Portugal','RO':'Romania',
    'RU':'Russia','RW':'Rwanda','SN':'Senegal','RS':'Serbia','SL':'Sierra Leone',
    'ZA':'South Africa','SS':'South Sudan','ES':'Spain','LK':'Sri Lanka','SD':'Sudan',
    'SR':'Suriname','SE':'Sweden','CH':'Switzerland','SY':'Syria','TW':'Taiwan',
    'TZ':'Tanzania','TH':'Thailand','TG':'Togo','TN':'Tunisia','TR':'Turkey',
    'TM':'Turkmenistan','UG':'Uganda','UA':'Ukraine','GB':'United Kingdom','US':'United States',
    'UY':'Uruguay','UZ':'Uzbekistan','VE':'Venezuela','VN':'Vietnam','YE':'Yemen',
    'ZM':'Zambia','ZW':'Zimbabwe',
}

# ─── Utilities ────────────────────────────────────────────────────────────────

def now_iso():
    return datetime.now(timezone.utc).isoformat()

def sleep_s(ms=SLEEP_MS):
    time.sleep(ms / 1000)

def sha_id(s):
    return hashlib.sha1(s.encode()).hexdigest()[:16]

def norm_url(url):
    """Normalize URL for dedup comparison."""
    if not url:
        return ''
    u = url.lower().strip()
    u = re.sub(r'^https?://(www\.)?', '', u)
    u = u.rstrip('/')
    return u

def load_json(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default

def save_json(path, data):
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write('\n')

# ─── Feedback tracker ────────────────────────────────────────────────────────

def load_feedback():
    return load_json(FEEDBACK_PATH, {
        'version': 1,
        'sources': {},
        'classes': {},
        'countries': {},
        'patterns': {
            'high_yield_countries': [],
            'zero_yield_countries': [],
            'high_yield_classes': [],
            'best_wp_categories': [],
        },
        'updated_at': now_iso(),
    })

def record_country_results(fb, cc, country_name, results_by_source):
    """Record per-country, per-source, per-class yield to feedback file."""
    # Defensive: ensure pattern keys exist regardless of feedback file vintage
    p = fb.setdefault('patterns', {})
    p.setdefault('high_yield_countries', [])
    p.setdefault('zero_yield_countries', [])
    p.setdefault('high_yield_classes', [])
    p.setdefault('best_wp_categories', [])
    if cc not in fb['countries']:
        fb['countries'][cc] = {}
    entry = fb['countries'][cc]
    entry['name'] = country_name
    entry['last_run'] = now_iso()
    total_found = sum(v.get('found', 0) for v in results_by_source.values())
    total_inserted = sum(v.get('inserted', 0) for v in results_by_source.values())
    entry['total_found']    = total_found
    entry['total_inserted'] = total_inserted
    entry['by_source']      = results_by_source

    # Track per-class yields from SPARQL results
    for src, data in results_by_source.items():
        if src not in fb['sources']:
            fb['sources'][src] = {'found': 0, 'inserted': 0, 'runs': 0}
        fb['sources'][src]['found']    += data.get('found', 0)
        fb['sources'][src]['inserted'] += data.get('inserted', 0)
        fb['sources'][src]['runs']     += 1

    # Pattern detection: note zero-yield vs high-yield countries
    if total_found == 0:
        if cc not in fb['patterns']['zero_yield_countries']:
            fb['patterns']['zero_yield_countries'].append(cc)
    elif total_inserted > 50:
        if cc not in fb['patterns']['high_yield_countries']:
            fb['patterns']['high_yield_countries'].append(cc)

    fb['updated_at'] = now_iso()

def save_feedback(fb):
    save_json(FEEDBACK_PATH, fb)

# ─── Queue writer (for drip mode) ────────────────────────────────────────────

def add_to_queue(candidates):
    """Append candidates to ingest_queue.json for drip insertion."""
    try:
        existing = load_json(QUEUE_PATH, [])
        existing_ids = {item.get('id') for item in existing}
        new_items = []
        for c in candidates:
            cid = c.get('id') or sha_id(c.get('name','') + c.get('country_code',''))
            if cid not in existing_ids:
                item = dict(c)
                item['id'] = cid
                item['status'] = 'pending'
                item['queued_at'] = now_iso()
                new_items.append(item)
                existing_ids.add(cid)
        existing.extend(new_items)
        save_json(QUEUE_PATH, existing)
        return len(new_items)
    except Exception as e:
        print(f"  Queue write error: {e}", flush=True)
        return 0

def http_get(url, params=None, headers=None, timeout=45):
    """HTTP GET with retries and exponential backoff for 429/502/503."""
    if params:
        url = url + '?' + urllib.parse.urlencode(params)
    hdrs = {'User-Agent': USER_AGENT, 'Accept': 'application/json'}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    delays = [3, 8, 20, 45]
    for attempt, delay in enumerate(delays, 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            if e.code in (429, 502, 503) and attempt < len(delays):
                print(f"  [retry {attempt}] HTTP {e.code} -> sleep {delay}s", flush=True)
                time.sleep(delay)
                continue
            raise
        except urllib.error.URLError as e:
            if attempt < len(delays):
                print(f"  [retry {attempt}] URLError {e.reason} -> sleep {delay}s", flush=True)
                time.sleep(delay)
                continue
            raise

# ─── Database helpers ────────────────────────────────────────────────────────

def get_db():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    return db

def get_country_counts(db):
    """Return {country_code: count} for all existing orgs."""
    cur = db.execute(
        "SELECT country_code, COUNT(*) as n FROM organizations "
        "WHERE country_code IS NOT NULL AND country_code != '' "
        "GROUP BY country_code"
    )
    return {r['country_code']: r['n'] for r in cur.fetchall()}

def existing_keys(db, cc):
    """Return sets of existing (name_lower, norm_website) for a country."""
    cur = db.execute(
        "SELECT lower(name) as nl, lower(replace(replace(rtrim(website,'/'), 'https://',''), 'http://','')) as wu "
        "FROM organizations WHERE country_code=?", (cc,)
    )
    rows = cur.fetchall()
    names = {r['nl'] for r in rows if r['nl']}
    webs  = {r['wu'] for r in rows if r['wu'] and r['wu'] not in ('', 'none')}
    return names, webs

def is_duplicate(candidate, existing_names, existing_webs):
    """Check if candidate is already in DB (name OR website match)."""
    n = (candidate.get('name') or '').lower()
    w = norm_url(candidate.get('website') or '')
    if n and n in existing_names:
        return True
    if w and w in existing_webs and len(w) > 5:
        return True
    return False

def insert_org(db, c):
    """Insert one org candidate. Returns inserted ID."""
    oid = c.get('id') or f"broad-{sha_id(c.get('name','') + c.get('country_code','') + c.get('website',''))}"
    ts = now_iso()
    db.execute(
        "INSERT OR IGNORE INTO organizations "
        "(id,name,description,website,city,state_province,country,country_code,"
        "framework_area,model_type,tier,source,source_file,status,legibility,"
        "raw_json,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            oid,
            c.get('name','')[:500],
            (c.get('description') or '')[:1000],
            (c.get('website') or '')[:500],
            (c.get('city') or '')[:200],
            (c.get('state_province') or '')[:200],
            (c.get('country') or '')[:200],
            c.get('country_code','')[:10],
            (c.get('framework_area') or 'unknown')[:100],
            (c.get('model_type') or 'unknown')[:100],
            'candidate',
            (c.get('source') or 'country-broad-scraper')[:200],
            (c.get('source_file') or '')[:500],
            'active',
            (c.get('legibility') or 'formal')[:50],
            json.dumps(c.get('raw_json') or {}, ensure_ascii=False)[:4000],
            ts, ts,
        )
    )
    return oid

# ─── Source 1: Wikidata SPARQL ────────────────────────────────────────────────

# Request labels in 25+ languages - the more the better for non-English orgs
SPARQL_LANG_LIST = "en,es,fr,pt,de,ar,ru,zh,ja,ko,hi,bn,sw,tr,fa,id,vi,nl,pl,it,uk,cs,ro,hu,ca,sv,da,fi,el,he,ms"

# Wikidata QIDs of entity types to EXCLUDE from SPARQL results:
# Sports clubs, historical settlements, religious dioceses, individual people,
# government agencies, political parties, news outlets, etc.
SPARQL_EXCLUDE_TYPES = [
    'Q5',        # human/person
    'Q515',      # city
    'Q486972',   # human settlement (ancient)
    'Q3024240',  # historical country
    'Q476028',   # sports club
    'Q6926',     # sports association
    'Q847017',   # sports organization
    'Q16884952', # diocese (Catholic)
    'Q15916',    # diocese
    'Q179164',   # diocese
    'Q11292',    # parish
    'Q24229398', # parish church
    'Q1887818',  # newspaper
    'Q11032',    # newspaper
    'Q41298',    # magazine
    'Q891723',   # public company (non-cooperative)
    'Q4167410',  # disambiguation page
    'Q4167836',  # Wikimedia category
    'Q13406463', # Wikimedia list article
    'Q1968435',  # government agency
    'Q7210356',  # political organization (keep commented - some cooperatives classify as this)
]

def make_combined_sparql(cc_qid, limit=400):
    """Build one SPARQL query for all org classes in a country with exclusion filters."""
    class_values = ' '.join(f'wd:{cls["qid"]}' for cls in ORG_CLASSES)
    exclude_values = ' '.join(f'wd:{qid}' for qid in SPARQL_EXCLUDE_TYPES)
    return f"""
SELECT DISTINCT ?org ?orgLabel ?desc ?website ?lat ?lon ?hqLabel WHERE {{
  VALUES ?type {{ {class_values} }}
  ?org wdt:P31/wdt:P279* ?type .
  ?org wdt:P17 wd:{cc_qid} .
  MINUS {{
    VALUES ?badtype {{ {exclude_values} }}
    ?org wdt:P31/wdt:P279* ?badtype .
  }}
  OPTIONAL {{ ?org schema:description ?desc . FILTER(LANG(?desc) = "en") }}
  OPTIONAL {{ ?org wdt:P856 ?website }}
  OPTIONAL {{ ?org p:P625 ?coordStmt . ?coordStmt psv:P625 ?coord .
              ?coord wikibase:geoLatitude ?lat . ?coord wikibase:geoLongitude ?lon . }}
  OPTIONAL {{ ?org wdt:P159 ?hq . }}
  SERVICE wikibase:label {{
    bd:serviceParam wikibase:language "{SPARQL_LANG_LIST}" .
    ?org rdfs:label ?orgLabel .
    ?hq rdfs:label ?hqLabel .
  }}
}} LIMIT {limit}
"""

def guess_class(qid_url, label):
    """Map a Wikidata class QID to our model_type/area."""
    for cls in ORG_CLASSES:
        if cls['qid'] in str(qid_url):
            return cls['model'], cls['area']
    # fallback by label keywords
    lbl = str(label).lower()
    if 'cooperative' in lbl or 'cooperativa' in lbl:
        return 'cooperative', 'cooperatives'
    if 'union' in lbl or 'trade' in lbl:
        return 'labor_union', 'democratic_sovereignty'
    if 'mutual' in lbl or 'friendly' in lbl:
        return 'mutual_aid', 'universal_sufficiency'
    if 'foundation' in lbl:
        return 'foundation', 'universal_sufficiency'
    return 'nonprofit', 'universal_sufficiency'

def sparql_to_candidates(bindings, cc, country_name):
    """Convert SPARQL bindings to candidate dicts."""
    seen_qids = set()
    results = []
    for b in bindings:
        qid = str(b.get('org', {}).get('value', '')).split('/')[-1]
        if not qid or qid in seen_qids:
            continue
        seen_qids.add(qid)
        name = str(b.get('orgLabel', {}).get('value', '')).strip()
        if not name or re.match(r'^Q\d+$', name):
            continue  # skip unnamed / QID-only labels
        desc  = str(b.get('desc', {}).get('value', '')).strip()
        site  = str(b.get('website', {}).get('value', '')).strip()
        city  = str(b.get('hqLabel', {}).get('value', '')).strip()
        lat   = b.get('lat', {}).get('value')
        lon   = b.get('lon', {}).get('value')
        model, area = guess_class(qid, name)
        raw = {
            'wikidata_qid': qid,
            'source_tool': 'country-broad-scraper:sparql',
            'fetched_at': now_iso(),
        }
        results.append({
            'id': f'broad-wd-{qid}',
            'name': name,
            'description': desc,
            'website': site,
            'city': city,
            'country': country_name,
            'country_code': cc,
            'framework_area': area,
            'model_type': model,
            'legibility': 'formal',
            'source': 'country-broad-scraper:wikidata-sparql',
            'source_file': f'https://www.wikidata.org/wiki/{qid}',
            'lat': float(lat) if lat else None,
            'lon': float(lon) if lon else None,
            'raw_json': raw,
        })
    return results

def scrape_wikidata_sparql(cc, country_name):
    """Fetch orgs for a country via Wikidata SPARQL."""
    cc_qid = COUNTRY_QID.get(cc)
    if not cc_qid:
        return []
    query = make_combined_sparql(cc_qid, limit=400)
    try:
        data = http_get(WIKIDATA_SPARQL, params={'query': query, 'format': 'json'},
                        headers={'Accept': 'application/sparql-results+json'}, timeout=90)
        bindings = data.get('results', {}).get('bindings', [])
        print(f"  SPARQL: {len(bindings)} bindings for {cc}", flush=True)
        return sparql_to_candidates(bindings, cc, country_name)
    except Exception as e:
        print(f"  SPARQL error for {cc}: {e}", flush=True)
        return []

# ─── Source 2: Wikipedia Category Walk ───────────────────────────────────────

def fetch_category_members(lang, category, limit=200):
    """Fetch article titles in a Wikipedia category."""
    try:
        data = http_get(
            WIKIPEDIA_API.format(lang=lang),
            params={
                'action': 'query',
                'list': 'categorymembers',
                'cmtitle': f'Category:{category}',
                'cmlimit': str(limit),
                'cmtype': 'page',
                'format': 'json',
            },
            timeout=30
        )
        members = data.get('query', {}).get('categorymembers', [])
        return [m['title'] for m in members if m.get('ns', 0) == 0]
    except Exception:
        return []

def fetch_page_info(lang, titles):
    """Fetch basic info (description, url) for a list of article titles."""
    if not titles:
        return []
    # Batch up to 50 at a time
    results = []
    for i in range(0, len(titles), 20):
        batch = titles[i:i+20]
        try:
            data = http_get(
                WIKIPEDIA_API.format(lang=lang),
                params={
                    'action': 'query',
                    'titles': '|'.join(batch),
                    'prop': 'extracts|info|pageprops',
                    'exintro': '1',
                    'exsentences': '2',
                    'explaintext': '1',
                    'inprop': 'url',
                    'format': 'json',
                },
                timeout=30
            )
            pages = data.get('query', {}).get('pages', {})
            for pid, page in pages.items():
                if pid == '-1':
                    continue
                results.append({
                    'title': page.get('title', ''),
                    'extract': page.get('extract', ''),
                    'url': page.get('fullurl', ''),
                })
            time.sleep(0.5)
        except Exception:
            pass
    return results

def wikipedia_to_candidates(pages, cc, country_name, category, lang):
    """Convert Wikipedia page info to candidates."""
    results = []
    country_en = COUNTRY_NAMES_EN.get(cc, country_name)
    for page in pages:
        name = page.get('title', '').strip()
        if not name:
            continue
        desc  = (page.get('extract') or '').strip()
        # First sentence only
        desc = desc.split('\n')[0][:500] if desc else ''
        site  = page.get('url', '')
        # For local-language Wikipedia, skip articles that don't mention the country
        if lang != 'en':
            combined = f"{name} {desc}".lower()
            country_refs = [country_name.lower(), country_en.lower(), cc.lower()]
            if not any(ref in combined for ref in country_refs if len(ref) > 2):
                continue
        results.append({
            'id': f'broad-wp-{lang}-{sha_id(name+cc)}',
            'name': name,
            'description': desc,
            'website': '',  # Wikipedia URL is not the org's website
            'city': '',
            'country': country_name,
            'country_code': cc,
            'framework_area': 'unknown',
            'model_type': 'nonprofit',
            'legibility': 'hybrid',
            'source': f'country-broad-scraper:wikipedia-{lang}',
            'source_file': site,
            'raw_json': {
                'wp_category': category,
                'wp_lang': lang,
                'source_tool': 'country-broad-scraper:wikipedia',
                'fetched_at': now_iso(),
            },
        })
    return results

def scrape_wikipedia_categories(cc, country_name):
    """Walk Wikipedia categories for a country in English and local languages."""
    candidates = []
    country_en = COUNTRY_NAMES_EN.get(cc, country_name)
    langs_tried = set()

    # English Wikipedia - comprehensive category list
    for template in WP_CATEGORY_TEMPLATES_EN:
        cat = template.replace('{COUNTRY}', country_en)
        titles = fetch_category_members('en', cat, limit=150)
        if titles:
            print(f"  Wikipedia(en): '{cat}' -> {len(titles)} articles", flush=True)
            pages = fetch_page_info('en', titles)
            candidates.extend(wikipedia_to_candidates(pages, cc, country_name, cat, 'en'))
        time.sleep(0.4)
    langs_tried.add('en')

    # Local-language Wikipedia editions
    country_langs = COUNTRY_LANGUAGES.get(cc, [])
    for lang in country_langs[:12]:  # up to 12 local languages (raised from 2 for multilingual countries)
        if lang == 'en' or lang not in WIKIPEDIA_LANG_EDITIONS:
            continue
        if lang in langs_tried:
            continue
        langs_tried.add(lang)
        terms = MULTILINGUAL_ORG_TERMS.get(lang, [])[:3]
        for term in terms:
            # Search for categories containing term AND country in local language
            country_term_local = country_name if lang == 'en' else COUNTRY_NAMES_EN.get(cc, country_name)
            search_q = f'{term} {country_term_local}'
            try:
                data = http_get(
                    WIKIPEDIA_API.format(lang=lang),
                    params={
                        'action': 'query',
                        'list': 'search',
                        'srsearch': search_q,
                        'srnamespace': '14',  # category namespace
                        'srlimit': '5',
                        'format': 'json',
                    },
                    timeout=20
                )
                cats = [r['title'].replace('Category:', '').replace('Catégorie:', '').replace('Categoría:', '')
                        for r in data.get('query', {}).get('search', [])]
                for cat in cats[:3]:
                    titles = fetch_category_members(lang, cat, limit=100)
                    if titles:
                        print(f"  Wikipedia({lang}): '{cat}' -> {len(titles)} articles", flush=True)
                        pages = fetch_page_info(lang, titles)
                        candidates.extend(wikipedia_to_candidates(pages, cc, country_name, cat, lang))
                    time.sleep(0.5)
            except Exception:
                pass
            time.sleep(0.8)

    return candidates

# ─── Source 3: Wikipedia search for local-language org pages ─────────────────
# (Replaces Wikidata CirrusSearch which returns papers/docs, not orgs)

ORG_SEARCH_TERMS_EN = [
    'cooperative', 'credit union', 'mutual aid', 'trade union', 'labor union',
    'community land trust', 'social enterprise', 'food bank', 'community garden',
]

def scrape_wikipedia_org_search(cc, country_name):
    """Search Wikipedia for org pages in local language. Stricter than CirrusSearch."""
    country_en = COUNTRY_NAMES_EN.get(cc, country_name)
    country_langs = COUNTRY_LANGUAGES.get(cc, [])
    candidates = []
    seen_titles = set()

    search_langs = []
    for lang in country_langs[:12]:  # up to 12 local languages
        if lang in WIKIPEDIA_LANG_EDITIONS:
            search_langs.append(lang)

    for lang in search_langs:
        terms = MULTILINGUAL_ORG_TERMS.get(lang, [])[:3]
        for term in terms:
            search_q = f'{term} {country_en}'
            try:
                data = http_get(
                    WIKIPEDIA_API.format(lang=lang),
                    params={
                        'action': 'query',
                        'list': 'search',
                        'srsearch': search_q,
                        'srnamespace': '0',  # article namespace only
                        'srlimit': '15',
                        'srprop': 'snippet|titlesnippet',
                        'format': 'json',
                    },
                    timeout=20
                )
                results = data.get('query', {}).get('search', [])
                titles = [r['title'] for r in results if r.get('ns', 0) == 0]

                # Filter titles that don't mention the country
                country_lower = country_en.lower()
                titles = [t for t in titles
                          if country_lower in t.lower() or
                          cc.lower() in t.lower() or
                          country_name.lower() in t.lower()]

                for title in titles:
                    if title in seen_titles:
                        continue
                    seen_titles.add(title)
                    candidates.append({
                        'id': f'broad-wps-{lang}-{sha_id(title+cc)}',
                        'name': title,
                        'description': '',
                        'website': '',
                        'city': '',
                        'country': country_name,
                        'country_code': cc,
                        'framework_area': 'unknown',
                        'model_type': 'nonprofit',
                        'legibility': 'hybrid',
                        'source': f'country-broad-scraper:wikipedia-search:{lang}',
                        'source_file': f'https://{lang}.wikipedia.org/wiki/{urllib.parse.quote(title)}',
                        'raw_json': {
                            'wp_search_term': search_q,
                            'wp_lang': lang,
                            'source_tool': 'country-broad-scraper:wikipedia-search',
                            'fetched_at': now_iso(),
                        },
                    })
                time.sleep(0.5)
            except Exception as e:
                print(f"  WP search error ({lang}, '{term}'): {e}", flush=True)
            time.sleep(0.5)

    print(f"  WP search: {len(candidates)} candidates for {cc}", flush=True)
    return candidates

# ─── Dedup & filter ───────────────────────────────────────────────────────────

SKIP_NAME_PATTERNS = [
    r'^government of\b', r'\bministry\b', r'\bdepartment of\b', r'\bpolice\b',
    r'\bmilitary\b', r'\barmy\b', r'\bnavy\b', r'\bforce\b', r'^federal\b',
    r'\bpolitical party\b', r'\bparty of\b', r'\bparliament\b',
    r'\bcorporation\b', r'\binc\.\s*$', r'\bltd\.\s*$', r'\bllc\.\s*$',
    r'\bplc\.\s*$', r'\bbank of\b(?! credit)',  # skip "Bank of X" but not credit bank
    # Archive/document junk from CirrusSearch
    r'\bNAID\s+\d+', r'^cooperative agreement', r'^cooperative agreements',
    r'\brecord group\b', r'\barchival record\b', r'\bnational archive\b',
    r'\brecord of\b', r'\bfiles of\b', r'^memorandum of\b',
    # Historical/geographical entities
    r'\bin (ancient|roman|medieval|byzantine|ottoman)\b',
    r'\barchdiocese\b', r'\bdiocese\b', r'\bparish\b',
    # Sports
    r'\b(fc|ac|sc|cf|ud|cd|rc|sk|fk|nk|rk|ok)\s+\w', r'\bfootball club\b',
    r'\bsports club\b', r'\bbasketball club\b',
]

def is_probably_irrelevant(candidate):
    """Quick rule-based filter for clearly off-mission orgs."""
    name = (candidate.get('name') or '').lower()
    desc = (candidate.get('description') or '').lower()
    text = name + ' ' + desc
    for pat in SKIP_NAME_PATTERNS:
        if re.search(pat, text, re.IGNORECASE):
            return True
    return False

def dedup_candidates(candidates, existing_names, existing_webs):
    """Remove duplicates within candidates list and against existing DB."""
    seen_ids = set()
    clean = []
    seen_names = set(existing_names)
    seen_webs = set(existing_webs)

    for c in candidates:
        cid = c.get('id') or sha_id(c.get('name','') + c.get('country_code',''))
        if cid in seen_ids:
            continue
        if is_probably_irrelevant(c):
            continue
        name_low = (c.get('name') or '').lower()
        web_norm = norm_url(c.get('website') or '')
        if name_low in seen_names:
            continue
        if web_norm and len(web_norm) > 5 and web_norm in seen_webs:
            continue
        seen_ids.add(cid)
        seen_names.add(name_low)
        if web_norm:
            seen_webs.add(web_norm)
        c['id'] = cid
        clean.append(c)

    return clean

# ─── Country priority list ────────────────────────────────────────────────────

def get_skip_sources_from_feedback(cc, fb):
    """Check feedback to see if any source has never yielded for this country."""
    entry = fb.get('countries', {}).get(cc, {})
    by_src = entry.get('by_source', {})
    skip = set()
    for src, data in by_src.items():
        # If we've run this source 3+ times and it found 0 each time, skip it
        if data.get('found', 0) == 0 and data.get('runs', 0) >= 3:
            skip.add(src)
    return skip

def get_priority_countries(db, fb=None):
    """Return ordered list of (cc, country_name, existing_count)."""
    counts = get_country_counts(db)

    if ONLY_COUNTRY:
        cc = ONLY_COUNTRY.upper()
        return [(cc, COUNTRY_NAMES_EN.get(cc, cc), counts.get(cc, 0))]

    all_ccs = list(COUNTRY_QID.keys())

    if THIN_ONLY:
        # Only countries with < 20 orgs
        priority = [(cc, COUNTRY_NAMES_EN.get(cc, cc), counts.get(cc, 0))
                    for cc in all_ccs if counts.get(cc, 0) < 20]
    elif ALL_COUNTRIES:
        priority = [(cc, COUNTRY_NAMES_EN.get(cc, cc), counts.get(cc, 0))
                    for cc in all_ccs]
    else:
        # Default: thin first (< 50), then medium (50-500), skip well-covered (>500)
        priority = [(cc, COUNTRY_NAMES_EN.get(cc, cc), counts.get(cc, 0))
                    for cc in all_ccs if counts.get(cc, 0) < 500]

    # Sort: least covered first
    priority.sort(key=lambda x: x[2])
    return priority

# ─── Main ────────────────────────────────────────────────────────────────────

def main():
    os.makedirs(REPORT_DIR_OPT, exist_ok=True)

    mode_str = 'DRIP (writing to queue)' if DRIP_MODE else ('APPLY (writing to DB)' if APPLY else 'DRY-RUN')
    print(f"Commonweave Country Broad Scraper")
    print(f"Mode: {mode_str}")
    print(f"DB: {DB_PATH}")
    if DRIP_MODE:
        print(f"Drip rate: {DRIP_RATE}/min (run drip-inserter.py to consume queue)")
    print()

    db = get_db()
    fb = load_feedback()
    priority = get_priority_countries(db)
    print(f"Countries to process: {len(priority)}")

    report = {
        'generated_at': now_iso(),
        'apply': APPLY,
        'drip_mode': DRIP_MODE,
        'countries_attempted': 0,
        'total_candidates': 0,
        'total_inserted': 0,
        'total_queued': 0,
        'by_country': [],
    }

    total_inserted = 0

    for cc, country_name, existing_count in priority:
        if not DRIP_MODE and total_inserted >= MAX_TOTAL:
            print(f"  Max total ({MAX_TOTAL}) reached. Stopping.")
            break

        print(f"\n{'='*60}")
        print(f"[{cc}] {country_name} (existing: {existing_count})")
        print('='*60, flush=True)

        existing_names, existing_webs = existing_keys(db, cc)
        all_candidates = []
        source_results = {}

        # Source 1: Wikidata SPARQL
        if not SKIP_SPARQL:
            cands = scrape_wikidata_sparql(cc, country_name)
            all_candidates.extend(cands)
            source_results['sparql'] = {'found': len(cands)}
            sleep_s(SLEEP_MS)

        # Source 2: Wikipedia categories
        if not SKIP_WIKIPEDIA:
            cands = scrape_wikipedia_categories(cc, country_name)
            all_candidates.extend(cands)
            source_results['wikipedia_categories'] = {'found': len(cands)}
            sleep_s(SLEEP_MS)

        # Source 3: Wikipedia org search in local languages
        if not SKIP_SEARCH:
            cands = scrape_wikipedia_org_search(cc, country_name)
            all_candidates.extend(cands)
            source_results['wikipedia_search'] = {'found': len(cands)}
            sleep_s(SLEEP_MS)

        # Dedup
        clean = dedup_candidates(all_candidates, existing_names, existing_webs)
        to_process = clean[:MAX_PER_COUNTRY]
        print(f"  -> {len(all_candidates)} raw, {len(clean)} unique new, processing {len(to_process)}", flush=True)

        inserted = 0
        queued   = 0

        if DRIP_MODE:
            # Write to queue for slow drip insertion
            queued = add_to_queue(to_process)
            print(f"  -> {queued} added to queue", flush=True)
        elif APPLY:
            for c in to_process:
                try:
                    insert_org(db, c)
                    inserted += 1
                except Exception as e:
                    print(f"    Insert error: {e}", flush=True)
            db.commit()

        total_inserted += inserted if APPLY else len(to_process)

        # Update feedback
        for src in source_results:
            source_results[src]['inserted'] = inserted if APPLY else 0
        record_country_results(fb, cc, country_name, source_results)

        country_report = {
            'country_code': cc,
            'country_name': country_name,
            'existing_count': existing_count,
            'raw_candidates': len(all_candidates),
            'unique_new': len(clean),
            'inserted': inserted if APPLY else 0,
            'queued': queued,
            'would_insert': len(to_process) if not APPLY else 0,
        }
        report['by_country'].append(country_report)
        report['countries_attempted'] += 1
        report['total_candidates'] += len(all_candidates)
        report['total_inserted'] += inserted if APPLY else len(to_process)
        report['total_queued']   += queued

    db.close()
    save_feedback(fb)

    # Write report
    stamp = datetime.now().strftime('%Y-%m-%dT%H-%M-%S')
    report_path = os.path.join(REPORT_DIR_OPT, f'broad-scrape-{stamp}.json')
    md_path = os.path.join(REPORT_DIR_OPT, f'broad-scrape-{stamp}.md')
    save_json(report_path, report)

    lines = [
        f"# Commonweave Broad Scrape Report - {report['generated_at']}",
        '',
        f"Mode: {'apply' if APPLY else 'dry-run'}",
        f"Countries attempted: {report['countries_attempted']}",
        f"Total candidates found: {report['total_candidates']}",
        f"Total {'inserted' if APPLY else 'would-insert'}: {report['total_inserted']}",
        '',
        '## By Country',
        '| CC | Country | Existing | Raw | New Unique | Inserted |',
        '|----|---------|---------|-----|------------|----------|',
    ]
    for r in report['by_country']:
        ins = r['inserted'] if APPLY else r['would_insert']
        lines.append(f"| {r['country_code']} | {r['country_name']} | {r['existing_count']} | {r['raw_candidates']} | {r['unique_new']} | {ins} |")

    with open(md_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')

    print(f"\n{'='*60}")
    print(f"Done. Report: {md_path}")
    print(f"Total {'inserted' if APPLY else 'would-insert'}: {report['total_inserted']}")

if __name__ == '__main__':
    main()
