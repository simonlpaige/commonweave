#!/usr/bin/env node
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const DIR = __dirname;
const OUT = path.join(DIR, 'reports');
const today = new Date().toISOString().slice(0, 10);
fs.mkdirSync(OUT, { recursive: true });
function readJson(name) { return JSON.parse(fs.readFileSync(path.join(DIR, name), 'utf8')); }
function clamp(n,min=0,max=10){ return Math.max(min, Math.min(max, n)); }
function uniq(a){ return [...new Set(a)]; }

const primitives = readJson('solution-primitives.json').primitives;
const problems = readJson('root-problems.json').problems;
const recipes = readJson('solution-recipes.json').recipes;
const primById = Object.fromEntries(primitives.map(p => [p.id, p]));
const probById = Object.fromEntries(problems.map(p => [p.id, p]));

function evaluate(recipe) {
  const ps = recipe.primitives.map(id => primById[id]).filter(Boolean);
  const roots = uniq(recipe.root_problems.flatMap(id => (probById[id]?.root_causes || [])));
  const solved = uniq(ps.flatMap(p => p.solves || []));
  const matchedRoots = roots.filter(r => solved.includes(r));
  const areas = uniq(ps.flatMap(p => p.framework_areas || []));
  const needs = uniq(ps.flatMap(p => p.needs || []));
  const watchouts = uniq([...(recipe.failure_modes || []), ...ps.flatMap(p => p.watchouts || [])]);

  const rootFit = roots.length ? (matchedRoots.length / roots.length) * 10 : 0;
  const multiProblem = Math.min(10, recipe.root_problems.length * 2.25 + areas.length * 0.55 + (recipe.solves_at_once || []).length * 0.35);
  const democratic = ps.filter(p => /cooperative|trust|participatory|community|public/.test((p.label + ' ' + p.type).toLowerCase())).length / (ps.length || 1) * 10;
  const feasibility = recipe.eval?.feasibility ?? 5;
  const promise = recipe.eval?.promise ?? 5;
  const risk = recipe.eval?.risk ?? 5;
  const speed = clamp(10 - ((recipe.eval?.time_to_pilot_months || 12) / 2));
  const capitalPenalty = ({ low:0, 'low-medium':1, medium:2, 'medium-high':3, high:4, variable:3 }[recipe.eval?.capital_intensity] ?? 2);

  const score = clamp(
    rootFit * 0.22 + multiProblem * 0.18 + democratic * 0.12 + feasibility * 0.16 + promise * 0.16 + speed * 0.08 + (10-risk) * 0.08 - capitalPenalty * 0.25
  );
  return {
    id: recipe.id,
    label: recipe.label,
    score: +score.toFixed(2),
    dimensions: {
      root_cause_fit: +rootFit.toFixed(2),
      multi_problem_leverage: +multiProblem.toFixed(2),
      democratic_control: +democratic.toFixed(2),
      feasibility,
      promise,
      risk,
      speed_to_pilot: +speed.toFixed(2),
      capital_intensity: recipe.eval?.capital_intensity || 'unknown'
    },
    matched_root_causes: matchedRoots,
    uncovered_root_causes: roots.filter(r => !matchedRoots.includes(r)),
    framework_areas: areas,
    shared_needs: needs,
    watchouts,
    first_pilot: recipe.first_pilot,
    directory_queries: recipe.directory_queries || []
  };
}

const evaluated = recipes.map(evaluate).sort((a,b) => b.score - a.score);
const report = { generated_at: new Date().toISOString(), recipes_evaluated: evaluated.length, evaluated };
fs.writeFileSync(path.join(OUT, `solution-composer-score-${today}.json`), JSON.stringify(report, null, 2) + '\n');

const L = [];
L.push(`# Commonweave Solution Composer Score - ${today}`);
L.push('');
L.push(`Generated: ${report.generated_at}`);
L.push('');
L.push('| Rank | Recipe | Score | Best use | Main watchout |');
L.push('|---:|---|---:|---|---|');
for (const [i,r] of evaluated.entries()) {
  L.push(`| ${i+1} | ${r.label} | ${r.score} | ${r.framework_areas.slice(0,5).join(', ')} | ${(r.watchouts[0] || '').replace(/\|/g, '/')} |`);
}
L.push('');
for (const r of evaluated) {
  L.push(`## ${r.label}`);
  L.push('');
  L.push(`Score: ${r.score}/10`);
  L.push(`First pilot: ${r.first_pilot}`);
  L.push('');
  L.push(`Matched root causes: ${r.matched_root_causes.join(', ') || 'none'}`);
  L.push(`Uncovered root causes: ${r.uncovered_root_causes.join(', ') || 'none'}`);
  L.push('');
  L.push('Directory query seeds:');
  for (const q of r.directory_queries) L.push(`- ${q}`);
  L.push('');
  L.push('Watchouts:');
  for (const w of r.watchouts.slice(0,8)) L.push(`- ${w}`);
  L.push('');
}
fs.writeFileSync(path.join(OUT, `solution-composer-score-${today}.md`), L.join('\n') + '\n');
console.log(JSON.stringify({ ok:true, report: path.join(OUT, `solution-composer-score-${today}.md`), top: evaluated.slice(0,3).map(r => ({ id:r.id, score:r.score })) }, null, 2));
