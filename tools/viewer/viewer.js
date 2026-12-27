'use strict';

const byId = (id) => document.getElementById(id);
const { case: recorded, study, matched } = JSON.parse(byId('records').textContent);
function tag(type, text, cls = '') {
  const el = document.createElement(type);
  el.textContent = text;
  el.className = cls;
  return el;
}
function selected(selector, key, current) {
  document
    .querySelectorAll(selector)
    .forEach((button) =>
      button.setAttribute('aria-pressed', String(button.dataset[key] === current)),
    );
}
function score(rows) {
  return rows.filter((row) => row.status === 'pass').length + '/' + rows.length;
}
function fact(label, text, cls = '') {
  const el = tag('div', '', 'fact ' + cls);
  el.append(tag('span', label), tag('code', text));
  return el;
}
const base = recorded.rows.filter((row) => row.origin === 'solo');
const failure = recorded.rows.find(
  (row) => row.status === 'fail' && row.origin.startsWith('coder-b:'),
);
const { hint, control } = recorded.paths;
byId('soloScore').textContent = score(base);
byId('plusScore').textContent = score(recorded.rows);
byId('hintScore').textContent = hint.passed + '/' + recorded.rows.length;
byId('controlScore').textContent = score(control.external) + ' ext.';
byId('trace').textContent =
  'Recorded on ' +
  recorded.model +
  '. Only the three B inputs were added here. In a separate comparison the paired Tester also caught a duplicate.';

function chooseStage(key) {
  selected('[data-stage]', 'stage', key);
  const revision = recorded.paths[key];
  const detail = byId('detail');
  const title = byId('title');
  const why = byId('why');
  detail.replaceChildren();
  byId('caseSource').open = false;
  byId('ident').textContent = 'Base draft · ' + recorded.hash.slice(0, 10);
  byId('program').textContent = revision?.code ?? recorded.draft;
  byId('sourceLabel').textContent = revision
    ? 'View the saved repair'
    : 'View the original Python draft';
  if (key === 'solo') {
    title.textContent = 'Six passes. Three distinct inputs.';
    why.textContent =
      'Solo tried uppercase first. The second batch repeated those tests in order. Each row below represents two checks.';
    for (const expr of new Set(base.map((r) => r.expr))) {
      const count = base.filter((t) => t.expr === expr).length;
      detail.append(fact(count + ' × pass', expr, 'ok'));
    }
  } else if (key === 'plus') {
    title.textContent = 'The order exposed the bug.';
    why.textContent =
      'Coder-B proposed lowercase first, then uppercase, without seeing this draft. One of the three added checks failed.';
    detail.append(
      fact('Input', failure.expr),
      fact('Observed', failure.actual, 'miss'),
      fact('Expected', failure.expected_repr, 'ok'),
    );
    detail.append(tag('p', failure.origin + ' · ' + failure.source_finding, 'tiny'));
  } else if (key === 'hint') {
    title.textContent = 'One line aligned both keys.';
    why.textContent = recorded.hint;
    const before = hint.diff.split('\n').find((line) => line.startsWith('- '));
    const after = hint.diff.split('\n').find((line) => line.startsWith('+ '));
    detail.append(
      fact('Draft', before.slice(1).trim(), 'miss'),
      fact('Repair', after.slice(1).trim(), 'ok'),
    );
    detail.append(
      tag(
        'p',
        hint.repairs +
          ' repair · ' +
          hint.passed +
          '/' +
          recorded.rows.length +
          ' combined · ' +
          score(hint.external) +
          ' external. We wrote this static review rule after seeing the miss.',
        'tiny',
      ),
    );
  } else {
    const miss = control.external.find((r) => r.status === 'fail');
    title.textContent = 'Nine passes still missed Unicode.';
    why.textContent =
      'Without the line-level hint, the model used lower() instead of casefold(). The two spellings stayed separate.';
    detail.append(
      fact('External', miss.expr),
      fact('Observed', miss.actual, 'miss'),
      fact('Expected', miss.expected_repr, 'ok'),
    );
    detail.append(
      tag(
        'p',
        control.repairs +
          ' repairs · ' +
          control.passed +
          '/' +
          recorded.rows.length +
          ' combined · ' +
          score(control.external) +
          ' external. One recorded run per condition.',
        'tiny',
      ),
    );
  }
}
document
  .querySelectorAll('[data-stage]')
  .forEach((button) => (button.onclick = () => chooseStage(button.dataset.stage)));
chooseStage('plus');

