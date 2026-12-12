// Two separate collections. Pin groups always use the current map filters.
// Directory name matches never enter the map, coverage counts or plans.
(function (root) {
  'use strict';
  const $ = id => document.getElementById(id);
  const {practices, directories, signals, normalize, precision} = root.CommonweavePractices;
  const names = Intl.DisplayNames && new Intl.DisplayNames(['en'], {type: 'region'});
  const countryName = cc => names?.of(cc) || cc;
  let index, rows, isMapped, matches, offset, scope;

  function appendPage() {
    const batch = matches.slice(offset, offset + 25);
    for (const row of batch) {
      const item = document.createElement(isMapped ? 'button' : 'a');
      item.className = 'record-link';
      const name = document.createElement('strong');
      name.textContent = row.n;
      const detail = document.createElement('span');
      if (isMapped) {
        item.type = 'button';
        item.addEventListener('click', () => {
          $('more-records').close();
          root._selectOrgById(row.id);
        });
        detail.textContent = [row.ci, row.st, row.cc, 'Tier ' + row.t, precision(row)].filter(Boolean).join(' · ');
      } else {
        const params = new URLSearchParams({country: row.cc, q: row.n});
        if (row.st) params.set('state', row.st);
        item.href = 'directory.html?' + params;
        const cues = signals(row);
        detail.textContent = [countryName(row.cc), row.st, ...Object.values(cues)].filter(Boolean).join(' · ');
      }
      item.append(name, detail);
      $('more-list').append(item);
    }
    offset += batch.length;
    $('more-next').hidden = offset >= matches.length;
    $('more-status').textContent = matches.length
      ? 'Showing ' + offset + ' of ' + matches.length + (scope === 'area' ? ' in view' : isMapped ? ' at this pin' : ' directory leads')
      : 'No matches. Try a different name or clear a filter.';
  }

  function filter() {
    const q = normalize($('more-query').value);
    const cc = $('more-country').value, key = $('more-practice').value;
    matches = rows.filter(r => (!q || normalize(r.n).includes(q)) &&
      (isMapped || ((!cc || cc === r.cc) && (!key || r.cues.includes(key)))));
    $('more-sources').hidden = isMapped;
    if (!isMapped) {
      $('more-links').replaceChildren();
      for (const [id, [name, url]] of Object.entries(directories)) {
        if (key && key !== id) continue;
        const link = document.createElement('a');
        link.href = url;
        link.textContent = name + ' ↗';
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        $('more-links').append(link);
      }
      $('more-sources').open = !matches.length;
    }
    offset = 0;
    $('more-list').replaceChildren();
    appendPage();
  }

  function show(items, mode) {
    rows = items;
    scope = mode;
    isMapped = mode !== 'directory';
    const pin = mode === 'pin';
    $('more-title').textContent = pin ? 'One pin, ' + items.length + ' records' : 'Beyond the map';
    $('more-intro').textContent = pin
      ? 'These filtered records share coordinates. They may be duplicates or use the same approximate center.'
      : 'These directory names match a practice and have a website. We skipped names already mapped in the same country. Check for duplicates and read the source before assuming a fit. Only country and practice carry over.';
    if (mode === 'area') {
      $('more-title').textContent = 'Records in view';
      $('more-intro').textContent = 'These pins fall inside the current map bounds. Check service areas with each organization.';
    }
    $('more-filters').hidden = isMapped;
    $('more-query').value = '';
    filter();
    $('more-records').showModal();
    $('more-records').scrollTop = 0;
  }

  async function directory() {
    try {
      if (!index) {
        const response = await fetch('data/map/practice-index.json');
        if (!response.ok) throw new Error('Directory index unavailable');
        const data = await response.json();
        if (!Array.isArray(data.rows)) throw new Error('Directory index unavailable');
        index = data.rows;
      }
      const cc = $('need-country').value || root.CommonweaveSearch.lastResult()?.city?.country || '';
      const codes = new Set(index.map(r => r.cc));
      if (cc) codes.add(cc);
      $('more-country').replaceChildren(new Option('All countries', ''));
      for (const country of [...codes].sort((a, b) => countryName(a).localeCompare(countryName(b)))) {
        $('more-country').add(new Option(countryName(country), country));
      }
      $('more-country').value = cc;
      $('more-practice').value = $('need-practice').value;
      show(index, 'directory');
    } catch (error) {
      console.warn(error);
      location.href = 'directory.html';
    }
  }
  function init() {
    for (const {key, label} of practices) {
      $('need-practice').add(new Option(label, key));
      $('more-practice').add(new Option(label, key));
    }
    for (const id of ['open-directory', 'list-directory']) $(id).addEventListener('click', directory);
    for (const id of ['more-country', 'more-practice']) $(id).addEventListener('change', filter);
    $('more-query').addEventListener('input', filter);
    $('more-next').addEventListener('click', appendPage);
  }
  root.CommonweaveRecords = {init, showPin: items => show(items, 'pin'), showArea: items => show(items, 'area')};
})(window);
