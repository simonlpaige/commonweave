#!/usr/bin/env node
/**
 * Commonweave source-discovery-loop.js
 *
 * A conservative every-30m discovery loop for repairing directory coverage.
 * It does NOT bulk-import into the DB. It gathers source/candidate leads with
 * provenance, rotates search strategies, and leaves insertion/promotion to a
 * later confidence gate. Beige clipboard antidote, not beige clipboard cannon.
 */
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');

const ROOT = path.resolve(__dirname, '..');
const WS = path.resolve(ROOT, '..');
const DATA = path.join(ROOT, 'data');
const AUDIT_DIR = path.join(DATA, 'audit');
const REGISTRY = path.join(DATA, 'source_registry.json');
const QUEUE = path.join(DATA, 'ingest_queue.json');
const STATE = path.join(DATA, 'source_discovery_state.json');
const LEADS = path.join(DATA, 'source_discovery_leads.jsonl');
const REPORT_DIR = path.join(DATA, 'source_discovery_reports');
const WEB_SEARCH = path.resolve(WS, 'tools', 'web-search.js');
const AUDIT = path.join(ROOT, 'tools', 'coverage-gap-audit.js');

const now = new Date();
const today = now.toISOString().slice(0, 10);
fs.mkdirSync(REPORT_DIR, { recursive: true });