const selector = byId('pair');
const authors = { solo: 'Solo', crew: 'Crew' };
const sources = { solo: 'Solo', tester: 'Tester', coder_b: 'Coder-B' };
let arm = 'solo';
study.pairs.forEach((p, i) => selector.add(new Option(p.task + ' · ' + p.seed, String(i))));
function chooseDraft(next) {
  arm = next;
  const pair = study.pairs[Number(selector.value)];
  const draft = pair[arm];
  selected('[data-arm]', 'arm', arm);
  const groups = byId('groups');
  groups.replaceChildren();
  byId('draftSource').open = false;
  byId('draftCode').textContent = draft.code;
  byId('draftName').textContent =
    'View the ' + authors[arm] + ' draft · ' + draft.sha256.slice(0, 10);
  const found = Object.entries(sources)
    .filter(([key]) => draft.batches[key].failures.length)
    .map(([, label]) => label);
  const message = found.length
    ? 'Failures detected by ' + found.join(', ') + '.'
    : 'All nine checks passed.';
  byId('selection').textContent =
    pair.task + ' · seed ' + pair.seed + ' · ' + authors[arm] + ' draft. ' + message;
  for (const [key, name] of Object.entries(sources)) {
    const batch = draft.batches[key];
    const group = tag('div', '', 'batch');
    const top = tag('div', '', 'batch-head');
    top.append(
      tag('b', name),
      tag('strong', batch.passed + '/' + batch.inputs.length, batch.failures.length ? 'bad' : 'good'),
    );
    group.append(top);
    for (const input of batch.inputs) {
      const miss = batch.failures.find((f) => f.expression === input);
      const row = tag('div', '', 'check' + (miss ? ' failed' : ''));
      row.append(tag('span', miss ? 'FAIL' : 'PASS'), tag('code', input));
      if (miss)
        row.append(tag('small', 'Observed ' + miss.observed + ' · Expected ' + miss.expected));
      group.append(row);
    }
    groups.append(group);
  }
  byId('context').textContent =
    pair.task === 'is_prime' && pair.seed === 59
      ? 'Zero and one were follow-up checks. The original crew external miss involved −7. The prompt left negative inputs unspecified.'
      : pair.task === 'fibonacci'
        ? 'The contract excludes Boolean inputs. The three Solo drafts used the same logic. Only error-message punctuation varied across seeds.'
        : 'Each source contributes three inputs. The Solo group uses its first batch. These scores leave the original experiment unchanged.';
  byId('showPrime').setAttribute(
    'aria-pressed',
    String(arm === 'crew' && pair.task === 'is_prime' && pair.seed === 59),
  );
  byId('showBool').setAttribute(
    'aria-pressed',
    String(arm === 'solo' && pair.task === 'fibonacci' && pair.seed === 17),
  );
}
function jumpTo(task, seed, author) {
  selector.value = String(study.pairs.findIndex((p) => p.task === task && p.seed === seed));
  chooseDraft(author);
}
document
  .querySelectorAll('[data-arm]')
  .forEach((button) => (button.onclick = () => chooseDraft(button.dataset.arm)));
selector.onchange = () => chooseDraft(arm);
byId('showBool').onclick = () => jumpTo('fibonacci', 17, 'solo');
byId('showPrime').onclick = () => jumpTo('is_prime', 59, 'crew');
jumpTo('fibonacci', 17, 'solo');

byId('repeatCount').textContent =
  'Solo saw its previous checks and was asked for new ones. Its second batch repeated the first in ' +
  study.repeated +
  ' of ' +
  study.pairs.length +
  ' runs. That is an observation about this model and prompt.';
for (const [key, name] of Object.entries(authors)) {
  const data = study.totals[key];
  const row = tag('tr', '');
  const label = tag('th', name);
  label.scope = 'row';
  const available = study.pairs.length * 3;
  row.append(
    label,
    tag('td', data.draft + '/' + available),
    tag('td', data.final + '/' + available),
    tag('td', '+' + (data.final - data.draft), 'good'),
  );
  byId('scores').append(row);
}

// A new pair of requests on each frozen Solo draft. The historical pair viewer stays separate.
const { pairs, totals, diagnosis } = matched;
const { visible, blind } = totals;
const available = pairs.length * 3;
const opportunities = pairs.filter((pair) => pair.first.every((t) => t.passed)).length;
const noNewCatches = !visible.added && !blind.added;
byId('matchResult').textContent = noNewCatches
  ? 'No additional drafts failed.'
  : 'New catches with code (' + visible.added + ') and without (' + blind.added + ')';
