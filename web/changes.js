import { $, options } from './ui.js';
import { directions, kinds } from './terms.js';
import { openFieldPicker } from './picker.js';

// The list of change cards. It owns its rows and the limits between them.
const list = $('changes');
let fields = [], onEdit, nextId = 0, locked = true, ready = false;

export function initChanges(edited) {
  onEdit = edited;
}

function updateLimits() {
  const rows = list.children;
  const retired = rows[0]?.elements.kind.value === 'retire';
  const full = rows.length >= 64;
  $('add').disabled = locked || !ready || retired || full;
  $('change-limit').hidden = !retired && !full;
  $('change-limit').textContent = retired ? '操作下架須單獨分析。' : '每案最多 64 筆變更。';
}

export function lockChanges(value) {
  locked = value;
  for (const row of list.children) row.disabled = locked;
  updateLimits();
}

// Without values each card starts from the next contract field.
export function resetChanges(op, values = [{}]) {
  ready = !!op;
  fields = op?.fields || [];
  list.replaceChildren();
  if (op) values.forEach(addChange);
  else renumber();
}

function renumber() {
  onEdit();
  const rows = [...list.children];
  $('change-count').textContent = rows.length;
  rows.forEach((row, i) => {
    row.querySelector('.number').textContent = '變更 ' + String(i + 1).padStart(2, '0');
    row.setAttribute('aria-label', '變更 ' + (i + 1));
    row.querySelector('.remove').setAttribute('aria-label', '移除變更 ' + (i + 1));
    row.querySelector('.remove').hidden = rows.length === 1;
    row.elements.kind.querySelector('[value="retire"]').disabled = rows.length > 1;
  });
  updateLimits();
}

function addChange(values = {}) {
  const row = $('change-template').content.firstElementChild.cloneNode(true);
  const { kind, direction, field, before, after, example } = row.elements;
  const first = fields[list.childElementCount] || fields[0];
  field.id = 'field-' + ++nextId;
  row.querySelector('.field-input label').htmlFor = field.id;
  options(kind, kinds, values.kind || 'semantic_change');
  options(direction, directions, values.direction || first?.direction || 'output');
  field.value = values.field || first?.path || '';
  before.value = values.before || '';
  after.value = values.after || '';
  example.value = values.example || '';
  example.closest('details').open = !!values.example;
  // Sample rules only describe the sample field, so another field clears them.
  let sample = !!values.sample;

  function validate() {
    after.required = ['add_enum_value', 'type_change'].includes(kind.value);
    row.querySelector('.required').hidden = !after.required;
    after.setCustomValidity(after.required && !after.value.trim() ? '請填寫變更後的型別或新增列舉值' : '');
    field.required = kind.value !== 'retire';
    field.setCustomValidity(field.required && (!field.value.trim() || field.value.trim() === '*') ? '請填寫欄位路徑' : '');
  }
  function refresh() {
    if (sample && (kind.value !== 'semantic_change' || direction.value !== values.direction || field.value !== values.field)) {
      before.value = after.value = '';
      sample = false;
    }
    const retired = kind.value === 'retire';
    field.closest('.field-input').hidden = direction.closest('label').hidden = retired;
    const match = fields.find(f => f.direction === direction.value && f.path === field.value);
    row.querySelector('.type').textContent = match?.type || '';
    validate();
  }
  const suggestedPath = () => fields.find(f => f.direction === direction.value)?.path || '';
  before.oninput = () => { sample = false; };
  after.oninput = () => { sample = false; validate(); };
  field.oninput = refresh;
  direction.onchange = () => {
    if (kind.value !== 'add') field.value = suggestedPath();
    refresh();
  };
  kind.onchange = () => {
    if (kind.value === 'add' && fields.some(f => f.path === field.value)) field.value = '';
    if (kind.value !== 'add' && !field.value) field.value = suggestedPath();
    refresh();
    updateLimits();
  };
  const choose = row.querySelector('.choose-field');
  choose.hidden = !fields.length;
  choose.onclick = () => openFieldPicker({
    fields,
    describe: f => [directions[f.direction], f.direction, f.type].filter(Boolean).join(' · '),
    isCurrent: f => direction.value === f.direction && field.value === f.path,
    onPick(f) {
      direction.value = f.direction;
      field.value = f.path;
      refresh();
      onEdit();
    }
  });
  row.querySelector('.remove').onclick = () => {
    const neighbor = row.nextElementSibling || row.previousElementSibling;
    row.remove();
    renumber();
    neighbor.elements.kind.focus();
  };
  list.append(row);
  refresh();
  renumber();
  return row;
}

$('add').onclick = () => addChange().elements.kind.focus();

export function readChanges() {
  return [...list.children].map(row => {
    const { kind, direction, field, before, after, example } = row.elements;
    const retire = kind.value === 'retire';
    return {
      kind: kind.value, direction: retire ? '' : direction.value,
      field: retire ? '' : field.value.trim(), before: before.value,
      after: after.value, example: example.value
    };
  });
}
