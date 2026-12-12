// Keep the original links and evidence groups usable without scripts.
(function () {
  const goals = document.getElementById('goals');
  const query = goals.querySelector('#goal-query');
  const topics = goals.querySelector('.topics');
  const buttons = [...topics.querySelectorAll('button')];
  const groups = [...goals.querySelectorAll('.goal-group')];
  const count = goals.querySelector('#goal-count');
  const clear = goals.querySelector('#reset-goals');
  const entries = [...goals.querySelectorAll('[data-topics]')].map(row => {
    const topics = row.dataset.topics.split(' ');
    const labels = buttons.filter(button => topics.includes(button.dataset.filter));
    const text = [row.querySelector('.goal').textContent, row.dataset.keywords,
      ...labels.map(button => button.textContent)].join(' ').toLowerCase();
    return {row, topics, text};
  });
  let topic = 'all';

  function render() {
    const words = query.value.trim().toLowerCase().split(/\s+/);
    let visible = 0;
    for (const {row, topics, text} of entries) {
      row.hidden = (topic !== 'all' && !topics.includes(topic)) || !words.every(word => text.includes(word));
      if (!row.hidden) visible++;
    }
    for (const group of groups) group.hidden = !group.querySelector('li:not([hidden])');
    for (const button of buttons) button.setAttribute('aria-pressed', String(button.dataset.filter === topic));
    count.textContent = visible + (visible === 1 ? ' goal' : ' goals') + ' · Choose a goal, then narrow by place';
    clear.hidden = topic === 'all' && !query.value;
    goals.querySelector('#no-goals').hidden = visible !== 0;
  }

  buttons.forEach(button => button.addEventListener('click', () => {
    topic = button.dataset.filter;
    render();
  }));
  query.addEventListener('input', render);
  clear.addEventListener('click', () => {
    topic = 'all';
    query.value = '';
    render();
    query.focus();
  });
  render();
  topics.hidden = count.hidden = goals.querySelector('.goal-search').hidden = false;
})();