byId('matchTally').textContent =
  'Of ' +
  pairs.length +
  ' drafts, ' +
  opportunities +
  ' passed the first three checks. ' +
  (noNewCatches
    ? 'Both groups received three more slots per draft.'
    : 'Of those, ' +
      totals.visible_only +
      ' failed only with code visible, ' +
      totals.blind_only +
      ' only with code hidden and ' +
      totals.both +
      ' in both groups.');
byId('matchScope').textContent =
  'The drafts contained ' +
  totals.distinct_drafts +
  ' distinct versions of the code. These results cover one model and seven tasks. They cannot rank whole teams.';
byId('matchPolicy').textContent =
  'A failure in six checks allowed one patch with code and no hint. External scores started at ' +
  totals.draft_external +
  '/' +
  available +
  '. Across both groups, ' +
  totals.overlap +
  ' of the ' +
  available +
  ' external inputs also appeared in generated checks.';
function tableRow(label, values) {
  const row = tag('tr', '');
  const heading = tag('th', label);
  heading.scope = 'row';
  row.append(heading, ...values.map((value) => tag('td', value)));
  return row;
}
function missedValue(test) {
  return tag('small', 'Observed ' + test.actual + ' · Expected ' + test.expected, 'observed');
}
for (const [label, show] of [
  ['New catches', (d) => d.added + '/' + pairs.length],
  ['Repeated inputs', (d) => (d.slots ? d.repeats + '/' + d.slots : '—')],
  ['Invalid batches', (d) => d.invalid],
  ['Patch attempts', (d) => d.repairs],
  ['Rejected patches', (d) => d.rejected],
  ['Final external', (d) => d.external + '/' + available],
])
  byId('matchTotals').append(tableRow(label, [visible, blind].map(show)));

const matchPair = byId('matchPair');
pairs.forEach((p, i) => matchPair.add(new Option(p.task + ' · ' + p.seed, String(i))));
function groupInputs(key, name, tests, result) {
  const box = tag('div', '', 'match-group');
  box.dataset.group = key;
  const head = tag('div', '', 'batch-head');
  const passed = tests.filter((t) => t.passed).length;
  const failed = passed !== tests.length;
  head.append(
    tag('b', name),
    tag(
      'strong',
      result?.invalid ? 'Invalid' : passed + '/' + tests.length,
      failed || result?.invalid ? 'bad' : 'good',
    ),
  );
  box.append(head);
  for (const test of tests) {
    const row = tag(
      'div',
      '',
      'check' + (test.passed ? '' : ' failed') + (test.repeat ? ' repeat' : ''),
    );
    row.append(tag('span', test.passed ? 'Pass' : 'Fail'), tag('code', test.expr));
    if (test.repeat) row.append(tag('small', 'Repeat', 'repeat-label'));
    if (!test.passed) row.append(missedValue(test));
    box.append(row);
  }
  if (result?.invalid) box.append(tag('p', 'No usable batch. No retry or new catch.', 'tiny'));
  if (result) {
    const status = {
      none: 'No patch',
      accepted:
        result.final_sha256 === pairs[Number(matchPair.value)].draft_sha256
          ? 'Patch unchanged'
          : 'After patch',
      rejected: 'Patch rejected, draft retained',
    };
    box.append(
      tag(
        'p',
        status[result.repair] +
          (result.passed === null ? '' : ' · ' + result.passed + '/6') +
          ' · ' +
          result.external +
          '/3 external',
        'match-status',
      ),
    );
    for (const miss of result.external_misses) {
      const detail = tag('div', '', 'match-status');
      detail.append(tag('b', 'External miss'), tag('p', miss.expr), missedValue(miss));
      box.append(detail);
    }
  }
  return box;
}
function chooseMatch() {
  const p = pairs[Number(matchPair.value)];
  const code = study.pairs.find(
    (row) => row.seed === p.seed && row.task === p.task && row.solo.sha256 === p.draft_sha256,
  )?.solo.code;
  const message = matchVerdict(p);
  byId('matchOutcome').textContent = p.task + ' · seed ' + p.seed + '. ' + message;
  byId('matchInputs').replaceChildren(
    groupInputs('first', 'Shared first three', p.first),
    groupInputs('visible', 'Saw draft', p.visible.tests, p.visible),
    groupInputs('blind', 'Blind', p.blind.tests, p.blind),
  );
  byId('matchSource').open = false;
  byId('matchName').textContent =
    'View the Solo draft · ' + p.draft_sha256.slice(0, 10) + ' · ' + p.draft_external + '/3 external';
  byId('matchDraft').textContent = code ?? 'Matching source unavailable.';
  selected('[data-match]', 'match', matchPair.value);
}
function matchVerdict(p) {
  if (p.first.some((t) => !t.passed)) return 'The first three already exposed a failure.';
  if (p.visible.invalid || p.blind.invalid) return 'At least one batch was invalid.';
  if (p.visible.added && p.blind.added) return 'Both exposed a missed failure.';
  if (p.visible.added) return 'Only the tester who saw the draft found a failure.';
  if (p.blind.added) return 'Only the blind tester found a failure.';
  return 'Neither tester exposed a failure.';
}
function shortcut(label, index) {
  if (index < 0 || byId('matchPicks').querySelector('[data-match="' + index + '"]')) return;
  const button = tag('button', label);
  button.dataset.match = String(index);
  button.onclick = () => {
    matchPair.value = String(index);
    chooseMatch();
  };
  byId('matchPicks').append(button);
}
const firstDifference = pairs.findIndex((p) => p.visible.added !== p.blind.added);
shortcut('Different catches', firstDifference);
shortcut(
  'Repeated inputs',
  pairs.findIndex((p) => [...p.visible.tests, ...p.blind.tests].some((t) => t.repeat)),
);
shortcut(
  'First batch fails',
  pairs.findIndex((p) => p.first.some((t) => !t.passed)),
);
shortcut(
  'External miss',
  pairs.findIndex((p) =>
    [p.visible, p.blind].some((result) => result.passed === 6 && result.external < 3),
  ),
);
if (firstDifference !== -1) matchPair.value = String(firstDifference);
matchPair.onchange = chooseMatch;
chooseMatch();

