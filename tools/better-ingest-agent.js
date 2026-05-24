#!/usr/bin/env node
/**
 * Commonweave better-ingest-agent.js
 *
 * Coverage-repair ingest agent. Uses the lesson from prior runs:
 * - bulk structured sources (Wikidata, IRS/BMF, known directories) produced rows;
 * - broad scraping mostly produced connector/source pages that need review;
 * - thin-country repair needs targeted country/class queries, not another beige web sweep.
 *
 * Default mode is dry-run. Use --apply for DB writes. Writes reports either way.
 */
'use strict';

const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const https = require('https');
const { URLSearchParams } = require('url');
const { execFileSync } = require('child_process');

const ROOT = path.resolve(__dirname, '..');
const DATA = path.join(ROOT, 'data');
const DB = path.join(DATA, 'commonweave_directory.db');
const SQLITE = path.resolve(ROOT, '..', 'tools', 'bin', 'sqlite3.exe');
const REPORT_DIR = path.join(DATA, 'better_ingest_reports');
const QUEUE = path.join(DATA, 'ingest_queue.json');

const apply = process.argv.includes('--apply');
const runWebDiscovery = process.argv.includes('--web-discovery');
const maxCountries = Number(arg('--max-countries', '12'));
const maxPerQuery = Number(arg('--max-per-query', '80'));
const maxInserts = Number(arg('--max-inserts', '250'));
const maxExisting = Number(arg('--max-existing', '200'));  // raised from 3 — was excluding India(81), Indonesia(37), Nigeria(68) etc.
const sleepMs = Number(arg('--sleep-ms', '3500'));
const combinedQuery = !process.argv.includes('--per-class');
const skipWikidata = process.argv.includes('--skip-wikidata');
const stopOnRateLimit = !process.argv.includes('--ignore-rate-limit');

const WIKIDATA = 'https://query.wikidata.org/sparql';

const COUNTRY_QID = {
  AF:'Q889',AL:'Q222',DZ:'Q262',AO:'Q916',AR:'Q414',AM:'Q399',AU:'Q408',AT:'Q40',AZ:'Q227',BD:'Q902',
  BE:'Q31',BJ:'Q962',BO:'Q750',BA:'Q225',BR:'Q155',BG:'Q219',BF:'Q965',MM:'Q836',BI:'Q967',KH:'Q424',
  CM:'Q1009',CA:'Q16',CF:'Q929',TD:'Q657',CL:'Q298',CN:'Q148',CO:'Q739',CG:'Q971',CR:'Q800',CI:'Q1008',
  HR:'Q224',CU:'Q241',CY:'Q229',CZ:'Q213',DK:'Q35',DO:'Q786',EC:'Q736',EG:'Q79',SV:'Q792',ET:'Q115',
  FI:'Q33',FR:'Q142',GA:'Q1000',GE:'Q230',DE:'Q183',GH:'Q117',GR:'Q41',GT:'Q774',GN:'Q1006',GY:'Q734',
  HT:'Q790',HN:'Q783',HU:'Q28',IN:'Q668',ID:'Q252',IQ:'Q796',IE:'Q27',IL:'Q801',IT:'Q38',JM:'Q766',
  JP:'Q17',JO:'Q810',KZ:'Q232',KE:'Q114',KR:'Q884',XK:'Q1246',KW:'Q817',KG:'Q813',LA:'Q819',LB:'Q822',
  LR:'Q1014',LY:'Q1016',LT:'Q37',MG:'Q1019',MW:'Q1020',MY:'Q833',ML:'Q912',MR:'Q1025',MX:'Q96',MD:'Q217',
  MN:'Q711',MA:'Q1028',MZ:'Q1029',NA:'Q1030',NP:'Q837',NL:'Q55',NZ:'Q664',NI:'Q811',NE:'Q1032',NG:'Q1033',
  NO:'Q20',PK:'Q843',PA:'Q804',PG:'Q691',PY:'Q733',PE:'Q419',PH:'Q928',PL:'Q36',PT:'Q45',RO:'Q218',
  RW:'Q1037',RS:'Q403',SN:'Q1041',SL:'Q1044',SO:'Q1045',ZA:'Q258',ES:'Q29',LK:'Q854',SD:'Q1049',SR:'Q730',
  SE:'Q34',CH:'Q39',SY:'Q858',TW:'Q865',TZ:'Q924',TH:'Q869',TG:'Q945',TN:'Q948',TR:'Q43',TM:'Q874',
  UG:'Q1036',UA:'Q212',GB:'Q145',US:'Q30',UY:'Q77',UZ:'Q265',VE:'Q717',VN:'Q881',YE:'Q805',ZM:'Q953',ZW:'Q954',
  BT:'Q917',BN:'Q921',CV:'Q1011',DJ:'Q977',ER:'Q986',FJ:'Q712',GQ:'Q983',KM:'Q970',LA:'Q819',MV:'Q826',
  QA:'Q846',SB:'Q685',ST:'Q1039',SZ:'Q1050',TL:'Q574',TT:'Q754',VU:'Q686'
};

