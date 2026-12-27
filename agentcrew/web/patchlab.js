'use strict';
// Independent of the Live client. Only the loopback differential endpoint receives editor text.
(() => {
  const fields = ['reference', 'candidate', 'seeds'];
  const button = $('runPair'),
    status = $('labStatus'),
    output = $('labOutput');
  function reset() {
    status.textContent =
      'Enter both versions of the same function. Compare to see where they disagree.';
    status.className = '';
    output.hidden = true;
    output.replaceChildren();
  }
  function sample(shipping = false) {
    $('reference').value = shipping
      ? 'def shipping_fee(grams):\n    if grams >= 500:\n        return 0\n    return 15'
      : 'def queue_for(minutes):\n    if minutes >= 30:\n        return "priority"\n    return "standard"';
    $('candidate').value = $('reference').value.replace('>=', '>');
    $('seeds').value = shipping ? '[100, 498, 1200]' : '[5, 29, 75]';
    reset();
  }
  function info() {
    modal(
      'Test your own patch',
      '<div class="prose">' +
        '<h3>What should stay the same?</h3><p>Paste a trusted reference and a proposed revision of one function, each with one argument and the same name. The ticket example checks when a request becomes a priority.</p>' +
        '<h3>Choose 1–8 examples</h3><p>Supply a JSON array. Each item is one argument. Use integers from −10,000 to 10,000, strings of at most 96 characters, or lists of up to 12 of those numbers and strings.</p>' +
        block('[5, 29, 75]\n["NY", " ny "]\n[["sam", "Sam"], ["007"]]') +
        '<h3>Up to 16 local variants</h3><p>Rules try neighboring numbers, case changes, blanks, reordered lists and duplicates. The ticket example includes a 29-minute wait, so the next minute is already covered.</p>' +
        '<h3>Up to 12 more integer checks</h3><p>Include an integer example to scan both functions for comparisons between the argument and an integer literal. The syntax tree (AST) suggests cutoffs first, then one below and one above. Changed cutoffs get priority. Existing inputs keep their original labels.</p>' +
        '<p>Try shipping fees. An example at 498 grams reaches 499 with a local variant. The comparison in the code points to 500. Change 498 to 499 and rerun to see which rule reaches 500 first.</p>' +
        '<p>Computed thresholds, aliases and comparisons after reassignment can be missed. A proposed input may never reach the comparison. Agreement on these inputs cannot establish equivalence.</p>' +
        '<h3>Limits</h3><p>Use simple loops and built-in types in the bounded Python subset. Avoid function names like sum, list and max that shadow built-ins. Return a small JSON-compatible value. The checks compare outputs and exception types. They do not measure side effects. Review exceptions and out-of-domain inputs before adopting any test.</p></div>',
    );
  }
  function origin(row) {
    if (row.origin === 'ast') return row.rule;
    if (row.origin === 'example') return 'Example ' + (row.seed + 1);
    return 'Local · ' + row.rule + ' · from example ' + (row.seed + 1);
  }
  function boundaryReport(r) {
    const t = r.thresholds;
    if (!t || !t.integer_examples) return '';
    if (!t.cutoffs.length)
      return '<p class="tip">No direct integer cutoffs found. Only examples and local variants ran.</p>';
    const count = (n, noun) => n + ' ' + noun + (n === 1 ? '' : 's');
    const tested = new Map(r.rows.map((row) => [row.arg, row]));
    const changed = r.rows.filter((row) => row.origin === 'ast' && !row.match);
    const point = (p) => {
      if (p.origin === 'out_of_range') return '<span class="subtle">Outside range</span>';
      if (p.origin === 'budget') return '<span class="warn">' + esc(p.arg) + ' · Budget limit</span>';
      const label = { example: 'Example', local: 'Local', ast: 'AST' }[p.origin];
      return (
        esc(p.arg) +
        ' · ' +
        label +
        (tested.get(p.arg).match ? '' : '<br><span class="warn">Changed</span>')
      );
    };
    const source = (s) =>
      (s.version === 'reference' ? 'Reference' : 'Candidate') +
      ' L' +
      esc(s.line) +
      ' · ' +
      esc(s.op);
    return (
      '<div class="threshold-report"><h3>Without AST discovery · ' +
      count(t.baseline_differences, 'difference') +
      ' in ' +
      count(t.baseline_inputs, 'input') +
      '</h3><p class="subtle">' +
      (t.added
        ? 'AST discovery added ' +
          count(t.added, 'input') +
          ' and found ' +
          count(t.added_differences, 'new difference') +
          (changed.length ? ' at ' + changed.map((row) => esc(row.arg)).join(', ') : '') +
          '.'
        : 'Examples and local variants already cover every suggested input within range.') +
      ' Both counts come from this run.</p>' +
      (t.skipped.length
        ? '<p class="warn">Reached the ' +
          t.limit +
          '-input AST limit. Skipped ' +
          count(t.skipped.length, 'distinct input') +
          '. Add one as an example to test it.</p>'
        : '') +
      '<details' +
      (t.cutoffs.length <= 2 && window.innerWidth >= 700 ? ' open' : '') +
      '><summary>Inspect ' +
      count(t.cutoffs.length, 'cutoff') +
      ' and input sources</summary>' +
      '<div class="tablewrap"><table><thead><tr><th>Cutoff</th><th>Found in</th><th>Below</th><th>At</th><th>Above</th></tr></thead><tbody>' +
      t.cutoffs
        .map(
          (c) =>
            '<tr><td data-label="Cutoff"><code>' +
            esc(c.value) +
            '</code></td><td data-label="Found in">' +
            c.sources.map(source).join('<br>') +
            '</td><td data-label="Below">' +
            point(c.points[0]) +
            '</td><td data-label="At">' +
            point(c.points[1]) +
            '</td><td data-label="Above">' +
            point(c.points[2]) +
            '</td></tr>',
        )
        .join('') +
      '</tbody></table></div><p class="tip">Line numbers point to the integer in each function. Operators are shown with the argument on the left. An input may never reach the comparison.</p></details></div>'
    );
  }
  function paintResult(data) {
    const r = data.result;
    const stats = (rows, title) =>
      metric(
        rows.filter((x) => x.match).length,
        rows.length,
        title,
        rows.every((x) => x.match) ? 'good' : 'warn',
      );
    const rows = r.rows.slice().sort((a, b) => Number(a.match) - Number(b.match));
    const first = rows.find((x) => !x.match);
    const focused = first
      ? '<div class="witness"><div><span class="eyebrow">Behavior changed</span>' +
        '<h2>' +
        esc(r.key) +
        '(' +
        esc(JSON.stringify(first.arg)) +
        ')</h2>' +
        '<p>' +
        esc(origin(first)) +
        '</p></div>' +
        '<div><span>Reference</span>' +
        block(first.reference_display) +
        '</div><div><span>Candidate</span>' +
        block(first.candidate_display) +
        '</div></div>'
      : '';
    status.textContent = '';
    output.innerHTML =
      '<section class="panel study lab-result"><div class="row"><h2>' +
      icon(first ? 'diff' : 'check') +
      (first ? 'Inspect the difference' : 'Same outcomes on these inputs') +
      '</h2><span class="spacer"></span>' +
      '<span class="chip">Bounded AST</span></div>' +
      '<div class="stats">' +
      stats(
        rows.filter((x) => x.origin === 'example'),
        'Example matches',
      ) +
      stats(
        rows.filter((x) => x.origin !== 'example'),
        'Generated matches',
      ) +
      metric(r.differences, 0, 'Differences', first ? 'warn' : 'good') +
      '</div>' +
      focused +
      boundaryReport(r) +
      (r.exceptions
        ? '<p class="tip">' +
          r.exceptions +
          ' reference input(s) raised an exception. Matching exception types count as matches.</p>'
        : '') +
      (first
        ? '<p class="subtle">A change may be intentional. Review the reference and input domain before keeping its expectations.</p>'
        : '<p class="subtle">Only the listed inputs were checked. Set iteration orders are sampled. Use <code>sorted()</code> when order matters.</p>') +
      '<div class="row lab-actions">' +
      (first
        ? '<button class="primary" id="labBrief">' + icon('file') + 'Prepare a repair note</button>'
        : '') +
      '<button class="quiet" id="labTests">' +
      icon('download') +
      'Tests .py</button>' +
      '<button class="quiet" id="labDiff">' +
      icon('diff') +
      'Code changes</button>' +
      '<button class="text" id="labJson">' +
      icon('download') +
      'Results .json</button></div>' +
      '<div class="tablewrap"><table><thead><tr><th>Input</th><th>Source</th><th>Reference</th><th>Candidate</th><th>Compared</th></tr></thead><tbody>' +
      rows
        .map(
          (x) =>
            '<tr><td data-label="Input"><code>' +
            esc(JSON.stringify(x.arg)) +
            '</code></td><td data-label="Source">' +
            esc(origin(x)) +
            '</td>' +
            '<td data-label="Reference"><code>' +
            esc(x.reference_display) +
            '</code></td><td data-label="Candidate"><code>' +
            esc(x.candidate_display) +
            '</code></td>' +
            '<td data-label="Compared" class="' +
            (x.match ? 'subtle' : 'warn') +
            '">' +
            (x.match ? 'Match' : 'Changed') +
            '</td></tr>',
        )
        .join('') +
      '</tbody></table></div></section>';
    output.hidden = false;
    $('labJson').onclick = () => download('agentcrew-patch.json', data.json, 'application/json');
    $('labDiff').onclick = () =>
      modal('Reference → candidate', block(r.diff || 'Both versions contain the same lines.'));
    $('labTests').onclick = () => {
      modal(
        'Keep regression tests',
        '<div class="prose"><p>Check the expectations first. Running this file imports <code>solution.py</code> with ordinary Python privileges. Use a reviewed local module containing <code>' +
          esc(r.key) +
          '</code>.</p>' +
          block('python test_solution.py') +
          '<button class="primary" id="getTests">' +
          icon('download') +
          'Download tests</button></div>',
      );
      $('getTests').onclick = () => {
        download('test_solution.py', data.tests);
        $('dialog').close();
      };
    };
    if (first)
      $('labBrief').onclick = () => {
        const note =
          'Review the change to ' +
          r.key +
          '. Preserve the reference behavior for these inputs unless the change was intentional. Rerun the entire suite after the patch.\n\n' +
          rows
            .filter((x) => !x.match)
            .map(
              (x) =>
                r.key +
                '(' +
                JSON.stringify(x.arg) +
                ')\nReference  ' +
                x.reference_display +
                '\nCandidate  ' +
                x.candidate_display +
                '\nOrigin  ' +
                origin(x),
            )
            .join('\n\n') +
          '\n\nCandidate SHA-256  ' +
          r.candidate_sha256;
        modal(
          'Repair note',
          '<div class="prose"><p>This note includes only differing examples and the candidate fingerprint. Review it for private data. Nothing is sent automatically.</p>' +
            block(note) +
            '<button class="quiet" id="getNote">' +
            icon('download') +
            'Download note</button></div>',
        );
        $('getNote').onclick = () => download('repair-note.txt', note);
      };
    status.textContent =
      r.differences +
      (r.differences === 1 ? ' difference' : ' differences') +
      ' across ' +
      r.rows.length +
      ' inputs.';
    output.scrollIntoView({ block: 'nearest' });
  }
  async function run() {
    if (button.disabled) return;
    reset();
    status.textContent = 'Running the two functions locally…';
    const controls = [button, $('labSample'), $('labShipping'), $('patchOpen'), ...fields.map($)];
    controls.forEach((x) => (x.disabled = true));
    try {
      const issue = sizeIssue(...fields.map($));
      if (issue) throw new Error(issue);
      const examples = $('seeds').value;
      JSON.parse(examples);
      const res = await api('/api/patch', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body:
          '{"reference":' +
          JSON.stringify($('reference').value) +
          ',"candidate":' +
          JSON.stringify($('candidate').value) +
          ',"examples":' +
          examples +
          '}',
      });
      paintResult(res);
    } catch (e) {
      status.textContent =
        e instanceof SyntaxError ? 'Use a valid JSON array of examples.' : e.message;
      status.className = 'bad';
    } finally {
      controls.forEach((x) => (x.disabled = false));
    }
  }
  fields.forEach((id) => $(id).addEventListener('input', reset));
  button.onclick = run;
  $('labGuide').onclick = info;
  function confirmSample(shipping) {
    const id = shipping ? 'loadShipping' : 'loadTicket';
    modal(
      'Load the sample?',
      '<div class="prose"><p>' +
        (shipping
          ? 'Does a parcel weighing exactly 500 grams still ship for free? The nearest example is 498 grams.'
          : 'When does a waiting ticket become a priority? Start with an example at 29 minutes.') +
        '</p><p>This replaces both functions and example inputs in this tab.</p><button class="primary" id="' +
        id +
        '">' +
        (shipping ? 'Load shipping example' : 'Load ticket example') +
        '</button></div>',
    );
    $(id).onclick = () => {
      sample(shipping);
      files.reset();
      $('dialog').close();
    };
  }
  $('labSample').onclick = () => confirmSample(false);
  $('labShipping').onclick = () => confirmSample(true);
  sample();
  const files = formFiles.mount('patch', fields, 'both functions and the example inputs');
})();
