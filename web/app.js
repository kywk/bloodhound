import { $, clearFilters, request, button, directions, el, error, kinds, modeOptions, options, renderGaps, date, icon, pagedList, toast } from './ui.js';
import { openScope } from './scope.js';
import { openSettings } from './settings.js';
import { restoreLocation, submitReport } from './report.js';

let catalog, selected, scope = {}, changeId = 0, submitting = false;
let catalogEpoch = 0, searchTimer, searchRequest, matches = [];

for (const b of document.querySelectorAll('.close')) {
  b.onclick = () => b.closest('dialog').close();
}

function scopeParams(settings) {
  const params = new URLSearchParams();
  for (const key of ['environment', 'at', 'versions']) {
    if (settings[key]) params.set(key, key === 'versions' ? JSON.stringify(settings[key]) : settings[key]);
  }
  return params;
}

async function getCatalog(settings, query = '', signal) {
  const params = scopeParams(settings);
  if (query) params.set('query', query);
  const search = params.toString();
  const { data } = await request(search ? 'catalog?' + search : 'catalog', { signal });
  return data;
}

const upstream = data => (data.operations || []).filter(op => ['sap', 'http'].includes(op.protocol));
const sameOperation = (a, b) => a && b && a.id === b.id && a.version === b.version;

function operationLabel(op) {
  const protocol = op.protocol === 'sap' ? 'SAP ' + (op.module || 'RFC') : 'HTTP';
  return el('span', 'op-label',
    el('span', 'op-meta', el('b', 'protocol', protocol), op.service),
    el('strong', 'mono', op.name),
    el('span', 'mono hint', op.version));
}

function markEdited() {
  if (!$('report').hidden) $('state').textContent = '先前報告';
}
$('case').oninput = markEdited;

function updateAdd(locked = false) {
  const rows = $('changes').children;
  const retired = rows[0]?.elements.kind.value === 'retire';
  const limit = rows.length >= 64;
  $('add').disabled = locked || !selected || retired || limit;
  $('change-limit').hidden = !retired && !limit;
  $('change-limit').textContent = retired ? '操作下架須單獨分析。' : '每案最多 64 筆變更。';
}

function controls(loading = false) {
  const locked = submitting || loading;
  for (const id of ['scope-open', 'find', 'operation', 'reset', 'environment', 'admin']) {
    $(id).disabled = locked || !catalog;
  }
  $('run').disabled = locked || !selected;
  updateAdd(locked);
  $('examples').inert = locked;
  $('case').setAttribute('aria-busy', locked);
  $('mode').disabled = locked || !catalog?.modes?.length;
  for (const fieldset of $('changes').children) fieldset.disabled = locked;
  $('run').querySelector('span').textContent = submitting ? '分析中…' : '開始分析';
}

const demoAmount = { direction: 'output', field: 'ORDER.AMOUNT', before: '未稅金額', after: '含稅金額' };

function selectOperation(op, reset = false, preset) {
  const keep = !reset && sameOperation(selected, op);
  selected = op;
  $('selected').replaceChildren(op ? operationLabel(op) : '找不到上游操作，請調整範圍');
  if (!keep) {
    $('changes').replaceChildren();
    if (op) {
      const initial = catalog.demo && op.id === 'sap:SD:Z_DEMO_ORDER' ? demoAmount : {};
      for (const values of preset || [initial]) addChange(values);
    } else {
      renumber();
    }
  }
  error('case-error');
  controls();
}

function renderExamples(ops) {
  const section = $('examples');
  section.hidden = !catalog.demo;
  if (!catalog.demo) return;
  const sap = ops.find(op => op.id === 'sap:SD:Z_DEMO_ORDER');
  const orders = ops.find(op => op.id === 'orders:GET /orders/{id}');
  const currency = { direction: 'output', field: 'ORDER.CURRENCY', before: 'USD', after: 'TWD' };
  const cases = [
    [sap, 'chart', '金額改為含稅', '追蹤計算與顯示', [demoAmount]],
    [sap, 'route', '同時變更幣別', '比對兩個欄位的共同用途', [demoAmount, currency]],
    [orders, 'code', '新增折扣原因', '檢查回應解析相容性', [{ kind: 'add', direction: 'output', field: 'discountReason' }]]
  ];
  const buttons = cases.filter(([op]) => op).map(([op, image, label, note, changes]) => {
    const content = el('span', '', el('strong', '', label), el('span', 'hint', note));
    const apply = button('example panel', content, () => {
      selectOperation(op, true, changes);
      $('run').focus();
      toast('已套用「' + label + '」');
    });
    apply.prepend(icon(image));
    apply.append(icon('down'));
    return apply;
  });
  section.querySelector('.examples-list').replaceChildren(...buttons);
  section.hidden = !buttons.length;
}

