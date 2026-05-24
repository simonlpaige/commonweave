#!/usr/bin/env node
'use strict';
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');

const COMMONWEAVE_ROOT = path.resolve(__dirname, '..');
const DB_PATH = path.join(COMMONWEAVE_ROOT, 'data', 'commonweave_directory.db');
const LEGACY_DB_PATH = path.resolve(COMMONWEAVE_ROOT, '..', 'ecolibrium', 'data', 'ecolibrium_directory.db');
const HEALTH_JSON = path.join(COMMONWEAVE_ROOT, 'data', 'health.json');

function stat(p) {
  try {
    const s = fs.statSync(p);
    return { exists: true, path: p, size: s.size, last_write: s.mtime.toISOString() };
  } catch {
    return { exists: false, path: p };
  }
}

function sqliteScalarWithCli(db, sql) {
  try {
    return execFileSync('sqlite3', [db, sql], { encoding: 'utf8', timeout: 10000 }).trim();
  } catch {
    return null;
  }
}

function sqliteScalarWithPython(db, sql) {
  const code = [
    'import sqlite3, sys',
    'db, sql = sys.argv[1], sys.argv[2]',
    'con = sqlite3.connect(db)',
    'row = con.execute(sql).fetchone()',
    'print("" if row is None or row[0] is None else row[0])',
    'con.close()'
  ].join('; ');
  for (const exe of ['python', 'py']) {
    try {
      return execFileSync(exe, ['-c', code, db, sql], { encoding: 'utf8', timeout: 15000 }).trim();
    } catch {
      // Try next executable.
    }
  }
  return null;
}

function sqliteScalar(db, sql) {
  return sqliteScalarWithCli(db, sql) ?? sqliteScalarWithPython(db, sql);
}

function firstScalar(db, statements) {
  for (const sql of statements) {
    const value = sqliteScalar(db, sql);
    if (value !== null && value !== '') return value;
  }
  return null;
}

const primary = stat(DB_PATH);
const legacy = stat(LEGACY_DB_PATH);
const db = primary.exists ? DB_PATH : (legacy.exists ? LEGACY_DB_PATH : null);
const health = {
  generated_at: new Date().toISOString(),
  canonical_db: primary,
  legacy_db: legacy,
  status: db ? 'db_found' : 'missing_db',
  warnings: []
};

if (!primary.exists) health.warnings.push('Canonical Commonweave DB missing: ' + DB_PATH);
if (!db) health.warnings.push('Directory counts are not verified. Do not claim recovered org counts from this workspace.');

if (db) {
  health.active_db_path = db;
  health.org_count = Number(firstScalar(db, [
    'select count(*) from organizations;',
    'select count(*) from orgs;'
  ]) || 0);
  health.country_count = Number(firstScalar(db, [
    "select count(distinct country_code) from organizations where country_code is not null and country_code != '';",
    "select count(distinct country) from organizations where country is not null and country != '';",
    "select count(distinct country) from orgs where country is not null and country != '';"
  ]) || 0);
  health.mapped_count = Number(firstScalar(db, [
    'select count(*) from organizations where lat is not null and lon is not null;',
    'select count(*) from orgs where lat is not null and lon is not null;'
  ]) || 0);
  health.map_only_count = Number(firstScalar(db, [
    "select count(*) from organizations where legibility = 'map_only';"
  ]) || 0);
  health.newest_updated_at = firstScalar(db, [
    'select max(updated_at) from organizations;',
    'select max(updated_at) from orgs;'
  ]);
  health.recovery_note = firstScalar(db, [
    "select value from recovery_meta where key = 'fidelity_warning';"
  ]);
}

fs.mkdirSync(path.dirname(HEALTH_JSON), { recursive: true });
fs.writeFileSync(HEALTH_JSON, JSON.stringify(health, null, 2));
console.log(JSON.stringify(health, null, 2));
