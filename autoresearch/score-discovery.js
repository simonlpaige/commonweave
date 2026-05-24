#!/usr/bin/env node
/**
 * Commonweave autoresearch / score-discovery.js
 *
 * Reads the discovery loop's outputs (leads JSONL + ingest queue) and the
 * eval cases / query templates in this directory, then writes a deterministic,
 * explainable score report. It is read-only with respect to the directory DB.
 *
 * Usage:
 *   node commonweave/autoresearch/score-discovery.js
 *
 * Outputs:
 *   commonweave/autoresearch/reports/autoresearch-score-YYYY-MM-DD.json
 *   commonweave/autoresearch/reports/autoresearch-score-YYYY-MM-DD.md
 *
 * No model calls. No DB writes. Idempotent within a calendar day - re-running
 * overwrites the day's report.
 */

const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const AR_DIR = __dirname;
const DATA = path.join(ROOT, 'data');
const LEADS_FILE = path.join(DATA, 'source_discovery_leads.jsonl');
const QUEUE_FILE = path.join(DATA, 'ingest_queue.json');
const EVAL_FILE = path.join(AR_DIR, 'eval-cases.json');
const TEMPLATES_FILE = path.join(AR_DIR, 'query-templates.json');
const REPORT_DIR = path.join(AR_DIR, 'reports');

const today = new Date().toISOString().slice(0, 10);

function readJsonOr(file, fallback) {
  try { return JSON.parse(fs.readFileSync(file, 'utf8')); } catch { return fallback; }
}

function readJsonl(file) {
  if (!fs.existsSync(file)) return [];
  const out = [];
  const lines = fs.readFileSync(file, 'utf8').split(/\r?\n/);
  for (const line of lines) {
    if (!line.trim()) continue;
    try { out.push(JSON.parse(line)); } catch { /* skip malformed */ }
  }
  return out;
}

function lc(s) { return String(s || '').toLowerCase(); }

function hostname(url) {
  try { return new URL(url).hostname.replace(/^www\./, ''); } catch { return ''; }
}

// Combine lead + queue entry texts into a single searchable corpus per item.
function leadText(lead) {
  return [lead.title, lead.url, lead.snippet, lead.strategy, lead.query]
    .filter(Boolean).map(lc).join('  ');
}

function queueText(q) {
  const raw = q.raw_json ? JSON.stringify(q.raw_json) : '';
  return [q.name, q.website, q.source_url, q.description, q.notes, raw, q.country, q.country_code]
    .filter(Boolean).map(lc).join('  ');
}

// Match an eval case against a corpus of items. A case is recalled if any
// expected_term or expected_domain appears in any item's text/url.
function matchCase(evalCase, leads, queue) {
  const terms = (evalCase.expected_terms || []).map(lc);
  const domains = (evalCase.expected_domains || []).map(lc);
  const hits = [];

  function check(item, kind, text, url) {
    const lcText = text;
    const host = lc(hostname(url));
    let matched = null;
    for (const t of terms) {
      if (t && lcText.includes(t)) { matched = { via: 'term', value: t }; break; }
    }
    if (!matched) {
      for (const d of domains) {
        if (d && (host === d || host.endsWith('.' + d) || lcText.includes(d))) {
          matched = { via: 'domain', value: d }; break;
        }
      }
    }
    if (matched) {
      hits.push({
        kind,
        via: matched.via,
        value: matched.value,
        title: item.title || item.name || '',
        url: url || ''
      });
    }
  }

  for (const lead of leads) check(lead, 'lead', leadText(lead), lead.url);
  for (const q of queue) check(q, 'queue', queueText(q), q.website || q.source_url);

  return {
    id: evalCase.id,
    label: evalCase.label,
    category: evalCase.category,
    weight: evalCase.weight || 1,
    recalled: hits.length > 0,
    hit_count: hits.length,
    hits: hits.slice(0, 5)
  };
}

