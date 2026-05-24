#!/usr/bin/env node
/**
 * Commonweave autoresearch / run-autoresearch.js
 *
 * Daily orchestrator. Runs the source-discovery loop ONCE (never bulk-imports),
 * then runs score-discovery.js. Logs a concise summary.
 *
 * Usage:
 *   node commonweave/autoresearch/run-autoresearch.js
 *   node commonweave/autoresearch/run-autoresearch.js --skip-discovery   # scoring only
 *   node commonweave/autoresearch/run-autoresearch.js --discovery-timeout-ms=180000
 *
 * Notes:
 *   - This script does not write to the directory DB. It only triggers the
 *     existing discovery loop and the scoring pass. Promotion to DB is a
 *     separate, human-gated step.
 */

const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');

const ROOT = path.resolve(__dirname, '..');
const AR_DIR = __dirname;
const DISCOVERY = path.join(ROOT, 'tools', 'source-discovery-loop.js');
const SCORE = path.join(AR_DIR, 'score-discovery.js');

const args = process.argv.slice(2);
const skipDiscovery = args.includes('--skip-discovery');
const timeoutArg = args.find(a => a.startsWith('--discovery-timeout-ms='));
const discoveryTimeoutMs = timeoutArg ? parseInt(timeoutArg.split('=')[1], 10) || 180000 : 180000;

function nowIso() { return new Date().toISOString(); }

function runNode(script, opts = {}) {
  const start = Date.now();
  try {
    const stdout = execFileSync('node', [script], {
      encoding: 'utf8',
      stdio: ['ignore', 'pipe', 'pipe'],
      timeout: opts.timeout || 120000,
      cwd: opts.cwd || path.resolve(ROOT, '..')
    });
    return { ok: true, ms: Date.now() - start, stdout };
  } catch (e) {
    return {
      ok: false,
      ms: Date.now() - start,
      error: (e.stderr && e.stderr.toString().trim()) || e.message,
      stdout: e.stdout ? e.stdout.toString() : ''
    };
  }
}

function tryParseJsonTail(s) {
  if (!s) return null;
  // Discovery + scoring scripts both end with a JSON object. Pull the last {...}.
  const trimmed = s.trim();
  const start = trimmed.lastIndexOf('{');
  if (start < 0) return null;
  try { return JSON.parse(trimmed.slice(start)); } catch { /* fall back to full parse */ }
  try { return JSON.parse(trimmed); } catch { return null; }
}

const summary = {
  started_at: nowIso(),
  discovery: null,
  scoring: null
};

if (!skipDiscovery) {
  console.error(`[autoresearch] running discovery loop (timeout ${discoveryTimeoutMs}ms)`);
  const dis = runNode(DISCOVERY, { timeout: discoveryTimeoutMs });
  summary.discovery = {
    ok: dis.ok,
    duration_ms: dis.ms,
    parsed: tryParseJsonTail(dis.stdout),
    error: dis.error || null
  };
} else {
  console.error('[autoresearch] skipping discovery loop (--skip-discovery)');
  summary.discovery = { skipped: true };
}

console.error('[autoresearch] running scoring pass');
const sco = runNode(SCORE, { timeout: 60000 });
summary.scoring = {
  ok: sco.ok,
  duration_ms: sco.ms,
  parsed: tryParseJsonTail(sco.stdout),
  error: sco.error || null
};
summary.finished_at = nowIso();

// Concise human summary on stderr, full JSON on stdout.
const concise = [];
concise.push(`[autoresearch] discovery: ${summary.discovery && summary.discovery.skipped ? 'skipped' : (summary.discovery && summary.discovery.ok ? 'ok' : 'fail')}`);
if (summary.discovery && summary.discovery.parsed) {
  const d = summary.discovery.parsed;
  concise.push(`  strategy=${d.strategy || 'n/a'} new_leads=${d.new_leads ?? '?'} queue=${d.queue_length ?? '?'}`);
}
concise.push(`[autoresearch] scoring: ${summary.scoring.ok ? 'ok' : 'fail'}`);
if (summary.scoring.parsed && summary.scoring.parsed.summary) {
  const s = summary.scoring.parsed.summary;
  concise.push(`  recall=${s.eval_recall} (${s.recalled}) connector=${s.connector_quality} diversity=${s.source_diversity} geo=${s.geography_repair} tpl=${s.template_coverage}`);
}
console.error(concise.join('\n'));

console.log(JSON.stringify(summary, null, 2));

// Exit non-zero only if scoring failed - discovery failures are tolerated
// because a flaky web-search shouldn't block the eval pass.
if (!summary.scoring.ok) process.exit(1);
