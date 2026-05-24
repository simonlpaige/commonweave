#!/usr/bin/env node
'use strict';

const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');

const root = path.resolve(__dirname, '..');
const dataDir = path.join(root, 'data');
const healthPath = path.join(dataDir, 'health.json');
const progressPath = path.join(dataDir, 'recovery-progress.json');
const logPath = path.join(dataDir, 'recovery-progress.log');
const recoveryDir = path.join(root, 'recovery', '2026-05-04-live-export');
const fastEnhance = path.join(recoveryDir, 'enhance_recovered_db_fast.py');
const target = { org_count: 168650, mapped_count: 29566, country_count: 183 };

function run(cmd, args, opts = {}) {
  try {
    return { ok: true, out: execFileSync(cmd, args, { encoding: 'utf8', timeout: opts.timeout || 120000, cwd: opts.cwd || root }).trim() };
  } catch (err) {
    return { ok: false, error: String(err.stderr || err.message || err) };
  }
}

function readJson(file) {
  try { return JSON.parse(fs.readFileSync(file, 'utf8')); } catch { return null; }
}

fs.mkdirSync(dataDir, { recursive: true });

const before = readJson(healthPath);
const enhance = fs.existsSync(fastEnhance)
  ? run('python', [fastEnhance], { cwd: recoveryDir, timeout: 300000 })
  : { ok: false, error: `missing ${fastEnhance}` };

const healthRun = run('node', [path.join(root, 'tools', 'directory-health.js')], { cwd: root, timeout: 120000 });
const after = readJson(healthPath) || {};

const progress = {
  generated_at: new Date().toISOString(),
  status: after.status || 'unknown',
  active_db_path: after.active_db_path || null,
  counts: {
    org_count: after.org_count || 0,
    country_count: after.country_count || 0,
    mapped_count: after.mapped_count || 0,
    map_only_count: after.map_only_count || 0
  },
  targets: target,
  remaining: {
    org_count: Math.max(0, target.org_count - (after.org_count || 0)),
    country_count: Math.max(0, target.country_count - (after.country_count || 0)),
    mapped_count: Math.max(0, target.mapped_count - (after.mapped_count || 0))
  },
  deltas_since_previous_health: before ? {
    org_count: (after.org_count || 0) - (before.org_count || 0),
    country_count: (after.country_count || 0) - (before.country_count || 0),
    mapped_count: (after.mapped_count || 0) - (before.mapped_count || 0)
  } : null,
  enhance_run: enhance.ok ? 'ok' : 'failed',
  enhance_error: enhance.ok ? null : enhance.error.slice(0, 500),
  health_run: healthRun.ok ? 'ok' : 'failed',
  health_error: healthRun.ok ? null : healthRun.error.slice(0, 500),
  note: 'Daily deterministic Commonweave recovery progress check. No model needed, no auto-import beyond idempotent recovery enhancer.'
};

fs.writeFileSync(progressPath, JSON.stringify(progress, null, 2));
fs.appendFileSync(logPath, `${progress.generated_at} orgs=${progress.counts.org_count}/${target.org_count} mapped=${progress.counts.mapped_count}/${target.mapped_count} countries=${progress.counts.country_count}/${target.country_count} enhance=${progress.enhance_run} health=${progress.health_run}\n`);
console.log(JSON.stringify(progress));
