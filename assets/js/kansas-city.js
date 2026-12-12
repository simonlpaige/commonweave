// Keep the full guide available offline and without JavaScript.
(() => {
  const form = document.getElementById('kc-filters');
  const {q, topic, place} = form.elements;
  const count = document.getElementById('kc-count');
  const entries = [...document.querySelectorAll('.kc-entry')];
  const groups = [...document.querySelectorAll('.kc-topic')];
  const normalize = s => s.toLowerCase().normalize('NFKD').replace(/\p{M}/gu, '').replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
  const names = entries.map(e => normalize(e.textContent + ' ' + e.dataset.topic));
  function filter(updateUrl) {
    const terms = normalize(q.value).split(' ');
    let total = 0;
    entries.forEach((e, i) => {
      e.hidden = Boolean((topic.value && e.dataset.topic !== topic.value) ||
        (place.value && e.dataset.place !== place.value && e.dataset.place !== 'both') ||
        !terms.every(word => names[i].includes(word)));
      if (!e.hidden) total++;
    });
    for (const group of groups) group.hidden = !group.querySelector('.kc-entry:not([hidden])');
    count.textContent = total + ' of ' + entries.length + ' profiles' +
      (['MO', 'KS'].includes(place.value) ? ' · Includes regional programs' : '');
    document.getElementById('kc-empty').hidden = total > 0;
    if (updateUrl) {
      const url = new URL(location.href);
      url.hash = '';
      for (const input of [topic, place, q]) {
        if (input.value.trim()) url.searchParams.set(input.name, input.value.trim());
        else url.searchParams.delete(input.name);
      }
      history.replaceState(null, '', url);
    }
  }
  function restore() {
    const params = new URLSearchParams(location.search);
    for (const input of [topic, place, q]) input.value = (params.get(input.name) || '').slice(0, 100);
    if (topic.selectedIndex < 0) topic.selectedIndex = 0;
    if (place.selectedIndex < 0) place.selectedIndex = 0;
    filter(false);
    const target = document.getElementById(location.hash.slice(1));
    if (target && target.matches('.kc-entry') && target.hidden) {
      // Keep a direct link to a profile usable even if a previous filter hid it.
      q.value = topic.value = place.value = '';
      filter(false);
      const url = new URL(location.href);
      for (const input of [topic, place, q]) url.searchParams.delete(input.name);
      history.replaceState(null, '', url);
      target.scrollIntoView();
    }
  }
  form.hidden = count.hidden = false;
  form.addEventListener('input', () => filter(true));
  form.addEventListener('submit', e => { e.preventDefault(); filter(true); });
  form.addEventListener('reset', e => {
    e.preventDefault();
    q.value = topic.value = place.value = '';
    filter(true);
  });
  window.addEventListener('popstate', restore);
  window.addEventListener('hashchange', restore);
  restore();
})();