byId('matchReason').textContent =
  'The ' +
  diagnosis.length +
  ' eligible drafts all handled check-ins. Each triggered the static rule and failed at least one of nine checks, three each from Solo, Tester and Coder-B.';
for (const p of diagnosis) {
  const pairScore = (d) =>
    d.passed + '/9 · ' + d.external + '/3' + (d.repair === 'rejected' ? '*' : '');
  byId('matchHint').tBodies[0].append(
    tableRow(p.seed, [
      pairScore({ passed: p.draft_passed, external: p.draft_external }),
      pairScore(p.plain),
      pairScore(p.hint),
    ]),
  );
  const example = tag('div', '', 'match-group');
  example.append(tag('b', 'Seed ' + p.seed + ' · ' + p.draft_sha256.slice(0, 10), 'batch-head'));
  for (const item of p.failures) {
    const row = tag('div', '', 'check failed');
    row.append(tag('span', 'Fail'), tag('code', item.expr), missedValue(item));
    example.append(row);
  }
  example.append(tag('p', p.advice.join(' '), 'match-status'));
  byId('matchAdvice').append(example);
}
const rejected = diagnosis.some((p) => p.plain.repair === 'rejected' || p.hint.repair === 'rejected');
byId('matchNote').textContent =
  (rejected ? '* A rejected patch retained the draft. ' : '') +
  'We wrote the rule after seeing the check-in bug. These seeds revisit the same defect.';

byId('matchCostLabel').textContent =
  'Inspect ' + matched.calls + ' recorded calls, elapsed time and token use';
function usageTable(stage, title) {
  const costs = matched.cost.filter((row) => row.stage === stage);
  const names = { visible: 'Saw draft', blind: 'Blind', plain: 'No hint', hint: 'Hint' };
  const table = tag('table', '');
  table.createCaption().textContent = title;
  const head = table.createTHead().insertRow();
  for (const label of ['Measure', ...costs.map((c) => names[c.arm])]) {
    const col = tag('th', label);
    col.scope = 'col';
    head.append(col);
  }
  const body = table.createTBody();
  const tokens = (n) => (n === null ? '—' : n.toLocaleString('en'));
  for (const [label, get] of [
    ['Calls', (c) => c.calls],
    ['Call errors', (c) => c.errors],
    ['Input tokens', (c) => tokens(c.input_tokens)],
    ['Output tokens', (c) => tokens(c.output_tokens)],
    ['Seconds', (c) => (c.ms / 1000).toFixed(1)],
  ])
    body.append(tableRow(label, costs.map(get)));
  return table;
}
byId('matchUsage').append(
  usageTable('select', 'Choosing three inputs'),
  usageTable('patch', 'Patching after six checks'),
  usageTable('diagnose', 'Separate hint comparison'),
);