function scoreEvalRecall(cases, leads, queue) {
  const perCase = cases.map(c => matchCase(c, leads, queue));
  const totalWeight = perCase.reduce((a, c) => a + c.weight, 0) || 1;
  const recalledWeight = perCase.filter(c => c.recalled).reduce((a, c) => a + c.weight, 0);
  return {
    score: +(recalledWeight / totalWeight).toFixed(3),
    recalled_cases: perCase.filter(c => c.recalled).length,
    total_cases: perCase.length,
    weighted_score: +(recalledWeight / totalWeight).toFixed(3),
    cases: perCase
  };
}

function scoreConnectorQuality(leads, queue) {
  const counts = { 'network-connector': 0, 'directory-source': 0, 'candidate-org-lead': 0, 'source-lead': 0, other: 0 };
  for (const l of leads) {
    if (counts[l.kind] !== undefined) counts[l.kind]++;
    else counts.other++;
  }
  const queueConnectors = queue.filter(q => /connector|directory|federation|coalition|alliance|hub/.test(lc(q.type) + ' ' + lc(q.model_type))).length;
  const total = leads.length || 1;
  const connectorShare = (counts['network-connector'] + counts['directory-source']) / total;
  // Score: prefer >= ~30% connectors, cap at 1.0.
  const score = Math.min(1, connectorShare / 0.3);
  return {
    score: +score.toFixed(3),
    connector_share: +connectorShare.toFixed(3),
    counts,
    queue_connector_like_count: queueConnectors,
    total_leads: leads.length
  };
}

function scoreSourceDiversity(leads) {
  const domains = {};
  for (const l of leads) {
    const h = hostname(l.url);
    if (!h) continue;
    domains[h] = (domains[h] || 0) + 1;
  }
  const distinct = Object.keys(domains).length;
  const total = Object.values(domains).reduce((a, n) => a + n, 0) || 1;
  const top = Object.entries(domains).sort((a, b) => b[1] - a[1])[0];
  const dominanceRatio = top ? top[1] / total : 0;
  // Diversity score rewards distinct domains, penalises >50% from one host.
  const distinctNorm = Math.min(1, distinct / 20);
  const dominancePenalty = dominanceRatio > 0.5 ? (dominanceRatio - 0.5) * 2 : 0;
  const score = Math.max(0, distinctNorm - dominancePenalty);
  return {
    score: +score.toFixed(3),
    distinct_domains: distinct,
    total_leads: total,
    top_domain: top ? { host: top[0], count: top[1] } : null,
    dominance_ratio: +dominanceRatio.toFixed(3)
  };
}

const NON_ANGLO_HINT = /(mexico|méxico|mx |brazil|brasil|bolivia|peru|perú|chile|argentina|colombia|ecuador|uruguay|paraguay|venezuela|ghana|kenya|nigeria|tanzania|uganda|south africa|senegal|india|indonesia|philippines|thailand|vietnam|japan|korea|china|spain|españa|france|portugal|italy|italia|germany|deutschland|netherlands|nederland|sweden|finland|norway|denmark|poland|romania|greece|turkey|egypt|morocco|tunisia|nepal|bangladesh|sri lanka|cambodia|malaysia|myanmar|pakistan)/;
const HYBRID_TERMS = /(indigenous|autonomy|autonomía|comunalidad|asamblea|pueblos originarios|caracoles|community network|red comunitaria|mutual aid|solidarity economy|cooperativa|federation|coalition|connector)/;

function scoreGeographyRepair(leads, queue) {
  let nonAngloHits = 0;
  let hybridHits = 0;
  const corpus = [...leads.map(leadText), ...queue.map(queueText)];
  for (const text of corpus) {
    if (NON_ANGLO_HINT.test(text)) nonAngloHits++;
    if (HYBRID_TERMS.test(text)) hybridHits++;
  }
  const denom = corpus.length || 1;
  const nonAnglo = nonAngloHits / denom;
  const hybrid = hybridHits / denom;
  const score = Math.min(1, (nonAnglo + hybrid) / 0.6);
  return {
    score: +score.toFixed(3),
    non_anglo_share: +nonAnglo.toFixed(3),
    hybrid_term_share: +hybrid.toFixed(3),
    sampled_items: corpus.length
  };
}

