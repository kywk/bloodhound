import { showIdentity, showSignIn } from './shell.js';
import { $, button, date, el, error, icon, modeOptions, onShortcut, options, renderGaps, request, toast } from './ui.js';
import { initChanges, lockChanges, readChanges, resetChanges } from './changes.js';
import { openPicker, operationLabel } from './picker.js';
import { openScope } from './scope.js';
import { openSettings } from './settings.js';
import { currentRequest, restoreLocation, submitReport } from './report.js';

let catalog, selected, scope = {}, submitting = false, catalogEpoch = 0;

for (const b of document.querySelectorAll('.close')) {
  b.onclick = () => b.closest('dialog').close();
}

/* Catalog */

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
const sameOperation = (a, b) => !!a && !!b && a.id === b.id && a.version === b.version;

function markEdited() {
  if (!$('report').hidden) $('state').textContent = '先前報告';
}
$('case').oninput = markEdited;
initChanges(markEdited);

function controls(loading = false) {
  const locked = submitting || loading;
  for (const id of ['scope-open', 'find', 'operation', 'reset', 'environment', 'admin', 'reuse']) {
    $(id).disabled = locked || !catalog;
  }
  $('run').disabled = locked || !selected;
  $('examples').inert = locked;
  $('case').setAttribute('aria-busy', locked);
  $('mode').disabled = locked || !catalog?.modes?.length;
  lockChanges(locked);
  $('run').querySelector('span').textContent = submitting ? '分析中…' : '開始分析';
}

const demoAmount = { direction: 'output', field: 'ORDER.AMOUNT', before: '未稅金額', after: '含稅金額', sample: true };

function selectOperation(op, reset = false, changes) {
  const keep = !reset && sameOperation(selected, op);
  selected = op;
  $('selected').replaceChildren(op ? operationLabel(op) : '找不到上游操作，請調整範圍');
  if (!keep) {
    const sample = catalog.demo && op?.id === 'sap:SD:Z_DEMO_ORDER' ? [demoAmount] : undefined;
    resetChanges(op, changes || sample);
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
  const currency = { direction: 'output', field: 'ORDER.CURRENCY', before: 'USD', after: 'TWD', sample: true };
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

// wanted = { id, version, changes } comes from a link or a saved report. The
// operation is looked up in the authorized catalog, never trusted as given.
async function loadCatalog(next = {}, reset = false, wanted) {
  const epoch = ++catalogEpoch;
  controls(true);
  error('catalog-error');
  try {
    const data = await getCatalog(next);
    if (epoch !== catalogEpoch) return false;
    const mode = !catalog || reset ? data.defaultMode : $('mode').value;
    if (catalog) markEdited();
    catalog = data;
    scope = { ...next, environment: data.environment };
    showIdentity(data);
    $('admin').hidden = !data.admin;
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
    const match = ops.find(op => sameOperation(op, wanted || (reset ? null : selected)));
    selectOperation(match || ops[0], reset, match && wanted?.changes);
    if (wanted && !match) error('case-error', '指定的操作不在目前範圍，已改選其他操作。請重新選擇。');
    return !wanted || !!match;
  } catch (err) {
    if (epoch !== catalogEpoch) return false;
    if (!catalog && err.status === 401) showSignIn();
    if (catalog) $('environment').value = catalog.environment;
    else $('selected').textContent = '目錄載入失敗';
    error('catalog-error', err.message, () => loadCatalog(next, reset, wanted));
    controls();
    return false;
  }
}

$('environment').onchange = () => loadCatalog({ ...scope, environment: $('environment').value });
$('reset').onclick = () => loadCatalog({}, true);
$('scope-open').onclick = () => openScope(scope, catalog.operations, loadCatalog);
$('admin').onclick = () => openSettings(catalog);

const pickOperation = () => openPicker({
  operations: upstream(catalog),
  isCurrent: op => sameOperation(op, selected),
  search: async (query, signal) => upstream(await getCatalog({ ...scope, at: catalog.at }, query, signal)),
  onPick: selectOperation
});
$('find').onclick = $('operation').onclick = pickOperation;
onShortcut('k', $('shortcut'), () => $('operation').disabled || pickOperation());
onShortcut('Enter', null, () => $('run').disabled || $('case').requestSubmit($('run')));

/* Submit and revisit */

$('case').onsubmit = async event => {
  event.preventDefault();
  if (!selected || submitting) return;
  const body = {
    environment: scope.environment, at: catalog.at, versions: scope.versions || {},
    operation: selected.id, version: selected.version, mode: $('mode').value, changes: readChanges()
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

function showCase() {
  $('case-title').focus({ preventScroll: true });
  $('case-title').scrollIntoView({ block: 'start' });
}
$('back-to-case').onclick = showCase;

// Load the saved scope as well, so an unchanged case gives the same findings.
$('reuse').onclick = async () => {
  const { environment, at, versions, operation, version, changes } = currentRequest();
  const state = $('state').textContent;
  if (!await loadCatalog({ environment, at, versions }, true, { id: operation, version, changes })) return;
  $('state').textContent = state;
  showCase();
  toast('已帶入此案的範圍與變更');
};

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
