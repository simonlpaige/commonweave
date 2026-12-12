/* Build a separate finding aid from already published directory shards.
 * No geocoding, tier assignment or changes to the canonical map. */
const fs = require('node:fs');
const path = require('node:path');
const {safeWebsite} = require('../assets/js/directory-data.js');
const {signals, normalize} = require('../assets/js/map/practices.js');
const root = path.join(__dirname, '..', 'data');
const read = file => JSON.parse(fs.readFileSync(path.join(root, file), 'utf8'));
const key = (cc, name) => cc + ':' + normalize(name);

function eligible(row) {
  if (!row.n || !safeWebsite(row.w) || /[@\s]/.test(row.w) || row.n.length > 125 || /[@<>]|https?:/i.test(row.n)) return false;
  // Only retain an organization name with a public web lead. Exclude
  // private invitations, social profiles and potentially sensitive groups.
  const text = normalize(row.n + ' ' + (row.d || ''));
  if (/\b(archives?|workers union|tenants union|mutual aid|tribal|islanders?|native|aborigines|aboriginals|women|maori|refugees?|survivors?|shelter|violence|migrants?|undocumented|indigenous|aboriginal|first nations|asylum|labor union|trade union|defenders?|whatsapp|telegram|facebook group)\b/.test(text)) return false;
  try {
    const url = new URL(/^https?:\/\//i.test(row.w) ? row.w : 'https://' + row.w);
    return !url.username && !url.password && url.hostname.includes('.') &&
      !/(facebook|instagram|twitter|whatsapp|telegram|discord|meetup|linktr|linkedin|t\.me$|\.gov\.br$|wikidata|transitionnetwork|\.ic\.org$|forms\.gle|google\.|wa\.me$)/i.test(url.hostname);
  } catch { return false; }
}

function build() {
  const index = read('search/index.json');
  const seen = new Set(read('map/orgs.geojson').features.map(({properties: p}) => key(p.cc, p.n)));
  const rows = [];
  let scanned = 0;
  for (const cc of Object.keys(index.countries).sort()) {
    const shards = cc === 'US' ? Object.keys(read('search/US_meta.json').states).sort().map(st => 'US_' + st) : [cc];
    for (const shard of shards) {
      for (const row of read('search/' + shard + '.json').orgs) {
        scanned++;
        const id = key(cc, row.n);
        if (seen.has(id)) continue;
        const cues = Object.keys(signals(row));
        if (!cues.length || !eligible(row)) continue;
        seen.add(id);
        rows.push({n: row.n, cc, st: shard.slice(3), cues});
      }
    }
  }
  if (scanned !== index.total_orgs) throw new Error('Reconcile directory metadata first');
  return {scanned, rows};
}

if (require.main === module) {
  const result = build();
  const output = path.join(root, 'map', 'practice-index.json');
  const json = JSON.stringify(result) + '\n';
  if (process.argv.includes('--check')) {
    if (fs.readFileSync(output, 'utf8') !== json) throw new Error('Run node tools/build-practice-index.cjs');
  } else fs.writeFileSync(output, json);
  console.log(result.scanned, 'records scanned,', result.rows.length, 'additional names in', new Set(result.rows.map(r => r.cc)).size, 'countries/territories');
}
module.exports = {eligible, build};
