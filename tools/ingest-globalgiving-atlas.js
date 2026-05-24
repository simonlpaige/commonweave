#!/usr/bin/env node
/**
 * Commonweave ingest-globalgiving-atlas.js
 *
 * Pulls nonprofit records from the GlobalGiving Atlas V2 API and queues
 * them for the standard ingest-candidates gate.
 *
 * Atlas V2 gives us: name, mission, website, country, registration_id,
 * employee_count, year_founded, registration_active, and social links.
 *
 * Auth: x-api-key header. Key lives in the DPAPI vault under:
 *   ## GlobalGiving Atlas / GLOBALGIVING_ATLAS_API_KEY
 *
 * Usage:
 *   node ingest-globalgiving-atlas.js --country US --max 500
 *   node ingest-globalgiving-atlas.js --country KE,NG,GH --max 200
 *   node ingest-globalgiving-atlas.js --id US/EIN/300108263      # single lookup
 *   node ingest-globalgiving-atlas.js --country US --dry-run     # no queue writes
 *
 * Rate limits: Atlas imposes per-second and per-day caps. Default sleep is 1.2s
 * between pages. Use --sleep-ms to adjust.
 */
'use strict';

const fs = require('fs');
const path = require('path');
const https = require('https');

const ROOT = path.resolve(__dirname, '..');
const WS = path.resolve(ROOT, '..');
const DATA = path.join(ROOT, 'data');
const QUEUE = path.join(DATA, 'ingest_queue.json');
const REPORT_DIR = path.join(DATA, 'globalgiving_reports');

const apply = !process.argv.includes('--dry-run');
const maxRecords = Number(arg('--max', '500'));
const sleepMs = Number(arg('--sleep-ms', '1200'));
const singleId = arg('--id', '');       // e.g. "US/EIN/300108263"
const countries = (arg('--country', '') || '').split(',').map(s => s.trim().toUpperCase()).filter(Boolean);

const BASE = 'https://api.globalgiving.org/v2/atlas';

function arg(name, fallback) {
  const i = process.argv.indexOf(name);
  return i >= 0 && process.argv[i + 1] ? process.argv[i + 1] : fallback;
}
function sleep(ms) { return new Promise(r => setTimeout(r, ms)); }

function loadApiKey() {
  if (process.env.GLOBALGIVING_ATLAS_API_KEY) return process.env.GLOBALGIVING_ATLAS_API_KEY;
  try {
    const secretsPath = path.join(WS, 'secrets.md');
    const text = fs.readFileSync(secretsPath, 'utf8');
    const m = text.match(/GLOBALGIVING_ATLAS_API_KEY=([^\s\r\n]+)/);
    if (m) return m[1].trim();
  } catch {}
  return '';
}

function get(urlPath) {
  const apiKey = loadApiKey();
  if (!apiKey) throw new Error('GLOBALGIVING_ATLAS_API_KEY not found in vault or env');
  return new Promise((resolve, reject) => {
    const fullUrl = urlPath.startsWith('http') ? urlPath : `${BASE}${urlPath}`;
    const parsed = new URL(fullUrl);
    const options = {
      hostname: parsed.hostname,
      path: parsed.pathname + parsed.search,
      method: 'GET',
      headers: {
        'x-api-key': apiKey,
        'Accept': 'application/json',
        'User-Agent': 'Commonweave-Directory/1.0 (open-data; commonweave.earth)'
      }
    };
    const req = https.request(options, res => {
      let body = '';
      res.on('data', d => body += d);
      res.on('end', () => {
        if (res.statusCode === 401) { reject(new Error(`Atlas API: Unauthorized (check key and subscription at globalgiving.org/dy/v2/user/api/)`)); return; }
        if (res.statusCode === 403) { reject(new Error(`Atlas API: Forbidden (subscription may need Atlas plan)`)); return; }
        if (res.statusCode === 429) { reject(new Error(`Atlas API: Rate limited (slow down)`)); return; }
        if (res.statusCode !== 200) { reject(new Error(`Atlas API ${res.statusCode}: ${body.slice(0,200)}`)); return; }
        try { resolve(JSON.parse(body)); } catch { reject(new Error(`Bad JSON from Atlas: ${body.slice(0,200)}`)); }
      });
    });
    req.on('error', reject);
    req.end();
  });
}

/**
 * Map an Atlas org record to a Commonweave ingest_queue entry.
 */