const RURAL_OFFGRID_TERMS = /(rural|off[- ]?grid|remote|village|low[- ]infrastructure|resilience hub|community resilience|disaster mutual aid|community broadband|municipal broadband|broadband cooperative|community network|microgrid|community solar|energy democracy|rural electric cooperative|food sovereignty|seed sovereignty|agroecology|permaculture|ecovillage|land trust|land commons|appropriate technology|repair collective|maker space|indigenous community energy)/;
const SENSITIVE_VISIBILITY_TERMS = /(indigenous|land defender|migrant|mutual aid|autonomous|autonomía|pueblos originarios|refugee|undocumented|direct action)/;

function scoreRuralOffgridModelValue(leads, queue) {
  const corpus = [...leads.map(leadText), ...queue.map(queueText)];
  let ruralHits = 0;
  let connectorHits = 0;
  let visibilityRiskHits = 0;
  for (const text of corpus) {
    if (RURAL_OFFGRID_TERMS.test(text)) ruralHits++;
    if (/(members|directory|map|federation|coalition|alliance|network|hub|partners|association)/.test(text) && RURAL_OFFGRID_TERMS.test(text)) connectorHits++;
    if (SENSITIVE_VISIBILITY_TERMS.test(text) && RURAL_OFFGRID_TERMS.test(text)) visibilityRiskHits++;
  }
  const denom = corpus.length || 1;
  const ruralShare = ruralHits / denom;
  const connectorShare = connectorHits / denom;
  const score = Math.min(1, (ruralShare / 0.2) * 0.65 + (connectorShare / 0.12) * 0.35);
  return {
    score: +score.toFixed(3),
    rural_offgrid_share: +ruralShare.toFixed(3),
    rural_connector_share: +connectorShare.toFixed(3),
    visibility_risk_hits: visibilityRiskHits,
    sampled_items: corpus.length,
    guardrail: 'Public-presence only; human review before mapping/promoting sensitive rural, Indigenous, land-defense, migrant, or mutual-aid groups.'
  };
}

function scoreLegibilityBalance(queue) {
  const buckets = { formal: 0, informal: 0, hybrid: 0, unknown: 0, missing: 0 };
  for (const q of queue) {
    const v = lc(q.legibility);
    if (!v) { buckets.missing++; continue; }
    if (buckets[v] === undefined) buckets.unknown++;
    else buckets[v]++;
  }
  const knownTotal = buckets.formal + buckets.informal + buckets.hybrid;
  if (knownTotal === 0) {
    return { score: null, available: false, buckets, note: 'Legibility data not yet present in queue.' };
  }
  // Balance: best when no single known bucket exceeds 70%.
  const max = Math.max(buckets.formal, buckets.informal, buckets.hybrid);
  const dominance = max / knownTotal;
  const score = Math.max(0, 1 - Math.max(0, dominance - 0.7) / 0.3);
  return {
    score: +score.toFixed(3),
    available: true,
    buckets,
    dominance_share: +dominance.toFixed(3)
  };
}

// Try to attribute each lead to a query template. The current discovery loop
// does not yet record template ids on leads, so this matcher is best-effort:
// we tokenize the strategy label / query and look for fingerprint keywords
// from each template's intent.
function scoreTemplateCoverage(leads, templates) {
  const fingerprints = templates.strategies.map(s => ({
    id: s.id,
    label: s.label,
    keywords: extractFingerprintKeywords(s)
  }));
  let attributed = 0;
  const perTemplate = Object.fromEntries(fingerprints.map(f => [f.id, 0]));
  for (const lead of leads) {
    const text = lc((lead.strategy || '') + ' ' + (lead.query || ''));
    if (!text) continue;
    let best = null;
    for (const fp of fingerprints) {
      const score = fp.keywords.reduce((n, k) => n + (text.includes(k) ? 1 : 0), 0);
      if (score > 0 && (!best || score > best.score)) best = { id: fp.id, score };
    }
    if (best) { perTemplate[best.id]++; attributed++; }
  }
  if (leads.length === 0) {
    return { score: null, available: false, note: 'No leads to attribute.' };
  }
  const coverage = attributed / leads.length;
  const knownIds = Object.keys(perTemplate);
  // Consider it "unknown" only if not a single lead matches any fingerprint AND
  // no leads carry strategy/query metadata at all.
  const anyMetadata = leads.some(l => l.strategy || l.query);
  if (!anyMetadata) {
    return { score: null, available: false, note: 'Leads lack strategy/query metadata; template coverage unknown.' };
  }
  return {
    score: +coverage.toFixed(3),
    available: true,
    attributed,
    total_leads: leads.length,
    per_template: perTemplate,
    note: knownIds.length ? null : 'No templates loaded.'
  };
}

