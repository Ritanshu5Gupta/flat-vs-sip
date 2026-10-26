// Shared site chrome for every page: the navigation bar, the footer, and "data last updated" from market.json.
// Pages provide <div id="site-nav" class="site-nav"></div> and <footer id="site-footer" class="site-footer"></footer>.
(function () {
  const PAGES = [['index.html', 'Calculator'], ['backtest.html', 'Backtest'], ['montecarlo.html', 'Monte Carlo'],
    ['about.html', 'About'], ['data-sources.html', 'Data sources']];
  const here = location.pathname.split('/').pop() || 'index.html';
  const nav = document.getElementById('site-nav'), foot = document.getElementById('site-footer');
  if (nav) {
    nav.innerHTML = '<div class="in"><nav aria-label="Pages">' +
      PAGES.map(([href, label]) => '<a href="' + href + '"' + (href === here ? ' aria-current="page"' : '') + '>' + label + '</a>').join('') +
      '</nav><span class="upd" id="site-updated"></span></div>';
  }
  if (foot) {
    foot.innerHTML = '<div class="in">' +
      '<p><b>Educational model, not investment advice.</b> It compares two simplified strategies under assumptions you choose. It doesn’t know your situation and doesn’t tell you what to do.</p>' +
      '<p><b>Privacy:</b> your inputs never leave your browser. They’re kept in this browser’s storage (or in a link, if you choose to share one). Like any website, the pages load fonts from Google Fonts and the chart library from jsDelivr, which see that you visited.</p>' +
      '<p><a href="about.html">About this tool</a> · <a href="data-sources.html">Data sources and terms</a></p></div>';
  }
  fetch('data/market.json').then(r => (r.ok ? r.json() : null)).then(d => {
    const el = document.getElementById('site-updated');
    if (!d || !el) return;
    const built = new Date(d.meta.generated_at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' });
    const [y, m] = d.meta.panel_end.split('-');
    const through = new Date(+y, +m - 1, 1).toLocaleDateString('en-IN', { month: 'short', year: 'numeric' });
    el.textContent = 'Data last updated ' + built + ' · covers to ' + through;
  }).catch(() => {});   // opened as a file: no data, no date; the pages say how to serve them
})();
