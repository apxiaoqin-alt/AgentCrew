'use strict';
// Files move only through the user's file picker. No persistence or upload on input.
const formFiles = (() => {
  const unsaved = new Set();
  const mark = (id, changed) => (changed ? unsaved.add(id) : unsaved.delete(id));
  window.addEventListener('beforeunload', (event) => {
    if (!unsaved.size) return;
    event.preventDefault();
    event.returnValue = true;
  });
  function mount(kind, ids, contents, context = () => kind) {
    const root = $(kind + 'Files');
    const fields = ids.map($);
    const scope = () => kind + '/' + context();
    const values = () => Object.fromEntries(fields.map((field) => [field.id, field.value]));
    const packed = () =>
      JSON.stringify(
        {
          format: 'agentcrew-editor-v1',
          editor: kind,
          context: context(),
          fields: values(),
        },
        null,
        2,
      );
    const setChanged = (changed) => mark(scope(), changed);
    root.innerHTML = `<div class="row">
      <button id="${kind}FieldsSave" class="text">${icon('download')}Save fields</button>
      <button id="${kind}Open" class="text">Open fields</button>
      <input type="file" hidden accept=".json,application/json" id="${kind}File" />
      <span class="subtle">Fields stay in this tab until reload. Save a private copy to keep them.</span>
      </div><span role="status" class="file-status"></span>`;
    const note = root.querySelector('[role=status]');
    const picker = $(kind + 'File');
    const editable = () => fields.every((field) => !field.disabled && !field.readOnly);
    fields.forEach((field) =>
      field.addEventListener('input', () => {
        setChanged(true);
        note.textContent = '';
      }),
    );
    const reset = () => {
      setChanged(false);
      note.textContent = '';
    };
    $(kind + 'FieldsSave').onclick = () => {
      const content = packed();
      if (overBudget(content, 1024)) {
        note.textContent = 'Fields exceed 1 MiB. Copy the text to a local file instead.';
        return;
      }
      modal(
        'Save private fields?',
        `<div class="prose"><p>The JSON file contains ${contents}. Anyone with the file can read it. Store it privately. It contains no run results or model settings.</p><p>Restore it here with Open fields${kind === 'draft' ? ' on the same contract' : ''}.</p><button class="primary" id="saveFields">Download private JSON</button></div>`,
      );
      $('saveFields').onclick = () => {
        download('agentcrew-' + context() + '-fields.json', content, 'application/json');
        if (editable() && packed() === content) setChanged(false);
        $('dialog').close();
        note.textContent = 'Download requested. Check your saved file before closing.';
      };
    };
    $(kind + 'Open').onclick = () => {
      if (!editable()) {
        note.textContent = 'Return to an editable view before restoring fields.';
        return;
      }
      picker.click();
    };
    picker.onchange = async () => {
      const file = picker.files?.[0];
      picker.value = '';
      if (!file) return;
      const previous = packed();
      try {
        if (file.size > 1024 * 1024) throw new Error();
        const obj = JSON.parse(
          new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer()),
        );
        if (
          obj?.format !== 'agentcrew-editor-v1' ||
          obj.editor !== kind ||
          obj.context !== context() ||
          !obj.fields ||
          Object.keys(obj.fields).length !== fields.length ||
          !fields.every((f) => {
            const v = obj.fields[f.id];
            if (typeof v !== 'string') return false;
            // Reject a value the browser would silently coerce or truncate.
            const copy = f.cloneNode(true);
            copy.value = v;
            return copy.value === v;
          })
        )
          throw new Error();
        if (
          !editable() ||
          packed() !== previous ||
          $('dialog').open ||
          !root.getClientRects().length
        ) {
          note.textContent = 'The editor changed. Select the file again.';
          return;
        }
        modal(
          'Restore private fields?',
          `<div class="prose"><p>Replace ${contents} with the fields in ${esc(file.name)}? Any unsaved edits to those fields will be lost. Nothing will run or be sent to a model.</p><div class="row"><button class="primary" id="keepFields">Keep editing</button><button class="quiet" id="loadFields">Restore fields</button></div></div>`,
        );
        $('keepFields').onclick = () => $('dialog').close();
        $('loadFields').onclick = () => {
          $('dialog').close();
          if (!editable() || packed() !== previous) {
            note.textContent = 'The editor changed. Select the file again.';
            return;
          }
          fields.forEach((f) => {
            f.value = obj.fields[f.id];
          });
          fields.forEach((f) => f.dispatchEvent(new Event('input', { bubbles: true })));
          setChanged(false);
          note.textContent = 'Fields restored locally. Review the text before running.';
        };
      } catch {
        note.textContent =
          'Use a fields file under 1 MiB from this editor' +
          (kind === 'draft' ? ' and the same contract' : '') +
          '. Nothing changed.';
      }
    };
    return {
      reset,
      clearMessage: () => {
        note.textContent = '';
      },
    };
  }
  return { mount, mark };
})();
