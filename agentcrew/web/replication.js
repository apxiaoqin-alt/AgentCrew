'use strict';
// Keep a verified result across page changes. A changed selection never inherits its verdict.
const pairView = { index: null, result: null, pending: false, error: '' };

function replicationPanel(study, audit) {
  if (!study || !audit)
    return '<section class="panel study"><h2>Pair replay unavailable</h2><p>Restore the original bundled study and two-way report. No results inferred.</p></section>';
  const { solo, crew } = study.totals;
  const firstLoss = study.pairs.findIndex((p) => p.crew.points < p.solo.points);
  const fromB = audit.only_detecting_source.coder_b;
  const firstCatch = study.pairs.findIndex(
    (p) => p.seed === fromB.cases[0].seed && p.key === fromB.cases[0].task,
  );
  if (pairView.index === null) pairView.index = firstLoss;
  const scores = audit.workflow_totals;
  const distinctByDraft = audit.results.reduce((total, row) => {
    const inputs = Object.values(row.batches).flatMap((batch) => batch.inputs);
    return total + new Set(inputs).size;
  }, 0);
  const format = (n) => esc(n.toLocaleString('en'));
  const items = [
    ['Solo', solo, scores.solo],
    ['AgentCrew', crew, scores.crew],
  ];
  const rows = items
    .map(
      ([name, d, t]) => `<tr><td>${name}</td><td>${t.draft}/${d.available}</td>
      <td><b>${d.external}/${d.available}</b></td><td>${d.full_passes}/${d.runs}</td>
      <td>${d.repairs}</td><td>${d.stopped}</td><td>${t.unique_inputs_by_run}</td></tr>`,
    )
    .join('');
  const cost = items
    .map(
      ([name, d, t]) => `<tr><td>${name}</td><td>${d.calls}</td><td>${format(t.prompt_tokens)}</td>
      <td>${format(t.completion_tokens)}</td><td>${format(t.prompt_tokens + t.completion_tokens)}</td><td>${time(d.elapsed_ms)}</td></tr>`,
    )
    .join('');
  const options = study.pairs
    .map((p, i) => {
      const task = state.health.tasks.find((t) => t.key === p.key);
      return `<option value="${i}" ${i === pairView.index ? 'selected' : ''}>${esc(task?.title || p.key)} · ${p.seed}</option>`;
    })
    .join('');
  const wins = study.paired_wins;
  const overlap = audit.overlap_analysis;
  const exposed = (arm, first, second) =>
    audit.results.filter(
      (r) =>
        r.draft_arm === arm && [first, second].some((source) => r.batches[source].failures.length),
    ).length;
  return `<section class="panel study replication" id="pairedStudy">
    <div class="row"><h2>${icon('chart')}Does it hold across seeds?</h2><span class="spacer"></span>
    <span class="chip good">${solo.runs + crew.runs} recorded model runs</span></div>
    <p>Seven contracts, three seeds and one local Qwen model. We alternated which workflow ran first. The crew finished ahead on ${wins.crew} pairs, Solo on ${wins.solo}. The other ${wins.tied} tied.</p>
    <div class="tablewrap"><table><thead><tr><th>Workflow</th><th>Draft external</th><th>Final external</th><th>Full passes</th><th>Repairs</th><th>Stopped</th><th>Distinct inputs¹</th></tr></thead><tbody>${rows}</tbody></table></div>
    <p><b>Both gained one external check.</b> The five-check gap was already there before repairs. The crew received a static diagnosis on its only repair. Solo had no such hint. These scores compare workflows and cannot isolate Coder-B’s effect.</p>
    <p class="subtle">¹ Sum of distinct inputs within each run. Solo saw its first inputs and was asked for fresh cases. All 21 second batches repeated those inputs in order. A full pass requires all generated and external checks. A stopped run earns zero.</p>
    <details class="pair-method"><summary>Time, token use and overlap ${icon('down')}</summary>
      <div class="tablewrap"><table><thead><tr><th>Workflow</th><th>Calls</th><th>Prompt tokens</th><th>Output tokens</th><th>Total tokens</th><th>Total time</th></tr></thead><tbody>${cost}</tbody></table></div>
      <p>AgentCrew used fewer total tokens, generated more output and took longer on this machine. These are recorded local measurements. They do not predict a provider bill.</p>
      <p>We removed the ${overlap.excluded.length} paired observations where either side had proposed the same typed external input. This left ${scores.crew.kept_final}/${overlap.remaining_per_arm} for AgentCrew and ${scores.solo.kept_final}/${overlap.remaining_per_arm} for Solo. The same contracts and checks recur across seeds, so these observations are dependent.</p>
    </details>
    <div class="replay-box">
      <div class="row"><h3>Inspect a pair</h3><span class="spacer"></span><span class="chip">Follow-up · ${audit.test_executions} checks</span></div>
      <p><b>Keep six slots on the same Solo drafts.</b> The original repeated batch exposed ${exposed('solo', 'solo', 'solo')}/21 drafts. Replacing just that batch with Tester exposed ${exposed('solo', 'solo', 'tester')}/21, and with Coder-B, ${exposed('solo', 'solo', 'coder_b')}/21. All three extra catches were the same Boolean bug. On crew drafts, swapping Solo’s inputs in for B’s raised detection from ${exposed('crew', 'tester', 'coder_b')}/21 to ${exposed('crew', 'tester', 'solo')}/21. This is a retrospective swap of recorded inputs.</p>
      <p>Each source supplied three inputs per draft. Some chose the same inputs. Counting each input once per draft leaves ${distinctByDraft} checks. No repairs were allowed.</p>
      <div class="witness-picks">
        <button class="pick" data-pair="${firstCatch}"><span class="tiny good">Only Coder-B caught it ${icon('arrow')}</span>
          <b>fibonacci(True)</b><span>The same Solo bug at all three seeds. Only error-message punctuation varied. The contract requires a TypeError.</span></button>
        <button class="pick" data-pair="${firstLoss}"><span class="tiny warn">Only Solo caught it ${icon('arrow')}</span>
          <b>is_prime(0) and is_prime(1)</b><span>One crew draft raised ValueError. Tester and Coder-B both chose 2, 3 and 4.</span></button>
      </div>
      <label for="pairIndex">Contract · seed</label>
      <div class="row"><select id="pairIndex" aria-describedby="pairSummary">${options}</select>
        <button id="rerunPair" class="primary">${icon('play')}Recheck pair</button>
        <button class="text" data-study="two-way">${icon('download')}All checks .json</button>
        <button class="text" data-study="replication">${icon('download')}Summary .json</button></div>
      <p id="pairSummary" aria-live="polite"></p>
      <div id="pairOutcome" role="status" aria-live="polite"></div>
    </div></section>`;
}