// The explorer hands over one operation together with its scope. The operation is
// looked up in the authorized catalog, never trusted from the address.
async function loadCatalog(next = {}, reset = false, wanted) {
  const epoch = ++catalogEpoch;
  controls(true);
  error('catalog-error');
  try {
    const data = await getCatalog(next);
    if (epoch !== catalogEpoch) return;
    const mode = !catalog || reset ? data.defaultMode : $('mode').value;
    if (catalog) markEdited();
    catalog = data;
    scope = { ...next, environment: data.environment };
    $('project').textContent = data.project;
    $('admin').hidden = !data.admin;
    $('demo').hidden = !data.demo;
    $('user').textContent = data.user;
    $('avatar').textContent = (data.user || '?').slice(0, 1).toUpperCase();
    $('user').parentElement.hidden = !data.user;
    const environments = new Set([data.environment, ...(data.environments || [])]);
    options($('environment'), Object.fromEntries([...environments].map(e => [e, e])), data.environment);
    $('scope-summary').textContent = [
      scope.at && date(scope.at), scope.versions && Object.keys(scope.versions).length + ' 個服務指定版本'
    ].filter(Boolean).join(' · ');
    modeOptions($('mode'), data.modes, mode);
    renderGaps($('catalog-gaps'), data.gaps);
    const ops = upstream(data);
    renderExamples(ops);
    $('explore').href = '/explore.html?' + scopeParams(scope);
    const match = ops.find(op => sameOperation(op, wanted || selected));
    selectOperation((!reset && match) || ops[0], reset);
    if (wanted && !match) error('case-error', '連結指定的操作不在目前範圍，已改選其他操作。請重新選擇。');
  } catch (err) {
    if (epoch !== catalogEpoch) return;
    if (catalog) $('environment').value = catalog.environment;
    else $('selected').textContent = '目錄載入失敗';
    error('catalog-error', err.message, () => loadCatalog(next, reset, wanted));
    controls();
  }
}

$('environment').onchange = () => loadCatalog({ ...scope, environment: $('environment').value });
$('reset').onclick = () => loadCatalog({}, true);
$('scope-open').onclick = () => openScope(scope, catalog.operations, loadCatalog);

function showMatches() {
  const mod = $('module');
  const protocol = $('protocol').value;
  mod.disabled = protocol === 'http';
  const module = mod.disabled ? '' : mod.value;
  const list = matches.filter(op => (!protocol || op.protocol === protocol) &&
    (!module || (op.protocol === 'sap' && op.module === module)));
  $('matches').textContent = list.length ? list.length + ' 項操作 · 切換操作會重設變更內容' : '沒有符合的上游操作';
  const filtered = $('query').value.trim() || protocol || module;
  const empty = !list.length && filtered
    ? clearFilters([$('query'), $('protocol'), mod], searchOperations) : null;
  pagedList($('results'), $('results-pages'), list, op => {
    const b = button('result', operationLabel(op), () => {
      selectOperation(op);
      $('picker').close();
    });
    b.setAttribute('aria-pressed', !!sameOperation(op, selected));
    return b;
  }, { empty });
}

$('find').onclick = $('operation').onclick = () => {
  $('query').value = $('protocol').value = '';
  cancelSearch();
  matches = upstream(catalog);
  const modules = new Set(matches.filter(op => op.protocol === 'sap' && op.module).map(op => op.module));
  options($('module'), Object.fromEntries([['', '所有 SAP 模組'], ...[...modules].map(m => [m, m])]), '');
  showMatches();
  $('picker').showModal();
};
$('protocol').onchange = $('module').onchange = showMatches;
function cancelSearch() {
  clearTimeout(searchTimer);
  searchRequest?.abort();
}

$('picker').onclose = cancelSearch;
$('query').oninput = searchOperations;
function searchOperations() {
  cancelSearch();
  const query = $('query').value.trim();
  if (!query) {
    matches = upstream(catalog);
    showMatches();
    return;
  }
  matches = [];
  $('results').replaceChildren();
  $('results-pages').hidden = true;
  $('matches').textContent = '搜尋中…';
  searchRequest = new AbortController();
  const { signal } = searchRequest;
  searchTimer = setTimeout(async () => {
    try {
      const data = await getCatalog({ ...scope, at: catalog.at }, query, signal);
      if (signal.aborted) return;
      matches = upstream(data);
      showMatches();
    } catch (err) {
      if (!signal.aborted) $('matches').textContent = err.message;
    }
  }, 250);
}

function renumber() {
  markEdited();
  const rows = [...$('changes').children];
  $('change-count').textContent = rows.length;
  rows.forEach((row, i) => {
    row.querySelector('.number').textContent = '變更 ' + String(i + 1).padStart(2, '0');
    row.setAttribute('aria-label', '變更 ' + (i + 1));
    row.querySelector('.remove').setAttribute('aria-label', '移除變更 ' + (i + 1));
    row.querySelector('.remove').hidden = rows.length === 1;
    row.elements.kind.querySelector('[value="retire"]').disabled = rows.length > 1;
  });
  updateAdd();
}

