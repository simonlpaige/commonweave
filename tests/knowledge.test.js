const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {normalize, matches, init} = require('../assets/js/knowledge.js');
const base = path.resolve(__dirname, '..');
const html = fs.readFileSync(path.join(base, 'knowledge.html'), 'utf8');

test('knowledge search combines terms and topic without losing accented text', () => {
  const reading = {text: 'Coopératives and solidarity', keywords: 'worker ownership', topic: 'areas'};
  assert.equal(normalize('Coopératives & solidarity'), 'cooperatives solidarity');
  assert.equal(matches(reading, 'COOPERATIVES worker', 'areas'), true);
  assert.equal(matches(reading, 'worker housing', 'areas'), false);
  assert.equal(matches(reading, '', 'evidence'), false);
  assert.equal(matches(reading, '!!!', 'all'), true);
});

test('curated reader links refer to actual files and actual Markdown headings', () => {
  const links = [...html.matchAll(/href="doc\.html\?file=([^"#]+)(?:#([^"]+))?"/g)];
  assert.ok(links.length >= 29);
  for (const [, file, anchor] of links) {
    const source = fs.readFileSync(path.join(base, file + '.md'), 'utf8');
    if (anchor) {
      const headings = [...source.matchAll(/^#{1,6}\s+(.+)$/gm)].map(match => match[1]
        .trim().toLowerCase().replace(/[^\p{L}\p{N}\s_-]/gu, '').replace(/\s/g, '-'));
      assert.ok(headings.includes(anchor), `Missing ${anchor} in ${file}.md`);
    }
  }
});

test('all ten homepage topic targets are available without JavaScript', () => {
  for (const id of ['healthcare', 'education', 'food', 'democracy', 'housing-land', 'ecology', 'conflict', 'cooperatives', 'recreation-arts', 'energy-digital']) {
    assert.match(html, new RegExp(`id="${id}" data-knowledge-resource`));
  }
  assert.match(html, /id="knowledge-search-form"[^>]+hidden/);
});

test('actual search controls hide empty groups, announce results and restore the catalogue', () => {
  function element(properties = {}) {
    return {value: '', hidden: true, handlers: {}, dataset: {}, textContent: '', focused: false,
      addEventListener(type, callback) { this.handlers[type] = callback; },
      focus() { this.focused = true; }, ...properties};
  }
  const controls = Object.fromEntries(['knowledge-search-form', 'knowledge-query', 'knowledge-topic', 'knowledge-clear', 'knowledge-status', 'knowledge-empty', 'knowledge-empty-clear'].map(id => [id, element()]));
  controls['knowledge-topic'].value = 'all';
  const resources = [
    element({dataset: {topic: 'areas', keywords: 'land'}, textContent: 'Housing', hidden: false}),
    element({dataset: {topic: 'evidence', keywords: 'sources'}, textContent: 'Public-data audit', hidden: false})
  ];
  const groups = [element({dataset: {knowledgeGroup: 'areas'}}), element({dataset: {knowledgeGroup: 'evidence'}})];
  const doc = {getElementById: id => controls[id], querySelectorAll: selector => selector === '[data-knowledge-resource]' ? resources : groups};
  init(doc);
  assert.equal(controls['knowledge-search-form'].hidden, false);
  assert.deepEqual(groups.map(group => group.hidden), [false, false]);
  controls['knowledge-query'].value = 'land';
  controls['knowledge-query'].handlers.input();
  assert.deepEqual(resources.map(resource => resource.hidden), [false, true]);
  assert.deepEqual(groups.map(group => group.hidden), [false, true]);
  assert.equal(controls['knowledge-status'].textContent, '1 matching reading out of 2.');
  controls['knowledge-topic'].value = 'evidence';
  controls['knowledge-topic'].handlers.change();
  assert.equal(controls['knowledge-empty'].hidden, false);
  assert.deepEqual(groups.map(group => group.hidden), [true, true]);
  controls['knowledge-empty-clear'].handlers.click();
  assert.deepEqual(resources.map(resource => resource.hidden), [false, false]);
  assert.equal(controls['knowledge-query'].focused, true);
  assert.equal(controls['knowledge-topic'].value, 'all');
  assert.equal(controls['knowledge-clear'].hidden, true);
  assert.equal(controls['knowledge-empty'].hidden, true);
});

test('home page offers every map goal, with evidence links that resolve', () => {
  global.window = global;
  require('../assets/js/map/circuits-data.js');
  require('../assets/js/map/pathways.js');
  const goals = global.CommonweavePathways.GOALS;
  const home = fs.readFileSync(path.join(base, 'index.html'), 'utf8');
  const linked = [...home.matchAll(/href="map\.html#goal=([^&"]+)&amp;view=list"/g)].map(match => match[1]);
  assert.deepEqual([...linked].sort(), goals.map(goal => goal.id).sort());
  const circuits = fs.readFileSync(path.join(base, 'SOLUTION-CIRCUITS.md'), 'utf8');
  for (const goal of goals.filter(goal => goal.circuit)) {
    assert.ok(home.includes('doc.html?file=SOLUTION-CIRCUITS#' + goal.circuit.anchor), goal.id);
    const heading = circuits.split('\n').some(line => line.startsWith('## ') && line.slice(3).trim().toLowerCase().replace(/[^\p{L}\p{N}\s_-]/gu, '').replace(/\s/g, '-') === goal.circuit.anchor);
    assert.ok(heading, 'Missing circuit heading for ' + goal.circuit.anchor);
  }
});

test('topic filters cover every static goal and only reference available buttons', () => {
  const home = fs.readFileSync(path.join(base, 'index.html'), 'utf8');
  const filters = [...home.matchAll(/data-filter="([^"]+)"/g)].map(m => m[1]).filter(t => t !== 'all');
  const rows = [...home.matchAll(/<li data-topics="([^"]+)".*?<a class="goal"/g)];
  assert.equal(rows.length, (home.match(/<a class="goal"/g) || []).length);
  assert.ok(filters.length > 0);
  assert.deepEqual(new Set(rows.flatMap(m => m[1].split(' '))), new Set(filters));
  assert.match(home, /class="topics"[^>]+hidden/);
});

test('the debate and its links to claims, tests and revisions open in the reader', () => {
  const {headingSlug} = require('../assets/js/document-reader.js');
  for (const name of ['RED-TEAM', 'FALSIFIERS', 'CLAIMS', 'README', 'OPEN-PROBLEMS', 'THEORY-OF-CHANGE']) {
    const source = fs.readFileSync(path.join(base, name + '.md'), 'utf8');
    for (const [, file, hash] of source.matchAll(/\]\(([A-Z-]+)\.md#([^)]+)\)/g)) {
      if (name !== 'RED-TEAM' && !['RED-TEAM', 'FALSIFIERS', 'CLAIMS'].includes(file)) continue;
      const target = fs.readFileSync(path.join(base, file + '.md'), 'utf8');
      const ids = [...target.matchAll(/^#{1,6} (.+)$/gm)].map(m => headingSlug(m[1]));
      assert.ok(ids.includes(hash), name + ' links to missing ' + file + '#' + hash);
    }
  }
});
