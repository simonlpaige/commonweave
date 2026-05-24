#!/usr/bin/env node
/**
 * Commonweave ingest-opencorporates.js
 *
 * Enriches and discovers organizations via the OpenCorporates API.
 * OpenCorporates covers 200+ jurisdictions with legal entity registration data.
 *
 * Usage modes:
 *   1. Enrich existing DB orgs with legal registration data
 *   2. Search and discover new orgs by name/jurisdiction
 *   3. Single company lookup by jurisdiction + number
 *
 * Auth: api_token query param. Key in vault under:
 *   ## OpenCorporates / OPENCORPORATES_API_TOKEN
 *
 * Free access: OpenCorporates gives free API access to NGOs, journalists,
 * and public-benefit researchers. Apply at https://opencorporates.com/contact/
 * or sign up at https://opencorporates.com/users/sign_up (Permitted User path).
 *
 * Rate limits (free NGO tier): varies by plan; default sleep 1.5s between calls.
 *
 * Usage:
 *   node ingest-opencorporates.js --search "food cooperative" --jurisdiction us_mo --max 100
 *   node ingest-opencorporates.js --enrich-db --max 500
 *   node ingest-opencorporates.js --lookup us_mo/12345678
 *   node ingest-opencorporates.js --account-status
 *   node ingest-opencorporates.js --search "worker cooperative" --jurisdiction us --dry-run
 *
 * Jurisdiction codes: us (all US), us_mo (Missouri), us_ks (Kansas), gb (UK),
 *   de (Germany), fr (France), ng (Nigeria), ke (Kenya), in (India), etc.
 */
'use strict';

const fs = require('fs');
const path = require('path');
const https = require('https');
const { execFileSync } = require('child_process');

const ROOT = path.resolve(__dirname, '..');
const WS = path.resolve(ROOT, '..');
const DATA = path.join(ROOT, 'data');
const DB = path.join(DATA, 'commonweave_directory.db');
const QUEUE = path.join(DATA, 'ingest_queue.json');
const REPORT_DIR = path.join(DATA, 'opencorporates_reports');
const SQLITE = path.resolve(ROOT, '..', 'tools', 'bin', 'sqlite3.exe');

const apply = !process.argv.includes('--dry-run');
const enrichDb = process.argv.includes('--enrich-db');
const showAccountStatus = process.argv.includes('--account-status');
const maxRecords = Number(arg('--max', '200'));
const sleepMs = Number(arg('--sleep-ms', '1500'));
const searchQuery = arg('--search', '');
const jurisdiction = arg('--jurisdiction', '');
const lookupId = arg('--lookup', '');   // e.g. "us_mo/12345678"
const orgType = arg('--type', '');      // e.g. "cooperative", "nonprofit", "llc"

const BASE = 'https://api.opencorporates.com/v0.4.8';

