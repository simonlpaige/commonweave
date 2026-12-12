/* Narrow, inspectable discovery cues. No alignment score, implied service
 * area or automatic relationship follows from a match. Shared with the
 * directory index builder. Match names, never generic registry descriptions. */
(function (root) {
  'use strict';
  const practices = [
    ['cooperative', 'Cooperative ownership', /\b(?:co op(?:erative)?s?|cooperatives?|cooperativas?|cooperativi|cooperatifs?|genossenschaft|credit union|worker owned|member owned)\b/, 'Who owns it, who votes, and can workers join?'],
    ['land', 'Community land & housing', /\b(?:community land trust|housing co operative|housing cooperative|housing co op|cooperative housing|co operative housing|cooperativa (?:de vivienda|habitacional)|habitat for humanity|limited equity housing)\b/, 'Who controls the land and how long does affordability last?'],
    ['food', 'Shared food systems', /\b(?:food (?:bank|co op|hub|pantry|cooperative|coop)|community (?:garden|farm|kitchen)s?|food rescue|food sharing|community orchard|seed bank|community supported agriculture|seed librar(?:y|ies)|banco de (?:alimentos|sementes)|horta comunitaria|jardin communautaire|solidarische landwirtschaft)\b/, 'Who sets prices and who gets access to food, seed or land?'],
    ['energy', 'Community energy', /\b(?:community (?:solar|energy|power|wind)|citizen energy|renewable energy trust|solar garden|solar (?:co op|cooperative)|electric co ?operative|energy (?:co op|cooperative)|energiegenossenschaft|cooperativa (?:de energia|electrica)|energie citoyenne)\b/, 'Can residents set rates and benefit from the infrastructure?'],
    ['reuse', 'Shared tools & repair', /\b(?:tool (?:librar(?:y|ies)|bank|shed)|repair cafe|repair collective|repair hub|repair workshop|reparier bar|reparaturcafe|bike ?kitchen|bike hub|community workshop|community bike shop|bike co op|bicycle kitchen|sharing library|library of things|bicycle (?:collective|co op))\b/, 'Who can borrow, learn repairs or take part in running it?'],
    ['ecology', 'Land & water stewardship', /\b(?:conservation land trust|watershed (?:council|alliance|association)|river(?:s)? trust|landcare group|land conservancy|community forest|community woodland|woodland trust|wildlife trust|river conservation|river restoration|catchment (?:care|group|management|association)|watershed (?:partnership|trust)|nature conservancy|associacao de reciclagem|conservatoire d espaces naturels)\b/, 'What is protected and who has a say downstream?']
  ].map(([key, label, pattern, question]) => ({key, label, pattern, question}));
  // Live member lists can turn up leads even where our coverage is thin.
  const directories = {
    cooperative: ['International Cooperative Alliance', 'https://ica.coop/en/directory/members'],
    land: ['Community land trusts worldwide', 'https://www.cltweb.org/resources/clt-directory/'],
    food: ['Global FoodBanking Network', 'https://www.foodbanking.org/global-reach/'],
    energy: ['REScoop.eu energy network', 'https://www.rescoop.eu/network'],
    reuse: ['Repair Café locations', 'https://www.repaircafe.org/en/visit/'],
    ecology: ['Landcare Australia', 'https://landcareaustralia.org.au/find-a-group/']
  };
  const normalize = text => String(text || '').normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim();

  function signals(org) {
    const name = normalize(org.n);
    const result = {};
    for (const {key, pattern} of practices) {
      const match = name.match(pattern);
      if (match) result[key] = 'Name includes “' + match[0] + '”';
    }
    if (org.m === 'cooperative' && !result.cooperative) result.cooperative = 'Recorded model is cooperative';
    if (org.m === 'housing_commons' && !result.land) result.land = 'Recorded model is housing commons';
    if (org.m === 'ecological_commons' && !result.ecology) result.ecology = 'Recorded model is ecological commons';
    return result;
  }
  function precision(org) {
    if (org.pr === 'postcode_district') return 'Approximate pin at the center of a registered postcode district.';
    if (org.pr === 'city') return 'Approximate pin at the center of a city or town.';
    return 'Pin precision is not recorded.';
  }
  function countPins(features) {
    const counts = new Map();
    const key = f => f.geometry.coordinates.join(',');
    features.forEach(f => counts.set(key(f), (counts.get(key(f)) || 0) + 1));
    return features.map(f => ({...f, properties: {...f.properties, shared: counts.get(key(f))}}));
  }
  function samePin(nodes, target) {
    return nodes.filter(n => n.lo === target.lo && n.la === target.la);
  }
  // MapLibre GL JS 4 returns a promise. Coordinates in the same cluster
  // may still be identical at the final zoom.
  async function expandCluster(map, feature) {
    const source = map.getSource('orgs-src');
    const zoom = await source.getClusterExpansionZoom(feature.properties.cluster_id);
    if (Number.isFinite(zoom) && source === map.getSource('orgs-src')) {
      map.easeTo({center: feature.geometry.coordinates, zoom});
    }
  }
  const api = {practices, directories, signals, precision, normalize, countPins, samePin, expandCluster};
  root.CommonweavePractices = api;
  if (typeof module !== 'undefined') module.exports = api;
})(typeof globalThis === 'undefined' ? this : globalThis);