function extractFingerprintKeywords(strategy) {
  // Pull distinctive non-stopword tokens from label + intent + first template.
  const stop = new Set(['the','a','an','and','or','of','for','to','in','on','by','with','from','at','as','is','are','that','this','their','its','it','be','our','your','via','vs','if','then','else','not','no','any','all','some','using']);
  const text = lc([strategy.label, strategy.intent, (strategy.templates || []).join(' ')].join(' '));
  const tokens = text.split(/[^a-záéíóúñü-]+/i).filter(t => t && t.length > 3 && !stop.has(t));
  // Dedup, keep first 8 distinctive tokens.
  return [...new Set(tokens)].slice(0, 8);
}

function pct(n) { return n == null ? 'n/a' : (Math.round(n * 1000) / 10).toFixed(1) + '%'; }

function buildMarkdown(report) {
  const L = [];
  L.push(`# Commonweave Autoresearch Score - ${report.generated_at_date}`);
  L.push('');
  L.push(`Generated: ${report.generated_at}`);
  L.push(`Inputs: ${report.input_summary.leads_count} leads, ${report.input_summary.queue_count} queue entries`);
  L.push('');
  L.push('## Overall');
  L.push('');
  L.push('| Dimension | Score | Notes |');
  L.push('|---|---|---|');
  for (const d of report.dimensions) {
    const note = d.summary || (d.score == null ? 'unavailable' : '');
    L.push(`| ${d.label} | ${d.score == null ? 'n/a' : d.score.toFixed(3)} | ${note} |`);
  }
  L.push('');
  L.push('## Eval recall (per case)');
  L.push('');
  L.push('| Case | Category | Weight | Recalled | Hits |');
  L.push('|---|---|---|---|---|');
  for (const c of report.eval_recall.cases) {
    L.push(`| ${c.label} | ${c.category} | ${c.weight} | ${c.recalled ? 'yes' : 'no'} | ${c.hit_count} |`);
  }
  L.push('');
  L.push(`Recall rate: ${pct(report.eval_recall.score)} (weighted), ${report.eval_recall.recalled_cases}/${report.eval_recall.total_cases} cases.`);
  L.push('');
  L.push('## Connector quality');
  L.push('');
  L.push('```');
  L.push(JSON.stringify(report.connector_quality, null, 2));
  L.push('```');
  L.push('');
  L.push('## Source diversity');
  L.push('');
  L.push('```');
  L.push(JSON.stringify(report.source_diversity, null, 2));
  L.push('```');
  L.push('');
  L.push('## Geography repair');
  L.push('');
  L.push('```');
  L.push(JSON.stringify(report.geography_repair, null, 2));
  L.push('```');
  L.push('');
  L.push('## Legibility balance');
  L.push('');
  L.push('```');
  L.push(JSON.stringify(report.legibility_balance, null, 2));
  L.push('```');
  L.push('');
  L.push('## Rural/off-grid model value');
  L.push('');
  L.push('```');
  L.push(JSON.stringify(report.rural_offgrid_model_value, null, 2));
  L.push('```');
  L.push('');
  L.push('## Template coverage');
  L.push('');
  L.push('```');
  L.push(JSON.stringify(report.template_coverage, null, 2));
  L.push('```');
  L.push('');
  L.push('## Notes');
  L.push('');
  L.push('- This report is read-only. It does not promote anything to the directory DB.');
  L.push('- Recall hits include weak matches (term anywhere in title/url/snippet/raw_json). Treat per-case `hits` as evidence for review, not truth.');
  L.push('- Template coverage is best-effort until leads start carrying a `template_id` field.');
  return L.join('\n') + '\n';
}

