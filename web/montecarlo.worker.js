// Runs Monte Carlo jobs off the main thread. Message in: {market} once, then {jobs: [{id, params, opts, live}]}.
// Messages out: {id, partial, summary} after each chunk (live jobs) and when each job finishes.
importScripts('model_core.js', 'montecarlo.js');
let market = null;
onmessage = e => {
  const m = e.data;
  if (m.market) market = m.market;
  for (const job of m.jobs || []) {
    const t0 = performance.now();
    const s = runMC(job.params, market, job.opts, job.live ? x => postMessage({ id: job.id, partial: true, summary: x }) : null);
    s.ms = performance.now() - t0;
    postMessage({ id: job.id, partial: false, summary: s });
  }
};