function chooseField(fields, direction, field, onPick) {
  const query = $('field-query');
  query.value = '';
  query.oninput = () => {
    const term = query.value.toLowerCase().trim();
    const filtered = fields.filter(f => [f.path, f.type, directions[f.direction]]
      .join(' ').toLowerCase().includes(term));
    pagedList($('field-results'), $('field-results-pages'), filtered, f => {
      const label = el('span', 'op-label', el('strong', 'mono', f.path),
        el('span', 'hint', directions[f.direction], ' · ', f.direction, f.type && ' · ' + f.type));
      const b = button('result', label, () => {
        direction.value = f.direction;
        field.value = f.path;
        onPick();
        markEdited();
        $('field-picker').close();
      });
      b.setAttribute('aria-pressed', direction.value === f.direction && field.value === f.path);
      return b;
    }, { empty: '找不到符合的契約欄位' });
  };
  query.oninput();
  $('field-picker').showModal();
}

function addChange(values = {}) {
  const row = $('change-template').content.firstElementChild.cloneNode(true);
  const { kind, direction, field, before, after } = row.elements;
  const fields = selected.fields || [];
  const first = fields[$('changes').childElementCount] || fields[0];
  field.id = 'field-' + ++changeId;
  row.querySelector('.field-input label').htmlFor = field.id;
  const choose = row.querySelector('.choose-field');
  choose.hidden = !fields.length;
  choose.onclick = () => chooseField(fields, direction, field, fieldType);
  options(kind, kinds, values.kind || 'semantic_change');
  options(direction, directions, values.direction || first?.direction || 'output');
  field.value = values.field || first?.path || '';
  before.value = values.before || '';
  after.value = values.after || '';
  let hasDemoValues = !!values.before;
  before.oninput = () => { hasDemoValues = false; };
  after.oninput = () => { hasDemoValues = false; validateAfter(); };
  function validateAfter() {
    after.required = ['add_enum_value', 'type_change'].includes(kind.value);
    row.querySelector('.required').hidden = !after.required;
    after.setCustomValidity(after.required && !after.value.trim() ? '請填寫變更後的型別或新增列舉值' : '');
  }
  function fieldType() {
    if (hasDemoValues && (kind.value !== 'semantic_change' || direction.value !== values.direction || field.value !== values.field)) {
      before.value = after.value = '';
      hasDemoValues = false;
    }
    validateAfter();
    const match = fields.find(f => f.direction === direction.value && f.path === field.value);
    row.querySelector('.type').textContent = match?.type || '';
    field.setCustomValidity(field.required && (!field.value.trim() || field.value.trim() === '*') ? '請填寫欄位路徑' : '');
  }
  const suggestedPath = () => fields.find(f => f.direction === direction.value)?.path || '';
  direction.onchange = () => {
    if (kind.value !== 'add') field.value = suggestedPath();
    fieldType();
  };
  kind.onchange = () => {
    const retired = kind.value === 'retire';
    updateAdd();
    field.closest('.field-input').hidden = direction.closest('label').hidden = retired;
    field.required = !retired;
    if (kind.value === 'add' && fields.some(f => f.path === field.value)) field.value = '';
    if (kind.value !== 'add' && !field.value) field.value = suggestedPath();
    fieldType();
  };
  field.oninput = fieldType;
  row.querySelector('.remove').onclick = () => {
    const neighbor = row.nextElementSibling || row.previousElementSibling;
    row.remove();
    renumber();
    neighbor.elements.kind.focus();
  };
  $('changes').append(row);
  kind.onchange();
  renumber();
  return row;
}

$('add').onclick = () => addChange().elements.kind.focus();

function readChange(row) {
  const { kind, direction, field, before, after, example } = row.elements;
  const retire = kind.value === 'retire';
  return {
    kind: kind.value, direction: retire ? '' : direction.value,
    field: retire ? '' : field.value.trim(), before: before.value,
    after: after.value, example: example.value
  };
}

$('case').onsubmit = async event => {
  event.preventDefault();
  if (!selected || submitting) return;
  const changes = [...$('changes').children].map(readChange);
  const body = {
    environment: scope.environment, at: catalog.at, versions: scope.versions || {},
    operation: selected.id, version: selected.version, mode: $('mode').value, changes
  };
  submitting = true;
  controls();
  try {
    await submitReport(body);
  } finally {
    submitting = false;
    controls();
  }
};

$('back-to-case').onclick = () => {
  $('case-title').focus();
  $('case-title').scrollIntoView({ block: 'start' });
};
$('admin').onclick = () => openSettings(catalog);

function requested() {
  const params = new URLSearchParams(location.search);
  if (!params.get('operation') || params.get('report')) return [];
  const settings = { environment: params.get('environment'), at: params.get('at') };
  try {
    settings.versions = JSON.parse(params.get('versions') || 'null') || undefined;
  } catch {
    // Without readable pins the operation is looked up in the default versions.
  }
  return [settings, false, { id: params.get('operation'), version: params.get('version') }];
}

controls(true);
loadCatalog(...requested());
restoreLocation();