function readJson(file, fallback) {
  try { return JSON.parse(fs.readFileSync(file, 'utf8')); } catch { return fallback; }
}
function writeJson(file, value) { fs.writeFileSync(file, JSON.stringify(value, null, 2) + '\n'); }
function slug(s) { return String(s || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 80); }
function normUrl(u) { return String(u || '').trim().replace(/\/$/, ''); }
function keyForLead(lead) { return `${slug(lead.title)}|${normUrl(lead.url)}`; }
function appendJsonl(file, obj) { fs.appendFileSync(file, JSON.stringify(obj) + '\n'); }
function run(cmd, args, opts = {}) {
  return execFileSync(cmd, args, { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'], ...opts });
}
function runAudit() {
  try { run('node', [AUDIT], { cwd: ROOT, timeout: 120000 }); } catch (e) { return { error: e.message }; }
  const file = path.join(AUDIT_DIR, `coverage-gap-${today}.json`);
  return readJson(file, null) || { error: `missing audit ${file}` };
}
function search(query, count = 5) {
  try {
    const out = run('node', [WEB_SEARCH, '--json', '--count', String(count), query], { cwd: WS, timeout: 45000 });
    const parsed = JSON.parse(out);
    return { ok: true, provider: parsed.provider, results: parsed.results || [] };
  } catch (e) {
    const msg = (e.stderr && e.stderr.toString()) || e.message;
    return { ok: false, error: msg.trim().slice(0, 500), results: [] };
  }
}
function classifyResult(r, context) {
  const text = `${r.title || ''} ${r.snippet || ''} ${r.url || ''}`.toLowerCase();
  let kind = 'source-lead';
  if (/network|coalition|alliance|federation|association|consortium|collective|council|connector|hub|partners/.test(text)) kind = 'network-connector';
  if (/directory|map|database|members|member organisations|ecosystem|instances|chapters/.test(text)) kind = 'directory-source';
  if (/zapatista|indigenous|autonom|community network|mutual aid|cooperative|coop|solidarity economy|digital equity|civic tech|rural|off[- ]?grid|remote|microgrid|community solar|community broadband|food sovereignty|permaculture|ecovillage|land trust|disaster relief|resilience hub|appropriate technology|repair collective/.test(text)) kind = kind === 'source-lead' ? 'candidate-org-lead' : kind;
  let confidence = 'low';
  if (/official|about|members|directory|coalition|network|federation|alliance/.test(text)) confidence = 'medium';
  if (context.seedSource && normUrl(r.url).includes(new URL(context.seedSource.url).hostname.replace(/^www\./, ''))) confidence = 'high';
  return { kind, confidence };
}
function buildStrategies(audit, registry, state) {
  const lowCountries = (audit.low_countries || [])
    .filter(r => r.country_code && !['US','GB','CA','AU','DE','FR','NL','ES','IT','BR','MX'].includes(r.country_code))
    .slice(0, 40);
  const seedSources = registry.filter(s => ['lead','seeded'].includes(s.status || ''));
  const strategies = [];

  for (const s of seedSources) {
    strategies.push({
      id: `source-${s.id}`,
      label: `source expansion: ${s.name}`,
      seedSource: s,
      queries: [
        `${s.name} partners members directory organizations`,
        `${s.name} network coalition allied organizations`,
        `site:${new URL(s.url).hostname.replace(/^www\./,'')} partners members directory`
      ]
    });
  }
  for (const c of lowCountries) {
    strategies.push({
      id: `country-${c.country_code}`,
      label: `low-country repair: ${c.country_code}`,
      country_code: c.country_code,
      queries: [
        `${c.country_code} solidarity economy cooperative network directory`,
        `${c.country_code} community networks digital inclusion mutual aid`,
        `${c.country_code} indigenous autonomy commons cooperative federation`
      ]
    });
  }
  strategies.push({
    id: 'rural-offgrid-resilience',
    label: 'rural/off-grid resilience connectors',
    queries: [
      'rural cooperative network members directory off grid resilience',
      'community broadband cooperative rural directory members',
      'community solar microgrid energy democracy rural cooperative',
      'food sovereignty rural coalition members agroecology network',
      'ecovillage permaculture appropriate technology rural network'
    ]
  });
  strategies.push({
    id: 'edge-connectors-global',
    label: 'global edge/network connectors',
    queries: [
      'global solidarity economy network directory members',
      'community networks global map members APC ISOC',
      'platform cooperatives directory ecosystem members'
    ]
  });
  if (!strategies.length) strategies.push({ id: 'fallback', label: 'fallback discovery', queries: ['solidarity economy cooperative mutual aid directory global'] });
  return strategies;
}
function assessLeadQuality(r, lead, context) {
  const url = String((lead && lead.url) || (r && r.url) || '').toLowerCase();
  const title = String((lead && lead.title) || (r && r.title) || '').toLowerCase();
  const snippet = String((lead && lead.snippet) || (r && r.snippet) || '').toLowerCase();
  const text = `${title} ${snippet} ${url}`;
  const issues = [];
  let score = 50;

  if (/\.pdf($|[?#])/.test(url)) { issues.push('pdf'); score -= 35; }
  if (/board packet|agenda packet|meeting packet|minutes|resolution|ordinance|council agenda|commission agenda/.test(text)) { issues.push('meeting-doc'); score -= 30; }
  if (/public official|elected official|county clerk|city council member|legislator|contact your representative/.test(text)) { issues.push('public-official-directory'); score -= 30; }
  if (/press release|newsletter archive|eventbrite|facebook\.com|linkedin\.com|x\.com|twitter\.com/.test(text)) { issues.push('weak-source-page'); score -= 12; }
  if (/network|coalition|alliance|federation|association|consortium|collective|council|hub|members|directory|map|database|partners/.test(text)) score += 25;
  if (/cooperative|coop|mutual aid|solidarity economy|digital equity|civic tech|community network|community broadband|rural|off[- ]?grid|microgrid|food sovereignty|land trust|permaculture|ecovillage|indigenous|autonom|zapatista|resilience/.test(text)) score += 20;
  if (context && context.seedSource) {
    try {
      const host = new URL(context.seedSource.url).hostname.replace(/^www\./, '');
      if (url.includes(host)) score += 10;
    } catch {}
  }

  let import_priority = 'normal';
  let review_status = 'needs_review';
  if (score >= 80) import_priority = 'high';
  if (score < 45) import_priority = 'low';
  if (score < 20 || issues.includes('meeting-doc') || issues.includes('public-official-directory')) {
    review_status = 'filtered';
    import_priority = 'skip';
  }

  return { quality_score: Math.max(0, Math.min(100, score)), review_status, import_priority, filter_reasons: issues };
}
function queueLead(queue, lead) {
  if (lead.review_status === 'filtered') return false;
  const id = `auto-${slug(lead.kind)}-${slug(lead.title)}-${Buffer.from(lead.url).toString('hex').slice(0, 8)}`.slice(0, 120);
  if (queue.some(x => x.id === id || normUrl(x.website || x.source_url) === normUrl(lead.url))) return false;
  queue.push({
    id,
    type: lead.kind === 'candidate-org-lead' ? 'organization-lead' : lead.kind,
    name: lead.title,
    country: lead.country_code || '',
    country_code: lead.country_code || '',
    state_province: '',
    city: '',
    website: lead.url,
    description: lead.snippet || '',
    framework_area: 'coverage repair',
    model_type: lead.kind,
    legibility: lead.kind === 'network-connector' ? 'hybrid' : (/rural|off[- ]?grid|remote|indigenous|mutual aid|food sovereignty|ecovillage|land trust/.test((lead.title + ' ' + lead.snippet).toLowerCase()) ? 'hybrid' : 'unknown'),
    status: 'discovered',
    source: 'commonweave-source-discovery-loop',
    source_url: lead.url,
    confidence: lead.confidence,
    review_status: lead.review_status || 'needs_review',
    import_priority: lead.import_priority || 'normal',
    quality_score: lead.quality_score || 0,
    filter_reasons: lead.filter_reasons || [],
    raw_json: { query: lead.query, strategy: lead.strategy, discovered_at: lead.discovered_at, provider: lead.provider },
    notes: 'Auto-discovered lead. Needs source review before DB insertion; preserve network connector role if relevant.'
  });
  return true;
}

// Wave tracking: each time strategy_cursor wraps back to 0 we've completed a full pass.
// Wave 1 = broad country/source sweep.
// Wave 2 = sub-national regions (US states, UK regions, etc.) + more specific org-type terms.
// Wave 3 = in-language queries (Spanish/French/German/Portuguese) + vernacular org names.
// Wave 4 = progressively finer vertical slices (food systems, energy, housing, etc.).
// Wave 5+ = low-documentation region repair (INGO partners, UN offices, academic, regional umbrellas).
//   These are countries with 1-4 orgs where English web search mostly fails because the local
//   language and society are rarely documented in commercial indexes. Go indirect: search for
//   INGOs whose local partner lists name these orgs, UN country office civil society pages,
//   regional development bank project implementing partners, academic researchers, and local-
//   language Wikipedia cooperative pages.
const LOW_DOC_COUNTRIES = [
  { cc: 'TJ', name: 'Tajikistan', lang: 'Tajik', hints: ['tajik cooperative society', 'ACTED tajikistan partners civil society', 'ICA tajikistan cooperative'] },
  { cc: 'KG', name: 'Kyrgyzstan', lang: 'Kyrgyz', hints: ['kyrgyz cooperative network members', 'UNDP kyrgyzstan civil society partners', 'ADB kyrgyzstan community organizations'] },
  { cc: 'UZ', name: 'Uzbekistan', lang: 'Uzbek', hints: ['uzbekistan cooperative society', 'UNDP uzbekistan civil society', 'ICA uzbekistan cooperative members'] },
  { cc: 'TL', name: 'Timor-Leste', lang: 'Tetum', hints: ['timor leste cooperative society', 'CARE timor-leste local partners civil society', 'cooperativa Timor-Leste rede membros'] },
  { cc: 'PG', name: 'Papua New Guinea', lang: 'Tok Pisin', hints: ['PNG cooperative society network', 'CARE PNG local partners civil society', 'papua new guinea community cooperative federation'] },
  { cc: 'ER', name: 'Eritrea', lang: 'Tigrinya', hints: ['eritrea cooperative civil society', 'UNDP eritrea community organizations', 'eritrean cooperative members network'] },
  { cc: 'LA', name: 'Laos', lang: 'Lao', hints: ['laos cooperative network members', 'UNDP laos civil society partners', 'lao PDR community cooperative ADB'] },
  { cc: 'GW', name: 'Guinea-Bissau', lang: 'Portuguese', hints: ['guinea-bissau cooperative civil society', 'UNDP guine-bissau parceiros sociedade civil', 'cooperativa guine-bissau rede membros'] },
  { cc: 'DJ', name: 'Djibouti', lang: 'Somali/Afar', hints: ['djibouti cooperative members', 'UNDP djibouti civil society partners', 'ICA djibouti cooperative network'] },
  { cc: 'BN', name: 'Brunei', lang: 'Malay', hints: ['koperasi brunei darussalam', 'brunei cooperative society network', 'jabatan koperasi brunei'] },
  { cc: 'AF', name: 'Afghanistan', lang: 'Dari/Pashto', hints: ['afghanistan cooperative community network', 'ACTED afghanistan local partners solidarity', 'Aga Khan afghanistan civil society partners'] },
  { cc: 'BY', name: 'Belarus', lang: 'Russian', hints: ['belarus cooperative civil society', '\u0431\u0435\u043b\u0430\u0440\u0443\u0441\u044c \u043a\u043e\u043e\u043f\u0435\u0440\u0430\u0442\u0438\u0432 \u0441\u0435\u0442\u044c \u0447\u043b\u0435\u043d\u044b', 'belarus NGO network solidarity economy'] },
  { cc: 'AZ', name: 'Azerbaijan', lang: 'Azerbaijani', hints: ['azerbaijan cooperative network members', 'UNDP azerbaijan civil society', 'ICA azerbaijan cooperative society'] },
  { cc: 'IQ', name: 'Iraq', lang: 'Arabic/Kurdish', hints: ['iraq cooperative society members directory', 'UNDP iraq civil society partners', 'kurdistan cooperative network members'] },
  { cc: 'AG', name: 'Antigua and Barbuda', lang: 'English', hints: ['antigua cooperative society', 'caribbean cooperative federation members', 'CARIB cooperative antigua'] },
  { cc: 'SM', name: 'San Marino', lang: 'Italian', hints: ['san marino cooperativa soci', 'Legacoop san marino', 'cooperativa san marino rete'] },
  { cc: 'OM', name: 'Oman', lang: 'Arabic', hints: ['oman cooperative society members', 'تعاونية عمان أعضاء', 'ICA oman cooperative network'] },
];
function buildLowDocStrategies(state) {
  // Rotate through hard-to-reach countries using indirect search routes.
  // Three strategies per country, rotate by run count.
  const idx = Math.floor((state.run_count || 0) / 3) % LOW_DOC_COUNTRIES.length;
  const target = LOW_DOC_COUNTRIES[idx];
  return [
    {
      id: `low-doc-ingo-${target.cc}`,
      label: `Low-doc INGO partners: ${target.name}`,
      country_code: target.cc,
      queries: [
        `"${target.name}" civil society cooperative network members directory`,
        `UNDP OR UNICEF OR FAO "${target.name}" civil society partners community organizations`,
        `Oxfam OR CARE OR ActionAid "${target.name}" local partners community organizations`,
      ]
    },
    {
      id: `low-doc-academic-${target.cc}`,
      label: `Low-doc academic+ICA: ${target.name}`,
      country_code: target.cc,
      queries: [
        `"${target.name}" cooperative solidarity economy academic research network`,
        `ICA CICOPA COPAC "${target.name}" cooperative members directory`,
        target.hints[0],
      ]
    },
    {
      id: `low-doc-regional-${target.cc}`,
      label: `Low-doc regional umbrella: ${target.name}`,
      country_code: target.cc,
      queries: [
        target.hints[1] || `ADB OR WorldBank OR AfDB "${target.name}" civil society implementing partners cooperative`,
        target.hints[2] || `"${target.name}" community land trust cooperative federation network members`,
        `"${target.name}" site:ica.coop OR site:ripess.org OR site:socioeco.org cooperative network`,
      ]
    },
  ];
}

function buildDeepStrategies(wave, audit, registry, state) {
  const strategies = [];
  if (wave === 2) {
    // Sub-national regions for high-org countries
    const regions = [
      { id: 'us-regions', label: 'US regional repair', queries: [
        'US midwest cooperative network members directory solidarity economy',
        'US south mutual aid cooperative federation members directory',
        'US appalachia rural cooperative community land trust members',
        'US southwest indigenous autonomy cooperative network directory',
        'US northeast cooperative housing food sovereignty network members'
      ]},
      { id: 'uk-regions', label: 'UK regional repair', queries: [
        'UK scotland wales cooperative network members directory',
        'UK northern ireland community cooperative federation members',
        'UK yorkshire northwest cooperative mutual aid network members'
      ]},
      { id: 'latam-regions', label: 'Latin America regional', queries: [
        'colombia peru ecuador indigenous cooperative federation members directory',
        'central america solidarity economy cooperative network directory members',
        'argentina chile bolivia solidarity cooperative federation members'
      ]},
      { id: 'africa-regions', label: 'Africa regional repair', queries: [
        'west africa cooperative network members directory solidarity',
        'east africa community cooperative federation members mutual aid',
        'southern africa cooperative land trust resilience network members'
      ]},
      { id: 'asia-regions', label: 'Asia regional repair', queries: [
        'south asia cooperative federation members directory solidarity economy',
        'southeast asia community network cooperative members directory',
        'central asia cooperative federation members mutual aid directory'
      ]},
      { id: 'europe-regions', label: 'Europe regional repair', queries: [
        'eastern europe cooperative network federation members directory',
        'balkans cooperative solidarity economy network members directory',
        'nordic cooperative network members directory solidarity'
      ]},
      { id: 'specific-types-w2', label: 'Specific org types wave 2', queries: [
        'time bank network directory members global time exchange',
        'repair collective community tool library network members directory',
        'community supported agriculture CSA network directory members global',
        'community energy cooperative microgrid solar wind members directory',
        'housing cooperative land trust community development network members'
      ]}
    ];
    strategies.push(...regions);
  } else if (wave === 3) {
    // In-language queries - vernacular terms more likely to surface local orgs
    const langStrategies = [
      { id: 'es-lang', label: 'Spanish-language discovery', queries: [
        'cooperativa economia solidaria red miembros directorio latinoamerica',
        'cooperativa federacion red miembros directorio espana',
        'mutualidad cooperativa indigena autonomia red directorio'
      ]},
      { id: 'fr-lang', label: 'French-language discovery', queries: [
        'cooperative economie solidaire reseau membres annuaire france',
        'cooperative federation reseau membres annuaire afrique francophone',
        'mutuelle cooperative autonomie reseau membres annuaire'
      ]},
      { id: 'de-lang', label: 'German-language discovery', queries: [
        'Genossenschaft Solidarische Wirtschaft Netzwerk Mitglieder Verzeichnis',
        'Kooperative Gemeinschaft Netzwerk Mitglieder Verzeichnis Deutschland',
        'Genossenschaft Wohnungsbaugenossenschaft Netzwerk Mitglieder Verzeichnis'
      ]},
      { id: 'pt-lang', label: 'Portuguese-language discovery', queries: [
        'cooperativa economia solidaria rede membros diretorio brasil',
        'cooperativa federacao rede membros diretorio portugal',
        'mutualidade cooperativa rede membros diretorio'
      ]},
      { id: 'ar-lang', label: 'Arabic-language discovery', queries: [
        'تعاونية اقتصاد تضامني شبكة أعضاء دليل عربي',
        'cooperative solidarity economy network members directory arabic'
      ]},
      { id: 'zh-lang', label: 'Chinese-language discovery', queries: [
        'cooperative solidarity economy network members directory china taiwan',
        '合作社 联合会 成员 目录 团结经济'
      ]}
    ];
    strategies.push(...langStrategies);
  } else {
    // Wave 4+: vertical deep dives - rotate through focused sectors
    const verticalIndex = (wave - 4) % 8;
    const verticals = [
      { id: 'food-systems-deep', label: 'Food systems deep dive', queries: [
        'food sovereignty cooperative network members directory agroecology global',
        'community supported agriculture food commons network members directory',
        'seed saving cooperative indigenous food network members directory'
      ]},
      { id: 'energy-deep', label: 'Energy commons deep dive', queries: [
        'community energy cooperative members directory solar wind global',
        'energy democracy microgrid cooperative network members directory',
        'community owned renewable energy cooperative federation members'
      ]},
      { id: 'housing-deep', label: 'Housing commons deep dive', queries: [
        'community land trust housing cooperative network members directory global',
        'affordable housing cooperative federation members directory',
        'permanent affordability land trust cooperative network members'
      ]},
      { id: 'tech-commons-deep', label: 'Tech commons deep dive', queries: [
        'platform cooperative tech commons network members directory',
        'community broadband cooperative network members directory rural',
        'open source cooperative technology network members directory'
      ]},
      { id: 'health-commons-deep', label: 'Health commons deep dive', queries: [
        'community health cooperative network members directory global',
        'health cooperative mutual aid federation members directory',
        'community clinic health commons network members directory'
      ]},
      { id: 'finance-deep', label: 'Finance commons deep dive', queries: [
        'credit union cooperative finance network members directory global',
        'community development finance cooperative federation members',
        'mutual aid fund cooperative finance network members directory'
      ]},
      { id: 'media-commons-deep', label: 'Media commons deep dive', queries: [
        'community media cooperative network members directory global',
        'independent media cooperative federation members directory',
        'community radio cooperative network members directory'
      ]},
      { id: 'education-commons-deep', label: 'Education commons deep dive', queries: [
        'cooperative education network members directory global',
        'community school cooperative federation members directory',
        'free school cooperative education network members directory'
      ]}
    ];
    strategies.push(verticals[verticalIndex]);
    // Also add the base strategies so we're always doing something
    strategies.push(...buildStrategies(audit, registry, {}));
  }
  // Wave 5+: always append low-doc region strategies alongside whatever wave we're in,
  // so hard-to-reach countries get continuous attention even during vertical deep-dives.
  if (wave >= 5) {
    strategies.push(...buildLowDocStrategies(state || {}));
  }
  return strategies.length ? strategies : buildStrategies(audit, registry, {});
}

const registry = readJson(REGISTRY, []);
const queue = readJson(QUEUE, []);
const state = readJson(STATE, { run_count: 0, seen: {}, strategy_cursor: 0, wave: 1, cycles_completed: 0 });
if (!state.wave) state.wave = 1;
if (!state.cycles_completed) state.cycles_completed = 0;

const audit = runAudit();
// Build strategy list for current wave
const baseStrategies = buildStrategies(audit, registry, state);
const allStrategies = state.wave === 1 ? baseStrategies : buildDeepStrategies(state.wave, audit, registry, state);

// Detect wave boundary: if cursor would wrap, we just completed a cycle
const prevCursor = state.strategy_cursor || 0;
const nextCursor = (prevCursor + 1) % allStrategies.length;
if (nextCursor === 0 && prevCursor !== 0) {
  state.cycles_completed = (state.cycles_completed || 0) + 1;
  state.wave = (state.wave || 1) + 1;
  console.error(`[source-discovery] Wave ${state.wave - 1} complete after ${state.cycles_completed} cycles. Starting wave ${state.wave}.`);
}

const strategy = allStrategies[prevCursor % allStrategies.length];
state.strategy_cursor = nextCursor;
state.run_count = (state.run_count || 0) + 1;
state.last_run_at = now.toISOString();
state.last_strategy = strategy.id;

let searches = [];
let newLeads = [];
let duplicateCount = 0;
let filteredCount = 0;
for (const query of strategy.queries.slice(0, 3)) {
  const res = search(query, 5);
  searches.push({ query, ok: res.ok, provider: res.provider, error: res.error, count: res.results.length });
  for (const r of res.results) {
    if (!r.url) continue;
    const k = keyForLead(r);
    if (state.seen[k]) { duplicateCount++; continue; }
    const cls = classifyResult(r, strategy);
    const lead = {
      discovered_at: now.toISOString(),
      strategy: strategy.label,
      query,
      provider: res.provider || 'unknown',
      title: String(r.title || '').replace(/<[^>]+>/g, '').trim(),
      url: r.url,
      snippet: String(r.snippet || '').replace(/<[^>]+>/g, '').trim(),
      kind: cls.kind,
      confidence: cls.confidence,
      country_code: strategy.country_code || ''
    };
    Object.assign(lead, assessLeadQuality(r, lead, strategy));
    state.seen[k] = now.toISOString();
    if (lead.review_status === 'filtered') filteredCount++;
    newLeads.push(lead);
    appendJsonl(LEADS, lead);
    queueLead(queue, lead);
  }
}

writeJson(QUEUE, queue);
writeJson(STATE, state);

const reportPath = path.join(REPORT_DIR, `source-discovery-${today}.md`);
const lines = [];
lines.push(`# Commonweave Source Discovery - ${today}`);
lines.push('');
lines.push(`Latest run: ${now.toISOString()}`);
lines.push(`Strategy: ${strategy.label}`);
lines.push(`New leads this run: ${newLeads.length}`);
lines.push(`Duplicate results skipped: ${duplicateCount}`);
lines.push(`Queue length: ${queue.length}`);
lines.push('');
lines.push('## Searches');
for (const s of searches) lines.push(`- ${s.ok ? 'OK' : 'FAIL'} ${s.provider || ''}: ${s.query}${s.error ? ` (${s.error})` : ''}`);
lines.push('');
lines.push('## New leads');
for (const l of newLeads.slice(0, 25)) lines.push(`- [${l.kind}/${l.confidence}] ${l.title} - ${l.url}`);
fs.writeFileSync(reportPath, lines.join('\n') + '\n');

console.log(JSON.stringify({
  ok: true,
  generated_at: now.toISOString(),
  strategy: strategy.label,
  wave: state.wave,
  cycles_completed: state.cycles_completed,
  searches,
  new_leads: newLeads.length,
  duplicate_results: duplicateCount,
  filtered_results: filteredCount,
  queue_length: queue.length,
  report: reportPath
}, null, 2));

