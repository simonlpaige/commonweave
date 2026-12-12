const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

async function harness(extra = []) {
  const elements = new Map();
  class Element {
    constructor(tag) { this.tag = tag; this.value = ''; this.textContent = ''; this.children = []; this.events = {}; this.disabled = false; this.classList = { add() {}, remove() {} }; }
    append(...nodes) { this.children.push(...nodes); }
    replaceChildren(...nodes) { this.children = nodes; }
    addEventListener(event, fn) { this.events[event] = fn; }
    setAttribute(key, value) { this[key] = value; }
    click() { if (!this.disabled) this.events.click?.(); }
    focus() {}
  }
  const document = { getElementById(id) { if (!elements.has(id)) elements.set(id, new Element('div')); return elements.get(id); }, createElement(tag) { return new Element(tag); } };
  const points = Array.from({ length: 8 }, (_, i) => ({ id: 'us-' + i, n: 'Food ' + i, f: 'food', t: 'B', cc: 'US', ci: 'Springfield', st: 'IL' }));
  points.push({ id: 'ca', n: 'Canadian Food', f: 'food', t: 'B', cc: 'CA', ci: 'Springfield', st: 'ON' });
  points.push(...extra);
  let visible = [], resetCount = 0;
  const context = vm.createContext({ document, allPoints: points, Intl, URL, URLSearchParams, console,
    _setDiscoveryResultIds(ids) { visible = Array.from(ids); },
    _resetDiscoveryFilters() { resetCount++; },
    matchMedia() { return { matches: false }; } });
  for (const file of ['practices.js', 'pathways.js', 'search.js']) vm.runInContext(fs.readFileSync(path.join(__dirname, '../assets/js/map', file), 'utf8'), context);
  await context.CommonweaveSearch.init();
  function descendants(node) { return [node, ...node.children.flatMap(descendants)]; }
  const results = () => descendants(elements.get('discovery-list-results'));
  const buttons = text => results().filter(n => n.tag === 'button' && n.textContent === text);
  const change = (id, value) => { const el = elements.get(id); el.value = value; el.events.change?.(); };
  return { elements, context, results, buttons, change, visible: () => visible, resets: () => resetCount };
}

test('actual controls require an explicit choice and reset removes the plan', async () => {
  const h = await harness(); h.change('need-goal', 'food');
  assert.equal(h.elements.get('list-title').textContent, 'Build a community food project');
  assert.equal(h.buttons('Download this plan')[0].disabled, true);
  assert.equal(h.results().filter(n => n.textContent === 'No organization chosen').length, 3);
  h.buttons('Use in this plan')[0].click();
  assert.equal(h.buttons('Download this plan')[0].disabled, false);
  assert.equal(h.buttons('Remove choice').length, 1);
  h.elements.get('need-clear').click();
  assert.equal(h.resets(), 1);
  assert.equal(h.elements.get('list-title').textContent, 'Organizations and possible roles');
  assert.equal(h.buttons('Download this plan').length, 0);
  h.change('need-goal', 'food');
  assert.equal(h.buttons('Download this plan')[0].disabled, true);
});

test('country changes remove a chosen record that no longer matches', async () => {
  const h = await harness(); h.change('need-goal', 'food'); h.change('need-country', 'US');
  h.buttons('Use in this plan')[0].click();
  h.change('need-country', 'CA');
  assert.deepEqual(h.visible(), ['ca']);
  assert.equal(h.buttons('Remove choice').length, 0);
  assert.equal(h.buttons('Download this plan')[0].disabled, true);
});

test('invalid or wrong-country city clears stale map and list results', async () => {
  const h = await harness(); h.change('need-country', 'US');
  h.elements.get('need-city').value = 'Springfield';
  assert.equal(h.context.CommonweaveSearch.run(), false);
  assert.deepEqual(h.visible(), []);
  assert.match(h.elements.get('need-status').textContent, /Choose a listed city/);
  h.elements.get('need-city').value = 'Springfield, ON, CA';
  assert.equal(h.context.CommonweaveSearch.run(), false);
  assert.deepEqual(h.visible(), []);
  h.elements.get('need-city').value = 'Springfield, IL, US';
  assert.equal(h.context.CommonweaveSearch.run(), true);
  assert.equal(h.visible().length, 8);
});

test('candidate paging does not truncate the set shown on the map', async () => {
  const h = await harness(); h.change('need-goal', 'food'); h.change('need-country', 'US');
  assert.equal(h.visible().length, 8);
  assert.equal(h.buttons('Use in this plan').length, 3);
  h.buttons('Next candidates')[0].click();
  assert.ok(h.results().some(n => n.textContent === 'Food 3'));
  assert.ok(!h.results().some(n => n.textContent === 'Food 0'));
  h.buttons('Next candidates')[0].click();
  assert.equal(h.buttons('Use in this plan').length, 2);
  assert.equal(h.buttons('Next candidates')[0].disabled, true);
  assert.equal(h.visible().length, 8);
});

test('changing or clearing the practice updates the actual list and visible IDs', async () => {
  const h = await harness();
  h.context.allPoints[0].n = 'Springfield Repair Café';
  h.change('need-practice', 'reuse');
  assert.deepEqual(h.visible(), ['us-0']);
  assert.ok(h.results().some(n => n.textContent.includes('repair cafe')));
  h.elements.get('need-clear').click();
  assert.equal(h.elements.get('need-practice').value, '');
  assert.equal(h.visible().length, 9);
});

test('KC guide link and two-city scope preserve distinct states and inference opt-in', async () => {
  const base = {n: 'Garden', ci: 'KANSAS CITY', cc: 'US', st: 'KS', t: 'B', f: 'food'};
  const h = await harness([{}, {st: 'MO'}, {st: 'MO', t: 'C'}, {st: 'IL'}, {ci: 'Overland Park'}]
    .map((p, i) => ({...base, ...p, id: 'kc-' + i})));
  const city = name => h.change('need-city', name);
  h.change('need-country', 'US');
  city('Kansas City, KS + MO, US');
  assert.deepEqual(h.visible(), ['kc-0', 'kc-1']);
  assert.equal(h.context.CommonweaveSearch.lastResult().inferredCount, 1);
  assert.equal(h.elements.get('kc-list-guide').hidden, false);
  city('Kansas City, MO, US');
  assert.deepEqual(h.visible(), ['kc-1']);
  city('Kansas City, KS, US');
  assert.deepEqual(h.visible(), ['kc-0']);
  city('Kansas City, IL, US');
  assert.equal(h.elements.get('kc-guide').hidden, true);
  city('Kansas City, KS + MO, US');
  h.change('need-country', 'CA');
  assert.deepEqual(h.visible(), ['ca']);
  assert.equal(h.elements.get('kc-list-guide').hidden, true);
});