function renderPair(data) {
  const { solo, crew, cross, both_drafts: drafts } = data;
  const explain = (name, run) =>
    `<div><h4>${name} · ${run.checks}/6 generated · ${run.external}/3 external</h4>
      ${run.misses.map((m) => `<p>${esc(m.expr)} ${m.actual.startsWith('raises ') ? 'raised' : 'returned'} <code>${esc(m.actual.replace(/^raises /, ''))}</code>. Expected <code>${esc(m.expected.replace(/^raises /, ''))}</code>.</p>`).join('')}</div>`;
  const detail = (name, r) =>
    `<section class="draft-outcome"><h4>${name} draft <small class="mono">${esc(r.draft_sha256.slice(0, 10))}</small></h4>${[
      ['Solo', 'solo'],
      ['Tester', 'tester'],
      ['Coder-B', 'coder_b'],
    ]
      .map(([label, key]) => {
        const group = r.batches[key];
        return `<div class="input-group"><div class="row"><b>${label}</b><span class="spacer"></span><span class="mono ${group.passed === 3 ? 'good' : 'warn'}">${group.passed}/3</span></div>
          <code>${group.inputs.map(esc).join(' · ')}</code>
          ${group.failures.map((f) => `<p class="warn">${esc(f.expression)} → ${esc(f.observed)}. Expected ${esc(f.expected.replace(/^raises /, ''))}.</p>`).join('')}</div>`;
      })
      .join('')}</section>`;
  return `<h4 class="good">Reproduced locally · ${esc(cross.title)} · seed ${data.seed}</h4>
    <div class="pair-grid">${explain('Solo', solo)}${explain('Crew', crew)}</div>
    ${data.key === 'is_prime' ? `<p>The original prime prompt left negative values unspecified. The external policy expects False below two.${data.seed === 59 ? ' Only Solo tested zero and one in this follow-up.' : ''}</p>` : ''}
    <h4>Same nine checks on each draft</h4>
    <div class="pair-grid">${detail('Solo', drafts[0])}${detail('Crew', drafts[1])}</div>
    <p>The Solo input group uses the first batch. Its second batch repeated the same inputs. This follow-up leaves the original scores unchanged.</p>`;
}