function toQueueEntry(org, sourceCountry) {
  const cc = (org.registration_country || sourceCountry || '').toUpperCase();
  const website = org.website || '';
  const name = (org.name || '').trim();
  const id = `globalgiving-atlas-${org.id || `${cc}-${org.registration_id}`}`;
  return {
    id,
    name,
    type: 'organization',
    status: 'queued',
    country_code: cc,
    country: cc,
    website,
    description: org.mission || '',
    model_type: 'organization',
    framework_area: 'globalgiving-atlas',
    confidence: org.registration_active ? 'high' : 'medium',
    quality_score: scoreAtlasOrg(org),
    source: 'globalgiving-atlas-v2',
    source_url: `https://www.globalgiving.org/atlas/`,
    import_priority: org.registration_active ? 'high' : 'normal',
    raw_json: {
      atlas_id: org.id,
      registration_id: org.registration_id,
      registration_active: org.registration_active,
      irs_pub78: org.irs_pub78,
      employee_count: org.employee_count,
      volunteer_count: org.volunteer_count,
      year_founded: org.year_founded,
      phone: org.phone,
      website_board: org.website_board,
      website_contact: org.website_contact,
      website_staff: org.website_staff,
      website_donate: org.website_donate,
      website_works: org.website_works,
      ingested_at: new Date().toISOString()
    },
    ingested_at: new Date().toISOString()
  };
}

function scoreAtlasOrg(org) {
  // Start at 80 (high-confidence source), adjust for data completeness
  let score = 80;
  if (org.registration_active) score += 15;
  if (org.website && org.website_works !== false) score += 10;
  if (org.mission && org.mission.length > 20) score += 5;
  if (org.year_founded) score += 5;
  if (!org.website) score -= 20;
  return Math.min(130, Math.max(0, score));
}

async function lookupSingle(idPath) {
  console.error(`Looking up: ${BASE}/organizations/${idPath}`);
  const org = await get(`/organizations/${idPath}`);
  console.log(JSON.stringify(org, null, 2));
}

async function ingestCountry(cc, stats, queue) {
  // Atlas bulk endpoint: GET /v2/atlas/organizations/{country}
  // Returns paginated results; iterate via ?page= or ?offset=
  let page = 1;
  let fetched = 0;
  console.error(`[${cc}] Starting ingest...`);
  while (fetched < maxRecords) {
    let data;
    try {
      data = await get(`/organizations/${cc}?page=${page}`);
    } catch (e) {
      console.error(`[${cc}] page ${page} error: ${e.message}`);
      stats.errors++;
      break;
    }
    // Atlas paginates - handle both array and {organizations:[...]} shapes
    const orgs = Array.isArray(data) ? data :
      (data.organizations || data.items || data.results || []);
    if (!orgs.length) {
      console.error(`[${cc}] page ${page}: empty, done`);
      break;
    }
    for (const org of orgs) {
      if (fetched >= maxRecords) break;
      const entry = toQueueEntry(org, cc);
      const existing = queue.find(q => q.id === entry.id);
      if (existing) { stats.skipped++; continue; }
      queue.push(entry);
      stats.added++;
      fetched++;
    }
    console.error(`[${cc}] page ${page}: ${orgs.length} orgs, cumulative fetched=${fetched}`);
    if (orgs.length < 50) break; // last page (Atlas typically returns 50/page)
    page++;
    await sleep(sleepMs);
  }
}

async function main() {
  fs.mkdirSync(REPORT_DIR, { recursive: true });
  const stats = { added: 0, skipped: 0, errors: 0 };

  if (singleId) {
    await lookupSingle(singleId);
    return;
  }

  if (!countries.length) {
    console.error('Usage: node ingest-globalgiving-atlas.js --country US,KE,NG [--max 500] [--dry-run]');
    console.error('       node ingest-globalgiving-atlas.js --id US/EIN/300108263');
    process.exit(1);
  }

  // Load queue
  let queue = [];
  try { queue = JSON.parse(fs.readFileSync(QUEUE, 'utf8')); } catch {}

  for (const cc of countries) {
    await ingestCountry(cc, stats, queue);
  }

  const reportPath = path.join(REPORT_DIR, `globalgiving-ingest-${new Date().toISOString().replace(/[:.]/g,'-')}.json`);
  const result = { dry_run: !apply, countries, maxRecords, stats, report_path: reportPath };
  fs.writeFileSync(reportPath, JSON.stringify({ ...result, queue_sample: queue.slice(-10) }, null, 2) + '\n');

  if (apply && stats.added > 0) {
    fs.writeFileSync(QUEUE, JSON.stringify(queue, null, 2) + '\n');
    console.error(`Wrote ${stats.added} new entries to queue`);
  } else if (!apply) {
    console.error(`[dry-run] Would add ${stats.added} entries`);
  }

  console.log(JSON.stringify(result, null, 2));
}

main().catch(e => { console.error('Fatal:', e.message); process.exit(1); });