function arg(name, fallback) {
  const i = process.argv.indexOf(name);
  return i >= 0 && process.argv[i + 1] ? process.argv[i + 1] : fallback;
}
function sleep(ms) { return new Promise(r => setTimeout(r, ms)); }
function q(s) { return String(s ?? '').replace(/'/g, "''"); }
function readJson(f, fb) { try { return JSON.parse(fs.readFileSync(f, 'utf8')); } catch { return fb; } }
function runSql(sql, json = true) {
  const args = json ? [DB, '-json', sql] : [DB, sql];
  const out = execFileSync(SQLITE, args, { encoding: 'utf8' });
  return json ? (out.trim() ? JSON.parse(out) : []) : out;
}

function loadApiToken() {
  if (process.env.OPENCORPORATES_API_TOKEN) return process.env.OPENCORPORATES_API_TOKEN;
  try {
    const secretsPath = path.join(WS, 'secrets.md');
    const text = fs.readFileSync(secretsPath, 'utf8');
    const m = text.match(/OPENCORPORATES_API_TOKEN=([^\s\r\n]+)/);
    if (m && m[1] !== 'PENDING_REGISTRATION') return m[1].trim();
  } catch {}
  return '';
}

function get(urlPath, params = {}) {
  const token = loadApiToken();
  if (!token) throw new Error('OPENCORPORATES_API_TOKEN not found in vault or env. Apply for free NGO access at https://opencorporates.com/contact/');
  return new Promise((resolve, reject) => {
    const qs = new URLSearchParams({ ...params, api_token: token }).toString();
    const fullPath = urlPath.includes('?') ? `${urlPath}&${qs}` : `${urlPath}?${qs}`;
    const options = {
      hostname: 'api.opencorporates.com',
      path: fullPath,
      method: 'GET',
      headers: {
        'Accept': 'application/json',
        'User-Agent': 'Commonweave-Directory/1.0 (open-data; hello@commonweave.earth)'
      }
    };
    const req = https.request(options, res => {
      let body = '';
      res.on('data', d => body += d);
      res.on('end', () => {
        if (res.statusCode === 429) { reject(new Error('OpenCorporates: rate limited - increase --sleep-ms')); return; }
        if (res.statusCode === 401 || res.statusCode === 403) { reject(new Error(`OpenCorporates auth error (${res.statusCode}): check OPENCORPORATES_API_TOKEN in vault`)); return; }
        if (res.statusCode !== 200) { reject(new Error(`OpenCorporates ${res.statusCode}: ${body.slice(0, 200)}`)); return; }
        try { resolve(JSON.parse(body)); } catch { reject(new Error(`Bad JSON: ${body.slice(0, 200)}`)); }
      });
    });
    req.on('error', reject);
    req.end();
  });
}

/**
 * Map an OpenCorporates company to a Commonweave ingest_queue entry.
 */
function toQueueEntry(company) {
  const jur = (company.jurisdiction_code || '').toUpperCase();
  // Map OC jurisdiction codes to ISO country codes
  const cc = jur.split('_')[0].toUpperCase() || '';
  const name = (company.name || '').trim();
  const id = `opencorporates-${company.jurisdiction_code}-${company.company_number}`;
  const active = !company.inactive && company.current_status !== 'Dissolved';
  return {
    id,
    name,
    type: 'organization',
    status: 'queued',
    country_code: cc,
    country: cc,
    website: company.registered_address_in_full || '',
    description: `${company.company_type || ''} (${company.current_status || 'unknown status'}) - registered ${company.incorporation_date || 'date unknown'}`,
    model_type: classifyOcCompany(company),
    framework_area: 'opencorporates',
    confidence: active ? 'high' : 'low',
    quality_score: scoreOcCompany(company),
    source: 'opencorporates',
    source_url: company.opencorporates_url || `https://opencorporates.com/companies/${company.jurisdiction_code}/${company.company_number}`,
    import_priority: active ? 'normal' : 'low',
    raw_json: {
      oc_company_number: company.company_number,
      oc_jurisdiction: company.jurisdiction_code,
      oc_type: company.company_type,
      oc_status: company.current_status,
      oc_inactive: company.inactive,
      incorporation_date: company.incorporation_date,
      dissolution_date: company.dissolution_date,
      registry_url: company.registry_url,
      opencorporates_url: company.opencorporates_url,
      ingested_at: new Date().toISOString()
    },
    ingested_at: new Date().toISOString()
  };
}

function classifyOcCompany(company) {
  const type = (company.company_type || '').toLowerCase();
  const name = (company.name || '').toLowerCase();
  if (/cooperative|co-op|coop/.test(type) || /cooperative|co-op/.test(name)) return 'cooperative';
  if (/mutual|building society/.test(type)) return 'mutual';
  if (/land trust/.test(name)) return 'land trust';
  if (/nonprofit|non-profit|foundation|charity/.test(type)) return 'nonprofit';
  if (/worker/.test(name)) return 'worker cooperative';
  return 'organization';
}

function scoreOcCompany(company) {
  let score = 60; // baseline - OC is high-quality legal data
  if (!company.inactive) score += 20;
  if (company.incorporation_date) score += 5;
  if (company.company_type) score += 5;
  // Cooperatives, mutual aid, land trusts get bonus
  const m = classifyOcCompany(company);
  if (['cooperative', 'worker cooperative', 'land trust', 'mutual'].includes(m)) score += 20;
  if (company.inactive || company.current_status === 'Dissolved') score -= 30;
  return Math.min(130, Math.max(0, score));
}

async function accountStatus() {
  const data = await get('/v0.4.8/account_status');
  console.log(JSON.stringify(data, null, 2));
}

async function lookupSingle(idPath) {
  // idPath = "us_mo/12345678"
  const data = await get(`/v0.4.8/companies/${idPath}`);
  console.log(JSON.stringify(data, null, 2));
}

async function searchAndQueue(queue, stats) {
  if (!searchQuery) { console.error('--search requires a query string'); process.exit(1); }
  let page = 1;
  let fetched = 0;
  console.error(`Searching: "${searchQuery}" jurisdiction=${jurisdiction || 'any'}`);
  while (fetched < maxRecords) {
    const params = { q: searchQuery, per_page: 30, page };
    if (jurisdiction) params.jurisdiction_code = jurisdiction;
    if (orgType) params.company_type = orgType;
    let data;
    try {
      data = await get('/v0.4.8/companies/search', params);
    } catch (e) {
      console.error(`Search error page ${page}: ${e.message}`);
      stats.errors++;
      break;
    }
    const companies = (data.results && data.results.companies) || [];
    if (!companies.length) break;
    for (const { company } of companies) {
      if (fetched >= maxRecords) break;
      const entry = toQueueEntry(company);
      if (queue.find(q => q.id === entry.id)) { stats.skipped++; continue; }
      queue.push(entry);
      stats.added++;
      fetched++;
    }
    const total = (data.results && data.results.total_count) || 0;
    const pages = Math.ceil(total / 30);
    console.error(`Page ${page}/${pages}: ${companies.length} companies, fetched=${fetched}`);
    if (page >= pages || page >= 100) break;
    page++;
    await sleep(sleepMs);
  }
}

async function enrichFromDb(queue, stats) {
  if (!fs.existsSync(DB)) { console.error('DB not found:', DB); process.exit(1); }
  // Pull orgs with no OC match yet, has a name + country
  const orgs = runSql(`SELECT id, name, country_code, website FROM organizations WHERE status='active' AND country_code != '' AND raw_json NOT LIKE '%oc_company_number%' ORDER BY updated_at DESC LIMIT ${maxRecords}`, true);
  console.error(`Enriching ${orgs.length} DB orgs`);
  for (const org of orgs) {
    const jur = (org.country_code || '').toLowerCase();
    let data;
    try {
      data = await get('/v0.4.8/companies/search', { q: org.name, jurisdiction_code: jur, per_page: 5 });
    } catch (e) {
      console.error(`Error enriching ${org.name}: ${e.message}`);
      stats.errors++;
      await sleep(sleepMs);
      continue;
    }
    const companies = (data.results && data.results.companies) || [];
    if (!companies.length) { stats.skipped++; await sleep(sleepMs); continue; }
    // Take best match (first result, same name fuzzy)
    const best = companies[0].company;
    const entry = toQueueEntry(best);
    entry.id = `oc-enrich-${org.id}`;
    entry.notes = `OC enrichment match for DB org: ${org.id}`;
    if (!queue.find(q => q.id === entry.id)) {
      queue.push(entry);
      stats.added++;
    } else {
      stats.skipped++;
    }
    await sleep(sleepMs);
  }
}

async function main() {
  fs.mkdirSync(REPORT_DIR, { recursive: true });
  const stats = { added: 0, skipped: 0, errors: 0 };

  if (showAccountStatus) { await accountStatus(); return; }
  if (lookupId) { await lookupSingle(lookupId); return; }

  let queue = readJson(QUEUE, []);

  if (enrichDb) {
    await enrichFromDb(queue, stats);
  } else if (searchQuery) {
    await searchAndQueue(queue, stats);
  } else {
    console.error('Modes: --search "query" [--jurisdiction us_mo] | --enrich-db | --lookup us_mo/12345 | --account-status');
    process.exit(1);
  }

  const reportPath = path.join(REPORT_DIR, `oc-ingest-${new Date().toISOString().replace(/[:.]/g, '-')}.json`);
  const result = { dry_run: !apply, stats, report_path: reportPath };
  fs.writeFileSync(reportPath, JSON.stringify({ ...result, queue_sample: queue.slice(-5) }, null, 2) + '\n');

  if (apply && stats.added > 0) {
    fs.writeFileSync(QUEUE, JSON.stringify(queue, null, 2) + '\n');
    console.error(`Wrote ${stats.added} new entries to queue`);
  } else if (!apply) {
    console.error(`[dry-run] Would add ${stats.added} entries`);
  }

  console.log(JSON.stringify(result, null, 2));
}

main().catch(e => { console.error('Fatal:', e.message); process.exit(1); });