function bindReplication() {
  const select = $('pairIndex'),
    button = $('rerunPair');
  const refresh = () => {
    const out = $('pairOutcome');
    if (!out) return;
    const pair = state.examples.replication.pairs[pairView.index];
    $('pairSummary').textContent =
      select.selectedOptions[0].textContent +
      ' · Recorded external scores · Solo ' +
      pair.solo.points +
      '/3 · Crew ' +
      pair.crew.points +
      '/3';
    [$('rerunPair'), $('pairIndex'), ...el('[data-pair]')].forEach(
      (e) => (e.disabled = pairView.pending),
    );
    el('[data-pair]').forEach((e) =>
      e.setAttribute('aria-pressed', String(Number(e.dataset.pair) === pairView.index)),
    );
    if (pairView.pending)
      out.textContent = 'Rechecking both runs and all 18 follow-up checks locally…';
    else if (pairView.result) out.innerHTML = renderPair(pairView.result);
    else out.textContent = pairView.error;
  };
  select.onchange = () => {
    pairView.index = Number(select.value);
    pairView.error = '';
    pairView.result = null;
    refresh();
  };
  button.onclick = async () => {
    if (pairView.pending) return;
    pairView.pending = true;
    pairView.error = '';
    pairView.result = null;
    refresh();
    try {
      const data = await api('/api/replication', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-AgentCrew': 'verify' },
        body: JSON.stringify({ pair: pairView.index }),
      });
      const selected = state.examples.replication.pairs[pairView.index];
      if (data.seed !== selected.seed || data.key !== selected.key || data.both_drafts?.length !== 2)
        throw new Error('The selected pair did not match the replay.');
      pairView.result = data;
    } catch (e) {
      pairView.error = e.message;
    } finally {
      pairView.pending = false;
      refresh();
    }
  };
  el('[data-pair]').forEach(
    (b) =>
      (b.onclick = () => {
        select.value = b.dataset.pair;
        select.onchange();
        button.click();
        select.scrollIntoView({ block: 'center' });
      }),
  );
  refresh();
}

