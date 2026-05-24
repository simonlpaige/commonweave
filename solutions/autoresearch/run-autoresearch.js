#!/usr/bin/env node
const { spawnSync } = require('child_process');
const path = require('path');
const script = path.join(__dirname, 'score-compositions.js');
const result = spawnSync(process.execPath, [script, '--json'], { cwd: path.resolve(__dirname, '../../..'), encoding: 'utf8' });
if (result.status !== 0) {
  process.stderr.write(result.stderr || result.stdout);
  process.exit(result.status || 1);
}
const summary = JSON.parse(result.stdout);
const top = summary.top_recipes?.[0];
console.log(`[solution-autoresearch] scored ${summary.recipes_scored} recipes against ${summary.eval_cases} evals; top=${top?.label} (${top?.overall_score}); weakest=${summary.weakest_signals.map(x => x.metric + '=' + x.value).join(', ')}`);
