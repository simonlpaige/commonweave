#!/usr/bin/env node
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');

const ROOT = path.resolve(__dirname, '..');
const DB = path.join(ROOT, 'data', 'commonweave_directory.db');
const SQLITE = path.resolve(ROOT, '..', 'tools', 'bin', 'sqlite3.exe');
const AUDIT_DIR = path.join(ROOT, 'data', 'audit');
const today = new Date().toISOString().slice(0, 10);

function sh(sql) {
  const out = execFileSync(SQLITE, [DB, '-json', sql], { encoding: 'utf8' });
  return out.trim() ? JSON.parse(out) : [];
}
function scalar(sql) {
  const rows = sh(sql);
  if (!rows[0]) return null;
  return Object.values(rows[0])[0];
}
function q(s) { return String(s).replace(/'/g, "''"); }
function existsLike(terms) {
  const clauses = terms.map(t => `lower(name) LIKE '%${q(t.toLowerCase())}%'`).join(' OR ');
  return sh(`SELECT id,name,country_code,state_province,city,website,status,legibility FROM organizations WHERE ${clauses} ORDER BY name LIMIT 20`);
}

fs.mkdirSync(AUDIT_DIR, { recursive: true });

const countryCounts = sh(`SELECT country_code,country,COUNT(*) AS count FROM organizations GROUP BY country_code,country ORDER BY count ASC,country_code ASC`);
const lowCountries = countryCounts.filter(r => Number(r.count) <= 1);
const usStates = sh(`SELECT state_province,COUNT(*) AS count FROM organizations WHERE country_code='US' GROUP BY state_province ORDER BY count ASC,state_province ASC`);
const frameworkCounts = sh(`SELECT framework_area,COUNT(*) AS count FROM organizations GROUP BY framework_area ORDER BY count DESC`);
const total = scalar(`SELECT COUNT(*) AS n FROM organizations`);
const candidateCount = scalar(`SELECT COUNT(*) AS n FROM organizations WHERE status='candidate'`);
const sourceRegistryPath = path.join(ROOT, 'data', 'source_registry.json');
let sourceRegistry = [];
if (fs.existsSync(sourceRegistryPath)) sourceRegistry = JSON.parse(fs.readFileSync(sourceRegistryPath, 'utf8'));

const knownMissing = {
  zapatistas_ezln: existsLike(['zapatista', 'ezln']),
  kansas_city_digital_drive: existsLike(['kansas city digital drive'])
};

const audit = {
  generated_at: new Date().toISOString(),
  database: DB,
  totals: {
    organizations: total,
    candidates: candidateCount,
    countries: countryCounts.filter(r => r.country_code).length,
    low_country_count: lowCountries.length,
    source_registry_entries: sourceRegistry.length
  },
  low_countries: lowCountries,
  us_states_low_first: usStates,
  framework_counts: frameworkCounts,
  known_missing_checks: knownMissing,
  source_registry_summary: sourceRegistry.reduce((acc, s) => {
    acc.status[s.status || 'unknown'] = (acc.status[s.status || 'unknown'] || 0) + 1;
    acc.category[s.category || 'unknown'] = (acc.category[s.category || 'unknown'] || 0) + 1;
    return acc;
  }, { status: {}, category: {} })
};

const jsonPath = path.join(AUDIT_DIR, `coverage-gap-${today}.json`);
const mdPath = path.join(AUDIT_DIR, `coverage-gap-${today}.md`);
fs.writeFileSync(jsonPath, JSON.stringify(audit, null, 2));

const missingLines = Object.entries(knownMissing).map(([key, rows]) => `- ${key}: ${rows.length ? `FOUND ${rows.length}` : 'MISSING'}`).join('\n');
const lowPreview = lowCountries.slice(0, 40).map(r => `- ${r.country_code || '(blank)'} ${r.country || ''}: ${r.count}`).join('\n');
const statePreview = usStates.slice(0, 30).map(r => `- ${r.state_province || '(blank)'}: ${r.count}`).join('\n');
const md = `# Commonweave Coverage Gap Audit - ${today}\n\nGenerated: ${audit.generated_at}\n\n## Summary\n- Organizations: ${total}\n- Candidate rows: ${candidateCount}\n- Countries represented: ${audit.totals.countries}\n- Countries with <=1 org: ${lowCountries.length}\n- Source registry entries: ${sourceRegistry.length}\n\n## Known should-exist checks\n${missingLines}\n\n## Countries with <=1 org - first 40\n${lowPreview}\n\n## US state counts - low first\n${statePreview}\n\n## Read\nThe low-country list is a source coverage problem, not proof that the places lack aligned work. Prioritize source discovery before bulk scraping.\n`;
fs.writeFileSync(mdPath, md);

console.log(`[coverage-gap-audit] orgs=${total} candidates=${candidateCount} low_countries=${lowCountries.length} json=${jsonPath}`);