const comparison = { index: null, checking: false, replay: null, error: '' };
const armLabels = {
  visible: 'Draft visible',
  blind: 'Draft hidden',
  plain: 'No hint',
  hint: 'With hint',
};
function matchedPanel(m) {
  if (!m)
    return '<section class="panel study"><h2>Matched study unavailable</h2><p>Restore the original matched records to inspect this control.</p></section>';
  const t = m.totals,
    count = m.pairs.length;
  if (comparison.index === null) {
    const distinct = m.pairs.findIndex((p) => p.visible.added !== p.blind.added);
    comparison.index = distinct >= 0 ? distinct : m.pairs.findIndex((p) => p.task === 'fibonacci');
  }
  const options = m.pairs
    .map(
      (p, i) =>
        `<option value="${i}" ${i === comparison.index ? 'selected' : ''}>${esc(p.task)} · ${p.seed}</option>`,
    )
    .join('');
  const cost = m.cost
    .map(
      (c) =>
        `<tr><td>${{ select: 'Inputs', patch: 'Repair', diagnose: 'Diagnosis' }[c.stage]}</td><td>${armLabels[c.arm]}</td><td>${c.calls}</td><td>${c.input_tokens ?? 'Unknown'}</td><td>${c.output_tokens ?? 'Unknown'}</td><td>${time(c.ms)}</td><td>${c.errors}</td></tr>`,
    )
    .join('');
  const stats = ['visible', 'blind']
    .map((key) => {
      const a = t[key];
      return `<tr><td>${armLabels[key]}</td><td>${a.added}/${count}</td><td>${a.repeats}/${a.slots}</td><td>${a.invalid}</td><td>${a.repairs}</td><td>${t.draft_external} → ${a.external} / ${count * 3}</td></tr>`;
    })
    .join('');
  const hint = m.diagnosis
    .map(
      (d) =>
        `<tr><td>${esc(d.task)} · ${d.seed}</td>${['draft_', 'plain', 'hint']
          .map((key) => {
            const h = d[key];
            return `<td>${h ? h.passed : d.draft_passed}/9 · ${h ? h.external : d.draft_external}/3${h?.repair === 'rejected' ? ' (kept draft)' : ''}</td>`;
          })
          .join('')}</tr>`,
    )
    .join('');
  return `<section class="panel study replication" id="matchedStudy">
  <div class="row"><h2>${icon('chart')}Does seeing the draft help?</h2><span class="spacer"></span><span class="chip">Matched control · ${count} pairs</span></div>
  <p>We gave two fresh Qwen contexts the same contract and the same first three Solo inputs. Both got three more chances. Only one could read the draft. Both used the same seed, response format and instructions.</p>
  <div class="tablewrap"><table><thead><tr><th>Second look</th><th>New catches</th><th>Repeat slots</th><th>Invalid batches</th><th>Patch calls</th><th>External passes</th></tr></thead><tbody>${stats}</tbody></table></div>
  <p>A new catch means the first three passed and a later input failed. ${t.first_failed} drafts already failed the first three.
  ${t.visible.added + t.blind.added === 0 ? 'Both second looks passed the other ' + (count - t.first_failed) + ' drafts. The hidden arm repeated fewer inputs and caught no additional draft.' : 'Only the visible arm found a new failure on ' + t.visible_only + ' drafts, only the hidden arm on ' + t.blind_only + '. Both did on ' + t.both + '. Neither did on ' + t.neither + '.'}</p>
  <p class="subtle">One model, ${t.distinct_drafts} distinct drafts. Repeat inputs consume slots. Each failed suite allows one repair with no hint. ${t.overlap} of ${count * 3} external inputs also appeared in a generated suite for that pair. These results measure draft visibility under this prompt.</p>
  <div class="replay-box"><label for="matchedPick">Compare second looks · task and seed</label>
  <div class="row"><select id="matchedPick">${options}</select>
  <button id="recheckMatched" class="primary">${icon('play')}Recheck both</button>
  <button class="text" data-study="matched">${icon('download')}Results .json</button></div>
  <p id="matchedStatus" role="status"></p><div id="matchedPair"></div></div>
  <details class="pair-method" id="hintControl"><summary>Separate control · same failures, with or without a hint ${icon('down')}</summary>
  <p>We used every Solo draft where our rule fired and a shared set of nine checks exposed a bug. All ${m.diagnosis.length} cases use the same check-in logic. Each side got one repair. Only one saw the static diagnosis. Scores show shared checks, then external checks.</p>
  <div class="tablewrap"><table><thead><tr><th>Task · seed</th><th>Draft</th><th>No hint</th><th>With hint</th></tr></thead><tbody>${hint}</tbody></table></div></details>
  <details class="pair-method"><summary>Time and tokens · ${m.calls} recorded model calls ${icon('down')}</summary>
  <div class="tablewrap"><table><thead><tr><th>Stage</th><th>Condition</th><th>Calls</th><th>Prompt tokens</th><th>Output tokens</th><th>Elapsed</th><th>Errors</th></tr></thead><tbody>${cost}</tbody></table></div>
  <p>Equal limits allow different token use. Local timing includes model generation and varies by machine. The original drafts and first inputs were reused. Run <code>python -m agentcrew.matched</code> for a full offline replay.</p></details></section>`;
}

