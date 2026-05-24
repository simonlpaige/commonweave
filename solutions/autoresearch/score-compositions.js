#!/usr/bin/env node
const fs = require('fs');
const path = require('path');

const root = path.resolve(__dirname, '../../..');
const solutionDir = path.resolve(__dirname, '..');
const reportsDir = path.join(__dirname, 'reports');

function readJson(file) {
  try { return JSON.parse(fs.readFileSync(file, 'utf8')); }
  catch (err) { throw new Error(`Could not read valid JSON at ${file}: ${err.message}`); }
}
function arr(x) { return Array.isArray(x) ? x : []; }
function hasAny(text, words) { const s = String(text || '').toLowerCase(); return words.some(w => s.includes(String(w).toLowerCase())); }
function clamp(n) { return Math.max(0, Math.min(1, n)); }
function today() { return new Date().toISOString().slice(0, 10); }

function main() {
  const recipesDoc = readJson(path.join(solutionDir, 'solution-recipes.json'));
  const primitivesDoc = readJson(path.join(solutionDir, 'solution-primitives.json'));
  const problemsDoc = readJson(path.join(solutionDir, 'root-problems.json'));
  const evalDoc = readJson(path.join(__dirname, 'eval-circuits.json'));
  const strategyDoc = readJson(path.join(__dirname, 'composition-strategies.json'));
  const recipes = arr(recipesDoc.recipes);
  const cases = arr(evalDoc.eval_cases);
  const strategies = arr(strategyDoc.strategies);
  if (!recipes.length) throw new Error('solution-recipes.json has no recipes[]');
  if (!cases.length) throw new Error('eval-circuits.json has no eval_cases[]');
  if (!strategies.length) throw new Error('composition-strategies.json has no strategies[]');

  const recipeScores = recipes.map(recipe => {
    const rPrims = new Set(arr(recipe.primitives));
    const rProblems = new Set(arr(recipe.root_problems));
    const allText = JSON.stringify(recipe).toLowerCase();
    let bestCase = null;
    let bestEval = 0;
    const matches = cases.map(c => {
      const req = arr(c.required_primitives);
      const opt = arr(c.optional_primitives);
      const roots = arr(c.root_problems);
      const primitiveCoverage = req.length ? req.filter(p => rPrims.has(p)).length / req.length : 0;
      const optionalCoverage = opt.length ? opt.filter(p => rPrims.has(p)).length / opt.length : 0;
      const rootCoverage = roots.length ? roots.filter(p => rProblems.has(p)).length / roots.length : 0;
      const connectorQuality = arr(c.connector_types).length ? arr(c.connector_types).filter(x => hasAny(allText, String(x).split(/[\s\/+-]+/).filter(Boolean))).length / arr(c.connector_types).length : 0;
      const score = clamp((primitiveCoverage * 0.45) + (rootCoverage * 0.25) + (optionalCoverage * 0.15) + (connectorQuality * 0.15));
      if (score > bestEval) { bestEval = score; bestCase = c.id; }
      return { case_id: c.id, score, primitiveCoverage, optionalCoverage, rootCoverage, connectorQuality };
    });
    const antagonistAwareness = arr(recipe.antagonists).length ? 1 : hasAny(allText, ['landlord','telecom','utility','zoning','incumbent','state','lender']) ? 0.65 : 0;
    const consentSafety = hasAny(recipe.consent_visibility, ['consent','human review','public facts','public model']) ? 1 : 0.35;
    const pilotText = String(recipe.first_pilot || '');
    const boringFirstPilotQuality = clamp((pilotText.length > 40 ? 0.3 : 0) + (hasAny(pilotText, ['one ','pilot','month','contract','site','building','parcel','household','manual','concierge']) ? 0.5 : 0) + (hasAny(pilotText, ['measure','publish','scorecard','visits','numbers']) ? 0.2 : 0));
    const strategyCoverage = strategies.filter(s => hasAny(allText, [s.id, s.label].concat(arr(s.query_templates).flatMap(q => String(q).match(/[a-z-]{5,}/gi) || [])))).length / strategies.length;
    const redFlagRisk = matches.reduce((acc, m) => {
      const c = cases.find(x => x.id === m.case_id);
      return Math.max(acc, arr(c?.red_flags).filter(flag => hasAny(allText, String(flag).split(/\s+/).filter(w => w.length > 4))).length / Math.max(1, arr(c?.red_flags).length));
    }, 0);
    const overclaimRisk = clamp((hasAny(allText, ['launch','guarantee','solve deep','self-sustaining']) ? 0.25 : 0) + (antagonistAwareness < 0.5 ? 0.25 : 0) + (consentSafety < 0.8 ? 0.25 : 0) + (boringFirstPilotQuality < 0.5 ? 0.25 : 0) + (redFlagRisk * 0.25));
    const primitiveCoverage = arr(recipe.primitives).length ? arr(recipe.primitives).filter(p => primitivesDoc.primitives ? primitivesDoc.primitives[p] || arr(primitivesDoc.primitives).some(x => x.id === p) : true).length / arr(recipe.primitives).length : 0;
    const rootProblemCoverage = arr(recipe.root_problems).length ? arr(recipe.root_problems).filter(p => problemsDoc.root_problems ? problemsDoc.root_problems[p] || arr(problemsDoc.root_problems).some(x => x.id === p) : true).length / arr(recipe.root_problems).length : 0;
    const overall = clamp((bestEval * 0.24) + (primitiveCoverage * 0.10) + (rootProblemCoverage * 0.10) + (antagonistAwareness * 0.12) + (consentSafety * 0.14) + (boringFirstPilotQuality * 0.12) + (strategyCoverage * 0.08) + ((1 - overclaimRisk) * 0.10));
    return { id: recipe.id, label: recipe.label, best_eval_case: bestCase, eval_recall: bestEval, primitive_coverage: primitiveCoverage, root_problem_coverage: rootProblemCoverage, connector_quality: Math.max(...matches.map(m => m.connectorQuality)), antagonist_awareness: antagonistAwareness, consent_safety: consentSafety, boring_first_pilot_quality: boringFirstPilotQuality, strategy_coverage: strategyCoverage, overclaim_risk: overclaimRisk, overall_score: overall, matches: matches.sort((a,b)=>b.score-a.score).slice(0,3) };
  }).sort((a,b)=>b.overall_score-a.overall_score);

  const summary = {
    generated_at: new Date().toISOString(),
    recipes_scored: recipes.length,
    eval_cases: cases.length,
    strategies: strategies.length,
    averages: {},
    top_recipes: recipeScores.slice(0,5).map(r => ({ id:r.id, label:r.label, overall_score:+r.overall_score.toFixed(3), best_eval_case:r.best_eval_case, overclaim_risk:+r.overclaim_risk.toFixed(3) })),
    weakest_signals: []
  };
  const metrics = ['eval_recall','primitive_coverage','root_problem_coverage','connector_quality','antagonist_awareness','consent_safety','boring_first_pilot_quality','strategy_coverage','overclaim_risk','overall_score'];
  for (const m of metrics) summary.averages[m] = +(recipeScores.reduce((a,r)=>a+r[m],0)/recipeScores.length).toFixed(3);
  summary.weakest_signals = Object.entries(summary.averages).filter(([k]) => k !== 'overclaim_risk').sort((a,b)=>a[1]-b[1]).slice(0,4).map(([metric,value]) => ({metric,value}));

  fs.mkdirSync(reportsDir, { recursive: true });
  const out = { ...summary, recipe_scores: recipeScores };
  const jsonPath = path.join(reportsDir, `solution-autoresearch-score-${today()}.json`);
  fs.writeFileSync(jsonPath, JSON.stringify(out, null, 2));
  const md = [`# Commonweave Solution Autoresearch Score - ${today()}`,'',`Generated: ${summary.generated_at}`,'',`Recipes scored: ${summary.recipes_scored}`,`Eval cases: ${summary.eval_cases}`,`Strategies: ${summary.strategies}`,'','## Average metrics','',...Object.entries(summary.averages).map(([k,v]) => `- ${k}: ${v}`),'','## Top recipes','',...summary.top_recipes.map((r,i)=>`${i+1}. ${r.label} - ${r.overall_score} (best eval: ${r.best_eval_case}, overclaim risk: ${r.overclaim_risk})`),'','## Weakest signals','',...summary.weakest_signals.map(x=>`- ${x.metric}: ${x.value}`),'','## Notes','','This is an eval loop, not an oracle. Low scores mean the composer needs better evidence, clearer pilots, or less overclaiming.'].join('\n');
  fs.writeFileSync(path.join(reportsDir, `solution-autoresearch-score-${today()}.md`), md);
  if (process.argv.includes('--json')) console.log(JSON.stringify(summary, null, 2));
  else console.log(`[solution-autoresearch] ${summary.recipes_scored} recipes / ${summary.eval_cases} evals / top ${summary.top_recipes[0]?.overall_score}`);
}
try { main(); } catch (err) { console.error(`[solution-autoresearch] ERROR: ${err.message}`); process.exit(1); }
