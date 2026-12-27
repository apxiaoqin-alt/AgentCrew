'use strict';
// A different entry point from the catalog. Only a local model can run fresh briefs.
const loadBrief = (() => {
  let opened = false;
  const fields = ['name', 'kind', 'brief', 'reference', 'examples'];
  const limits = ['low', 'high'];
  const box = (k) => $('custom-' + k);
  const titles = {
    recent: 'Recent items',
    minutes: 'Room calendar',
    path: 'Folder labels',
    dispatch: 'Parcel lockers',
    ledger: 'Daily ledger',
  };
  const kinds = {
    integer: 'Integer',
    text: 'String',
    numbers: 'List of integers',
    strings: 'List of strings',
  };
  const list = (items) =>
    Object.entries(items)
      .map(([key, value]) => `<option value="${key}">${esc(value)}</option>`)
      .join('');
  const summary = (title, content) =>
    `<details><summary>${title}${icon('down')}</summary>${content}</details>`;
  function showChecks(record) {
    const versions = record.versions,
      last = versions.at(-1);
    const compact = (arg) => {
      const value = Array.from(JSON.stringify(arg));
      return (
        '<code>' +
        esc(value.length > 37 ? value.slice(0, 34).join('') + '…' : value.join('')) +
        '</code>'
      );
    };
    const verdict = (r, yes = 'Pass', no = 'Miss') =>
      `<span class="spacer"></span><span class="${r.match ? 'good' : 'warn'}">${r.match ? yes : no}</span>`;
    const pair = (r) =>
      `<b>Input</b>${block(JSON.stringify(r.arg))}<b>Reference</b>${block(r.reference_display)}`;
    const probes = (key) =>
      (versions[0][key] || [])
        .map((first, i) => {
          const details = versions
            .map(
              (v, index) =>
                `<b>v${index + 1} · ${v[key][i].match ? 'pass' : 'miss'}</b>${block(v[key][i].candidate_display)}`,
            )
            .join('');
          const row = last[key][i];
          const label =
            key === 'rows' ? '<code>' + esc(first.origin) + '</code>' : compact(first.arg);
          return summary(
            `<span class="${row.match ? 'good' : 'warn'}">${icon(row.match ? 'pass' : 'fail')}</span>${label}${verdict(row, first.match ? 'Passed' : 'Fixed', first.match ? 'Regression' : 'Missed')}`,
            `<p>${esc(first.rule)}</p>${pair(first)}${details}`,
          );
        })
        .join('');
    const reduced = record.diagnostics?.final ?? [];
    const hints = reduced
      .map((r, i) =>
        summary(
          compact(r.arg) + verdict(r, 'Fixed', 'Missed'),
          `<p>${esc(r.rule)}</p>${pair(r)}<b>First repair</b>${block(record.diagnostics.before[i].candidate_display)}<b>Final</b>${block(r.candidate_display)}`,
        ),
      )
      .join('');
    const ext = record.private
      .map((r) =>
        summary(compact(r.arg) + verdict(r), pair(r) + '<b>Final</b>' + block(r.candidate_display)),
      )
      .join('');
    const nearby = probes('neighbors');
    return `<h3>Coder-B’s three checks</h3>${probes('rows')}
      ${nearby ? '<h3>Adjacent inputs</h3><p>The verifier changes a number by one or drops the last item from a sequence that B chose.</p>' + nearby : ''}
      ${reduced.length ? '<h3>Shorter counterexamples</h3><p>The verifier reduced failed checks after the first repair. The final code must pass these too.</p>' + hints : ''}
      <h3>Separate examples</h3><p>After the code froze, the verifier checked these examples. ${record.overlap} of ${record.private.length} also appeared in earlier checks.</p>
      <div class="brief-private">${ext}</div>`;
  }
  function reviewNote(advice) {
    try {
      const note = JSON.parse(advice.reply);
      if (note.diagnosis && note.plan)
        return '<b>Diagnosis</b>' + block(note.diagnosis) + '<b>Plan</b>' + block(note.plan);
    } catch {}
    return block(advice.reply);
  }
  // These drafts belong only to this open tab. Reopening a saved sample restores its edit.
  const drafts = new Map();
  const saved = new Map();
  function wireEdit(record, followup) {
    const last = record.versions.at(-1);
    const id = record.reference_sha256 + last.sha256;
    const inputs = [
      ...last.rows,
      ...(last.neighbors || []),
      ...(record.diagnostics?.final || []),
    ].map((r) => r.arg);
    const box = $('editSource'),
      check = $('checkEdit'),
      outcome = $('editOutcome');
    box.value = drafts.get(id) ?? last.code;
    const total = inputs.length + record.private.length;
    check.textContent = 'Run all ' + total + ' checks';
    box.oninput = () => {
      drafts.set(id, box.value);
      formFiles.mark('revision/' + id, box.value !== last.code);
      outcome.replaceChildren();
    };
    if (followup) {
      $('seeEdit').onclick = () => {
        modal(
          'Separate Codex revision',
          `<div class="prose"><p>Codex wrote this after seeing the failed run and reference. Loading it will replace the text in My revision. It cannot change the model record.</p>${block(followup)}<button class="primary" id="useEdit">Load into editor</button></div>`,
        );
        $('useEdit').onclick = () => {
          $('dialog').close();
          box.value = followup;
          box.oninput();
          check.focus();
        };
      };
    }
    $('saveEdit').onclick = () => {
      download('revision.txt', box.value);
      formFiles.mark('revision/' + id, false);
    };
    check.onclick = async () => {
      const issue = sizeIssue(box);
      if (issue) {
        outcome.textContent = issue;
        return;
      }
      const candidate = box.value;
      check.disabled = true;
      box.readOnly = true;
      const see = $('seeEdit');
      if (see) see.disabled = true;
      outcome.textContent = 'Comparing this edit locally…';
      try {
        const res = await api('/api/rebuild', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-AgentCrew': 'check-edit' },
          body: JSON.stringify({ request: record.request, inputs, candidate }),
        });
        if (res.rows.length !== total) throw new Error('Incomplete result.');
        const misses = res.rows.filter((row) => !row.match);
        outcome.innerHTML =
          `<p><strong class="${misses.length ? 'warn' : 'good'}">My edit · ${total - misses.length}/${total} matched</strong> · ${res.exceptions} reference exceptions</p>` +
          misses
            .map((row) =>
              summary(
                esc(
                  row.origin === 'example'
                    ? 'Separate example ' + (row.seed + 1 - inputs.length)
                    : 'Check ' + (row.seed + 1),
                ) + '<span class="spacer"></span><span class="warn">Miss</span>',
                '<b>Input</b>' +
                  block(JSON.stringify(row.arg)) +
                  '<b>Reference</b>' +
                  block(row.reference_display) +
                  '<b>My edit</b>' +
                  block(row.candidate_display),
              ),
            )
            .join('');
      } catch (e) {
        outcome.textContent = e.message;
      } finally {
        check.disabled = false;
        box.readOnly = false;
        if (see) see.disabled = false;
      }
    };
  }
  function report(data, reopened = false) {
    $('briefRestore').hidden = true;
    const r = data.record,
      versions = r.versions,
      first = versions[0],
      last = versions.at(-1);
    const n = versions.length - 1,
      correct = r.private.filter((x) => x.match).length;
    const derived = [...(last.neighbors || []), ...(r.diagnostics?.final || [])];
    const all = [...last.rows, ...derived, ...r.private];
    const advice = r.calls.find((c) => c.role === 'Coder-B review');
    const [a, b] = r.calls,
      overlap = Math.max(0, Math.min(a.end_ms, b.end_ms) - Math.max(a.start_ms, b.start_ms));
    const status = {
      passed: 'All checks passed',
      missed: 'Private example missed',
      failed: 'Unresolved check',
    }[r.status];
    const stats = (value, total, label) =>
      metric(value, total, label, value === total ? 'good' : 'warn');
    const panel = $('briefResult');
    panel.innerHTML = `<div class="panel study rebuild-output">
        <div class="row"><h2>${icon('activity')}${esc(r.request.name)}</h2>
          <span class="spacer"></span><span class="chip ${r.status === 'passed' ? 'good' : 'warn'}">${status} · ${all.filter((row) => row.match).length}/${all.length} matched</span></div>
        <p>${data.replayed ? 'Reproduced locally · saved model calls' : 'Fresh local run'} · ${esc(r.model)} · ${r.calls.length} calls · ${esc(time(overlap))} of A/B overlap · ${n} ${n === 1 ? 'repair' : 'repairs'}</p>
        ${reopened ? '<p>Reopened from this tab. This result belongs to the original request. Fields above may have changed.</p>' + summary('Original inputs', block(JSON.stringify(r.request, null, 2))) : ''}
        <div class="stats">${stats(first.passed, 3, 'Draft probes')}${stats(last.passed, 3, 'Final probes')}${derived.length ? stats(derived.filter((x) => x.match).length, derived.length, 'Derived checks') : ''}${stats(correct, r.private.length, 'Separate examples')}</div>
        <div class="rebuild-split"><div><div class="row"><h3>Coder-A</h3><span class="spacer"></span><select id="showVersion" aria-label="Source revision">${n ? '<option value="diff">Changes</option>' : ''}${versions.map((v, i) => `<option value="${i}">v${i + 1} · ${v.passed}/3</option>`).join('')}</select></div>
          <div id="briefCode"></div>
          <details id="myEdit"><summary>Try my fix <span class="spacer"></span>${icon('down')}</summary>
          <p>Start from the final version. Check your edit on every input shown, including the separate examples. No model calls. The local verifier checks your revision separately. Edits are held in this tab until reload. The original score stays fixed.</p>
                      ${data.followup ? '<button class="text" id="seeEdit">See a separate Codex revision ' + icon('arrow') + '</button>' : ''}
            <label>My revision<textarea id="editSource" spellcheck="false" rows="12" data-max-chars="8000"></textarea></label>
          <div class="row lab-actions"><button id="checkEdit" class="quiet"></button>
          <button class="text" id="saveEdit">${icon('download')}Save edit .txt</button></div>
          <div id="editOutcome" aria-live="polite" role="status"></div>
          </details></div>
          <div>${advice ? summary('Coder-B reviewed the first repair', reviewNote(advice)) : ''}${showChecks(r)}</div></div>
        <p class="subtle">Outcomes depend on the reference. Check the input domain and any matching exceptions. A pass covers only the examples shown.</p>
        <p class="subtle"><strong>Before sharing</strong> · Tests include separate examples. The full record also includes your reference source. A handoff omits both the source and the separate list, but includes the public brief, code, probes and outcomes. Inputs can overlap.</p>
        <div class="row lab-actions"><button class="quiet" id="briefTests">${icon('download')}Tests .py</button>
          <button class="quiet" id="briefSource">${icon('file')}View final code</button>
                    <button class="quiet" id="briefPacket">${icon('download')}Handoff .json</button>
          <button class="text" id="briefSave">${icon('download')}Full record .json</button></div>
      </div>`;
    wireEdit(r, data.followup);
    const select = $('showVersion');
    select.onchange = () => {
      const patch = select.value === 'diff';
      $('briefCode').innerHTML =
        patch && !r.diff
          ? block('The final draft is unchanged.')
          : lines(patch ? r.diff : versions[Number(select.value)].code, patch).html;
    };
    select.onchange();
    $('briefTests').onclick = () => {
      modal(
        'Keep the checks',
        `<div class="prose"><p>Tests include the inputs and reference outcomes. The module imports <code>solution.py</code> using ordinary Python privileges. Review both files before running.</p>${block('python test_solution.py')}<button class="primary" id="briefGetTests">Download tests</button></div>`,
      );
      $('briefGetTests').onclick = () => {
        download('test_solution.py', data.tests);
        $('dialog').close();
      };
    };
    $('briefSource').onclick = () => {
      modal(
        'Final code',
        `<div class="prose"><p>Review this generated function before using it in your project.</p>${block(last.code)}<button class="quiet" id="briefGetCode">Download source as text</button></div>`,
      );
      $('briefGetCode').onclick = () => download('candidate.txt', last.code);
    };
    $('briefPacket').onclick = () => {
      modal(
        'Hand the draft to a coding agent',
        `<div class="prose"><p>Review the brief, final code, probes and any locally derived cases below before sharing. Expected outputs come from your reference. This file omits the reference source and the separate example list. Some inputs may overlap. A green handoff can still miss a separate verifier example. The download stays on your device.</p>${block(data.handoff)}<button class="primary" id="getPacket">Download handoff.json</button></div>`,
      );
      $('getPacket').onclick = () => {
        download('handoff.json', data.handoff, 'application/json');
        $('dialog').close();
      };
    };
    $('briefSave').onclick = () => {
      modal(
        'Export a full record',
        `<div class="prose"><p>This includes the reference source, separate examples, generated code, model replies and results. Keep the file private. Recheck it without a model.</p>${block('python -m agentcrew.rebuild verify run.json')}<button class="primary" id="briefGetRecord">Download run.json</button></div>`,
      );
      $('briefGetRecord').onclick = () => {
        download('run.json', data.json, 'application/json');
        $('dialog').close();
      };
    };
    if (state.page === 'brief') panel.scrollIntoView({ block: 'start' });
  }
  function clearResults() {
    $('briefResult').replaceChildren();
    $('briefMessage').textContent = '';
    $('briefRestore').hidden = !saved.has($('briefMode').value);
  }
  function setup(samples) {
    $('briefStatus').textContent = '';
    $('briefEditor').innerHTML = `<div class="panel study brief-setup">
      <div class="row"><label for="briefMode">Source</label>
        <select id="briefMode">${list(titles)}<option value="custom">My brief · local model</option></select>
        <span id="briefTag" class="chip"></span><span class="spacer"></span>
        <button class="text" id="editBrief">Use as a starting point ${icon('arrow')}</button></div>
      <div id="briefView"></div>
      <div id="briefFields" hidden>
        <p class="setup-note" id="briefLocalNote" hidden>No local model is configured for custom briefs. Save your fields before setup or restart. You can still recheck all five examples offline.</p>
        <div class="rebuild-split">
          <div><h3>Both agents see</h3>
            <div class="row"><label>Function name<input id="custom-name" type="text" data-max-chars="63" autocomplete="off" spellcheck="false"></label>
            <label>Input type<select id="custom-kind">${list(kinds)}</select></label></div>
            <div class="row" id="briefBounds"><label>Minimum<input type="number" step="1" min="-10000" max="10000" id="custom-low"></label><label>Maximum<input type="number" step="1" min="-10000" max="10000" id="custom-high"></label></div>
            <label>Public brief<textarea id="custom-brief" rows="5" data-max-chars="600"></textarea></label>
          </div>
          <div><h3>Local verifier</h3>
            <label>Reference function<textarea id="custom-reference" rows="8" data-max-chars="8000" spellcheck="false"></textarea></label>
            <label>Separate examples · JSON array<textarea id="custom-examples" rows="2" data-max-kib="48" spellcheck="false"></textarea></label>
          </div>
        </div>
        <div class="file-tools" id="briefFiles"></div>
        <p>Use 1–8 distinct examples. Integers range from −10,000 to 10,000. Strings allow 96 characters. Use up to 12 items per list.</p>
        <p class="brief-privacy"><strong>Sharing with the model</strong> · Only use a local server you trust. It receives the public fields and can see expected and observed outcomes on failed inputs during repair. The verifier withholds the reference source and separate example list. Inputs can overlap. Saved fields include both.</p>
      </div>
      <div class="row brief-actions"><button id="briefRun" class="primary"></button><button id="briefGuide" class="text">What do the agents see?</button></div>
      <div id="briefMessage" role="status" aria-live="polite"></div>
      <button class="text" hidden id="briefRestore">Reopen last result in this tab</button></div>`;
    const mode = $('briefMode'),
      go = $('briefRun');
    const restore = $('briefRestore');
    restore.onclick = () => {
      const previous = saved.get(mode.value);
      if (previous) {
        $('briefMessage').textContent = '';
        report(previous, true);
      }
    };
    let dirty = false;
    const toggleBounds = () =>
      ($('briefBounds').hidden = !['numbers', 'integer'].includes(box('kind').value));
    const fill = (r) => {
      fields.forEach((k) => (box(k).value = k === 'examples' ? JSON.stringify(r[k]) : r[k]));
      box('low').value = r.bounds?.[0] ?? -10000;
      box('high').value = r.bounds?.[1] ?? 10000;
      toggleBounds();
    };
    fill(samples.recent);
    $('briefLocalNote').hidden = Boolean(state.health.local_rebuild);
    const files = formFiles.mount(
      'brief',
      [...fields, ...limits].map((k) => box(k).id),
      'the brief, input limits, reference source and separate examples',
    );
    [...fields, ...limits].forEach(
      (k) =>
        (box(k).oninput = () => {
          dirty = true;
          clearResults();
          toggleBounds();
        }),
    );
    box('kind').onchange = toggleBounds;
    mode.onchange = () => {
      clearResults();
      const r = samples[mode.value],
        custom = mode.value === 'custom';
      $('briefView').hidden = custom;
      $('briefFields').hidden = !custom;
      $('editBrief').hidden = custom;
      $('briefTag').textContent = custom ? 'Local only · no fallback' : 'Recorded · Qwen';
      go.innerHTML =
        icon('play') +
        (custom
          ? state.health.local_rebuild
            ? 'Run local agents'
            : 'Local setup'
          : 'Recheck saved run');
      if (!custom) {
        $('briefView').innerHTML = `<div class="rebuild-split"><div><h3>Shared with both agents</h3>
        <code>${esc(r.name)}(value) · ${esc(kinds[r.kind])}${r.bounds ? ' · ' + esc(r.bounds.join(' to ')) : ''}</code><p>${esc(r.brief)}</p></div><div><h3>Verifier only</h3>
        ${summary('Reference source', block(r.reference))}${summary(r.examples.length + ' separate examples', block(JSON.stringify(r.examples, null, 2)))}</div></div>
        <p class="subtle">Recheck runs the saved functions against the reference. No new model call.</p>`;
      }
    };
    mode.onchange();
    $('editBrief').onclick = () => {
      const replace = () => {
        fill(samples[mode.value]);
        files.reset();
        dirty = false;
        mode.value = 'custom';
        mode.onchange();
        box('brief').focus();
      };
      if (!dirty) return replace();
      modal(
        'Replace your brief?',
        `<div class="prose"><p>This replaces your brief, reference function and examples in this tab.</p><button class="primary" id="replaceBrief">Replace fields</button></div>`,
      );
      $('replaceBrief').onclick = () => {
        $('dialog').close();
        replace();
      };
    };
    $('briefGuide').onclick = () =>
      modal(
        'What stays private?',
        `<div class="prose"><p>Coder-A and Coder-B start with only the function name, input type, bounds and public brief in independent model contexts. The model endpoint must be local. No key is used.</p><p>Coder-B proposes three inputs. The verifier can also check a neighboring integer or a shorter sequence for each of them. If A’s code disagrees with your reference, A can get up to two repair requests. A sees its code and the failed probe inputs, risks, observed values and reference outcomes. If the first repair still fails, B can review that attempt. The verifier can reduce failing lists or strings to two shorter examples. The last repair gets this evidence and B’s advice in a fresh context. Do not use sensitive data.</p><p>The reference source and separate examples stay in the local verifier. Both functions run in a bounded Python interpreter. Separate examples are scored after the code freezes.</p></div>`,
      );
    const run = async (fresh, body) => {
      clearResults();
      const message = $('briefMessage');
      restore.hidden = true;
      const controls = [
        restore,
        go,
        mode,
        $('editBrief'),
        $('briefOpen'),
        ...fields.map(box),
        ...limits.map(box),
      ];
      controls.forEach((e) => (e.disabled = true));
      const start = performance.now();
      message.className = '';
      const tick = () =>
        (message.textContent =
          (fresh
            ? 'Running the two local agents and comparing results… '
            : 'Checking saved code and outcomes… ') + time(Math.round(performance.now() - start)));
      tick();
      const timer = setInterval(tick, 500);
      try {
        const data = await api('/api/rebuild', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-AgentCrew': fresh ? 'local-model' : 'verify',
          },
          body,
        });
        report(data);
        saved.set(mode.value, data);
        message.textContent = data.replayed
          ? 'Saved checks reproduced offline.'
          : 'Finished on the local model.';
      } catch (e) {
        restore.hidden = !saved.has(mode.value);
        message.className = 'bad';
        message.textContent = e.message;
      } finally {
        clearInterval(timer);
        controls.forEach((e) => (e.disabled = false));
      }
    };
    go.onclick = () => {
      if (mode.value !== 'custom') return run(false, JSON.stringify({ sample: mode.value }));
      const issue = sizeIssue(...fields.map(box));
      if (issue) {
        $('briefMessage').textContent = issue;
        return;
      }
      if (!state.health.local_rebuild) {
        modal(
          'Connect a local model',
          `<div class="prose"><p>Use a structured Chat Completions model on this machine. The hosted API setting is disabled here. Follow the local instructions in <code>docs/LIVE.md</code>, then restart the app. Save your fields before closing this tab. Use Open fields in My brief after restarting.</p><p>Choose a saved example to recheck both agents’ work offline.</p></div>`,
        );
        return;
      }
      const values = box('examples').value;
      try {
        JSON.parse(values);
      } catch {
        $('briefMessage').textContent = 'Separate examples must be a valid JSON array.';
        return;
      }
      const params = Object.fromEntries(fields.slice(0, -1).map((k) => [k, box(k).value]));
      if (!$('briefBounds').hidden) {
        params.bounds = limits.map((k) => box(k).valueAsNumber);
        if (!params.bounds.every(Number.isInteger)) {
          $('briefMessage').textContent = 'Choose integer input limits.';
          return;
        }
      }
      const body =
        '{"request":' + JSON.stringify(params).slice(0, -1) + ',"examples":' + values + '}}';
      modal(
        'Run two local agents?',
        `<div class="prose"><p>Both agents get the public fields below. If the first repair fails, B can review it. Both agents can see failed probes and derived inputs with expected and observed outcomes. The local verifier withholds the reference source and separate example list. Inputs can overlap. Use a local model server you trust.</p>
         ${block(params.name + '(value) · ' + kinds[params.kind] + (params.bounds ? ' · ' + params.bounds.join(' to ') : '') + '\n' + params.brief)}
         ${saved.has('custom') ? '<p>A completed run will replace your last custom result. Save the full record and edits first.</p>' : ''}
         <p>Two to five local calls. No hosted fallback.</p><button class="primary" id="briefConfirm">Run local agents</button></div>`,
      );
      $('briefConfirm').onclick = () => {
        $('dialog').close();
        run(true, body);
      };
    };
  }
  return async () => {
    if (opened) return;
    opened = true;
    try {
      setup(await api('/api/rebuild/examples'));
    } catch (e) {
      opened = false;
      $('briefStatus').textContent = 'Could not load briefs. ' + e.message;
    }
  };
})();