function main() {
  fs.mkdirSync(REPORT_DIR, { recursive: true });
  const evalSet = readJsonOr(EVAL_FILE, { cases: [] });
  const templates = readJsonOr(TEMPLATES_FILE, { strategies: [] });
  const leads = readJsonl(LEADS_FILE);
  const queue = readJsonOr(QUEUE_FILE, []);

  const evalRecall = scoreEvalRecall(evalSet.cases || [], leads, queue);
  const connectorQuality = scoreConnectorQuality(leads, queue);
  const sourceDiversity = scoreSourceDiversity(leads);
  const geographyRepair = scoreGeographyRepair(leads, queue);
  const legibilityBalance = scoreLegibilityBalance(queue);
  const ruralOffgridModelValue = scoreRuralOffgridModelValue(leads, queue);
  const templateCoverage = scoreTemplateCoverage(leads, templates);

  const report = {
    generated_at: new Date().toISOString(),
    generated_at_date: today,
    input_summary: {
      leads_count: leads.length,
      queue_count: queue.length,
      eval_cases_count: (evalSet.cases || []).length,
      template_strategies_count: (templates.strategies || []).length
    },
    dimensions: [
      { id: 'eval_recall', label: 'Eval recall', score: evalRecall.score, summary: `${evalRecall.recalled_cases}/${evalRecall.total_cases} cases recalled` },
      { id: 'connector_quality', label: 'Connector quality', score: connectorQuality.score, summary: `${(connectorQuality.connector_share*100).toFixed(1)}% connector share` },
      { id: 'source_diversity', label: 'Source diversity', score: sourceDiversity.score, summary: `${sourceDiversity.distinct_domains} distinct domains, top=${sourceDiversity.top_domain ? sourceDiversity.top_domain.host : 'n/a'}` },
      { id: 'geography_repair', label: 'Geography repair', score: geographyRepair.score, summary: `non-anglo=${pct(geographyRepair.non_anglo_share)}, hybrid=${pct(geographyRepair.hybrid_term_share)}` },
      { id: 'legibility_balance', label: 'Legibility balance', score: legibilityBalance.score, summary: legibilityBalance.available ? `dominance=${pct(legibilityBalance.dominance_share)}` : 'unavailable' },
      { id: 'rural_offgrid_model_value', label: 'Rural/off-grid model value', score: ruralOffgridModelValue.score, summary: `rural=${pct(ruralOffgridModelValue.rural_offgrid_share)}, connector=${pct(ruralOffgridModelValue.rural_connector_share)}, visibility-risk hits=${ruralOffgridModelValue.visibility_risk_hits}` },
      { id: 'template_coverage', label: 'Template coverage', score: templateCoverage.score, summary: templateCoverage.available ? `${templateCoverage.attributed}/${templateCoverage.total_leads} attributed` : (templateCoverage.note || 'unknown') }
    ],
    eval_recall: evalRecall,
    connector_quality: connectorQuality,
    source_diversity: sourceDiversity,
    geography_repair: geographyRepair,
    legibility_balance: legibilityBalance,
    rural_offgrid_model_value: ruralOffgridModelValue,
    template_coverage: templateCoverage
  };

  const jsonOut = path.join(REPORT_DIR, `autoresearch-score-${today}.json`);
  const mdOut = path.join(REPORT_DIR, `autoresearch-score-${today}.md`);
  fs.writeFileSync(jsonOut, JSON.stringify(report, null, 2) + '\n');
  fs.writeFileSync(mdOut, buildMarkdown(report));

  console.log(JSON.stringify({
    ok: true,
    json_report: jsonOut,
    md_report: mdOut,
    summary: {
      eval_recall: report.eval_recall.score,
      recalled: `${report.eval_recall.recalled_cases}/${report.eval_recall.total_cases}`,
      connector_quality: report.connector_quality.score,
      source_diversity: report.source_diversity.score,
      geography_repair: report.geography_repair.score,
      legibility_balance: report.legibility_balance.score,
      template_coverage: report.template_coverage.score
    }
  }, null, 2));
}

if (require.main === module) main();

module.exports = {
  scoreEvalRecall,
  scoreConnectorQuality,
  scoreSourceDiversity,
  scoreGeographyRepair,
  scoreLegibilityBalance,
  scoreTemplateCoverage,
  scoreRuralOffgridModelValue
};
