// Runs Monte Carlo jobs off the main thread. Message in: {market} once, then {jobs: [{id, params, opts, live}]}.
// Messages out: {id, partial, summary} after each chunk (live jobs) and when each job finishes.
importScripts('model_core.js', 'montecarlo.js');
let market = null;
onmessage = e => {
  const m = e.data;
  if (m.market) market = m.market;
  let delta = null;   // the main job's calibration, reused by the side jobs (same seed and horizon; see calibrate())
  for (const job of m.jobs || []) {
    const t0 = performance.now();
    const opts = job.reuseDelta && delta ? Object.assign({ delta }, job.opts) : job.opts;
    const s = runMC(job.params, market, opts, job.live ? x => postMessage({ id: job.id, partial: true, summary: x }) : null);
    if (!delta) delta = s.delta;
    s.ms = performance.now() - t0;
    postMessage({ id: job.id, partial: false, summary: s });
  }
};
