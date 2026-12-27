'use strict';
const $ = (id) => document.getElementById(id);
const el = (sel) => [...document.querySelectorAll(sel)];
const esc = (s) =>
  String(s ?? '').replace(
    /[&<>"']/g,
    (c) =>
      ({
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#39;',
      })[c],
  );
const paths = {
  work: 'M3 4h18v16H3z M3 9h18 M9 9v11 M6 6.5h.01',
  chart: 'M3 3v18h18 M7 16v-4h2v4z M12 16V7h2v9z M17 16V4h2v12z',
  clock: 'M3 12a9 9 0 1 0 3-6.7L3 8 M3 3v5h5 M12 7v5l3 2',
  book: 'M12 6C10 3 6 3 2 4v15c4-1 8-1 10 1 2-2 6-2 10-1V4c-4-1-8-1-10 2v14',
  down: 'm6 9 6 6 6-6',
  play: 'M5 3.5v17L20 12z',
  x: 'm6 6 12 12 M6 18 18 6',
  activity: 'M2 12h5l3-9 4 18 3-9h5',
  list: 'M8 5h13M8 12h13M8 19h13M3 5h.5M3 12h.5M3 19h.5',
  copy: 'M9 8h12v13H9z M15 5V3H3v13h3',
  download: 'M12 3v12 m-5-5 5 5 5-5 M3 16v5h18v-5',
  layers: 'm12 2 10 5-10 5L2 7z M2 12l10 5 10-5 M2 17l10 5 10-5',
  code: 'm7 6-5 6 5 6 M17 6l5 6-5 6 M14 4l-4 16',
  scan: 'M3 8V5a2 2 0 0 1 2-2h3 M16 3h3a2 2 0 0 1 2 2v3 M21 16v3a2 2 0 0 1-2 2h-3 M8 21H5a2 2 0 0 1-2-2v-3 M15 11a4 4 0 1 1-8 0 4 4 0 0 1 8 0 M14 14l3 3',
  shield: 'M12 2 3.5 5v6q0 7 8.5 11 8.5-4 8.5-11V5z M8.5 12l2.3 2.4L16 9',
  flask: 'M8 2h8 M10 2v8L3.5 19Q2 22 6 22h12q4 0 2.5-3L14 10V2 M7 15h10',
  merge:
    'M8 5a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0 M8 19a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0 M21 15a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0 M5.5 7.5v9 M6 8q2 7 10 7',
  pass: 'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0 M7.5 12l3 3.2L16.8 9',
  check: 'm5 12 4 4 10-10',
  arrow: 'M3 12h17m-6-6 6 6-6 6',
  fail: 'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0 M9 9l6 6 M9 15l6-6',
  fix: 'M5 8h10a6 6 0 1 1 0 12h-4 M10 3 5 8l5 5',
  file: 'M5 2h9l5 5v15H5z M14 2v6h5 M8 13h8 M8 17h6',
  diff: 'M4 2h11l5 5v15H4z M14 2v6h6 M7 10h6M10 7v6 M7 17h7',
  dot: 'M20 12a8 8 0 1 1-16 0 8 8 0 0 1 16 0',
  wait: 'M21 12a9 9 0 1 1-9-9',
  terminal: 'm4 6 6 6-6 6m9 0h7',
  verified: 'M5 12l4 4L19 6',
};
const icon = (key, cls = '') =>
  '<i class="' +
  cls +
  '" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="' +
  paths[key] +
  '"/></svg></i>';
el('[data-icon]').forEach((n) => (n.outerHTML = icon(n.dataset.icon)));
const roles = [
  ['Planner', 'layers', 'Task contract'],
  ['Coder-A', 'code', 'Implementation'],
  ['Coder-B', 'scan', 'Edge cases'],
  ['Reviewer', 'shield', 'Static review'],
  ['Tester', 'flask', 'Test execution'],
  ['Merger', 'merge', 'Final report'],
];
const modes = {
  case: 'Saved run · offline',
  transfer: 'Solo draft + crew probes',
  demo: 'Demo · simulated',
  live: 'Live model',
  mixed: 'Mixed · partial fallback',
  inspect: 'My draft · local',
  stopped: 'Live stopped',
};
const labels = { passed: 'Passed', failed: 'Failed', missed: 'External miss', error: 'Stopped' };
const sources = {
  'saved-solo': 'Saved solo run',
  'saved-crew': 'Saved Coder-B',
  fixture: 'Demo fixture',
  user: 'Your draft',
  static: 'Static rules',
  model: 'Model',
  local: 'Local runner',
};
const time = (ms) => (ms >= 1000 ? (ms / 1000).toFixed(1) + ' s' : ms + ' ms');
const display = (r) => (r.status === 'passed' ? 'good' : r.status === 'missed' ? 'warn' : 'bad');
const expect = (t) => (t.raises ? 'raises ' + t.raises : t.expected_repr);
const observed = (row, expected) =>
  row.status === 'pass' &&
  expected &&
  Array.from(expected).length > 320 &&
  Array.from(row.actual).length === 320
    ? 'Full value matched · first 320 characters shown\n' + row.actual + '…'
    : row.actual;
const statusChip = (r) =>
  '<span class="chip ' +
  display(r) +
  '">' +
  icon(r.status === 'passed' ? 'pass' : 'fail') +
  esc(labels[r.status]) +
  '</span>';
const block = (value) => '<pre class="wrap">' + esc(value) + '</pre>';
const state = {
  health: null,
  runs: [],
  current: null,
  events: [],
  busy: false,
  tab: 'patch',
  shown: '',
  selected: null,
  saved: false,
  page: '',
  examples: {},
  drafts: new Map(),
};
let toastTimer;
function toast(message) {
  $('toast').textContent = message;
  $('toast').hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($('toast').hidden = true), 2700);
}
function modal(title, body) {
  $('dialog-title').textContent = title;
  $('dialog-body').innerHTML = body;
  if (!$('dialog').open) $('dialog').showModal();
  $('dialog').scrollTop = 0;
}
$('close').onclick = () => $('dialog').close();
$('dialog').addEventListener('click', (e) => {
  if (e.target === $('dialog') && e.clientX < $('dialog').getBoundingClientRect().left)
    $('dialog').close();
});
function download(name, content, type = 'text/plain') {
  const url = URL.createObjectURL(new Blob([content], { type: type + ';charset=utf-8' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 3000);
}
const rawRecords = new WeakMap();
function saveJSON(r) {
  if (r.mode === 'inspect') {
    modal(
      'Save your draft record?',
      '<div class="prose"><p>This file can contain your full Python draft, inputs and observed outputs. Review it for private data before sharing.</p><button class="primary" id="privateRecord">Download JSON</button></div>',
    );
    $('privateRecord').onclick = () => {
      download(
        'agentcrew-' + r.key + '-inspect.json',
        rawRecords.get(r) ?? JSON.stringify(r, null, 2),
        'application/json',
      );
      $('dialog').close();
    };
    return;
  }
  download(
    'agentcrew-' + r.key + '-' + r.mode + '.json',
    rawRecords.get(r) ?? JSON.stringify(r, null, 2),
    'application/json',
  );
}
function guide() {
  modal(
    'Field guide',
    '<div class="prose">' +
      '<h3>Try your own task</h3><p>Compare two functions in Patch lab, or start with a rule and a reference function. Explore five saved briefs offline.</p>' +
      '<button class="quiet brief-link" id="openBrief">' +
      icon('layers') +
      'Build from a brief ' +
      icon('arrow') +
      '</button>' +
      '<h3>Try a counterexample</h3><p>Choose an event check-in run. Open a Coder-B finding, compare the two revisions, then view the external checks. Select any role to trace its handoffs.</p>' +
      '<h3>Recheck a recorded repair</h3><p>The saved case combines a model’s original solo draft and self-checks with probes from the paired crew run. Recheck executes those saved revisions locally. The model is never called during playback.</p>' +
      '<h3>Three ways to run</h3><p><b>Demo</b> uses prewritten drafts, probes and fixes. Only failing tests trigger a fix. The bundled code runs in CPython. Disable <b>Include Coder-B</b> and rerun to see which draft passes the baseline but fails an external check.</p>' +
      '<p><b>Live</b> asks a configured model for a plan, an implementation, independent probes, baseline inputs and any repairs. The task policy provides expected values. Strict mode stops on provider errors. With strict off, substitutions are listed.</p>' +
      '<p><b>My draft</b> tests a function you supply, locally. It never asks a model or replaces your code. Choose one of seven contracts and keep the function signature.</p>' +
      '<h3>Custom briefs</h3><p>A fresh run requires a local model. It receives the public brief, function signature and input limits. Repairs can expose failed probes and derived inputs with their expected and observed outcomes. The verifier withholds the reference source and separate example list. Inputs can overlap.</p>' +
      '<h3>Execution limits</h3><p>Models and user drafts run through a bounded Python AST interpreter in a separate process. Use simple loops, assignments, input exceptions, arithmetic and common list, dictionary and string methods. No I/O, helpers, decorators, recursion or third-party libraries. Unsupported programs stop visibly.</p>' +
      '<h3>What a pass means</h3><p>Every selected check and a second set of three external checks passed. This is evidence for those inputs, not proof for every input. External cases never enter the fix loop. They can coincide with model choices.</p>' +
      '<h3>Privacy</h3><p>This page opens offline. Live sends the selected public contract and generated work to the configured endpoint. Check your provider before you run it. Your drafts run on the local server. The browser holds the last 20 results in memory.</p>' +
      '<h3>Reproduce a record</h3>' +
      block('python -m agentcrew --verify saved-run.json') +
      '<p>This verifies test outcomes locally. It cannot authenticate who generated the code.</p></div>',
  );
  $('openBrief').onclick = () => {
    $('dialog').close();
    location.hash = 'brief';
  };
}
$('guide').onclick = guide;
$('syntax').onclick = guide;
function navigate() {
  const page = ['history', 'experiments', 'patch', 'brief'].includes(location.hash.slice(1))
    ? location.hash.slice(1)
    : 'workbench';
  state.page = page;
  el('main .page').forEach((n) => (n.hidden = n.id !== page));
  el('nav a').forEach((n) => {
    const active = n.dataset.page === (page === 'brief' ? 'patch' : page);
    n.classList.toggle('active', active);
    if (active) n.setAttribute('aria-current', 'page');
    else n.removeAttribute('aria-current');
  });
  document.title = 'AgentCrew · ' + page[0].toUpperCase() + page.slice(1);
  if (page === 'experiments') experiments();
  if (page === 'brief') loadBrief();
  if (page === 'history') showHistory();
  window.scrollTo(0, 0);
}
window.addEventListener('hashchange', navigate);
function errorBanner(message) {
  $('banner').textContent = message;
  $('banner').hidden = !message;
}
// Let users see the entire paste. Native maxlength clips UTF-16 and can change
// a valid program before the verifier ever sees it. Python counts code points.
function overBudget(text, kib) {
  const bytes = kib * 1024;
  return text.length > bytes || new TextEncoder().encode(text).length > bytes;
}
function sizeIssue(...fields) {
  for (const field of fields) {
    const chars = Number(field.dataset.maxChars);
    const kib = Number(field.dataset.maxKib);
    if (!chars && !kib) continue;
    const label =
      field.getAttribute('aria-label') ||
      field.labels?.[0]?.firstChild?.textContent.trim() ||
      'Input';
    if (
      chars &&
      field.value.length > chars &&
      (field.value.length > chars * 2 || Array.from(field.value).length > chars)
    )
      return label + ' exceeds ' + chars + ' characters. Shorten it to continue.';
    if (kib && overBudget(field.value, kib))
      return label + ' exceeds ' + kib + ' KiB in UTF-8. Shorten it to continue.';
  }
  return '';
}
function validateDraft(reveal = false) {
  const field = $('draft');
  const message = $('draftIssue');
  const issue = sizeIssue(field);
  if (message.textContent !== issue) message.textContent = issue;
  message.hidden = !issue;
  field.setAttribute('aria-invalid', String(Boolean(issue)));
  if (issue && reveal) message.scrollIntoView({ block: 'nearest' });
  return !issue;
}
async function api(url, opts = {}) {
  const kib = opts.headers?.['X-AgentCrew'] === 'check-edit' ? 128 : 48;
  if (typeof opts.body === 'string' && overBudget(opts.body, kib))
    throw new Error('The combined request exceeds ' + kib + ' KiB. Shorten the inputs.');
  const response = await fetch(url, opts);
  let data;
  try {
    data = await response.json();
  } catch {
    throw new Error('Could not read the local response.');
  }
  if (!response.ok) throw new Error(data.error || 'Request failed.');
  return data;
}
const draftFiles = formFiles.mount(
  'draft',
  ['draft'],
  'the selected contract name and your Python draft',
  () => state.selected.key,
);
function updateForm(reset = true) {
  draftFiles.clearMessage();
  const task = state.health.tasks.find((t) => t.key === $('task').value);
  state.selected = task;
  $('chosen').textContent = task.title;
  $('signature').textContent = task.signature;
  $('description').textContent = task.description;
  const allowCase = task.key === 'clean_checkins' && Boolean(state.examples.transfer);
  $('mode').querySelector('[value="case"]').disabled = !allowCase;
  if (!allowCase && $('mode').value === 'case') $('mode').value = 'demo';
  const mode = $('mode').value;
  $('caseInfo').hidden = mode !== 'case';
  $('mode').dataset.choice = mode;
  $('live-settings').hidden = mode !== 'live';
  $('demo-settings').hidden = mode !== 'demo';
  if (mode !== 'demo') $('withB').checked = true;
  $('demo-text').textContent = $('withB').checked
    ? 'Simulated drafts and fixes. Run again without B to compare the same draft.'
    : 'Baseline only. The separate external checks still run and cannot trigger a repair.';
  $('editor').hidden = mode !== 'inspect';
  refreshLive(false);
  $('draft').value = state.drafts.get(task.key) ?? task.draft;
  $('draft').readOnly = false;
  validateDraft();
  $('resumeDraft').hidden = $('draftMessage').hidden = true;
  $('restore').hidden = false;
  $('run').innerHTML = runLabel();
  if (reset) {
    state.current = null;
    state.saved = false;
    state.events = [];
    $('results').hidden = true;
    $('warning').hidden = true;
    idleSource();
    $('elapsed').textContent = '';
    $('activity').textContent = 'Ready to run ' + task.signature;
    $('empty').textContent = 'Run the selected contract to see test evidence and code.';
    renderFlow();
    errorBanner('');
    if (mode === 'case') show(state.examples.transfer, true);
  }
}
function needsSetup() {
  return $('mode').value === 'live' && !state.health.live_available && $('strict').checked;
}
function refreshLive(saved = state.saved) {
  const live = $('mode').value === 'live';
  const configured = state.health.live_available;
  const setup = needsSetup();
  $('run').classList.toggle('setup-action', setup);
  $('mode').classList.toggle('unconfigured', live && !configured);
  $('live-text').textContent =
    (saved && live ? 'Saved result. ' : '') +
    (configured
      ? state.health.local_model
        ? 'Run crew makes a new request to the configured local model.'
        : 'Run crew makes a new request to the configured provider. Charges may apply.'
      : setup
        ? 'No model configured. Set one up before making a new request or open an offline example.'
        : 'No model configured. This run will use a labeled Demo fallback. No new request goes to a model.');
}
function liveSetup() {
  modal(
    'Live setup',
    '<div class="prose"><h3>Connect a model</h3><p>No model is configured. Opening this guide makes no request and leaves your results intact.</p>' +
      '<ol><li>Save any work you want to keep before restarting the server.</li>' +
      '<li>Open <code>docs/LIVE.md</code> in the project folder. For local use, start a compatible server, then set <code>AGENTCREW_LOCAL</code>, <code>AGENTCREW_API_BASE</code> and <code>AGENTCREW_MODEL</code> as shown there. Keep credentials out of this page.</li>' +
      '<li>Restart <code>python start_agentcrew.py</code> in that environment. Select <b>New run · Live</b> and keep strict mode on.</li></ol>' +
      '<h3>Stay offline</h3><p>Recheck the recorded model work or explore simulated drafts for the selected task.</p><div class="setup-actions">' +
      (state.examples.transfer
        ? '<button class="primary" id="setupCase">Open saved check-in run</button>'
        : '') +
      '<button class="quiet" id="setupDemo">Switch to Demo</button></div></div>',
  );
  if ($('setupCase'))
    $('setupCase').onclick = () => {
      $('dialog').close();
      reopen(state.examples.transfer, true);
      $('run').focus();
    };
  $('setupDemo').onclick = () => {
    $('dialog').close();
    $('mode').value = 'demo';
    updateForm();
    $('run').focus();
  };
}
function runLabel() {
  if (needsSetup()) return icon('book') + 'Live setup';
  const mode = $('mode').value;
  if (mode === 'live' && !state.health.live_available) return icon('play') + 'Run fallback';
  if (mode === 'demo' && !$('withB').checked) return icon('play') + 'Run without B';
  return icon('play') + ({ inspect: 'Check draft', case: 'Recheck locally' }[mode] || 'Run crew');
}
$('task').onchange = $('mode').onchange = () => {
  $('withB').checked = true;
  if ($('mode').value === 'live') $('strict').checked = true;
  updateForm();
};
$('withB').onchange = () => updateForm();
$('strict').onchange = () => {
  refreshLive();
  if (!state.current) idleSource();
  $('run').innerHTML = runLabel();
};
$('draft').oninput = () => {
  state.drafts.set(state.selected.key, $('draft').value);
  if (state.current) updateForm();
  else validateDraft();
};
$('resumeDraft').onclick = () => {
  updateForm();
  $('draft').focus();
};
$('restore').onclick = () => {
  const replace = () => {
    state.drafts.delete(state.selected.key);
    draftFiles.reset();
    updateForm();
    $('draft').focus();
  };
  if ($('draft').value === state.selected.draft || !$('draft').value.trim()) return replace();
  modal(
    'Replace your draft?',
    '<div class="prose"><p>Loading the sample replaces your current ' +
      esc(state.selected.signature) +
      ' draft in this tab.</p>' +
      '<div class="row"><button class="primary" id="keepDraft">Keep editing</button>' +
      '<button class="quiet" id="replaceDraft">Replace with sample</button></div></div>',
  );
  $('keepDraft').onclick = () => {
    $('dialog').close();
    $('draft').focus();
  };
  $('replaceDraft').onclick = () => {
    $('dialog').close();
    replace();
  };
};
function controls(busy) {
  state.busy = busy;
  ['run', 'mode', 'task', 'draft', 'restore', 'resumeDraft', 'strict', 'withB', 'draftOpen'].forEach(
    (id) => ($(id).disabled = busy),
  );
  if (!busy && state.health?.strict) $('strict').disabled = true;
  $('run').innerHTML = busy ? icon('wait', 'spin') + 'Running' : runLabel();
}
function requestOverlap(r) {
  const draft = r?.calls.find((call) => call.stage === 'draft');
  const probes = r?.calls.find((call) => call.stage === 'edges');
  if (!draft || !probes) return 0;
  return Math.max(
    0,
    Math.min(draft.end_ms, probes.end_ms) - Math.max(draft.start_ms, probes.start_ms),
  );
}
function routeSummary(r) {
  if (r?.track === 'transfer') return 'Solo draft + B → tests';
  if (r?.track === 'solo') return 'Solo → self-checks';
  if ($('mode').value === 'inspect') return 'Your draft → local checks';
  if ($('mode').value === 'demo')
    return $('withB').checked ? 'Demo · A + B → tests' : 'Demo · B off → baseline';
  const overlap = requestOverlap(r);
  if (overlap) return 'A ∥ B · ' + time(overlap) + ' overlap';
  return r ? 'Recorded role activity' : 'Plan → coders → checks';
}
function renderFlow() {
  const r = state.current;
  $('nodes').innerHTML = roles
    .map(([name, pic, job]) => {
      const items = state.events.filter((e) => e.agent === name);
      let status = items.filter((e) => e.state).at(-1)?.state || 'idle';
      if (!state.busy && status === 'running') status = 'failed';
      if (r?.track === 'solo' && ['Planner', 'Coder-A', 'Coder-B', 'Reviewer'].includes(name))
        status = 'skipped';
      const mark = { idle: 'dot', running: 'wait', done: 'pass', failed: 'fail', skipped: 'dot' }[
        status
      ];
      let subtitle = status === 'skipped' ? 'Skipped' : status === 'running' ? 'Working…' : job;
      if (r?.track === 'transfer')
        subtitle =
          {
            Planner: 'Paired runs',
            'Coder-A': 'Draft & repair',
            'Coder-B': 'Saved probes',
            Reviewer: 'Key mismatch',
          }[name] || subtitle;
      return (
        '<button class="agent ' +
        status +
        '" data-role="' +
        name +
        '" aria-label="' +
        name +
        ' · ' +
        status +
        '">' +
        icon(pic, 'glyph') +
        '<span><b>' +
        name +
        '</b><small>' +
        subtitle +
        '</small></span>' +
        (status === 'idle' ? '' : icon(mark, 'state')) +
        '</button>'
      );
    })
    .join('');
  el('[data-role]').forEach((b) => (b.onclick = () => timeline(b.dataset.role)));
  const count =
    r?.fix_rounds ?? state.events.filter((e) => e.kind === 'fix' && e.state === 'running').length;
  $('mobileRoute').textContent = routeSummary(r);
  $('loop').hidden = !count;
  $('returnWire').style.display = count ? '' : 'none';
  $('loop').innerHTML = icon('fix') + count + ' repair' + (count === 1 ? '' : 's');
}
function timeline(name) {
  const events = state.events.filter((e) => !name || e.agent === name);
  modal(
    name ? name + ' · activity' : 'Run timeline',
    events
      .map(
        (e) =>
          '<div class="event"><span class="mono">' +
          time(e.elapsed_ms) +
          '</span><div><b>' +
          esc(e.agent) +
          '</b><span class="subtle">' +
          esc(sources[e.source] || e.kind) +
          '</span><p>' +
          esc(e.message) +
          '</p>' +
          (e.detail ? block(e.detail) : '') +
          '</div></div>',
      )
      .join('') || '<p class="tip">No recorded events for this role yet.</p>',
  );
}
$('timeline').onclick = () => timeline();
function showEvent(e) {
  state.events.push(e);
  renderFlow();
  if (e.kind === 'fallback') sourceNote('Live requested · fallback triggered', true);
  $('elapsed').textContent = time(e.elapsed_ms);
  $('activity').innerHTML =
    icon('activity', 'good') + '<b>' + esc(e.agent) + '</b> ' + esc(e.message);
}
async function run(initial = false) {
  if (state.busy || !state.health) return;
  if (!initial && $('mode').value === 'case') return recheckCase();
  if (!initial && needsSetup()) return liveSetup();
  if (!initial && $('mode').value === 'inspect' && !validateDraft(true)) return;
  errorBanner('');
  state.events = [];
  state.current = null;
  state.saved = false;
  $('empty').textContent = 'Checking ' + state.selected.signature + ' …';
  $('results').hidden = true;
  $('warning').hidden = true;
  $('elapsed').textContent = '';
  const mode = initial ? 'demo' : $('mode').value;
  sourceNote(mode === 'live' ? 'Live requested' : modes[mode]);
  $('activity').textContent = 'Preparing checks…';
  controls(true);
  renderFlow();
  const params = { task: state.selected.key, mode, strict: mode === 'live' && $('strict').checked };
  if (mode === 'demo') params.with_b = $('withB').checked;
  if (mode === 'live') refreshLive();
  if (mode === 'inspect') params.draft = $('draft').value;
  const abort = new AbortController();
  const timer = setTimeout(() => abort.abort(), 260000);
  const started = performance.now();
  const ticker = setInterval(() => {
    if (!state.current) $('elapsed').textContent = time(Math.floor(performance.now() - started));
  }, 250);
  try {
    const res = await fetch('/api/stream', {
      method: 'POST',
      signal: abort.signal,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(params),
    });
    if (!res.ok) throw new Error((await res.json()).error || 'Request rejected.');
    const rd = res.body.getReader(),
      dec = new TextDecoder();
    let tail = '',
      record;
    while (true) {
      const { value, done } = await rd.read();
      if (done) break;
      const lines = (tail + dec.decode(value, { stream: true })).split('\n');
      tail = lines.pop();
      for (const line of lines) {
        if (!line.trim()) continue;
        const e = JSON.parse(line);
        if (e.error) throw new Error(e.error);
        if (e.result) {
          record = e.result;
          // Keep the exact server JSON for downloads, including Python float literals.
          rawRecords.set(record, line.slice(line.indexOf(':') + 1, line.lastIndexOf('}')).trim());
        } else if (!e.heartbeat) showEvent(e);
      }
    }
    if (!record) throw new Error('The local connection closed without a final report.');
    state.runs.unshift({
      sequence: ++runSequence,
      data: record,
      at: new Date().toLocaleTimeString(),
      initial,
      draft: params.draft,
    });
    if (state.runs.length > 20) state.runs.pop();
    $('count').textContent = state.runs.length;
    show(record, false);
    if (state.page === 'history') showHistory();
  } catch (e) {
    $('empty').textContent = 'No complete result. Check the local server and retry.';
    errorBanner(e.name === 'AbortError' ? 'Run timed out. The result was not accepted.' : e.message);
    $('activity').textContent = 'Run interrupted.';
  } finally {
    controls(false);
    clearTimeout(timer);
    clearInterval(ticker);
    renderFlow();
  }
}
$('run').onclick = () => run();
async function recheckCase() {
  controls(true);
  errorBanner('');
  const caption = $('caseCaption');
  const started = performance.now();
  $('run').innerHTML = icon('wait', 'spin') + 'Rechecking';
  $('graph').setAttribute('aria-busy', 'true');
  const source = $('source-note').textContent;
  sourceNote('Local recheck in progress · one request');
  caption.textContent =
    'Checking both repair paths offline. The roles and timeline show the saved run.';
  try {
    const result = await api('/api/transfer', {
      method: 'POST',
      headers: { 'X-AgentCrew': 'verify' },
    });
    const a = result.revisions[0],
      b = result.revisions.at(-1);
    const control = result.without_diagnosis;
    if (
      !result.matched_inputs ||
      !result.conditions_checked ||
      !result.reproduced ||
      !control?.reproduced
    )
      throw new Error('Recheck did not complete.');
    caption.textContent =
      'Reproduced here · ' +
      a.passed +
      '/' +
      a.count +
      ' → ' +
      b.passed +
      '/' +
      b.count +
      '. External checks with diagnosis ' +
      result.validation.final.passed +
      '/' +
      result.validation.final.count +
      ', without ' +
      control.validation.final.passed +
      '/' +
      control.validation.final.count +
      '. Both labels verified. No model calls.';
    // Keep this result in the case banner so it cannot cover the evidence tabs.
    state.runs.unshift({
      sequence: ++runSequence,
      data: state.current,
      at: new Date().toLocaleTimeString(),
      recheck: true,
      duration: Math.round(performance.now() - started),
    });
    if (state.runs.length > 20) state.runs.pop();
    $('count').textContent = state.runs.length;
    if (state.page === 'history') showHistory();
  } catch (e) {
    caption.textContent = 'Saved record only. The local recheck failed.';
    errorBanner(e.message);
  } finally {
    $('graph').removeAttribute('aria-busy');
    sourceNote(source);
    controls(false);
  }
}
function controlDetail(c, t) {
  const miss = c.validation.final.rows.find((x) => x.status === 'fail');
  return (
    '<div class="prose"><h3>Same model and failing input</h3><p>We withheld the reviewer’s line-level diagnosis. The second patch passed the combined checks, then missed an external case.</p>' +
    block(c.versions.at(-1).diff) +
    (miss
      ? '<h3>External miss</h3>' +
        block(miss.expr + '\nExpected  ' + expect(miss) + '\nObserved  ' + miss.actual)
      : '') +
    '<h3>With the diagnosis</h3>' +
    block(t.versions.at(-1).diff) +
    '<p>One run per condition. We developed the review rule after seeing this failure. These follow-ups are excluded from the original study.</p></div>'
  );
}
function transferPanel(t, c) {
  return (
    '<section class="panel study paired"><div class="row"><h2>' +
    icon('scan') +
    'What did the reviewer change?</h2><span class="spacer"></span><span class="chip good">Saved Qwen runs</span></div>' +
    '<p>All six self-checks passed on the solo draft. Three were repeats. Adding only the paired Coder-B probes caught one failure. We compared two repair paths on that same draft.</p>' +
    '<div class="tablewrap"><table><thead><tr><th>Repair feedback</th><th>Calls</th><th>Combined checks</th><th>External</th><th>Outcome</th></tr></thead><tbody>' +
    [c, t]
      .map(
        (r, i) =>
          '<tr><td>' +
          (i ? 'Failure + Reviewer diagnosis' : 'Failure only') +
          '</td><td>' +
          r.calls.length +
          '</td><td>' +
          r.versions.at(-1).suite.passed +
          '/' +
          r.generated_tests.length +
          '</td><td>' +
          r.validation.final.passed +
          '/' +
          r.validation.final.count +
          '</td><td>' +
          statusChip(r) +
          '</td></tr>',
      )
      .join('') +
    '</tbody></table></div>' +
    '<p class="subtle">Follow-up on one known miss, outside the study below. The reviewer rule was added after observing the failure. Each repair had up to two calls.</p>' +
    '<div class="row"><button class="primary" id="seeTransfer">Inspect the repair ' +
    icon('arrow') +
    '</button>' +
    '<button class="quiet" id="seeControl">Why 9/9 still missed</button><button class="text" id="downloadControl">' +
    icon('download') +
    'Control .json</button></div></section>'
  );
}
$('caseStory').onclick = () => {
  const t = state.examples.transfer;
  const failure = t.versions[0].suite.rows.find((x) => x.status === 'fail');
  const hint = t.events.find((x) => x.agent === 'Reviewer' && x.message.includes('diagnosis'));
  modal(
    'One guest, two check-ins',
    '<div class="prose"><h3>1 · The solo model missed a duplicate</h3>' +
      '<p>Its six checks used three distinct inputs. The code stored folded IDs, then looked up the original spellings.</p>' +
      '<h3>2 · Coder-B tried the reverse order</h3>' +
      block(failure.expr + '\nExpected  ' + expect(failure) + '\nObserved  ' + failure.actual) +
      '<p>The same draft and self-checks were preserved. Only B’s three independently generated inputs were added. The paired Tester also found a duplicate in a separate comparison.</p>' +
      '<h3>3 · The reviewer located the mismatch</h3>' +
      block(hint?.detail || '') +
      '<p>Coder-A changed one line. All nine checks passed, along with three external checks. The fix was generated by a local model. This page can rerun the checks offline.</p>' +
      '<button class="quiet" id="toControl">Compare with no diagnosis ' +
      icon('arrow') +
      '</button></div>',
  );
  $('toControl').onclick = () => {
    $('dialog').close();
    location.hash = 'experiments';
  };
};
function sourceNote(label, fallback = false) {
  $('source-note').textContent = label;
  $('source-note').classList.toggle('fallback', fallback);
}
function idleSource() {
  const mode = $('mode').value;
  if (mode !== 'live' || state.health.live_available) return sourceNote(modes[mode]);
  if (needsSetup()) return sourceNote('Live · setup required');
  sourceNote('Live · Demo fallback selected', true);
}
function runSource(r, history = false) {
  if (r.mode === 'stopped' && r.fallback_occurred) return 'Live stopped after fallback';
  if (r.mode !== 'demo') return modes[r.mode];
  const label = r.fallback_occurred ? 'Live → Demo fallback' : 'Demo';
  if (history) return label + (r.coder_b_enabled ? ' · with B' : ' · without B');
  return r.fallback_occurred ? label : modes.demo;
}
function show(r, saved) {
  state.current = r;
  state.saved = saved;
  state.events = r.events;
  $('empty').textContent = '';
  $('results').hidden = false;
  sourceNote((saved ? 'Saved run · ' : '') + runSource(r), r.fallback_occurred);
  refreshLive(saved);
  if (r.track === 'transfer')
    $('caseCaption').textContent =
      'Solo passed 6/6. Adding B’s tests exposed a duplicate on the same draft. Recheck the saved Qwen run offline.';
  $('elapsed').textContent = (saved ? 'Recorded · ' : '') + time(r.elapsed_ms);
  const warnings = [r.error, ...r.fallback_reasons.map((x) => 'FALLBACK · ' + x)].filter(Boolean);
  $('warning').hidden = !warnings.length;
  $('warning').textContent = warnings.join('  /  ');
  $('activity').innerHTML =
    (r.status === 'passed' ? icon('pass', 'good') : icon('fail', 'bad')) +
    '<b>' +
    esc(
      {
        passed: 'Run complete',
        missed: 'External checks failed',
        failed: 'Checks failed',
        error: 'Run stopped',
      }[r.status],
    ) +
    '</b>' +
    '<span>' +
    esc(
      r.mode === 'demo'
        ? (r.coder_b_enabled ? 'With Coder-B' : 'Without Coder-B') +
            ' · Prewritten drafts and fixes · Real Python tests'
        : r.mode === 'inspect'
          ? 'Your code · Local checks only'
          : r.mode === 'transfer'
            ? 'Recorded · ' + r.model + ' · ' + r.calls.length + ' repair call · No fallback'
            : (r.model ? r.model + ' · ' : '') +
              r.calls.length +
              (r.calls.length === 1 ? ' model call' : ' model calls') +
              (r.mode === 'mixed' ? ' · Includes Demo steps' : ''),
    ) +
    '</span>' +
    '<button class="text" id="provenance">Sources ' +
    icon('arrow') +
    '</button>';
  $('provenance').onclick = provenance;
  $('exportTests').hidden = !r.validation.final;
  renderFlow();
  verdict();
  state.tab = r.versions.length > 1 ? 'patch' : r.versions.length ? 'solution' : 'trace';
  view(state.tab);
  $('runtime').textContent =
    (r.versions.at(-1)?.suite.engine || 'No finished suite') +
    '  /  ' +
    r.events.length +
    ' events  /  ' +
    time(r.elapsed_ms);
}
function provenance() {
  const r = state.current;
  const overlap = requestOverlap(r);
  modal(
    'Run sources',
    '<div class="prose"><p>' +
      esc(runSource(r)) +
      (state.saved ? ' · saved recording' : '') +
      '</p>' +
      (r.fallback_occurred
        ? '<h3 class="warn">Why Demo was used</h3>' + block(r.fallback_reasons.join('\n'))
        : '') +
      '<h3>Source by stage</h3>' +
      block(
        Object.entries(r.sources)
          .map(([k, v]) => k + ' → ' + (sources[v] || v))
          .join('\n'),
      ) +
      (r.model
        ? '<h3>Model calls</h3>' +
          block(
            [
              r.model + ' @ ' + r.endpoint,
              ...r.calls.map(
                (c) =>
                  c.stage +
                  '  ' +
                  time(c.end_ms - c.start_ms) +
                  '  ' +
                  (c.completion_tokens ?? '—') +
                  ' generated tokens' +
                  (c.prompt_sha256 ? '\n    Prompt SHA-256 ' + c.prompt_sha256 : '') +
                  (typeof c.diagnosis_in_prompt === 'boolean'
                    ? '\n    Static diagnosis ' + (c.diagnosis_in_prompt ? 'included' : 'absent')
                    : ''),
              ),
            ].join('\n'),
          )
        : '') +
      (overlap > 0
        ? '<p>Coder-A and Coder-B had requests in flight together for <b>' +
          time(overlap) +
          '</b>.</p>'
        : '') +
      '<h3>Revision fingerprints</h3>' +
      block(r.versions.map((v, i) => 'v' + (i + 1) + '  ' + v.sha256).join('\n')) +
      '<p>SHA-256 identifies source text. Completed runs can be checked offline. This does not authenticate the model.</p></div>',
  );
}
// Emphasize the changed span only for an unambiguous one-line replacement.
// Compare code points, then use UTF-16 offsets to decorate the original tokens.
function changeSpan(line, other) {
  const a = Array.from(line),
    b = Array.from(other);
  let start = 0,
    sameEnd = 0;
  const shorter = Math.min(a.length, b.length);
  while (start < shorter && a[start] === b[start]) start++;
  while (start + sameEnd < shorter && a.at(-1 - sameEnd) === b.at(-1 - sameEnd)) sameEnd++;
  if (start + sameEnd === a.length || start + sameEnd === 0) return null;
  return [a.slice(0, start).join('').length, a.slice(0, a.length - sameEnd).join('').length];
}
function paint(s, change) {
  const tokens =
    /(#[^\n]*|"""[^"]*"""|'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|\b(?:def|return|if|not|for|in|or|and|else|elif|from|while|import|raise|continue|break|True|False|None|is)\b|\b(?:int|bool|str|set|list|dict|range|len|ValueError|TypeError|\d+)\b|\b\w+(?=\())/g;
  let offset = 0;
  return s
    .split(tokens)
    .map((w, i) => {
      let text = esc(w);
      if (change && w.length && offset < change[1] && offset + w.length > change[0]) {
        const lo = Math.max(0, change[0] - offset),
          hi = change[1] - offset;
        text = esc(w.slice(0, lo)) + '<mark>' + esc(w.slice(lo, hi)) + '</mark>' + esc(w.slice(hi));
      }
      offset += w.length;
      if (i === 0) text = text.replace(/^[ \t]+/, '<span class="indent">$&</span>');
      if (i % 2 === 0) return text;
      const tag =
        w[0] === '#'
          ? 'u'
          : /^['"\d]/.test(w)
            ? 's'
            : /^(def|return|if|not|for|in|or|and|else|elif|from|while|import|raise|continue|break|True|False|None|is)$/.test(
                  w,
                )
              ? 'ins'
              : 'b';
      return '<' + tag + '>' + text + '</' + tag + '>';
    })
    .join('');
}
function lines(code, patch) {
  let left = 0,
    right = 0,
    add = 0,
    del = 0;
  const src = patch ? code.split('\n').slice(2) : code.trimEnd().split('\n');
  const html = src
    .map((line, i) => {
      if (patch) {
        const hunk = line.match(/^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/);
        if (hunk) {
          const split = left || right;
          left = Number(hunk[1]) - 1;
          right = Number(hunk[2]) - 1;
          return split ? '<div class="line"><em>…</em></div>' : '';
        }
        if (!['+', '-', ' '].includes(line[0])) return '';
      }
      const kind = patch ? line[0] : ' ';
      const codeLine = patch ? line.slice(1) : line;
      let change;
      if (kind === '-' || kind === '+') {
        const start = kind === '-' ? i : i - 1;
        if (
          src[start]?.startsWith('-') &&
          src[start + 1]?.startsWith('+') &&
          !src[start - 1]?.startsWith('-') &&
          !src[start + 2]?.startsWith('+')
        ) {
          change = changeSpan(codeLine, src[kind === '-' ? start + 1 : start].slice(1));
        }
      }
      if (kind !== '+') left++;
      else add++;
      if (kind !== '-') right++;
      else del++;
      return (
        '<div class="line ' +
        (kind === '+' ? 'add' : kind === '-' ? 'del' : '') +
        '">' +
        (patch ? '<em>' + (kind === '+' ? '' : left) + '</em>' : '') +
        '<em>' +
        (kind === '-' ? '' : right) +
        '</em>' +
        '<span>' +
        kind +
        '</span><div>' +
        paint(codeLine, change) +
        '</div></div>'
      );
    })
    .join('');
  return { html: '<div class="codewrap"><div class="code">' + html + '</div></div>', add, del };
}
function view(tab) {
  const r = state.current;
  if (!r) return;
  state.tab = tab;
  const last = r.versions.at(-1);
  let tabs = [['trace', 'Trace', 'list']];
  if (last) {
    tabs.unshift(['solution', 'Code', 'code'], ['checks', 'Checks', 'flask']);
    if (r.versions.length > 1) tabs.unshift(['patch', 'Changes', 'diff']);
    if (state.tab === 'patch' && r.versions.length === 1) state.tab = 'solution';
  }
  const restoreTabFocus = $('tabs').contains(document.activeElement);
  $('tabs').innerHTML = tabs
    .map(
      ([k, label, ico]) =>
        '<button data-tab="' +
        k +
        '" aria-pressed="' +
        (k === tab) +
        '" class="' +
        (k === tab ? 'active' : '') +
        '">' +
        icon(ico) +
        label +
        (k === 'checks' ? '<small>' + r.generated_tests.length + '</small>' : '') +
        '</button>',
    )
    .join('');
  el('[data-tab]').forEach((b) => (b.onclick = () => view(b.dataset.tab)));
  if (restoreTabFocus)
    $('tabs').querySelector('[aria-pressed="true"]').focus({ preventScroll: true });
  if (tab === 'trace') {
    state.shown = r.events
      .map((e) => e.seq + ' ' + e.agent + ' ' + e.message + '\n' + e.detail)
      .join('\n');
    $('content').innerHTML =
      '<div class="traceList">' +
      r.events
        .map(
          (e) =>
            '<details><summary><span class="subtle mono">' +
            time(e.elapsed_ms) +
            '</span><b>' +
            esc(e.agent) +
            '</b><span class="spacer">' +
            esc(e.message) +
            '</span>' +
            icon('down') +
            '</summary>' +
            (e.detail ? block(e.detail) : '<p>' + esc(e.message) + '</p>') +
            '</details>',
        )
        .join('') +
      '</div>';
  } else if (tab === 'checks') {
    const sections = r.versions.map((v, i) => ['Revision ' + (i + 1), v.suite]);
    if (r.validation.final) sections.push(['External · final', r.validation.final]);
    state.shown = JSON.stringify(sections, null, 2);
    $('content').innerHTML =
      '<div class="testrows">' +
      sections
        .reverse()
        .map(
          ([title, suite]) =>
            '<div class="fileBar">' +
            esc(title) +
            '<span class="spacer"></span><b class="' +
            (suite.ok ? 'good' : 'bad') +
            '">' +
            suite.passed +
            ' / ' +
            suite.count +
            '</b></div>' +
            suite.rows.map(testDetail).join(''),
        )
        .join('') +
      '</div>';
  } else if (last) {
    const patch = tab === 'patch';
    state.shown = patch ? last.diff : last.code;
    const rendered = lines(state.shown, patch);
    $('content').innerHTML =
      '<div class="fileBar">' +
      icon('file') +
      esc(r.key) +
      '.py <span class="spacer"></span>' +
      (patch
        ? 'v1 → v' +
          r.versions.length +
          ' <b class="good">+' +
          rendered.add +
          '</b><b class="bad">−' +
          rendered.del +
          '</b>'
        : 'v' + r.versions.length + ' · ' + esc(sources[last.source] || last.source)) +
      '</div>' +
      (patch && !last.diff
        ? '<div class="study">The candidate is identical to the draft.</div>'
        : rendered.html);
  }
}
function testDetail(t) {
  const pass = t.status === 'pass';
  return (
    '<details><summary>' +
    icon(pass ? 'pass' : 'fail', pass ? 'good' : 'bad') +
    '<span class="sr-only">' +
    (pass ? 'Passed' : 'Failed') +
    '</span><code>' +
    esc(t.expr) +
    '</code><span class="spacer"></span>' +
    icon('down') +
    '</summary>' +
    '<p>' +
    esc(t.origin) +
    (t.source_finding ? ' · ' + esc(t.source_finding) : '') +
    '</p>' +
    block('Expected  ' + expect(t) + '\nObserved  ' + observed(t, expect(t))) +
    '</details>'
  );
}
function bars(suite, label) {
  return (
    '<div class="chk"><div class="row">' +
    esc(label) +
    '<span class="spacer"></span><b class="mono ' +
    (suite.ok ? 'good' : 'bad') +
    '">' +
    suite.passed +
    '/' +
    suite.count +
    '</b></div><div class="checkbars">' +
    suite.rows.map((t) => '<span class="' + t.status + '"></span>').join('') +
    '</div></div>'
  );
}
function metric(n, of, label, line) {
  return (
    '<div class="stat"><strong class="' +
    (line || '') +
    '">' +
    esc(n) +
    (of ? '<small> / ' + of + '</small>' : '') +
    '</strong><span>' +
    esc(label) +
    '</span></div>'
  );
}
function demoComparison(record) {
  // Pair real completed fixture runs in this tab. Do not infer a score for the other arm.
  const valid = (r) =>
    r.mode === 'demo' &&
    r.requested_mode === 'demo' &&
    !r.fallback_occurred &&
    r.key === record.key &&
    r.validation.final &&
    r.versions[0]?.sha256;
  if (!valid(record)) return '';
  const inputs = (r) =>
    JSON.stringify(
      r.generated_tests
        .filter((t) => !t.origin.startsWith('coder-b:'))
        .map((t) => [t.expr, t.expected_repr, t.raises]),
    );
  const other = state.runs.find(
    ({ data }) =>
      valid(data) &&
      data.coder_b_enabled !== record.coder_b_enabled &&
      data.versions[0].sha256 === record.versions[0].sha256 &&
      inputs(data) === inputs(record),
  )?.data;
  const action = record.coder_b_enabled ? 'Run without B' : 'Run with B';
  if (!other)
    return (
      '<button class="text" id="flipDemo">' + action + ' on this draft ' + icon('arrow') + '</button>'
    );
  const rows = record.coder_b_enabled ? [other, record] : [record, other];
  const fraction = (suite) => suite.passed + '/' + suite.count;
  return (
    '<section class="demo-proof"><h3>Same draft · two Demo runs</h3><p>Matched source and baseline in this tab</p>' +
    '<table><thead><tr><th>Probes</th><th>Draft</th><th>Repairs</th><th>External</th></tr></thead><tbody>' +
    rows
      .map(
        (r) =>
          '<tr><td>' +
          (r.coder_b_enabled ? 'With B' : 'No B') +
          '</td><td>' +
          fraction(r.versions[0].suite) +
          '</td><td>' +
          r.fix_rounds +
          '</td><td class="' +
          (r.validation.final.ok ? 'good' : 'warn') +
          '">' +
          fraction(r.validation.final) +
          '</td></tr>',
      )
      .join('') +
    '</tbody></table><p>Draft tests can trigger repairs. External checks score the final code.</p></section>'
  );
}
function verdict() {
  const r = state.current,
    c = r.comparison,
    v = r.validation;
  const begin = r.versions[0]?.suite,
    end = r.versions.at(-1)?.suite;
  let html =
    '<div class="row"><h2>Verification</h2><span class="spacer"></span>' + statusChip(r) + '</div>';
  if (r.status === 'error' || !begin || !v.final) {
    const modelIssue =
      r.requested_mode === 'live' &&
      (r.calls?.some((c) => !c.response) ||
        !state.health.live_available ||
        /forbids fallback|model configured|budget exceeded/.test(r.error));
    $('verdict').innerHTML =
      html +
      '<p class="tip">' +
      esc(r.error || 'No full suite available.') +
      '</p>' +
      (modelIssue
        ? '<p class="tip">Check your endpoint and model settings in docs/LIVE.md. Save fields before restarting.</p>' +
          (state.examples.transfer
            ? '<button id="savedInstead" class="quiet">Open saved check-in run</button>'
            : '')
        : '<button id="help" class="quiet">Check supported syntax</button>');
    if ($('savedInstead')) $('savedInstead').onclick = () => reopen(state.examples.transfer, true);
    if ($('help')) $('help').onclick = guide;
    return;
  }
  html +=
    '<div class="stats">' +
    metric(begin.passed, begin.count, 'Draft tests', begin.ok ? 'good' : 'bad') +
    metric(
      end.passed,
      end.count,
      r.versions.length > 1 ? 'Final tests' : 'Same revision',
      end.ok ? 'good' : 'bad',
    ) +
    metric(v.final.passed, v.final.count, 'External', v.final.ok ? 'good' : 'bad') +
    '</div>' +
    demoComparison(r);
  if (r.coder_b_enabled) {
    html +=
      '<div class="row"><h3>Coder-B findings</h3><span class="spacer"></span><button class="text" id="compare">With / without B ' +
      icon('arrow') +
      '</button></div>' +
      '<p class="tip">' +
      c.baseline_passed +
      '/' +
      c.baseline_total +
      (r.track === 'transfer'
        ? ' self-checks passed (' +
          new Set(r.generated_tests.filter((t) => t.origin === 'solo').map((t) => t.expr)).size +
          ' unique). '
        : ' baseline tests passed. ') +
      (c.extra_failures
        ? c.extra_failures +
          ' new failure' +
          (c.extra_failures !== 1 ? 's' : '') +
          ' on the same draft.'
        : 'No additional failures on this draft.') +
      '</p>';
    const ranked = r.contributions
      .slice()
      .sort((a, b) => Number(a.before === 'pass') - Number(b.before === 'pass'));
    for (const t of ranked) {
      const status = t.resolved
        ? 'Fixed'
        : t.after === 'fail'
          ? 'Open'
          : t.unique
            ? 'Passed'
            : 'Overlap';
      html +=
        '<button class="finding" data-probe="' +
        esc(t.name) +
        '"><span class="row"><span class="mono">' +
        esc(t.origin.slice(8)) +
        '</span><span class="spacer"></span><span class="tiny ' +
        (t.after === 'fail' ? 'bad' : t.resolved ? 'good' : 'subtle') +
        '">' +
        icon(t.after === 'fail' ? 'fail' : t.resolved ? 'check' : 'pass') +
        status +
        '</span></span><p>' +
        esc(t.finding) +
        '</p></button>';
    }
  } else {
    html += '<h3>Independent checks</h3>' + bars(v.draft, 'Draft') + bars(v.final, 'Final');
  }
  html +=
    '<p class="tip" id="extraStatus" hidden></p>' +
    '<button class="quiet challenge" id="challenge">' +
    icon('terminal') +
    'Try a new input' +
    icon('arrow') +
    '</button>';
  $('verdict').innerHTML = html;
  if ($('flipDemo'))
    $('flipDemo').onclick = () => {
      if (state.busy || $('mode').value !== 'demo') return;
      $('withB').checked = !r.coder_b_enabled;
      updateForm();
      $('run').focus();
      run();
    };
  $('challenge').onclick = challenge;
  extraStatus(r);
  el('[data-probe]').forEach((b) => (b.onclick = () => probe(b.dataset.probe)));
  if ($('compare')) $('compare').onclick = showCoderBComparison;
}
// Keep the last follow-up per in-memory record. Never edit the original score.
const followups = new WeakMap();
const extraMisses = new WeakMap();
function extraStatus(r) {
  const note = $('extraStatus');
  if (!note || state.current !== r) return;
  const data = followups.get(r)?.data;
  const missed = extraMisses.has(r);
  note.hidden = !data && !missed;
  note.className = 'tip ' + (missed ? 'warn' : 'good');
  note.textContent = missed
    ? 'An extra input failed on this revision. Reopen to inspect the last miss. Original score unchanged.'
    : data
      ? 'Extra input · final passed. Separate from the recorded score. Reopen to save.'
      : '';
}
function challenge() {
  const r = state.current;
  const samples = {
    clean_checkins: [[' z9 ', 'Z9', '007', '7', ' '], 'A JSON array of up to 24 short ID strings.'],
    is_palindrome: ['Was it a car or a cat I saw?', 'A string up to 180 characters.'],
    word_count: ['Wait    wait\tGO', 'A string up to 180 characters.'],
    fibonacci: [false, 'An integer from −100 to 100, or a non-integer to check validation.'],
    fizzbuzz: [15, 'An integer from −100 to 100.'],
    is_prime: [-3, 'An integer from −100 to 400.'],
    factorial: [-4, 'An integer from −100 to 100.'],
  };
  const [sample, hint] = samples[r.key];
  modal(
    'Try a new input',
    '<div class="prose"><h3>' +
      esc(r.signature) +
      '</h3><p>' +
      hint +
      ' Edit the JSON value to challenge the saved code. No model call. This does not change the original score.</p>' +
      '<textarea id="arg" aria-label="JSON argument" data-max-kib="16" spellcheck="false"></textarea>' +
      '<div class="row"><button class="primary" id="try">' +
      icon('play') +
      'Run check</button><button class="text" id="sampleArg">Reset example</button></div>' +
      '<button class="text warn" id="lastMiss" hidden>Show last failed input</button>' +
      '<section id="trial" aria-live="polite"></section></div>',
  );
  const field = $('arg'),
    result = $('trial'),
    button = $('try'),
    reset = $('sampleArg'),
    lastMiss = $('lastMiss');
  const previous = followups.get(r);
  field.value = previous?.raw ?? JSON.stringify(sample);
  const trials = r.versions.length > 1 ? [r.versions[0].code, r.final_code] : [r.final_code];
  const display = (data) => {
    result.innerHTML =
      '<p class="save-cue">Scroll down to save this check.</p><h3>Contract expects</h3>' +
      block(data.expr + '\n→ ' + data.expected) +
      data.rows
        .map(
          (row, i) =>
            '<h3 class="' +
            (row.status === 'pass' ? 'good' : 'bad') +
            '">' +
            (trials.length === 1 ? 'Function' : i === 0 ? 'Draft' : 'Final') +
            ' · ' +
            row.status +
            '</h3>' +
            block(observed(row, data.expected)),
        )
        .join('') +
      '<div class="followup"><button class="quiet" id="saveCheck">' +
      icon('download') +
      'Save this check</button><p>One extra test for <code>' +
      esc(r.key) +
      '.py</code> · final revision <code>' +
      esc(data.final_sha256.slice(0, 12)) +
      '</code>. It includes your input. Review both files before running in ordinary Python.</p>' +
      '<p>The recorded score and original test file stay unchanged.</p></div>';
    result.querySelector('#saveCheck').onclick = () =>
      download('test_' + r.key + '_extra.py', data.test_source);
  };
  const syncMiss = () => {
    lastMiss.hidden = !extraMisses.has(r) || extraMisses.get(r) === followups.get(r);
  };
  lastMiss.onclick = () => {
    const miss = extraMisses.get(r);
    if (!miss) return;
    followups.set(r, miss);
    field.value = miss.raw;
    display(miss.data);
    syncMiss();
    field.focus();
  };
  if (previous?.data) display(previous.data);
  syncMiss();
  field.oninput = () => {
    followups.set(r, { raw: field.value });
    syncMiss();
    extraStatus(r);
    result.textContent = '';
  };
  reset.onclick = () => {
    field.value = JSON.stringify(sample);
    field.oninput();
  };
  button.onclick = async () => {
    const issue = sizeIssue(field);
    if (issue) {
      result.textContent = issue;
      return;
    }
    const ticket = { raw: field.value };
    followups.set(r, ticket);
    extraStatus(r);
    button.disabled = true;
    field.disabled = true;
    reset.disabled = lastMiss.disabled = true;
    result.textContent = 'Running the saved function locally…';
    try {
      // Check syntax without round-tripping 1.0 through JavaScript's Number type.
      JSON.parse(field.value);
      const data = await api('/api/challenge', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body:
          '{"key":' +
          JSON.stringify(r.key) +
          ',"input":' +
          field.value +
          ',"revisions":' +
          JSON.stringify(trials) +
          '}',
      });
      if (followups.get(r) === ticket) {
        ticket.data = data;
        if (data.rows.at(-1).status !== 'pass') extraMisses.set(r, ticket);
        extraStatus(r);
        if (state.page === 'history') showHistory();
      }
      display(data);
    } catch (e) {
      result.textContent =
        e instanceof SyntaxError ? 'Enter valid JSON, using double quotes for strings.' : e.message;
    } finally {
      button.disabled = false;
      field.disabled = false;
      reset.disabled = lastMiss.disabled = false;
      syncMiss();
    }
  };
}
function showCoderBComparison() {
  const r = state.current,
    c = r.comparison,
    rows = r.versions[0].suite.rows;
  const base = rows.filter((t) => !t.origin.startsWith('coder-b:'));
  modal(
    'The same draft, with and without B',
    '<div class="prose">' +
      '<p>One frozen implementation. First count the baseline alone, then include the independent probes. No second model call.</p>' +
      bars(
        {
          rows: base,
          count: base.length,
          passed: c.baseline_passed,
          ok: c.baseline_passed === base.length,
        },
        'Baseline alone',
      ) +
      bars(r.versions[0].suite, 'Baseline + Coder-B') +
      (r.track === 'transfer'
        ? '<p>On this same draft the paired Tester also caught a duplicate. The two sources are compared separately in Experiments.</p>'
        : '') +
      '<h3>External checks after the run</h3><p>Three fixed checks were held out of the repair loop. They can overlap with model suggestions.</p>' +
      bars(r.validation.draft, 'Draft') +
      bars(r.validation.final, 'Final') +
      r.validation.final.rows.map(testDetail).join('') +
      '<p>This measures coverage on one draft. The solo-programmer comparison is a separate experiment.</p>' +
      '<button class="quiet" id="openStudies">View experiments ' +
      icon('arrow') +
      '</button></div>',
  );
  $('openStudies').onclick = () => {
    $('dialog').close();
    location.hash = 'experiments';
  };
}
function probe(name) {
  const r = state.current,
    rows = r.versions.map((v) => v.suite.rows.find((t) => t.name === name)),
    t = rows[0];
  modal(
    'Finding · ' + t.origin.slice(8),
    '<div class="prose"><h3>Coder-B hypothesis</h3><p>' +
      esc(t.source_finding) +
      '</p><h3>Contract check</h3>' +
      block(t.expr + '\nExpected  ' + expect(t)) +
      '<h3>Observed output</h3>' +
      rows
        .map(
          (row, i) =>
            '<div class="row"><b class="' +
            (row.status === 'pass' ? 'good' : 'bad') +
            '">v' +
            (i + 1) +
            ' · ' +
            row.status +
            '</b><span class="subtle">' +
            esc(sources[r.versions[i].source]) +
            '</span></div>' +
            block(observed(row, expect(t))),
        )
        .join('<br>') +
      '<h3>Test ID</h3>' +
      block(t.name) +
      '<p>Coder-B suggests a risk. The task contract sets the expected result even if the model’s explanation is wrong.</p></div>',
  );
}
$('copy').onclick = async () => {
  try {
    await navigator.clipboard.writeText(state.shown);
    toast('Copied to clipboard');
  } catch {
    modal('Select and copy', block(state.shown));
  }
};
$('download').onclick = () => {
  const r = state.current;
  download(
    r.key + { solution: '.py', trace: '.txt', patch: '.diff', checks: '.json' }[state.tab],
    state.shown,
  );
};
$('exportTests').onclick = () => {
  const r = state.current;
  modal(
    'Export regression tests',
    '<div class="prose"><p>Get a Python unittest file with ' +
      r.generated_tests.length +
      ' generated and ' +
      r.validation.final.count +
      ' external checks. Save it beside a reviewed <code>' +
      esc(r.key) +
      '.py</code>.</p>' +
      block('python test_' + r.key + '.py') +
      '<p>Running this test file will import your module using ordinary Python, outside the bounded evaluator. Review the implementation first. Only run code you trust.</p>' +
      '<button class="primary" id="confirmExport">' +
      icon('download') +
      'Download tests</button><p role="alert" id="exportAlert"></p></div>',
  );
  $('confirmExport').onclick = async () => {
    const btn = $('confirmExport'),
      alert = $('exportAlert');
    btn.disabled = true;
    try {
      const cases = r.generated_tests.map(({ expr, origin }) => ({ expr, origin }));
      const module = await api('/api/export-tests', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ key: r.key, cases }),
      });
      download('test_' + r.key + '.py', module.text);
      if (btn.isConnected) $('dialog').close();
    } catch (e) {
      alert.textContent = e.message;
    } finally {
      btn.disabled = false;
    }
  };
};
$('exportMd').onclick = () => {
  const notice = state.saved
    ? '> **Saved run.** The report below describes the original session. Viewing, rechecking or exporting this record makes no new model requests.\n\n'
    : '';
  download(
    'agentcrew-' + state.current.key + '.md',
    notice +
      (extraMisses.has(state.current)
        ? '> **Follow-up failed.** A separate input failed on the final revision in this tab. The original score below is unchanged. The extra input is omitted for privacy.\n\n'
        : '') +
      state.current.report_markdown,
    'text/markdown',
  );
};
$('exportJson').onclick = () => saveJSON(state.current);
function reopen(r, saved, draft) {
  if (state.busy) {
    toast('Finish the active run first.');
    return;
  }
  $('task').value = r.key;
  $('mode').value =
    r.track === 'transfer'
      ? 'case'
      : r.mode === 'inspect'
        ? 'inspect'
        : r.requested_mode === 'live' && state.health.allow_live
          ? 'live'
          : 'demo';
  $('withB').checked = r.mode !== 'demo' || r.coder_b_enabled;
  if ($('mode').value === 'live') $('strict').checked = true;
  updateForm(false);
  if (r.mode === 'inspect') {
    const old = draft ?? r.versions[0]?.code ?? '';
    if (state.drafts.has(r.key) && state.drafts.get(r.key) !== old) {
      $('draft').readOnly = true;
      $('resumeDraft').hidden = $('draftMessage').hidden = false;
      $('restore').hidden = true;
    }
    $('draft').value = old;
    validateDraft();
  }
  errorBanner('');
  show(r, saved);
  location.hash = 'workbench';
}
let runSequence = 0;
function showHistory() {
  $('history').innerHTML =
    '<div class="page-heading"><div><h1>Run history</h1><p>Up to 20 Workbench results in this tab. Reopen brief results in Patch lab. Download evidence before closing this tab.</p></div>' +
    '<a class="primary" href="#workbench">Workbench ' +
    icon('arrow') +
    '</a></div>' +
    (state.runs.length
      ? '<section class="panel tablewrap"><table><thead><tr><th>Run</th><th>Task</th><th>Source</th><th>Checks</th><th>Verdict</th><th>Time spent</th><th></th></tr></thead><tbody>' +
        state.runs
          .map(
            ({ data: r, at, initial, recheck, duration, sequence }, i) =>
              '<tr><td data-label="Run">#' +
              sequence +
              ' · ' +
              esc(at) +
              '</td><td data-label="Task">' +
              esc(r.spec_title) +
              (initial ? ' · sample' : recheck ? ' · recheck' : '') +
              (r.versions[0]?.sha256
                ? '<small class="run-id mono">Draft ' +
                  esc(r.versions[0].sha256.slice(0, 10)) +
                  '</small>'
                : '') +
              '</td>' +
              '<td data-label="Source"' +
              (r.fallback_occurred ? ' class="fallback"' : '') +
              '>' +
              esc(recheck ? 'Offline recheck' : runSource(r, true)) +
              '</td><td data-label="Checks">' +
              r.generated_tests.length +
              '</td><td data-label="Verdict">' +
              statusChip(r) +
              (extraMisses.has(r) ? '<small class="extra-miss">Extra check failed</small>' : '') +
              '</td><td data-label="Time spent">' +
              time(duration ?? r.elapsed_ms) +
              '</td>' +
              '<td><button class="text" aria-label="Inspect run ' +
              sequence +
              ' · ' +
              esc(r.spec_title) +
              ' · ' +
              esc(at) +
              ' · ' +
              esc(labels[r.status]) +
              ' · ' +
              esc(recheck ? 'Offline recheck' : runSource(r, true)) +
              (extraMisses.has(r) ? ' · Extra check failed' : '') +
              '" data-run="' +
              i +
              '">Inspect ' +
              icon('arrow') +
              '</button></td></tr>',
          )
          .join('') +
        '</tbody></table></section>'
      : '<p class="tip">Your first result will appear here.</p>');
  el('[data-run]').forEach((b) => {
    const entry = state.runs[Number(b.dataset.run)];
    b.onclick = () => reopen(entry.data, true, entry.draft);
  });
}
const pct = (attempt, n) => (attempt.final == null ? 'Incomplete' : attempt.final + '/' + n);
function studyPanel(study, live) {
  if (!study) return '';
  const a = live ? 'solo' : 'without_b',
    left = live ? 'Solo programmer' : 'Without B',
    right = live ? 'Crew' : 'With B';
  const labels = live
    ? ['Distinct inputs', 'Output tokens', 'Calls', 'Repairs', 'Time']
    : ['Suite sizes', 'Repairs', 'External gain'];
  const ts = study.rows,
    n = ts.reduce((v, t) => v + t.validation_count, 0);
  const total = (k) =>
    ts.every((t) => t[k].final != null)
      ? ts.reduce((v, t) => v + t[k].final, 0) + '/' + n
      : 'Incomplete';
  return (
    '<section class="panel study"><div class="row"><h2>' +
    icon(live ? 'chart' : 'layers') +
    (live ? 'Solo vs. crew' : 'Remove Coder-B') +
    '</h2><span class="spacer"></span><span class="chip ' +
    (live ? 'good' : 'warn') +
    '">' +
    (live ? 'Recorded model study' : 'Demo · simulated') +
    '</span></div>' +
    '<p>' +
    (live
      ? 'One ' +
        esc(study.model) +
        ' run per task and condition. The solo programmer sees its own code and can invent edge cases. Coder-B proposes inputs without seeing the draft. The Reviewer uses static rules.'
      : 'Same bundled draft and baseline. Only the independent probes change. Patches are prewritten and selected when a test fails.') +
    '</p>' +
    '<div class="tablewrap"><table><thead><tr><th>Task</th><th>' +
    left +
    '</th><th>' +
    right +
    '</th>' +
    labels.map((l) => '<th>' + l + '</th>').join('') +
    '</tr></thead><tbody>' +
    ts
      .map((t) => {
        const x = t[a],
          y = t.crew;
        return (
          '<tr><td>' +
          esc(t.title) +
          '</td><td>' +
          pct(x, t.validation_count) +
          '</td><td>' +
          pct(y, t.validation_count) +
          '</td>' +
          (live
            ? '<td>' +
              x.unique +
              ' / ' +
              y.unique +
              '</td><td>' +
              x.tokens +
              ' / ' +
              y.tokens +
              '</td>'
            : '') +
          '<td>' +
          (live ? x.calls + ' / ' + y.calls : x.checks + ' / ' + y.checks) +
          '</td><td>' +
          x.repairs +
          ' / ' +
          y.repairs +
          '</td><td>' +
          (live ? time(x.elapsed_ms) + ' / ' + time(y.elapsed_ms) : '+' + (y.final - x.final)) +
          '</td></tr>'
        );
      })
      .join('') +
    '<tr><td>External checks</td><td><b>' +
    total(a) +
    '</b></td><td class="good"><b>' +
    total('crew') +
    '</b></td><td colspan="' +
    (live ? 5 : 3) +
    '"></td></tr></tbody></table></div>' +
    '<p class="subtle">Scores use three fixed external checks per task after the final revision. Paired metrics show ' +
    left +
    ' / ' +
    right +
    '. ' +
    (live
      ? 'Each side gets at most six calls, 640 output tokens per call and two repair attempts. No fallback. Both sides ran six checks, including repeats. These three pairs are illustrative.'
      : 'This measures the effect of B in a controlled simulation.') +
    '</p>' +
    '<button class="text" data-study="' +
    (live ? 'study' : 'ablation') +
    '">' +
    icon('download') +
    'Download measurements</button></section>'
  );
}
function crossoverPanel(data) {
  if (!data) return '';
  const score = (d) =>
    '<td class="' + (d.passed !== d.count ? 'warn' : '') + '">' + d.passed + '/' + d.count + '</td>';
  return (
    '<section class="panel study"><div class="row"><h2>' +
    icon('scan') +
    'Which checks caught the bug?</h2><span class="spacer"></span><span class="chip">Same solo draft</span></div>' +
    '<p>We ran three input sets separately on each unchanged solo draft. The paired Tester also caught the duplicate guest. Only Coder-B tried a boolean on Fibonacci.</p>' +
    '<div class="tablewrap"><table><thead><tr><th>Solo draft</th><th>Self-checks</th><th>Paired Tester</th><th>Coder-B</th><th>First failing B input</th></tr></thead><tbody>' +
    data.rows
      .map(
        (r) =>
          '<tr><td>' +
          esc(r.title) +
          '</td>' +
          score(r.solo) +
          score(r.tester) +
          score(r.edges) +
          '<td><code>' +
          esc(r.edges.failures[0]?.expr ?? 'None') +
          '</code></td></tr>',
      )
      .join('') +
    '</tbody></table></div><p class="subtle">The input sets were generated for the original study. Scores here are checks passed. No repair was requested in this replay.</p>' +
    '<div class="row"><button class="quiet" id="rerunCross">Recheck these inputs</button>' +
    '<button class="text" data-study="crossover">' +
    icon('download') +
    'Crossover .json</button><span role="status" id="crossResult"></span></div></section>'
  );
}
async function examples() {
  const names = [
    'ablation',
    'study',
    'live',
    'first-pass',
    'transfer',
    'control',
    'crossover',
    'replication',
    'two-way',
    'matched',
  ];
  await Promise.all(
    names.map(async (k) => {
      if (state.examples[k]) return;
      try {
        state.examples[k] = await api('/api/examples/' + k);
      } catch {
        state.examples[k] = null;
      }
    }),
  );
}
function liveExample(record, first) {
  if (!record)
    return '<p class="notice">Saved model example unavailable. Restore the original files.</p>';
  const initial = record.versions[0].suite,
    end = record.versions.at(-1).suite;
  return `<div class="saved-comparison"><h3>${first ? 'First draft passed' : 'One repair in the video'}</h3>
    <p>${record.calls.length} calls · ${time(record.elapsed_ms)} · ${record.fix_rounds} repair${record.fix_rounds === 1 ? '' : 's'} · ${record.fallback_occurred ? 'Includes substitutions' : 'No fallback'}</p>
    <p class="mono">${initial.passed}/${initial.count}${first ? '' : ' → ' + end.passed + '/' + end.count} generated · ${record.validation.final.passed}/${record.validation.final.count} external</p>
    <div class="row"><button id="${first ? 'openFirst' : 'openSample'}" class="quiet">Inspect run ${icon('arrow')}</button>
    <button id="${first ? 'recheckFirst' : 'recheck'}" class="text">Recheck locally</button></div>
    <p role="status" id="${first ? 'firstRechecked' : 'rechecked'}"></p></div>`;
}
function bindLive(record, first) {
  if (!record) return;
  $(first ? 'openFirst' : 'openSample').onclick = () => reopen(record, true);
  const b = $(first ? 'recheckFirst' : 'recheck'),
    msg = $(first ? 'firstRechecked' : 'rechecked');
  b.onclick = async () => {
    b.disabled = true;
    msg.className = '';
    msg.textContent = 'Re-executing saved functions…';
    try {
      const r = await api(first ? '/api/first-pass' : '/api/recheck', {
        method: 'POST',
        headers: { 'X-AgentCrew': 'verify' },
      });
      if (!r.reproduced || r.revisions.length !== record.versions.length)
        throw new Error('Verification incomplete.');
      msg.textContent =
        'Reproduced ' +
        r.revisions.length +
        ' revision' +
        (first ? '' : 's') +
        ' and both three-case external suites.';
      msg.className = 'good';
    } catch (e) {
      msg.textContent = e.message;
      msg.className = 'bad';
    } finally {
      b.disabled = false;
    }
  };
}
async function experiments() {
  $('experiments').innerHTML = '<div class="page-heading"><h1>Experiments</h1></div>';
  await examples();
  const { live, ablation, study, transfer, control } = state.examples;
  $('experiments').innerHTML =
    '<div class="page-heading"><div><h1>Experiments</h1><p>Explore saved results or recheck them locally. No model calls.</p></div><select id="jumpStudy" aria-label="Jump to an experiment"><option value="">Jump to an experiment</option></select></div>' +
    (transfer && control ? transferPanel(transfer, control) : '') +
    matchedPanel(state.examples.matched) +
    `<section class="panel study"><h2>${icon('terminal')}Two recorded Live runs · Event check-ins</h2>
      <p>The same local Qwen model and contract produced different first drafts. Both runs used strict mode. Rechecking these results makes no model call.</p>
      <div class="pair-grid">${liveExample(live, false)}${liveExample(state.examples['first-pass'], true)}</div></section>` +
    replicationPanel(state.examples.replication, state.examples['two-way']) +
    crossoverPanel(state.examples.crossover) +
    studyPanel(study, true) +
    studyPanel(ablation, false) +
    (!study && !ablation
      ? '<div class="notice">No experiment records found. Run the comparison from the CLI.</div>'
      : '') +
    '<div class="panel study"><h2>Repeat the experiment</h2><p>Run the offline ablation first. The Live study requires a configured model and may incur provider costs.</p>' +
    block(
      'python -m agentcrew.matched\npython -m agentcrew.poststudy --full\npython -m agentcrew --compare\npython -m agentcrew --compare --mode live',
    ) +
    '</div>';
  const jump = $('jumpStudy');
  const destinations = [
    ['With and without a hint', '.paired h2'],
    ['Recorded Live runs', '#experiments .saved-comparison'],
    ['21 matched pairs', '#pairedStudy h2'],
    ['Inspect one pair', '#pairedStudy .replay-box h3'],
    ['Compare input sources', '#rerunCross'],
    ['Three-task study', '#experiments [data-study="study"]'],
    ['Remove Coder-B in Demo', '#experiments [data-study="ablation"]'],
    ['Same draft, equal slots', '#matchedStudy h2'],
  ];
  const targets = [];
  for (const [label, selector] of destinations) {
    const target = document.querySelector(selector);
    const heading = target?.matches('h3') ? target : target?.closest('.study')?.querySelector('h2');
    if (!heading) continue;
    jump.add(new Option(label, String(targets.length)));
    targets.push(heading);
  }
  jump.onchange = () => {
    if (!jump.value) return;
    const heading = targets[Number(jump.value)];
    jump.value = '';
    heading.tabIndex = -1;
    heading.focus({ preventScroll: true });
    heading.scrollIntoView({ block: 'start' });
  };
  // Keep the real column headers and derive compact row labels from the same text.
  el('#experiments table').forEach((table) => {
    const headers = Array.from(table.tHead.rows[0].cells);
    headers.forEach((th) => (th.scope = 'col'));
    for (const row of table.tBodies[0].rows) {
      for (const cell of row.cells) cell.dataset.label = headers[cell.cellIndex].textContent;
    }
  });
  if ($('rerunPair')) bindReplication();
  if ($('matchedPick')) bindMatched();
  if ($('rerunCross'))
    $('rerunCross').onclick = async () => {
      const btn = $('rerunCross'),
        out = $('crossResult');
      btn.disabled = true;
      out.textContent = 'Rechecking the six saved runs and all three drafts…';
      try {
        await api('/api/crossover', { method: 'POST', headers: { 'X-AgentCrew': 'verify' } });
        out.textContent = 'Reproduced all nine cells locally.';
        out.className = 'good';
      } catch (e) {
        out.textContent = e.message;
        out.className = 'bad';
      } finally {
        btn.disabled = false;
      }
    };
  if ($('seeTransfer')) {
    $('seeTransfer').onclick = () => reopen(transfer, true);
    $('seeControl').onclick = () =>
      modal('Same draft, no diagnosis', controlDetail(control, transfer));
    $('downloadControl').onclick = () =>
      download('transfer-control.json', JSON.stringify(control, null, 2), 'application/json');
  }
  bindLive(live, false);
  bindLive(state.examples['first-pass'], true);
  el('[data-study]').forEach(
    (b) =>
      (b.onclick = () =>
        download(
          b.dataset.study + '.json',
          JSON.stringify(state.examples[b.dataset.study], null, 2),
          'application/json',
        )),
  );
}
async function boot() {
  try {
    state.health = await api('/api/health');
    const cfg = state.health;
    $('task').innerHTML = cfg.tasks
      .map((t) => '<option value="' + esc(t.key) + '">' + esc(t.title) + '</option>')
      .join('');
    $('mode').querySelector('[value="live"]').disabled = !cfg.allow_live;
    try {
      state.examples.transfer = await api('/api/examples/transfer');
    } catch {
      state.examples.transfer = null;
    }
    $('mode').value = cfg.show_case && state.examples.transfer ? 'case' : cfg.default_mode;
    $('system').textContent =
      cfg.local_model && cfg.allow_live
        ? 'Local model configured'
        : cfg.live_available && cfg.allow_live
          ? 'Model configured'
          : 'Local workspace';
    $('strict').checked = true;
    updateForm();
    controls(false);
    navigate();
    if ($('mode').value === 'demo' && state.page === 'workbench') await run(true);
  } catch (e) {
    errorBanner('Cannot start the workbench. ' + e.message);
  }
}
window.addEventListener('keydown', (e) => {
  if (
    (e.metaKey || e.ctrlKey) &&
    e.key === 'Enter' &&
    state.page === 'workbench' &&
    !$('dialog').open
  ) {
    e.preventDefault();
    run();
  }
});
boot();