function showSecondLook(p, replay) {
  const probe = (t) =>
    `<div class="input-group"><code>${esc(t.expr)}</code><span class="${t.passed ? 'good' : 'warn'}">${t.passed ? 'Pass' : 'Fail'}</span>${t.repeat ? ' · repeated' : ''}${t.passed ? '' : '<code>Expected ' + esc(t.expected) + ' · observed ' + esc(t.actual) + '</code>'}</div>`;
  const groups = ['visible', 'blind']
    .map((key) => {
      const a = p[key];
      const note = a.invalid
        ? 'Invalid batch. Kept the draft.'
        : a.repair === 'none'
          ? 'All six passed. No patch requested.'
          : a.repair === 'rejected'
            ? 'Patch rejected. Kept the draft.'
            : (a.final_sha256 === p.draft_sha256 ? 'Draft returned unchanged' : 'After one patch') +
              ' · ' +
              a.passed +
              '/6 checks.';
      return `<section class="draft-outcome"><h4>${armLabels[key]} <small>${a.added ? 'New catch' : a.invalid ? 'Invalid batch' : 'No new catch'}</small></h4>
    ${a.tests.map(probe).join('')}<p>${note} External · ${a.external}/3.</p>${a.external_misses.length ? '<b class="warn">Still missed on external checks</b>' + a.external_misses.map(probe).join('') : ''}</section>`;
    })
    .join('');
  let source = '';
  if (replay) {
    source =
      '<details class="pair-method" id="promptProof"><summary>Compare the exact selection prompts ' +
      icon('down') +
      '</summary><p>Rebuilt from the protocol and checked against each recorded request fingerprint. Both used seed ' +
      esc(replay.prompts.seed) +
      ', temperature 0.1 and a 640-token output limit.</p><h4>Both · system</h4>' +
      block(replay.prompts.system) +
      '<h4>Both · user</h4>' +
      block(replay.prompts.user) +
      '<h4>Only the visible arm · appended to the user message</h4>' +
      block(replay.prompts.visible_suffix) +
      '<details><summary>Shared response schema</summary>' +
      block(JSON.stringify(replay.prompts.schema, null, 2)) +
      '</details></details>';
    if (replay.patches.length) {
      source +=
        '<details class="pair-method"><summary>Inspect model repairs ' + icon('down') + '</summary>';
      for (const c of replay.patches)
        source +=
          '<h4>' +
          armLabels[c.arm] +
          ' · ' +
          (c.stage === 'diagnose' ? 'separate control' : 'second look') +
          '</h4>' +
          block(c.text || 'No usable reply');
      if (replay.diagnosis)
        source += '<h4>Static diagnosis</h4>' + block(replay.diagnosis.advice.join('\n'));
      source += '</details>';
    }
  }
  return `<div class="input-group"><b>Same first three · draft ${p.draft_sha256.slice(0, 10)}</b>
  ${p.first.map((t) => `<code><span class="${t.passed ? 'good' : 'warn'}">${t.passed ? 'Pass' : 'Fail'}</span> · ${esc(t.expr)}</code>`).join('')}</div>
  <div class="pair-grid">${groups}</div>${source}`;
}
function bindMatched() {
  const v = comparison,
    study = state.examples.matched;
  function draw() {
    if (!$('matchedPick')) return;
    $('matchedPick').disabled = $('recheckMatched').disabled = v.checking;
    const p = study.pairs[v.index];
    const status = $('matchedStatus');
    status.textContent = v.checking
      ? 'Rechecking both second looks locally…'
      : v.error ||
        (v.replay
          ? 'Reproduced locally · ' + p.task + ' · seed ' + p.seed
          : 'Recorded results · no model calls');
    status.className = v.error ? 'warn' : v.replay ? 'good' : 'subtle';
    $('matchedPair').innerHTML = showSecondLook(p, v.replay);
  }
  $('matchedPick').onchange = () => {
    if (v.checking) return;
    v.index = Number($('matchedPick').value);
    v.replay = null;
    v.error = '';
    draw();
  };
  $('recheckMatched').onclick = async () => {
    if (v.checking) return;
    v.checking = true;
    v.error = '';
    v.replay = null;
    draw();
    try {
      const got = await api('/api/matched', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-AgentCrew': 'verify' },
        body: JSON.stringify({ pair: v.index }),
      });
      const expected = study.pairs[v.index];
      if (got.pair?.pair !== expected.pair || got.pair?.draft_sha256 !== expected.draft_sha256)
        throw Error('Replay returned a different draft.');
      v.replay = got;
    } catch (e) {
      v.error = e.message;
    } finally {
      v.checking = false;
      draw();
    }
  };
  draw();
}
