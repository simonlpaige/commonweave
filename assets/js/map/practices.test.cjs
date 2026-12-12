const test = require('node:test');
const assert = require('node:assert/strict');
const {signals, normalize, precision, samePin, countPins, expandCluster} = require('./practices.js');
const {discover} = require('./pathways.js');
const {eligible, build} = require('../../../tools/build-practice-index.cjs');

test('pin descriptions distinguish an approximate location from unknown precision', () => {
  assert.match(precision({pr: 'postcode_district'}), /Approximate.*registered postcode district/);
  assert.match(precision({pr: 'city'}), /Approximate.*city or town/);
  for (const org of [{}, {pr: 'unexpected'}]) assert.match(precision(org), /precision is not recorded/);
});

test('practice matches are explainable, can overlap, and ignore generic descriptions', () => {
  assert.match(signals({n: 'North Repair Café'}).reuse, /repair cafe/);
  assert.match(signals({n: 'A COMMUNITY GARDEN'}).food, /community garden/);
  assert.deepEqual(Object.keys(signals({n: 'Cooperativa de Energía'})), ['cooperative', 'energy']);
  assert.deepEqual(Object.keys(signals({n: 'Housing Co-operative'})), ['cooperative', 'land']);
  assert.match(signals({m: 'ecological_commons'}).ecology, /Recorded model/);
  assert.deepEqual(signals({n: 'Uncooperative', d: 'Food bank', f: 'food'}), {});
});

test('the inference opt-in count predicts added results for the same place, practice, goal and query', () => {
  const city = {country: 'US', region: 'MO', city: 'Kansas City'};
  const base = {n: 'South Tool Library', cc: 'US', st: 'MO', ci: 'KANSAS CITY', f: 'education', t: 'C'};
  const points = [{t: 'B'}, {}, {n: 'North Tool Library'}, {n: 'South'},
    {st: 'KS'}, {ci: 'Liberty'}, {f: 'food'}, {t: 'D'}].map((p, id) => ({id, ...base, ...p}));
  const opts = {city, practice: 'reuse', query: 'south', goal: 'cooperative', countInferred: true};
  const before = discover(points, opts);
  const after = discover(points, {...opts, tiers: ['A', 'B', 'C']});
  assert.deepEqual(before.matches.map(m => m.org.id), [0]);
  assert.equal(before.inferredCount, 1);
  assert.equal(before.total + before.inferredCount, after.total);
  assert.deepEqual(after.matches.map(m => m.org.id), [0, 1]);
  assert.equal(after.inferredCount, 1);
  assert.equal(discover(points, {...opts, filter: p => p.id === 0}).inferredCount, 0);
});

test('shared counts use only filtered features and do not leak into the source', () => {
  const nodes = [{lo: 1, la: 2}, {lo: 1, la: 2}, {lo: 2, la: 1}];
  const features = nodes.map(({lo, la}, id) => ({properties: {id}, geometry: {coordinates: [lo, la]}}));
  assert.deepEqual(countPins(features).map(f => f.properties.shared), [2, 2, 1]);
  assert.deepEqual(countPins(features.slice(1)).map(f => f.properties.shared), [1, 1]);
  assert.deepEqual(samePin(nodes, nodes[1]), nodes.slice(0, 2));
  assert.equal(features[0].properties.shared, undefined);
});

test('MapLibre expansion awaits zoom and ignores a replaced source', async () => {
  const feature = {properties: {cluster_id: 12}, geometry: {coordinates: [1, 2]}};
  let source = {getClusterExpansionZoom: async id => { assert.equal(id, 12); return 11; }};
  const calls = [];
  const map = {getSource: () => source, easeTo: view => calls.push(view)};
  await expandCluster(map, feature);
  const stale = expandCluster(map, feature);
  source = {};
  await stale;
  assert.deepEqual(calls, [{zoom: 11, center: [1, 2]}]);
});

test('a keyword cannot override link or visibility precautions', () => {
  const row = {n: 'Town Tool Library', w: 'example.org'};
  assert.ok(eligible(row));
  for (const w of ['', 'javascript:example.org', 'https://name@example.org/', 'https://t.me/invite']) {
    assert.equal(eligible({...row, w}), false);
  }
  assert.equal(eligible({...row, d: 'refugee shelter'}), false);
});

test('directory leads reproduce from published shards, with one entry per country and normalized name', () => {
  const index = require('../../../data/map/practice-index.json');
  assert.deepEqual(build(), index);
  assert.equal(new Set(index.rows.map(r => r.cc + ':' + normalize(r.n))).size, index.rows.length);
  for (const row of index.rows) {
    assert.deepEqual(Object.keys(row), ['n', 'cc', 'st', 'cues']);
    assert.deepEqual(row.cues, Object.keys(signals(row)));
  }
});

test('area browsing and map totals agree across the dateline and repeated worlds', () => {
  require('./scoring.js');
  const {inViewport, computeViewportHealth} = global.CommonweaveScoring;
  const points = [{lo: -179, la: 1}, {lo: 179, la: 1}, {lo: 0, la: 1}, {lo: 179, la: 40}];
  for (const [west, east] of [[170, 190], [170, -170], [-190, -170]]) {
    const bbox = {west, east, north: 10, south: -10};
    assert.deepEqual(points.filter(p => inViewport(bbox, p)), points.slice(0, 2));
    assert.equal(computeViewportHealth(bbox, points, []).viewport_org_count, 2);
  }
});
