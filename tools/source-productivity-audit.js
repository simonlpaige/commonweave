#!/usr/bin/env node
/** Source productivity audit for Commonweave ingest. */
'use strict';
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');
const ROOT = path.resolve(__dirname, '..');
const DB = path.join(ROOT, 'data', 'commonweave_directory.db');
const SQLITE = path.resolve(ROOT, '..', 'tools', 'bin', 'sqlite3.exe');
const OUT_DIR = path.join(ROOT, 'data', 'audit');
function run(sql){ const out=execFileSync(SQLITE,[DB,'-json',sql],{encoding:'utf8'}); return out.trim()?JSON.parse(out):[]; }
function readJson(file,fallback){ try{return JSON.parse(fs.readFileSync(file,'utf8'));}catch{return fallback;} }
fs.mkdirSync(OUT_DIR,{recursive:true});
const sources=run(`SELECT COALESCE(source,'(null)') AS source, status, COUNT(*) AS count, COUNT(DISTINCT country_code) AS countries FROM organizations GROUP BY source,status ORDER BY count DESC`);
const countrySource=run(`SELECT country_code, COALESCE(source,'(null)') AS source, COUNT(*) AS count FROM organizations WHERE country_code IS NOT NULL AND country_code!='' GROUP BY country_code,source ORDER BY country_code,count DESC`);
const reportsDir=path.join(ROOT,'data','classification_reports');
const queueReports=[];
if(fs.existsSync(reportsDir)) for(const f of fs.readdirSync(reportsDir).filter(f=>f.startsWith('ingest-candidates-')&&f.endsWith('.json')).sort()){
  const j=readJson(path.join(reportsDir,f),{}); queueReports.push({file:f,dry_run:j.dry_run,considered:j.considered||0,wouldInsert:j.wouldInsert||0,inserted:j.inserted||0,skipped:j.skipped||0,duplicates:j.duplicates||0,minQuality:j.minQuality,promoteDiscovered:j.promoteDiscovered});
}
const lessons=[
  'Field research + Wikidata is the dominant productive lane by two orders of magnitude; lean into structured graph/source expansion.',
  'IRS_EO_BMF is productive but US/formal-biased; useful for volume, bad for global coverage repair.',
  'Mutual aid wiki/hub, SUSY, and Transition Network are productive mid-sized directory lanes and should be refreshed source-by-source.',
  'Broad web discovery is useful for finding connector pages, but queue promotion was low-yield: latest strict run inserted 1 of 347 considered.',
  'Thin countries need targeted country + class + connector strategy; scraping generic search results mostly finds pages about orgs, not importable org rows.'
];
const result={generated_at:new Date().toISOString(),sources,countrySourceSample:countrySource.slice(0,200),queuePromotionReports:queueReports,lessons};
const stamp=new Date().toISOString().slice(0,10);
const json=path.join(OUT_DIR,`source-productivity-${stamp}.json`);
const md=path.join(OUT_DIR,`source-productivity-${stamp}.md`);
fs.writeFileSync(json,JSON.stringify(result,null,2)+'\n');
const lines=[`# Commonweave Source Productivity - ${stamp}`,'',`Generated: ${result.generated_at}`,'','## Top source/status buckets',...sources.slice(0,30).map(s=>`- ${s.source} / ${s.status}: ${s.count} orgs across ${s.countries} countries`),'','## Queue promotion history',...queueReports.map(r=>`- ${r.file}: dry_run=${r.dry_run} considered=${r.considered} wouldInsert=${r.wouldInsert} inserted=${r.inserted} skipped=${r.skipped} duplicates=${r.duplicates} minQuality=${r.minQuality}`),'','## Lessons',...lessons.map(x=>`- ${x}`)];
fs.writeFileSync(md,lines.join('\n')+'\n');
console.log(JSON.stringify({ok:true,json,md,top:sources.slice(0,8),queueReports:queueReports.length},null,2));
