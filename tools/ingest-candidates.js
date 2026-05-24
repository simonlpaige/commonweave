#!/usr/bin/env node
/**
 * Commonweave ingest-candidates.js
 *
 * Conservative bridge from source discovery queue -> directory DB.
 * Default is dry-run. `--apply` mutates the DB and queue.
 *
 * Philosophy: this is a food mill, not a wood chipper. It imports only
 * high-confidence organization candidates with provenance, dedupes first,
 * and writes a review report for everything else.
 */
'use strict';

const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');
const crypto = require('crypto');

const ROOT = path.resolve(__dirname, '..');
const DB = path.join(ROOT, 'data', 'commonweave_directory.db');
const QUEUE = path.join(ROOT, 'data', 'ingest_queue.json');
const REPORT_DIR = path.join(ROOT, 'data', 'classification_reports');
const SQLITE = path.resolve(ROOT, '..', 'tools', 'bin', 'sqlite3.exe');

const apply = process.argv.includes('--apply');
const explicitOnly = process.argv.includes('--explicit-seeds-only');
const promoteDiscovered = process.argv.includes('--promote-discovered');
const minQuality = Number(argValue('--min-quality', '115'));
const limit = Number(argValue('--limit', '0'));

function argValue(name, fallback) {
  const i = process.argv.indexOf(name);
  return i >= 0 && process.argv[i + 1] ? process.argv[i + 1] : fallback;
}
function run(sql, json = false) {
  const args = json ? [DB, '-json', sql] : [DB, sql];
  const out = execFileSync(SQLITE, args, { encoding: 'utf8' });
  return json ? (out.trim() ? JSON.parse(out) : []) : out;
}
function q(v) { return v == null ? '' : String(v).replace(/'/g, "''"); }
function norm(v) { return String(v || '').trim(); }
function normUrl(v) { return norm(v).toLowerCase().replace(/^https?:\/\//, '').replace(/^www\./, '').replace(/\/$/, ''); }
function rootUrl(v) {
  try {
    const u = new URL(v);
    return `${u.protocol}//${u.hostname.replace(/^www\./, '')}/`;
  } catch {
    return v || '';
  }
}
function hostname(v) {
  try { return new URL(v).hostname.replace(/^www\./, '').toLowerCase(); } catch { return ''; }
}
function idFor(item) {
  return 'candidate-' + crypto.createHash('sha1').update(`${item.name}|${item.country_code}|${item.website}`).digest('hex').slice(0, 16);
}
function dedup(item) {
  const name = q((item.name || '').toLowerCase());
  const cc = q(item.country_code || '');
  const website = q(normUrl(item.website));
  const root = q(normUrl(rootUrl(item.website)));
  const hits = [];
  if (name && cc) hits.push(...run(`SELECT id,name,status,website,country_code FROM organizations WHERE lower(name)= '${name}' AND country_code='${cc}' LIMIT 10`, true));
  if (website) hits.push(...run(`SELECT id,name,status,website,country_code FROM organizations WHERE lower(replace(replace(rtrim(website,'/'),'https://',''),'http://',''))='${website}' LIMIT 10`, true));
  if (root && root !== website) hits.push(...run(`SELECT id,name,status,website,country_code FROM organizations WHERE lower(replace(replace(rtrim(website,'/'),'https://',''),'http://',''))='${root}' LIMIT 10`, true));
  const seen = new Set();
  return hits.filter(h => { const k = h.id; if (seen.has(k)) return false; seen.add(k); return true; });
}
function cleanNameFromLead(item) {
  let name = norm(item.name).replace(/<[^>]+>/g, '');
  name = name.replace(/\s+/g, ' ').trim();
  const generic = /^(about|about us|home|homepage|what we do|what is the cni\??|resources|projects|members|directory|partners|contact)$/i;
  const parts = name.split(/\s+(?:\||-|–|—|\/\/)\s+/).map(s => s.trim()).filter(Boolean);
  if (parts.length > 1) {
    if (generic.test(parts[0]) || /^(about|resources|projects|members|directory|partners|what we do)/i.test(parts[0])) name = parts[parts.length - 1];
    else if (/official website|city of|government/i.test(parts[parts.length - 1])) name = parts[0];
  }
  name = name
    .replace(/\s*\|\s*official website$/i, '')
    .replace(/\s*-\s*official website$/i, '')
    .replace(/^About\s+(?:\/\/|-|\|)\s*/i, '')
    .trim();
  return name || norm(item.name);
}
function inferCountryCode(item) {
  const cc = norm(item.country_code).toUpperCase();
  if (cc) return cc;
  const text = `${item.name || ''} ${item.description || ''} ${item.website || ''}`.toLowerCase();
  const host = hostname(item.website);
  if (/kansas city|missouri|rural broadband|\.org\/$/.test(text) && /kcdigitaldrive|w-t-a|rural|broadband/.test(text)) return 'US';
  if (/mexico|méxico|chiapas|zapatista|congreso nacional indígena|congresonacionalindigena/.test(text) || host.endsWith('.mx')) return 'MX';
  return '';
}
function isPageNotOrg(item, cleanedName) {
  const title = norm(item.name).toLowerCase();
  const pathish = (() => { try { return new URL(item.website).pathname.toLowerCase(); } catch { return ''; } })();
  if (/article|blog|news|press|event|meeting|agenda|minutes|pdf/.test(pathish)) return true;
  if (/\b(article|meeting|agenda|minutes|press release|event)\b/.test(title)) return true;
  if (/^(about|what we do|resources|projects|members|directory|partners)$/i.test(cleanedName)) return true;
  return false;
}
function scoreCandidate(item) {
  const cleanedName = cleanNameFromLead(item);
  const country_code = inferCountryCode(item);
  const quality = Number(item.quality_score || 0);
  const confidence = norm(item.confidence).toLowerCase();
  const priority = norm(item.import_priority).toLowerCase();
  const type = norm(item.type);
  const reasons = [];
  let score = quality;

  if (['organization', 'organization-lead'].includes(type)) score += 15;
  if (['network-connector', 'directory-source'].includes(type)) { score -= 25; reasons.push('connector-or-source-page-not-direct-org'); }
  if (confidence === 'high') score += 10;
  if (priority === 'high') score += 10;
  if (country_code) score += 10;
  else reasons.push('missing-country-code');
  if (!item.website) { score -= 40; reasons.push('missing-website'); }
  if (isPageNotOrg(item, cleanedName)) { score -= 30; reasons.push('looks-like-page-not-org'); }
  if (/facebook\.com|linkedin\.com|twitter\.com|x\.com|eventbrite\.com/.test(String(item.website || '').toLowerCase())) { score -= 25; reasons.push('social-or-event-page'); }
  if (cleanedName.length < 3) { score -= 30; reasons.push('weak-name'); }

  const host = hostname(item.website);
  const pathDepth = (() => { try { return new URL(item.website).pathname.split('/').filter(Boolean).length; } catch { return 99; } })();
  if (pathDepth > 1) { score -= 20; reasons.push('deep-page-needs-human-review'); }
  const sourceText = [host, item.website || '', item.name || '', item.description || ''].join(' ').toLowerCase();
  if (/tandfonline|digitalcommons|eesi\\.org|iwgia\\.org|culturalsurvival|podcast|article|news|blog|publication|resources/.test(sourceText)) { score -= 35; reasons.push('article-or-publication-source'); }
  const directOrgType = ['organization', 'organization-lead'].includes(type);
  const importable = directOrgType && score >= minQuality && !reasons.includes('missing-website') && !reasons.includes('looks-like-page-not-org') && !reasons.includes('social-or-event-page') && !reasons.includes('connector-or-source-page-not-direct-org') && !reasons.includes('deep-page-needs-human-review') && !reasons.includes('article-or-publication-source') && country_code;
  return { cleanedName, country_code, score: Math.max(0, Math.min(140, score)), importable, reasons };
}
function toOrganizationCandidate(item, gate) {
  const raw = { ...(item.raw_json || {}), ingest_queue_id: item.id, original_name: item.name, confidence: item.confidence || '', quality_score: item.quality_score || 0, import_gate_score: gate.score };
  return {
    id: item.id,
    name: gate.cleanedName,
    country: item.country || gate.country_code,
    country_code: gate.country_code,
    state_province: item.state_province || '',
    city: item.city || '',
    website: rootUrl(item.website),
    description: item.description || '',
    framework_area: item.framework_area || 'coverage repair',
    model_type: item.model_type || item.type || 'organization-lead',
    legibility: item.legibility || 'unknown',
    source: item.source || 'commonweave-ingest-candidates',
    source_url: item.source_url || item.website || '',
    confidence: item.confidence || '',
    raw_json: raw,
    notes: item.notes || ''
  };
}
function insert(item) {
  const id = idFor(item);
  const now = new Date().toISOString();
  const raw = JSON.stringify({ ...(item.raw_json || {}), notes: item.notes || '' });
  const sql = `INSERT INTO organizations (
    id,name,description,website,city,state_province,country,country_code,framework_area,model_type,tier,source,source_file,status,legibility,raw_json,created_at,updated_at
  ) VALUES (
    '${q(id)}','${q(item.name)}','${q(item.description)}','${q(item.website)}','${q(item.city)}','${q(item.state_province)}','${q(item.country)}','${q(item.country_code)}','${q(item.framework_area)}','${q(item.model_type)}','candidate','${q(item.source)}','${q(item.source_url)}','candidate','${q(item.legibility || 'unknown')}','${q(raw)}','${now}','${now}'
  );`;
  run(sql);
  return id;
}

if (!fs.existsSync(SQLITE)) throw new Error(`Missing sqlite binary: ${SQLITE}`);
if (!fs.existsSync(DB)) throw new Error(`Missing DB: ${DB}`);
if (!fs.existsSync(QUEUE)) throw new Error(`Missing queue: ${QUEUE}`);
fs.mkdirSync(REPORT_DIR, { recursive: true });

const queue = JSON.parse(fs.readFileSync(QUEUE, 'utf8'));
let considered = 0, wouldInsert = 0, inserted = 0, skipped = 0, duplicates = 0, reviewed = 0;
const report = [];
const candidates = [];

for (const item of queue) {
  const oldExplicit = item.type === 'organization' && ['queued', 'candidate'].includes(item.status);
  const discovered = promoteDiscovered && ['discovered', 'candidate'].includes(item.status) && ['organization-lead', 'network-connector', 'directory-source'].includes(item.type);
  if (!oldExplicit && !discovered) continue;
  if (explicitOnly && !String(item.id || '').startsWith('seed-')) continue;
  const gate = discovered ? scoreCandidate(item) : { cleanedName: item.name, country_code: item.country_code || '', score: 999, importable: true, reasons: [] };
  const candidate = discovered ? toOrganizationCandidate(item, gate) : item;
  considered++;
  reviewed++;
  candidates.push({ item, gate, candidate });
}

for (const row of candidates.sort((a, b) => b.gate.score - a.gate.score)) {
  if (limit && inserted + wouldInsert >= limit) break;
  const { item, gate, candidate } = row;
  if (!gate.importable) {
    skipped++;
    report.push({ id: item.id, action: 'needs-review', score: gate.score, reasons: gate.reasons, name: item.name, proposed_name: gate.cleanedName, website: item.website });
    if (apply && item.status === 'discovered') {
      item.status = 'review-needed';
      item.import_gate = { score: gate.score, reasons: gate.reasons, proposed_name: gate.cleanedName, checked_at: new Date().toISOString() };
    }
    continue;
  }
  const matches = dedup(candidate);
  if (matches.length) {
    skipped++;
    duplicates++;
    report.push({ id: item.id, action: 'skip-duplicate', score: gate.score, proposed_name: candidate.name, matches });
    if (apply) {
      item.status = item.status === 'queued' ? 'duplicate-found' : 'duplicate-found';
      item.duplicate_matches = matches;
      item.import_gate = { score: gate.score, proposed_name: candidate.name, checked_at: new Date().toISOString() };
    }
    continue;
  }
  wouldInsert++;
  if (apply) {
    const dbid = insert(candidate);
    inserted++;
    item.status = 'inserted';
    item.inserted_at = new Date().toISOString();
    item.inserted_id = dbid;
    item.import_gate = { score: gate.score, proposed_name: candidate.name, checked_at: new Date().toISOString() };
    report.push({ id: item.id, action: 'inserted', score: gate.score, dbid, name: candidate.name, country_code: candidate.country_code, website: candidate.website });
  } else {
    report.push({ id: item.id, action: 'would-insert', score: gate.score, dbid: idFor(candidate), name: candidate.name, country_code: candidate.country_code, website: candidate.website });
  }
}

if (apply) fs.writeFileSync(QUEUE, JSON.stringify(queue, null, 2) + '\n');
const stamp = new Date().toISOString().replace(/[:.]/g, '-');
const reportPath = path.join(REPORT_DIR, `ingest-candidates-${stamp}.json`);
const result = { dry_run: !apply, explicitOnly, promoteDiscovered, minQuality, limit, considered, reviewed, wouldInsert, inserted, skipped, duplicates, report };
fs.writeFileSync(reportPath, JSON.stringify(result, null, 2) + '\n');
console.log(JSON.stringify({ ...result, report_path: reportPath, report: report.slice(0, 50) }, null, 2));