const ORG_CLASSES = [
  { qid:'Q4539', label:'cooperative', model:'cooperative', area:'cooperatives' },
  { qid:'Q1365976', label:'credit union', model:'cooperative finance', area:'cooperatives' },
  { qid:'Q23901820', label:'mutual aid society', model:'mutual aid', area:'mutual aid' },
  { qid:'Q1164282', label:'worker cooperative', model:'worker cooperative', area:'cooperatives' },
  { qid:'Q1129318', label:'housing cooperative', model:'housing cooperative', area:'housing' },
  { qid:'Q1120762', label:'agricultural cooperative', model:'agricultural cooperative', area:'food systems' },
  { qid:'Q1371819', label:'community land trust', model:'land trust', area:'land commons' },
  { qid:'Q1750854', label:'social enterprise', model:'social enterprise', area:'solidarity economy' }
];

function arg(name, fallback) { const i = process.argv.indexOf(name); return i >= 0 && process.argv[i + 1] ? process.argv[i + 1] : fallback; }
function q(s) { return String(s ?? '').replace(/'/g, "''"); }
function slug(s) { return String(s || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 80); }
function sha(s) { return crypto.createHash('sha1').update(String(s)).digest('hex').slice(0, 16); }
function nowIso() { return new Date().toISOString(); }
function sleep(ms) { return new Promise(r => setTimeout(r, ms)); }
function readJson(file, fallback) { try { return JSON.parse(fs.readFileSync(file, 'utf8')); } catch { return fallback; } }
function writeJson(file, value) { fs.writeFileSync(file, JSON.stringify(value, null, 2) + '\n'); }
function runSql(sql, json = true) {
  const args = json ? [DB, '-json', sql] : [DB, sql];
  const out = execFileSync(SQLITE, args, { encoding:'utf8' });
  return json ? (out.trim() ? JSON.parse(out) : []) : out;
}
function host(url) { try { return new URL(url).hostname.replace(/^www\./,'').toLowerCase(); } catch { return ''; } }
function rootUrl(url) { try { const u = new URL(url); return `${u.protocol}//${u.hostname.replace(/^www\./,'')}/`; } catch { return url || ''; } }
function normUrl(url) { return rootUrl(url).toLowerCase().replace(/^https?:\/\//,'').replace(/^www\./,'').replace(/\/$/,''); }

async function fetchJson(url, params) {
  const full = `${url}?${new URLSearchParams(params).toString()}`;
  return new Promise((resolve, reject) => {
    const req = https.get(full, { headers: { 'User-Agent':'CommonweaveBetterIngest/0.1 (https://commonweave.earth; local research agent)', 'Accept':'application/sparql-results+json' }, timeout: 60000 }, res => {
      let body = '';
      res.on('data', d => body += d);
      res.on('end', () => {
        if (res.statusCode < 200 || res.statusCode >= 300) return reject(new Error(`HTTP ${res.statusCode}: ${body.slice(0,180)}`));
        try { resolve(JSON.parse(body)); } catch (e) { reject(e); }
      });
    });
    req.on('timeout', () => req.destroy(new Error('timeout')));
    req.on('error', reject);
  });
}

function thinCountries() {
  const rows = runSql("SELECT country_code AS cc, COALESCE(country, country_code) AS country, COUNT(*) AS count FROM organizations WHERE country_code IS NOT NULL AND country_code != '' GROUP BY country_code ORDER BY count ASC, country_code ASC");
  return rows.filter(r => COUNTRY_QID[r.cc] && Number(r.count) <= maxExisting).slice(0, maxCountries);
}

function sparqlFor(cc, cls) {
  return `SELECT DISTINCT ?org ?orgLabel ?desc ?website ?countryLabel ?hqLabel WHERE {\n  ?org wdt:P31/wdt:P279* wd:${cls.qid} .\n  ?org wdt:P17 wd:${COUNTRY_QID[cc]} .\n  OPTIONAL { ?org schema:description ?desc . FILTER(LANG(?desc) = "en") }\n  OPTIONAL { ?org wdt:P856 ?website }\n  OPTIONAL { ?org wdt:P159 ?hq }\n  SERVICE wikibase:label { bd:serviceParam wikibase:language "en,es,fr,pt,de,ar,ru,zh". ?org rdfs:label ?orgLabel. ?org wdt:P17 ?country. ?country rdfs:label ?countryLabel. ?hq rdfs:label ?hqLabel. }\n} LIMIT ${maxPerQuery}`;
}

function bindingToCandidate(b, cc, country, cls) {
  const qid = String(b.org?.value || '').split('/').pop();
  const name = String(b.orgLabel?.value || '').trim();
  if (!qid || !name || /^Q\d+$/.test(name)) return null;
  const website = String(b.website?.value || '').trim();
  const desc = String(b.desc?.value || '').trim();
  const hq = String(b.hqLabel?.value || '').trim();
  const countryName = String(b.countryLabel?.value || country || cc).trim();
  return {
    id: `better-wikidata-${qid}`,
    name,
    description: desc,
    website,
    city: hq,
    state_province: '',
    country: countryName || cc,
    country_code: cc,
    framework_area: cls.area,
    model_type: cls.model,
    tier: 'candidate',
    source: 'commonweave-better-ingest-agent:wikidata',
    source_file: `https://www.wikidata.org/wiki/${qid}`,
    status: 'candidate',
    legibility: 'formal',
    raw_json: { wikidata_qid: qid, class_qid: cls.qid, class_label: cls.label, agent: 'better-ingest-agent', fetched_at: nowIso() }
  };
}

function duplicateMatches(c) {
  const clauses = [];
  clauses.push(`id='${q(c.id)}'`);
  clauses.push(`lower(name)=lower('${q(c.name)}') AND country_code='${q(c.country_code)}'`);
  if (c.website) clauses.push(`lower(replace(replace(rtrim(website,'/'),'https://',''),'http://',''))='${q(normUrl(c.website))}'`);
  const sql = `SELECT id,name,country_code,website,source FROM organizations WHERE ${clauses.map(x => `(${x})`).join(' OR ')} LIMIT 5`;
  return runSql(sql);
}

function insertCandidate(c) {
  const id = c.id || `better-${sha(c.name + c.country_code + c.website)}`;
  const now = nowIso();
  const sql = `INSERT INTO organizations (id,name,description,website,city,state_province,country,country_code,framework_area,model_type,tier,source,source_file,status,legibility,raw_json,created_at,updated_at) VALUES ('${q(id)}','${q(c.name)}','${q(c.description)}','${q(rootUrl(c.website))}','${q(c.city)}','${q(c.state_province)}','${q(c.country)}','${q(c.country_code)}','${q(c.framework_area)}','${q(c.model_type)}','${q(c.tier)}','${q(c.source)}','${q(c.source_file)}','${q(c.status)}','${q(c.legibility)}','${q(JSON.stringify(c.raw_json || {}))}','${now}','${now}')`;
  runSql(sql, false);
  return id;
}

function addWebReviewTasks(targets, report) {
  const queue = readJson(QUEUE, []);
  let added = 0;
  for (const t of targets.slice(0, Math.min(8, targets.length))) {
    const queries = [
      `${t.cc} cooperative federation members directory`,
      `${t.cc} solidarity economy network members`,
      `${t.cc} community networks mutual aid cooperative directory`
    ];
    for (const query of queries) {
      const id = `better-source-search-${slug(t.cc)}-${sha(query)}`;
      if (queue.some(x => x.id === id)) continue;
      queue.push({
        id,
        type: 'source-search',
        name: `Find direct org directory sources for ${t.cc}`,
        country: t.country || t.cc,
        country_code: t.cc,
        website: '',
        description: query,
        framework_area: 'coverage repair',
        model_type: 'research task',
        legibility: 'unknown',
        status: 'queued',
        source: 'commonweave-better-ingest-agent',
        confidence: 'medium',
        raw_json: { query, seeded_at: nowIso(), reason: 'thin-country coverage repair' },
        notes: 'Use this to find reusable member directories. Do not bulk-import sensitive/social-only groups.'
      });
      added++;
    }
  }
  writeJson(QUEUE, queue);
  report.web_review_tasks_added = added;
  report.queue_length = queue.length;
}

function combinedSparqlFor(cc) {
  const values = ORG_CLASSES.map(c => `(wd:${c.qid} "${c.label.replace(/"/g, '')}" "${c.model.replace(/"/g, '')}" "${c.area.replace(/"/g, '')}")`).join(' ');
  return `SELECT DISTINCT ?org ?orgLabel ?desc ?website ?countryLabel ?hqLabel ?classQid ?classLabel ?model ?area WHERE {\n  VALUES (?class ?classLabel ?model ?area) { ${values} }\n  ?org wdt:P31/wdt:P279* ?class .\n  ?org wdt:P17 wd:${COUNTRY_QID[cc]} .\n  BIND(REPLACE(STR(?class), "^.*(/|#)", "") AS ?classQid)\n  OPTIONAL { ?org schema:description ?desc . FILTER(LANG(?desc) = "en") }\n  OPTIONAL { ?org wdt:P856 ?website }\n  OPTIONAL { ?org wdt:P159 ?hq }\n  SERVICE wikibase:label { bd:serviceParam wikibase:language "en,es,fr,pt,de,ar,ru,zh". ?org rdfs:label ?orgLabel. ?org wdt:P17 ?country. ?country rdfs:label ?countryLabel. ?hq rdfs:label ?hqLabel. }\n} LIMIT ${maxPerQuery}`;
}
function bindingToCombinedCandidate(b, cc, country) {
  const cls = {
    qid: String(b.classQid?.value || '').trim(),
    label: String(b.classLabel?.value || 'structured class').trim(),
    model: String(b.model?.value || 'cooperative').trim(),
    area: String(b.area?.value || 'coverage repair').trim()
  };
  return bindingToCandidate(b, cc, country, cls);
}

async function main() {
  if (!fs.existsSync(SQLITE)) throw new Error(`Missing sqlite binary ${SQLITE}`);
  if (!fs.existsSync(DB)) throw new Error(`Missing DB ${DB}`);
  fs.mkdirSync(REPORT_DIR, { recursive:true });

  const targets = thinCountries();
  if (skipWikidata) {
    const report = { generated_at: nowIso(), dry_run: !apply, skip_wikidata: true, targets, maxCountries, maxExisting, web_review_tasks_added: 0 };
    if (runWebDiscovery) addWebReviewTasks(targets, report);
    const stamp = new Date().toISOString().replace(/[:.]/g, '-');
    const jsonPath = path.join(REPORT_DIR, 'better-ingest-' + stamp + '.json');
    writeJson(jsonPath, report);
    console.log(JSON.stringify({ ok:true, dry_run:report.dry_run, skip_wikidata:true, targets:targets.length, web_review_tasks_added:report.web_review_tasks_added || 0, report:jsonPath }, null, 2));
    return;
  }
  const report = { generated_at: nowIso(), dry_run: !apply, targets, maxCountries, maxExisting, maxPerQuery, maxInserts, queries: [], candidates_found: 0, duplicate_skips: 0, would_insert: 0, inserted: 0, errors: [] };
  const seenQids = new Set();
  const insertables = [];
  let rateLimited = false;

  for (const t of targets) {
    if (combinedQuery) {
      const qrec = { country_code: t.cc, existing_count: Number(t.count), class: 'combined-structured-classes', results: 0, error: null };
      try {
        const data = await fetchJson(WIKIDATA, { query: combinedSparqlFor(t.cc), format:'json' });
        const bindings = data.results?.bindings || [];
        qrec.results = bindings.length;
        for (const b of bindings) {
          const c = bindingToCombinedCandidate(b, t.cc, t.country);
          if (!c || seenQids.has(c.raw_json.wikidata_qid)) continue;
          seenQids.add(c.raw_json.wikidata_qid);
          report.candidates_found++;
          const matches = duplicateMatches(c);
          if (matches.length) { report.duplicate_skips++; continue; }
          insertables.push(c);
        }
      } catch (e) {
        qrec.error = e.message;
        report.errors.push(qrec);
        if (stopOnRateLimit && /HTTP 429/.test(e.message)) { report.stopped_reason = 'wikidata-rate-limit'; report.queries.push(qrec); rateLimited = true; }
      }
      report.queries.push(qrec);
      if (rateLimited) break;
      await sleep(sleepMs);
    } else {
      for (const cls of ORG_CLASSES) {
        const query = sparqlFor(t.cc, cls);
        const qrec = { country_code: t.cc, existing_count: Number(t.count), class: cls.label, results: 0, error: null };
        try {
          const data = await fetchJson(WIKIDATA, { query, format:'json' });
          const bindings = data.results?.bindings || [];
          qrec.results = bindings.length;
          for (const b of bindings) {
            const c = bindingToCandidate(b, t.cc, t.country, cls);
            if (!c || seenQids.has(c.raw_json.wikidata_qid)) continue;
            seenQids.add(c.raw_json.wikidata_qid);
            report.candidates_found++;
            const matches = duplicateMatches(c);
            if (matches.length) { report.duplicate_skips++; continue; }
            insertables.push(c);
          }
        } catch (e) {
          qrec.error = e.message;
          report.errors.push(qrec);
          if (stopOnRateLimit && /HTTP 429/.test(e.message)) { report.stopped_reason = 'wikidata-rate-limit'; report.queries.push(qrec); rateLimited = true; }
        }
        report.queries.push(qrec);
        if (rateLimited) break;
        await sleep(sleepMs);
        if (insertables.length >= maxInserts) break;
      }
    }
    if (rateLimited || insertables.length >= maxInserts) break;
  }

  for (const c of insertables.slice(0, maxInserts)) {
    report.would_insert++;
    if (apply) {
      insertCandidate(c);
      report.inserted++;
    }
  }
  report.sample_insertables = insertables.slice(0, 25).map(c => ({ name:c.name, country_code:c.country_code, website:c.website, class:c.raw_json.class_label, source_file:c.source_file }));

  if (runWebDiscovery) addWebReviewTasks(targets, report);

  const stamp = new Date().toISOString().replace(/[:.]/g, '-');
  const jsonPath = path.join(REPORT_DIR, 'better-ingest-' + stamp + '.json');
  const mdPath = path.join(REPORT_DIR, `better-ingest-${stamp}.md`);
  writeJson(jsonPath, report);
  const lines = [];
  lines.push(`# Commonweave Better Ingest Agent - ${report.generated_at}`,'');
  lines.push(`Mode: ${report.dry_run ? 'dry-run' : 'apply'}`);
  lines.push(`Targets: ${targets.map(t => `${t.cc}(${t.count})`).join(', ')}`);
  lines.push(`Candidates found: ${report.candidates_found}`);
  lines.push(`Duplicate skips: ${report.duplicate_skips}`);
  lines.push(`${report.dry_run ? 'Would insert' : 'Inserted'}: ${report.dry_run ? report.would_insert : report.inserted}`);
  if (report.web_review_tasks_added != null) lines.push(`Web review tasks added: ${report.web_review_tasks_added}`);
  lines.push('','## Sample insertables');
  for (const c of report.sample_insertables) lines.push(`- ${c.country_code} [${c.class}] ${c.name} - ${c.website || c.source_file}`);
  lines.push('','## Read');
  lines.push('Wikidata is productive but formal/notability-biased. Use this as one lane, then feed thin countries into connector-specific source review for the hundreds of thousands still outside formal registries.');
  fs.writeFileSync(mdPath, lines.join('\n') + '\n');

  console.log(JSON.stringify({ ok:true, dry_run:report.dry_run, targets:targets.length, candidates_found:report.candidates_found, duplicate_skips:report.duplicate_skips, would_insert:report.would_insert, inserted:report.inserted, web_review_tasks_added:report.web_review_tasks_added || 0, report:jsonPath }, null, 2));
}

main().catch(e => { console.error(e.stack || e.message); process.exit(1); });




